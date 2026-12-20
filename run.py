# -*- coding: utf-8 -*-
"""入口：默认图形界面；也支持 --cli 与 --ocr-now。"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENDOR = ROOT / "vendor"
if VENDOR.is_dir() and str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))
_GUIDE_ADDONS = Path(r"D:\DS\addons")
if _GUIDE_ADDONS.is_dir() and str(_GUIDE_ADDONS) not in sys.path:
    sys.path.insert(0, str(_GUIDE_ADDONS))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _ensure_stdout() -> None:
    # PyInstaller 的 --windowed 版本没有控制台，sys.stdout/stderr 为 None；
    # 这里接上空设备，保证 --cli / --selftest 等分支的 print 不会抛异常。
    try:
        if sys.stdout is None:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        if sys.stderr is None:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")
    except Exception:
        pass
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _cli(args: argparse.Namespace) -> int:
    from hsrbot.flow import BotRunner

    scan_environment = args.mode in ("env", "both")
    scan_affixes = args.mode in ("affix", "both")
    if scan_environment and not args.target.strip():
        print("错误：投资环境或组合模式必须通过 --target 指定目标投资环境。")
        return 2
    if scan_affixes and not args.affix:
        print("错误：词缀或组合模式必须至少通过 --affix 指定一个词缀。")
        return 2
    runner = BotRunner(
        target=args.target,
        target_type="environment",
        auto_select=args.auto_select,
        log_callback=lambda msg: print(msg, flush=True),
        status_callback=lambda msg: print(f"[状态] {msg}", flush=True),
        max_rounds=args.rounds,
        debug=args.debug,
        rest_every=args.rest_every,
        scan_environment=scan_environment,
        scan_affixes=scan_affixes,
        affixes=args.affix,
        env_overrides_affix=args.env_overrides_affix,
    )

    def on_sigint(_signum, _frame):
        runner.stop()

    try:
        import signal

        signal.signal(signal.SIGINT, on_sigint)
    except Exception:
        pass
    result = runner.run()
    print(f"结束状态：{result}；日志目录：{runner.run_dir}", flush=True)
    return 0 if result in ("success", "stopped", "rounds_done") else 1


def _ocr_now(args: argparse.Namespace) -> int:
    from hsrbot.flow import diagnose_current

    path, text = diagnose_current(args.target.strip(), "environment")
    print(text)
    if path:
        print(f"截图：{path}")
    return 0 if path else 1


def _selftest() -> int:
    from hsrbot.config import AFFIXES, ENVIRONMENTS
    from hsrbot.matcher import match_score, normalize
    from hsrbot.ocr import OcrItem, Screen

    assert len(ENVIRONMENTS) == 72, len(ENVIRONMENTS)
    assert len(AFFIXES) == 53, len(AFFIXES)
    assert len(set(ENVIRONMENTS)) == 72 and len(set(AFFIXES)) == 53
    assert match_score("银·金·彩", "银金彩") == 1.0
    assert match_score("刷新后仍未命中", "轮回不止") < 0.84
    assert normalize("剩余次数： 1") == "剩余次数1"
    from hsrbot.capture import _bezier_point, _ease_in_out

    assert _ease_in_out(0.0) == 0.0 and _ease_in_out(1.0) == 1.0
    mid = _bezier_point((0, 0), (100, 50), (200, 150), (300, 0), 0.5)
    assert abs(mid[0] - 150.0) < 1e-6
    # 构造与真实三选一类似的标题行，验证“只匹配标题区”。
    screen = Screen(
        image=None,  # type: ignore[arg-type]
        width=1920,
        height=1080,
        items=[
            OcrItem("投资环境", 0.99, 850, 70, 220, 40),
            OcrItem("长线利好", 0.99, 380, 360, 150, 50),
            OcrItem("增发货币", 0.99, 930, 350, 150, 50),
            OcrItem("第三张", 0.99, 1480, 360, 150, 50),
            OcrItem("剩余次数：1", 0.97, 760, 980, 200, 40),
            OcrItem("确认", 0.99, 1070, 980, 100, 40),
            OcrItem("随从强化", 0.97, 300, 930, 150, 40),
            OcrItem("同步行动", 0.97, 520, 930, 150, 40),
            OcrItem("侵蚀·第一位面强化", 0.97, 740, 930, 240, 40),
        ],
    )
    from hsrbot.matcher import find_env_refresh, find_target, find_word_hits

    assert find_target(screen, "长线利好") is not None
    assert find_target(screen, "没有这个") is None
    info = find_env_refresh(screen)
    assert info is not None and info.count == 1
    affix_hits = find_word_hits(screen, ["随从强化", "第一位面强化"], y0=0.5)
    assert [hit.word for hit in affix_hits] == ["随从强化"]
    # “第一位面强化”不能误命中“侵蚀·第一位面强化”。
    erosion_hits = find_word_hits(screen, ["侵蚀·第一位面强化"], y0=0.5)
    assert [hit.word for hit in erosion_hits] == ["侵蚀·第一位面强化"]

    # 账号工作台：使用纯内存示例验证解析与评分，不发起网络请求。
    from hsrbot.account import parse_profile

    sample = {
        "player": {"uid": "123456789", "name": "演示账号", "level": 70},
        "characters": [{
            "id": "1408", "name": "示例角色", "rarity": 5, "level": 80, "rank": 2,
            "path": "毁灭", "element": {"name": "物理", "color": "#FFFFFF"},
            "skill": [{"name": "普攻", "level": 6, "type": "普攻"}, {"name": "战技", "level": 10, "type": "战技"}],
            "light_cone": {"name": "示例光锥", "rarity": 5, "rank": 1, "level": 80},
            "relic": {"1": {"name": "示例遗器", "rarity": 5, "level": 15,
                            "main_property": {"name": "暴击率", "value": "32.4%"},
                            "sub_property": [{"name": "暴击率", "value": "5.8%"},
                                             {"name": "暴击伤害", "value": "22.6%"}]}},
            "relic_set": [{"name": "示例套装", "desc": 4}],
            "property": [{"name": "基础生命值", "base": "2388", "addition": "1459"},
                         {"name": "暴击率", "base": "84.3%", "addition": None}],
        }],
    }
    account = parse_profile(sample, "123456789")
    character = account["characters"][0]
    assert account["name"] == "演示账号" and character["name"] == "示例角色"
    assert 0 <= character["cultivation"] <= 100 and 0 <= character["relic_average"] <= 100
    assert character["light_cone"]["name"] == "示例光锥" and len(character["relics"]) == 1

    # 米游社战绩 data（不联网）：确认属性映射、副词条 times、光锥和命途补齐。
    from hsrbot.account import build_miyoushe_profile_payload

    miyoushe_raw = {"avatar_list": [{
        "id": 1408, "name": "示例角色", "rarity": 5, "level": 80, "rank": 1, "element": "物理",
        "equip": {"name": "示例光锥", "rarity": 5, "rank": 1, "level": 80},
        "skills": [{"point_id": 1, "remake": "普攻", "level": 6, "is_activated": True},
                   {"point_id": 2, "remake": "战技", "level": 10, "is_activated": True}],
        "relics": [{"id": 61011, "name": "示例遗器", "rarity": 5, "level": 15, "pos": 1,
                    "main_property": {"property_type": 1, "value": "705"},
                    "properties": [{"property_type": 5, "value": "5.8%", "times": 2}]}],
        "ornaments": [],
        "properties": [{"property_type": 1, "final": "3847"}, {"property_type": 4, "final": "117"}],
    }]}
    miyoushe_payload = build_miyoushe_profile_payload(
        miyoushe_raw, {"uid": "123456789", "nickname": "演示账号", "level": 70, "region": "prod_gf_cn"}
    )
    miyoushe_profile = parse_profile(miyoushe_payload, "123456789")
    miyoushe_char = miyoushe_profile["characters"][0]
    assert miyoushe_profile["source"].startswith("米游社")
    assert miyoushe_char["path"] == "毁灭" and miyoushe_char["element"] == "物理"
    assert miyoushe_char["relics"][0]["subs"][0]["rolls"] == 2.0
    assert miyoushe_char["relic_sets"]

    # 离线排轴引擎（合成数据，不联网）：基础AV、拉条、翁瓦克启动轴、阿哈时刻速度。
    from hsrbot.rotation import build_result

    def _rc(name, speed, path="毁灭", **extra):
        item = {
            "name": name, "level": 80, "rank": 0, "path": path, "element": "物理",
            "stats": [{"name": "速度", "display": str(speed)}],
            "light_cone": {}, "relic_sets": [],
        }
        item.update(extra)
        return item

    basic = build_result([_rc("测试输出", 100)], anchor_turns=2, aha_enabled=False, allow_ultimates=False)
    assert basic["ok"] and basic["has_opening"] is False and abs(basic["loop_av"] - 200.0) < 0.02
    adv = build_result([_rc("测试输出", 100), _rc("花火", 120, path="同谐")], anchor_turns=1, aha_enabled=False, allow_ultimates=False)
    assert adv["has_opening"] is False and abs(adv["loop_av"] - 83.33) < 0.05
    assert adv["loop"][0]["actor"] == "花火" and adv["loop"][1]["actor"] == "测试输出"
    assert abs(adv["loop"][0]["av"] - 83.33) < 0.05 and abs(adv["loop"][1]["av"] - 83.33) < 0.05
    von = build_result([_rc("翁瓦克测试", 120, relic_sets=[{"name": "生命的翁瓦克", "count": 2}])], anchor_turns=1, aha_enabled=False, allow_ultimates=False)
    assert von["has_opening"] and abs(von["opening_av"] - 50.0) < 0.02 and von["opening"][0]["kind"] == "gear_start"
    aha = build_result([_rc("欢愉甲", 200, path="欢愉"), _rc("欢愉乙", 100, path="欢愉")], anchor_turns=2, aha_enabled=True, allow_ultimates=False)
    assert aha["has_aha"] and abs(aha["aha_speed"] - 130.0) < 0.01
    assert any(ev["kind"] == "aha" for ev in aha["loop"])
    # 同时验证 OCR 模型/onnxruntime 能在当前运行方式（源码或打包 exe）下加载。
    from hsrbot.ocr import warm_up

    warm_up()
    print("selftest OK: OCR 模型加载、投资环境/词缀匹配、刷新次数、拟人化轨迹、账号解析（MiHoMo/米游社）与离线排轴引擎检查通过。")
    return 0


def main() -> int:
    _ensure_stdout()
    if os.environ.get("HSR_GUIDE_CHILD") == "1":
        from hsrbot.guide_child import main as guide_child_main
        url = sys.argv[-1] if len(sys.argv) > 1 else "about:blank"
        return int(guide_child_main(url) or 0)
    parser = argparse.ArgumentParser(description="星铁工具台：货币战争刷取、账号展示与排轴规划")
    parser.add_argument("--cli", action="store_true", help="不打开 GUI，使用命令行运行")
    parser.add_argument("--ocr-now", action="store_true", help="只 OCR 当前画面，不点击鼠标")
    parser.add_argument("--selftest", action="store_true", help="运行基础自检")
    parser.add_argument("--ui-smoke", action="store_true", help="启动 Qt Quick 界面后自动退出（打包验证用）")
    parser.add_argument("--solver-preview", action="store_true", help="运行新求解器里程碑切片预览并退出（打包验证用）")
    parser.add_argument("--target", "-t", default="", help="目标投资环境名称")
    parser.add_argument(
        "--mode",
        choices=["env", "affix", "both"],
        default="env",
        help="刷取模式：仅投资环境 / 仅词缀 / 组合（默认 env）",
    )
    parser.add_argument(
        "--affix",
        action="append",
        default=[],
        help="要规避的词缀，可重复指定；出现任意一条即重开",
    )
    parser.add_argument(
        "--env-overrides-affix",
        action="store_true",
        help="开关：出现目标投资环境时，即使命中词缀也不重开；默认关闭",
    )
    parser.add_argument("--auto-select", action="store_true", help="命中后自动点击目标卡（不点确认）")
    parser.add_argument("--rounds", type=int, default=0, help="最多完成 N 轮后停止；0 表示一直刷到目标")
    parser.add_argument(
        "--rest-every",
        type=int,
        default=0,
        help="每 6~11 轮随机休息 20~60 秒；设为 0 关闭安全休息（默认关闭）",
    )
    parser.add_argument("--debug", action="store_true", help="保存每个关键界面的截图（调试用）")
    args = parser.parse_args()

    if args.selftest:
        return _selftest()
    if args.solver_preview:
        from hsrbot.solver.ui_adapter import run_exact_slice_preview
        result = run_exact_slice_preview()
        print(f"solver-preview status={result.get('status')} mode={result.get('mode')} total_damage={result.get('total_damage')} timeline={len(result.get('timeline') or [])}")
        return 0 if result.get("status") in ("approx", "optimal") else 1
    if args.ocr_now:
        return _ocr_now(args)
    if args.cli:
        return _cli(args)
    # v4：默认使用 PySide6 + Qt Quick（QML / Direct3D 11）GPU 界面。
    from hsrbot.qt_main import main as qt_main

    return int(qt_main(smoke_ms=3000 if args.ui_smoke else 0) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
