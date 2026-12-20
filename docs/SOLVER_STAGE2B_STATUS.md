# 阶段 2b 进展报告（P0 逐项状态 / P1 理由 / unmodeled / 新统计）

> 结论：**阶段 2b 未完成，继续称阶段 2b，不得进入阶段 3。** 本轮新增9项后完整度统计：**已执行 23 / 未执行 15 / 不适用（含P1/P2）90，总128条**。未执行=P0 7 + P1 7 + P2 1；影响目标函数的 P0 仍有7项。

## 一、P0 逐项状态

| P0 项 | 状态 | 说明 / 测试 |
|---|---|---|
| 姬子天赋「乘胜追击」追加攻击 | 已执行（动作机制） | 数据 `passives` + `follow_up`：满层触发时在当前 AV 立即写入 `ActionRecord(action_type="follow_up")`，不消耗回合/不重置行动点、不推进队列；消耗全部充能。集成测试 `test_himeko_talent_follow_up_is_immediate_action_record_without_consuming_turn` 通过。充能来源“弱点击破”仍为 P2 unmodeled，因此本 fixture 默认初始充能1、测试注入满层触发；未猜测破韧规则。 |
| 停云赐福附加伤害 | 已执行 | 施放战技对目标写入 `char:1202:blessing`（magnitude=技能等级对应附加伤害比例）与 capped attack buff（`stat:attack_flat`，含施放者攻击力上限）；赐福目标攻击时追加独立 `additional_damage`，不并入主伤害倍率。测试 `test_tingyun_blessing_additional_damage_separate_instance_and_independent_crit_roll`。 |
| 停云天赋附加伤害 | 已执行 | 停云自己攻击时，赐福目标立即造成独立雷属性附加伤害；数据被动 `120204:blessing_echo` 驱动，测试 `test_tingyun_own_attack_triggers_talent_additional_damage_from_blessed_ally`。E4 的 +20% 倍率在数据 `eidolon_factor` 中按账号 eidolon 门控。 |
| 停云行迹驻晴（战技自加速20%） | **未执行** | P0；行动值基础设施能处理 speed_pct，但被动尚未接入数据/触发；报告仍计 U。 |
| 停云行迹止厄（普攻增伤40%） | **未执行** | P0；尚未接入条件伤害乘区。 |
| 停云行迹亨通（回合开始回5能量） | **未执行** | P0；尚未接入回合开始被动触发。 |
| 姬子行迹条件增伤（星火灼烧/灼热对灼烧目标/道标HP≥80%暴击） | **未执行** | P0/部分P2（灼烧DoT属P2）；道标条件暴击尚未接入；报告计 U。 |
| 布洛妮娅行迹号令（普攻暴击100%） | **未执行** | P0；尚未接入条件暴击率。 |
| 布洛妮娅行迹军势（在场全队增伤10%） | **未执行** | P0；尚未接入全队伤害加成状态。 |
| 布洛妮娅行迹阵地（开场全队防御+20%，2回合） | 不适用（P1） | 纯防御生存向，不进入当前窗口期望伤害目标函数；fixture 敌人不造成伤害。 |
| 娜塔莎行迹舒缓（战技解1负面） | 不适用（P1） | 当前 fixture 无负面状态且无受击伤害，纯解控不影响伤害目标函数；数据来源与原始描述仍保留。 |
| 娜塔莎行迹医者（治疗量+10%） | 不适用（P1） | 纯治疗向；治疗不进入目标函数（P1前提假设见下）。 |
| 娜塔莎行迹调理（战技HoT +1回合） | 不适用（P1） | 纯持续治疗向；不进入目标函数。 |
| 停云星魂 E1（赐福目标开大后速度+20% 1回合） | **未执行** | P0；行动时序类；尚未接入“赐福目标终结技后”被动触发。 |
| 停云星魂 E2（赐福目标击杀回5能量） | **未执行** | P0；尚未接入击杀事件回能。 |
| 停云星魂 E4（赐福附加伤害+20%） | 已执行 | `additional_damage.eidolon_factor` 按账号 eidolon≥4 生效；E0/E4 对照测试通过（ratio 1.2）。 |
| 停云星魂 E6（终结技回能+10） | 已执行 | 数据 ult `effects` 增加 eidolon_min=6 的 energy_restore；E0 最终55 vs E6最终65；E0 日志标记 `gated_by_eidolon`。 |
| 布洛妮娅星魂 E1（战技50%固定概率回1战技点，1回合触发冷却） | **未执行** | P0；尚未接入固定概率+冷却被动。 |
| 娜塔莎星魂 E1（受击后低血量自愈，每场一次） | 不适用（P1） | 纯生存治疗/复活向，不影响当前无致死伤害 fixture 的伤害目标函数；若接入敌人伤害且致死则升级 P0。 |
| 姬子光锥「银河铁道之夜」 | **未执行** | P0；攻击力按敌人数叠层与击破后增伤尚未接入（击破部分属P2）。 |
| 停云光锥「舞！舞！舞！」 | 已执行 | 数据 `passives` + 光锥叠影 params：S4 终结技后全队行动提前22%写入 effect_log；集成测试通过。 |
| 布洛妮娅光锥「但战斗还未结束」 | **未执行** | P0；终结技回1战技点（每2次大招）与战技后下一友方增伤尚未接入；静态ERR+10%已反映在账号面板110%。 |
| 娜塔莎光锥「一场术后对话」 | 不适用（P1） | 静态ERR+16%已反映账号面板114%；终结技治疗+24%纯治疗向，不进入目标函数。 |
| 姬子遗器「毁烬焚骨的大公」4件/2件 | **未执行** | P0；2件追加攻击+20%、4件追加攻击叠攻击力尚未接入；追加攻击动作已可触发但套装加成未进DamageEngine。 |
| 姬子遗器「停转的萨尔索图」2件 | 不适用（当前条件/静态） | 静态暴击+8%已反映账号面板21.4%；暴击率≥50%的终结技/追加增伤条件当前未满足（21.4%<50%）。 |

