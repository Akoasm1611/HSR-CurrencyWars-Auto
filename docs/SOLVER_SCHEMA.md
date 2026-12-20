# 排轴求解器数据表 Schema（v1.0.0 数据 / v1.1.0 契约，阶段 0 定稿、阶段 2 扩展）

> 范围：**全角色池 schema**，不是当前账号 48 角色的裁剪，也不是第一里程碑 4 个角色数据的裁剪。第一里程碑只填 4 条角色数据 + 对应光锥/遗器/1 个敌人 fixture，但字段、枚举、稳定 ID 规则和索引从阶段 0 起按全池定义。新增角色/光锥/遗器/敌人时只追加记录，不改代码结构；若新增字段违反必填/类型，必须提升 schema 版本。

## 1. 文件与版本规则

数据文件位于 `hsrbot/solver/data/`：

| 文件 | record_kind | 当前 rows（里程碑） |
|---|---|---|
| `characters.json` | `character` | 4：姬子 1003、停云 1202、布洛妮娅 1101、娜塔莎 1105 |
| `light_cones.json` | `light_cone` | 4：银河铁道之夜 23000、舞！舞！舞！ 21018、但战斗还未结束 23003、一场术后对话 21000 |
| `relic_sets.json` | `relic_set` | 2：毁烬焚骨的大公 115、停转的萨尔索图 306 |
| `enemies.json` | `enemy` | 1：`training_v1`（手写确定性训练 fixture） |
| `statuses.json` | `status` | 0（全池字段模板已定义，后续追加） |

每个文件顶层字段：

```json
{
  "schema_version": "1.0.0",
  "data_version": "2026.12.20-stage0",
  "record_kind": "character",
  "game_version": "StarRailRes master 03907e798b46f9eb109a1f882055cdf49ce3d374 (2026-11-11T16:07:35Z)",
  "license_notice": "...",
  "sources": { "starrailres": { "repository": "...", "commit": "...", "commit_date": "...", "retrieved_at": "...", "license": "AGPL-3.0" } },
  "records": { "<stable_id>": { ... } }
}
```

版本规则（SemVer）：

- `schema_version`：**major** 不兼容/破坏性字段；**minor** 只增可选字段；**patch** 文档或校验修正。loader 只在主版本兼容时加载，否则拒绝而不是默默猜。
- `data_version`：日期/阶段号，例如 `2026.12.20-stage0`；数据行可以独立按 stable ID 追加/替换，无需升 schema minor。
- 每条记录必须自带 `source`（或按字段块分源）；顶层 `sources` 只是索引，不替代记录级来源。
- 同一 stable ID 不允许在同文件重复；跨文件 ID 命名空间独立。新游戏版本若同一 ID 的数值被官方修改，应更新 record/source 并升 `data_version`，旧记录的可追溯性由 git 历史/旧 data_version 保证。

## 2. 稳定 ID 与枚举

- `character.id` / `skill_id` / `trace_id` / `eidolon_id`：游戏/StarRailRes 数字 ID 的字符串形式（如 `1003`、`100301`）；不按显示名索引为内部主键，显示名只用于 UI/账号匹配。
- `light_cone.id`: 5 位数字字符串（如 `21018`）。
- `relic_set.id`: 数字字符串（如 `115`）。
- `enemy.id`: fixture 使用命名空间 `training_v1`；正式敌人用数据源稳定 ID，前缀规则后续在 `enemy_id` 文档登记。
- `status.id`: `<source_namespace>:<record_id>:<slug>`（如 `char:1202:blessing`），同一效果的不同来源必须不同 ID。
- 枚举（当前结构，不随 4 条样例裁剪）：
  - `path`: `destruction, hunt, erudition, harmony, nihility, preservation, abundance, remembrance, elation, trailblaze`
  - `element`: `physical, fire, ice, lightning, wind, quantum, imaginary`
  - `skill.type`: `basic, skill, ultimate, talent, technique, enhanced_basic, enhanced_skill, summon, memosprite_skill, passive, other`
  - `target_mode`: `single_enemy, blast, all_enemies, single_ally, all_allies, self, random_enemy, other`
  - `duration_unit`: `turn, av, permanent`
  - `effect.op`（未来全集；`*` 为后续阶段实现）：`action_advance, action_delay, speed_change, apply_status, remove_status, energy_restore, cooldown_change, resource_change, damage*, heal*, shield*, toughness_damage*, summon*, phase_transition*, extra_turn*, follow_up*`


