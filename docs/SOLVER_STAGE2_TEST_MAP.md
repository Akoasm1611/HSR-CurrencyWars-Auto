# 阶段2b测试映射表（未全部补齐时如实标注）

| 评审要求 | 测试名 / 位置 | 断言结果 | 覆盖状态 |
|---|---|---|---|
| capability_gaps非空+unmodeled_for_request空允许optimal；后者非空禁止 | `test_exact_slice_config_gate_has_empty_request_unmodeled_and_capability_gaps_allowed` | 通过 | 已覆盖 |
| exact slice静态配置 | 同上 + `test_validate_slice_default_rejects_unexecuted_enabled_mechanics` | 通过 | 已覆盖 |
| 启用未执行星魂/行迹默认拒绝 | `test_validate_slice_default_rejects_unexecuted_enabled_mechanics` | 通过（Tingyun E4/E6、Himeko DoT行迹、Natasha E1） | 已覆盖 |
| 固定种子proc可复现、E0不触发、SP合法 | `test_bronya_e1_probability_branch_seed_reproducible_and_sp_legality` | 通过 | 已覆盖 |
| 失败roll不进入proc_history/成功进入状态 | `test_proc_history_keeps_only_successful_state_affecting_proc` | 通过 | 已覆盖（搜索层“不同proc不合并”仍待阶段3） |
| proc冷却1回合/SP满计数浪费 | 无专用测试 | — | 阶段4 approx路径延后（exact slice禁用proc） |
| pending下一个实际队列友方消费、拉条后Himeko消费 | `test_bronya_lightcone_pending_next_ally_and_every_two_ults_sp` | 通过 | 已覆盖 |
| pending终结技插入不消费 | `test_pending_multi_source_consumed_but_ultimate_insert_does_not_consume` | 通过 | 已覆盖 |
| pending多实例不串扰 | `test_pending_multi_source_consumed_but_ultimate_insert_does_not_consume` | 通过 | 已覆盖 |
| Tingyun E1赐福目标终结技速度+20% | `test_tingyun_e1_blessed_ally_ultimate_speed_buff_and_e2_kill_energy` | 通过 | 已覆盖 |
| Tingyun E2击杀回能5 | 同上（低血量fixture） | 通过 | 已覆盖 |
| Tingyun E2同回合第二次击杀不触发、跨回合重置 | `test_tingyun_e2_same_turn_second_kill_blocked_and_next_turn_reset` | 通过 | 已覆盖 |
| 姬子追加攻击立即行动、不消耗回合 | `test_himeko_talent_follow_up_is_immediate_action_record_without_consuming_turn` | 通过 | 已覆盖 |
| 附加伤害独立实例/独立暴击roll | `test_tingyun_blessing_additional_damage_separate_instance_and_independent_crit_roll` | 通过 | 已覆盖 |
| 条件增伤/暴击血量条件逐次判定 | `test_condition_trace_hp_gate_and_burn_bonus_are_evaluated_per_event` | 通过 | 已覆盖 |
| Himeko LC敌人数动态攻击力 | `test_himeko_lightcone_enemy_count_attack_and_relic_2pc_4pc` | 通过 | 已覆盖 |
| Himeko LC AOE中途击杀后续降攻 | `test_himeko_lightcone_aoe_mid_kill_reduces_later_hit_attack` | 通过 | 已覆盖 |
| 遗器2件仅follow_up标签 | 同上 | 通过 | 已覆盖 |
| 遗器4件叠层上限/到期/伤害（已降级P） | 同上（现有测试通过，但语义已降级P） | — | 降级P，不计E |
| 遗器4件刷新跨回合/数值影响 | 无专用测试 | — | P降级、待权威语义确认，不计E/不进exact slice |
| 星魂门控E0/E6、E4因子 | `test_eidolon_level_gate...`、`test_bronya...` | 通过 | 已覆盖 |
| 数值乘区/伤害后哈希 | `test_damage_engine.py` | 通过 | 已覆盖 |
| AST禁止字面量AV（含新模块） | `test_lint.py` | 通过 | 已覆盖 |
| finalize_status门禁 | `test_schema.py`、slice test | 通过 | 已覆盖 |