## 二、P1 延后理由（已写入 SolverResult.assumptions）

`hsrbot/solver/schema.py` 新增 `STAGE2B_ASSUMPTIONS`，并成为 `SolverResult.assumptions` 默认值：

1. 第一里程碑 fixture 敌人在阶段2b中不造成致死伤害、不进入攻击伤害模型；纯治疗、护盾、复活、解控类效果（P1）不计入当前窗口期望伤害目标函数。
2. P2 保持 unmodeled：击破/韧性、持续伤害、欢愉/记忆（忆灵）独立轴、敌人攻击伤害；当前目标函数只含直伤与已建模附加伤害。
3. 未提供/未识别字段不默认填充；未执行且影响目标函数的 P0 项不得声称切片验收通过。

**前提**：当前目标函数为窗口内期望伤害，未将敌方攻击/生存/治疗纳入；如果未来接入敌人攻击伤害且可致死，所有 P1 项必须重新升级为 P0。 

## 三、unmodeled 变化

- 已消除：
  - Himeko 天赋追加攻击动作/触发条件/资源消耗/不消耗回合语义（充能上限与来源分离，破韧来源仍P2）。
  - Tingyun 赐福与天赋附加伤害（独立伤害实例/独立暴击 roll/独立倍率；不继承主攻击倍率）。
  - Tingyun E4/E6 星魂动态门控。
  - 光锥 DDD 被动链（前一阶段已做，本阶段复用模型）。
- 仍为 P0 未执行：停云 E1/E2 + 3条行迹、姬子3条行迹+光锥+遗器、布洛妮娅2条行迹+E1+光锥、Himeko破韧充能来源（P2）等，详见上表。
- 新增/P2保持在 unmodeled：击破/韧性、DoT、欢愉/记忆独立轴、敌人攻击伤害；`EffectInterpreter` 对 unsupported op 写 `sim.unmodeled_effects` 并在 `effect_log` 标记 `status:"unmodeled"`。
- `finalize_status()` 门禁未改变：`unmodeled` 非空仍不能 optimal；exact 下 insufficient_info，approx 模式最多 approx。 

## 四、测试

