# -*- coding: utf-8 -*-
"""原创离线排轴引擎（v1.0.0 / 排轴工作台第一阶段）。

设计目标：
- 完全离线，不读取游戏内存、不注入、不联机；只使用米游社数值面板里的速度/光锥/遗器。
- 以 10000 行动点=1 次行动 为共同货币，事件驱动模拟：
      av = (10000 - ap) / speed
  行动提前 p% 等价于 ap += 100*p（上限 10000，即最多立刻到下一动）；
  行动延后 p% 等价于 ap -= 100*p（允许为负）。
- 区分“启动轴”和“循环轴”：启动轴只包含开场一次性效果（翁瓦克开场拉条、首动终结技等），
  若没有这些效果则明确报告无独立启动轴；循环轴取稳态段里 1 号位连续 N 次行动的时间窗口。
- 角色/光锥/遗器机制用可插拔的规则表实现；只把已确认的效果写进时间轴，
  其余一律放进“未建模”说明，不伪造精确结果。

这不是米哈游官方计算器，也不是任何现有排轴工具的复制；机制表依据公开技能说明整理，
公式为通用行动点模型。新角色/新光锥可在 MECHANICS 中继续补充，不影响其他配队。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Optional

AV_PER_ACTION = 10000.0
FLOAT_EPS = 1e-7
MAX_EVENTS = 6000
MAX_TIME = 8000.0
ANCHOR_TURNS = (1, 2, 3, 4)
DEFAULT_ANCHOR = 2
ULT_OPTIONS = ["自动", "每1回合", "每2回合", "每3回合", "每4回合", "每5回合", "不开大"]

# 舞！舞！舞！叠影 1..5 的全队行动提前百分比（公开光锥说明）。
DDD_BY_RANK = {1: 16.0, 2: 18.0, 3: 20.0, 4: 22.0, 5: 24.0}


def _to_float(value: Any, fallback: float = 0.0) -> float:
    try:
        text = str(value).replace(",", "").replace("%", "").strip()
        number = float(text)
        if math.isfinite(number):
            return number
    except Exception:
        pass
    return fallback


def _stat_value(character: dict, stat_name: str) -> Optional[str]:
    for item in character.get("stats") or []:
        if str(item.get("name") or "") == stat_name:
            return item.get("display")
    return None


def _set_count(relic_sets: list[dict], name_part: str) -> int:
    total = 0
    for item in relic_sets or []:
        if name_part in str(item.get("name") or ""):
            try:
                total += int(item.get("count") or 0)
            except Exception:
                pass
    return total


@dataclass
class RotationUnit:
    name: str
    speed: float
    path: str
    element: str
    level: int = 80
    eidolon: int = 0
    light_cone: str = ""
    light_cone_rank: int = 0
    relic_sets: list[dict] = field(default_factory=list)
    # 机制字段
    target_advance_pct: float = 0.0       # 每次自身普通回合对主C的行动提前
    ult_every: Optional[int] = None       # 每次终结技后还需多少次自身回合
    ult_first: Optional[int] = None       # 第几次自身回合首次释放终结技
    ult_opening_allowed: bool = False     # 是否自动获得首动大（爻光专武等）
    first_ult_special: bool = False       # 星神★阿哈首次终结技额外效果
    ddd_pct: float = 0.0                  # 舞！舞！舞！终结技全队拉条
    eagle4: bool = False                  # 晨昏交界的翔鹰 4pc：终结技自身拉条25%
    vonwacq_start: bool = False           # 生命的翁瓦克 2pc：开场40%
    ult_override: str = "auto"
    role: str = "其他"
    notes: list[str] = field(default_factory=list)
    unmodeled: list[str] = field(default_factory=list)

    @property
    def start_ap(self) -> float:
        return 4000.0 if self.vonwacq_start else 0.0

    @property
    def has_ult(self) -> bool:
        return self.ult_first is not None and self.ult_every is not None

    def ult_rule_text(self) -> str:
        if not self.has_ult:
            return "不释放终结技（或未识别）"
        first, every = int(self.ult_first), int(self.ult_every)
        if first == 1 and every > 1:
            return f"首动开大，之后每 {every} 次自身回合 1 大"
        if first == every:
            return f"每 {every} 次自身回合 1 大"
        if first > every:
            return f"第 {first} 次自身回合首大，之后每 {every} 次 1 大"
        return f"第 {first} 次自身回合开大，之后每 {every} 次 1 大"


@dataclass
class _State:
    unit: RotationUnit
    ap: float = 0.0
    turns: int = 0
    turns_to_ult: Optional[int] = None
    first_ult_done: bool = False


class RotationError(ValueError):
    pass


def make_unit(character: dict, cadence_override: str = "auto", allow_ultimates: bool = True) -> RotationUnit:
    """把一个（已解析的）账号角色转换为离线排轴单位。"""
    name = str(character.get("name") or "").strip() or "未命名"
    path = str(character.get("path") or "").strip()
    element = str(character.get("element") or "").strip()
    speed = _to_float(_stat_value(character, "速度"), 0.0)
    if speed <= 0:
        raise RotationError(f"{name} 的速度数据缺失或为 0，无法排轴；请先在账号工作台刷新战绩。")
    lc = character.get("light_cone") or {}
    lc_name = str(lc.get("name") or "")
    lc_rank = int(_to_float(lc.get("rank"), 0))
    relic_sets = list(character.get("relic_sets") or [])
    unit = RotationUnit(
        name=name, speed=speed, path=path, element=element,
        level=int(_to_float(character.get("level"), 0)),
        eidolon=int(_to_float(character.get("rank"), 0)),
        light_cone=lc_name, light_cone_rank=lc_rank, relic_sets=relic_sets,
    )

    # ---- 通用定位（只影响展示和默认终结技节奏，不改变技能动作的AV） ----
    if path in ("同谐", "虚无", "丰饶", "存护", "记忆"):
        unit.role = "辅助/生存"
    elif path == "欢愉":
        unit.role = "欢愉"
    else:
        unit.role = "输出"
    if path in ("同谐", "虚无"):
        default_every = 3
    elif path in ("丰饶", "存护", "记忆"):
        default_every = 4
    else:
        default_every = 4

    # ---- 角色机制（只列入可确认会改变行动轴的效果） ----
    if name == "花火":
        unit.role = "拉条辅助"
        unit.target_advance_pct = 50.0
        default_every = 2
        unit.notes.append("每回合战技：指定我方主C行动提前50%")
    elif name == "布洛妮娅":
        unit.role = "拉条辅助"
        unit.target_advance_pct = 100.0
        unit.notes.append("每回合战技：指定我方主C立即行动（行动提前100%）")
    elif name == "星期日":
        unit.role = "拉条辅助"
        unit.target_advance_pct = 100.0
        unit.notes.append("每回合战技：指定我方主C立即行动（行动提前100%）；召唤物/忆灵额外拉条未独立建模")
    elif name == "爻光":
        unit.role = "欢愉辅助"
        default_every = 4
        unit.notes.append("终结技：使阿哈立即获得额外回合（额外阿哈时刻，不重置阿哈自身行动条）")
        if "当她决定看见" in lc_name:
            unit.ult_opening_allowed = True
            unit.notes.append("专武「当她决定看见」：自动模板视为首动可开大")
        else:
            unit.notes.append("未佩戴「当她决定看见」：首轮不自动给首动大（可在终结技节奏中手动覆盖）")
    elif name == "星神★阿哈":
        unit.role = "欢愉辅助"
        default_every = 3
        unit.notes.append("终结技：阿哈行动提前20%；首次终结技额外使阿哈行动提前100%并获得100笑点")
        unit.first_ult_special = True
    elif name == "知更鸟•晴歌":
        unit.role = "记忆辅助"
        default_every = 3
        unit.notes.append("终结技：指定我方单体行动提前100%（此处按1号位主C处理）")
    elif name == "知更鸟":
        # 经典同谐知更鸟；账号里出现时按大招全队100%处理
        unit.role = "全队拉条辅助"
        default_every = 3
        unit.notes.append("终结技：我方全体行动提前100%（按经典同谐知更鸟处理）")
    elif name == "停云":
        unit.role = "充能辅助"
        default_every = 3
    elif name == "阮•梅":
        unit.role = "辅助"
        default_every = 3

    unit.ult_every = default_every
    unit.ult_first = default_every

    # ---- 光锥机制 ----
    if "舞！舞！舞！" in lc_name or "舞舞舞" in lc_name:
        pct = DDD_BY_RANK.get(lc_rank, 16.0)
        unit.ddd_pct = pct
        unit.notes.append(f"光锥「舞！舞！舞！」叠{lc_rank or 1}：每次终结技后我方全体行动提前{pct:g}%")
    elif "当她决定看见" in lc_name and name != "爻光":
        unit.unmodeled.append(f"光锥「{lc_name}」属于其他角色的专武，仅识别到爻光佩戴时的首动大模板")
    # ---- 遗器机制 ----
    if _set_count(relic_sets, "生命的翁瓦克") >= 2 and speed >= 120.0:
        unit.vonwacq_start = True
        unit.notes.append("遗器「生命的翁瓦克」2件：速度≥120，战斗开始行动提前40%")
    if _set_count(relic_sets, "晨昏交界的翔鹰") >= 4:
        unit.eagle4 = True
        unit.notes.append("遗器「晨昏交界的翔鹰」4件：终结技后自身行动提前25%")
    if _set_count(relic_sets, "骇域漫游的信使") >= 4:
        unit.unmodeled.append("遗器「骇域漫游的信使」4件的全队加速（持续1回合）未纳入本次稳态速度模型")
    for rs in relic_sets:
        rs_name = str(rs.get("name") or "")
        if rs_name and not any(key in rs_name for key in ("翁瓦克", "晨昏交界的翔鹰", "骇域漫游的信使")):
            # 大多数新套装只影响伤害/欢愉度/暴击等，不改变行动值；列在结果里提醒不是忽略。
            pass

    # ---- 终结技节奏覆盖 ----
    unit.ult_override = cadence_override if cadence_override in ("auto", "none", "1", "2", "3", "4", "5") else "auto"
    if not allow_ultimates or cadence_override == "none":
        unit.ult_first = None
        unit.ult_every = None
        unit.ult_opening_allowed = False
        unit.first_ult_special = False
    elif cadence_override in ("1", "2", "3", "4", "5"):
        n = int(cadence_override)
        unit.ult_first = n
        unit.ult_every = n
        unit.ult_opening_allowed = False
    elif unit.ult_opening_allowed:
        unit.ult_first = 1
        unit.ult_every = default_every if name != "爻光" else 4
    if unit.has_ult and not allow_ultimates:
        unit.ult_first = unit.ult_every = None
    return unit


class RotationCalculator:
    """事件驱动的离线行动轴模拟。所有数值均可在源码中审计。"""

    def __init__(self, team: list[dict], *, aha_enabled: bool = True, anchor_turns: int = DEFAULT_ANCHOR,
                 cadence_overrides: Optional[list[str]] = None, allow_ultimates: bool = True):
        if not team:
            raise RotationError("还没有选择配队角色。")
        if len(team) > 4:
            raise RotationError("星铁常规队伍最多 4 名角色。")
        if anchor_turns not in ANCHOR_TURNS:
            anchor_turns = DEFAULT_ANCHOR
        self.anchor_turns = anchor_turns
        self.allow_ultimates = allow_ultimates
        overrides = list(cadence_overrides or [])
        overrides += ["auto"] * (len(team) - len(overrides))
        self.units = [make_unit(ch, overrides[i], allow_ultimates) for i, ch in enumerate(team)]
        self.aha_enabled = bool(aha_enabled)
        self.elation_units = [u for u in self.units if u.path == "欢愉"]
        self.has_aha = self.aha_enabled and len(self.elation_units) >= 1
        self.aha_speed = 0.0
        self._aha_speed_detail = ""
        if self.has_aha:
            ranked = sorted(self.elation_units, key=lambda u: u.speed, reverse=True)
            fastest = ranked[0]
            second = ranked[1] if len(ranked) > 1 else None
            self.aha_speed = 80.0 + 0.2 * fastest.speed + (0.1 * second.speed if second else 0.0)
            self._aha_speed_detail = (
                f"80 + 0.2×{fastest.name}({fastest.speed:g})"
                + (f" + 0.1×{second.name}({second.speed:g})" if second else " + 0.1×0（仅1名欢愉）")
                + f" = {self.aha_speed:.1f}"
            )
        self.states = [
            _State(unit=u, ap=u.start_ap, turns_to_ult=u.ult_first if u.has_ult else None)
            for u in self.units
        ]
        self.aha_ap = 0.0
        self.time = 0.0
        self.events: list[dict] = []
        self.opening_start_time = 0.0
        self.loop_start_time = 0.0
        self.loop_end_time = 0.0
        self.loop_start_index = 0
        self.loop_end_index = 0
        self.has_opening = any(u.start_ap > 0 for u in self.units) or any(
            (u.has_ult and (u.ult_first == 1 or u.first_ult_special)) for u in self.units
        )
        self._opening_done = not self.has_opening
        self._mainc_start_turns = 0
        self._done = False
        self._opening_required = [
            (u.ult_first if (u.first_ult_special and u.has_ult) else 1) for u in self.units
        ]

    # ------------------------------------------------------------------ public
    def run(self) -> dict:
        if not self.has_opening:
            self.loop_start_index = 0
            self.loop_start_time = 0.0
            self._mainc_start_turns = 0
        # 开场一次性效果（翁瓦克），只在有启动轴时记录成独立事件。
        for idx, state in enumerate(self.states):
            if state.unit.start_ap > 0:
                self._event(state.unit.name, "gear_start", "战斗开始", "生命的翁瓦克：速度≥120，行动提前40%")
        steps = 0
        while not self._done:
            steps += 1
            if steps > MAX_EVENTS or self.time > MAX_TIME or len(self.events) > MAX_EVENTS:
                raise RotationError("演算超过安全上限（6000 个事件 / 8000 AV），请减少配队人数或关闭额外拉条。")
            self._step()
        opening_events = self.events[: self.loop_start_index] if self.has_opening else []
        loop_events = self.events[self.loop_start_index: self.loop_end_index]
        loop_av = max(0.0, self.loop_end_time - self.loop_start_time)
        opening_av = self.loop_start_time if self.has_opening else 0.0
        # 行动次数统计（循环窗口内）
        counts: dict[str, int] = {}
        for ev in loop_events:
            if ev["kind"] in ("turn", "aha"):
                counts[ev["actor"]] = counts.get(ev["actor"], 0) + 1
        return {
            "ok": True,
            "has_aha": self.has_aha,
            "aha_speed": round(self.aha_speed, 2) if self.has_aha else None,
            "aha_speed_detail": self._aha_speed_detail,
            "has_opening": self.has_opening and len(opening_events) > 0,
            "opening_av": round(opening_av, 2),
            "loop_av": round(loop_av, 2),
            "anchor_turns": self.anchor_turns,
            "loop_action_counts": counts,
            "events": self.events,
            "opening_events": opening_events,
            "loop_events": loop_events,
            "units": [self._unit_info(s) for s in self.states],
        }

    # ------------------------------------------------------------------ simulation
    def _event(self, actor: str, kind: str, action: str, detail: str = "") -> None:
        self.events.append({"t": round(self.time, 6), "actor": actor, "kind": kind, "action": action, "detail": detail})

    def _wait_for(self, ap: float, speed: float) -> float:
        return max(0.0, (AV_PER_ACTION - ap) / speed)

    def _target_index(self, actor_index: int) -> int:
        # 1号位就是主C；若拉条角色自己就在1号位，则改指向其后最近的队友，避免把技能目标设成自己。
        if actor_index != 0:
            return 0
        return 1 if len(self.states) > 1 else 0

    def _advance(self, index: int, pct: float) -> None:
        if pct <= 0:
            return
        self.states[index].ap = min(AV_PER_ACTION, self.states[index].ap + 100.0 * pct)

    def _advance_aha(self, pct: float) -> None:
        if self.has_aha and pct > 0:
            self.aha_ap = min(AV_PER_ACTION, self.aha_ap + 100.0 * pct)

    def _step(self) -> None:
        candidates: list[tuple[float, int, str, int]] = []
        # tuple: (wait, -speed, kind, unit_index)
        for i, state in enumerate(self.states):
            wait = self._wait_for(state.ap, state.unit.speed)
            candidates.append((wait, -state.unit.speed, "unit", i))
        if self.has_aha:
            candidates.append((self._wait_for(self.aha_ap, self.aha_speed), -self.aha_speed, "aha", -1))
        wait, _, kind, idx = min(candidates, key=lambda x: (round(x[0], 9), x[1], x[2]))
        wait = max(0.0, wait)
        if wait > 0:
            self.time += wait
            for state in self.states:
                state.ap += wait * state.unit.speed
            if self.has_aha:
                self.aha_ap += wait * self.aha_speed
        if kind == "aha":
            self._aha_act()
        else:
            self._unit_act(idx)

    def _aha_act(self) -> None:
        self.aha_ap -= AV_PER_ACTION
        if abs(self.aha_ap) < FLOAT_EPS:
            self.aha_ap = 0.0
        detail = f"阿哈速度 {self.aha_speed:.1f}；全队欢愉技参演（伤害与笑点倍率不在本计算器内）"
        self._event("阿哈时刻", "aha", "阿哈时刻", detail)
        self._after_state_event()

    def _unit_act(self, idx: int) -> None:
        state = self.states[idx]
        unit = state.unit
        state.ap -= AV_PER_ACTION
        if abs(state.ap) < FLOAT_EPS:
            state.ap = 0.0
        state.turns += 1
        detail_parts: list[str] = []
        # 普通回合：已确认的战技拉条
        if unit.target_advance_pct > 0 and len(self.states) > 1:
            ti = self._target_index(idx)
            if ti != idx:
                detail_parts.append(f"战技拉条 → {self.states[ti].unit.name} 行动提前 {unit.target_advance_pct:g}%")
        self._event(unit.name, "turn", "行动", "；".join(detail_parts) if detail_parts else "自身回合（行动值事件）")
        if unit.target_advance_pct > 0 and len(self.states) > 1:
            ti = self._target_index(idx)
            if ti != idx:
                self._advance(ti, unit.target_advance_pct)
        # 终结技按自身回合节奏触发
        if state.turns_to_ult is not None:
            state.turns_to_ult -= 1
            if state.turns_to_ult <= 0:
                self._cast_ult(idx)
                state.turns_to_ult = unit.ult_every if unit.ult_every else None
        self._after_state_event()

    def _cast_ult(self, idx: int) -> None:
        state = self.states[idx]
        unit = state.unit
        details: list[str] = []
        # 爻光：立即阿哈额外回合（不重置阿哈自身行动条）；阿哈未启用时不添加该事件。
        if unit.name == "爻光":
            details.append("使阿哈立即获得一个额外回合（额外阿哈时刻，不重置阿哈自身行动条）" if self.has_aha else "使阿哈立即行动（当前未启用阿哈时刻，不列入时间轴）")
        elif unit.name == "星神★阿哈":
            percent = 20.0
            if not state.first_ult_done:
                percent = 100.0
                details.append("首次终结技：阿哈行动提前100%并获得100笑点（行动提前封顶至下一动）")
                state.first_ult_done = True
            else:
                details.append("终结技：阿哈行动提前20%")
            self._advance_aha(percent)
        elif unit.name == "知更鸟•晴歌" and len(self.states) > 1:
            ti = self._target_index(idx)
            self._advance(ti, 100.0)
            details.append(f"终结技：{self.states[ti].unit.name} 行动提前100%")
        elif unit.name == "知更鸟":
            for si in range(len(self.states)):
                self._advance(si, 100.0)
            details.append("终结技：我方全体行动提前100%（按经典同谐知更鸟处理）")
        # 舞！舞！舞！：佩戴者开大后全体拉条
        if unit.ddd_pct > 0:
            for si in range(len(self.states)):
                self._advance(si, unit.ddd_pct)
            details.append(f"舞！舞！舞！叠{unit.light_cone_rank or 1}：我方全体行动提前{unit.ddd_pct:g}%")
        # 晨昏交界的翔鹰 4pc：自身拉条25%
        if unit.eagle4:
            self._advance(idx, 25.0)
            details.append("晨昏交界的翔鹰4件：自身行动提前25%")
        if not details:
            details.append("按所选终结技节奏触发（未发现会改变行动轴的已识别效果）")
        self._event(unit.name, "ultimate", "终结技", "；".join(details))
        # 爻光终结技：额外阿哈时刻（在事件上紧随其后；不改变阿哈行动点）
        if unit.name == "爻光" and self.has_aha:
            self._event("阿哈时刻", "extra_aha", "额外·阿哈时刻", "由爻光终结技触发；不重置阿哈自身行动条")
        # 星神★阿哈首次终结技的100%提前已经通过 _advance_aha 处理（下一事件在同一 AV 由阿哈行动）。

    def _after_state_event(self) -> None:
        n = len(self.events)
        if not self._opening_done:
            if all(self.states[i].turns >= self._opening_required[i] for i in range(len(self.states))):
                self._opening_done = True
                self.loop_start_index = n
                self.loop_start_time = self.time
                self._mainc_start_turns = self.states[0].turns
        if self._opening_done and self.states[0].turns >= self._mainc_start_turns + self.anchor_turns:
            self.loop_end_index = n
            self.loop_end_time = self.time
            self._done = True

    # ------------------------------------------------------------------ report
    def _unit_info(self, state: _State) -> dict:
        u = state.unit
        return {
            "name": u.name,
            "speed": round(u.speed, 2),
            "path": u.path,
            "element": u.element,
            "level": u.level,
            "eidolon": u.eidolon,
            "role": u.role,
            "light_cone": u.light_cone,
            "light_cone_rank": u.light_cone_rank,
            "ultimate_rule": u.ult_rule_text(),
            "cadence_override": u.ult_override,
            "notes": list(u.notes),
            "unmodeled": list(u.unmodeled),
            "start_advance": 40 if u.start_ap > 0 else 0,
        }


# ---------------------------------------------------------------------------
# 结果整理 / 供 UI 使用的工具函数（纯函数，便于测试）
# ---------------------------------------------------------------------------

def _event_kind_label(kind: str) -> str:
    return {
        "turn": "回合", "ultimate": "终结技", "aha": "阿哈时刻", "extra_aha": "额外阿哈",
        "gear_start": "开场",
    }.get(kind, "事件")


def _format_event(ev: dict, offset: float) -> dict:
    av = max(0.0, ev["t"] - offset)
    return {
        "av": round(av, 2),
        "av_text": f"{av:.2f}",
        "actor": ev["actor"],
        "kind": ev["kind"],
        "kind_label": _event_kind_label(ev["kind"]),
        "action": ev["action"],
        "detail": ev["detail"],
    }


def build_result(team: list[dict], *, aha_enabled: bool = True, anchor_turns: int = DEFAULT_ANCHOR,
                 cadence_overrides: Optional[list[str]] = None, allow_ultimates: bool = True) -> dict:
    calc = RotationCalculator(team, aha_enabled=aha_enabled, anchor_turns=anchor_turns,
                              cadence_overrides=cadence_overrides, allow_ultimates=allow_ultimates)
    raw = calc.run()
    has_aha = raw["has_aha"]
    has_advance = any(u.target_advance_pct > 0 or u.ddd_pct > 0 or u.eagle4 for u in calc.units)
    if has_aha:
        archetype = "欢愉 · 阿哈时刻队"
        archetype_hint = "自动纳入阿哈时刻，并使用欢愉角色速度公式动态计算其行动间隔。"
    elif has_advance:
        archetype = "拉条循环队"
        archetype_hint = "识别到战技/终结技/光锥带来的行动提前，已按行动点模型展开。"
    else:
        archetype = "通用速度轴"
        archetype_hint = "没有识别到会改变行动轴的角色/装备拉条，按面板速度排出时间线。"

    opening = [_format_event(e, 0.0) for e in raw["opening_events"]]
    loop = [_format_event(e, calc.loop_start_time) for e in raw["loop_events"]]
    # 启动轴若包含开场事件但 loop_start_time 为 0 的特殊情况，偏移量按 0。
    notes = []
    if raw["has_opening"]:
        notes.append(f"启动轴：从战斗开始到一次性开场效果全部结束（{raw['opening_av']:.2f} AV）。")
    else:
        notes.append("该配队没有独立启动轴：开场没有翁瓦克/首动终结技等一次性效果，第一轮就按稳态循环展开。")
    notes.append(
        f"循环轴：以 1 号位（主C）连续 {raw['anchor_turns']} 次行动的稳态窗口采样，窗口长 {raw['loop_av']:.2f} AV。"
        "循环轴是便于阅读的代表性时间切片；不同速度组合的相位可能在更长时间后才完全重合。"
    )
    if has_aha:
        notes.append(f"阿哈时刻速度 = {raw['aha_speed_detail']}（社区常用的近似公式；按面板速度计算）。")
        notes.append("阿哈额外回合由爻光终结技触发；星神★阿哈首次终结技使阿哈行动提前100%。笑点/好活/欢愉伤害不在此阶段计算。")
    notes.append("所有角色每回合只记一次行动；战技/普攻的具体伤害、目标选择与资源（战技点/能量）未逐点模拟。")

    included = [
        "行动值基础模型：AV=(10000-行动点)/速度；行动提前 p% ⇔ 行动点 +100×p",
    ]
    excluded = [
        "伤害、欢愉伤害、笑点/好活倍率、双暴、击破、持续伤害与治疗/护盾数值",
        "暴击/增伤/攻击/防御等非速度属性（不改变行动轴，故不进入时间轴）",
        "逐点能量与受击/击杀/回能光锥：终结技统一按“自动模板或手动节奏”触发",
        "未识别的角色专属行动提前/延后、额外回合、召唤物/忆灵独立行动条、速度变化与减速/推条",
        "遗器「骇域漫游的信使」4件的全队加速等持续速度buff未纳入；面板速度已包含静态装备速度",
        "新角色/新光锥未列在规则表中时不猜测其机制；只按速度与已填终结技节奏排轴",
    ]
    for u in calc.units:
        for note in u.notes:
            included.append(f"{u.name}：{note}")
        for note in u.unmodeled:
            excluded.append(f"{u.name}：{note}")
    # 去重但保持顺序
    def uniq(items):
        seen = set(); out = []
        for item in items:
            if item not in seen:
                seen.add(item); out.append(item)
        return out

    return {
        "ok": True,
        "team_name": " / ".join(u.name for u in calc.units),
        "archetype": archetype,
        "archetype_hint": archetype_hint,
        "has_opening": bool(raw["has_opening"]),
        "has_aha": has_aha,
        "aha_speed": raw["aha_speed"],
        "aha_speed_detail": raw["aha_speed_detail"],
        "opening_av": raw["opening_av"],
        "loop_av": raw["loop_av"],
        "anchor_turns": raw["anchor_turns"],
        "opening": opening,
        "loop": loop,
        "loop_action_counts": raw["loop_action_counts"],
        "units": raw["units"],
        "notes": notes,
        "included": uniq(included),
        "not_modeled": uniq(excluded),
    }
