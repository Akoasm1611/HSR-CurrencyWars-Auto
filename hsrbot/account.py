# -*- coding: utf-8 -*-
"""账号工作台的数据模型与评分。

支持两类数据来源：
- 旧的 MiHoMo 公共展示 JSON / 导入 JSON（只包含展示栏角色）；
- 米游社战绩 avatar/info 数据（需要登录；登录、Cookie 与请求在 miyoushe.py）。

本模块只做解析、评分与缓存，不发起登录、不读取游戏内存。
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional

from .config import ACCOUNT_CACHE_FILE, APP_VERSION, RESOURCE_DIR

API_HOST = "https://api.mihomo.me/sr_info_parsed/{uid}?lang=cn&version=v1"
USER_AGENT = f"HSR-CurrencyWars-Auto/{APP_VERSION} (+local desktop showcase viewer)"
UID_RE = re.compile(r"^\d{9}$")

SKILL_TARGETS = {"普攻": 6, "战技": 10, "终结技": 10, "天赋": 10}
MAIN_STAT_NAMES = {
    "基础生命值": "生命值",
    "基础攻击力": "攻击力",
    "基础防御力": "防御力",
}
STAT_ORDER = [
    "生命值", "攻击力", "防御力", "速度", "暴击率", "暴击伤害",
    "击破特攻", "效果命中", "效果抵抗", "能量恢复效率",
]

DPS_WEIGHTS = {
    "暴击率": 1.8, "暴击伤害": 1.8, "速度": 1.2, "攻击力": 0.8,
    "击破特攻": 0.5, "效果命中": 0.15, "效果抵抗": 0.1,
    "生命值": 0.25, "防御力": 0.1,
}
SUPPORT_WEIGHTS = {
    "速度": 1.8, "效果命中": 0.9, "生命值": 0.65, "攻击力": 0.55,
    "防御力": 0.45, "效果抵抗": 0.45, "击破特攻": 0.5,
    "暴击率": 0.55, "暴击伤害": 0.55,
}
NIHILITY_WEIGHTS = {
    "效果命中": 1.4, "速度": 1.3, "攻击力": 0.8, "击破特攻": 0.8,
    "暴击率": 0.7, "暴击伤害": 0.7, "生命值": 0.45, "防御力": 0.3,
    "效果抵抗": 0.3,
}
TANK_WEIGHTS = {
    "速度": 1.3, "生命值": 1.05, "防御力": 1.05, "效果抵抗": 0.65,
    "效果命中": 0.35, "攻击力": 0.35, "暴击率": 0.35, "暴击伤害": 0.35,
    "击破特攻": 0.35,
}

# 米游社战绩里属性用 property_type 数字表示；对应关系来自社区公开映射。
MIYOUSHE_PROPERTY_NAMES = {
    1: "生命值", 2: "攻击力", 3: "防御力", 4: "速度", 5: "暴击率", 6: "暴击伤害",
    7: "治疗量加成", 9: "能量恢复效率", 10: "效果命中", 11: "效果抵抗",
    12: "物理属性伤害提高", 14: "火属性伤害提高", 16: "冰属性伤害提高",
    18: "雷属性伤害提高", 20: "风属性伤害提高", 22: "量子属性伤害提高",
    24: "虚数属性伤害提高", 27: "生命值", 29: "攻击力", 31: "防御力",
    32: "生命值%", 33: "攻击力%", 34: "防御力%", 51: "速度", 52: "暴击率",
    53: "暴击伤害", 54: "能量恢复效率", 55: "治疗量加成", 56: "效果命中",
    57: "效果抵抗", 58: "击破特攻", 59: "击破特攻",
}
MIYOUSHE_PATH_NAMES = {
    "Warrior": "毁灭", "Rogue": "巡猎", "Mage": "智识", "Shaman": "同谐",
    "Warlock": "虚无", "Knight": "存护", "Priest": "丰饶", "Memory": "记忆",
    "Elation": "欢愉",
}
MIYOUSHE_ELEMENT_NAMES = {
    "Physical": "物理", "Fire": "火", "Ice": "冰", "Thunder": "雷",
    "Wind": "风", "Quantum": "量子", "Imaginary": "虚数",
}
MIYOUSHE_ELEMENT_COLORS = {
    "物理": "#D5D5D5", "火": "#F85E4E", "冰": "#7FD9F5", "雷": "#C084FC",
    "风": "#5DD6A2", "量子": "#7B8CFF", "虚数": "#F0D77C",
}
_MIYOUSHE_INDEX: Optional[dict[str, Any]] = None


class AccountError(RuntimeError):
    pass


def validate_uid(uid: Any) -> str:
    text = str(uid or "").strip()
    if not UID_RE.fullmatch(text):
        raise AccountError("请输入 9 位数字的崩铁 UID（例如 100000999）。")
    return text


def _path_name(raw: Any) -> str:
    if isinstance(raw, dict):
        return str(raw.get("name") or raw.get("id") or "")
    return str(raw or "")


def _element_name(raw: Any) -> str:
    if isinstance(raw, dict):
        return str(raw.get("name") or raw.get("id") or "")
    return str(raw or "")


def _element_color(raw: Any) -> str:
    if isinstance(raw, dict):
        return str(raw.get("color") or "#66B0FF")
    return "#66B0FF"


def _parse_amount(value: Any) -> tuple[float, bool]:
    if isinstance(value, (int, float)):
        return float(value), False
    text = str(value or "").strip().replace(",", "")
    percent = text.endswith("%")
    if percent:
        text = text[:-1]
    try:
        return float(text), percent
    except Exception:
        return 0.0, percent


def _combine_base_addition(base: Any, addition: Any) -> str:
    """v1 的 property 用 base/addition 表示；合成最终显示值。"""
    base_value, base_pct = _parse_amount(base)
    if addition is None or addition == "":
        return str(base) if base is not None else "—"
    add_value, add_pct = _parse_amount(addition)
    total = base_value + add_value
    if base_pct or add_pct:
        return f"{total:.1f}%"
    if abs(total - round(total)) < 0.05:
        return str(int(round(total)))
    return f"{total:.1f}"


def _normalize_stats(character: dict[str, Any]) -> list[dict[str, str]]:
    raw: list[dict[str, Any]] = []
    if isinstance(character.get("statistics"), list):
        for item in character["statistics"]:
            if isinstance(item, dict):
                raw.append({"name": str(item.get("name", "")), "display": str(item.get("display") or item.get("value") or "—")})
    elif isinstance(character.get("property"), list):
        for item in character["property"]:
            if isinstance(item, dict):
                raw.append({
                    "name": str(item.get("name", "")),
                    "display": _combine_base_addition(item.get("base"), item.get("addition")),
                })
    normalized = []
    for item in raw:
        name = MAIN_STAT_NAMES.get(item["name"], item["name"])
        normalized.append({"name": name, "display": item["display"]})
    # 主要属性优先，其余（伤害加成等）按原顺序附在后面。
    primary = {item["name"]: item for item in normalized if item["name"] in STAT_ORDER}
    rest = [item for item in normalized if item["name"] not in STAT_ORDER]
    return [primary[name] for name in STAT_ORDER if name in primary] + rest


def _estimate_rolls(name: str, value: Any) -> float:
    amount, percent = _parse_amount(value)
    if amount <= 0:
        return 0.0
    if name == "速度":
        unit = 2.3
    elif name == "暴击率":
        unit = 2.92
    elif name in ("暴击伤害", "击破特攻"):
        unit = 5.83
    elif name in ("效果命中", "效果抵抗", "能量恢复效率"):
        unit = 3.89
    elif name == "防御力":
        unit = 4.86 if percent else 19.0
    elif name in ("攻击力", "生命值"):
        unit = 3.89 if percent else (38.0 if name == "生命值" else 19.0)
    else:
        unit = 3.89 if percent else 19.0
    return max(0.0, min(6.0, round((amount / unit) * 100.0) / 100.0))


def _sub_stat(raw: dict[str, Any], v2: bool = False) -> dict[str, Any]:
    name = str(raw.get("name") or raw.get("field") or "未知词条")
    display = raw.get("display")
    if display is None:
        display = raw.get("value", "—")
    if raw.get("rolls") is not None:
        try:
            rolls = float(raw.get("rolls"))
        except (TypeError, ValueError):
            rolls = _estimate_rolls(name, display)
    elif v2 and raw.get("count") is not None:
        try:
            rolls = float(raw.get("count"))
        except (TypeError, ValueError):
            rolls = _estimate_rolls(name, raw.get("value"))
    elif v2 and raw.get("value") is not None:
        rolls = _estimate_rolls(name, display)
    else:
        rolls = _estimate_rolls(name, display)
    return {"name": name, "display": str(display), "rolls": round(max(0.0, min(6.0, rolls)), 2)}


def _weights_for_path(path: str) -> tuple[dict[str, float], float]:
    if path in ("同谐", "Harmony", "Shaman"):
        return SUPPORT_WEIGHTS, 12.0
    if path in ("虚无", "Nihility", "Warlock"):
        return NIHILITY_WEIGHTS, 12.0
    if path in ("存护", "丰饶", "Preservation", "Abundance", "Knight", "Priest"):
        return TANK_WEIGHTS, 12.0
    return DPS_WEIGHTS, 15.0


def _grade(score: int) -> str:
    if score >= 90:
        return "S"
    if score >= 78:
        return "A"
    if score >= 64:
        return "B"
    if score >= 48:
        return "C"
    return "D"


def _relic_score(subs: list[dict[str, Any]], path: str) -> tuple[int, str]:
    weights, denominator = _weights_for_path(path)
    weighted = sum(float(sub.get("rolls", 0.0)) * weights.get(str(sub.get("name")), 0.15) for sub in subs)
    score = max(0, min(100, int(round(weighted / denominator * 100))))
    return score, _grade(score)


def _normalize_relic(raw: dict[str, Any], slot: Any, path: str, v2: bool) -> dict[str, Any]:
    try:
        slot_int = int(slot)
    except Exception:
        slot_int = int(raw.get("type") or 0)
    main_raw = raw.get("main_affix") if v2 else raw.get("main_property")
    main_raw = main_raw if isinstance(main_raw, dict) else {}
    main_display = main_raw.get("display") if main_raw.get("display") is not None else main_raw.get("value", "—")
    main = {"name": str(main_raw.get("name") or "—"), "display": str(main_display)}
    subs_raw = raw.get("sub_affix") if v2 else raw.get("sub_property")
    subs = [_sub_stat(item, v2=v2) for item in (subs_raw or []) if isinstance(item, dict)]
    score, grade = _relic_score(subs, path)
    return {
        "slot": slot_int,
        "slot_name": {1: "头部", 2: "手部", 3: "躯干", 4: "脚部", 5: "位面球", 6: "连结绳"}.get(slot_int, f"部位{slot_int}"),
        "name": str(raw.get("name") or "未知遗器"),
        "rarity": int(raw.get("rarity") or 0),
        "level": int(raw.get("level") or 0),
        "main": main,
        "subs": subs,
        "score": score,
        "grade": grade,
    }


def _normalize_skills(character: dict[str, Any], v2: bool) -> list[dict[str, Any]]:
    raw = character.get("skills") if v2 else character.get("skill")
    result: list[dict[str, Any]] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        typ = str(item.get("type_text") or item.get("type") or "")
        try:
            level = int(item.get("level") or 0)
        except (TypeError, ValueError):
            level = 0
        if level <= 0 or not typ or name.isdigit():
            continue
        result.append({
            "name": name,
            "type": typ,
            "level": level,
            "max_level": int(item.get("max_level") or 0) or None,
        })
    return result


def _skill_summary(skills: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], float]:
    best: dict[str, dict[str, Any]] = {}
    for skill in skills:
        typ = skill.get("type", "")
        if typ not in SKILL_TARGETS:
            continue
        old = best.get(typ)
        if old is None or int(skill.get("level", 0)) > int(old.get("level", 0)):
            best[typ] = skill
    summary = [best[typ] for typ in SKILL_TARGETS if typ in best]
    if not summary:
        return [], 0.0
    ratio = sum(min(int(skill["level"]) / SKILL_TARGETS[skill["type"]], 1.0) for skill in summary) / len(SKILL_TARGETS)
    return summary, ratio


def _normalize_light_cone(raw: Any) -> Optional[dict[str, Any]]:
    if not isinstance(raw, dict) or not raw.get("name"):
        return None
    return {
        "name": str(raw.get("name")),
        "rarity": int(raw.get("rarity") or 0),
        "rank": int(raw.get("rank") or 0),
        "level": int(raw.get("level") or 0),
        "icon": str(raw.get("icon") or ""),
    }


def _normalize_relic_sets(raw: Any, v2: bool) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    icons: dict[str, str] = {}
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        if v2:
            cnt = int(item.get("num") or 0)
        else:
            try:
                cnt = int(item.get("desc") or 0)
            except (TypeError, ValueError):
                cnt = 0
        if cnt > counts.get(name, 0):
            counts[name] = cnt
            icons[name] = str(item.get("icon") or "")
    return [{"name": name, "count": counts[name], "icon": icons.get(name, "")} for name in counts]


def _normalize_character(raw: dict[str, Any], v2: bool) -> dict[str, Any]:
    path = _path_name(raw.get("path"))
    skills = _normalize_skills(raw, v2)
    skill_summary, skill_ratio = _skill_summary(skills)
    light_cone = _normalize_light_cone(raw.get("light_cone"))
    relic_raw = raw.get("relics") if v2 else raw.get("relic")
    relics: list[dict[str, Any]] = []
    if isinstance(relic_raw, dict):
        for slot, relic in relic_raw.items():
            if isinstance(relic, dict):
                relics.append(_normalize_relic(relic, slot, path, v2))
    elif isinstance(relic_raw, list):
        for index, relic in enumerate(relic_raw, start=1):
            if isinstance(relic, dict):
                relics.append(_normalize_relic(relic, relic.get("type") or index, path, v2))
    relics.sort(key=lambda item: item["slot"])
    relic_sets = _normalize_relic_sets(raw.get("relic_sets") if v2 else raw.get("relic_set"), v2)
    stats = _normalize_stats(raw)
    base_attrs = raw.get("attributes") if v2 else None
    max_level = 80
    level = int(raw.get("level") or 0)
    relic_average = round(sum(item["score"] for item in relics) / len(relics)) if relics else 0
    # 综合养成指数：等级 20 + 光锥 15 + 技能 25 + 遗器等级 15 + 遗器质量 25。
    level_score = min(level, max_level) / max_level * 20.0
    lc_score = 0.0
    if light_cone:
        lc_score = min(light_cone["level"], 80) / 80 * 10.0 + min(light_cone["rank"], 5) / 5 * 5.0
    skill_score = skill_ratio * 25.0
    relic_level_score = 0.0
    if relics:
        relic_level_score = sum(min(item["level"], 15) / 15 for item in relics) / len(relics) * 15.0
    relic_quality_score = relic_average / 100.0 * 25.0
    cultivation = round(max(0.0, min(100.0, level_score + lc_score + skill_score + relic_level_score + relic_quality_score)))
    return {
        "id": str(raw.get("id") or ""),
        "name": str(raw.get("name") or "未知角色"),
        "rarity": int(raw.get("rarity") or 0),
        "level": level,
        "rank": int(raw.get("rank") or 0),
        "path": path,
        "element": _element_name(raw.get("element")),
        "element_color": _element_color(raw.get("element")),
        "skills": skill_summary,
        "light_cone": light_cone,
        "relics": relics,
        "relic_sets": relic_sets,
        "stats": stats,
        "cultivation": cultivation,
        "cultivation_parts": {
            "level": round(level_score, 1),
            "light_cone": round(lc_score, 1),
            "skills": round(skill_score, 1),
            "relic_levels": round(relic_level_score, 1),
            "relic_quality": round(relic_quality_score, 1),
        },
        "relic_average": relic_average,
        "relic_best": max((item["score"] for item in relics), default=0),
    }


def parse_profile(payload: Any, fallback_uid: str = "") -> dict[str, Any]:
    """把 MiHoMo v1/v2 parsed 数据整理成 UI 可用的结构；不修改原始数据。"""
    if not isinstance(payload, dict):
        raise AccountError("账号数据格式不正确（顶层不是 JSON 对象）。")
    player = payload.get("player")
    if not isinstance(player, dict):
        raise AccountError("账号数据中缺少 player 信息。")
    characters_raw = payload.get("characters")
    if not isinstance(characters_raw, list):
        characters_raw = []
    # 通过字段判断版本；v1 的 skills/relic 字段名不同，但两种都兼容。
    v2 = any(isinstance(item, dict) and "light_cone" in item and "relics" in item for item in characters_raw) or "statistics" in (characters_raw[0] if characters_raw else {})
    characters = [_normalize_character(item, v2) for item in characters_raw if isinstance(item, dict)]
    space = player.get("space_info") if isinstance(player.get("space_info"), dict) else payload.get("PlayerSpaceInfo")
    if not isinstance(space, dict):
        space = {}
    uid = str(player.get("uid") or fallback_uid or "")
    name = str(player.get("name") or player.get("nickname") or "未知昵称")
    raw_stats = payload.get("stats") if isinstance(payload.get("stats"), dict) else {}
    stats_norm = {}
    for key, aliases in (("active_days", ("active_days", "active_day_number")), ("unlocked_characters", ("unlocked_characters", "avatar_number")), ("loot_opened", ("loot_opened", "chest_number")), ("achievements", ("achievements", "achievement_number"))):
        val = None
        for source in (raw_stats, space):
            if isinstance(source, dict):
                for alias in aliases:
                    if alias in source and source.get(alias) is not None:
                        val = source.get(alias); break
            if val is not None: break
        if val is not None:
            try: stats_norm[key] = int(val)
            except Exception: pass
    return {
        "uid": uid,
        "name": name,
        "level": int(player.get("level") or 0),
        "world_level": int(player.get("world_level") or 0),
        "signature": str(player.get("signature") or ""),
        "avatar_icon": str(player.get("icon") or ""),
        "space": space,
        "stats": stats_norm,
        "characters": characters,
        "source": str(payload.get("_source") or "MiHoMo 公共展示数据"),
        "region": str(payload.get("_region") or ""),
        "region_name": str(payload.get("_region_name") or ""),
        "parsed_at": int(time.time()),
        "v2": v2,
    }


# ------------------------------------------------------------------ 米游社战绩解析
def _miyoushe_index() -> dict[str, Any]:
    global _MIYOUSHE_INDEX
    if _MIYOUSHE_INDEX is None:
        try:
            data = json.loads((RESOURCE_DIR / "assets" / "miyoushe_index.json").read_text(encoding="utf-8"))
            _MIYOUSHE_INDEX = data if isinstance(data, dict) else {}
        except Exception:
            _MIYOUSHE_INDEX = {}
    return _MIYOUSHE_INDEX


def _miyoushe_property_name(property_type: Any, fallback: str = "") -> str:
    try:
        return MIYOUSHE_PROPERTY_NAMES.get(int(property_type)) or fallback or f"属性{property_type}"
    except (TypeError, ValueError):
        return fallback or "未知属性"


def _miyoushe_skill_list(raw: dict[str, Any]) -> list[dict[str, Any]]:
    source = list(raw.get("skills") or [])
    servant = raw.get("servant_detail")
    if isinstance(servant, dict):
        source.extend(servant.get("servant_skills") or [])
    result: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for item in source:
        if not isinstance(item, dict):
            continue
        typ = str(item.get("remake") or item.get("type") or "").strip()
        try:
            level = int(item.get("level") or 0)
        except (TypeError, ValueError):
            level = 0
        if not typ or level <= 0 or item.get("is_activated") is False:
            continue
        # 同一类技能（例如忆灵与本体都有普攻）保留最高等级。
        key = (typ, str(item.get("point_id") or ""))
        if key in seen:
            continue
        seen.add(key)
        result.append({"name": typ, "type": typ, "level": level})
    return result


def _miyoushe_relic_payload(item: dict[str, Any], index: dict[str, Any], fallback_slot: int) -> tuple[dict[str, Any], int, str]:
    rid = str(item.get("id") or "")
    meta = (index.get("relics") or {}).get(rid) or {}
    try:
        slot = int(item.get("pos") or meta.get("slot") or fallback_slot)
    except (TypeError, ValueError):
        slot = fallback_slot
    main_raw = item.get("main_property") if isinstance(item.get("main_property"), dict) else {}
    main_value = main_raw.get("value")
    main = {
        "name": _miyoushe_property_name(main_raw.get("property_type"), str(main_raw.get("name") or "")),
        "value": str(main_value) if main_value is not None else "—",
    }
    subs: list[dict[str, Any]] = []
    for prop in item.get("properties") or []:
        if not isinstance(prop, dict) or prop.get("is_preview"):
            continue
        value = prop.get("value")
        sub: dict[str, Any] = {
            "name": _miyoushe_property_name(prop.get("property_type"), str(prop.get("name") or "")),
            "value": str(value) if value is not None else "—",
        }
        if prop.get("times") is not None:
            sub["rolls"] = prop.get("times")
        subs.append(sub)
    relic = {
        "name": str(item.get("name") or meta.get("name") or "未知遗器"),
        "rarity": int(item.get("rarity") or meta.get("rarity") or 0),
        "level": int(item.get("level") or 0),
        "main_property": main,
        "sub_property": subs,
    }
    return relic, slot, str(meta.get("set_id") or "")


def _miyoushe_character_to_v1(raw: dict[str, Any], index: dict[str, Any]) -> dict[str, Any]:
    cid = str(raw.get("id") or "")
    meta = (index.get("characters") or {}).get(cid) or {}
    # 命途/属性用本地角色索引补齐；只把接口中实际存在的名字用于展示。
    raw_path = raw.get("path")
    if isinstance(raw_path, dict):
        raw_path = raw_path.get("name") or raw_path.get("id")
    path = str(raw_path or meta.get("path") or "未知")
    path = MIYOUSHE_PATH_NAMES.get(path, path)
    element_raw = raw.get("element")
    if isinstance(element_raw, dict):
        element_raw = element_raw.get("name") or element_raw.get("id")
    element = str(element_raw or meta.get("element") or "未知")
    element = MIYOUSHE_ELEMENT_NAMES.get(element, element)
    color = MIYOUSHE_ELEMENT_COLORS.get(element, "#66B0FF")

    skills = _miyoushe_skill_list(raw)
    equip = raw.get("equip") if isinstance(raw.get("equip"), dict) else None
    light_cone = None
    if equip and equip.get("name"):
        light_cone = {
            "name": str(equip.get("name")),
            "rarity": int(equip.get("rarity") or 0),
            "rank": int(equip.get("rank") or 0),
            "level": int(equip.get("level") or 0),
            "icon": str(equip.get("icon") or ""),
        }

    relics: dict[str, dict[str, Any]] = {}
    set_counts: dict[str, int] = {}
    all_items = list(raw.get("relics") or []) + list(raw.get("ornaments") or [])
    for fallback_slot, item in enumerate(all_items, start=1):
        if not isinstance(item, dict):
            continue
        relic, slot, set_id = _miyoushe_relic_payload(item, index, fallback_slot)
        relics[str(slot)] = relic
        set_name = (index.get("relic_sets") or {}).get(set_id)
        if set_name:
            set_counts[set_name] = set_counts.get(set_name, 0) + 1
    relic_sets = [{"name": name, "desc": count} for name, count in set_counts.items()]

    stats: list[dict[str, Any]] = []
    seen_stats: set[str] = set()
    for prop in raw.get("properties") or []:
        if not isinstance(prop, dict):
            continue
        name = _miyoushe_property_name(prop.get("property_type"), str(prop.get("name") or ""))
        if name in seen_stats:
            continue
        value = prop.get("final")
        if value is None or str(value) == "":
            value = prop.get("base")
        if value is None or str(value) == "":
            value = prop.get("add")
        stats.append({"name": name, "base": str(value if value is not None else "—"), "addition": None})
        seen_stats.add(name)

    rank = raw.get("rank")
    if rank is None:
        rank = sum(1 for item in raw.get("ranks") or [] if isinstance(item, dict) and item.get("is_unlocked"))
    return {
        "id": cid,
        "name": str(raw.get("name") or meta.get("name") or "未知角色"),
        "rarity": int(raw.get("rarity") or meta.get("rarity") or 0),
        "level": int(raw.get("level") or 0),
        "rank": int(rank or 0),
        "path": path,
        "element": {"id": element, "name": element, "color": color},
        "skill": skills,
        "light_cone": light_cone,
        "relic": relics,
        "relic_set": relic_sets,
        "property": stats,
    }


def build_miyoushe_profile_payload(
    payload: Any,
    role: Optional[dict[str, Any]] = None,
    fallback_uid: str = "",
    stats: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """把米游社战绩 avatar/info 的 data 转成可缓存的 v1-like payload。"""
    if not isinstance(payload, dict):
        raise AccountError("米游社战绩数据格式不正确。")
    if "avatar_list" not in payload and isinstance(payload.get("data"), dict):
        payload = payload["data"]
    avatars = payload.get("avatar_list")
    if not isinstance(avatars, list):
        raise AccountError("米游社战绩数据缺少 avatar_list。")
    role = role if isinstance(role, dict) else {}
    uid = str(role.get("uid") or fallback_uid or "")
    index = _miyoushe_index()
    characters = [
        _miyoushe_character_to_v1(item, index) for item in avatars if isinstance(item, dict)
    ]
    stats_clean = {}
    for key in ("active_days", "unlocked_characters", "loot_opened", "achievements"):
        try:
            stats_clean[key] = int((stats or {}).get(key) or 0)
        except Exception:
            stats_clean[key] = 0
    space_info = {"avatar_count": len(characters), **stats_clean}
    return {
        "player": {
            "uid": uid,
            "name": str(role.get("nickname") or "米游社玩家"),
            "level": int(role.get("level") or 0),
            "space_info": space_info,
        },
        "characters": characters,
        "PlayerSpaceInfo": {"AvatarCount": len(characters)},
        "stats": stats_clean,
        "_source": "米游社战绩（已登录）",
        "_region": str(role.get("region") or ""),
        "_region_name": str(role.get("region_name") or ""),
    }


def parse_miyoushe_profile(
    payload: Any,
    role: Optional[dict[str, Any]] = None,
    fallback_uid: str = "",
) -> dict[str, Any]:
    """把米游社战绩 avatar/info 的 data 整理成与现有工作台一致的 profile。

    米游社战绩的角色数据包含完整属性、光锥、行迹和遗器词条；不再局限于展示栏。
    但只有当账号的战绩/角色详情公开，或登录账号可读时才拿得到。
    """
    role = role if isinstance(role, dict) else {}
    v1_payload = build_miyoushe_profile_payload(payload, role, fallback_uid)
    return parse_profile(v1_payload, str(role.get("uid") or fallback_uid or ""))


def _error_text(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code in (400, 404):
            return "UID 不存在，或该账号没有公开角色展示数据。"
        if exc.code in (403, 429):
            return "公共接口暂时限制了请求，请稍后重试。"
        return f"公共接口返回 HTTP {exc.code}。"
    if isinstance(exc, urllib.error.URLError) or isinstance(exc, TimeoutError):
        return "无法连接账号数据服务（网络超时/连接被重置）。请检查网络，或导入已下载的 MiHoMo JSON。"
    if isinstance(exc, json.JSONDecodeError):
        return "公共接口返回了无法解析的数据。"
    return f"读取账号展示数据失败：{exc}"


def fetch_account(uid: str, timeout: float = 10.0, retries: int = 2) -> dict[str, Any]:
    """读取公开角色展示 JSON。不会发送 UID 以外的账号凭证。"""
    uid = validate_uid(uid)
    url = API_HOST.format(uid=urllib.parse.quote(uid))
    last_exc: Optional[Exception] = None
    for attempt in range(max(1, retries)):
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                },
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise AccountError("账号数据格式不正确。")
            if data.get("detail") and not data.get("player"):
                raise AccountError(str(data.get("detail")))
            return data
        except AccountError:
            raise
        except Exception as exc:  # 网络/HTTP/JSON 统一转成可读错误
            last_exc = exc
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (400, 404):
                break
            if attempt + 1 < max(1, retries):
                time.sleep(1.0 + attempt * 1.5)
    raise AccountError(_error_text(last_exc)) from last_exc


def save_cache(uid: str, payload: dict[str, Any]) -> None:
    try:
        wrapped = {"uid": validate_uid(uid), "saved_at": int(time.time()), "payload": payload}
        text = json.dumps(wrapped, ensure_ascii=False)
        tmp = ACCOUNT_CACHE_FILE.with_suffix(".json.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(ACCOUNT_CACHE_FILE)
    except Exception:
        # 缓存失败不影响当前查看
        pass


def load_cache() -> Optional[dict[str, Any]]:
    try:
        if not ACCOUNT_CACHE_FILE.exists():
            return None
        data = json.loads(ACCOUNT_CACHE_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        payload = data.get("payload") if isinstance(data.get("payload"), dict) else data
        uid = str(data.get("uid") or (payload.get("player") or {}).get("uid") or "")
        if not uid:
            return None
        return {"uid": uid, "payload": payload, "saved_at": int(data.get("saved_at") or 0)}
    except Exception:
        return None


def clear_cache() -> None:
    try:
        ACCOUNT_CACHE_FILE.unlink(missing_ok=True)
    except Exception:
        pass