- 42 tests OK：新增 `test_himeko_talent_follow_up...`、`test_tingyun_blessing_additional_damage...`、`test_tingyun_own_attack_triggers...`、`test_eidolon_level_gate...`。
- 固定暴击测试：附加伤害使用独立 event_key/crit roll，不继承主攻击暴击判定。
- AV AST lint 覆盖 `battle_sim / effect_interpreter / damage_engine`；追加攻击不调用 advance_time/_finish_turn，AV 与触发动作相同。
- 切片统计：E=14 / U=23 / N=91（总128）；P0 未清零，阶段2b继续、不得进入阶段3。


## 五、本轮新增进展（覆盖上表对应状态）

新增已执行（9项）：
- 姬子：终结技击杀额外回能；行迹「灼热」条件增伤（目标带灼烧状态时+20%，逐次判定、计入独立增伤乘区）；行迹「道标」HP≥80%时+15%暴击率（回合开始条件状态，低于阈值不生效）。
- 停云：行迹「驻晴」战技后自身速度+20% 1回合（after_skill_self → stat:speed_pct）；「止厄」普攻伤害+40%（damage_bonus数据）；「亨通」回合开始回5能量（turn_start_self → energy_restore）。
- 布洛妮娅：终结技暴击伤害增益（施放者crit_damage×等级系数+固定值）；行迹「号令」普攻暴击率覆盖100%；行迹「军势」开场全队伤害+10%光环。

剩余 P0（7项，未清零）：
- 姬子光锥「银河铁道之夜」（按敌人数攻击%、击破后增伤；击破部分P2）。
- 姬子遗器「毁烬焚骨的大公」2件/4件（追加攻击伤害+20%、追加攻击叠攻击层数）。
- 停云星魂E1（赐福目标终结技后速度+20%）、E2（赐福目标击杀回5能，每回合1次）。
- 布洛妮娅星魂E1（战技50%固定概率回1战技点，1回合冷却）。
- 布洛妮娅光锥「但战斗还未结束」（每2次终结技回1战技点；战技后下一友方增伤30%）。

当前未执行15 = P0 7 + P1 7 + P2 1；完整度表已同步为 E23/U15/N90。
测试：并入后 **45 tests OK**；新增条件/回合开始/星魂/光锥相关测试在 `test_stage2b.py`。

仍缺的 schema 字段：`max_triggers_per_turn` 每回合触发上限字段尚未定稿/实现，不能声称完全冻结。


## 六、本轮概率模型/触发计数进展

- 已在 `SOLVER_SCHEMA.md` 2C 节冻结三项契约：`max_triggers_per_turn` 计数键 `trigger:{unit_id}:{passive_id}`（UnitState.resources、owner回合开始清零、跨角色不共享、进入快照/哈希）；概率 `proc` 采用固定种子确定性分支并要求切片标 approx（seed=RandomSpec.seed；缺失记 missing/unmodeled；SHA256掷骰可复现；SP检查前置于概率分支）；伤害标签与光锥“下一个行动友方”目标按实际事件队列追踪（pending进入global_resources/哈希）。
- 已执行：布洛妮娅E1 `proc` 已接入（eidolon_min=1，1回合冷却、固定种子可复现、E0不触发、SP合法性测试通过）。
- 当前统计更新：**E=24 / U=14 / N=90**（总128）。剩余P0 6项：姬子光锥银河铁道之夜、遗器大公2件、4件；停云E1、E2；布洛妮娅光锥但战斗还未结束。P1 7、P2 1不变。
- 测试：**46 tests OK**（新增Bronya E1 proc测试）。SLICE仍未通过。


## 七、本轮评审补丁后的进展

- 已把评审三项契约补丁写入 `SOLVER_SCHEMA.md`（2C 清零交互、pending消费时机）与 `SOLVER_PLAN.md` 阶段3（采用“同一 proc 序列比较”方案B；proc_history进入state_hash；固定种子；切片含proc只能approx）。
- 新增执行：停云E1、停云E2、布洛妮娅光锥「但战斗还未结束」（每2次终结技+1SP；pending下一个正常队列友方增伤30%）。
- 新统计：**E=27 / U=11 / N=90**（总128）。剩余 P0 3项：姬子光锥「银河铁道之夜」（按敌人数攻击力部分，尚需实现并标部分接入）、姬子遗器「毁烬焚骨的大公」2件、4件。P1 7、P2 1不变。
- 测试：**48 tests OK**。E2用低血量测试场景（`state.enemies[0].hp=1`）验证击杀触发；E1验证赐福目标终结技后速度提升；Bronya LC验证pending消费与每2次终结技回SP。


