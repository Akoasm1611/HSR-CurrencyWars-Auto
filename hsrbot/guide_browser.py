# -*- coding: utf-8 -*-
"""Map-running guide browser controller (pywebview/WebView2 child process).

The browser itself runs in a child process using Edge WebView2 through pywebview.
The Qt UI process keeps the native window on top / opacity / borderless / click-through
and owns global hotkeys; video commands are passed to the child via a tiny JSON file.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QWidget

from .config import BASE_DIR
from . import __file__ as _pkg_file

WINDOW_TITLE = "跑图攻略浏览器"


def _win32_user32():
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.SetWindowPos.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    u.SetWindowPos.restype = wintypes.BOOL
    u.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, ctypes.c_ubyte, wintypes.DWORD]
    u.SetLayeredWindowAttributes.restype = wintypes.BOOL
    return u


def _dwm_set(hwnd, attr, value):
    try:
        from ctypes import wintypes
        d = ctypes.WinDLL("dwmapi")
        d.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        d.DwmSetWindowAttribute.restype = ctypes.c_long
        v = ctypes.c_uint(int(value))
        return d.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        return -1



def normalize_url(text: str) -> str:
    url = (text or "").strip()
    if not url:
        raise ValueError("请输入攻略视频或网页地址")
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):", url)
    if m and m.group(1).lower() not in ("http", "https"):
        raise ValueError("只支持 http 或 https 地址")
    if "://" not in url:
        url = "https://" + url
    scheme = url.split("://", 1)[0].lower()
    if scheme not in ("http", "https"):
        raise ValueError("只支持 http 或 https 地址")
    return url


def _vk_for(text: str) -> int:
    s = (text or "").strip()
    if not s:
        raise ValueError("快捷键不能为空")
    if len(s) > 1:
        names = {"space": 0x20, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
                 "enter": 0x0D, "tab": 0x09, "backspace": 0x08, "esc": 0x1B}
        if s.lower() in names:
            return names[s.lower()]
        raise ValueError(f"快捷键只支持单个字符或方向/空格键名: {s}")
    ch = s.upper()
    if "A" <= ch <= "Z" or "0" <= ch <= "9":
        return ord(ch)
    specials = {"=": 0xBB, "+": 0xBB, "-": 0xBD, "_": 0xBD, ",": 0xBC, ".": 0xBE, "/": 0xBF, ";": 0xBA,
                "[": 0xDB, "]": 0xDD, "\\": 0xDC, "'": 0xDE, "`": 0xC0, " ": 0x20}
    if ch in specials:
        return specials[ch]
    raise ValueError(f"暂不支持该快捷键: {s}")


def _enum_visible_windows():
    if sys.platform != "win32":
        return []
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    out = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, lparam):
        try:
            if user32.IsWindowVisible(hwnd):
                title = ctypes.create_unicode_buffer(512)
                user32.GetWindowTextW(hwnd, title, 512)
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                out.append((int(hwnd), int(pid.value), title.value))
        except Exception:
            pass
        return True
    user32.EnumWindows(EnumProc(cb), 0)
    return out


class _HotkeyWindow(QWidget):
    """Hidden Qt window owning global RegisterHotKey ids (same process as the UI)."""

    def __init__(self, controller):
        super().__init__()
        self._controller = controller
        self._ids = []
        self.hide()

    def nativeEvent(self, event_type, message):
        try:
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0312:  # WM_HOTKEY
                hid = int(msg.wParam)
                if hid == 1:
                    self._controller.seek(+5)
                elif hid == 2:
                    self._controller.seek(-5)
                elif hid == 3:
                    self._controller.toggle_play()
                return True, 0
        except Exception:
            pass
        return super().nativeEvent(event_type, message)


class GuideBrowserController(QObject):
    errorChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc = None
        self._hwnd = None
        self._style_orig = None
        self._exstyle_orig = None
        self._settings = {}
        self._hotkeys = _HotkeyWindow(self)
        self._hotkey_vks = []
        self._cmd_file = None
        self._seq = 0
        self._wait_timer = QTimer(self)
        self._wait_timer.setInterval(120)
        self._wait_timer.timeout.connect(self._wait_for_window)
        self._wait_left = 0
        self._fallback = False
        self._url = ""

    def _spawn(self, url):
        cmd_file = BASE_DIR / f"guide_cmd_{os.getpid()}_{int(time.time() * 1000)}.json"
        self._cmd_file = cmd_file
        env = os.environ.copy()
        env["HSR_GUIDE_CHILD"] = "1"
        env["HSR_GUIDE_CMD_FILE"] = str(cmd_file)
        env["HSR_GUIDE_WINDOW_SETTINGS"] = json.dumps(self._settings or {}, ensure_ascii=False)
        size_file = BASE_DIR / "guide_window_size.json"
        try:
            if size_file.is_file():
                env["HSR_GUIDE_WINDOW_SIZE"] = size_file.read_text(encoding="utf-8-sig")
                env["HSR_GUIDE_SIZE_FILE"] = str(size_file)
            else:
                env["HSR_GUIDE_SIZE_FILE"] = str(size_file)
        except Exception:
            env["HSR_GUIDE_SIZE_FILE"] = str(size_file)
        addons = Path(r"D:\DS\addons")
        if addons.is_dir():
            env["PYTHONPATH"] = str(addons) + os.pathsep + env.get("PYTHONPATH", "")
        root = Path(_pkg_file).resolve().parent.parent
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--guide-browser-child", url]
        else:
            cmd = [sys.executable, str(root / "run.py"), "--guide-browser-child", url]
        flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW for the python console source mode
        self._proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)

    def open(self, url, settings=None):
        settings = dict(settings or {})
        self._settings = settings
        self._url = str(url)
        self._fallback = False
        try:
            self._stop_child()
            self._spawn(url)
            self._wait_left = 130  # ~15.6s
            self._wait_timer.start()
            return True
        except Exception as exc:
            self.errorChanged.emit(str(exc))
            return False

    def _stop_child(self):
        self._wait_timer.stop()
        try:
            if self._proc is not None and self._proc.poll() is None:
                self._proc.terminate()
        except Exception:
            pass
        self._proc = None
        self._hwnd = None
        self._style_orig = None
        self._exstyle_orig = None
        try:
            if self._cmd_file and Path(self._cmd_file).exists():
                Path(self._cmd_file).unlink()
        except Exception:
            pass

    def _wait_for_window(self):
        self._wait_left -= 1
        hwnd = None
        for h, pid, title in _enum_visible_windows():
            if title.startswith(WINDOW_TITLE):
                hwnd = h
                break
        if hwnd is None:
            if self._proc is not None and self._proc.poll() is not None:
                self._wait_timer.stop()
                self.errorChanged.emit("攻略浏览器窗口启动失败，请检查 WebView2 Runtime 是否已安装")
            elif self._wait_left <= 0:
                self._wait_timer.stop()
                self.errorChanged.emit("等待攻略浏览器窗口超时")
            return
        self._wait_timer.stop()
        self._hwnd = hwnd
        if sys.platform == "win32":
            user32 = _win32_user32()
            self._style_orig = user32.GetWindowLongPtrW(hwnd, -16)
            self._exstyle_orig = user32.GetWindowLongPtrW(hwnd, -20)
        self._apply_settings(self._settings)
        self._register_hotkeys(self._settings)

    def update(self, settings):
        self._settings = dict(settings or {})
        # All window options are applied live to the existing native window; never recreate/close it.
        self._apply_settings(self._settings)
        if self._hwnd:
            self._register_hotkeys(self._settings)

    def _apply_settings(self, settings):
        hwnd = self._hwnd
        if not hwnd or sys.platform != "win32":
            return
        try:
            u = _win32_user32()
            style = self._style_orig if self._style_orig is not None else u.GetWindowLongPtrW(hwnd, -16)
            ex = self._exstyle_orig if self._exstyle_orig is not None else u.GetWindowLongPtrW(hwnd, -20)
            WS_CAPTION = 0x00C00000; WS_THICKFRAME = 0x00040000; WS_POPUP = 0x80000000
            if settings.get("frameless"):
                new_style = (style & ~(WS_CAPTION | WS_THICKFRAME)) | WS_POPUP
            else:
                new_style = self._style_orig if self._style_orig is not None else style
            u.SetWindowLongPtrW(hwnd, -16, new_style)
            WS_EX_LAYERED = 0x00080000; WS_EX_TRANSPARENT = 0x00000020
            new_ex = self._exstyle_orig if self._exstyle_orig is not None else ex
            if settings.get("mouse_through"):
                new_ex |= WS_EX_TRANSPARENT | WS_EX_LAYERED
            else:
                new_ex &= ~WS_EX_TRANSPARENT
            opacity = 1.0 if not settings.get("transparent") else max(0.25, min(1.0, float(settings.get("opacity", 100)) / 100.0))
            if settings.get("transparent") or opacity < 1.0 or settings.get("mouse_through"):
                new_ex |= WS_EX_LAYERED
            else:
                new_ex &= ~WS_EX_LAYERED
            u.SetWindowLongPtrW(hwnd, -20, new_ex)
            if opacity < 1.0 or settings.get("mouse_through"):
                u.SetLayeredWindowAttributes(hwnd, 0, int(255 * opacity), 2)
            # DWM non-client rendering off removes the residual white frame/shadow of a frameless WebView2 window.
            if settings.get("frameless"):
                _dwm_set(hwnd, 2, 1)   # DWMWA_NCRENDERING_POLICY = DWMNCRP_DISABLED
                _dwm_set(hwnd, 33, 1)  # DWMWA_WINDOW_CORNER_PREFERENCE = DONOTROUND
            else:
                _dwm_set(hwnd, 2, 0)
                _dwm_set(hwnd, 33, 2)
            SWP_NOSIZE = 0x0001; SWP_NOMOVE = 0x0002; SWP_NOACTIVATE = 0x0010; SWP_FRAMECHANGED = 0x0020
            flags = SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_FRAMECHANGED
            hwnd_after = ctypes.c_void_p(0xFFFFFFFFFFFFFFFF) if settings.get("always_on_top") else ctypes.c_void_p(0xFFFFFFFFFFFFFFFE)
            u.SetWindowPos(hwnd, hwnd_after, 0, 0, 0, 0, flags)
        except Exception as exc:
            self.errorChanged.emit(f"应用窗口设置失败: {exc}")

    def _register_hotkeys(self, settings):
        self._unregister_hotkeys()
        if sys.platform != "win32":
            return
        try:
            user32 = ctypes.windll.user32
            hwnd = int(self._hotkeys.winId())
            vks = [_vk_for(settings.get("hotkey_forward", "=")), _vk_for(settings.get("hotkey_back", "-")), _vk_for(settings.get("hotkey_play", "0"))]
            self._hotkey_vks = []
            for i, vk in enumerate(vks, 1):
                if user32.RegisterHotKey(hwnd, i, 0, vk):
                    self._hotkey_vks.append(i)
            self._hotkeys._ids = list(self._hotkey_vks)
        except Exception as exc:
            self.errorChanged.emit(f"快捷键注册失败: {exc}")

    def _unregister_hotkeys(self):
        if sys.platform == "win32":
            try:
                user32 = ctypes.windll.user32
                for i in list(self._hotkey_vks or []):
                    user32.UnregisterHotKey(int(self._hotkeys.winId()), i)
            except Exception:
                pass
        self._hotkey_vks = []

    def _send_command(self, action, **extra):
        if not self._cmd_file:
            return
        try:
            self._seq += 1
            data = {"seq": self._seq, "action": action, **extra}
            Path(self._cmd_file).write_text(json.dumps(data), encoding="utf-8")
        except Exception:
            pass

    def seek(self, seconds):
        self._send_command("seek", delta=5 if seconds > 0 else -5)

    def toggle_play(self):
        self._send_command("toggle")

    def close(self):
        self._unregister_hotkeys()
        self._stop_child()
