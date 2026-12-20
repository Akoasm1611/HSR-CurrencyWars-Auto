# 阶段3状态报告（首验：exact骨架通过，4角色未证明）

## 1. 4角色 exact_slice_v1 实跑（260 AV）

- 输入：`exact_slice_v1.json` 4角色；av_window=260；random.seed=None（expected crit，无proc）。
- 命令：`solve_exact(req, store, max_nodes=200000, time_limit_ms=15000)`。
- 结果：**status=budget_exhausted**；`stop_reason=budget_exhausted`；`proven_optimal=False`。
- 节点：generated=6116，expanded=6055，cache_hits=62，elapsed≈15.01s，max_nodes=200000（触达时间预算，未触达节点上限）。
- 未返回 optimal；没有可报告的最优总分/最优轴（不会用单角色结果替代4角色验收）。

### 降级 beam 触发条件与建议
- 触发：exact 在 `max_nodes` 或 `time_limit_ms` 预算内返回 `budget_exhausted`；或同一配置重复计时波动导致无法稳定证明；或 expanded/cache 比例显示状态爆炸。
- 4角色切片 → 阶段4 `beam_search`：建议初始 `beam_width=64`（配置可调），输出必须标 `approx`；在报告中记录 beam_width、节点数、耗时、是否触顶、最终评分；不得称 optimal。
- 阶段4实现前，4角色切片只能报 `budget_exhausted`（非 optimal），不得验收为已证明最优。

## 2. exact vs brute 一致性口径
- `value_tuple(sim)` 与 brute_force 同一规则：`(total_damage, -final_av, remaining_sp)` 字典序最大化；即 总伤害 → 更早 AV → 更高剩余SP。
- 测试 `test_exact_search_matches_independent_brute_force_on_slice` 断言：total_damage、final_av、remaining_sp 三者均一致；重放时间线最终状态哈希与累计伤害一致。
- 若仅得分相同而时间线不同：不是“平局可接受”，按平局规则/搜索漏项排查；当前测试做完整三元组对照。

## 3. proc 入项补报
- `test_proc_configuration_search_is_approx_and_proc_sequences_not_merged` 已通过：
  - 配置启用布洛妮娅E1（proc）时，`solve_exact` 返回 `status=approx`，`search.proven_optimal=False`；
  - 成功/失败 proc 后状态哈希不同（`proc_history` 保留成功结果，不同 proc 序列不合并）；
  - seed 可复现、SP合法性在E1测试覆盖。
- seed缺失时 `proc` 记录 unmodeled / missing `random.seed`，不得默认0；包含 proc 的输出只能 approx 或 insufficient_info。

## 4. 界限声明
- 不应声称“优于自动战斗”：`auto_baseline` 尚未实现；阶段3只证明 exact 与暴力枚举一致，不做任何基线比较结论。
- 用户真实账号配置约：停云6魂，E3-E6未接入模拟；对真实配置应产生 `unmodeled_for_request`（E3/E4/E5/E6等），结果只能 approx 或 insufficient_info，不得误以为工具能给出6魂停云的 exact optimal。
- 当前 exact slice 使用停云 eidolon=2、娜塔莎=0、布洛妮娅=0、姬子=0、Himeko trace 1003101 禁用；这些是切片假设，不是真实账号完整机制。

## 5. 下一步（阶段3未关闭）
1) 补/保持4角色切片 exact 或正式降级 beam 的触发报告；
2) 阶段4 auto_baseline + beam 搜索；
3) 不重建 exe/不改 UI 直到阶段3/4验收。


## 6. 搜索剖面（最终补测，4角色260AV）
- 初始动作候选数：6。
- 预算：max_nodes=200000，time_limit_ms=15000；结果：budget_exhausted（proven_optimal=False）。
- nodes_generated=6047，nodes_expanded=5990，cache_hits=58，elapsed=15016ms；未触达200000节点，触达15s时间预算。
- candidate_total=28258，actions_rejected=0，平均分支因子≈4.7175；每 expanded 节点平均耗时≈2.51ms（>1ms）。
- 各层展开节点数：depth0-8 各1；depth9=3,10=3,11=16,12=79,13=314,14=439,15=557,16=1195,17=1698,18=1221,19=456；峰值层17（1698）。
- 上界剪枝/记忆化命中：无上界剪枝；记忆化命中58；非法动作剪枝0（生成器已过滤），状态同哈希+累计伤害key memo。
- 瓶颈判断：时间预算。200000节点按2.51ms/节点估算需≈500s，远超15s；即使 beam_width=64 前也必须先做性能优化（不可变状态/增量哈希/伤害缓存/避免深拷贝）。当前不实施 beam，也不宣称 beam 可用。
- 状态复制/哈希/伤害耗时未单独精确分项（建议下一步 instrument）；目前仅能确认clone+execute+hash的每节点综合耗时≈2.51ms。