## 八、阶段2b收尾：剩余3项P0与契约补丁

- 契约补丁：`SolverResult` 拆分 `capability_gaps`（全局P2能力缺口，UI展示不阻断）与 `unmodeled_for_request`（本请求实际触发且影响目标函数的未建模项，门禁只检查此字段）；`finalize_status` 保留唯一门禁语义；`unmodeled` 仅为1.1 legacy字段。
- 概率：`proc_history` 只保留 success/会影响状态的proc结果（roll仍进effect_log，不进哈希）；pending按 `global_resources["pending_next_ally"][source_unit_id]` 存多实例，next ally消费所有非自身pending；`end_window`清理pending；proc成功历史进入状态哈希。
- 剩余3项P0：姬子光锥「银河铁道之夜」按存活敌人数动态攻击力已实现（battle_start status `stat:attack_per_enemy`；动作/敌人死亡后即时重算），击破后增伤保留P2 → 整条标 **部分接入(P)**，不整条计入E。姬子遗器「大公」2件：仅 `follow_up` tag +0.2独立增伤；4件：追加攻击命中次数叠层、`max_stacks=8`、持续3回合、来源`relic:115`、下一次追加先移除旧层，状态快照/哈希可见，已测试上限/到期/伤害变化。
- **最终统计（修改后）：E=29，U=8（P1=7 + P2=1），N=90，部分接入P=1；总128。影响目标函数的P0未执行=0；仍保留P1/P2 unmodeled。**
- 测试：**49 tests OK**（新增 Himeko LC enemy-count、relic2pc/4pc 上限/到期/哈希测试；schema split测试适配）。


## 九、阶段2b收尾评审补丁（未完全关闭）

- 新增 [exact_slice_v1.json](hsrbot/solver/slices/exact_slice_v1.json) 与 `slice_config.py`：4角色、星魂、光锥叠影、遗器、初始SP/能量；enemy无攻击/不可击杀/无弱点；Bronya eidolon=0；Himeko行迹1003101禁用；Himeko光锥和遗器4件排除；`unmodeled_for_request=[]`；capability_gaps非空不阻断。测试 `test_exact_slice_config_gate...` 通过；这是配置/门禁探针，尚无阶段3搜索器证明 optimal。
- 遗器4件：数据描述同时存在“下一次追加移除旧层”和“持续3回合”，机制语义未确认；按评审降级为 **部分接入(P)**，不得计入E；exact slice 不触发/不装备该4件。完整度统计修正：**E=28，U=8，N=90，P=2，总128**（P=姬子光锥+遗器4件）。
- Himeko LC 统计时点：DamageEngine每个伤害包compute时动态读取当前存活敌人数（行动开始非快照；同一AOE每个target结算后死亡立即影响后续target）；不包含召唤物；死亡敌人不计；追加/终结技/附加伤害都走同一compute动态读取；与百分比攻击力在同一乘区求和后再加flat攻击。击破后增伤P2仍未建模。
- 测试映射表尚未完备（如E2同回合第二次击杀/跨回合重置、pending多实例、4件刷新/过期/数值影响、Himeko LC AOE中途降攻等仍需补测）；因此本轮仍不宣称阶段2b关闭，不进入阶段3。


## 十、切片机制启用清单与负向门禁（本轮）

