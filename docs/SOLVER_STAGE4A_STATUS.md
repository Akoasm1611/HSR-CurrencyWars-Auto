# 阶段4a auto_baseline 状态报告

- 新增 `hsrbot/solver/auto_baseline.py`：固定启发式策略，使用同一 BattleSimulator/DamageEngine；不调用搜索器、不按角色名分支；`AUTO_POLICY_VERSION="auto-policy-1.0.0"`。
- 策略：能量满优先终结技；SP>=2使用战技否则普攻；目标规则确定化（敌方按最低HP比例，友方按最高攻击）；记录每步 reason。
- 产出：timeline、total_damage、decisions、policy_version、final_state_hash、unmodeled_effects。
- `diff_points(auto,solver)`：逐step比较；字段含 step/av/actor/auto_action/solver_action/state_before_hash/damage_delta/damage_delta_auto/damage_delta_solver/category/reason；归因仅四类：buff覆盖、SP分配、终结技时机、行动次数。
- 测试 `test_stage4a_auto.py`：同配置两次运行可复现；时间线重放后最终状态hash与累计伤害一致；单角色260AV baseline total=12360 vs exact=13350，diff_points≥3且有可解释归因；baseline不得声称最优/优于自动战斗（当前尚未声称）。
- 自动战斗基线未完成前不得声称“优于自动战斗”；当前只完成4a基线，性能优化与4b beam未实现。


## 边界声明修正
- 数值对照 12360 vs 13350 仅来自**单角色 Himeko 260AV 子切片**，不是用户真实配置/4角色完整切片，也不代表停云6魂或完整队伍；差值百分比约 (13350-12360)/13350≈7.42%，仅作单角色调优示例。
- 4角色切片未完成 exact optimal，也未做 baseline-vs-4char-exact 的数值结论；不得把单角色数值外推。
- 自动基线只证明可复现/可重放/差异可解释；未声称优于自动战斗，也未声称接近最优。
- `diff_points` 来自真实模拟时间线逐步比对，非硬编码；四类归因都是对应实际动作差异。