## 2A. effect 类型全集（阶段 2 先定稿）与参数语义

数据表 / 效果解释器使用下列 **effect.op** 枚举；未实现的 op 只能进入 unmodeled，不能静默执行或套直伤公式：

- 已支持（阶段 2a 实现）：`damage`, `heal`, `apply_status`, `buff_apply`, `debuff_apply`（后两者映射 apply_status）, `remove_status`, `dispel`, `cleanse`, `energy_restore`, `action_advance`, `action_delay`, `speed_change`, `cooldown_change`, `resource_change`。
- 已定稿、后续阶段实现/接入（当前必须标未执行或 unmodeled）：`shield`, `toughness_damage`, `dot_apply`, `dot_tick`, `follow_up`, `extra_turn`, `revive`, `summon`, `phase_transition`。
- `core_effects` 的八个旧 op 全部保留并兼容：action_advance/action_delay/speed_change/apply_status/remove_status/energy_restore/cooldown_change/resource_change。

### 参数（params）语义

- 技能 `params` 是等级数组：`params[level-1]` 对应该技能当级参数；`level` 取账号缓存的技能等级并限制在 `1..max_level`。效果的 `param` / `magnitude_param` / `duration_param` / `percent_param` 均是**该等级参数向量的下标**，不是等级本身。
- `percent` 类字段（行动提前/延后、速度%、attack_pct、damage_bonus、crit_rate/crit_damage 等）在数据中统一为**小数比例**：0.5 = +50%（对应游戏描述里的 50%）；`energy_gain` 是点数，不是比例；`duration` 单位由 `duration_unit` 决定（`turn` 按目标回合，`av` 按行动值时钟，`permanent` 不过期）。
- `multiplier` / `param`（damage）是倍率小数（1.0 = 100% 攻击）；`energy_cost` 是终结技施放所需点数，`energy_gain` 是施放后恢复点数（可被账号 `energy_regen` 面板修正）。
- 回合计时基准：`turn` 类状态在**状态持有者/指定 tick_target 的回合结束**时减 1（施放当回合若 tick_target 正是该角色，当回合结束即扣 1）；`av` 类状态随事件队列推进扣除真实时间；冷却按角色回合结束减 1。不同目标的 Buff 各自独立追踪。
- `stacks` / `max_stacks` / `stack_mode`：`add` 叠层、`refresh` 刷新持续时间、`replace` 取较高剩余时间、`independent` 各自独立；状态规范化时同一 `(status_id, source_id, duration_unit, remaining, tick_target_id, magnitude)` 的 stacks 合并计数。
- `stat:<name>` 是通用属性状态约定（当前 DamageEngine 读取）：`stat:attack_pct`、`stat:hp_pct`、`stat:defense_pct`、`stat:damage_bonus`、`stat:crit_rate`、`stat:crit_damage`、`stat:speed_pct`、`stat:damage_taken`（易伤，挂在目标=敌人）、`stat:damage_reduction`、`stat:defense_reduction`、`stat:defense_ignore`、`stat:attack_flat`。`StatusState.magnitude` 保存数值参数；不同来源/不同 magnitude 不静默合并。
- 未支持的效果必须仍保留原始描述/params 到数据表，同时 effect interpreter 写入 `sim.unmodeled_effects` 与日志 `status:"unmodeled"`，上层 `finalize_status` 禁止 optimal。

### 阶段 2 契约 minor 变更（1.0.0 → 1.1.0，向后兼容）

