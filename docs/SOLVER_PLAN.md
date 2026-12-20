# 排轴工作台：排轴求解器重构计划（先确认，后实现）

> 状态：阶段2b/3/4a/4b完成；阶段5 UI已接真实账号配队（约65 tests OK；新exe已重建；unmodeled_for_request显式展示；结果approx非最优保证）；验证版selftest/solver-preview/ui-smoke exit0。

## 一、仓库理解

### 1. 技术栈与入口

- Python 3.12 + PySide6 6.12.1 / Qt Quick（QML）+ Direct3D 11 RHI；PyInstaller 单文件打包（`build_exe.ps1`）。
- `run.py` → `hsrbot.qt_main.main()` → `QQmlApplicationEngine` 加载 `hsrbot/qml/Main.qml`；控制器 `hsrbot.qt_backend.UiBackend` 通过 Qt context property `backend` 提供给 QML。
- 设置保存为 `settings.json` schema 5（`hsrbot/qt_backend.py` 的 `_load_settings` / `saveSettings`，`hsrbot/config.py` 提供路径与版本）。
- 源码运行依赖 `vendor/`（内部包含 PySide6/Qt runtime）；构建资源路径由 `RESOURCE_DIR` 决定，QML 通过 `--add-data hsrbot\\qml` 进包。

### 2. 当前 UI

- `hsrbot/qml/Main.qml`：侧栏（货币战争/账号/排轴/设置）+ 页面 Loader 过渡。
- `hsrbot/qml/RotationPage.qml`：当前排轴工作台，仅调用 `backend.computeRotation()`；配队槽、终结技节奏覆盖、循环锚点、结果卡片、角色选择 Popup 已有。
- 调用链：QML `backend.computeRotation()` → `UiBackend.computeRotation()` → `hsrbot.rotation.build_result()` → `rotationResult` → QML 逐条渲染 `opening/loop/units/notes`。
- 当前求解同步运行在 GUI 线程；无后台 worker、进度、取消、节点预算。

### 3. 现有数据链与账号数据模型

- 米游社流程：扫码 QR → `get_roles()` → `fetch_avatar_info()` → `build_miyoushe_profile_payload()` → `parse_profile()` → `save_cache()`。
- `parse_profile` 输出结构（`account.py` `_normalize_character`，约 335–392 行）：
  - 角色：`id, name, rarity, level, rank, path, element, element_color`
  - `skills`: `[{name,type,level,max_level}]`（已收敛的摘要）
  - `light_cone`: `{name,rarity,rank,level,icon}` 或空
  - `relics`: `[{slot,slot_name,name,rarity,level,main:{name,display},subs:[...],score,grade}]`
  - `relic_sets`: `[{name,count,icon}]`
  - `stats`: `[{name,display}]`（**展示字符串**，如“速度 188”“暴击率 72.4%”；顺序见 `STAT_ORDER`）
  - `cultivation, cultivation_parts, relic_average, relic_best`
- 缓存文件 `account_cache.json` 由 `save_cache/load_cache` 管理；本机缓存包含 48 个角色（示例，不写入源码）。
- `flow.py`/`capture.py`/`ocr.py` 是货币战争屏幕自动化；与离线排轴求解器无直接复用关系，仅共享配置与运行目录约定。

### 4. 现有排轴引擎（v1.1.0）

- `hsrbot/rotation.py`：`RotationUnit`、`make_unit()`、`RotationCalculator`、`build_result()`。
- 已实现：
  - 事件驱动 AV：`10000` 行动点=1 动；行动提前/延后按 `100×百分比` 调行动点；同 AV 批处理；Aha 独立行动者。
  - 启动轴/稳态窗口、Aha 速度公式、少量角色/光锥/遗器规则。
- 本质是**模板式行动值可视化**，不是优化器：
  - 每角色每轮回合视为固定“行动”；终结技节奏由自动模板/手动下拉触发，没有真实能量约束。
  - 无战技点、无 Buff/Debuff、无目标选择、无伤害、无敌人/受击、无冷却/层数/韧性/阶段。
  - 规则硬编码在 `make_unit()` 的 if/elif 中（角色名特判）；不满足新要求“不得硬编码角色名和数值绕过数据模型”。
  - 结果没有搜索空间、节点数、上下界、exact/approx 标记、自动战斗基线。
- `docs/ROTATION_MODEL.md` 已如实记录现有边界。


