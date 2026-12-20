# 阶段4b beam/approx 状态报告

- 新增 `hsrbot/solver/beam_solver.py`：同一 BattleSimulator/ActionGenerator/value_tuple（total_damage→earlier AV→higher remaining SP）；beam_width可配，默认64。
- 4角色exact_slice_v1 260AV，beam_width=64，max_depth=80，time_limit_ms=10000实测：
  - status=approx，mode=approx，proven_optimal=False（即使unmodeled_for_request=[]）
  - elapsed≈0.34s（<5s）
  - nodes_generated=3511，nodes_expanded=1065
  - stop_reason=no_candidates_within_window，depth=20，frontier=64，truncated=False
  - objective.total_damage=55731.0，timeline=19条完整快照，unmodeled_for_request=[]
  - 未实现upper_bound（不声称最优）；beam结果不得称optimal/最优解。
- 测试 `test_stage4b_beam.py`：
  - `test_beam64_four_char_slice_within_5s_is_approx_and_replayable`：4角色beam64<5s、status approx/proven false、时间线重放最终hash与累计伤害一致；
  - `test_beam_never_exceeds_exact_on_small_single_char_slice`：单角色260AV beam8得分≤exact最优，status approx。
- 与auto_baseline diff_points 尚未做4角色数值对照（阶段4b后续可补）；不声称优于自动战斗。
- 汇总：63 tests OK；未重建exe、未改UI。
