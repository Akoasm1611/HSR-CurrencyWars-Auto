# -*- coding: utf-8 -*-
"""货币战争投资环境/策略自动刷取状态机。"""
from __future__ import annotations

import os
import random
import re
import shutil
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from PIL import ImageDraw

from .capture import GameNotFoundError, GameWindow, f8_down, f8_pressed_event, find_game_window, is_admin
from .config import (
    AFFIX_SCREEN_HINTS,
    AVOID_SCORE,
    BLANK_CONTINUE_POINT,
    BOTTOM_CENTER_POINT,
    BUTTON_SCORE,
    CARD_TITLE_Y_MAX,
    CURRENT_LOG_DIR,
    DIAGNOSE_LOG_DIR,
    ENV_CARD_POINTS,
    ENV_CONFIRM_POINT,
    ENVIRONMENT_AVOID,
    EXIT_MENU_POINT,
    LOG_DIR,
    SETTLEMENT_FALLBACK_POINT,
    STRATEGY_AVOID,
    STRATEGY_CARD_POINTS,
    STRATEGY_CONFIRM_POINT,
    STRATEGY_REFRESH_POINTS,
    TARGET_ANY,
    TARGET_ENVIRONMENT,
    TARGET_SCORE,
    TARGET_STRATEGY,
    TIMEOUT_BOARD,
    TIMEOUT_CHOICE_SCREEN,
    TIMEOUT_RETURN_HOME,
    TIMEOUT_SETTLEMENT_DIALOG,
    TIMEOUT_START_READY,
)
from .matcher import (
    ButtonHit,
    RefreshInfo,
    TargetHit,
    card_column,
    column_for_x,
    contains_text,
    find_avoid_columns,
    find_button,
    find_env_refresh,
    find_strategy_refreshes,
    find_target,
    find_word_hits,
    match_score,
    normalize,
    refresh_total,
)
from .ocr import Screen, recognize, warm_up


class StopRequested(Exception):
    pass


class AutomationError(RuntimeError):
    pass


def _safe_name(text: str) -> str:
    text = re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", text)
    return text[:60] or "screen"