- `ActionRecord.effect_log: list[dict]`：每步实际执行/跳过（unmodeled）的效果记录；旧字段不变。
- `StateSnapshot`：`StatusState` 增 `magnitude`；`UnitState/EnemyState` 增 `base_speed`，`EnemyState` 增 `level`（用于防御区公式）；`STATE_SNAPSHOT_VERSION` 与 `CONTRACT_VERSION` 升至 `1.1.0`。
- 新增 `schema.finalize_status(result)` 收尾校验：missing_fields 非空→insufficient_info；unmodeled 非空→不得 optimal（exact 下只能 insufficient_info）；exact optimal 必须 proven_optimal。


## 2B. 追加攻击 / 额外回合 / 附加伤害的数据字段（阶段 2b 先定稿）

角色/装备记录可带 `passives: [PassiveDef]`；`initial_resources: {resource_id: number}` 用于战斗开始资源（如姬子充能初始 1）。

`PassiveDef` 字段：`passive_id, name, trigger, condition?, eidolon_min?, consume_resources?, effects[], source?`。
- `trigger` 枚举：`after_attack_any`（任意我方造成伤害的攻击后）、`after_attack_self`（仅拥有者自己造成伤害的攻击后）、`after_ultimate?`、`on_kill?`、`turn_start?`（后三者后续阶段）。触发器只在**造成伤害的攻击动作**之后评估；不会在纯治疗/纯 buff 的终极技后误触发攻击型被动。
- `condition`：`resource_at_least / eidolon_min / has_status(on=attacker|self) / hp_pct_gte`；条件在每个事件点**逐次求值**，不使用平均覆盖率。
- `eidolon_min` / 效果 op 上的 `eidolon_min`：由 `UnitConfig.eidolon`（账号 `rank`）动态门控；0 魂不触发任何高魂效果。
- `follow_up`（追加攻击 immediate extra action）：`{op:"follow_up", skill_type:"talent|basic|skill"}`。执行语义：在当前 AV **立即**插入一条 `ActionRecord(action_type="follow_up")`，使用对应技能的效果/倍率；**不消耗回合、不重置/不增加任何行动点、不调用 `_finish_turn`、不推进 `advance_time`/行动队列**；`consume_resources` 在触发后扣除；每回合触发上限/消耗规则由被动条件/资源字段表达。追加攻击与布洛妮娅 100% 拉条是不同机制：前者是额外行动记录，后者是 `action_advance` 行动点变化。
- `additional_damage`：`{op:"additional_damage", source:"attacker|blessed_ally", ratio_from_status?:status_id, ratio_skill_type?, ratio_param?, status_id?, element, scaling_stat:"attack", eidolon_factor?:[{eidolon_min,factor}], tags}`。每条附加伤害是**独立 DamageEngine.compute/apply 实例**，写入 `effect_log(op="additional_damage", damage, packet)` 并累加到 `ActionRecord.damage_delta`；不继承主攻击的倍率或暴击结果（独立 `event_key` 与固定/期望暴击分支）。
- `action_type` 枚举在 1.1.0 基础上增加 `follow_up`（用于立即额外行动记录）；`ActionRecord.effect_log` 承载 passive/追加伤害日志。
- `status_id="char:1202:blessing"` 的 `magnitude` 存该次赐福的附加伤害比例；`source_id` 存施放赐福的停云 unit_id；`exclusive_status` 让最新赐福替换其他友方赐福。`stat:attack_pct` + `cap_percent_of_caster_attack_param` 在解释器里按施放者攻击力上限计算并转换为 `stat:attack_flat`。


## 2C. 阶段2b剩余P0的三项契约（继续写代码前定稿）