## 数据层与账号输入边界（阶段 0 验收项）

以下为对用户补充硬约束的正式设计，不是建议：

1. **数据表按全角色池设计**，不以当前账号绑定的 48 个角色为 schema 边界，也不以第一里程碑 4 个角色为 schema 边界。当前账号只作为账号输入样本；其他账号可能绑定完全不同的角色/光锥/遗器。完整字段模板、枚举、稳定 ID 规则、版本规则见 [`docs/SOLVER_SCHEMA.md`](SOLVER_SCHEMA.md)。
2. **账号数据只是填表输入**：`account.py` 的 `parse_profile()` / `_normalize_character()` 输出先转成 `UnitConfig`，只用于填 `SolverRequest.team`。求解器一律通过稳定的 `character_id / light_cone_id / relic_set_id` 从全角色池数据表读取机制/数值，再与账号面板合并。代码中禁止以角色名 if/elif 特判机制。
3. **机制数值与账号面板分离**：账号缓存提供面板速度、等级、星魂、技能等级、已装备光锥叠影与遗器词条；数据表提供技能 params、星魂/行迹/光锥/遗器效果、敌人参数、状态定义。找不到/解析不了的值进入 `missing_fields` 或 `unmodeled`，不得用默认值静默补齐。
4. **数据表独立版本化**：`schema_version`（SemVer）与 `data_version`（日期阶段号）独立；新增角色/光锥/遗器/敌人时只追加数据行，不改程序结构；破坏性字段更改升 major，新增可选字段升 minor。旧版本数据加载时若主版本不兼容必须报错，不静默迁移。
5. **未知 ID / 缺失字段 / 未确认机制**：进入 `missing_fields` / `unmodeled`，不得静默默认；可阻止 “optimal” 标记——`SolverResult.unmodeled` 非空时 `status` 不得为 `optimal`，只能是 `approx` 或 `insufficient_info`。未建模机制在排轴 UI 结果卡片显著显示，用户看到“最优轴”必须同时看到未计入项。
6. **来源标注**：每个含数值的数据块（技能/行迹/星魂/光锥叠影/遗器套/敌人）必须有 `source`（dataset、file、record_id、sha256、url、commit、retrieved_at）；外部通用规则用 `external_reference`；第一里程碑的 fixture 敌人用 `hand_authored_milestone_fixture`。无来源的数值不得加入数据表。
7. **第一里程碑 4 角色切片**：选定 4 名账号已有且无强化形态歧义的经典角色：姬子 1003、停云 1202、布洛妮娅 1101、娜塔莎 1105。已填：4 个角色全部基础技能/行迹/星魂记录、其已装备的 4 个光锥（银河铁道之夜/舞！舞！舞！/但战斗还未结束/一场术后对话，叠影1..5全录）、2 个遗器套（毁烬焚骨的大公/停转的萨尔索图）、一个明确标注为 fixture 的确定性敌人 `training_v1`（80级、防御1000、全抗0、火弱点、韧性120、速度100、无阶段/锁血/召唤物）。其余角色/装备/敌人缺失时不猜测，报 missing/unmodeled，留待后续数据行增量。

## 二、可复用模块

| 现有资产 | 复用方式 | 注意 |
|---|---|---|
| `config.py` 路径/settings | 复用 `RESOURCE_DIR`、`SETTINGS_FILE`、版本号 | 新数据文件需进打包 add-data |
| `account.py` `parse_profile/load_cache` | 作为账号输入层；转换为 `UnitConfig` | 显示字符串需解析+校验；缺字段上报，不静默默认 |
| `qt_backend.py` 设置/团队状态/信号 | 复用 `teamSlots`、`rotationResult`、persistent schema 5 思路 | 求解改后台任务，不阻塞 UI；保留旧字段兼容 |
| `qt_backend.py` `_poll_events` / QTimer 模式 | 参考/替换为 Qt worker 线程 + 信号 | 现有账号/OCR 线程仍可保留 |
| `RotationPage.qml` 的配队槽/弹窗/时间线 `EventRow` | 复用 UI 结构与视觉；结果结构升级后适配 | 增加进度/取消/exact-approx/基线对比区块 |
| `rotation.py` AV 公式与事件概念 | 可抽为 `battle_simulator` 的基础，但需重构 | 删除角色名硬编码；拆到版本化数据表 |
| 现有 selftest / 截图流程 | 继续扩展；为求解器新增 `tests/` 单测 | 验收要求独立暴力枚举对照 |