- 解决星魂矛盾：exact_slice 停云改为 eidolon=2（只启用已执行E1/E2）；娜塔莎改为 eidolon=0（不启用未执行E1）；布洛妮娅0（无proc）；姬子0。
- `validate_slice` 升级：读取数据表+`mechanism_manifest.json`+完整度状态，输出 `activation_manifest`（切片机制启用清单）；默认拒绝 U/P/UNKNOWN；U只有明确不影响目标函数（当前无）才可通过；P仅当证明未建模部分切片内不可触发才通过；有负向测试：启用Tingyun E4/E6、Himeko DoT trace、Natasha E1均返回非空失败，`probe_result.unmodeled_for_request` 非空。
- `capability_gaps` 增加遗器115四件套“待确认语义”子项，UI可见。
- 测试映射表：[SOLVER_STAGE2_TEST_MAP.md](SOLVER_STAGE2_TEST_MAP.md)；仍有缺项（E2同回合/跨回合、pending多实例/终结技追加不消费、proc历史/冷却/SP计数、Himeko LC AOE中途降攻等），**阶段2b仍未关闭**。
- 当前测试：**51 tests OK**。


## 十一、补测进展（本轮）

- 新增 `test_stage2b_gaps.py`，并修复实现缺口：终结技分支现在也会调用 `_run_kill_passives`（用于可击杀场景的 E2 归属）。
- 新增通过测试：pending多实例+终结技插入不消费（`test_pending_multi_source_consumed_but_ultimate_insert_does_not_consume`）；proc_history只记录成功状态变化（`test_proc_history_keeps_only_successful_state_affecting_proc`）；Tingyun E2 同回合二次击杀被限、跨回合可再次触发（`test_tingyun_e2_same_turn_second_kill_blocked_and_next_turn_reset`）；Himeko LC AOE中途击杀后续攻击力下降（`test_himeko_lightcone_aoe_mid_kill_reduces_later_hit_attack`）。
- 测试总数：**55 tests OK**。映射表已更新；仍缺：pending追加热/额外行动专项、窗口结束清理、阶段3搜索层不同proc序列不合并、proc1回合冷却与SP满浪费、遗器4件刷新/跨回合/数值影响（已降P延后）。


## 十二、阶段2b收尾与阶段3启动

- 阶段2b门禁：exact slice配置在停云eidolon=2、娜塔莎=0、布洛妮娅=0、姬子=0下通过默认拒绝校验；`unmodeled_for_request=[]`，`capability_gaps`非空允许。
- 新增缺口测试：E2同回合二次击杀/跨回合、pending多实例/终结技不消费、窗口结束清理、proc history成功过滤、Himeko LC AOE中途降攻；全部通过。
- 阶段3已启动：新增 `action_generator.py`、`search_solver.py`（exact DFS+memo、独立brute_force）、`test_stage3_exact.py`。单角色260AV exact与暴力枚举结果一致，重放timeline哈希/累计伤害一致。
- 当前测试：**58 tests OK**；未重建exe、未改UI。


## 十三、真实账号配置边界（重要）
真实账号停云≈6魂，E3-E6尚未接入模拟；对真实配置必须产生 `unmodeled_for_request`，结果只能 `approx` 或 `insufficient_info`，不得误以为能拿6魂停云 exact optimal。exact slice使用停云eidolon=2、娜塔莎=0、布洛妮娅=0、姬子=0、Himeko trace1003101禁用；这是切片假设。阶段3只证明exact与暴力枚举一致，auto_baseline未实现，不得声称优于自动战斗。


## 十四、阶段2b两项封口证据（最终）
1. 负向测试：`test_validate_slice_default_rejects_unexecuted_enabled_mechanics` 中启用停云E4/E6、Himeko DoT trace 1003101、娜塔莎E1时，`validate_slice(cfg)` 非空，`probe_result(cfg).unmodeled_for_request` 非空，且 `finalize_status(probe_result(cfg)).status` 断言为 `insufficient_info` 或 `approx`（绝不 optimal）。测试通过。
2. 切片启用清单实际输出：[SOLVER_STAGE2_ACTIVATION_MANIFEST.json](SOLVER_STAGE2_ACTIVATION_MANIFEST.json)。active entries 31条：E=26，N=5，P=0，U=0，validate_failures=[]；包含每项 path/kind/ref/status/裁定/affects_objective。禁用项另列：stop Tingyun E3-E6、Natasha E1、Tingyun E6、Himeko 1003101、大公4件、Himeko光锥（不装备）。启用项中无“启用但未执行且影响目标函数”的条目。注意：全局完整度报告仍有 P=2/P2能力缺口，这是全局清单；exact slice启用项清单通过，不混淆。
