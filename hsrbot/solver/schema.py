# -*- coding: utf-8 -*-
"""Solver contract v1.0.0（阶段 0 冻结）。

序列化规则：
- 所有 dataclass 通过 to_dict() 输出 JSON-friendly dict；枚举使用小写字符串常量。
- 字段名/语义的破坏性或新增变更必须提升 CONTRACT_VERSION（SemVer）并在
  docs/SOLVER_PLAN.md 的“接口契约”章节登记；禁止静默改字段。
- 后续字段变更走版本号：major=不兼容，minor=只增可选字段，patch=文档/校验修正。
- UI 只是 SolverResult 的消费者，不自行计算 AV、伤害或合法性。
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass
from typing import Any, Optional

CONTRACT_VERSION = "1.1.0"
STATE_SNAPSHOT_VERSION = "1.1.0"
SOLVER_VERSION = "0.2.0-stage2"


STAGE2B_ASSUMPTIONS = [
    "第一里程碑 fixture 敌人在阶段2b中不造成致死伤害/不进入攻击伤害模型；纯治疗、护盾、复活、解控类效果（P1）不计入当前窗口期望伤害目标函数。",
    "P2 保持在 unmodeled：击破/韧性、持续伤害、欢愉/记忆（忆灵）独立轴、敌人攻击伤害；当前目标函数只含直伤与已建模的附加伤害。",
    "未提供/未识别字段不默认填充；未执行且影响目标函数的 P0 项不得被声称为切片验收通过。",
]

SOLVER_STATUSES = ("optimal", "approx", "insufficient_info", "cancelled", "budget_exhausted", "error")
SEARCH_MODES = ("exact", "approx")
OBJECTIVE_TYPES = ("expected_damage_in_window", "kill_time", "ot_remaining_av", "custom")
CRIT_MODELS = ("expected", "fixed")


def to_plain(value: Any) -> Any:
    """Convert dataclasses/tuples to JSON-friendly primitives (stable order for lists kept)."""
    if is_dataclass(value):
        return {f.name: to_plain(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, dict):
        return {str(k): to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_plain(v) for v in value]
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return value
        return round(value, 9)
    return value


def _from_fields(cls, data: dict) -> Any:
    allowed = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in allowed})


@dataclass
class MissingField:
    path: str
    needed_for: str
    impact: str
    required_for_mode: str = "exact"
    reason: str = "missing"

    def to_dict(self) -> dict:
        return to_plain(self)


@dataclass
class RandomSpec:
    crit_model: str = "expected"          # expected | fixed（fixed 必须走独立分支并记录 seed）
    seed: Optional[int] = None

    def __post_init__(self):
        if self.crit_model not in CRIT_MODELS:
            raise ValueError(f"random.crit_model must be one of {CRIT_MODELS}")
        if self.crit_model == "fixed" and self.seed is None:
            raise ValueError("fixed crit_model requires an explicit seed")

    def to_dict(self) -> dict:
        return to_plain(self)


@dataclass
class SolverLimits:
    mode: str = "exact"                   # exact | approx
    beam_width: int = 32
    max_nodes: int = 200000
    time_limit_ms: int = 120000
    allow_fallback: bool = True

    def __post_init__(self):
        if self.mode not in SEARCH_MODES:
            raise ValueError(f"limits.mode must be one of {SEARCH_MODES}")
        if self.beam_width <= 0 or self.max_nodes <= 0 or self.time_limit_ms <= 0:
            raise ValueError("beam_width/max_nodes/time_limit_ms must be positive")

    def to_dict(self) -> dict:
        return to_plain(self)


@dataclass
class ObjectiveSpec:
    type: str = "expected_damage_in_window"
    av_window: Optional[float] = None
    cycle_limit: Optional[int] = None
    target_turns: Optional[int] = None
    tie_breakers: list[str] = field(default_factory=lambda: ["total_damage", "earlier_av", "higher_end_sp"])

    def __post_init__(self):
        if self.type not in OBJECTIVE_TYPES:
            raise ValueError(f"objective.type must be one of {OBJECTIVE_TYPES}")
        if self.type == "expected_damage_in_window" and self.av_window is None and self.cycle_limit is None:
            # 允许未指定窗口的条件请求，但调用方必须收到缺失字段（在 loader 层给出）。
            pass

    def to_dict(self) -> dict:
        return to_plain(self)


@dataclass
class InitialState:
    skill_points: float = 3.0
    energy: dict[str, float] = field(default_factory=dict)       # keyed by unit_id
    buffs: list[dict] = field(default_factory=list)              # keyed initial status instances
    resources: dict[str, dict] = field(default_factory=dict)     # unit_id -> resource map
    cooldowns: dict[str, dict] = field(default_factory=dict)     # unit_id -> cooldown id -> turns/AV
    enemy_hp: Optional[float] = None

    def to_dict(self) -> dict:
        return to_plain(self)


@dataclass
class UnitConfig:
    """账号输入转换后的单个角色；机制定义必须通过 character_id 从数据表读取。"""

    unit_id: str
    character_id: str
    name: str
    level: int = 80
    eidolon: int = 0
    path: str = ""
    element: str = ""
    speed: float = 0.0
    stats: dict[str, float] = field(default_factory=dict)
    max_energy: float = 0.0
    light_cone_id: Optional[str] = None
    light_cone_name: str = ""
    light_cone_superimposition: int = 0
    light_cone_level: int = 0
    relic_ids: list[str] = field(default_factory=list)
    relic_set_counts: dict[str, int] = field(default_factory=dict)
    relic_set_ids: list[str] = field(default_factory=list)
    skill_levels: dict[str, int] = field(default_factory=dict)
    skill_variant: str = "base"
    source: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return to_plain(self)


@dataclass
class EnemyConfig:
    enemy_id: str
    name: str
    level: int
    max_hp: float
    defense: float
    resistances: dict[str, float] = field(default_factory=dict)
    weakness: list[str] = field(default_factory=list)
    toughness: float = 0.0
    toughness_max: float = 0.0
    speed: float = 100.0
    phase: str = "phase1"
    phases: list[dict] = field(default_factory=list)       # 未来阶段转换；milestone 为空
    summons: list[dict] = field(default_factory=list)      # 未来召唤物；milestone 为空
    action_profile_id: str = "basic_attack"
    source: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return to_plain(self)


@dataclass
class SolverRequest:
    schema_version: str = CONTRACT_VERSION
    data_version: str = ""
    game_version: str = ""
    team: list[UnitConfig] = field(default_factory=list)
    enemy: Optional[EnemyConfig] = None
    objective: ObjectiveSpec = field(default_factory=ObjectiveSpec)
    limits: SolverLimits = field(default_factory=SolverLimits)
    initial_state: InitialState = field(default_factory=InitialState)
    random: RandomSpec = field(default_factory=RandomSpec)
    allow_condition_solution: bool = False

    def validate_basic(self) -> list[MissingField]:
        missing: list[MissingField] = []
        if not (1 <= len(self.team) <= 4):
            missing.append(MissingField("team", "request_validation", "必须选择 1–4 名角色", "exact", "invalid"))
        if self.enemy is None:
            missing.append(MissingField("enemy", "battle_simulator", "没有敌人则无法确定行动轴/伤害", "exact", "missing"))
        if self.objective.type == "expected_damage_in_window" and self.objective.av_window is None and self.objective.cycle_limit is None:
            missing.append(MissingField("objective.av_window", "objective", "没有 AV 窗口或轮次上限，窗口伤害目标未定义", "exact", "missing"))
        return missing

    def to_dict(self) -> dict:
        return to_plain(self)


@dataclass
class SearchInfo:
    mode: str = "exact"
    proven_optimal: bool = False
    beam_width: Optional[int] = None
    nodes_expanded: int = 0
    nodes_generated: int = 0
    cache_hits: int = 0
    elapsed_ms: int = 0
    max_nodes: int = 0
    upper_bound: Optional[float] = None
    lower_bound: Optional[float] = None
    pruning_stats: dict[str, int] = field(default_factory=dict)
    stop_reason: str = "not_started"

    def to_dict(self) -> dict:
        return to_plain(self)


@dataclass
class ActionRecord:
    """UI/结果导出/搜索日志共用的行动记录；AV 必须来自 BattleSimulator 的 now_av。

    v1.1.0（minor）：只增可选字段 effect_log；其余字段语义/顺序不变。
    """

    step: int
    av: float
    actor_id: str
    actor_name: str
    action_type: str                  # basic | skill | ultimate | wait | enemy_action
    target_ids: list[str] = field(default_factory=list)
    state_before_hash: str = ""
    state_after_hash: str = ""
    state_before: dict = field(default_factory=dict)   # StateSnapshot dict
    state_after: dict = field(default_factory=dict)
    legality_checks: list[str] = field(default_factory=list)
    damage_delta: float = 0.0
    damage_cumulative: float = 0.0
    sp_before: float = 0.0
    sp_after: float = 0.0
    energy_before: dict[str, float] = field(default_factory=dict)
    energy_after: dict[str, float] = field(default_factory=dict)
    buffs_before: list[dict] = field(default_factory=list)
    buffs_after: list[dict] = field(default_factory=list)
    selected_by: str = ""
    note: str = ""
    effect_log: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return to_plain(self)


@dataclass
class SolverResult:
    contract_version: str = CONTRACT_VERSION
    solver_version: str = SOLVER_VERSION
    status: str = "error"
    search: SearchInfo = field(default_factory=SearchInfo)
    objective: dict = field(default_factory=dict)
    timeline: list[ActionRecord] = field(default_factory=list)
    baseline: Optional[dict] = None
    missing_fields: list[MissingField] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=lambda: list(STAGE2B_ASSUMPTIONS))
    capability_gaps: list[str] = field(default_factory=lambda: ["P2: 击破/韧性、持续伤害DoT、欢愉/记忆独立轴、敌人攻击伤害（全局能力缺口，仅UI展示，不阻断）","待确认语义: 遗器115四件套“下一次追加移除旧层”vs“持续3回合”冲突；按部分接入，不计E，不进入exact_slice"])
    unmodeled_for_request: list[str] = field(default_factory=list)
    unmodeled: list[str] = field(default_factory=list)  # legacy 1.1 field; new code should use unmodeled_for_request/capability_gaps
    sensitivity: list[dict] = field(default_factory=list)
    error: str = ""

    def __post_init__(self):
        if self.status not in SOLVER_STATUSES:
            raise ValueError(f"status must be one of {SOLVER_STATUSES}")

    def to_dict(self) -> dict:
        return to_plain(self)


def parse_missing_fields(items: list[dict]) -> list[MissingField]:
    return [MissingField(**{k: v for k, v in item.items() if k in {f.name for f in fields(MissingField)}}) for item in items]


def finalize_status(result: SolverResult) -> SolverResult:
    """硬性收尾校验（阶段 2 起必须在搜索/导出返回前调用）。

    - missing_fields 非空 ⇒ 只能 insufficient_info；
    - unmodeled_for_request 非空 ⇒ 不得 optimal，只能是 approx 或 insufficient_info；
    - capability_gaps 非空不禁用；只用于 UI 明确展示全局能力缺口。
    - exact 模式的 optimal 必须 proven_optimal=True；否则降为 approx/insufficient_info。
    不修改时间线/评分，只修正状态标记并返回同一对象。
    """
    if result.missing_fields:
        result.status = "insufficient_info"
        return result
    if result.status == "optimal" and not (result.search.proven_optimal and result.search.mode == "exact"):
        result.status = "insufficient_info" if result.search.mode == "exact" else "approx"
    if result.unmodeled_for_request and result.status == "optimal":
        result.status = "insufficient_info" if result.search.mode == "exact" else "approx"
    if result.unmodeled_for_request and result.search.mode == "exact" and result.status == "approx":
        # exact 模式下存在未建模项，不具备“已证明”的含义；只能是信息不足。
        result.status = "insufficient_info"
    return result
