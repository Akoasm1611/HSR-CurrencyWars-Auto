# -*- coding: utf-8 -*-
"""阶段 2 直伤伤害引擎（独立乘区、期望/固定暴击双路径）。

公式（常规直伤）：
  base = scaling_stat_value × multiplier
  damage_bonus_area = 1 + Σdamage_bonus（含元素增伤）
  crit_area = 1 + crit_rate × crit_damage（expected）
            或 1 + crit_damage（fixed 暴击命中）/ 1（fixed 未暴击）
  vulnerability_area = 1 + Σdamage_taken（易伤）
  resistance_area = 1 − (resistance − resistance_penetration)
  defense_area = (200+10×attacker_level) /
                 [(200+10×attacker_level) + (200+10×enemy_level)×(1−def_reduction)×(1−def_ignore)]
  damage_reduction_area = 1 − damage_reduction
  final = base × damage_bonus × crit × vulnerability × resistance × defense × damage_reduction

各乘区独立相乘，不混合加总；暴击 expected 与 fixed 是两个独立代码路径。
第一里程碑只实现 direct；dot/break/elation/memoria 等特殊体系抛 SpecialDamageNotModeled，由上层记入 unmodeled。
"""
from __future__ import annotations

import hashlib
import math
import random
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

DIRECT = "direct"
SPECIAL_DAMAGE_TYPES = {"dot", "break", "super_break", "elation", "memoria", "additional", "true", "other"}

_ELEMENT_STAT_NAMES = {
    "fire": "火属性伤害提高", "ice": "冰属性伤害提高", "wind": "风属性伤害提高", "lightning": "雷属性伤害提高",
    "physical": "物理属性伤害提高", "quantum": "量子属性伤害提高", "imaginary": "虚数属性伤害提高",
}


class DamageError(ValueError):
    pass


class SpecialDamageNotModeled(DamageError):
    """特殊伤害体系在第一里程碑不套用直伤公式；必须由上层列入 unmodeled。"""


@dataclass
class DamagePacket:
    attacker_id: str
    target_id: str
    skill_id: str
    element: str
    damage_type: str
    tags: list[str] = field(default_factory=list)
    scaling_stat: str = "attack"
    multiplier: float = 1.0
    attack_stat_value: float = 0.0
    base_damage: float = 0.0
    damage_bonus: float = 0.0
    damage_bonus_area: float = 1.0
    crit_model: str = "expected"
    crit_rate: float = 0.0
    crit_damage: float = 0.0
    crit_roll: Optional[float] = None
    crit_applied: Optional[bool] = None
    crit_area: float = 1.0
    vulnerability: float = 0.0
    vulnerability_area: float = 1.0
    resistance: float = 0.0
    resistance_penetration: float = 0.0
    resistance_area: float = 1.0
    defense_reduction: float = 0.0
    defense_ignore: float = 0.0
    defense_area: float = 1.0
    damage_reduction: float = 0.0
    damage_reduction_area: float = 1.0
    final_damage: float = 0.0
    dealt_damage: float = 0.0
    hp_before: float = 0.0
    hp_after: float = 0.0
    seed: Optional[int] = None

    def to_dict(self) -> dict:
        return asdict(self)


def _status_sum(actor: Any, status_id: str) -> float:
    total = 0.0
    for status in getattr(actor, "statuses", []) or []:
        if getattr(status, "status_id", "") == status_id:
            total += float(getattr(status, "magnitude", 0.0) or 0.0) * int(getattr(status, "stacks", 1) or 1)
    return total


