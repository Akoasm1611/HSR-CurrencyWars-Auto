# -*- coding: utf-8 -*-
"""Windows 窗口定位、截屏与真实鼠标输入（不依赖 pywin32）。"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import math
import os
import random
import time
from dataclasses import dataclass
from typing import Callable, Optional

from PIL import Image, ImageGrab

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# 让高 DPI 缩放下的客户区坐标、截屏和鼠标坐标保持一致。
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


class GameNotFoundError(RuntimeError):
    pass


def _window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _process_exe(hwnd: int) -> str:
    pid = wt.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(handle)
    return ""


def _enum_windows() -> list[int]:
    result: list[int] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def callback(hwnd, _lparam):
        try:
            if user32.IsWindowVisible(hwnd):
                result.append(int(hwnd))
        except Exception:
            pass
        return True

    user32.EnumWindows(callback, 0)
    return result


def find_game_window() -> "GameWindow":
    candidates: list[tuple[int, str, str]] = []
    for hwnd in _enum_windows():
        title = _window_title(hwnd)
        if not title:
            continue
        exe = _process_exe(hwnd)
        if exe == "starrail.exe" or "starrail" in exe:
            candidates.append((hwnd, title, exe))
        elif (
            "崩坏" in title
            and ("星穹铁道" in title or "star rail" in title.lower())
            and exe not in {"python.exe", "pythonw.exe"}
        ):
            candidates.append((hwnd, title, exe))
    if not candidates:
        raise GameNotFoundError(
            "没有找到《崩坏：星穹铁道》窗口。请先启动游戏并进入“货币战争”界面。"
        )
    # 进程名最准确的优先，其次窗口标题尽量完整。
    def rank(item):
        _hwnd, title, exe = item
        return (
            0 if exe == "starrail.exe" else 1,
            0 if "星穹铁道" in title else 1,
            -len(title),
        )

    candidates.sort(key=rank)
    return GameWindow(candidates[0][0])


@dataclass
class ClientRect:
    left: int = 0
    top: int = 0
    width: int = 1
    height: int = 1

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _bezier_point(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    t: float,
) -> tuple[float, float]:
    u = 1.0 - t
    x = (u ** 3) * p0[0] + 3 * (u ** 2) * t * p1[0] + 3 * u * (t ** 2) * p2[0] + (t ** 3) * p3[0]
    y = (u ** 3) * p0[1] + 3 * (u ** 2) * t * p1[1] + 3 * u * (t ** 2) * p2[1] + (t ** 3) * p3[1]
    return x, y


class GameWindow:
    def __init__(self, hwnd: int):
        self.hwnd = int(hwnd)
        self.rect = ClientRect()
        self.refresh_rect()

    @property
    def title(self) -> str:
        return _window_title(self.hwnd)

    def is_valid(self) -> bool:
        return bool(self.hwnd and user32.IsWindow(self.hwnd))

    def refresh_rect(self) -> ClientRect:
        if not self.is_valid():
            raise GameNotFoundError("游戏窗口已关闭。")
        if user32.IsIconic(self.hwnd):
            # 最小化时客户区不可用，先恢复但不抢焦点。
            user32.ShowWindow(self.hwnd, 9)  # SW_RESTORE
        rect = wt.RECT()
        if not user32.GetClientRect(self.hwnd, ctypes.byref(rect)):
            raise GameNotFoundError("无法读取游戏客户区。")
        point = wt.POINT(0, 0)
        user32.ClientToScreen(self.hwnd, ctypes.byref(point))
        self.rect = ClientRect(
            int(point.x),
            int(point.y),
            max(1, int(rect.right - rect.left)),
            max(1, int(rect.bottom - rect.top)),
        )
        return self.rect

    def activate(self) -> None:
        if not self.is_valid():
            raise GameNotFoundError("游戏窗口已关闭。")
        if user32.IsIconic(self.hwnd):
            user32.ShowWindow(self.hwnd, 9)
        else:
            user32.ShowWindow(self.hwnd, 5)  # SW_SHOW
        foreground = user32.GetForegroundWindow()
        if foreground == self.hwnd:
            return
        current_thread = kernel32.GetCurrentThreadId()
        fg_thread = user32.GetWindowThreadProcessId(foreground, None)
        attached = False
        try:
            if fg_thread and fg_thread != current_thread:
                attached = bool(user32.AttachThreadInput(current_thread, fg_thread, True))
            user32.BringWindowToTop(self.hwnd)
            user32.SetForegroundWindow(self.hwnd)
            user32.SetFocus(self.hwnd)
        except Exception:
            pass
        finally:
            if attached:
                try:
                    user32.AttachThreadInput(current_thread, fg_thread, False)
                except Exception:
                    pass

    def capture(self) -> Image.Image:
        rect = self.refresh_rect()
        # all_screens 允许游戏位于任意显示器。
        img = ImageGrab.grab(
            bbox=(rect.left, rect.top, rect.right, rect.bottom),
            all_screens=True,
        )
        if img.size != (rect.width, rect.height):
            img = img.resize((rect.width, rect.height), Image.Resampling.BICUBIC)
        return img.convert("RGB")

    def relative_to_screen(self, rx: float, ry: float) -> tuple[int, int]:
        rect = self.refresh_rect()
        x = rect.left + int(round(rect.width * float(rx)))
        y = rect.top + int(round(rect.height * float(ry)))
        return x, y

    def _human_move(self, tx: int, ty: int, stop_check: Optional[Callable[[], None]] = None) -> None:
        """用带随机弯曲的贝塞尔轨迹移动真实鼠标，而不是直接瞬移。"""
        sx, sy = self.cursor_position()
        dx, dy = tx - sx, ty - sy
        distance = math.hypot(dx, dy)
        if distance < 4.0:
            user32.SetCursorPos(int(tx), int(ty))
            return

        # 距离越远，移动时间越长；再用随机系数打散固定节奏。
        # v3.0 轻快拟人：保留曲线、过冲和随机性，只压缩移动耗时和停顿。
        base_duration = 0.07 + min(0.30, distance / 2700.0)
        duration = max(0.09, min(0.56, base_duration * random.uniform(0.85, 1.35)))
        steps = int(max(9, min(62, distance / 7.5))) + random.randint(0, 4)
        ux, uy = dx / distance, dy / distance
        nx, ny = -uy, ux

        # 控制点：横向弯曲 + 偶尔略微冲过目标再回正。
        curve = random.uniform(-0.16, 0.16) * distance
        overshoot = random.uniform(0.0, 0.09) * distance if distance > 100 else 0.0
        p0 = (float(sx), float(sy))
        p1 = (sx + dx * 0.32 + nx * curve, sy + dy * 0.32 + ny * curve)
        p2 = (
            tx + ux * overshoot + nx * curve * 0.55,
            ty + uy * overshoot + ny * curve * 0.55,
        )
        p3 = (float(tx), float(ty))

        pause_step = None
        if steps > 12 and random.random() < 0.26:
            pause_step = random.randint(int(steps * 0.3), int(steps * 0.75))

        for index in range(1, steps + 1):
            if stop_check is not None:
                stop_check()
            t = index / steps
            eased = _ease_in_out(t)
            x, y = _bezier_point(p0, p1, p2, p3, eased)
            user32.SetCursorPos(int(round(x)), int(round(y)))
            if pause_step is not None and index == pause_step:
                time.sleep(random.uniform(0.018, 0.06))
            time.sleep(max(0.003, duration / steps * random.uniform(0.65, 1.35)))

        user32.SetCursorPos(int(tx), int(ty))

    def _human_click(
        self,
        x: int,
        y: int,
        settle: float = 0.08,
        stop_check: Optional[Callable[[], None]] = None,
    ) -> None:
        if stop_check is not None:
            stop_check()
        self.activate()
        # 移动到目标前的犹豫/准备时间（保留抖动，整体更轻快）。
        time.sleep(random.uniform(0.02, 0.08))
        self._human_move(x, y, stop_check)
        # 到位后的微停顿，并偶尔多停一下，模拟观察按钮/确认位置。
        time.sleep(random.uniform(0.02, 0.075))
        if random.random() < 0.055:
            time.sleep(random.uniform(0.05, 0.13))

        hold = random.uniform(0.04, 0.085)
        if random.random() < 0.06:
            hold = random.uniform(0.09, 0.15)
        user32.mouse_event(0x0002, 0, 0, 0, 0)  # left down
        time.sleep(hold)
        user32.mouse_event(0x0004, 0, 0, 0, 0)  # left up
        if stop_check is not None:
            stop_check()

        post = max(0.04, min(0.26, settle + random.uniform(0.015, 0.08)))
        if random.random() < 0.05:
            post += random.uniform(0.08, 0.22)
        time.sleep(post)

    def click_relative(
        self,
        rx: float,
        ry: float,
        settle: float = 0.08,
        stop_check: Optional[Callable[[], None]] = None,
    ) -> tuple[int, int]:
        x, y = self.relative_to_screen(rx, ry)
        self._human_click(x, y, settle=settle, stop_check=stop_check)
        return x, y

    def click_pixel(
        self,
        x: int,
        y: int,
        settle: float = 0.08,
        stop_check: Optional[Callable[[], None]] = None,
    ) -> None:
        self._human_click(int(x), int(y), settle=settle, stop_check=stop_check)

    def press_escape(self) -> None:
        self.activate()
        user32.keybd_event(0x1B, 0, 0, 0)
        time.sleep(0.05)
        user32.keybd_event(0x1B, 0, 0x0002, 0)

    def cursor_position(self) -> tuple[int, int]:
        point = wt.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        return int(point.x), int(point.y)


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def f8_down() -> bool:
    return bool(user32.GetAsyncKeyState(0x77) & 0x8000)


def f8_pressed_event() -> bool:
    """High bit = currently held; low bit = pressed since the previous poll.

    Polling both catches short F8 taps that would be missed by high-bit-only edge detection.
    """
    try:
        return bool(user32.GetAsyncKeyState(0x77) & 0x8001)
    except Exception:
        return False


def shift_down() -> bool:
    return bool(user32.GetAsyncKeyState(0x10) & 0x8000)