## 接口契约（v1.0.0，阶段 0 冻结，后续只按 SemVer 变更）

契约落在 `hsrbot/solver/schema.py`；阶段 0 为 1.0.0；阶段 2 增加 `ActionRecord.effect_log`、状态 `magnitude/base_speed/level` 等向后兼容字段，`CONTRACT_VERSION = "1.1.0"`，`STATE_SNAPSHOT_VERSION = "1.1.0"`（minor 变更，已登记）。阶段 3 搜索器、阶段 4 自动基线、阶段 6 测试均以本格式为准，UI 只是消费者。禁止静默改字段。

### 序列化

- 所有 dataclass 通过 `to_dict()` 转 JSON-friendly dict；数值 float 输出统一舍入到 9 位；枚举用以下小写字符串常量。
- `SolverRequest`: `schema_version, data_version, game_version, team:[UnitConfig], enemy:EnemyConfig, objective:ObjectiveSpec, limits:SolverLimits, initial_state:InitialState, random:RandomSpec, allow_condition_solution:bool`
- `UnitConfig`: `unit_id, character_id, name, level, eidolon, path, element, speed, stats:{...}, max_energy, light_cone_id, light_cone_name, light_cone_superimposition, light_cone_level, relic_ids[], relic_set_counts{set_id:count}, relic_set_ids[], skill_levels{type:level}, skill_variant, source{}`
- `EnemyConfig`: `enemy_id, name, level, max_hp, defense, resistances{}, weakness[], toughness, toughness_max, speed, phase, phases[], summons[], action_profile_id, source{}`
- `ObjectiveSpec`: `type ∈ {expected_damage_in_window, kill_time, ot_remaining_av, custom}, av_window, cycle_limit, target_turns, tie_breakers`（默认 `["total_damage","earlier_av","higher_end_sp"]`）
- `SolverLimits`: `mode ∈ {exact, approx}, beam_width, max_nodes, time_limit_ms, allow_fallback`
- `RandomSpec`: `crit_model ∈ {expected, fixed}, seed`；`fixed` 必须带 seed，开发中走独立分支，不混入期望路径。
- `SolverResult`: `contract_version, solver_version, status ∈ {optimal, approx, insufficient_info, cancelled, budget_exhausted, error}, search:SearchInfo, objective:{...}, timeline:[ActionRecord], baseline:dict|null, missing_fields:[MissingField], assumptions:[], unmodeled:[], sensitivity:[], error:str`
- `SearchInfo`: `mode, proven_optimal, beam_width, nodes_expanded, nodes_generated, cache_hits, elapsed_ms, max_nodes, upper_bound, lower_bound, pruning_stats{}, stop_reason`
- `MissingField`: `path, needed_for, impact, required_for_mode, reason`

### ActionRecord（每步时间线/搜索日志；AV 必须由模拟器事件队列给出）

字段冻结：
`step:int, av:float, actor_id:str, actor_name:str, action_type:str (basic|skill|ultimate|wait|enemy_action), target_ids:[str], state_before_hash:str, state_after_hash:str, state_before:StateSnapshot, state_after:StateSnapshot, legality_checks:[str], damage_delta:float, damage_cumulative:float, sp_before:float, sp_after:float, energy_before:{unit_id:float}, energy_after:{unit_id:float}, buffs_before:[{owner_id,...status}], buffs_after:[...], selected_by:str, note:str, effect_log:[{op,...}]`

- 每步必须由 BattleSimulator 的统一状态迁移生成；不允许脚本手写 `av` 或跳过合法性检查。
- 阶段 1 的 `damage_delta=0、damage_cumulative=0`；阶段 2 起由 DamageEngine 填入，字段不改变。

### StateSnapshot（也用于 BattleState.snapshot()/state_hash()）

```json
{
  "snapshot_version": "1.0.0", "state_hash": "sha256:...", "now_av": 0.0,
  "skill_points": 3.0, "skill_points_max": 5.0,
  "units": [{"unit_id":"...","alive":true,"hp":0,"max_hp":0,"energy":0,"energy_max":0,"speed":100,"action_points":0,
             "statuses":[{"status_id":"...","source_id":"...","stacks":1,"remaining":1,"duration_unit":"turn","tick_target_id":"..."}],
             "cooldowns":{}, "resources":{}}],
  "enemies": [{"enemy_id":"...","alive":true,"hp":0,"max_hp":0,"defense":0,"resistances":{},"weakness":[],"toughness":0,"toughness_max":0,
               "speed":100,"action_points":0,"phase":"phase1","statuses":[],"cooldowns":{},"resources":{}}],
  "summons": [{"summon_id":"...","owner_id":"...","active":true,"hp":0,"max_hp":0,"speed":100,"action_points":0,"statuses":[],"cooldowns":{},"resources":{}}],
  "global_resources": {}
}
```