### C1 每回合触发上限与计数
- `PassiveDef.max_triggers_per_turn: int | null`：作用于该被动定义（不是角色全局），null=不限。
- 计数键：`trigger:{unit_id}:{passive_id}`，存放于 **UnitState.resources** 的普通数值项；因此进入状态快照与 state_hash。跨角色不共享；同一角色的所有触发来源共用同一被动计数。
- 重置时机：在计数所属角色的下一个正常回合开始时（`turn_start`，在行动/被动执行前）清零；额外回合不重置；AV 状态变化不重置。用于"每回合1次"的 E2 等。
- 计数检查在每次被动触发前进行；达到上限即跳过并记录 `trigger_limit_skipped`，不消耗资源/不掷概率。counter 写入状态快照后才能标记已执行。
- **清零交互补丁：** `follow_up`（立即追加攻击）、`extra_turn`（额外行动）、终结技插入（ultimate，不推进队列）**都不清零**触发计数；只有角色自己的正常队列回合开始才清零。若未来机制给予“真正的新回合”，必须显式建模为新的 normal turn_start 事件后才清零；不得把追加/额外行动当成新回合。

### C2 概率触发模型（布洛妮娅 E1）
- 数据：`proc` op `{op:"proc", chance:0.5, effects:[...]}`；`chance` 为小数概率。
- 本切片采用 **固定种子确定性分支**，不计算"期望战技点"，不把50%当100%或0%；切片输出状态标记必须为 **approx**（只要切片包含可能激活的 proc），不得声称 exact optimal。
- 随机种子：取 `SolverRequest.random.seed`。当存在 active proc 且 seed 缺失，必须产出 `missing_fields(path="random.seed")` 且 proc 记 unmodeled，禁止默认0。种子写入 `ActionRecord.effect_log` 的 proc 记录与 SolverResult（经随机规格回显）。
- 掷骰：`SHA256(f"{seed}|{event_key}|{unit_id}|{passive_id}|proc")` 取前16位hex初始化独立 Random；`roll=random()`；`roll<chance` 才执行 effects。记录 `{op:"proc", chance, roll, success, seed, event_key}`。相同种子/事件序列可复现。
- SP 合法性：概率分支在施放战技**之后**结算；sp_cost 检查在掷骰前完成；返还只做 `skill_points=min(max, sp+1)`，不会让非法战技通过检查，也不影响下一次扣费合法性。冷却：`cooldown:bronya_e1` 存在 UnitState.cooldowns，1回合内跳过 proc；触发后设1，角色回合开始/结束按既有回合冷却基准递减，跨回合可验证。

### C3 伤害标签与目标追踪
- `damage.tags` 为数组；`follow_up`/`additional_damage`/`direct` 必须写入对应 packet.tags。遗器115的2件效果只在 tags 含 `follow_up` 时通过独立增伤乘区+20%，不得污染普攻/战技/终结技。
- 4件：仅在装备者实际造成 follow_up 伤害后叠层；`max_stacks=8`、`duration=3`、`duration_unit=turn`；每层 `stat:attack_pct` magnitude=0.06，状态来源为 `relic:115`。下一次装备者施放 follow_up 伤害前移除该来源旧层；层数/到期/移除均在状态快照 visible。
- 光锥「但战斗还未结束」的“下一个行动我方其他目标”：Bronya 施放战技后不立即绑定具体目标；只在 `BattleState.global_resources["pending:lc:23003:next_ally"]` 写入 `{source,bonus,duration}`（进入状态哈希）。**消费规则（评审补丁）：只有实际推进事件队列的非source、存活我方 unit 的正常行动（normal turn，包含该友方的 waiting? 规格：等待也属于正常队列动作；本次测试采用非wait）开始时才消费 pending；友方终结技插入不消费、追加攻击/额外行动不消费、敌人/召唤物动作不消费；** 命中时把 pending 转为该 action 的 `stat:damage_bonus` 并清空；没有下一个合格友方动作则 pending 保留。即使目标是wait也按正常队列动作消费（当前未实现wait独立测试，规则先定）。

## 3. 来源标注格式（每个数值必须有来源）

记录内每个含数值的块（skill / trace / eidolon / light cone rank / relic set / enemy）都必须带：

