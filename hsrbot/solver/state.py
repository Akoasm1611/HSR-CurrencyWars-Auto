# -*- coding: utf-8 -*-
"""可验证的状态表示与规范化哈希（阶段 0+1）。

哈希原则：
- 只包含游戏语义状态，不包含内部容器类型/插入顺序/注释/UI 临时字段；
- 数值按语义精度量化（资源/HP/能量 4 位，AV/行动点/速度/持续时间 6 位）；
- 状态列表按稳定键排序；相同 status 的重复条目合并为层数；
- 0 冷却/0 资源视为“不存在”，与缺省等价；
- 任何影响后续合法性、伤害或行动顺序的字段都必须进入 canonical_payload。

该哈希将用于 exact 搜索的 memo/visited、状态等价优化与缓存键。
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from .schema import STATE_SNAPSHOT_VERSION

AV_DECIMALS = 6
VALUE_DECIMALS = 4


def _num(value: Any, decimals: int) -> float:
    try:
        number = float(value)
    except Exception:
        number = 0.0
    if number == 0:
        return 0.0
    return round(number, decimals)


def _quantize_mapping(mapping: dict | None, decimals: int = AV_DECIMALS, drop_zero: bool = True) -> dict:
    out: dict[str, float] = {}
    for key in sorted((mapping or {}).keys(), key=str):
        val = _num((mapping or {})[key], decimals)
        if drop_zero and val == 0:
            continue
        out[str(key)] = val
    return out


@dataclass
class StatusState:
    """一层 status 实例；同 status_id/source/剩余时间/计时单位合并 stacks。"""

    status_id: str
    source_id: str = ""
    stacks: int = 1
    remaining: float = 0.0
    duration_unit: str = "turn"         # turn | av | permanent
    tick_target_id: str = ""               # 回合计时由谁的回合结束递减；空=持有者
    magnitude: float = 0.0                 # 状态数值（按 status_id 约定：百分比/小数/层数值）；语义状态的一部分

    def canonical(self, owner_id: str) -> dict:
        unit = self.duration_unit if self.duration_unit in ("turn", "av", "permanent") else "turn"
        remaining = _num(self.remaining, AV_DECIMALS) if unit == "av" else _num(self.remaining, AV_DECIMALS)
        return {
            "status_id": str(self.status_id),
            "source_id": str(self.source_id),
            "stacks": int(self.stacks),
            "remaining": remaining,
            "duration_unit": unit,
            "tick_target_id": str(self.tick_target_id or owner_id),
            "magnitude": _num(self.magnitude, AV_DECIMALS),
        }


def _clone_status(s: StatusState) -> StatusState:
    return StatusState(s.status_id, s.source_id, s.stacks, s.remaining, s.duration_unit, s.tick_target_id, s.magnitude)


@dataclass
class UnitState:
    unit_id: str
    name: str = ""
    hp: float = 1.0
    max_hp: float = 1.0
    energy: float = 0.0
    energy_max: float = 0.0
    speed: float = 100.0
    base_speed: float = 0.0
    action_points: float = 0.0
    alive: bool = True
    statuses: list[StatusState] = field(default_factory=list)
    cooldowns: dict[str, float] = field(default_factory=dict)
    resources: dict[str, float] = field(default_factory=dict)
    source: dict[str, str] = field(default_factory=dict)   # not part of state hash

    def __post_init__(self):
        if self.base_speed <= 0:
            self.base_speed = self.speed

    def clone(self) -> "UnitState":
        return UnitState(self.unit_id, self.name, self.hp, self.max_hp, self.energy, self.energy_max, self.speed,
                         self.base_speed, self.action_points, self.alive, [_clone_status(x) for x in self.statuses],
                         dict(self.cooldowns), dict(self.resources), dict(self.source))

    def canonical(self) -> dict:
        return {
            "unit_id": str(self.unit_id),
            "alive": bool(self.alive),
            "hp": _num(self.hp, VALUE_DECIMALS),
            "max_hp": _num(self.max_hp, VALUE_DECIMALS),
            "energy": _num(self.energy, VALUE_DECIMALS),
            "energy_max": _num(self.energy_max, VALUE_DECIMALS),
            "speed": _num(self.speed, AV_DECIMALS),
            "base_speed": _num(self.base_speed, AV_DECIMALS),
            "action_points": _num(self.action_points, AV_DECIMALS),
            "statuses": _statuses_canonical(self.statuses, self.unit_id),
            "cooldowns": _quantize_mapping(self.cooldowns, AV_DECIMALS),
            "resources": _quantize_mapping(self.resources, VALUE_DECIMALS),
        }


@dataclass
class EnemyState:
    enemy_id: str
    name: str = ""
    hp: float = 1.0
    max_hp: float = 1.0
    defense: float = 0.0
    resistances: dict[str, float] = field(default_factory=dict)
    weakness: list[str] = field(default_factory=list)
    toughness: float = 0.0
    toughness_max: float = 0.0
    speed: float = 100.0
    base_speed: float = 0.0
    level: int = 0
    action_points: float = 0.0
    phase: str = "phase1"
    alive: bool = True
    statuses: list[StatusState] = field(default_factory=list)
    cooldowns: dict[str, float] = field(default_factory=dict)
    resources: dict[str, float] = field(default_factory=dict)
    source: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        if self.base_speed <= 0:
            self.base_speed = self.speed

    def clone(self) -> "EnemyState":
        return EnemyState(self.enemy_id, self.name, self.hp, self.max_hp, self.defense, dict(self.resistances),
                          list(self.weakness), self.toughness, self.toughness_max, self.speed, self.base_speed,
                          self.level, self.action_points, self.phase, self.alive,
                          [_clone_status(x) for x in self.statuses], dict(self.cooldowns), dict(self.resources), dict(self.source))

    def canonical(self) -> dict:
        return {
            "enemy_id": str(self.enemy_id),
            "alive": bool(self.alive),
            "hp": _num(self.hp, VALUE_DECIMALS),
            "max_hp": _num(self.max_hp, VALUE_DECIMALS),
            "defense": _num(self.defense, VALUE_DECIMALS),
            "resistances": _quantize_mapping(self.resistances, VALUE_DECIMALS),
            "weakness": sorted(str(x) for x in self.weakness),
            "toughness": _num(self.toughness, VALUE_DECIMALS),
            "toughness_max": _num(self.toughness_max, VALUE_DECIMALS),
            "speed": _num(self.speed, AV_DECIMALS),
            "base_speed": _num(self.base_speed, AV_DECIMALS),
            "level": int(self.level),
            "action_points": _num(self.action_points, AV_DECIMALS),
            "phase": str(self.phase),
            "statuses": _statuses_canonical(self.statuses, self.enemy_id),
            "cooldowns": _quantize_mapping(self.cooldowns, AV_DECIMALS),
            "resources": _quantize_mapping(self.resources, VALUE_DECIMALS),
        }


@dataclass
class SummonState:
    summon_id: str
    owner_id: str = ""
    name: str = ""
    hp: float = 1.0
    max_hp: float = 1.0
    speed: float = 100.0
    action_points: float = 0.0
    active: bool = True
    statuses: list[StatusState] = field(default_factory=list)
    cooldowns: dict[str, float] = field(default_factory=dict)
    resources: dict[str, float] = field(default_factory=dict)

    def clone(self) -> "SummonState":
        return SummonState(self.summon_id, self.owner_id, self.name, self.hp, self.max_hp, self.speed, self.action_points,
                           self.active, [_clone_status(x) for x in self.statuses], dict(self.cooldowns), dict(self.resources))

    def canonical(self) -> dict:
        return {
            "summon_id": str(self.summon_id),
            "owner_id": str(self.owner_id),
            "active": bool(self.active),
            "hp": _num(self.hp, VALUE_DECIMALS),
            "max_hp": _num(self.max_hp, VALUE_DECIMALS),
            "speed": _num(self.speed, AV_DECIMALS),
            "action_points": _num(self.action_points, AV_DECIMALS),
            "statuses": _statuses_canonical(self.statuses, self.summon_id),
            "cooldowns": _quantize_mapping(self.cooldowns, AV_DECIMALS),
            "resources": _quantize_mapping(self.resources, VALUE_DECIMALS),
        }


def _statuses_canonical(statuses: list[StatusState], owner_id: str) -> list[dict]:
    """Merge same status stacks, normalize numeric durations, sort by stable semantic key."""
    merged: dict[tuple, dict] = {}
    for status in statuses or []:
        item = status.canonical(owner_id)
        if item["stacks"] <= 0:
            continue
        key = (
            item["status_id"], item["source_id"], item["duration_unit"],
            item["remaining"], item["tick_target_id"], item["magnitude"],
        )
        if key in merged:
            merged[key]["stacks"] += item["stacks"]
        else:
            merged[key] = item
    return [merged[k] for k in sorted(merged.keys())]


@dataclass
class BattleState:
    now_av: float = 0.0
    skill_points: float = 3.0
    skill_points_max: float = 5.0
    units: list[UnitState] = field(default_factory=list)
    enemies: list[EnemyState] = field(default_factory=list)
    summons: list[SummonState] = field(default_factory=list)
    global_resources: dict[str, float] = field(default_factory=dict)

    def canonical_payload(self) -> dict:
        """JSON-serializable canonical representation (the object hashed/exported)."""
        return {
            "now_av": _num(self.now_av, AV_DECIMALS),
            "skill_points": _num(self.skill_points, VALUE_DECIMALS),
            "skill_points_max": _num(self.skill_points_max, VALUE_DECIMALS),
            "units": sorted((u.canonical() for u in self.units), key=lambda d: d["unit_id"]),
            "enemies": sorted((e.canonical() for e in self.enemies), key=lambda d: d["enemy_id"]),
            "summons": sorted((s.canonical() for s in self.summons if s.active), key=lambda d: d["summon_id"]),
            "global_resources": _quantize_mapping(self.global_resources, VALUE_DECIMALS),
        }

    def state_hash(self) -> str:
        raw = json.dumps(self.canonical_payload(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def snapshot(self) -> dict:
        payload = self.canonical_payload()
        return {"snapshot_version": STATE_SNAPSHOT_VERSION, "state_hash": self.state_hash(), **payload}

    def clone(self) -> "BattleState":
        # Manual structural copy: avoids deepcopy walking dataclass metadata / shared defs / class instances.
        return BattleState(self.now_av, self.skill_points, self.skill_points_max,
                           [u.clone() for u in self.units], [e.clone() for e in self.enemies],
                           [s.clone() for s in self.summons], copy.deepcopy(self.global_resources))
