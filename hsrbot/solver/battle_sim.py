# -*- coding: utf-8 -*-
"""阶段 0+1 基础战斗模拟器：确定性 AV/行动队列、SP、能量、状态、冷却与资源。

- AV 只由行动队列的 next_actor/advance_time 推导；本文件不做任何字面量 AV 赋值。
- 终结技是可在任意状态边界执行的独立动作（不改变行动点），必须满足能量约束；不是“满能就放”。
- 普通动作（basic/skill/wait）必须由队列当前行动者执行；非法动作抛 ActionRejected。
- 伤害/治疗/护盾是阶段 2 的内容：未识别的效果不会偷偷执行；执行记录在 unmodeled_effects 中，交由上层报告。
- 所有角色/光锥/遗器数值都从数据表读取；本文件没有角色名特判。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .schema import (
    ActionRecord, CONTRACT_VERSION, EnemyConfig, InitialState, MissingField, SolverRequest, UnitConfig,
)
from .state import BattleState, EnemyState, StatusState, SummonState, UnitState
from .damage_engine import DamageEngine
from .effect_interpreter import EffectInterpreter

ACTION_POINTS_GOAL = 10000.0
TIME_ORIGIN = 0.0
EPS = 1e-7
SUPPORTED_CORE_OPS = {
    "action_advance", "action_delay", "speed_change", "apply_status", "remove_status", "energy_restore",
    "cooldown_change", "resource_change",
}


class SimulationError(ValueError):
    pass


class ActionRejected(SimulationError):
    pass


@dataclass(frozen=True)
class SimAction:
    actor_id: str
    action_type: str                    # basic | skill | ultimate | wait | enemy_action
    target_ids: tuple[str, ...] = ()
    skill_id: Optional[str] = None


@dataclass
class NextActor:
    actor_type: str                     # unit | enemy | summon
    actor_id: str
    wait_av: float                      # only a derived estimate from action points/speed; used by queue
    speed: float


def _round_av(value: float) -> float:
    return round(float(value), 6)


class BattleSimulator:
    """Deterministic state machine. All timeline ActionRecord.av values come from state.now_av."""

    def __init__(self, state: BattleState, unit_defs: dict[str, dict], enemy_defs: dict[str, dict],
                 unit_configs: Optional[dict[str, UnitConfig]] = None,
                 damage_engine: Optional[DamageEngine] = None, gear_defs: Optional[dict[str, dict]] = None, relic_defs: Optional[dict[str, dict]] = None):
        self.state = state
        self.unit_defs = unit_defs
        self.enemy_defs = enemy_defs
        self.unit_configs = unit_configs or {}
        if damage_engine is None:
            damage_engine = DamageEngine(stats_by_unit={uid: cfg.stats for uid, cfg in self.unit_configs.items()})
        self.damage_engine = damage_engine
        self.effect_interpreter = EffectInterpreter(damage_engine)
        self.gear_defs = gear_defs or {}
        self.relic_defs = relic_defs or {}
        self._pending_followups: list = []
        self.search_mode = False
        self.timeline: list[ActionRecord] = []
        self.unmodeled_effects: list[str] = []
        self._step = 0
        self._damage_cumulative = 0.0
        self._pending_unmodeled: list[str] = []

    # ------------------------------------------------------------------ construction
    @classmethod
    def from_request(cls, request: SolverRequest, store: Any) -> "BattleSimulator":
        from .data_loader import character_variant

        units: list[UnitState] = []
        unit_defs: dict[str, dict] = {}
        unit_configs: dict[str, UnitConfig] = {}
        init = request.initial_state
        for uc in request.team:
            cdef = store.get_character(uc.character_id)
            if cdef is None:
                raise MissingCharacterError(f"character data not found: {uc.character_id}")
            variant = character_variant(cdef, uc.skill_variant or "base")
            if variant is None:
                raise MissingCharacterError(f"character skill variant not found: {uc.character_id}/{uc.skill_variant}")
            max_hp = float(uc.stats.get("hp", 1000.0) or 1000.0)
            status_fields = {"status_id", "source_id", "stacks", "remaining", "duration_unit", "tick_target_id"}
            initial_buffs = [
                StatusState(**{k: v for k, v in b.items() if k in status_fields})
                for b in (init.buffs or []) if b.get("unit_id") == uc.unit_id
            ] if init.buffs else []
            state_u = UnitState(
                unit_id=uc.unit_id, name=uc.name, hp=max_hp, max_hp=max_hp,
                energy=float(init.energy.get(uc.unit_id, 0.0)), energy_max=float(uc.max_energy or cdef.get("max_energy") or 0.0),
                speed=float(uc.speed), action_points=0.0, alive=True,
                statuses=initial_buffs,
                cooldowns=dict((init.cooldowns or {}).get(uc.unit_id) or {}),
                resources={**dict(cdef.get("initial_resources") or {}), **dict((init.resources or {}).get(uc.unit_id) or {})},
                source={"character_id": uc.character_id, "variant": uc.skill_variant or "base"},
            )
            units.append(state_u)
            unit_defs[uc.unit_id] = {"character": cdef, "variant": variant, "config": uc}
            unit_configs[uc.unit_id] = uc
        enemy_defs: dict[str, dict] = {}
        enemies: list[EnemyState] = []
        if request.enemy is not None:
            ec = request.enemy
            raw_enemy = store.get_enemy(ec.enemy_id) or {}
            enemy_defs[ec.enemy_id] = raw_enemy
            enemies.append(EnemyState(
                enemy_id=ec.enemy_id, name=ec.name, hp=float(ec.max_hp if init.enemy_hp is None else init.enemy_hp),
                max_hp=float(ec.max_hp), defense=float(ec.defense), resistances=dict(ec.resistances),
                weakness=list(ec.weakness), toughness=float(ec.toughness), toughness_max=float(ec.toughness_max),
                speed=float(ec.speed), level=int(ec.level or 0), action_points=0.0, phase=ec.phase, alive=True,
                source=dict(ec.source or {}),
            ))
        state = BattleState(
            now_av=TIME_ORIGIN, skill_points=float(init.skill_points), skill_points_max=5.0,
            units=units, enemies=enemies, summons=[], global_resources={},
        )
        damage_engine = DamageEngine(
            stats_by_unit={u.unit_id: u.stats for u in request.team},
            crit_model=request.random.crit_model, seed=request.random.seed,
        )
        gear_defs = {}
        for uc in request.team:
            if uc.light_cone_id and uc.light_cone_id not in gear_defs:
                raw_lc = store.get_light_cone(uc.light_cone_id)
                if raw_lc:
                    gear_defs[uc.light_cone_id] = raw_lc
        relic_defs = {}
        for uc in request.team:
            for rid in (uc.relic_set_counts or {}):
                if rid not in relic_defs:
                    rr = store.get_relic_set(rid)
                    if rr:
                        relic_defs[rid] = rr
        sim = cls(state, unit_defs, enemy_defs, unit_configs, damage_engine=damage_engine, gear_defs=gear_defs, relic_defs=relic_defs)
        for initial_unit in sim.state.units:
            sim._run_trigger_passives("battle_start", initial_unit)
        return sim

    # ------------------------------------------------------------------ lookups
    def _unit(self, unit_id: str) -> UnitState:
        for u in self.state.units:
            if u.unit_id == unit_id:
                return u
        raise SimulationError(f"unknown unit: {unit_id}")

    def _enemy(self, enemy_id: str) -> EnemyState:
        for e in self.state.enemies:
            if e.enemy_id == enemy_id:
                return e
        raise SimulationError(f"unknown enemy: {enemy_id}")

    def _skill(self, unit_id: str, action_type: str, skill_id: Optional[str] = None) -> Optional[dict]:
        variant = (self.unit_defs.get(unit_id) or {}).get("variant") or {}
        skills = variant.get("skills") or {}
        if skill_id:
            sk = skills.get(skill_id)
            return sk if sk and sk.get("type") == action_type else None
        for skill in skills.values():
            if skill.get("type") == action_type:
                return skill
        return None

    def _energy_regen(self, unit_id: str) -> float:
        uc = self.unit_configs.get(unit_id)
        if uc is None:
            return 1.0
        return float(uc.stats.get("energy_regen", 1.0) or 1.0)

    def _skill_level(self, unit_id: str, skill_type: str) -> int:
        uc = self.unit_configs.get(unit_id)
        if uc is None:
            return 1
        cn = {"basic": "普攻", "skill": "战技", "ultimate": "终结技", "talent": "天赋", "technique": "秘技"}.get(skill_type, skill_type)
        return int(uc.skill_levels.get(cn, uc.skill_levels.get(skill_type, 1)) or 1)

    def _recalc_speed(self, actor: Any) -> None:
        base = float(getattr(actor, "base_speed", 0.0) or getattr(actor, "speed", 0.0) or 0.0)
        if base <= 0:
            return
        total = 0.0
        for st in getattr(actor, "statuses", []) or []:
            if getattr(st, "status_id", "") == "stat:speed_pct":
                total += float(getattr(st, "magnitude", 0.0) or 0.0) * int(getattr(st, "stacks", 1) or 1)
        new_speed = base * (1.0 + total)
        if new_speed <= 0:
            raise SimulationError("speed modification produced non-positive speed")
        actor.speed = new_speed
        if hasattr(actor, "base_speed"):
            actor.base_speed = base

    # ------------------------------------------------------------------ action queue
    def _wait_for(self, action_points: float, speed: float) -> float:
        if speed <= 0:
            return float("inf")
        return max(0.0, (ACTION_POINTS_GOAL - action_points) / speed)

    def next_actor(self) -> NextActor:
        candidates: list[tuple[float, float, str, int, NextActor]] = []
        for idx, u in enumerate(self.state.units):
            if u.alive:
                wait = self._wait_for(u.action_points, u.speed)
                candidates.append((wait, -u.speed, "unit", idx, NextActor("unit", u.unit_id, wait, u.speed)))
        for idx, e in enumerate(self.state.enemies):
            if e.alive:
                wait = self._wait_for(e.action_points, e.speed)
                candidates.append((wait, -e.speed, "enemy", idx, NextActor("enemy", e.enemy_id, wait, e.speed)))
        for idx, s in enumerate(self.state.summons):
            if s.active:
                wait = self._wait_for(s.action_points, s.speed)
                candidates.append((wait, -s.speed, "summon", idx, NextActor("summon", s.summon_id, wait, s.speed)))
        if not candidates:
            raise SimulationError("no alive actor to take a turn")
        _, _, _, _, actor = min(candidates, key=lambda c: (round(c[0], 9), c[1], c[2], c[3]))
        actor.wait_av = _round_av(actor.wait_av)
        return actor

    def advance_time(self, wait_av: float) -> None:
        """Advance the event clock by a queue-derived wait; update action points and AV statuses."""
        if wait_av < -EPS:
            raise SimulationError("cannot advance time by a negative wait")
        wait = max(0.0, float(wait_av))
        if wait > 0:
            for u in self.state.units:
                if u.alive:
                    u.action_points += wait * u.speed
            for e in self.state.enemies:
                if e.alive:
                    e.action_points += wait * e.speed
            for s in self.state.summons:
                if s.active:
                    s.action_points += wait * s.speed
            # duration_unit="av" statuses expire on the global clock.
            for owner in [*self.state.units, *self.state.enemies, *self.state.summons]:
                kept: list[StatusState] = []
                for st in owner.statuses:
                    if st.duration_unit == "av":
                        st.remaining = float(st.remaining) - wait
                        if st.remaining > EPS:
                            kept.append(st)
                    else:
                        kept.append(st)
                owner.statuses = kept
                self._recalc_speed(owner)
            self.state.now_av = _round_av(self.state.now_av + wait)
        if self.state.now_av < 0:
            raise AssertionError("AV invariant violated: now_av < 0")

    # ------------------------------------------------------------------ validation
    def _check_unit_actionable(self, unit: UnitState) -> None:
        if not unit.alive:
            raise ActionRejected(f"actor is not alive: {unit.unit_id}")

    def _resolve_targets(self, op_target: str, actor: UnitState, action: SimAction) -> list[UnitState]:
        if op_target == "self":
            return [actor]
        if op_target == "selected_ally":
            if not action.target_ids:
                raise ActionRejected("effect needs selected_ally target_ids")
            targets = []
            for tid in action.target_ids:
                targets.append(self._unit(tid))
            if any(not t.alive for t in targets):
                raise ActionRejected("selected_ally target is not alive")
            return targets
        if op_target == "all_allies":
            return [u for u in self.state.units if u.alive]
        if op_target == "selected_enemy":
            if not action.target_ids:
                raise ActionRejected("effect needs selected_enemy target_ids")
            return [self._enemy(tid) for tid in action.target_ids if any(e.enemy_id == tid for e in self.state.enemies)]
        return [actor]

    def validate_action(self, action: SimAction) -> list[str]:
        """Validate against hard constraints without mutating state; returns legality evidence."""
        checks: list[str] = []
        if action.action_type == "enemy_action":
            nxt = self.next_actor()
            if nxt.actor_type != "enemy" or nxt.actor_id != action.actor_id:
                raise ActionRejected(f"enemy {action.actor_id} is not the next actor ({nxt.actor_type}:{nxt.actor_id})")
            checks.append(f"next_actor=enemy:{action.actor_id}")
            return checks
        if action.action_type not in ("basic", "skill", "ultimate", "wait"):
            raise ActionRejected(f"unknown action_type: {action.action_type}")
        unit = self._unit(action.actor_id)
        self._check_unit_actionable(unit)
        if action.action_type == "ultimate":
            skill = self._skill(unit.unit_id, "ultimate", action.skill_id)
            if skill is None:
                raise ActionRejected(f"no ultimate skill for {unit.unit_id}")
            cost = float(skill.get("energy_cost") or 0.0)
            if unit.energy + EPS < cost:
                raise ActionRejected(f"insufficient energy: {unit.energy:.4f} < {cost:.4f}")
            checks.extend([f"actor_alive:unit:{unit.unit_id}", f"skill_found:{skill.get('skill_id')}", f"energy_before={unit.energy:.4f}>=cost={cost:.4f}"])
            # Ultimate target IDs may be enemies (damage ult) or allies (support ult); the effect
            # interpreter validates them according to each effect's target kind (selected_enemy/selected_ally).
            self.effect_interpreter.validate_targets(self, unit, list(skill.get("core_effects") or []) + list(skill.get("effects") or []), action)
            return checks
        # normal turn / wait must be the queue's next actor
        nxt = self.next_actor()
        if nxt.actor_type != "unit" or nxt.actor_id != unit.unit_id:
            raise ActionRejected(f"unit {unit.unit_id} is not the next actor ({nxt.actor_type}:{nxt.actor_id})")
        checks.append(f"next_actor=unit:{unit.unit_id};wait_av={nxt.wait_av:.6f}")
        if action.action_type == "wait":
            return checks
        skill = self._skill(unit.unit_id, action.action_type, action.skill_id)
        if skill is None:
            raise ActionRejected(f"no {action.action_type} skill for {unit.unit_id}")
        checks.extend([f"skill_found:{skill.get('skill_id')}"])
        sp_cost = float(skill.get("sp_cost") or 0.0)
        if self.state.skill_points + EPS < sp_cost:
            raise ActionRejected(f"insufficient skill points: {self.state.skill_points:.4f} < {sp_cost:.4f}")
        checks.append(f"sp_before={self.state.skill_points:.4f}>=sp_cost={sp_cost:.4f}")
        self.effect_interpreter.validate_targets(self, unit, list(skill.get("core_effects") or []) + list(skill.get("effects") or []), action)
        return checks

    # ------------------------------------------------------------------ effects
    def _apply_effects(self, actor: UnitState, skill: dict, action: SimAction) -> dict:
        effects = list(skill.get("core_effects") or []) + list(skill.get("effects") or [])
        level = self._skill_level(actor.unit_id, str(skill.get("type") or "skill"))
        raw_params = skill.get("params") or []
        params = raw_params[min(max(level, 1), len(raw_params)) - 1] if raw_params else []
        key = f"{self._step}|{self.state.now_av:.6f}"
        return self.effect_interpreter.apply(self, actor, effects, action, params=params,
                                             source_id=str(skill.get("skill_id") or ""), event_key=key)

    def _apply_gear_passive(self, trigger: str, actor: UnitState) -> dict:
        """Execute data-driven gear passives (stable light_cone_id lookup; no character-name branches)."""
        empty = {"notes": [], "log": [], "damage_delta": 0.0}
        cfg = self.unit_configs.get(actor.unit_id)
        if cfg is None or not cfg.light_cone_id:
            return empty
        gear = self.gear_defs.get(cfg.light_cone_id)
        if not gear:
            return empty
        rank_index = max(0, min(4, int(cfg.light_cone_superimposition or 1) - 1))
        all_params = gear.get("params") or []
        params = all_params[rank_index] if rank_index < len(all_params) else []
        outcome = {"notes": [], "log": [], "damage_delta": 0.0}
        fake_action = SimAction(actor.unit_id, "ultimate")
        for passive in gear.get("passives") or []:
            if str(passive.get("trigger") or "") != trigger:
                continue
            part = self.effect_interpreter.apply(
                self, actor, list(passive.get("effects") or []), fake_action, params=params,
                source_id=f"light_cone:{cfg.light_cone_id}:{cfg.light_cone_superimposition}",
                event_key=f"{self._step}|{self.state.now_av:.6f}|gear",
            )
            outcome["notes"].extend(part.get("notes") or [])
            outcome["log"].extend(part.get("log") or [])
            outcome["damage_delta"] += float(part.get("damage_delta") or 0.0)
        return outcome

    # ------------------------------------------------------------------ attack passives / follow-up / additional damage
    def _all_passives(self, owner_state: UnitState) -> list[dict]:
        cdef = (self.unit_defs.get(owner_state.unit_id) or {}).get("character") or {}
        out = list(cdef.get("passives") or [])
        cfg = self.unit_configs.get(owner_state.unit_id)
        if cfg:
            for rid, count in (cfg.relic_set_counts or {}).items():
                rec = self.relic_defs.get(str(rid)) or {}
                for passive in rec.get("passives") or []:
                    if int(count) >= int(passive.get("pieces") or 1):
                        out.append(passive)
            if cfg.light_cone_id:
                rec = self.gear_defs.get(str(cfg.light_cone_id)) or {}
                out.extend(rec.get("passives") or [])
        return out

    def _tag_damage_bonus(self, unit_id: str, tags: list[str]) -> float:
        cfg = self.unit_configs.get(unit_id)
        if not cfg:
            return 0.0
        total = 0.0
        for rid, count in (cfg.relic_set_counts or {}).items():
            rec = self.relic_defs.get(str(rid)) or {}
            rule = rec.get("tag_damage_bonus") or {}
            if int(count) >= int(rule.get("pieces") or 1):
                for tag in tags:
                    total += float((rule.get("values") or {}).get(tag, 0.0) or 0.0)
        return total

    def _eidolon(self, unit_id: str) -> int:
        cfg = self.unit_configs.get(unit_id)
        return int(cfg.eidolon or 0) if cfg else 0

    def _skill_params(self, unit_id: str, skill_type: str) -> list:
        variant = (self.unit_defs.get(unit_id) or {}).get("variant") or {}
        skill = next((sk for sk in (variant.get("skills") or {}).values() if sk.get("type") == skill_type), None)
        if not skill:
            return []
        level = self._skill_level(unit_id, skill_type)
        all_params = skill.get("params") or []
        return all_params[min(max(level, 1), len(all_params)) - 1] if all_params else []

    def _passive_allowed(self, owner_state: UnitState, passive: dict, actor: UnitState, action: SimAction) -> bool:
        if int(passive.get("eidolon_min") or 0) > self._eidolon(owner_state.unit_id):
            return False
        cond = passive.get("condition") or {}
        ctype = str(cond.get("type") or "")
        if not ctype:
            return True
        if ctype == "resource_at_least":
            return float(owner_state.resources.get(str(cond.get("resource_id")), 0.0)) + EPS >= float(cond.get("value", 0.0))
        if ctype == "eidolon_min":
            return self._eidolon(owner_state.unit_id) >= int(cond.get("value") or 0)
        if ctype == "has_status":
            target = actor if cond.get("on") == "attacker" else owner_state
            return any(st.status_id == str(cond.get("status_id")) for st in target.statuses)
        if ctype == "hp_pct_gte":
            return owner_state.max_hp > 0 and owner_state.hp / owner_state.max_hp >= float(cond.get("value", 0.0))
        return False

    def _additional_damage(self, owner: UnitState, actor: UnitState, op: dict, action: SimAction,
                           outcome: dict) -> None:
        status_id = str(op.get("status_id") or "char:1202:blessing")
        sources: list[tuple[UnitState, float]] = []
        if op.get("source") == "attacker":
            holder = actor
            st = next((x for x in holder.statuses if x.status_id == status_id), None)
            if st is not None:
                sources.append((holder, float(st.magnitude)))
        elif op.get("source") == "blessed_ally":
            for ally in self.state.units:
                if not ally.alive:
                    continue
                st = next((x for x in ally.statuses if x.status_id == status_id), None)
                if st is not None:
                    p = self._skill_params(owner.unit_id, str(op.get("ratio_skill_type") or "talent"))
                    idx = int(op.get("ratio_param", 0)) if op.get("ratio_param") is not None else 0
                    ratio = float(p[idx]) if idx < len(p) else 0.0
                    sources.append((ally, ratio))
        if not sources:
            return
        targets = [self._enemy(tid) for tid in action.target_ids if any(e.enemy_id == tid for e in self.state.enemies if e.alive)]
        if not targets:
            targets = [e for e in self.state.enemies if e.alive][:1]
        for holder, ratio in sources:
            factor = 1.0
            for rule in op.get("eidolon_factor") or []:
                if self._eidolon(owner.unit_id) >= int(rule.get("eidolon_min") or 0):
                    factor *= float(rule.get("factor", 1.0))
            for inst, target in enumerate(targets):
                packet = self.damage_engine.compute(
                    self.state, attacker_id=holder.unit_id, target_id=target.enemy_id,
                    skill_id=f"additional:{op.get('reason') or status_id}", element=str(op.get("element") or "lightning"),
                    multiplier=ratio * factor, scaling_stat=str(op.get("scaling_stat") or "attack"),
                    tags=["additional_damage", str(op.get("reason") or "")],
                    event_key=f"additional|{self._step}|{owner.unit_id}|{holder.unit_id}|{inst}",
                )
                self.damage_engine.apply(self.state, packet)
                outcome["damage_delta"] += packet.dealt_damage
                outcome["log"].append({"op": "additional_damage", "source_id": holder.unit_id, "target_id": target.enemy_id,
                                       "damage": packet.dealt_damage, "packet": packet.to_dict(), "reason": op.get("reason") or status_id})
        outcome["notes"].append("additional_damage")

    def _trigger_attack_passives(self, actor: UnitState, action: SimAction, target_ids: list[str]) -> dict:
        """Data-driven passives (additional_damage/follow_up) triggered after a damaging attack."""
        out = {"notes": [], "log": [], "damage_delta": 0.0}
        for owner_state in list(self.state.units):
            if not owner_state.alive:
                continue
            for passive in self._all_passives(owner_state):
                trigger = str(passive.get("trigger") or "")
                if trigger == "after_attack_self" and owner_state.unit_id != actor.unit_id:
                    continue
                if trigger not in ("after_attack_any", "after_attack_self"):
                    continue
                if not self._passive_allowed(owner_state, passive, actor, action):
                    continue
                for op in passive.get("effects") or []:
                    kind = str(op.get("op") or "")
                    if kind == "additional_damage":
                        self._additional_damage(owner_state, actor, op, action, out)
                    elif kind == "follow_up":
                        self._pending_followups.append((owner_state.unit_id, passive))
                        out["notes"].append(f"follow_up_queued:{passive.get('passive_id')}")
        return out

    def _run_trigger_passives(self, trigger: str, actor: UnitState) -> dict:
        """Run self-scoped event passives (battle_start/turn_start_self/after_skill_self)."""
        out = {"notes": [], "log": [], "damage_delta": 0.0}
        for owner_state in list(self.state.units):
            if not owner_state.alive or owner_state.unit_id != actor.unit_id:
                continue
            for passive in self._all_passives(owner_state):
                if str(passive.get("trigger") or "") != trigger:
                    continue
                if not self._passive_allowed(owner_state, passive, actor, SimAction(actor.unit_id, "passive")):
                    continue
                limit = passive.get("max_triggers_per_turn")
                count_key = f"trigger:{owner_state.unit_id}:{passive.get('passive_id')}"
                if limit is not None and int(owner_state.resources.get(count_key, 0) or 0) >= int(limit):
                    out["log"].append({"op": "trigger_limit_skipped", "passive_id": passive.get("passive_id"), "count_key": count_key})
                    continue
                cd_id = passive.get("cooldown_id")
                if cd_id and float(owner_state.cooldowns.get(str(cd_id), 0.0)) > 0:
                    out["log"].append({"op": "cooldown_skipped", "cooldown_id": cd_id, "remaining": owner_state.cooldowns.get(cd_id)})
                    continue
                part = self.effect_interpreter.apply(
                    self, actor, list(passive.get("effects") or []), SimAction(actor.unit_id, "passive"), params=[],
                    source_id=str(passive.get("passive_id") or trigger), event_key=f"passive|{self._step}|{trigger}|{owner_state.unit_id}",
                )
                out["notes"].extend(part.get("notes") or []); out["log"].extend(part.get("log") or [])
                out["damage_delta"] += float(part.get("damage_delta") or 0.0)
                if limit is not None:
                    owner_state.resources[count_key] = float(owner_state.resources.get(count_key, 0.0)) + 1.0
                if cd_id and any(x.get("op") == "proc" and x.get("success") for x in (part.get("log") or [])):
                    owner_state.cooldowns[str(cd_id)] = float(passive.get("cooldown_turns", 1)) + 1.0  # current turn end decrements; leaves N for next turns
        return out

    def _run_ultimate_passives(self, caster: UnitState) -> dict:
        out = {"notes": [], "log": [], "damage_delta": 0.0}
        for owner_state in list(self.state.units):
            if not owner_state.alive:
                continue
            for passive in self._all_passives(owner_state):
                if str(passive.get("trigger") or "") != "after_ultimate_any":
                    continue
                if not self._passive_allowed(owner_state, passive, caster, SimAction(caster.unit_id, "ultimate")):
                    continue
                action = SimAction(owner_state.unit_id, "passive", (caster.unit_id,))
                part = self.effect_interpreter.apply(self, owner_state, list(passive.get("effects") or []), action, params=[],
                    source_id=str(passive.get("passive_id") or "ultimate_passive"), event_key=f"ultimate_passive|{self._step}|{owner_state.unit_id}|{caster.unit_id}")
                out["notes"].extend(part.get("notes") or []); out["log"].extend(part.get("log") or []); out["damage_delta"] += float(part.get("damage_delta") or 0.0)
        return out

    def _run_kill_passives(self, killer: UnitState) -> dict:
        out = {"notes": [], "log": [], "damage_delta": 0.0}
        for owner_state in list(self.state.units):
            if not owner_state.alive:
                continue
            for passive in self._all_passives(owner_state):
                if str(passive.get("trigger") or "") != "on_kill":
                    continue
                if not self._passive_allowed(owner_state, passive, killer, SimAction(killer.unit_id, "attack")):
                    continue
                limit = passive.get("max_triggers_per_turn")
                key = f"trigger:{owner_state.unit_id}:{passive.get('passive_id')}"
                if limit is not None and int(owner_state.resources.get(key, 0) or 0) >= int(limit):
                    out["log"].append({"op": "trigger_limit_skipped", "passive_id": passive.get("passive_id"), "count_key": key}); continue
                action = SimAction(owner_state.unit_id, "passive", (killer.unit_id,))
                part = self.effect_interpreter.apply(self, owner_state, list(passive.get("effects") or []), action, params=[],
                    source_id=str(passive.get("passive_id") or "on_kill"), event_key=f"on_kill|{self._step}|{owner_state.unit_id}|{killer.unit_id}")
                out["notes"].extend(part.get("notes") or []); out["log"].extend(part.get("log") or []); out["damage_delta"] += float(part.get("damage_delta") or 0.0)
                if limit is not None:
                    owner_state.resources[key] = float(owner_state.resources.get(key, 0.0)) + 1.0
        return out

    def _consume_pending_next_ally(self, unit: UnitState) -> dict:
        out = {"notes": [], "log": [], "damage_delta": 0.0}
        pending_map = self.state.global_resources.get("pending_next_ally")
        if not isinstance(pending_map, dict):
            return out
        for src in [k for k in list(pending_map.keys()) if str(k) != unit.unit_id]:
            pending = pending_map.pop(src)
            unit.statuses.append(StatusState(status_id="stat:damage_bonus", source_id=f"lc:23003:{src}", stacks=1, remaining=1.0, duration_unit="turn", tick_target_id=unit.unit_id, magnitude=float(pending.get("bonus") or 0.0)))
            out["log"].append({"op": "pending_next_ally_consumed", "target_id": unit.unit_id, "source": src, "bonus": float(pending.get("bonus") or 0.0)})
        if not pending_map:
            self.state.global_resources.pop("pending_next_ally", None)
        return out

    def _flush_pending_followups(self) -> None:
        while self._pending_followups:
            owner_id, passive = self._pending_followups.pop(0)
            owner = self._unit(owner_id)
            if not owner.alive or not self._passive_allowed(owner, passive, owner, None):
                continue
            skill_type = "talent"
            for op in passive.get("effects") or []:
                if op.get("op") == "follow_up":
                    skill_type = str(op.get("skill_type") or "talent")
            variant = (self.unit_defs.get(owner_id) or {}).get("variant") or {}
            skill = next((sk for sk in (variant.get("skills") or {}).values() if sk.get("type") == skill_type), None)
            if skill is None:
                continue
            if self.search_mode:
                before = {"enemies": [{"enemy_id": e.enemy_id, "alive": e.alive} for e in self.state.enemies]}
            else:
                before = self.state.snapshot()
            params = self._skill_params(owner_id, skill_type)
            action = SimAction(owner_id, "follow_up", ())
            part = self.effect_interpreter.apply(
                self, owner, list(skill.get("effects") or []), action, params=params,
                source_id=str(skill.get("skill_id") or ""), event_key=f"followup|{self._step}|{passive.get('passive_id')}",
            )
            for key, value in (passive.get("consume_resources") or {}).items():
                new = max(0.0, float(owner.resources.get(key, 0.0)) - float(value))
                if new == 0:
                    owner.resources.pop(key, None)
                else:
                    owner.resources[key] = new
            follow_hits = sum(1 for e in (part.get("log") or []) if e.get("op") == "damage" and "follow_up" in (e.get("packet") or {}).get("tags", []))
            if follow_hits:
                self._passive_stacks_multiplier = follow_hits
                stack_out = self._run_trigger_passives("after_follow_up_self", owner)
                part["notes"] = list(part.get("notes") or []) + list(stack_out.get("notes") or [])
                part["log"] = list(part.get("log") or []) + list(stack_out.get("log") or [])
            self._damage_cumulative += float(part.get("damage_delta") or 0.0)
            rec = self._record(before, actor_id=owner_id, actor_name=owner.name, action_type="follow_up", target_ids=[], checks=[f"follow_up_trigger:{passive.get('passive_id')}"],
                               note="; ".join(part.get("notes") or []), damage_delta=float(part.get("damage_delta") or 0.0), effect_log=part.get("log") or [])
            # Follow-up damage itself can trigger additional-damage passives (e.g. blessing), but never consumes a turn/AP.
            if any(e.get("op") == "damage" for e in (part.get("log") or [])):
                extra = self._trigger_attack_passives(owner, action, [])
                if extra.get("damage_delta"):
                    self._damage_cumulative += float(extra["damage_delta"])
                    # appended to the same follow-up record for visibility
                    rec.effect_log.extend(extra.get("log") or [])
                    rec.damage_delta += float(extra["damage_delta"])
                    rec.damage_cumulative = self._damage_cumulative
                    rec.state_after_hash = self.state.state_hash()
                    rec.state_after = self.state.snapshot()
            # follow-up is an immediate extra action: intentionally no advance_time / no _finish_turn / no AP reset.

    # ------------------------------------------------------------------ turn/status ticks
    def _tick_turn_statuses(self, owner_id: str) -> None:
        for owner in [*self.state.units, *self.state.enemies, *self.state.summons]:
            kept: list[StatusState] = []
            for st in owner.statuses:
                if st.duration_unit == "turn" and (st.tick_target_id or owner_id) == owner_id:
                    st.remaining = float(st.remaining) - 1.0
                    if st.remaining > EPS:
                        kept.append(st)
                else:
                    kept.append(st)
            owner.statuses = kept
            self._recalc_speed(owner)

    def _tick_actor_cooldowns(self, owner_id: str) -> None:
        for owner in [*self.state.units, *self.state.enemies, *self.state.summons]:
            if getattr(owner, "unit_id", None) == owner_id or getattr(owner, "enemy_id", None) == owner_id or getattr(owner, "summon_id", None) == owner_id:
                kept: dict[str, float] = {}
                for k, v in owner.cooldowns.items():
                    nv = float(v) - 1.0
                    if nv > EPS:
                        kept[k] = nv
                owner.cooldowns = kept
                break

    def _finish_turn(self, actor_id: str) -> None:
        self._tick_turn_statuses(actor_id)
        self._tick_actor_cooldowns(actor_id)

    # ------------------------------------------------------------------ execution
    def _flat_buffs(self, snapshot: dict) -> list[dict]:
        out = []
        for group in ("units", "enemies", "summons"):
            for owner in snapshot.get(group, []):
                oid = owner.get("unit_id") or owner.get("enemy_id") or owner.get("summon_id")
                for st in owner.get("statuses", []):
                    out.append({"owner_id": oid, **st})
        return out

    def _record(self, before_snapshot: dict, *, actor_id: str, actor_name: str, action_type: str,
                target_ids: list[str], checks: list[str], note: str = "", damage_delta: float = 0.0,
                effect_log: Optional[list] = None) -> ActionRecord:
        if self.search_mode:
            rec = ActionRecord(step=self._step, av=_round_av(self.state.now_av), actor_id=actor_id, actor_name=actor_name,
                               action_type=action_type, target_ids=list(target_ids),
                               damage_delta=float(damage_delta), damage_cumulative=float(self._damage_cumulative),
                               selected_by="search", note="")
            self._step += 1
            return rec
        after = self.state.snapshot()
        before_energy = {u["unit_id"]: u["energy"] for u in before_snapshot.get("units", [])}
        after_energy = {u["unit_id"]: u["energy"] for u in after.get("units", [])}
        rec = ActionRecord(
            step=self._step, av=_round_av(self.state.now_av), actor_id=actor_id, actor_name=actor_name,
            action_type=action_type, target_ids=list(target_ids),
            state_before_hash=before_snapshot.get("state_hash", ""), state_after_hash=after.get("state_hash", ""),
            state_before=before_snapshot, state_after=after, legality_checks=list(checks),
            damage_delta=float(damage_delta), damage_cumulative=float(self._damage_cumulative),
            sp_before=float(before_snapshot.get("skill_points", 0.0)), sp_after=float(after.get("skill_points", 0.0)),
            energy_before=before_energy, energy_after=after_energy,
            buffs_before=self._flat_buffs(before_snapshot), buffs_after=self._flat_buffs(after),
            selected_by="scripted" if action_type != "enemy_action" else "enemy_data", note=note,
            effect_log=list(effect_log or []),
        )
        # Runtime invariant: every record's AV must be exactly the simulator's queue-derived clock.
        assert rec.av == _round_av(self.state.now_av), "AV must come from BattleSimulator.now_av"
        self.timeline.append(rec)
        self._step += 1
        return rec

    def execute_action(self, action: SimAction) -> ActionRecord:
        checks = self.validate_action(action)
        if self.search_mode:
            before = {"enemies": [{"enemy_id": e.enemy_id, "alive": e.alive} for e in self.state.enemies]}
        else:
            before = self.state.snapshot()
        notes: list[str] = []
        target_ids = list(action.target_ids)

        if action.action_type == "enemy_action":
            enemy = self._enemy(action.actor_id)
            nxt = self.next_actor()
            # validate_action already proved next actor is this enemy.
            self.advance_time(nxt.wait_av)
            enemy.action_points -= ACTION_POINTS_GOAL
            if abs(enemy.action_points) < EPS:
                enemy.action_points = 0.0
            notes.append("enemy action (stage1: timing only; damage deferred to DamageEngine)")
            self._finish_turn(enemy.enemy_id)
            return self._record(before, actor_id=enemy.enemy_id, actor_name=enemy.name, action_type="enemy_action",
                                target_ids=target_ids, checks=checks, note="; ".join(notes))

        unit = self._unit(action.actor_id)
        if action.action_type == "ultimate":
            # Ultimate: immediate, consumes energy, does not advance the queue or tick turn durations.
            skill = self._skill(unit.unit_id, "ultimate", action.skill_id)
            assert skill is not None
            cost = float(skill.get("energy_cost") or 0.0)
            unit.energy = max(0.0, unit.energy - cost)
            sp_cost = float(skill.get("sp_cost") or 0.0)
            sp_gain = float(skill.get("sp_gain") or 0.0)
            self.state.skill_points = min(self.state.skill_points_max, max(0.0, self.state.skill_points - sp_cost + sp_gain))
            outcome = self._apply_effects(unit, skill, action)
            gear_outcome = self._apply_gear_passive("ultimate", unit)
            outcome["notes"] = list(outcome.get("notes") or []) + list(gear_outcome.get("notes") or [])
            outcome["log"] = list(outcome.get("log") or []) + list(gear_outcome.get("log") or [])
            outcome["damage_delta"] = float(outcome.get("damage_delta") or 0.0) + float(gear_outcome.get("damage_delta") or 0.0)
            ult_passive = self._run_ultimate_passives(unit)
            outcome["notes"] = list(outcome.get("notes") or []) + list(ult_passive.get("notes") or [])
            outcome["log"] = list(outcome.get("log") or []) + list(ult_passive.get("log") or [])
            outcome["damage_delta"] = float(outcome.get("damage_delta") or 0.0) + float(ult_passive.get("damage_delta") or 0.0)
            if any(e.get("op") == "damage" for e in (outcome.get("log") or [])):
                passive = self._trigger_attack_passives(unit, action, target_ids)
                outcome["notes"] = list(outcome.get("notes") or []) + list(passive.get("notes") or [])
                outcome["log"] = list(outcome.get("log") or []) + list(passive.get("log") or [])
                outcome["damage_delta"] = float(outcome.get("damage_delta") or 0.0) + float(passive.get("damage_delta") or 0.0)
                killed = any(enemy_alive and not any(e.enemy_id == enemy_id and e.alive for e in self.state.enemies)
                             for enemy_id, enemy_alive in [(x.get("enemy_id"), x.get("alive")) for x in (before.get("enemies") or [])])
                if killed:
                    kill_out = self._run_kill_passives(unit)
                    outcome["notes"] += list(kill_out.get("notes") or [])
                    outcome["log"] += list(kill_out.get("log") or [])
            notes.extend(outcome.get("notes") or [])
            self._damage_cumulative += float(outcome.get("damage_delta") or 0.0)
            gain = float(skill.get("energy_gain") or 0.0) * self._energy_regen(unit.unit_id)
            unit.energy = min(unit.energy_max, unit.energy + gain) if unit.energy_max > 0 else unit.energy + gain
            notes.append(f"ultimate_executed:{skill.get('skill_id')}")
            rec = self._record(before, actor_id=unit.unit_id, actor_name=unit.name, action_type="ultimate",
                               target_ids=target_ids, checks=checks, note="; ".join(notes),
                               damage_delta=float(outcome.get("damage_delta") or 0.0), effect_log=outcome.get("log"))
            self._flush_pending_followups()
            return rec

        nxt = self.next_actor()
        if nxt.actor_type != "unit" or nxt.actor_id != unit.unit_id:
            raise ActionRejected(f"unit {unit.unit_id} is not the next actor")
        self.advance_time(nxt.wait_av)
        unit.action_points -= ACTION_POINTS_GOAL
        if abs(unit.action_points) < EPS:
            unit.action_points = 0.0
        for _key in [k for k in unit.resources if str(k).startswith("trigger:")]:
            unit.resources.pop(_key, None)
        pending_outcome = self._consume_pending_next_ally(unit)
        pre_outcome = self._run_trigger_passives("turn_start_self", unit)
        pre_outcome["log"] = list(pending_outcome.get("log") or []) + list(pre_outcome.get("log") or [])
        if action.action_type == "wait":
            notes.append("wait")
            notes.extend(pre_outcome.get("notes") or [])
            self._finish_turn(unit.unit_id)
            return self._record(before, actor_id=unit.unit_id, actor_name=unit.name, action_type="wait",
                                target_ids=target_ids, checks=checks, note="; ".join(notes),
                                effect_log=pre_outcome.get("log"))

        skill = self._skill(unit.unit_id, action.action_type, action.skill_id)
        assert skill is not None
        sp_cost = float(skill.get("sp_cost") or 0.0)
        sp_gain = float(skill.get("sp_gain") or 0.0)
        self.state.skill_points = min(self.state.skill_points_max, max(0.0, self.state.skill_points - sp_cost + sp_gain))
        outcome = self._apply_effects(unit, skill, action)
        outcome["log"] = list(pre_outcome.get("log") or []) + list(outcome.get("log") or [])
        outcome["notes"] = list(pre_outcome.get("notes") or []) + list(outcome.get("notes") or [])
        if action.action_type == "skill":
            skill_passive = self._run_trigger_passives("after_skill_self", unit)
            outcome["log"] += list(skill_passive.get("log") or [])
            outcome["notes"] += list(skill_passive.get("notes") or [])
            outcome["damage_delta"] = float(outcome.get("damage_delta") or 0.0) + float(skill_passive.get("damage_delta") or 0.0)
        if any(e.get("op") == "damage" for e in (outcome.get("log") or [])):
            passive = self._trigger_attack_passives(unit, action, target_ids)
            outcome["notes"] = list(outcome.get("notes") or []) + list(passive.get("notes") or [])
            outcome["log"] = list(outcome.get("log") or []) + list(passive.get("log") or [])
            outcome["damage_delta"] = float(outcome.get("damage_delta") or 0.0) + float(passive.get("damage_delta") or 0.0)
            killed = any(enemy_alive and not any(e.enemy_id == enemy_id and e.alive for e in self.state.enemies) for enemy_id, enemy_alive in [(x.get("enemy_id"), x.get("alive")) for x in (before.get("enemies") or [])])
            if killed:
                kill_out = self._run_kill_passives(unit)
                outcome["notes"] += list(kill_out.get("notes") or []); outcome["log"] += list(kill_out.get("log") or [])
        notes.extend(outcome.get("notes") or [])
        self._damage_cumulative += float(outcome.get("damage_delta") or 0.0)
        gain = float(skill.get("energy_gain") or 0.0) * self._energy_regen(unit.unit_id)
        unit.energy = min(unit.energy_max, unit.energy + gain) if unit.energy_max > 0 else unit.energy + gain
        notes.append(f"{action.action_type}_executed:{skill.get('skill_id')}")
        self._finish_turn(unit.unit_id)
        rec = self._record(before, actor_id=unit.unit_id, actor_name=unit.name, action_type=action.action_type,
                           target_ids=target_ids, checks=checks, note="; ".join(notes),
                           damage_delta=float(outcome.get("damage_delta") or 0.0), effect_log=outcome.get("log"))
        self._flush_pending_followups()
        return rec

    def clone(self) -> "BattleSimulator":
        """Deep-copy semantic state + independent engine for search branches."""
        engine = DamageEngine(stats_by_unit={uid: cfg.stats for uid, cfg in self.unit_configs.items()},
                              crit_model=self.damage_engine.crit_model, seed=self.damage_engine.seed)
        new = BattleSimulator(self.state.clone(), self.unit_defs, self.enemy_defs, self.unit_configs,
                              damage_engine=engine, gear_defs=self.gear_defs, relic_defs=self.relic_defs)
        new.timeline = list(self.timeline)
        new.unmodeled_effects = list(self.unmodeled_effects)
        new._step = self._step
        new._damage_cumulative = self._damage_cumulative
        new._pending_followups = list(self._pending_followups)
        new.search_mode = self.search_mode
        return new

    def end_window(self) -> dict:

        self.state.global_resources.pop("pending_next_ally", None)
        return self.state.snapshot()


class MissingCharacterError(SimulationError):
    pass