```json
"source": {
  "dataset": "StarRailRes",
  "file": "character_skills.json",
  "record_id": "100302",
  "sha256": "<file sha256>",
  "url": "https://github.com/Mar-7th/StarRailRes/blob/<commit>/index_new/cn/character_skills.json",
  "commit": "03907e...",
  "retrieved_at": "2026-12-20"
}
```

- `params` 的每个数值属于该块 source；若某字段是从说明推导的（如 `energy_gain` 通用值、`core_effects` 结构化），必须有独立 `*_source` 或显式 `source.note`，并记录推导依据。
- 外部参考（非 StarRailRes 的通用规则）必须带 `type: external_reference`, `url`, `note`, `retrieved_at`。
- fixture 数据（如 `training_v1`）必须标 `type: hand_authored_milestone_fixture`，不能伪装成官方数据。
- 没有来源的数值不得进入数据表；宁可缺失并进入 `missing_fields`。

## 4. Character 记录（全角色池字段全集）

```json
{
  "id": "1003", "kind": "character", "name": "姬子",
  "rarity": 5, "path": "erudition", "element": "fire",
  "max_energy": 120,
  "skill_variants": {
    "base": { "skills": { "<skill_id>": { ... } }, "traces": [ ... ], "eidolons": [ ... ] },
    "enhanced": { "...": "可选；同一 character 的强化/改造形态" }
  },
  "has_enhanced_variant": false,
  "release": { "version": null },
  "base_stats": { "hp": null, "attack": null, "defense": null, "speed": null, "taunt": null },
  "ascensions": [],
  "summons": [],
  "memosprite": null,
  "special_resources": [],
  "phase_transitions": [],
  "special_damage_systems": [],
  "status_definitions": [],
  "source": { "...": "characters.json:1003 来源" },
  "sources": [ { "...": "按文件/记录块的来源索引" } ]
}
```

字段说明（未使用字段保留 `null`/空数组，后续追加不改变已有字段语义）：

- `base_stats` / `ascensions`：基础面板与晋阶成长；账号面板来自账号缓存，表内预留静态数值来源。
- `skill_variants`：支持 `base` / `enhanced` 及未来变体；同一角色有多个 variants 时，`SolverRequest.team[].skill_variant` 必须显式指定，否则 **missing_fields**（不静默默认）。
- `summons` / `memosprite`：召唤物/忆灵模板（owner_id、稳定 summon_id、speed、初始 AP、持续时间、继承属性规则、独立行动条、可被拉条/加速规则、生命周期）。当前里程碑为空数组但字段已在 schema 中。
- `special_resources`：角色专属计数/能量（如愿力、笑点、好活、热意、充能层数等）：`{resource_id, name, cooldown: null|{unit,value}, max_stacks, initial, on_gain, decay, effects[]}`。
- `phase_transitions`：敌人/角色的阶段阈值/转换规则（如 HP 百分比、韧性/阶段锁、阶段动作表）；当前里程碑为空。
- `special_damage_systems`：`break`, `dot`, `elation`, `memoria`, `follow_up`, `additional_damage`, `true_damage` 等特殊伤害体系声明；字段 `{system, formula_ref, parameters, modeled:false}`，未建模时进入 SolverResult.unmodeled。
- `status_definitions`：该角色/装备自定义的状态、层数、持续时间、叠层/刷新规则。

### 4.1 Skill 记录

```json
{
  "skill_id": "100302", "name": "熔核爆裂", "type": "skill", "type_text": "战技",
  "effect": "Blast", "effect_text": "扩散", "max_level": 15,
  "params": [[0.5], ["..."]],
  "description": "...", "simple_description": "...",
  "energy_gain": 30, "energy_cost": 0, "sp_cost": 1, "sp_gain": 0,
  "toughness_reduction": null,
  "cooldown": null,
  "target_mode": "blast",
  "core_effects": [ { "op": "action_advance", "target": "self|selected_ally|all_allies|selected_enemy", "percent": 0.0 } ],
  "effects": [ "未来：完整结构化效果列表，可使用完整 effect.op 集合" ],
  "energy_gain_source": { "...": "external_reference 或来源块" },
  "energy_cost_source": { "...": "max_energy 来源" },
  "core_effects_source": { "...": "若 core_effects 是说明的显式结构化，必须标注" },
  "source": { "...": "character_skills.json:100302" }
}
```

