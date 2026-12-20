# -*- coding: utf-8 -*-
"""阶段 2 效果解释器：按稳定 ID 读取 data.effects 并执行到 BattleSimulator/BattleState。

禁止角色名分支；行动提前/延后/速度变化只改行动点/speed，AV 始终由事件队列推出。
支持的 effect.op（阶段 2a）：
  damage, heal, apply_status, buff_apply/debuff_apply (同 apply_status), remove_status/dispel/cleanse,
  energy_restore, action_advance, action_delay, speed_change, cooldown_change, resource_change.
未支持的 op（dot_apply/dot_tick/shield/revive/follow_up/extra_turn/...）不会悄悄执行：写入 sim.unmodeled_effects。
"""
from __future__ import annotations

from typing import Any, Optional
import hashlib
import random

from .damage_engine import DamageEngine, SpecialDamageNotModeled
from .state import EnemyState, StatusState, UnitState


class EffectError(ValueError):
    pass


class EffectInterpreter:
    def __init__(self, damage_engine: DamageEngine):
        self.damage_engine = damage_engine

    # ------------------------------------------------------------------ targets
    def resolve(self, sim: Any, actor: UnitState, target: str, action: Any, *, enemies: bool = False) -> list[Any]:
        state = sim.state
        if target in ("self",):
            return [actor]
        if target in ("selected_ally", "single_ally"):
            if not action.target_ids:
                raise EffectError("effect requires selected ally target_ids")
            out = []
            for tid in action.target_ids:
                out.append(sim._unit(tid))
            return out
        if target in ("all_allies", "all_allies_other"):
            out = [u for u in state.units if u.alive]
            if target == "all_allies_other":
                out = [u for u in out if u.unit_id != actor.unit_id]
            return out
        if target == "selected_enemy":
            if not action.target_ids:
                raise EffectError("damage/effect requires selected enemy target_ids")
            out = []
            for tid in action.target_ids:
                out.append(sim._enemy(tid))
            return out
        if target == "all_enemies":
            return [e for e in state.enemies if e.alive]
        if target == "adjacent_enemies":
            if not action.target_ids:
                raise EffectError("adjacent effect requires selected enemy target_ids")
            primary = str(action.target_ids[0])
            ids = [e.enemy_id for e in state.enemies if e.alive]
            if primary not in ids:
                return []
            pos = ids.index(primary)
            return [state.enemies[i] for i in (pos - 1, pos + 1) if 0 <= i < len(ids)]
        raise EffectError(f"unknown effect target: {target}")

    def validate_targets(self, sim: Any, actor: UnitState, effects: list[dict], action: Any) -> None:
        for op in effects or []:
            if not isinstance(op, dict):
                continue
            target = op.get("target")
            if not target or target in ("self", "all_allies", "all_allies_other", "all_enemies"):
                continue
            # Dry-run resolution before state mutations in simulator.
            self.resolve(sim, actor, str(target), action)

    # ------------------------------------------------------------------ main
    def apply(self, sim: Any, actor: UnitState, effects: list[dict], action: Any, *,
              params: Optional[list] = None, source_id: str = "", event_key: str = "") -> dict:
        params = list(params or [])
        outcome = {"notes": [], "log": [], "damage_delta": 0.0, "healed_delta": 0.0}

        def p(index: Any, default: float = 0.0) -> float:
            try:
                return float(params[int(index)])
            except Exception:
                try:
                    return float(default)
                except Exception:
                    return 0.0

        for op in effects or []:
            if not isinstance(op, dict):
                continue
            kind = str(op.get("op") or "")
            target = str(op.get("target") or "self")
            min_eidolon = int(op.get("eidolon_min") or 0)
            if min_eidolon > 0:
                cfg = sim.unit_configs.get(actor.unit_id)
                if cfg is None or int(cfg.eidolon or 0) < min_eidolon:
                    outcome["log"].append({"op": kind, "status": "gated_by_eidolon", "eidolon_min": min_eidolon})
                    continue
            try:
                if kind == "damage":
                    targets = self.resolve(sim, actor, target, action, enemies=True)
                    mult = p(op["param"]) if op.get("param") is not None else float(op.get("multiplier", op.get("value", 1.0)))
                    scaling = str(op.get("scaling_stat") or "attack")
                    element = str(op.get("element") or "physical")
                    dtype = str(op.get("damage_type") or "direct")
                    bonus = float(op.get("damage_bonus") or 0.0)
                    bonus += sim._tag_damage_bonus(actor.unit_id, list(op.get("tags") or []))
                    cond_bonus = op.get("target_status_bonus")
                    if cond_bonus:
                        any_holder = any(any(st.status_id == str(cond_bonus.get("status_id")) for st in e.statuses) for e in targets)
                        if any_holder:
                            bonus += float(cond_bonus.get("bonus") or 0.0)
                    extra_crit = op.get("crit_rate_override")
                    for inst, target_state in enumerate(targets):
                        was_alive = bool(target_state.alive)
                        for hit in range(int(op.get("hits") or 1)):
                            packet = self.damage_engine.compute(
                                sim.state, attacker_id=actor.unit_id, target_id=target_state.enemy_id,
                                skill_id=source_id, element=element, multiplier=mult, scaling_stat=scaling,
                                damage_type=dtype, tags=list(op.get("tags") or []), damage_bonus=bonus,
                                crit_rate=(None if extra_crit is None else float(extra_crit)),
                                event_key=f"{event_key}|{kind}|{inst}|{hit}",
                            )
                            self.damage_engine.apply(sim.state, packet)
                            outcome["damage_delta"] += packet.dealt_damage
                            outcome["log"].append({"op": "damage", "target_id": target_state.enemy_id, "damage": packet.dealt_damage, "packet": packet.to_dict()})
                            if was_alive and not target_state.alive and op.get("energy_on_kill_param") is not None:
                                gain = p(op["energy_on_kill_param"]) * sim._energy_regen(actor.unit_id)
                                actor.energy = min(actor.energy_max, actor.energy + gain) if actor.energy_max > 0 else actor.energy + gain
                                outcome["log"].append({"op": "energy_on_kill", "target_id": target_state.enemy_id, "amount": gain})
                    outcome["notes"].append(f"damage:{len(targets)}x{int(op.get('hits') or 1)}")
                elif kind == "heal":
                    targets = self.resolve(sim, actor, target, action)
                    hp_ratio = p(op["hp_param"]) if op.get("hp_param") is not None else 0.0
                    flat = p(op["flat_param"]) if op.get("flat_param") is not None else float(op.get("flat", 0.0))
                    amount = actor.max_hp * hp_ratio + flat
                    for target_state in targets:
                        if isinstance(target_state, UnitState):
                            before = float(target_state.hp)
                            target_state.hp = min(float(target_state.max_hp), before + amount)
                            healed = target_state.hp - before
                            outcome["healed_delta"] += healed
                            outcome["log"].append({"op": "heal", "target_id": target_state.unit_id, "requested": amount, "healed": healed})
                    outcome["notes"].append(f"heal:{len(targets)}")
                elif kind in ("apply_status", "buff_apply", "debuff_apply"):
                    targets = self.resolve(sim, actor, target, action)
                    status_id = str(op.get("status_id") or (op.get("buff_id") or "unnamed_status"))
                    duration = p(op["duration_param"]) if op.get("duration_param") is not None else float(op.get("duration", 1.0))
                    unit_dur = str(op.get("duration_unit") or "turn")
                    stacks = int(op.get("stacks", 1))
                    if op.get("stacks_from_followup_hits"):
                        stacks *= int(getattr(sim, "_passive_stacks_multiplier", 1))
                    magnitude = p(op["magnitude_param"]) if op.get("magnitude_param") is not None else float(op.get("magnitude", 0.0))
                    if op.get("magnitude_from_caster_stat"):
                        cstats = sim.damage_engine.stats_by_unit.get(actor.unit_id, {})
                        magnitude = float(cstats.get(str(op["magnitude_from_caster_stat"]), 0.0) or 0.0) * p(op.get("stat_scale_param")) + p(op.get("stat_flat_param"))
                    effective_source = actor.unit_id if op.get("source_unit") == "self" else source_id
                    if op.get("source_id"):
                        effective_source = str(op.get("source_id"))
                    if op.get("exclusive_status"):
                        for other in [*sim.state.units, *sim.state.enemies]:
                            other.statuses = [x for x in other.statuses if x.status_id != status_id]
                    for target_state in targets:
                        tick_target = actor.unit_id if target_state is actor and op.get("tick_target") == "self" else (getattr(target_state, "unit_id", "") or getattr(target_state, "enemy_id", ""))
                        use_status_id = status_id
                        use_magnitude = magnitude
                        if status_id == "stat:attack_pct" and op.get("cap_percent_of_caster_attack_param") is not None:
                            tstats = sim.damage_engine.stats_by_unit.get(getattr(target_state, "unit_id", ""), {})
                            astats = sim.damage_engine.stats_by_unit.get(actor.unit_id, {})
                            target_attack = float(tstats.get("attack", 0.0) or 0.0)
                            caster_attack = float(astats.get("attack", 0.0) or 0.0) * (1.0 + sum(float(x.magnitude) * int(x.stacks) for x in actor.statuses if x.status_id == "stat:attack_pct"))
                            desired = target_attack * magnitude
                            cap = caster_attack * p(op.get("cap_percent_of_caster_attack_param"))
                            use_status_id = "stat:attack_flat"
                            use_magnitude = min(desired, cap)
                        existing = next((s for s in target_state.statuses if s.status_id == use_status_id and s.source_id == effective_source and s.duration_unit == unit_dur and s.tick_target_id == tick_target and abs(float(s.magnitude) - use_magnitude) < 1e-9), None)
                        if existing is not None:
                            existing.stacks = int(existing.stacks) + stacks
                            if op.get("max_stacks") is not None:
                                existing.stacks = min(int(existing.stacks), int(op.get("max_stacks")))
                            existing.remaining = max(float(existing.remaining), duration)
                        else:
                            if op.get("max_stacks") is not None:
                                stacks = min(int(stacks), int(op.get("max_stacks")))
                            target_state.statuses.append(StatusState(
                                status_id=use_status_id, source_id=effective_source, stacks=stacks, remaining=duration,
                                duration_unit=unit_dur, tick_target_id=tick_target, magnitude=use_magnitude,
                            ))
                        if use_status_id == "stat:speed_pct" and isinstance(target_state, UnitState):
                            sim._recalc_speed(target_state)
                        outcome["log"].append({"op": "status_applied", "target_id": getattr(target_state, "unit_id", getattr(target_state, "enemy_id", "")), "status_id": use_status_id, "magnitude": use_magnitude, "remaining": duration, "stacks": stacks})
                    outcome["notes"].append(f"status:{status_id}")
                elif kind in ("remove_status", "dispel", "cleanse"):
                    targets = self.resolve(sim, actor, target, action)
                    status_id = str(op.get("status_id") or "")
                    count = int(op.get("count") or 1) if kind in ("dispel", "cleanse") else 0
                    for target_state in targets:
                        before = list(target_state.statuses)
                        if kind == "remove_status":
                            src_filter = str(op.get("source_id") or "")
                            target_state.statuses = [s for s in target_state.statuses if not (s.status_id == status_id and (not src_filter or s.source_id == src_filter))]
                        else:
                            # cleanse/dispel: remove first `count` debuffs (status id starts debuff: or vuln/dot tags)
                            removed = 0
                            keep = []
                            for s in target_state.statuses:
                                is_debuff = str(s.status_id).startswith("debuff:") or str(s.status_id).startswith("dot:")
                                if is_debuff and removed < max(0, count):
                                    removed += 1
                                else:
                                    keep.append(s)
                            target_state.statuses = keep
                        if isinstance(target_state, UnitState):
                            sim._recalc_speed(target_state)
                        if [s for s in before if s not in target_state.statuses]:
                            outcome["log"].append({"op": "status_removed", "target_id": getattr(target_state, "unit_id", getattr(target_state, "enemy_id", "")), "status_id": status_id or "*"})
                    outcome["notes"].append(kind)
                elif kind == "proc":
                    seed = getattr(sim.damage_engine, "seed", None)
                    if seed is None:
                        sim.unmodeled_effects.append(f"{source_id}:proc_missing_seed")
                        outcome["log"].append({"op": "proc", "status": "unmodeled", "reason": "random.seed missing", "chance": float(op.get("chance", 0.0))})
                        outcome["notes"].append("proc_missing_seed")
                    else:
                        material = f"{seed}|{event_key}|{actor.unit_id}|{source_id}|proc"
                        roll = random.Random(int(hashlib.sha256(material.encode("utf-8")).hexdigest()[:16], 16)).random()
                        success = roll < float(op.get("chance", 0.0))
                        outcome["log"].append({"op": "proc", "chance": float(op.get("chance", 0.0)), "roll": roll, "success": bool(success), "seed": seed, "event_key": event_key})
                        if success:
                            sim.state.global_resources.setdefault("proc_history", []).append({"source": source_id, "event_key": event_key, "success": True})
                        if success:
                            nested = self.apply(sim, actor, list(op.get("effects") or []), action, params=params, source_id=source_id, event_key=event_key + "|proc")
                            outcome["log"].extend(nested.get("log") or []); outcome["notes"].extend(nested.get("notes") or [])
                            outcome["damage_delta"] += float(nested.get("damage_delta") or 0.0)
                elif kind == "every_n_ult_sp":
                    n = int(op.get("n") or 2); gain = float(op.get("sp_gain", 1.0))
                    key = f"ult_counter:{source_id}"
                    cnt = int(actor.resources.get(key, 0) or 0) + 1
                    actor.resources[key] = float(cnt)
                    if cnt % n == 0:
                        before = sim.state.skill_points
                        sim.state.skill_points = min(sim.state.skill_points_max, before + gain)
                        outcome["log"].append({"op": "sp_restore", "amount": sim.state.skill_points - before, "reason": source_id, "counter": cnt})
                    outcome["log"].append({"op": "ult_counter", "counter": cnt, "source": source_id})
                elif kind == "set_next_ally_bonus":
                    bonus = p(op["bonus_param"]) if op.get("bonus_param") is not None else float(op.get("bonus", 0.0))
                    duration = p(op["duration_param"]) if op.get("duration_param") is not None else 1.0
                    sim.state.global_resources.setdefault("pending_next_ally", {})[actor.unit_id] = {"source": actor.unit_id, "bonus": bonus, "duration": duration}
                    outcome["log"].append({"op": "pending_next_ally_set", "source": actor.unit_id, "bonus": bonus})
                elif kind == "sp_restore":
                    amount = p(op["amount_param"]) if op.get("amount_param") is not None else float(op.get("amount", 0.0))
                    before = sim.state.skill_points
                    sim.state.skill_points = min(sim.state.skill_points_max, sim.state.skill_points + amount)
                    outcome["log"].append({"op": "sp_restore", "amount": sim.state.skill_points - before})
                    outcome["notes"].append("sp_restore")
                elif kind == "energy_restore":
                    targets = self.resolve(sim, actor, target, action)
                    amount = p(op["amount_param"]) if op.get("amount_param") is not None else float(op.get("amount", 0.0))
                    for target_state in targets:
                        if isinstance(target_state, UnitState):
                            gain = amount * sim._energy_regen(target_state.unit_id)
                            target_state.energy = min(target_state.energy_max, target_state.energy + gain) if target_state.energy_max > 0 else target_state.energy + gain
                            outcome["log"].append({"op": "energy_restore", "target_id": target_state.unit_id, "amount": gain})
                    outcome["notes"].append("energy_restore")
                elif kind in ("action_advance", "action_delay"):
                    targets = self.resolve(sim, actor, target, action)
                    pct = p(op["percent_param"]) if op.get("percent_param") is not None else float(op.get("percent", 0.0))
                    for target_state in targets:
                        if isinstance(target_state, UnitState):
                            if kind == "action_advance":
                                # Percent fields are decimal ratios (0.5 = 50%); 100% = 10000 action points.
                                target_state.action_points = min(10000.0, target_state.action_points + 10000.0 * pct)
                            else:
                                target_state.action_points -= 10000.0 * pct
                            outcome["log"].append({"op": kind, "target_id": target_state.unit_id, "percent": pct})
                    outcome["notes"].append(f"{kind}:{pct:g}%")
                elif kind == "speed_change":
                    targets = self.resolve(sim, actor, target, action)
                    mode = str(op.get("mode") or "percent")
                    value = p(op["value_param"]) if op.get("value_param") is not None else float(op.get("value", 0.0))
                    for target_state in targets:
                        if isinstance(target_state, UnitState):
                            new_speed = target_state.base_speed * (1.0 + value) if mode == "percent" else target_state.base_speed + value
                            if new_speed <= 0:
                                raise EffectError("speed_change would produce non-positive speed")
                            target_state.base_speed = new_speed
                            sim._recalc_speed(target_state)
                            outcome["log"].append({"op": "speed_change", "target_id": target_state.unit_id, "speed": target_state.speed})
                    outcome["notes"].append("speed_change")
                elif kind == "cooldown_change":
                    targets = self.resolve(sim, actor, target, action)
                    key = str(op.get("cooldown_id") or "")
                    delta = float(op.get("delta", 0.0))
                    for target_state in targets:
                        if isinstance(target_state, UnitState) and key:
                            new = max(0.0, float(target_state.cooldowns.get(key, 0.0)) + delta)
                            if new == 0:
                                target_state.cooldowns.pop(key, None)
                            else:
                                target_state.cooldowns[key] = new
                            outcome["log"].append({"op": "cooldown_change", "target_id": target_state.unit_id, "cooldown_id": key, "value": new})
                elif kind == "resource_change":
                    targets = self.resolve(sim, actor, target, action)
                    key = str(op.get("resource_id") or "")
                    delta = float(op.get("delta", 0.0))
                    for target_state in targets:
                        if isinstance(target_state, UnitState) and key:
                            new = max(0.0, float(target_state.resources.get(key, 0.0)) + delta)
                            if new == 0:
                                target_state.resources.pop(key, None)
                            else:
                                target_state.resources[key] = new
                            outcome["log"].append({"op": "resource_change", "target_id": target_state.unit_id, "resource_id": key, "value": new})
                else:
                    marker = f"{source_id}:{kind or 'unknown_op'}"
                    if marker not in sim.unmodeled_effects:
                        sim.unmodeled_effects.append(marker)
                    outcome["log"].append({"op": kind or "unknown", "status": "unmodeled"})
            except SpecialDamageNotModeled as exc:
                marker = f"{source_id}:{kind}:{exc}"
                if marker not in sim.unmodeled_effects:
                    sim.unmodeled_effects.append(marker)
                outcome["log"].append({"op": kind, "status": "unmodeled", "reason": str(exc)})
        return outcome
