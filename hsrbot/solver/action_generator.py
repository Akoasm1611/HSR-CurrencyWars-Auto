# -*- coding: utf-8 -*-
"""Stage 3 action generator: legal candidates from a BattleSimulator state (no value judgement)."""
from __future__ import annotations
from .battle_sim import SimAction, ActionRejected
from .state import UnitState, EnemyState


def _skill_for(sim, uid, stype):
    variant = (sim.unit_defs.get(uid) or {}).get("variant") or {}
    for sk in (variant.get("skills") or {}).values():
        if sk.get("type") == stype:
            return sk
    return None


def _target_ids(sim, actor_id, skill):
    kinds = set()
    ops = list(skill.get("effects") or []) + list(skill.get("core_effects") or [])
    for op in ops:
        t = str(op.get("target") or "")
        if t in ("selected_enemy", "adjacent_enemies"):
            kinds.add("enemy")
        elif t in ("selected_ally",):
            kinds.add("ally")
    if kinds == {"enemy"}:
        return [(e.enemy_id,) for e in sim.state.enemies if e.alive]
    if kinds == {"ally"}:
        return [(u.unit_id,) for u in sim.state.units if u.alive]
    # no explicit selected target, or mixed (not in current slice): no-target action only
    return [()]


class ActionGenerator:
    @staticmethod
    def candidates(sim):
        """Enumerate deterministic candidate actions; legality is still enforced by BattleSimulator."""
        out = []
        nxt = sim.next_actor()
        if nxt.actor_type == "enemy":
            return [SimAction(nxt.actor_id, "enemy_action")]
        if nxt.actor_type != "unit":
            return []
        unit = next((u for u in sim.state.units if u.unit_id == nxt.actor_id), None)
        if unit is None or not unit.alive:
            return []
        for stype in ("basic", "skill"):
            sk = _skill_for(sim, unit.unit_id, stype)
            if sk is None:
                continue
            if float(sk.get("sp_cost") or 0.0) > sim.state.skill_points + 1e-9:
                continue
            for tids in _target_ids(sim, unit.unit_id, sk):
                out.append(SimAction(unit.unit_id, stype, tids))
        out.append(SimAction(unit.unit_id, "wait"))
        # Ultimates are insertable at any state boundary; include every eligible ally (not only next actor).
        for u in sim.state.units:
            if not u.alive:
                continue
            sk = _skill_for(sim, u.unit_id, "ultimate")
            if sk is None:
                continue
            if float(u.energy) + 1e-9 < float(sk.get("energy_cost") or 0.0):
                continue
            for tids in _target_ids(sim, u.unit_id, sk):
                out.append(SimAction(u.unit_id, "ultimate", tids))
        # dedupe deterministically
        seen = set(); dedup = []
        for a in out:
            k = (a.actor_id, a.action_type, tuple(a.target_ids), a.skill_id)
            if k not in seen:
                seen.add(k); dedup.append(a)
        return dedup