- `params` 保留原始等级数组（不可截断/重排），`max_level`、`description` 完整保留。
- `core_effects` 是阶段 0+1 可执行的极小集合（当前支持 `action_advance`, `action_delay`, `speed_change`, `apply_status`, `remove_status`, `energy_restore`, `cooldown_change`, `resource_change`）；`effects` 是未来全量效果解释器的保留字段。
- 冷却、层数上限、目标模式、韧性削减、召唤物引用均为全池 schema 字段；里程碑可为空值并在缺失检查中报告。

### 4.2 Trace / Eidolon 记录

```json
{"trace_id":"...", "name":"...", "description":"...", "max_level":1, "params":[...], "effects":[], "source":{...}}
{"rank":1, "eidolon_id":"...", "name":"...", "description":"...", "params":[...], "effects":[], "source":{...}}
```

- `traces` 保留所有行迹（额外能力与属性强化）；`eidolons` 必须有 1..6 的 `rank`，可用 `params`/`description` 溯源。
- 星魂的额外回合、行动提前、能量变化等未来写入 `effects`；当前仅数据录入。

## 5. Light Cone 记录

```json
{
  "id":"23000","kind":"light_cone","name":"银河铁道之夜","rarity":5,"path":"erudition",
  "skill_name":"流星群","description":"...", "params":[ [0.3,0.09], /* 5个叠影 */ ],
  "properties_by_superimposition":[[], [], [], [], []],
  "source":{ "...":"light_cone_ranks.json:23000" },
  "meta_source":{ "...":"light_cones.json:23000" }
}
```

- `params` 必须有叠影 1..5 全部 5 行；不因账号是否拥有而裁剪。
- `properties_by_superimposition` 保存静态属性修正（如 SPRatioBase）；`effects`（如行动提前、能量恢复、回点、加伤）后续结构化进入全量 effect interpreter。
- 光锥的 `path` 约束与装备者命途的匹配校验由 loader/request validator 在未来阶段实现；当前先保留原始 path。

## 6. Relic Set 记录

```json
{
 "id":"115","kind":"relic_set","name":"毁烬焚骨的大公",
 "effects":[
   {"pieces":2,"description":"...","properties":[],"effects":[]},
   {"pieces":4,"description":"...","properties":[],"effects":[]}
 ],
 "source":{ "...":"relic_sets.json:115" }
}
```

- 4件套/2件套按 `pieces` 显式记录；位面饰品只有一条 `pieces:2`（如 306 停转的萨尔索图）。
- `effects` 预留给完整解释器；阶段 0+1 的 `core_effects` 不在此表自动生效，避免用猜测值参与 AV。套装中影响攻击/暴伤/暴击等非速度属性会在阶段 2 DamageEngine 按数据解析；未解析前进入 `unmodeled` 列表，不得当作已生效。

## 7. Enemy 记录（确定性 fixture 示例）

```json
{
 "id":"training_v1","kind":"enemy","name":"训练目标",
 "level":80,"max_hp":1000000.0,"defense":1000.0,"defense_formula_level":80,
 "resistances":{"physical":0.0,"fire":0.0,"ice":0.0,"lightning":0.0,"wind":0.0,"quantum":0.0,"imaginary":0.0},
 "weakness":["fire"],"toughness":120.0,"toughness_max":120.0,"speed":100.0,
 "phase":"phase1","phases":[],"summons":[],
 "action_profile_id":"basic_attack",
 "actions":{"basic_attack":{"name":"普通攻击","target":"first_alive_unit","damage_multiplier":1.0,"damage_stat":"attack","phase_change":null,"summon":null}},
 "source":{"type":"hand_authored_milestone_fixture","record_id":"training_v1"}
}
```