## 7. 性能分项计时（5s预算剖面，4角色260AV）
- 结果：budget_exhausted；nodes_generated=1995，nodes_expanded=1984，cache_hits=12，elapsed=5016ms。
- Search计时（毫秒）：clone=1467.54，execute=3279.85，hash=177.50，candidate=52.55；合计约4977ms（占elapsed ~99%）。
- DamageEngine计时（通过方法包装统计，含在execute内）：compute=44.94ms（2541 calls），apply=4.26ms（2541 calls），合计约49.2ms ≈ elapsed的1.0%。
- 占比估算：execute≈65.4%，clone≈29.3%，hash≈3.5%，candidate≈1.0%；其中damage compute+apply≈1.0%（execute字段已包含它们，不能与execute重复相加）。
- 结论：主要成本不是伤害公式，而是每次clone与execute中的状态/数据复制、effect log与状态对象构造；hash约3.5%。优化优先方向：不可变状态/结构共享、增量哈希、避免深拷贝、减少execute结果对象构建；不能把优化精力先放在伤害计算。
- 当前未达目标（2.51ms→<0.1ms/节点、beam64 260AV≤5s均未达到）；阶段4b未启动。auto_baseline已作为阶段4a实现（见SOLVER_STAGE4A_STATUS.md）。


## 8. execute 内部细分（cProfile 2s样本，288 nodes）
- deepcopy/copy 路径（含 state.clone 与 execute 内复制）累计≈0.912s，占样本≈45%；其中 copy.deepcopy tottime 0.426s；`_deepcopy_dict`/`_reconstruct` 共同占主要。
- canonical/hash准备相关：canonical/round/sorted/json iterencode 合计约0.50-0.55s，占≈25-28%；`state._num`/`_quantize_mapping`/`_statuses_canonical` 是明细热点。
- dict.get/查找约0.149s≈7%；其余为对象构造与Python调用开销。
- 候选生成在搜索剖面中约1%，damage compute/apply约1%；主因是深拷贝复制状态与日志对象，以及canonical哈希的排序/量化/json编码。
- 优化建议（按预期收益）：1) 不在热路径复制整个unit_defs/timeline/defs，状态用不可变+结构共享；2) effect_log/快照延迟到最终best path或输出节点再构建，搜索中只保留轻量delta；3) 增量哈希（只重算变化字段/状态对象）或缓存canonical；4) 复用排序/量化缓存，避免每次round/JSON；5) 复用候选生成结果。
- 本轮尚未实施这些优化；当前>1ms/节点，beam64仍不可用；需优化后按固定预算回归：节点序列/累计伤害/最终hash/平局规则一致，单角色exact vs brute仍通过。


## 9. 口径补充、目标修正与优化Step1
- 计时差异解释：手动计时state_hash=3.5%只包最终SHA256/state_hash调用；cProfile的canonical/round/sorted/json iterencode 25-28%还包哈希前的规范化准备。两者不矛盾；真正优化重点是canonical准备，不是SHA256。cProfile样本288 nodes/2s≈6.9ms/node，含profiling开销，绝对值不能与2.5ms/node直接比较，只使用占比。
- 目标修正：原<0.1ms/节点不现实；按占比，即便deepcopy和canonical都近0，总量也只能降约3.3×至≈0.75ms。故4b启动门槛改为：阶段1降deepcopy/canonical后目标<0.8ms/节点；阶段2对象构造/缓存后目标<0.5ms/节点；在0.5ms/节点实测 beam64 260AV≤5s 才启动4b。估算beam64: 深度≈19，分支≈4.72，每层约64×4.72≈300候选，20层≈6000节点，0.5ms/节点≈3s，可接受。<0.1不再作为硬门槛。
- 优化Step1（已实施）：state.py手写结构复制替换copy.deepcopy（Status/Unit/Enemy/Summon/BattleState.clone）。5s预算剖面前后：before nodes_generated=1995/expanded1984/cache12, clone=1467.5ms, execute=3279.9ms, hash=177.5ms, candidate=52.6ms；after nodes_generated=2716/expanded2693/cache24, clone=298.8ms, execute=4366.6ms, hash=236.7ms, candidate=67.7ms。每expanded节点≈2.53ms→≈1.86ms（约26%改善）；clone占比≈29%→≈6%。61 tests全通过；未改搜索语义。
- Step2-4（canonical/hash热路径、effect_log延迟、对象/查找缓存）尚未实施，当前<0.5ms目标未达；4b仍未启动。


## 10. 性能优化 Step2（搜索模式延迟快照/日志）与门槛达成
- 实施：BattleSimulator.search_mode=True 时搜索分支跳过 state.snapshot/深拷贝状态快照、ActionRecord effect_log、timeline追加与旧快照字段；仅保留轻量 ActionRecord 与语义状态。最终 best path 用正常模式从头 replay 生成完整时间线。搜索语义（状态转移、伤害、tie-break）不变。
- 5s预算剖面：nodes_generated=10405，nodes_expanded=10256，cache_hits=150，elapsed=5016ms；clone=821.7ms，execute=2890.0ms，hash=968.3ms，candidate=230.6ms。
- 每 expanded节点≈0.489ms，达<0.5ms目标；deepcopy/canonical大项显著下降；测试63 OK（单角色exact vs brute、重放hash/累计、4a diff等全通过）。
- 仍cache hit较低(150/10405≈1.4%)，但按评审目标已满足beam启动条件；beam64实测见SOLVER_STAGE4B_STATUS.md（0.34s）。<0.1ms原目标不再使用。