哈希规范化（`hsrbot/solver/state.py`）：Units/Enemies/Summons 按稳定 ID 排序；statuses 排序并合并同 `(status_id,source_id,duration_unit,remaining,tick_target_id)` 的 stacks；hp/energy/resources 取 4 位小数，AV/AP/speed/duration 取 6 位小数；0 冷却/0 资源与缺省等价；不包含显示名、UI 临时字段或 source 注释。hash 为 canonical payload 的 SHA-256（前缀 `sha256:`）。语义等价测试与差异测试在 `hsrbot/solver/tests/test_state.py`。

## 三、缺口清单（必须补齐）

1. **数据层缺失（最高优先级）**
   - 没有结构化的角色技能倍率/能量/初始能量/行迹/星魂/层数/冷却/目标规则表。
   - 没有光锥叠影效果的数值化数据（目前仅名字/叠数/等级）。
   - 遗器仅摘要（名称/数量/display）；没有逐槽主副词条数值/小数精确值、套装效果的完整结构化规则。
   - 没有敌人配置：等级、防御、抗性、弱点、韧性/削韧、速度、攻击模式、阶段/锁血、敌方 Buff/Debuff、目标数量。
   - 没有 Buff/Debuff 定义（类型、乘区、持续时间单位、叠层、刷新/覆盖规则）、状态门槛/击杀触发等。
   - 没有数据来源/版本/适用游戏版本的 provenance 字段。

2. **模拟器缺口**
   - 缺真实能量（初始/上限/回能系数/技能回能/受击/击杀/光锥回能）。
   - 缺战技点初始/上限/消耗/恢复、可行动性合法性。
   - 缺 Buff/Debuff 的逐次追踪与覆盖率、按行动次数/AV/回合的计时差异。
   - 缺终结技插入时机的决策变量（当前只按固定节奏/用户下拉）。
   - 缺敌方行动、受击回能、韧性/击破、阶段转换、目标选择（主目标/扩散/AOE）。
   - 缺速度临时变化（加速/减速、拉条/推条时序、行动点非负/上限）、额外回合/追加攻击/召唤物/忆灵独立轴。

3. **伤害引擎缺口**
   - 完全没有伤害计算。
   - 缺独立乘区模型（倍率 × 攻击/生命基数 × 增伤 × 暴击期望 × 易伤 × 抗性 × 防御 × 减伤/无视防御等）、暴击期望公式、防御/抗性穿透、AOE/多目标、持续伤害/击破/欢愉/记忆等特殊体系。
   - 缺伤害事件日志与累计。

4. **搜索与证明缺口**
   - 无 `ActionGenerator`、无状态哈希/等价类、无记忆化/剪枝/搜索。
   - 无 exact/approx 区分、无 beam width/节点上限/剪枝原因/上下界输出。
   - 无自动战斗基线。
   - 无小规模暴力枚举对照测试。

5. **工程与 UI 缺口**
   - `computeRotation` 同步阻塞主线程；无进度/取消/耗时/节点数。
   - `rotationResult` 只有时间线，不含每步状态快照/伤害/合法性/基线差。
   - 缺缺失字段报告/配置校验；缺参数化条件解/符号解 UI。

## 四、目标模块划分（新增，不改旧 v1.1 数据契约前先兼容）

建议新增包 `hsrbot/solver/`，并保留旧 `rotation.py` 作为兼容只读层；新 UI 通过 adapter 逐步切换。