- 全池 schema 的敌人未来字段：`phases`（阈值/转换动作/锁血）、`summons`（模板/数量/出现时机）、`actions`（动作表/权重/目标选择/伤害/状态/韧性削减）、`elemental_resistances`, `defense_formula_level`, `speed`, `action_pattern`, `wave/target_count` 等。
- 第一里程碑 `training_v1` **无阶段转换、无锁血、无召唤物**，是一个明确标注为 fixture 的确定性目标；其数值不冒充游戏内敌人。

## 8. Status 记录（全池字段模板，当前为空）

```json
{
 "id":"char:1202:blessing","kind":"status","name":"赐福",
 "category":"buff|debuff|control|dot|special",
 "duration_unit":"turn|av|permanent","max_stacks":1,"stack_mode":"refresh|add|independent|replace",
 "dispellable":false,"tick":null,
 "effects":[{"op":"stat_mod","stat":"attack","value":null}],
 "description":"...", "source":{ "...": "..." }
}
```

阶段 0 只定稿字段/枚举，`statuses.json.records` 暂为空；阶段 1 的通用 `apply_status` 已在 BattleState 中实现，实际角色状态定义随阶段 2 数据补全并标注来源。

## 9. 阶段 0+1 的数据完整性验收

- 数据表 schema 不按 48 或 4 个角色裁剪：所有记录字段文档包含 `summons/memosprite/phase_transitions/special_resources/special_damage_systems/cooldowns/stack caps/effect placeholders`。
- 里程碑 4 个角色（姬子/停云/布洛妮娅/娜塔莎）分别有 6 个技能、18 个行迹记录、6 个星魂；4 个已装备光锥各有 5 档叠影 params/properties；2 个已装备遗器套效果；每块带 StarRailRes commit + 文件 sha256 + record_id 来源。
- `DataStore` 当前只校验 schema major、record_kind、records 格式；**不**将缺失的后续角色/装备视为错误，而是返回空查询让上层报 `missing_fields`/`unmodeled`。
- 数据表来源为 Mar-7th/StarRailRes（AGPL-3.0）的公开索引，游戏名称、技能与数值归其权利人所有；本项目求解器代码原创，数据仅做 schema 化与来源标注。


## 2D. 阶段2b收尾字段（1.1.0，兼容追加）

- `SolverResult.capability_gaps`: 全局P2能力缺口（击破/DoT/欢愉记忆/敌人伤害），只用于UI展示，不阻断。
- `SolverResult.unmodeled_for_request`: 当前请求输入实际可能触发、且影响目标函数的未建模项；`finalize_status` 只对非空 `unmodeled_for_request` 禁止optimal（exact下insufficient_info）。`unmodeled` 为旧字段兼容保留。
- `proc_history` 只保存成功且会改变状态的proc记录（source/event_key/success），roll仍保留在effect_log；进入状态哈希。
- `global_resources["pending_next_ally"]` 为 `{source_unit_id: {source,bonus,duration}}` 多实例字典；下一个合格友方正常行动消费所有非自身pending；窗口结束`end_window`清理。
- Himeko LC 23000：`stat:attack_per_enemy` 动态按存活敌人数计攻击加成；击破增伤仍P2，完整度标“部分接入”。
- Relic115：`tag_damage_bonus` 仅 `follow_up`；4件被动 `after_follow_up_self` 先移除 `source_id=relic:115` 的 `stat:attack_pct` 再按命中数叠层（max8，duration3，turn）；状态快照/hash可见。


### 冷却计时补记（阶段4a回归）
- `cooldown_turns=N` 表示触发后经过N个完整后续回合不可再次触发；当前回合结束会先扣1，因此触发时内部设为N+1，扣后显示N；下一回合开始仍>0被跳过，该回合结束扣到N-1，直到0恢复。布洛妮娅E1 N=1：触发回合有效、下一回合跳过、再下一回合恢复。测试：`test_proc_cooldown_one_turn_and_sp_cap`。语义未改变，属于内部计数基准说明。