class DamageEngine:
    def __init__(self, stats_by_unit: Optional[dict[str, dict]] = None, *, crit_model: str = "expected", seed: Optional[int] = None):
        if crit_model not in ("expected", "fixed"):
            raise DamageError("crit_model must be expected or fixed")
        if crit_model == "fixed" and seed is None:
            raise DamageError("fixed crit model requires a seed")
        self.stats_by_unit = {str(k): dict(v) for k, v in (stats_by_unit or {}).items()}
        self.crit_model = crit_model
        self.seed = seed
        self._rolls: dict[str, float] = {}

    @staticmethod
    def _find_unit(state: Any, unit_id: str) -> Any:
        for u in state.units:
            if u.unit_id == unit_id:
                return u
        raise DamageError(f"unknown attacker unit: {unit_id}")

    @staticmethod
    def _find_enemy(state: Any, enemy_id: str) -> Any:
        for e in state.enemies:
            if e.enemy_id == enemy_id:
                return e
        raise DamageError(f"unknown target enemy: {enemy_id}")

    def _crit(self, crit_rate: float, crit_damage: float, *, attacker_id: str, target_id: str, skill_id: str,
              event_key: str) -> tuple[float, Optional[float], Optional[bool]]:
        rate = max(0.0, min(1.0, crit_rate))
        if self.crit_model == "expected":
            return 1.0 + rate * crit_damage, None, None
        material = f"{self.seed}|{event_key}|{attacker_id}|{target_id}|{skill_id}"
        digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
        roll = random.Random(int(digest[:16], 16)).random()
        self._rolls[material] = roll
        applied = roll < rate
        return (1.0 + crit_damage) if applied else 1.0, roll, applied

    def compute(self, state: Any, *, attacker_id: str, target_id: str, skill_id: str = "", element: str = "physical",
                multiplier: float = 1.0, scaling_stat: str = "attack", damage_type: str = DIRECT,
                damage_bonus: float = 0.0, crit_rate: Optional[float] = None, crit_damage: Optional[float] = None,
                vulnerability: float = 0.0, resistance_penetration: float = 0.0, defense_reduction: float = 0.0,
                defense_ignore: float = 0.0, damage_reduction: float = 0.0, attacker_level: Optional[int] = None,
                tags: Optional[list[str]] = None, event_key: str = "") -> DamagePacket:
        if damage_type != DIRECT:
            raise SpecialDamageNotModeled(f"special damage system not modeled: {damage_type}")
        if multiplier < 0 or not math.isfinite(multiplier):
            raise DamageError("multiplier must be finite and >= 0")
        attacker = self._find_unit(state, attacker_id)
        target = self._find_enemy(state, target_id)
        stats = self.stats_by_unit.get(attacker_id, {})
        level = int(attacker_level or 80)
        # attack stat: base from account config stats, then independent status modifiers.
        if scaling_stat == "attack":
            base_stat = float(stats.get("attack", 0.0) or 0.0)
            per_enemy = _status_sum(attacker, "stat:attack_per_enemy")
            if per_enemy:
                alive_enemies = sum(1 for e in state.enemies if e.alive)
                base_stat *= (1.0 + _status_sum(attacker, "stat:attack_pct") + per_enemy * alive_enemies)
            else:
                base_stat *= (1.0 + _status_sum(attacker, "stat:attack_pct"))
            base_stat += _status_sum(attacker, "stat:attack_flat")
        elif scaling_stat == "hp":
            base_stat = float(attacker.max_hp or 0.0) * (1.0 + _status_sum(attacker, "stat:hp_pct"))
        elif scaling_stat == "defense":
            base_stat = float(stats.get("defense", 0.0) or 0.0) * (1.0 + _status_sum(attacker, "stat:defense_pct"))
        else:
            raise DamageError(f"unsupported scaling stat: {scaling_stat}")
        if scaling_stat == "attack" and base_stat <= 0:
            raise DamageError(f"missing numeric attack stat for {attacker_id}; do not default-fill")
        # damage bonus area (attacker): explicit + statuses + element damage bonus from account stats.
        bonus = float(damage_bonus) + _status_sum(attacker, "stat:damage_bonus")
        el_name = _ELEMENT_STAT_NAMES.get(str(element))
        if el_name:
            bonus += float(stats.get(el_name, 0.0) or 0.0)
        bonus += _status_sum(attacker, "stat:all_damage_bonus")
        # crit rate/damage: stats from account/gear (base + expected path). Explicit overrides allowed for tests.
        base_crit_rate = float(stats.get("crit_rate", 0.05) if crit_rate is None else crit_rate)
        base_crit_damage = float(stats.get("crit_damage", 0.5) if crit_damage is None else crit_damage)
        base_crit_rate += _status_sum(attacker, "stat:crit_rate")
        base_crit_damage += _status_sum(attacker, "stat:crit_damage")
        crit_area, roll, applied = self._crit(base_crit_rate, base_crit_damage, attacker_id=attacker_id,
                                              target_id=target_id, skill_id=skill_id, event_key=event_key)
        # vulnerability / target-side modifiers
        vuln = float(vulnerability) + _status_sum(target, "stat:damage_taken")
        res = float((target.resistances or {}).get(element, 0.0)) - float(resistance_penetration)
        res_area = 1.0 - res
        if res_area < 0:
            res_area = 0.0
        def_red = float(defense_reduction) + _status_sum(attacker, "stat:defense_reduction")
        def_ign = float(defense_ignore) + _status_sum(attacker, "stat:defense_ignore")
        def_red = max(0.0, min(1.0, def_red))
        def_ign = max(0.0, min(1.0, def_ign))
        attacker_term = 200.0 + 10.0 * level
        enemy_level = int(getattr(target, "level", 0) or 0)
        enemy_term = (200.0 + 10.0 * enemy_level) if enemy_level > 0 else float(getattr(target, "defense", 0.0) or 0.0)
        if enemy_term <= 0:
            raise DamageError("enemy defense/level missing; do not default-fill")
        denom = attacker_term + enemy_term * (1.0 - def_red) * (1.0 - def_ign)
        def_area = attacker_term / denom
        mitigation = max(0.0, min(1.0, float(damage_reduction) + _status_sum(target, "stat:damage_reduction")))
        red_area = 1.0 - mitigation
        base = base_stat * float(multiplier)
        final = base * (1.0 + bonus) * crit_area * (1.0 + vuln) * res_area * def_area * red_area
        hp_before = float(target.hp)
        return DamagePacket(
            attacker_id=attacker_id, target_id=target_id, skill_id=skill_id, element=element, damage_type=damage_type,
            tags=list(tags or []), scaling_stat=scaling_stat, multiplier=float(multiplier), attack_stat_value=base_stat,
            base_damage=base, damage_bonus=bonus, damage_bonus_area=1.0 + bonus, crit_model=self.crit_model,
            crit_rate=base_crit_rate, crit_damage=base_crit_damage, crit_roll=roll, crit_applied=applied,
            crit_area=crit_area, vulnerability=vuln, vulnerability_area=1.0 + vuln, resistance=float((target.resistances or {}).get(element, 0.0)),
            resistance_penetration=float(resistance_penetration), resistance_area=res_area, defense_reduction=def_red,
            defense_ignore=def_ign, defense_area=def_area, damage_reduction=mitigation, damage_reduction_area=red_area,
            final_damage=max(0.0, final), hp_before=hp_before, hp_after=hp_before, dealt_damage=0.0, seed=self.seed,
        )

    def apply(self, state: Any, packet: DamagePacket) -> DamagePacket:
        target = self._find_enemy(state, packet.target_id)
        before = float(target.hp)
        dealt = max(0.0, min(before, float(packet.final_damage)))
        target.hp = max(0.0, before - dealt)
        packet.dealt_damage = dealt
        packet.hp_after = target.hp
        if target.hp <= 0:
            target.alive = False
        return packet
