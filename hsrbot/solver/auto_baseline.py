# -*- coding: utf-8 -*-
"""Stage 4a fixed heuristic auto-baseline. Uses the same BattleSimulator/DamageEngine; never searches."""
from __future__ import annotations
from dataclasses import dataclass, field
from .battle_sim import BattleSimulator, SimAction, ActionRejected
from .action_generator import ActionGenerator, _skill_for, _target_ids

AUTO_POLICY_VERSION = "auto-policy-1.0.0"


@dataclass
class AutoPolicy:
    version: str = AUTO_POLICY_VERSION
    skill_sp_threshold: float = 2.0
    cast_ultimate_at_full_energy: bool = True
    target_rule: str = "focus_first_alive_enemy_or_highest_attack_ally"
    max_steps: int = 2000


def _attack_stats(sim, uid):
    cfg = sim.unit_configs.get(uid)
    return float(cfg.stats.get("attack", 0.0) or 0.0) if cfg else 0.0


def _choose_target(sim, action, candidates):
    """Deterministic target rule from generated legal candidates."""
    if not action.target_ids:
        return action
    # ally-target skills: highest static attack ally (det.)
    c = sim.unit_configs.get(action.actor_id)
    ally_targets = [a for a in candidates if a.actor_id == action.actor_id and a.action_type == action.action_type and a.target_ids]
    if not ally_targets:
        return action
    # prefer highest attack ally; tie-break by candidate order
    if any(t in {u.unit_id for u in sim.state.units} for t in action.target_ids):
        best = max(ally_targets, key=lambda a: (_attack_stats(sim, a.target_ids[0]), -ally_targets.index(a)))
        return best
    # enemy-target: alive with lowest normalized hp (finish target) then candidate order
    def enemy_key(a):
        e = next((x for x in sim.state.enemies if x.enemy_id == a.target_ids[0]), None)
        if e is None:
            return (9, 0.0)
        return (0, float(e.hp) / max(1.0, float(e.max_hp)))
    return min(ally_targets, key=lambda a: (enemy_key(a), ally_targets.index(a)))


def decide_action(sim, policy=None):
    policy = policy or AutoPolicy()
    window = sim.window if hasattr(sim, "window") else None
    nxt = sim.next_actor()
    # eligible ultimates are insertable immediately; heuristic: cast full-energy ultimate first
    if policy.cast_ultimate_at_full_energy:
        cands = ActionGenerator.candidates(sim)
        ults = [a for a in cands if a.action_type == "ultimate"]
        if ults:
            return ults[0], "ultimate_energy_full"
    if nxt.actor_type == "enemy":
        return SimAction(nxt.actor_id, "enemy_action"), "forced_enemy_action"
    unit_id = nxt.actor_id
    cands = ActionGenerator.candidates(sim)
    unit_cands = [a for a in cands if a.actor_id == unit_id and a.action_type in ("basic", "skill", "wait")]
    # SP threshold: use skill only when SP >= threshold; otherwise basic
    if sim.state.skill_points >= policy.skill_sp_threshold:
        skills = [a for a in unit_cands if a.action_type == "skill"]
        if skills:
            return _choose_target(sim, skills[0], unit_cands), "skill_sp_threshold_met"
    basics = [a for a in unit_cands if a.action_type == "basic"]
    if basics:
        return _choose_target(sim, basics[0], unit_cands), "basic_sp_save_or_no_skill"
    waits = [a for a in unit_cands if a.action_type == "wait"]
    if waits:
        return waits[0], "no_action_wait"
    return None, "no_legal_action"


def run_auto_baseline(request, store, policy=None):
    policy = policy or AutoPolicy()
    sim = BattleSimulator.from_request(request, store)
    window = float(request.objective.av_window or 0.0)
    decisions = []
    steps = 0
    while steps < policy.max_steps:
        nxt = sim.next_actor()
        if nxt.actor_type == "enemy":
            if sim.state.now_av + nxt.wait_av > window + 1e-9:
                break
        elif nxt.actor_type == "unit":
            if sim.state.now_av + nxt.wait_av > window + 1e-9:
                # only insertable ultimates can still occur at the current boundary
                act, reason = decide_action(sim, policy)
                if act is None or act.action_type != "ultimate":
                    break
                decisions.append({"step": steps, "av": sim.state.now_av, "actor": act.actor_id, "action": act.action_type, "reason": reason})
                try:
                    sim.execute_action(act)
                except ActionRejected:
                    break
                steps += 1
                continue
        act, reason = decide_action(sim, policy)
        if act is None:
            break
        decisions.append({"step": steps, "av": sim.state.now_av, "actor": act.actor_id, "action": act.action_type, "reason": reason})
        try:
            rec = sim.execute_action(act)
        except ActionRejected:
            break
        steps += 1
        if rec.av > window + 1e-9:
            break
    return {
        "status": "auto_baseline", "policy_version": policy.version, "policy": {"skill_sp_threshold": policy.skill_sp_threshold,
        "cast_ultimate_at_full_energy": policy.cast_ultimate_at_full_energy, "target_rule": policy.target_rule},
        "timeline": list(sim.timeline), "total_damage": float(sim._damage_cumulative),
        "decisions": decisions, "unmodeled_effects": list(sim.unmodeled_effects),
        "final_state_hash": sim.state.state_hash(),
    }


def diff_points(auto_result, solver_result, max_points=20):
    """Compare timelines step-by-step; attribution is one of 4 fixed categories."""
    if not isinstance(solver_result, dict):
        solver_result = {"timeline": list(getattr(solver_result, "timeline", []) or [])}
    auto = list(auto_result.get("timeline") or []); solver = list(solver_result.get("timeline") or [])
    diffs = []
    n = max(len(auto), len(solver))
    for i in range(n):
        a = auto[i] if i < len(auto) else None
        s = solver[i] if i < len(solver) else None
        if a is not None and s is not None and a.actor_id == s.actor_id and a.action_type == s.action_type and list(a.target_ids) == list(s.target_ids):
            continue
        if a is None or s is None:
            category = "行动次数"; note = "one timeline ended earlier"
        elif a.action_type == "ultimate" or s.action_type == "ultimate" or abs(float(getattr(a, "energy_after", {}).get(a.actor_id, 0.0)) - float(getattr(s, "energy_after", {}).get(s.actor_id, 0.0))) > 1e-9 and a.actor_id == s.actor_id:
            category = "终结技时机"; note = "ultimate timing differs"
        elif a.action_type in ("skill", "wait") and s.action_type in ("skill", "wait", "basic") and a.action_type != s.action_type:
            category = "SP 分配"; note = "skill/basic/wait choice differs under SP policy"
        elif a.actor_id != s.actor_id:
            category = "行动次数"; note = "action order/action count differs (advance/follow-up)"
        else:
            category = "buff 覆盖"; note = "same actor action differs (buff/stack/condition state)"
        diffs.append({
            "step": i, "av": float(s.av if s is not None else a.av), "actor": (s.actor_id if s is not None else a.actor_id),
            "auto_action": (a.action_type if a is not None else None), "solver_action": (s.action_type if s is not None else None),
            "state_before_hash": (s.state_before_hash if s is not None else ""),
            "damage_delta_auto": float(a.damage_delta) if a is not None else 0.0,
            "damage_delta_solver": float(s.damage_delta) if s is not None else 0.0,
            "damage_delta": float((s.damage_delta if s is not None else a.damage_delta) - (a.damage_delta if a is not None else 0.0)),
            "category": category, "reason": note,
        })
        if len(diffs) >= max_points:
            break
    return diffs
