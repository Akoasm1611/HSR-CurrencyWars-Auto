# -*- coding: utf-8 -*-
"""阶段 0 数据层：全角色池 schema 的版本化数据读取 + 账号输入转换。

边界：
- 账号缓存（parse_profile/_normalize_character 输出）只用于填 SolverRequest.team；
- 机制/数值一律通过稳定 character_id / light_cone_id / relic_set_id 从数据表读取；
- 未知 ID/缺失字段/未支持机制进入 MissingField/unmodeled，绝不静默默认填值来支撑 optimal；
- 本模块只做数据读取/转换/校验，不做伤害/搜索，也不含任何角色名特判。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

from .schema import (
    CONTRACT_VERSION, EnemyConfig, InitialState, MissingField, ObjectiveSpec, RandomSpec,
    SolverLimits, SolverRequest, UnitConfig,
)

DATA_SCHEMA_SUPPORTED = "1.0.0"
DATA_FILES = ("characters.json", "light_cones.json", "relic_sets.json", "enemies.json", "statuses.json")
EXPECTED_KINDS = {
    "characters.json": "character", "light_cones.json": "light_cone", "relic_sets.json": "relic_set",
    "enemies.json": "enemy", "statuses.json": "status",
}

# 只做“显示字符串 → 数值”的统一解析；不改变业务语义。
_PERCENT_STATS = {
    "暴击率", "暴击伤害", "击破特攻", "效果命中", "效果抵抗", "能量恢复效率", "治疗量加成",
    "增伤", "火属性伤害提高", "雷属性伤害提高", "风属性伤害提高", "物理属性伤害提高",
    "冰属性伤害提高", "量子属性伤害提高", "虚数属性伤害提高", "受到的伤害降低",
}
_STAT_ALIASES = {
    "生命值": "hp", "攻击力": "attack", "防御力": "defense", "速度": "speed",
    "暴击率": "crit_rate", "暴击伤害": "crit_damage", "击破特攻": "break_effect",
    "效果命中": "effect_hit_rate", "效果抵抗": "effect_resist", "能量恢复效率": "energy_regen",
    "治疗量加成": "healing_bonus",
}


class DataError(ValueError):
    pass


def data_dir() -> Path:
    try:
        from ..config import RESOURCE_DIR
        frozen_dir = RESOURCE_DIR / "hsrbot" / "solver" / "data"
        if frozen_dir.is_dir():
            return frozen_dir
    except Exception:
        pass
    return Path(__file__).resolve().parent / "data"


def _numeric_from_display(display: Any, stat_name: str = "") -> Optional[float]:
    if display is None:
        return None
    text = str(display).strip().replace(",", "").replace("＋", "+").replace("−", "-")
    if not text or text in ("—", "-", "?"):
        return None
    is_percent = "%" in text or stat_name in _PERCENT_STATS
    text = text.replace("%", "").strip()
    # “3858+120”之类的基础+加成：只取最终值不可得时先保留总和并标记？阶段0中这类值录入为 None，由 caller 报缺失。
    if "+" in text or text.endswith("+") or text.startswith("+"):
        return None
    try:
        value = float(text)
    except Exception:
        return None
    return value / 100.0 if is_percent else value


def parse_account_stats(account_char: dict) -> tuple[dict[str, float], list[MissingField]]:
    """Convert normalized account stats[{name,display}] to numeric stats.

    Keys are canonical internal names where known; unknown stat names are kept verbatim so future
    damage-engine extensions can use them without silently dropping values.
    """
    stats: dict[str, float] = {}
    missing: list[MissingField] = []
    for item in account_char.get("stats") or []:
        name = str(item.get("name") or "")
        val = _numeric_from_display(item.get("display"), name)
        if val is None:
            missing.append(MissingField(f"team[].stats.{name}", "numeric_stat_conversion",
                                        f"无法把账号展示值 {item.get('display')!r} 解析为数值；依赖该属性的伤害/速度/充能计算不可用",
                                        "exact", "unparsable_display"))
            continue
        stats[_STAT_ALIASES.get(name, name)] = val
    if "speed" not in stats or stats.get("speed", 0) <= 0:
        missing.append(MissingField("team[].speed", "battle_simulator.action_value",
                                    "没有可用的速度数值，无法建立行动队列", "exact", "missing"))
    return stats, missing


class DataStore:
    """Versioned, read-only data repository. Rows are independent by stable ID."""

    def __init__(self, root: Optional[Path] = None):
        self.root = Path(root) if root else data_dir()
        self.headers: dict[str, dict] = {}
        self.records: dict[str, dict[str, dict]] = {}
        self.by_name: dict[str, dict[str, dict]] = {}
        self._load()

    def _load(self) -> None:
        for filename in DATA_FILES:
            path = self.root / filename
            if not path.is_file():
                raise DataError(f"missing solver data file: {filename}")
            data = json.loads(path.read_text(encoding="utf-8"))
            version = str(data.get("schema_version") or "")
            if version.split(".")[0] != DATA_SCHEMA_SUPPORTED.split(".")[0]:
                raise DataError(f"{filename}: unsupported schema major {version!r} (supported {DATA_SCHEMA_SUPPORTED})")
            if data.get("record_kind") != EXPECTED_KINDS[filename]:
                raise DataError(f"{filename}: record_kind {data.get('record_kind')!r} mismatch")
            self.headers[filename] = data
            self.records[filename] = dict(data.get("records") or {})
            self.by_name[filename] = {}
            for rid, rec in self.records[filename].items():
                name = rec.get("name")
                if name:
                    self.by_name[filename][str(name)] = rec

    @property
    def data_version(self) -> str:
        return str(self.headers.get("characters.json", {}).get("data_version") or "")

    @property
    def game_version(self) -> str:
        return str(self.headers.get("characters.json", {}).get("game_version") or "")

    def get_character(self, character_id: str) -> Optional[dict]:
        return self.records["characters.json"].get(str(character_id))

    def get_character_by_name(self, name: str) -> Optional[dict]:
        return self.by_name["characters.json"].get(str(name))

    def get_light_cone(self, light_cone_id: str) -> Optional[dict]:
        return self.records["light_cones.json"].get(str(light_cone_id))

    def get_light_cone_by_name(self, name: str) -> Optional[dict]:
        return self.by_name["light_cones.json"].get(str(name))

    def get_relic_set(self, relic_set_id: str) -> Optional[dict]:
        return self.records["relic_sets.json"].get(str(relic_set_id))

    def get_relic_set_by_name(self, name: str) -> Optional[dict]:
        return self.by_name["relic_sets.json"].get(str(name))

    def get_enemy(self, enemy_id: str) -> Optional[dict]:
        return self.records["enemies.json"].get(str(enemy_id))

    def list_ids(self, kind: str) -> list[str]:
        file = {"character": "characters.json", "light_cone": "light_cones.json", "relic_set": "relic_sets.json", "enemy": "enemies.json"}.get(kind)
        return sorted(self.records.get(file or "", {}).keys())


def _missing(path: str, needed_for: str, impact: str, reason: str = "missing") -> MissingField:
    return MissingField(path=path, needed_for=needed_for, impact=impact, required_for_mode="exact", reason=reason)


def character_variant(character: dict, variant: str = "base") -> Optional[dict]:
    variants = character.get("skill_variants") or {}
    data = variants.get(variant)
    return data if isinstance(data, dict) else None


def make_unit_config(account_char: dict, store: DataStore, slot: int = 0, *, skill_variant: str = "base",
                     light_cone: Optional[dict] = None) -> tuple[UnitConfig, list[MissingField]]:
    """Convert one normalized account character into UnitConfig using the data tables.

    `account_char` is the output of parse_profile/_normalize_character (display strings).
    `light_cone` may be a resolver override for tests; normally read from account_char["light_cone"].
    """
    missing: list[MissingField] = []
    acct_id = str(account_char.get("id") or "")
    acct_name = str(account_char.get("name") or "")
    cdef = store.get_character(acct_id) or store.get_character_by_name(acct_name)
    character_id = str(cdef.get("id")) if cdef else acct_id
    variants = (cdef or {}).get("skill_variants") or {}
    if cdef is None:
        missing.append(_missing(f"team[{slot}].character_id", "character_kit_lookup",
                                f"角色 {acct_name!r}({acct_id!r}) 不在数据表；技能/星魂/机制不可用", "unknown_character"))
    else:
        if not variants:
            missing.append(_missing(f"team[{slot}].skill_variants", "character_kit_lookup", "角色数据缺少技能/星魂模板", "missing"))
        elif character_variant(cdef, skill_variant) is None:
            missing.append(_missing(f"team[{slot}].skill_variant", "character_kit_lookup",
                                    f"角色 {acct_name!r} 没有 variant={skill_variant!r} 的数据", "missing_skill_variant"))
    stats, stat_missing = parse_account_stats(account_char)
    for m in stat_missing:
        missing.append(MissingField(f"team[{slot}].{m.path.split('.', 1)[-1]}", m.needed_for, m.impact, m.required_for_mode, m.reason))
    speed = float(stats.get("speed") or 0.0)

    lc = light_cone if light_cone is not None else (account_char.get("light_cone") or None)
    lc_id = None
    lc_name = ""
    lc_rank = 0
    lc_level = 0
    if isinstance(lc, dict) and lc.get("name"):
        lc_name = str(lc.get("name") or "")
        lc_rank = int(lc.get("rank") or 0)
        lc_level = int(lc.get("level") or 0)
        lc_def = store.get_light_cone_by_name(lc_name)
        if lc_def is None:
            missing.append(_missing(f"team[{slot}].light_cone_id", "light_cone_mechanics",
                                    f"光锥 {lc_name!r} 不在数据表；其效果未建模", "unknown_light_cone"))
        else:
            lc_id = str(lc_def.get("id"))
    relic_counts: dict[str, int] = {}
    relic_ids: list[str] = []
    for item in account_char.get("relic_sets") or []:
        rs_name = str(item.get("name") or "")
        try:
            count = int(item.get("count") or 0)
        except Exception:
            count = 0
        if not rs_name or count <= 0:
            continue
        rs_def = store.get_relic_set_by_name(rs_name)
        if rs_def is None:
            missing.append(_missing(f"team[{slot}].relic_set_ids", "relic_set_mechanics",
                                    f"遗器套装 {rs_name!r} 不在数据表；其效果未建模", "unknown_relic_set"))
        else:
            rid = str(rs_def.get("id"))
            relic_counts[rid] = count
            if rid not in relic_ids:
                relic_ids.append(rid)

    unit_id = acct_id or f"slot_{slot + 1}"
    unit = UnitConfig(
        unit_id=unit_id, character_id=character_id, name=acct_name,
        level=int(account_char.get("level") or 0), eidolon=int(account_char.get("rank") or 0),
        path=str((cdef or {}).get("path") or account_char.get("path") or ""),
        element=str((cdef or {}).get("element") or account_char.get("element") or ""),
        speed=speed, stats=stats, max_energy=float((cdef or {}).get("max_energy") or 0.0),
        light_cone_id=lc_id, light_cone_name=lc_name, light_cone_superimposition=lc_rank, light_cone_level=lc_level,
        relic_ids=relic_ids, relic_set_counts=relic_counts, relic_set_ids=list(relic_ids),
        skill_levels={str(s.get("type") or ""): int(s.get("level") or 0) for s in account_char.get("skills") or []},
        skill_variant=skill_variant,
        source={"account": "mihoushe_profile_cache", "character_row": f"characters.json:{character_id}", "data_version": store.data_version},
    )
    return unit, missing


def enemy_config(enemy_id: str, store: DataStore) -> tuple[Optional[EnemyConfig], list[MissingField]]:
    raw = store.get_enemy(enemy_id)
    if raw is None:
        return None, [_missing("enemy.enemy_id", "battle_simulator", f"敌人 {enemy_id!r} 不在数据表", "unknown_enemy")]
    missing: list[MissingField] = []
    for key in ("level", "max_hp", "defense", "resistances", "weakness", "toughness", "toughness_max", "speed"):
        if key not in raw or raw.get(key) is None:
            missing.append(_missing(f"enemy.{key}", "battle_simulator/damage_engine", f"敌人缺少 {key}", "missing_enemy_field"))
    enemy = EnemyConfig(
        enemy_id=str(raw.get("id")), name=str(raw.get("name") or ""), level=int(raw.get("level") or 0),
        max_hp=float(raw.get("max_hp") or 0.0), defense=float(raw.get("defense") or 0.0),
        resistances=dict(raw.get("resistances") or {}), weakness=list(raw.get("weakness") or []),
        toughness=float(raw.get("toughness") or 0.0), toughness_max=float(raw.get("toughness_max") or 0.0),
        speed=float(raw.get("speed") or 0.0), phase=str(raw.get("phase") or "phase1"),
        phases=list(raw.get("phases") or []), summons=list(raw.get("summons") or []),
        action_profile_id=str(raw.get("action_profile_id") or "basic_attack"),
        source=dict(raw.get("source") or {}),
    )
    return enemy, missing


def request_from_account(profile: dict, team_indices: list[int], store: DataStore, *,
                         enemy_id: str = "training_v1", objective: Optional[ObjectiveSpec] = None,
                         limits: Optional[SolverLimits] = None, initial_state: Optional[InitialState] = None,
                         random: Optional[RandomSpec] = None, skill_variant: str = "base") -> tuple[SolverRequest, list[MissingField]]:
    """Boundary adapter: account profile -> UnitConfig -> SolverRequest (no mechanism lookup by name in solver)."""
    missing: list[MissingField] = []
    chars = list(profile.get("characters") or [])
    team: list[UnitConfig] = []
    team_ids = set()
    for slot, idx in enumerate(team_indices):
        if not isinstance(idx, int) or not (0 <= idx < len(chars)):
            missing.append(_missing(f"team[{slot}]", "request_validation", f"账号角色索引 {idx!r} 无效", "invalid_index"))
            continue
        acct = chars[idx]
        unit, unit_missing = make_unit_config(acct, store, slot=slot, skill_variant=skill_variant)
        if unit.unit_id in team_ids:
            missing.append(_missing(f"team[{slot}].unit_id", "request_validation", f"同一角色 {unit.name!r} 重复上阵", "duplicate_unit"))
        team_ids.add(unit.unit_id)
        team.append(unit)
        missing.extend(unit_missing)
    enemy, enemy_missing = enemy_config(enemy_id, store)
    missing.extend(enemy_missing)
    obj = objective or ObjectiveSpec()
    req = SolverRequest(
        schema_version=CONTRACT_VERSION, data_version=store.data_version, game_version=store.game_version,
        team=team, enemy=enemy, objective=obj, limits=limits or SolverLimits(),
        initial_state=initial_state or InitialState(), random=random or RandomSpec(),
    )
    missing.extend(req.validate_basic())
    # Dedupe identical missing paths while keeping order.
    seen = set(); uniq = []
    for item in missing:
        key = (item.path, item.reason)
        if key not in seen:
            seen.add(key); uniq.append(item)
    return req, uniq