| 模块文件（建议） | 职责 |
|---|---|
| `hsrbot/solver/schema.py` | `SolverRequest/SolverResult`、单位/敌人/目标/初始状态/上限的数据类与 JSON schema、版本号、校验、缺失字段清单 |
| `hsrbot/solver/data_loader.py` | 读取版本化数据表：角色/光锥/遗器/敌人/状态定义；字段完整性与来源元数据 |
| `hsrbot/solver/battle_sim.py` | 行动值事件队列、速度变化、拉条/推条、普通行动、终结技插入、敌人行动、窗口结束；不写死“满能就放” |
| `hsrbot/solver/damage_engine.py` | 独立乘区伤害、暴击期望/固定暴击+种子、AOE/多目标、特殊伤害接口、每步伤害增量日志 |
| `hsrbot/solver/state.py` | 状态表示、规范化、可验证的哈希/等价判断；能量档位、SP、Buff/Debuff 剩余量、韧/阶段、行动队列 |
| `hsrbot/solver/action_generator.py` | 由规则表枚举角色合法动作（普攻/战技/终结技/等待等）并过滤硬约束 |
| `hsrbot/solver/search_solver.py` | exact：穷举/迭代加深/DP/可证明上界剪枝；approx：束搜索/局部搜索（只能标记为近似），记录节点、剪枝原因、上下界 |
| `hsrbot/solver/auto_baseline.py` | 确定性自动战斗基线，使用同一模拟器/伤害引擎；用于逐步对比 |
| `hsrbot/solver/exporter.py` | 输出 JSON 和 UI 时间线：每步行动、状态快照、伤害增量/累计、SP/能量、Buff 覆盖、求解模式、基线对比 |
| `hsrbot/solver/worker.py` | Qt `QThread`/`QThreadPool` 后台执行：progress、取消、node/time budget；缓存伤害与状态评估 |
| `hsrbot/solver/tests/` | 伤害/AV/约束/搜索正确性/基线/缺配置/性能单测 |
| 数据目录（建议 `data/solver/` 或 `hsrbot/solver_data/`） | `characters.json`、`light_cones.json`、`relic_sets.json`、`enemies.json`、`mechanics.schema.json`；**不写 Python if/elif 角色特判** |

> QML 对应字段保持向后兼容：新 `rotationResult.schema_version=2` 增加 `mode/status/proof/baseline/timeline` 等，`RotationPage.qml` 通过 adapter 逐步展示；旧 `opening/loop` 字段可在过渡期保留只读。

## 五、核心接口草案（确认后落为 dataclass + JSON schema）

### SolverRequest（输入）

```text
schema_version: str
data_version: str
game_version: str
team: list[UnitConfig]            # 1..4；每项 character_id / level / eidolon / path / element
                                  # speed 等可由账号缓存转换，也允许用户显式覆盖并记录来源
enemy: EnemyConfig                # id, level, defense, resistances, weakness, toughness, speed,
                                  # phases, target_count, action_pattern
objective: ObjectiveSpec          # type: expected_damage_in_window (默认) | kill_time | ot_remaining_av | other
                                  # av_window / cycle_limit / target_turns; tie-breakers
limits: SolverLimits              # mode: exact|approx, beam_width, max_nodes, time_limit_ms, allow_fallback
initial_state: InitialState       # initial_sp, energy per unit, initial buffs/debuffs/stacks/cooldowns
random: RandomSpec                # crit_model="expected" 默认；fixed 时需 seed
```

`UnitConfig` 至少：
`character_id, name, level, eidolon(rank), path, element, speed, light_cone_id, light_cone_superimposition, light_cone_level, relic_ids, relic_set_counts, skill_levels, traces, extra_overrides`。
每个数值附 `source`: `"account_cache" | "solver_data" | "user_override"`，来源不明的字段进入 missing 报告。

`MissingFieldReport`：`path`（如 `team[0].energy_max`）、`needed_for`（如 `terminate_legal_check` / `damage.defense`）、`impact`、`required_for_mode`（exact/approx）；**绝不默认填猜测值**。

### SolverResult（输出）

```text
schema_version, solver_version, status:
  "optimal" | "approx" | "insufficient_info" | "cancelled" | "budget_exhausted" | "error"
search: {mode, proven_optimal, beam_width, nodes_expanded, nodes_generated,
         cache_hits, elapsed_ms, max_nodes, upper_bound, lower_bound,
         pruning_stats, stop_reason}
objective: {type, av_window, score_expected, score_fixed_seed, ...}
timeline: [ActionRecord]          # 仅合法、由模拟器推演的行动；不可含手写 AV
baseline: {mode, score, timeline, diff_points:[...]}  # 同模拟器自动战斗
missing_fields: [...]
assumptions: [...]
unmodeled: [...]
sensitivity: [...]
```