## 阶段3精确搜索补测
| 评审要求 | 测试名 / 位置 | 断言结果 | 覆盖状态 |
|---|---|---|---|
| exact DP与独立暴力枚举一致 | `test_exact_search_matches_independent_brute_force_on_slice` | 通过；score一致（13350级 slice 单角色260AV）；重放哈希/累计伤害一致 | 已覆盖 |
| 搜索候选由合法性枚举产生 | `ActionGenerator.candidates` + 上述测试 | 通过 | 已覆盖 |
| exact结果仍过finalize_status门禁 | `test_finalize_gate_blocks_optimal_with_request_unmodeled_but_not_capability_gaps` | 通过 | 已覆盖 |
| pending窗口结束清理、follow-up flush不消费 | `test_window_end_clears_pending_and_followup_flush_does_not_consume` | 通过 | 已覆盖 |
| 额外行动(extra_turn) | 引擎未实现该机制、当前切片不启用 | — | 不适用（范围外） |
| 搜索层不同proc序列不合并/approx分支 | 未实现procapprox搜索 | — | 延后阶段4 approx路径（exact slice禁用proc） |
| proc1回合冷却、SP满计数浪费 | `test_proc_cooldown_one_turn_and_sp_cap` | 通过 | 已覆盖（approx/搜索路径边界另计） |
| 遗器4件刷新/跨回合/数值影响 | — | — | 已降级P、语义待确认，不计E/不进exact slice |

| proc配置搜索必须approx/不同proc序列哈希不同 | `test_proc_configuration_search_is_approx_and_proc_sequences_not_merged` | 通过 | 已覆盖 |
| 4角色exact预算行为 | `SOLVER_STAGE3_STATUS.md` 实跑 | budget_exhausted（不返回optimal） | 已记录 |

| 阶段4a auto_baseline 可复现/重放/差异可解释 | `test_stage4a_auto.py` | 通过 | 已覆盖 |
| 性能分项计时 | `SOLVER_STAGE3_STATUS.md` §7（5s剖面） | execute≈65%、clone≈29%、hash3.5%、candidate1%、damage≈1% | 已记录（未优化达标） |

| SP已满时通用proc回SP：clamp5、actual amount0、冷却/历史照常消耗 | `test_proc_cooldown_one_turn_and_sp_cap` | 通过 | 已覆盖 |
| 布洛妮娅E1冷却语义：触发回合有效→下一回合跳过→再下一回合恢复 | `test_proc_cooldown_one_turn_and_sp_cap` | 通过 | 已覆盖 |
| 停云E6只含终结技回能+10，无伤害倍率 | 数据description + `test_eidolon_level_gate...`（E0=55/E6=65） | 通过 | 已覆盖（E4伤害因子单独测试1.2） |

| 性能优化Step2搜索模式延迟快照/日志：0.49ms/节点，语义回归 | `SOLVER_STAGE3_STATUS.md` §10 + 63 tests | 通过 | 已达成<0.5ms目标 |
| 4角色beam64 260AV≤5s、status approx/proven false、重放一致 | `test_beam64_four_char_slice_within_5s_is_approx_and_replayable` | 通过（约0.34s） | 已覆盖 |
| 单角色beam<=exact、不冒充最优 | `test_beam_never_exceeds_exact_on_small_single_char_slice` | 通过 | 已覆盖 |

| 阶段5 UI预览面板显式展示unmodeled/capability_gaps | `run.py --ui-smoke` exit0 + `SOLVER_STAGE5_STATUS.md` | 通过（QML加载无错误退出0） | 已覆盖（未重建exe） |
