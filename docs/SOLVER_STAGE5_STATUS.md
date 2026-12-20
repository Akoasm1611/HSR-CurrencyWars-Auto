# 阶段5 UI接入状态

- 新增 `hsrbot/solver/ui_adapter.py`：run_exact_slice_preview(beam_width=64, av_window=260) 走 beam_solver；只读解法结果并返回 UI-friendly dict（status/mode/proven_optimal/beam_width/elapsed_ms/total_damage/unmodeled_for_request/capability_gaps/assumptions/timeline/note）。
- `hsrbot/qt_backend.py`：新增 solverChanged Signal、solverResult Property、computeSolverPreview Slot；旧 computeRotation/legacy 路径保持不动。
- `hsrbot/qml/RotationPage.qml`：新增“新求解器 · 里程碑切片预览”面板，按钮运行 approx；显式展示状态、mode、proven_optimal、total_damage、unmodeled_for_request（未折叠）、capability_gaps、note。
- 面板标注 exact_slice_v1 milestone slice（非真实账号全配置）；不冒充真实账号最优轴；结果始终 approx/proven_optimal=False（beam）。
- `run.py --ui-smoke` exit0；63 solver tests OK。UI不阻塞（单次预览约0.34s）；未重建exe（缺PyInstaller构建环境，保留源码/构建脚本）。


## UI接入真实账号配队（阶段5b）
- `ui_adapter.run_account_team_preview(team_chars, av_window=260, beam_width=64)`：用后端当前 `_team_ids` 选中的账号角色数组调用 `request_from_account`，账号缓存只填 UnitConfig/面板；数据表稳定ID查机制；enemy=training_v1；SP3/energy0；RandomSpec expected/seed None；beam64。
- 结果总是 approx/proven_optimal=False；unmodeled_for_request 由 `_active_unmodeled` 按账号实际技能/行迹/星魂/光锥/遗器从 mechanism_manifest 收集 U/P，并合并模拟器 unmodeled（如E1无seed的proc_missing_seed）。例：Himeko行迹1003101(U)、银河LC(P)、大公4件(P)、Natasha E1(U)、Bronya E1 proc_missing_seed 都在面板显示。
- 配置缺失/未收录角色返回 insufficient_info + missing_fields，不崩溃；无队伍提示先选择配队。
- `qt_backend.computeSolverPreview` 改为用当前选中配队；RotationPage 面板标题改为“新求解器 · 当前配队 approx”，显示错误和 missing 原因、unmodeled/capability_gaps。
- 测试：`test_stage5_adapter.py`（2 tests）验证账号四人近似结果与活跃unmodeled、未知角色insufficient_info；总65 tests OK。
- 重新构建 exe：正式版 `dist\HSR-CurrencyWars-Auto.exe` 239,283,942 bytes SHA256 3F4DBFE4D4C4EF3244EFE015263EB5B5784CA5C5EBE9D1801FBDC8F5A504A3A2；验证版 `D:\DSerify_dist\HSR-CurrencyWars-Auto-verify.exe` selftest/solver-preview/ui-smoke 全部exit0。