`ActionRecord`：`step, av, actor_id, action_type, target, state_before_hash, state_after_hash, legality_checks, damage_delta, damage_cumulative, sp_before/after, energy_before/after, buffs_before/after, ult_ready, selected_by(reason), note`。
每个时间线步必须来自同一确定性状态迁移；若 exact 无可行解或信息不足，不得伪造。

### UI adapter 约定

- 后端启动 worker 后立刻返回；QML 订阅 `rotationProgress(step, nodes, elapsed_ms)`、`rotationFinished(result)`、`rotationFailed(error)`、`rotationCancelled`。
- UI 顶部显示：`search.mode`（exact/approx）、`proven_optimal`、节点数、耗时、预算是否用尽；若 approximate，明确 `beam_width`/近似原因；若 insufficient_info，显示缺失字段及受影响目标函数，不显示数值轴。
- 结果区保留现有配队/节奏/角色选择；新增“求解结果 / 自动战斗基线对比 / 缺失配置 / 搜索日志”标签或分区。
- 约束：后台线程不得碰 Qt GUI；通过信号把不可变结果送回主线程；取消只设协作标志，节点上限/时间上限在扩展循环检查。

## 六、分阶段实施计划（每阶段提交可运行代码+测试，确认后开始）

### 阶段 0：契约与数据（建议先做，不接搜索）
- 新增 `schema.py`、`data_loader.py`、数据目录样例与 JSON schema；
- 将现有 `RotationUnit` 中角色特判迁移为数据驱动规则（只覆盖已有已确认规则；不新增猜测）；
- 实现 `SolverRequest` 校验与缺失字段报告；
- 单测：缺字段、未知角色/光锥、版本不兼容、账号缓存字段转换（速度字符串→数值）。

### 阶段 1：确定性战斗模拟器 + 状态
- `battle_sim.py` + `state.py`：AV 事件、速度变化、拉条/推条、普通行动、终结技插入（作为动作）、敌方行动/窗口结束；
- 能量/SP/Buff 持续量、冷却/层数的状态迁移；状态哈希与等价测试；
- 先做小规模可验证状态；无伤害，但事件日志/状态快照可查。
- 单测：拉条与速度变化顺序、推条、能量不足不可开大、SP 不可负、Buff 过期不再享受、状态哈希等价。

### 阶段 2：伤害引擎
- `damage_engine.py`：独立乘区、暴击期望、防御/抗性/穿透、AOE/多目标；
- 特殊体系接口 + 明确支持的 damage_type；未支持的伤害类型返回 missing/unmodeled，不退化成直伤；
- 单测：各乘区独立、防御公式、抗性穿透、暴击期望、固定暴击 seed、特殊伤害分离。
- 先在小型确定性单敌人配置上验证；不要求全 48 角色一次到位。

### 阶段 3：动作枚举与 exact 搜索

**概率（proc）搜索可比性规则（必须在阶段2b内定稿）——采用方案 B：同一 proc 序列比较。**
- 搜索状态除 BattleState 外必须包含 `proc_history`（seed、event_key、passive_id、roll、success 的有序记录）；proc 结果写入 `BattleState.global_resources["proc_history"]`，属于 state_hash 与去重键的一部分。
- 搜索评分模型：固定 `random.seed` 的确定性 proc 分支（不使用“期望战技点”评分）。两个节点只有在 proc_history 与当前状态都相同/等价时才可比与合并；不同 proc 结果的节点不能直接比较得分。
- 合法性检查模型：与执行模型一致，SP 扣费在概率分支之前；proc 返还只按实际 success 分支加 SP 并 clamp 到上限；不使用“期望值上界”放行非法动作。当 seed 缺失时，禁止默认0：返回 missing_fields(`random.seed`) 并保留 unmodeled。
- 最终输出：只要搜索/切片包含可能激活的 proc（如布洛妮娅E1），结果状态只能是 `approx`，不得标 `optimal`；日志保留 proc_history 与 seed 供复现。若未来改为方案A/C，必须升契约并在 schema/plan 记录，不得静默切换。
- 第一个测试对象：布洛妮娅E1（固定种子、同 proc 序列重复可复现；不同 proc 序列不合并）。

- `action_generator.py` + `search_solver.py`；
- 小规模穷举/迭代加深/记忆化；可证明上界只能作上界并标注保守；
- 每个关键节点记录候选动作/评分/剪枝原因；exact 与独立暴力枚举对照一致；
- 节点/time budget、取消；若状态空间超限，返回 `budget_exhausted` 或按 `allow_fallback` 转 approx。