class BotRunner:
    def __init__(
        self,
        target: str,
        target_type: str,
        auto_select: bool = False,
        log_callback: Optional[Callable[[str], None]] = None,
        status_callback: Optional[Callable[[str], None]] = None,
        max_rounds: Optional[int] = None,
        debug: bool = False,
        rest_every: int = 0,
        scan_environment: bool = True,
        scan_affixes: bool = False,
        affixes: Optional[list[str]] = None,
        env_overrides_affix: bool = False,
    ):
        self.target = (target or "").strip()
        self.target_type = target_type
        self.auto_select = bool(auto_select)
        self.scan_environment = bool(scan_environment)
        self.scan_affixes = bool(scan_affixes)
        self.affixes = [str(word).strip() for word in (affixes or []) if str(word).strip()]
        self.env_overrides_affix = bool(env_overrides_affix)
        self._affix_hit_this_round = False
        self._affix_checked = False
        self._force_restart = False
        self.max_rounds = max_rounds if max_rounds and max_rounds > 0 else None
        self.debug = bool(debug)
        self.rest_every = max(0, int(rest_every))
        self._next_rest_round = (
            random.randint(max(4, self.rest_every - 2), self.rest_every + 3)
            if self.rest_every
            else None
        )
        self.log_callback = log_callback or (lambda _msg: None)
        self.status_callback = status_callback or (lambda _msg: None)
        self.stop_event = threading.Event()
        self.game: Optional[GameWindow] = None
        self.result: Optional[str] = None
        self.round_no = 0
        self.completed_rounds = 0
        self.run_dir: Path = CURRENT_LOG_DIR
        self.log_file: Optional[Path] = None
        self._seq = 0
        self._f8_prev = False
        self._f8_watch_stop = threading.Event()
        self._refreshed_env = False
        self._refreshed_strategy = False
        self._env_signature: tuple[str, ...] | None = None
        self._env_selected_column: int | None = None
        self._start_time = time.time()

    # ------------------------------------------------------------------ 基础
    def _log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] {message}"
        try:
            if self.log_file is not None:
                with self.log_file.open("a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
        except Exception:
            pass
        try:
            self.log_callback(line)
        except Exception:
            pass

    def _status(self, message: str) -> None:
        try:
            self.status_callback(message)
        except Exception:
            pass

    @staticmethod
    def _reset_dir(path: Path) -> None:
        try:
            if path.exists():
                shutil.rmtree(path, ignore_errors=True)
        except Exception:
            pass
        try:
            path.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

    def _prepare_run_logs(self) -> None:
        """新会话开始：清空旧日志，只保留本轮结果，避免图片/OCR 无限堆积。"""
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            for child in list(LOG_DIR.iterdir()):
                try:
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink()
                except Exception:
                    pass
        except Exception:
            pass
        self._reset_round_logs()

    def _reset_round_logs(self) -> None:
        """新一轮开始：删除上一轮日志，重新建立本轮日志目录。"""
        self._reset_dir(CURRENT_LOG_DIR)
        self.run_dir = CURRENT_LOG_DIR
        self.log_file = CURRENT_LOG_DIR / "bot.log"
        self._seq = 0

    def stop(self) -> None:
        self.stop_event.set()

    def _watch_f8(self) -> None:
        """Dedicated fast F8 listener: catches a short tap even while OCR/capture is blocking."""
        while not self._f8_watch_stop.is_set() and not self.stop_event.is_set():
            try:
                if f8_pressed_event():
                    if not self.stop_event.is_set():
                        self._log("检测到 F8，已停止。")
                    self.stop_event.set()
                    return
            except Exception:
                pass
            time.sleep(0.01)

    def _check_stop(self) -> None:
        if self.stop_event.is_set():
            raise StopRequested()

    def _sleep(self, seconds: float) -> None:
        end = time.time() + max(0.0, seconds)
        while time.time() < end:
            self._check_stop()
            time.sleep(min(0.05, max(0.0, end - time.time())))

    def _human_pause(self, base: float, jitter: float = 0.25, minimum: float = 0.06) -> None:
        low = max(minimum, base - jitter)
        high = max(low, base + jitter)
        self._sleep(random.uniform(low, high))

    def _read(self, label: Optional[str] = None, region=None) -> Screen:
        self._check_stop()
        if self.game is None:
            raise AutomationError("游戏窗口尚未定位。")
        image = self.game.capture()
        screen = recognize(image, region=region)
        if label:
            self._save_ocr(label, screen)
        return screen

    def _next_label(self, prefix: str) -> str:
        self._seq += 1
        return f"{self._seq:03d}_{prefix}"

    def _save_ocr(self, name: str, screen: Screen) -> None:
        if not self.run_dir:
            return
        stem = self._next_label(_safe_name(name))
        path = self.run_dir / f"{stem}.txt"
        try:
            path.write_text(screen.raw_text, encoding="utf-8")
            if self.debug:
                screen.image.save(self.run_dir / f"{stem}.png")
        except Exception:
            pass

    def _save_image(self, screen: Screen, name: str, hit: Optional[TargetHit] = None) -> Path:
        path = self.run_dir / f"{self._next_label(_safe_name(name))}.png"
        try:
            image = screen.image.copy()
            if hit is not None:
                draw = ImageDraw.Draw(image)
                pad = 8
                draw.rectangle(
                    (hit.item.x - pad, hit.item.y - pad, hit.item.right + pad, hit.item.bottom + pad),
                    outline=(255, 60, 60),
                    width=5,
                )
                draw.rectangle(
                    (hit.item.x - pad, max(0, hit.item.y - pad - 34),
                     hit.item.x + 210, hit.item.y - pad),
                    fill=(180, 20, 20),
                )
                draw.text((hit.item.x - pad + 8, max(2, hit.item.y - pad - 29)), "TARGET", fill=(255, 255, 255))
            image.save(path)
        except Exception:
            pass
        return path

    @staticmethod
    def _is_protected_click(rx: float, ry: float) -> bool:
        """Bottom-left 晋升点/积分 info strip on the difficulty page: never a gameplay control."""
        return 0.0 <= rx <= 0.235 and 0.78 <= ry <= 0.965

    def _click_point(self, rx: float, ry: float, reason: str, settle: float = 0.08) -> None:
        self._check_stop()
        if self.game is None:
            raise AutomationError("游戏窗口尚未定位。")
        # Explicit card-refresh buttons legitimately live near the lower-left of a selection page.
        allowed_ui = ("刷新投资策略", "刷新投资环境")
        if self._is_protected_click(rx, ry) and not any(token in reason for token in allowed_ui):
            self._log(f"安全保护：已跳过底部晋升点/积分区域点击（{reason} @ {rx:.3f},{ry:.3f}）")
            return
        x, y = self.game.click_relative(rx, ry, settle=settle, stop_check=self._check_stop)
        self._log(f"点击：{reason} @ {rx:.3f},{ry:.3f} -> {x},{y}")

    def _click_item(self, screen: Screen, hit: ButtonHit, reason: str) -> None:
        self._click_point(
            hit.item.cx / max(1.0, float(screen.width)),
            hit.item.cy / max(1.0, float(screen.height)),
            reason,
        )

    def _click_card(self, column: int, strategy: bool, reason: str) -> None:
        points = STRATEGY_CARD_POINTS if strategy else ENV_CARD_POINTS
        x, y = points[max(0, min(2, int(column)))]
        self._click_point(x, y, reason)

    # ------------------------------------------------------------- 界面判定
    def _is_home(self, screen: Screen) -> bool:
        if contains_text(screen, ["开始货币战争", "开始「货币战争」"], 0.76):
            return True
        # 兼容按钮文字被拆开或 OCR 少一两个字的情况。
        has_start = find_button(screen, ["开始"], 0.82, x0=0.55, y0=0.70) is not None
        has_title = any(
            match_score(item.text, "零和博弈") >= 0.8 or match_score(item.text, "货币战争") >= 0.82
            for item in screen.items
        )
        return has_start and has_title

    def _is_env_screen(self, screen: Screen) -> bool:
        title = False
        for item in screen.items:
            if item.cy / screen.height > 0.26:
                continue
            nt = normalize(item.text)
            if nt in {"投资环境", "选择投资环境"} or match_score(item.text, "投资环境") >= 0.92:
                title = True
                break
        if not title:
            return False
        has_remaining = find_env_refresh(screen) is not None or contains_text(screen, ["剩余次数"], 0.72)
        has_confirm = find_button(screen, ["确认", "确定"], 0.78, y0=0.70) is not None
        return has_remaining or has_confirm

    def _is_strategy_screen(self, screen: Screen) -> bool:
        title = False
        for item in screen.items:
            if item.cy / screen.height > 0.24:
                continue
            nt = normalize(item.text)
            if nt in {"请选择投资策略", "选择投资策略", "投资策略"}:
                title = True
                break
            if "选择投资策略" in nt:
                title = True
                break
        has_back = contains_text(screen, ["返回备战界面"], 0.76)
        has_refresh = bool(find_strategy_refreshes(screen)) or contains_text(screen, ["刷新次数"], 0.74)
        has_confirm = find_button(screen, ["确认", "确定"], 0.78, y0=0.70) is not None
        return (title or has_back) and (has_refresh or has_confirm)

    def _is_board(self, screen: Screen) -> bool:
        # 只在强棋盘特征上判定，避免策略卡描述里的“金币/商店”等词误判。
        if contains_text(screen, ["备战阶段", "挑战开始", "战斗开始"], 0.80):
            return True
        return find_button(screen, ["出战"], 0.82, x0=0.62, y0=0.55) is not None

    def _is_affix_screen(self, screen: Screen) -> bool:
        """识别进入对局前的词缀/敌人词条页面。"""
        # 最稳定的特征：底部有“敌人难度”，或同时出现多个词条 chip。
        if contains_text(screen, ["敌人难度"], 0.80):
            return True
        hint_count = sum(
            1 for hint in AFFIX_SCREEN_HINTS
            if hint != "敌人难度" and contains_text(screen, [hint], 0.78)
        )
        if hint_count >= 2:
            return True
        # OCR 漏掉固定提示时：如果下半屏命中已选词缀，且页面有“下一步”，也按词缀页处理。
        if self.affixes and find_word_hits(screen, self.affixes, y0=0.50):
            return find_button(screen, ["下一步"], 0.78, y0=0.60) is not None
        return False

    def _handle_affix_screen(self, screen: Screen) -> bool:
        """检查本局词缀。

        返回 True 只表示“仅词缀模式下未命中词缀，已经成功停止”。
        命中词缀时返回 False，并通过 _force_restart / _affix_hit_this_round 传递重开意图。
        """
        self._affix_checked = True
        self._save_ocr("affix", screen)
        if not self.affixes:
            return False
        hits = find_word_hits(screen, self.affixes, y0=0.50)
        if hits:
            self._affix_hit_this_round = True
            hit_text = "、".join(f"{hit.word}（识别“{hit.item.text}”）" for hit in hits)
            self._log(f"词缀命中（规避列表）：{hit_text}")
            # 开关关闭（默认）：命中即重开，哪怕下一屏出现目标投资环境。
            # 开关开启且同时刷投资环境：先继续看环境；目标出现才豁免，否则仍重开。
            if self.scan_environment and self.env_overrides_affix:
                self._force_restart = False
                self._log("目标环境优先已开启：继续检查投资环境，目标出现则不重开。")
            else:
                self._force_restart = True
                self._log("本局命中规避词缀，将不会停止在投资环境页。")
            return False

        self._affix_hit_this_round = False
        self._log("词缀页面：未命中任何规避词缀。")
        if not self.scan_environment:
            return self._affix_clean_success(screen)
        return False

    def _affix_clean_success(self, screen: Screen) -> bool:
        self.result = "AFFIX_CLEAN"
        self._save_image(screen, "success_affix_clean")
        self._log("★ 词缀单独刷取：未命中任何选定规避词缀，流程结束。")
        self._status("成功：本局未出现规避词缀，已停止")
        self._beep()
        return True

    # ------------------------------------------------------------------ 主循环
    def run(self) -> str:
        if not self.scan_environment and not self.scan_affixes:
            self._status("请至少启用一种刷取模式")
            return "error"
        if self.scan_environment and not self.target:
            self._status("请先填写目标投资环境")
            return "error"
        if self.scan_affixes and not self.affixes:
            self._status("请至少选择一个规避词缀")
            return "error"
        # 《星穹铁道》通常以管理员权限运行；非管理员进程的鼠标输入会被 UIPI 拦截。
        # 启动.bat 会自动请求管理员权限；这里再做一次明确检查，避免“看起来在跑但点不动”。
        if not is_admin() and os.environ.get("HSR_ALLOW_NON_ADMIN") != "1":
            self._status("需要管理员权限：请以管理员身份运行本程序。")
            self._log("当前不是管理员权限；游戏输入可能无效。已中止。")
            return "error"
        self._start_time = time.time()
        # 每次启动只保留本次会话的当前轮日志；旧的截图/OCR 目录不会越积越多。
        self._prepare_run_logs()
        self._log(
            f"启动：投资环境={self.scan_environment} 词缀={self.scan_affixes} 目标={self.target or '-'} "
            f"规避词缀={self.affixes or '-'} 自动选中={self.auto_select} "
            f"目标环境优先={self.env_overrides_affix} 安全休息={bool(self.rest_every)}"
        )
        self._f8_watch_stop = threading.Event()
        # Drain any stale press state, then watch F8 continuously on a dedicated thread.
        try:
            f8_pressed_event()
        except Exception:
            pass
        threading.Thread(target=self._watch_f8, name="hsr-f8-watch", daemon=True).start()
        try:
            self._status("加载 OCR 模型...")
            warm_up()
            self._check_stop()
            self._status("定位游戏窗口...")
            self.game = find_game_window()
            self._log(f"游戏窗口：{self.game.title} 客户区 {self.game.rect.width}x{self.game.rect.height}")
            ratio = self.game.rect.width / max(1, self.game.rect.height)
            if abs(ratio - 16 / 9) > 0.08:
                self._log("警告：当前客户区不是 16:9。程序按 16:9 界面校准，非 16:9 可能需要重新校准坐标。")
            self.game.activate()
            self._sleep(0.45)
            self._status("检查起始界面...")
            screen = self._read("start")
            if not self._is_home(screen):
                self._save_image(screen, "error_not_home")
                self._log("当前不在“货币战争”首页。OCR：\n" + screen.raw_text)
                raise AutomationError(
                    "起始界面不是货币战争首页。请先回到首页：点击右下角“开始「货币战争」”之前的界面。"
                )
            self._f8_prev = f8_down()
            self._log("起始界面确认，开始自动刷取。")
            while True:
                self._check_stop()
                self.round_no += 1
                if self.round_no > 1:
                    # 下一轮开始：删除上一轮的全部日志/截图/OCR 文本。
                    self._reset_round_logs()
                    self._log("已自动删除上一轮日志，开始新一轮。")
                self._log(f"========== 第 {self.round_no} 轮 ==========")
                self._refreshed_env = False
                self._refreshed_strategy = False
                try:
                    found = self._run_round()
                except StopRequested:
                    raise
                except Exception as exc:
                    self._status(f"出错：{exc}")
                    self._log(f"本轮出错：{exc}")
                    try:
                        screen = self._read("error_current")
                        self._save_image(screen, "error")
                    except Exception:
                        pass
                    raise
                if found:
                    self._log("已达成停止条件，流程结束。")
                    return "success"
                self.completed_rounds += 1
                if self.max_rounds is not None and self.completed_rounds >= self.max_rounds:
                    self._log(f"已完成设定的 {self.max_rounds} 轮，停止。")
                    self._status(f"已完成 {self.max_rounds} 轮，停止。")
                    return "rounds_done"
                # 防止长时间机械连刷：每 6~11 轮随机长休 20~60 秒，具体间隔也随机。
                if (
                    self.rest_every
                    and self._next_rest_round is not None
                    and self.completed_rounds >= self._next_rest_round
                ):
                    seconds = random.uniform(20.0, 60.0)
                    self._log(f"安全休息：已连续刷 {self.completed_rounds} 轮，随机休息 {seconds:.0f} 秒。")
                    self._status(f"安全休息 {seconds:.0f} 秒（按 F8 可中止）...")
                    self._sleep(seconds)
                    self._next_rest_round = self.completed_rounds + random.randint(
                        max(4, self.rest_every - 2), self.rest_every + 3
                    )
                    self._log("休息结束，继续。")
        except StopRequested:
            self._status("已停止")
            self._log("用户停止。")
            return "stopped"
        except GameNotFoundError as exc:
            self._status(str(exc))
            self._log(str(exc))
            return "error"
        except AutomationError as exc:
            self._status(str(exc))
            self._log(str(exc))
            try:
                (self.run_dir / "error.txt").write_text(
                    f"{exc}\n\n{getattr(self, '_last_ocr', '')}", encoding="utf-8"
                )
            except Exception:
                pass
            return "error"
        except Exception as exc:
            self._status(f"未预期错误：{exc}")
            self._log("未预期错误：\n" + traceback.format_exc())
            return "error"
        finally:
            self._f8_watch_stop.set()
            if self.game is not None:
                self._log("已结束。")

    def _run_round(self) -> bool:
        self._env_signature = None
        self._env_selected_column = None
        self._affix_hit_this_round = False
        self._affix_checked = False
        self._force_restart = False
        if self._start_run():
            return True
        found = self._resolve_choices()
        if found:
            return True
        self._leave_and_settle()
        self._return_home()
        self._log(f"第 {self.round_no} 轮完成，准备下一轮。")
        return False

    # --------------------------------------------------------------- 开始一局
    def _start_run(self) -> bool:
        self._status("等待进入货币战争...")
        # 仍等 OCR 确认当前页面后再点击；只压缩过场等待，不恢复固定频率连点。
        self._human_pause(0.45, 0.25, minimum=0.20)

        self._status("等待开局准备页面...")
        deadline = time.time() + TIMEOUT_START_READY
        blank_clicked = False
        next_clicks = 0
        mode_clicks = 0
        last_logged = 0.0
        while time.time() < deadline:
            self._check_stop()
            screen = self._read()
            self._last_ocr = screen.raw_text
            if self._is_env_screen(screen) or self._is_strategy_screen(screen):
                self._log("已到达开局三选一。")
                return False
            if self._is_board(screen):
                self._log("已直接进入棋盘。")
                return False
            # 词缀页面在投资环境之前。先在这里扫描，避免继续点到“下一步”后才检查。
            if self.scan_affixes and not self._affix_checked and self._is_affix_screen(screen):
                if self._handle_affix_screen(screen):
                    return True
            if self._is_home(screen):
                hit = find_button(screen, ["开始货币战争", "开始「货币战争」"], 0.76, x0=0.55, y0=0.70)
                if hit is not None:
                    self._click_item(screen, hit, "首页开始按钮")
                    self._human_pause(0.65, 0.30, minimum=0.35)
                    continue
            start_hit = find_button(screen, ["开始对局", "开始"], 0.80, x0=0.50, y0=0.68)
            next_hit = find_button(screen, ["下一步"], 0.78, x0=0.50, y0=0.68)
            if next_hit is not None and next_clicks < 4:
                self._click_item(screen, next_hit, "下一步")
                next_clicks += 1
                self._human_pause(0.62, 0.30, minimum=0.35)
                continue
            if start_hit is not None:
                self._click_item(screen, start_hit, "开始对局")
                self._human_pause(0.62, 0.30, minimum=0.35)
                continue
            # "标准博弈" also appears as a small static badge in the bottom-left 晋升点/积分 strip.
            # Only match an explicit enter button, or the wide button on the right side of the page.
            mode_hit = find_button(screen, ["进入标准博弈", "开始标准博弈"], 0.80, y0=0.40)
            if mode_hit is None:
                mode_hit = find_button(screen, ["标准博弈"], 0.86, x0=0.60, y0=0.62, y1=0.96)
            if (
                mode_hit is not None
                and mode_clicks < 2
                and not self._is_protected_click(
                    mode_hit.item.cx / max(1.0, float(screen.width)),
                    mode_hit.item.cy / max(1.0, float(screen.height)),
                )
            ):
                self._click_item(screen, mode_hit, "选择标准博弈")
                mode_clicks += 1
                self._human_pause(0.80, 0.35, minimum=0.45)
                continue
            if next_clicks and not blank_clicked and not self._is_env_screen(screen) and not self._is_strategy_screen(screen):
                # 兼容“点击空白处继续”的过场页；但绝不在已经出现三选一时点空白，避免误选卡片。
                self._click_point(*BLANK_CONTINUE_POINT, "过场空白继续", settle=0.05)
                blank_clicked = True
                self._human_pause(0.52, 0.25, minimum=0.30)
                continue
            if time.time() - last_logged > 6:
                self._log("等待开局页... OCR：" + " | ".join(item.text for item in screen.items[:10]))
                last_logged = time.time()
            self._sleep(0.22)

        screen = self._read("error_start_timeout")
        self._save_image(screen, "error_start_timeout")
        raise AutomationError("等待开局界面超时（没有找到投资环境/投资策略三选一）。")

    # -------------------------------------------------------------- 三选一处理
    def _resolve_choices(self) -> bool:
        self._status("识别三选一...")
        deadline = time.time() + TIMEOUT_CHOICE_SCREEN + 20.0
        while time.time() < deadline:
            self._check_stop()
            screen = self._read()
            self._last_ocr = screen.raw_text
            if self._is_env_screen(screen):
                self._log("识别到【投资环境】三选一。")
                if self._process_environment(screen):
                    return True
                continue
            if self._is_strategy_screen(screen):
                self._log("识别到【投资策略】三选一。")
                if self._process_strategy(screen):
                    return True
                continue
            if self._is_board(screen):
                self._log("已进入棋盘。")
                return False
            # 额外的选择/确认弹窗：只点击明确的确认类按钮。
            hit = find_button(screen, ["下一步", "确认", "确定"], 0.80, y0=0.60)
            if hit is not None:
                self._click_item(screen, hit, "额外弹窗确认")
                self._sleep(0.55)
                continue
            self._sleep(0.25)

        screen = self._read("error_choice_timeout")
        self._save_image(screen, "error_choice_timeout")
        raise AutomationError("等待投资环境/投资策略三选一超时。")

    def _process_environment(self, screen: Screen) -> bool:
        self._save_ocr("env", screen)
        signature = self._title_signature(screen)

        # 已经在同一页选中了卡片，但页面还没切走：说明还需要确认，不要再换一张卡。
        if self._env_signature == signature and self._env_selected_column is not None:
            column = self._env_selected_column
            self._log("投资环境仍停留在已选中页面，点击同一张卡确认。")
            self._click_card(column, False, f"再次点击已选投资环境第 {column + 1} 张")
            self._sleep(0.72)
            after = self._read()
            if self._is_env_screen(after):
                confirm = find_button(after, ["确认", "确定"], 0.78, y0=0.70)
                if confirm is not None:
                    self._click_item(after, confirm, "确认投资环境")
                    self._sleep(0.62)
            return False

        if self._force_restart:
            self._log("本局已判定需要重开（词缀命中），跳过目标环境判断和刷新。")
        elif self.scan_environment:
            hit = find_target(screen, self.target, TARGET_SCORE)
            if hit is not None:
                return self._target_found(screen, hit, is_strategy=False)
            self._log("投资环境：未发现目标。")
            if self.scan_affixes and self._affix_hit_this_round:
                # 目标环境未出现，且开关为“目标环境优先”时也只有目标出现才豁免。
                self._force_restart = True
                self._log("目标环境未出现且词缀命中，本局强制重开。")
            elif not self._refreshed_env:
                info = find_env_refresh(screen)
                if info is not None and (info.count is None or info.count > 0):
                    self._status("刷新投资环境一次...")
                    self._click_point(
                        info.item.cx / screen.width,
                        info.item.cy / screen.height,
                        f"刷新投资环境（{info.text}）",
                    )
                    self._refreshed_env = True
                    self._sleep(0.80)
                    screen2 = self._read("env_after_refresh")
                    hit2 = find_target(screen2, self.target, TARGET_SCORE)
                    if hit2 is not None:
                        return self._target_found(screen2, hit2, is_strategy=False)
                    screen = screen2
                    signature = self._title_signature(screen)
                    self._env_signature = signature
                    self._env_selected_column = None
                    self._log("刷新后仍未发现目标。")
                else:
                    self._refreshed_env = True
                    self._log("当前没有可用刷新次数，直接选择。")
        else:
            self._log("未启用投资环境刷取，跳过目标环境判断。")

        # 避开会触发额外流程的环境，其余按权重随机（中间略高，但不再固定）。
        blocked = find_avoid_columns(screen, ENVIRONMENT_AVOID, AVOID_SCORE)
        column = self._choose_safe_column(blocked)
        self._log(f"投资环境：选择安全列 {column + 1}（避开列：{sorted(blocked)}）。")
        self._env_signature = self._title_signature(screen)
        self._env_selected_column = column
        self._click_card(column, False, f"选择投资环境第 {column + 1} 张")
        # 经验证的流程：点击卡片后等待选择动画，再点同一张卡确认。
        # v3.0 将过场等待从 2.5s 压到 1.35s；若 OCR 仍读到同一页，下面会自动再点一次。
        self._sleep(1.35)
        after = self._read()
        self._last_ocr = after.raw_text
        if self._is_strategy_screen(after):
            self._log("选择投资环境后已进入投资策略页。")
            return False
        if self._is_env_screen(after):
            self._log("投资环境已选中，点击同一张卡确认。")
            self._click_card(column, False, f"确认投资环境第 {column + 1} 张")
            self._sleep(0.72)
            after2 = self._read()
            if self._is_env_screen(after2):
                confirm = find_button(after2, ["确认", "确定"], 0.78, y0=0.70)
                if confirm is not None:
                    self._click_item(after2, confirm, "确认投资环境")
                else:
                    self._click_point(*ENV_CONFIRM_POINT, "确认投资环境（兜底）")
                self._sleep(0.62)
        elif self._is_board(after):
            self._log("选择投资环境后已直接进入对局。")
        else:
            self._log("投资环境选择后未识别到预期页面，继续由主循环判断。")
        return False

    def _process_strategy(self, screen: Screen) -> bool:
        self._save_ocr("strategy", screen)
        if self.target_type in (TARGET_STRATEGY, TARGET_ANY):
            hit = find_target(screen, self.target, TARGET_SCORE)
            if hit is not None:
                return self._target_found(screen, hit, is_strategy=True)
            self._log("投资策略：未发现目标，检查刷新。")
            if not self._refreshed_strategy:
                infos = find_strategy_refreshes(screen)
                available = [
                    info for info in infos
                    if info.count is None or info.count > 0
                ]
                if available:
                    self._status("刷新投资策略一次（整排已刷新的卡）...")
                    self._log("刷新次数：" + "，".join(
                        f"第{card_column(info, screen) + 1}张={info.count if info.count is not None else '?'}"
                        for info in available
                    ))
                    # 每张卡的点位对应游戏里的刷新图标。点击次数不超过一次/卡，
                    # 等同于“刷新一次”整排三选一，但不会消耗已经为 0 的卡。
                    for info in available:
                        column = card_column(info, screen)
                        if info.count is None or info.count > 0:
                            x, y = STRATEGY_REFRESH_POINTS[column]
                            self._click_point(x, y, f"刷新投资策略第 {column + 1} 张")
                            self._sleep(0.08)
                    self._refreshed_strategy = True
                    self._sleep(0.60)
                    screen2 = self._read("strategy_after_refresh")
                    self._save_ocr("strategy_after_refresh", screen2)
                    hit2 = find_target(screen2, self.target, TARGET_SCORE)
                    if hit2 is not None:
                        return self._target_found(screen2, hit2, is_strategy=True)
                    screen = screen2
                    self._log("刷新后仍未发现目标。")
                else:
                    self._refreshed_strategy = True
                    self._log("当前没有可用的策略刷新次数，直接选择。")
        else:
            self._log("目标类型不是投资策略，跳过策略目标判断。")

        blocked = find_avoid_columns(screen, STRATEGY_AVOID, AVOID_SCORE)
        column = self._choose_safe_column(blocked)
        self._log(f"投资策略：选择安全列 {column + 1}（避开列：{sorted(blocked)}）。")
        self._click_card(column, True, f"选择投资策略第 {column + 1} 张")
        self._sleep(0.55)

        after = self._read()
        self._last_ocr = after.raw_text
        if self._is_board(after):
            self._log("选择投资策略后已进入对局。")
            return False
        if self._is_strategy_screen(after):
            confirm = find_button(after, ["确认", "确定"], 0.78, y0=0.70)
            if confirm is not None:
                self._click_item(after, confirm, "确认投资策略")
            else:
                self._click_point(*STRATEGY_CONFIRM_POINT, "确认投资策略（兜底）")
            self._sleep(0.62)
        else:
            self._log("选择投资策略后未识别到预期页面，继续由主循环判断。")
        return False

    @staticmethod
    def _title_signature(screen: Screen) -> tuple[str, ...]:
        """用于判断“还是不是同一页三选一”，避免把选中高亮后的同一页当成新页面。"""
        headers = {"投资环境", "选择投资环境", "请选择投资策略", "选择投资策略", "投资策略"}
        texts = []
        for item in screen.items:
            ratio = item.cy / max(1.0, float(screen.height))
            if not (0.08 <= ratio <= CARD_TITLE_Y_MAX):
                continue
            nt = normalize(item.text)
            if nt and nt not in headers:
                texts.append(nt)
        return tuple(sorted(texts))

    def _choose_safe_column(self, blocked: set[int]) -> int:
        candidates = [column for column in (0, 1, 2) if column not in blocked]
        if not candidates:
            candidates = [0, 1, 2]
        # 中间略高概率，但不再总是中间，避免长期行为固定。
        weights = {0: 0.28, 1: 0.44, 2: 0.28}
        return random.choices(candidates, weights=[weights[column] for column in candidates])[0]

    # --------------------------------------------------------------- 命中目标
    def _target_found(self, screen: Screen, hit: TargetHit, is_strategy: bool) -> bool:
        self.result = hit.target
        self._save_ocr("target_found", screen)
        self._save_image(screen, "success_target", hit)
        self._log(
            f"★ 找到目标：{hit.target}（第 {hit.column + 1} 张卡，"
            f"匹配分 {hit.score:.2f}，识别文字“{hit.item.text}”）"
        )
        self._status(f"成功：{hit.target} 已出现，已停止")
        if self.auto_select:
            self._log("按设置自动点击目标卡（不点确认）。")
            self._click_card(hit.column, is_strategy, f"自动选中目标卡：{hit.target}")
            self._sleep(0.25)
            screen2 = self._read()
            self._save_image(screen2, "success_selected")
        self._beep()
        return True

    def _beep(self) -> None:
        try:
            import winsound

            for _ in range(3):
                winsound.Beep(1400, 180)
                time.sleep(0.12)
        except Exception:
            pass

    # -------------------------------------------------------------- 结算返回
    def _leave_and_settle(self) -> None:
        self._status("进入对局，等待棋盘...")
        deadline = time.time() + TIMEOUT_BOARD
        board: Optional[Screen] = None
        while time.time() < deadline:
            self._check_stop()
            screen = self._read()
            self._last_ocr = screen.raw_text
            if self._is_board(screen):
                board = screen
                break
            if self._is_env_screen(screen) or self._is_strategy_screen(screen):
                self._log("仍在三选一界面，等待进入棋盘。")
            self._sleep(0.30)
        if board is None:
            screen = self._read("error_board_timeout")
            self._save_image(screen, "error_board_timeout")
            raise AutomationError("进入对局后等待棋盘超时。")
        self._log("已进入棋盘，立即退出并结算。")
        self._sleep(0.40)

        self._status("打开退出菜单...")
        self._click_point(*EXIT_MENU_POINT, "左上角退出菜单")
        self._sleep(0.50)

        self._status("等待放弃并结算...")
        deadline = time.time() + TIMEOUT_SETTLEMENT_DIALOG
        clicked = False
        last_probe = 0.0
        attempts = 0
        while time.time() < deadline:
            self._check_stop()
            screen = self._read()
            self._last_ocr = screen.raw_text
            hit = find_button(
                screen,
                ["放弃并结算", "结束并结算", "放弃", "结算"],
                0.76,
                y0=0.35,
                y1=0.96,
            )
            if hit is not None:
                self._click_item(screen, hit, f"结算按钮：{hit.alias}")
                clicked = True
                self._log(f"已点击“{hit.alias}”。")
                self._sleep(0.62)
                # 某些确认框需要再点一次确认，但只在识别到明确文字时点击。
                confirm_screen = self._read()
                confirm = find_button(
                    confirm_screen,
                    ["确认放弃", "确认并结算", "确认", "确定"],
                    0.80,
                    y0=0.35,
                )
                if confirm is not None:
                    self._click_item(confirm_screen, confirm, "确认放弃并结算")
                    self._sleep(0.62)
                break
            now = time.time()
            if now - last_probe > random.uniform(0.70, 1.35):
                # 退出菜单可能还在动画中，或 OCR 一时没有读到；交替探测退出/结算区域。
                attempts += 1
                if attempts % 2 == 1:
                    self._click_point(*EXIT_MENU_POINT, "再次点击退出菜单")
                else:
                    self._click_point(*SETTLEMENT_FALLBACK_POINT, "放弃并结算区域兜底")
                last_probe = now

        if not clicked:
            screen = self._read("error_settlement_timeout")
            self._save_image(screen, "error_settlement_timeout")
            raise AutomationError("没有识别到“放弃并结算”按钮。")

    def _return_home(self) -> None:
        self._status("处理结算页面，返回货币战争首页...")
        deadline = time.time() + TIMEOUT_RETURN_HOME
        last_log = 0.0
        last_bottom_click = 0.0
        while time.time() < deadline:
            self._check_stop()
            screen = self._read()
            self._last_ocr = screen.raw_text
            if self._is_home(screen):
                self._log("已确认回到货币战争首页。")
                return
            # 首页存在未完成进度时，先结束旧进度，不能点“继续进度”。
            end_hit = find_button(screen, ["结束并结算", "结束并退出", "结束进度"], 0.78)
            if end_hit is not None:
                self._click_item(screen, end_hit, "结束旧的未完成进度")
                self._sleep(0.65)
                confirm = find_button(self._read(), ["确认", "确定"], 0.80, y0=0.35)
                if confirm is not None:
                    self._click_item(screen, confirm, "确认结束旧进度")
                self._sleep(0.65)
                continue
            # 结算流程中的返回按钮。
            back_hit = find_button(screen, ["返回货币战争", "返回"], 0.78)
            if back_hit is not None and "返回备战界面" not in normalize(back_hit.item.text):
                self._click_item(screen, back_hit, "返回货币战争")
                self._sleep(0.65)
                continue
            # 结算结果页的“下一步 / 下一页 / 继续 / 确认”。
            next_hit = find_button(
                screen,
                ["下一步", "下一页", "继续", "确认", "确定", "完成"],
                0.78,
                x0=0.20,
                y0=0.45,
                x1=0.80,
                y1=0.98,
            )
            if next_hit is not None:
                self._click_item(screen, next_hit, f"结算页：{next_hit.alias}")
                self._sleep(0.50)
                continue
            now = time.time()
            if now - last_bottom_click > random.uniform(0.55, 1.05):
                # 结算页底部安全位置兜底点击；间隔也随机化，避免固定频率连点。
                self._click_point(*BOTTOM_CENTER_POINT, "结算返回底部兜底", settle=0.02)
                last_bottom_click = now
            if now - last_log > 5:
                self._log("等待返回首页... OCR：" + " | ".join(item.text for item in screen.items[:12]))
                last_log = now
            self._sleep(0.22)

        screen = self._read("error_return_timeout")
        self._save_image(screen, "error_return_timeout")
        raise AutomationError("结算后等待返回货币战争首页超时。")


def diagnose_current(target: str, target_type: str) -> tuple[str, str]:
    """只截屏/OCR 当前画面，不点击鼠标。返回 (保存路径, 可读诊断文本)。"""
    out_dir = DIAGNOSE_LOG_DIR
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        warm_up()
        game = find_game_window()
        game.activate()
        time.sleep(0.3)
        screen = recognize(game.capture())
        (out_dir / "screen.png").write_bytes(_image_png_bytes(screen))
        (out_dir / "ocr.txt").write_text(screen.raw_text, encoding="utf-8")
        lines = [f"窗口：{game.title}  客户区：{game.rect.width}x{game.rect.height}", "OCR 原文："]
        lines.extend(item.text for item in screen.items)
        if target_type in (TARGET_ENVIRONMENT, TARGET_ANY):
            hit = find_target(screen, target, TARGET_SCORE)
            lines.append("投资环境目标：" + (f"命中 {hit.item.text}（第{hit.column + 1}列）" if hit else "未命中"))
        if target_type in (TARGET_STRATEGY, TARGET_ANY):
            # 这里仅用同一标题区域给出提示；当前页面不一定是策略页。
            hit = find_target(screen, target, TARGET_SCORE)
            lines.append("投资策略目标：" + (f"命中 {hit.item.text}（第{hit.column + 1}列）" if hit else "未命中"))
        return str(out_dir / "screen.png"), "\n".join(lines)
    except Exception as exc:
        return "", f"诊断失败：{exc}"


def _image_png_bytes(screen: Screen) -> bytes:
    from io import BytesIO

    buf = BytesIO()
    screen.image.save(buf, format="PNG")
    return buf.getvalue()