### 阶段 4：approx 束搜索 + 自动战斗基线
- `beam_width` 可配置；明确标注 approx，记录候选数/最终评分/触顶；不得把 beam 结果称 optimal；
- `auto_baseline.py` 使用同一模拟器/伤害引擎模拟内置自动战斗规则；基线可复现，差异必须能归因（buff 覆盖/SP/终结技时机/行动次数）；
- 单测：beam 结果不优于 exact 上界；基线复现；差异点>=3 条。

### 阶段 5：UI 接入与结果导出
- `worker.py` + `UiBackend` 后台信号；QML 增加进度/取消/节点数/模式/基线差异/缺失配置；
- 保留 v1.1 旧模板时间线作为 legacy 视图/兼容字段；新 solver 结果通过 adapter 展示；
- 导出 JSON 与时间线数据；QML 警告 0；取消后状态可恢复；UI 不阻塞。

### 阶段 6：验收、性能与打包
- 七类测试：伤害、行动值、约束、搜索正确性、自动基线、缺配置、性能；
- 给定完整配置输出轴表格/每步伤害与状态快照/总伤/模式/与自动战斗基线逐动差异；
- 信息不足只输出缺失字段/条件解；无法证明最优显示“近似最优”及原因；
- 更新 README/RELEASE_NOTES、版本号、打包 exe，运行 `--selftest` 与 `--ui-smoke`。

## 七、风险与假设（需确认）

### 风险
1. **机制数据量大、版本更新快**：48 角色 + 光锥 + 新套装/忆灵/欢愉；数据表需要来源、游戏版本与缺口清单。先限定已确认机制切片，不以“全角色全机制”承诺。
2. **状态空间爆炸**：4 人 × 多动作 × 终结技时机 × 目标 × Buff/层数；exact 仅适合小规模。必须保留 approx 模式、预算与可审计上界，不能把 beam 当 exact。
3. **伤害/特殊体系复杂**：欢愉、记忆/忆灵、击破、DoT、追加攻击、AOE 等多体系；接口隔离，未建模类型明确返回缺失/未支持，不套直伤公式。
4. **数据解析风险**：账号 `stats`/`relic` 当前多为 display 字符串；需解析与范围校验，遇到缺失/歧义不得静默默认。
5. **UI 性能**：求解耗时可能远超现有 AV 模板；必须 Qt 后台线程、不可变快照、取消/节点预算；缓存键需包含数据版本/种子/状态哈希。
6. **原创与合规**：规则表/数据来源公开资料注明版本与链接，不复制现成求解器代码；LLM/网络绝不参与运行时决策。
7. **可证明性工作量**：可证明的 admissible 上界可能很松；宁可 exact 范围小，也不伪造证明。正式 exact 依赖独立暴力枚举测试与保守剪枝。

### 默认假设（确认前不写死代码）
- 目标函数默认：在给定行动值窗口内总期望伤害最大；平局按总伤害高 → 达成更早（AV 更小）→ 结束 SP 余量更高排序。
- 暴击默认用**暴击期望**；固定暴击必须显式切换并记录随机种子。
- 用户未提供完整配置时返回缺失字段/条件解，不静默补默认值；如用户明确选择“条件解/宽松估算”，结果必须标注条件并不得称最优。
- 求解器运行时只使用本地数据和代码；不使用 LLM/联网。
- 第一阶段建议**先选 1–2 个完整可验证配队 + 1 个确定性训练敌人**做端到端 exact 验收，然后再扩数据表；不一次覆盖全部 48 角色。

## 八、等确认的决策点

1. 是否批准以上模块边界与顺序（配置/模拟器 → 伤害 → 搜索 → 自动基线 → UI → 验收）？
2. 第一里程碑是否采用“小规模完整配置（例如：1 个主C + 2 个辅助 + 1 个生存，1 个确定性敌人，1 个 AV 窗口）先做 exact 并接自动基线”，随后再扩到用户实际欢愉队/其他队？
3. 默认目标函数、暴击期望、平局规则、缺少配置时的行为是否按第七节假设执行？
4. 运行时数据表由我们依据公开技能说明整理并标注来源/版本；对于尚未确认的角色/光锥/遗器机制，是否同意先列入缺失清单而不是猜测实现？
