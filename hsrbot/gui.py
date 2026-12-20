# -*- coding: utf-8 -*-
"""v3 界面：CustomTkinter 圆角卡片、分层面板、芯片式词缀与动画开关。"""
from __future__ import annotations

import ctypes
import json
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
from functools import lru_cache
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox

from .config import (
    AFFIXES,
    APP_NAME,
    APP_VERSION,
    BACKGROUND_DIR,
    ENVIRONMENTS,
    LOG_DIR,
    RESOURCE_DIR,
    SETTINGS_FILE,
    TARGET_ENVIRONMENT,
    VENDOR_DIR,
)

if VENDOR_DIR.is_dir() and str(VENDOR_DIR) not in sys.path:
    sys.path.insert(0, str(VENDOR_DIR))

import customtkinter as ctk  # noqa: E402
import qrcode  # noqa: E402
from PIL import Image, ImageDraw, ImageTk  # noqa: E402

from .flow import BotRunner, diagnose_current  # noqa: E402
from .account import (  # noqa: E402
    AccountError,
    build_miyoushe_profile_payload,
    clear_cache,
    load_cache,
    parse_profile,
    save_cache,
)
from .miyoushe import (  # noqa: E402
    MiyousheError,
    QRLogin,
    clear_session,
    fetch_avatar_info,
    get_roles,
    load_session,
    save_session,
)

# ---------------------------------------------------------------------------
# 视觉系统
# ---------------------------------------------------------------------------
SIDEBAR_WIDTH = 204
HEADER_HEIGHT = 104
DEFAULT_ACCENT = "#66B0FF"
DARK_PALETTE = {
    "BG": "#050914", "BG_SOFT": "#081124", "SURFACE": "#0E1A30", "SURFACE_2": "#0B1528",
    "SURFACE_3": "#14233D", "FIELD": "#081326", "BORDER": "#1E3353", "BORDER_SOFT": "#152642",
    "TEXT": "#EEF4FF", "MUTED": "#91A5C8", "DIM": "#627898", "SIDEBAR_BG": "#070F1E",
    "CYAN": "#6DE6FF", "VIOLET": "#9B8CFF", "GOLD": "#F2C76B", "SUCCESS": "#65E0B4",
    "DANGER": "#FF7D92",
}
LIGHT_PALETTE = {
    "BG": "#EEF3FA", "BG_SOFT": "#E7EFF9", "SURFACE": "#FFFFFF", "SURFACE_2": "#F4F8FD",
    "SURFACE_3": "#E6EFFA", "FIELD": "#F8FBFF", "BORDER": "#C8D7EA", "BORDER_SOFT": "#DEE8F3",
    "TEXT": "#15243A", "MUTED": "#536A87", "DIM": "#7B8EA7", "SIDEBAR_BG": "#EAF1FB",
    "CYAN": "#1689A3", "VIOLET": "#705DD6", "GOLD": "#A66A12", "SUCCESS": "#1D8763",
    "DANGER": "#C2475F",
}

# 旧界面里还有一些写死的深色颜色值。浅色模式时统一映射到浅色配色，
# 避免为了两个主题重写全部控件；新的设置页只使用上面的语义色。
LIGHT_COLOR_MAP = {
    "#070F1E": "#EAF1FB", "#162842": "#DCE8F7", "#223B60": "#C8D9F1", "#CFDEF5": "#294368",
    "#1A3154": "#C2D4EC", "#2A426A": "#B7CBE6", "#3B5F97": "#93AED3", "#0C182C": "#F1F6FC",
    "#172A4A": "#C4D5EB", "#25416C": "#9DBAE0", "#1B3154": "#C0D1E6", "#1A2C4A": "#E1EBF7",
    "#0A1222": "#F4F8FE", "#566989": "#96A6BC", "#DCEBFF": "#1F3858", "#1B3760": "#D9E8FA",
    "#28518B": "#AFC7E8", "#172B49": "#DCE9F8", "#1B2B45": "#DCE6F4", "#182D4F": "#D7E6F7",
    "#274875": "#BDD3EC", "#D9E8FF": "#1F3858", "#17263E": "#D6E2F0", "#3D5276": "#BECFE3",
    "#263A58": "#C3D4E9", "#091220": "#CBD8E8", "#647696": "#8C9DB4", "#4B5E7E": "#9AA9BC",
    "#11213A": "#EDF4FD", "#D8E6FA": "#294368", "#1D3F6A": "#CFE2F9", "#F0F6FF": "#0E243D",
    "#C9D9F1": "#2D4563", "#E3EEFF": "#1D3554", "#E8F2FF": "#152E4C", "#C8D9F2": "#2E4667",
    "#C8D9F3": "#2E4667", "#C5D6ED": "#304A6B", "#A7C0E8": "#395579", "#89A0C3": "#506A8A",
    "#B9CCE8": "#365170", "#B6C7E3": "#5D7390", "#36577F": "#8AA3C2", "#5F7696": "#7B8FA8",
    "#6F8FBF": "#5C7CA4", "#789DD5": "#446C9F", "#7D93B8": "#667B97", "#7389A9": "#6C7F98",
    "#526A8C": "#6E819D", "#5E789D": "#6A7F9B", "#15243E": "#D4DFEF", "#2B1828": "#F7E6EB",
    "#3B2135": "#EACDD6", "#FFB4C0": "#A73C54", "#D4A6B1": "#9B4F60", "#A9C8FA": "#224C82",
    "#C4D2EB": "#31496B", "#F7FAFF": "#FFFFFF", "#13294A": "#D6E8FC", "#101F37": "#E1ECFA",
    "#13213A": "#13213A", "#FFFFFF": "#FFFFFF", "#7F98CA": "#9DB6DB", "#8EA8D7": "#ABC0DF",
    "#6F8FC7": "#8FACD3", "#6C86B9": "#93A8C4", "#28437A": "#B7CAE4", "#3A5AA4": "#B1C5E1",
    "#ADC2E8": "#334E70",
}
_CURRENT_THEME_MODE = "dark"
DEFAULT_FONT_SCALE = 1.3
MAX_FONT_SCALE = DEFAULT_FONT_SCALE * 2.0
_FONT_SCALE = DEFAULT_FONT_SCALE
_RUNTIME_PROTECTED_COLORS: set[str] = set()
BACKGROUND_IMAGE_NAME = ""
BACKGROUND_TRANSPARENCY = 75.0
ON_ACCENT = "#04101E"
ACCENT = DEFAULT_ACCENT
ACCENT_HOVER = "#86C3FF"
ACCENT_DEEP = "#2C5F9E"

MODE_ENV = "env"
MODE_AFFIX = "affix"
MODE_BOTH = "both"
MODE_LABELS = {
    MODE_ENV: "仅投资环境",
    MODE_AFFIX: "仅词缀",
    MODE_BOTH: "环境 + 词缀",
}
MODE_LABEL_TO_KEY = {label: key for key, label in MODE_LABELS.items()}
MODE_HINTS = {
    MODE_ENV: "命中目标投资环境即停止；没命中则刷新一次，选择后重开。",
    MODE_AFFIX: "命中任意选定词缀 → 重开；未命中任何选定词缀 → 停止。",
    MODE_BOTH: "目标环境出现且未命中词缀 → 停止；命中词缀 → 重开；开启“目标环境优先”后，目标出现即停止。",
}


def _mix_color(left: str, right: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    a = tuple(int(left[i:i + 2], 16) for i in (1, 3, 5))
    b = tuple(int(right[i:i + 2], 16) for i in (1, 3, 5))
    mixed = tuple(round(a[i] * (1 - t) + b[i] * t) for i in range(3))
    return "#" + "".join(f"{value:02x}" for value in mixed)


def _safe_hex(value: object, fallback: str = DEFAULT_ACCENT) -> str:
    text = str(value or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", text):
        return text.upper()
    return fallback


def _hex_luminance(color: str) -> float:
    try:
        r, g, b = (int(color[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    except Exception:
        return 0.5


def _theme_color(color: str) -> str:
    """把旧深色写死颜色在浅色模式下映射成浅色版本。"""
    if _CURRENT_THEME_MODE != "light" or not isinstance(color, str):
        return color
    key = color.upper()
    if key in _RUNTIME_PROTECTED_COLORS:
        return color
    return LIGHT_COLOR_MAP.get(key, color)


def _apply_runtime_theme(mode: str, accent: str, font_scale: float) -> None:
    """设置当前主题的配色、强调色、字体缩放；调用后重建 UI 生效。"""
    global _CURRENT_THEME_MODE, _FONT_SCALE, ACCENT, ACCENT_HOVER, ACCENT_DEEP, ON_ACCENT
    global _RUNTIME_PROTECTED_COLORS
    mode = "light" if str(mode).lower() == "light" else "dark"
    palette = LIGHT_PALETTE if mode == "light" else DARK_PALETTE
    for key, value in palette.items():
        globals()[key] = value
    base = _safe_hex(accent)
    # 浅色背景上的强调色略加深，保证文字/描边仍有对比度。
    ACCENT = _mix_color(base, "#000000", 0.18) if mode == "light" else base
    ACCENT_HOVER = _mix_color(ACCENT, "#FFFFFF", 0.16) if mode == "dark" else _mix_color(ACCENT, "#000000", 0.08)
    ACCENT_DEEP = _mix_color(ACCENT, "#000000", 0.22)
    ON_ACCENT = "#04101E" if _hex_luminance(ACCENT) > 0.52 else "#FFFFFF"
    _CURRENT_THEME_MODE = mode
    _FONT_SCALE = max(0.7, min(2.8, float(font_scale or 1.0)))
    protected = set(palette.values()) | {ACCENT, ACCENT_HOVER, ACCENT_DEEP, ON_ACCENT, "#FFFFFF", "#071021"}
    _RUNTIME_PROTECTED_COLORS = {c.upper() for c in protected}


def _cover_image(image: Image.Image, width: int, height: int) -> Image.Image:
    """把本地图片铺满矩形并居中裁切，不拉伸变形。"""
    width, height = max(1, int(width)), max(1, int(height))
    sw, sh = image.size
    if sw <= 0 or sh <= 0:
        return Image.new("RGB", (width, height), "#000000")
    scale = max(width / sw, height / sh)
    nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
    resized = image.resize((nw, nh), Image.Resampling.LANCZOS)
    left, top = (nw - width) // 2, (nh - height) // 2
    return resized.crop((left, top, left + width, top + height))


def _rounded_overlay(width: int, height: int, color: str, alpha: float = 0.32,
                     outline: str | None = None, outline_alpha: float = 0.55, radius: int = 12) -> Image.Image:
    """生成带透明通道的圆角高亮条/按钮底，叠在壁纸上时不会形成不透明色块。"""
    scale = 4
    width, height = max(1, int(width)), max(1, int(height))
    image = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    fill = (*rgb, max(0, min(255, int(round(alpha * 255)))))
    rect = (0, 0, width * scale - 1, height * scale - 1)
    if outline:
        orgb = tuple(int(outline[i:i + 2], 16) for i in (1, 3, 5))
        draw.rounded_rectangle(rect, radius=radius * scale, fill=fill,
                               outline=(*orgb, max(0, min(255, int(round(outline_alpha * 255))))), width=scale)
    else:
        draw.rounded_rectangle(rect, radius=radius * scale, fill=fill)
    return image.resize((width, height), Image.Resampling.LANCZOS)


@lru_cache(maxsize=64)
def _rounded_card_image(width: int, height: int, radius: int = 22,
                        fill: str = "#FFFFFF", border: str = "#D4E2F6") -> Image.Image:
    """只有圆角填充和一条圆润描边的卡片底图，四角透明。"""
    width, height = max(1, int(width)), max(1, int(height))
    scale = 2
    image = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    def rgb(value: str):
        value = _safe_hex(value)
        return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
    draw.rounded_rectangle(
        (scale, scale, width * scale - 1 - scale, height * scale - 1 - scale),
        radius=radius * scale, fill=(*rgb(fill), 255), outline=(*rgb(border), 255), width=scale,
    )
    return image.resize((width, height), Image.Resampling.LANCZOS)


@lru_cache(maxsize=32)
def _rounded_card_corners(radius: int, fill: str, border: str) -> tuple:
    """固定尺寸的四角圆角贴片（缓存）；卡片其余部分用原生 Canvas 直线拼接，最大化时不再重采样大图。"""
    side = radius + 1
    full = _rounded_card_image(side * 2, side * 2, radius, fill, border)
    w, h = full.size
    return (
        full.crop((0, 0, side, side)),
        full.crop((w - side, 0, w, side)),
        full.crop((0, h - side, side, h)),
        full.crop((w - side, h - side, w, h)),
    )


def _header_gradient_image(width: int, height: int, mode: str) -> Image.Image:
    width, height = max(1, int(width)), max(1, int(height))
    stops = (
        ((238, 244, 253), (217, 232, 252), (231, 228, 253))
        if mode == "light"
        else ((4, 8, 21), (13, 29, 60), (28, 23, 67))
    )
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    for x in range(width):
        t = x / max(1, width - 1)
        segment = 0 if t < 0.58 else 1
        local = t / 0.58 if segment == 0 else (t - 0.58) / 0.42
        left, right = stops[segment], stops[segment + 1]
        color = tuple(round(left[i] * (1 - local) + right[i] * local) for i in range(3))
        for y in range(height):
            pixels[x, y] = color
    return image


# 兼容旧版 customtkinter：只改运行时的颜色解析/字体大小，不修改 vendor 源码。
from customtkinter.windows.widgets.appearance_mode.appearance_mode_base_class import (  # noqa: E402
    CTkAppearanceModeBaseClass,
)

_ORIGINAL_APPLY_APPEARANCE_MODE = CTkAppearanceModeBaseClass._apply_appearance_mode


def _patched_apply_appearance_mode(self, color):
    result = _ORIGINAL_APPLY_APPEARANCE_MODE(self, color)
    if _CURRENT_THEME_MODE == "light" and isinstance(result, str):
        key = result.upper()
        if key in LIGHT_COLOR_MAP and key not in _RUNTIME_PROTECTED_COLORS:
            return LIGHT_COLOR_MAP[key]
    return result


CTkAppearanceModeBaseClass._apply_appearance_mode = _patched_apply_appearance_mode

_ORIGINAL_CTK_FONT_INIT = ctk.CTkFont.__init__


def _patched_ctk_font_init(self, *args, **kwargs):
    if len(args) >= 2 and isinstance(args[1], (int, float)):
        args = list(args)
        args[1] = max(6, int(round(args[1] * _FONT_SCALE)))
    elif kwargs.get("size") is not None:
        kwargs["size"] = max(6, int(round(kwargs["size"] * _FONT_SCALE)))
    _ORIGINAL_CTK_FONT_INIT(self, *args, **kwargs)


ctk.CTkFont.__init__ = _patched_ctk_font_init
_apply_runtime_theme("light", DEFAULT_ACCENT, DEFAULT_FONT_SCALE)


class Switch(tk.Canvas):
    """自绘圆角开关：约 180ms 滑动，轨道颜色随进度渐变。"""

    def __init__(self, master, variable: tk.BooleanVar, bg: str = SURFACE):
        super().__init__(master, width=46, height=26, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.var = variable
        self._enabled = True
        self._pos = 1.0 if variable.get() else 0.0
        self._anim_job: str | None = None
        self._switch_photo = None
        self._trace = variable.trace_add("write", self._on_var)
        self.bind("<Button-1>", self._click)
        self._draw()

    def _draw(self) -> None:
        """用 4 倍超采样的 PIL 图像绘制，圆角/圆钮边缘经过抗锯齿，滑动更细腻。"""
        w, h, scale = 46, 26, 4
        track_off = _theme_color("#263A58") if self._enabled else _theme_color("#17263E")
        track_on = ACCENT if self._enabled else _theme_color("#3D5276")
        track = _mix_color(track_off, track_on, self._pos)
        knob = _theme_color("#F7FAFF") if self._enabled else _theme_color("#647696")
        def rgb(value: str):
            value = _safe_hex(value)
            return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
        image = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle(
            (scale, scale, (w - 1) * scale, (h - 1) * scale),
            radius=(h - 2) * scale / 2, fill=(*rgb(track), 255),
        )
        knob_x = 3 + (w - h) * self._pos
        # 柔和阴影 + 抗锯齿圆钮
        draw.ellipse(
            ((knob_x + 0.7) * scale, 4.1 * scale, (knob_x + h - 6 + 0.7) * scale, (h - 3 + 0.6) * scale),
            fill=(5, 14, 28, 70),
        )
        draw.ellipse(
            (knob_x * scale, 3 * scale, (knob_x + h - 6) * scale, (h - 3) * scale),
            fill=(*rgb(knob), 255),
        )
        image = image.resize((w, h), Image.Resampling.LANCZOS)
        self._switch_photo = ImageTk.PhotoImage(image)
        self.delete("all")
        self.create_image(0, 0, image=self._switch_photo, anchor="nw")

    def _on_var(self, *_args) -> None:
        self._animate_to(1.0 if self.var.get() else 0.0)

    def _animate_to(self, target: float) -> None:
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        if not self._enabled:
            self._pos = target
            self._draw()
            return
        start = self._pos
        if abs(start - target) < 0.001:
            self._pos = target
            self._draw()
            return
        steps = 12
        delay = 15

        def tick(index: int) -> None:
            t = min(1.0, index / steps)
            eased = t * t * (3 - 2 * t)
            self._pos = start + (target - start) * eased
            self._draw()
            if index < steps:
                self._anim_job = self.after(delay, tick, index + 1)
            else:
                self._pos = target
                self._anim_job = None
                self._draw()

        tick(0)

    def _click(self, _event=None) -> None:
        if not self._enabled:
            return
        self.var.set(not self.var.get())

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        if not enabled and self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        if not enabled:
            self._pos = 1.0 if self.var.get() else 0.0
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()

    def destroy(self) -> None:
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
        try:
            self.var.trace_remove("write", self._trace)
        except Exception:
            pass
        super().destroy()


class ToggleRow(ctk.CTkFrame):
    """带说明文字的动画开关行。"""

    def __init__(self, master, title: str, desc: str, variable: tk.BooleanVar):
        super().__init__(master, fg_color="transparent")
        self.var = variable
        self.columnconfigure(0, weight=1)
        text = ctk.CTkFrame(self, fg_color="transparent")
        text.grid(row=0, column=0, sticky="w")
        self.title_label = ctk.CTkLabel(
            text, text=title, font=ctk.CTkFont(family="Microsoft YaHei UI", size=11, weight="bold"), text_color=TEXT, anchor="w"
        )
        self.title_label.pack(anchor="w")
        self.desc_label = ctk.CTkLabel(
            text,
            text=desc,
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=9),
            text_color=MUTED,
            anchor="w",
            justify="left",
            wraplength=300,
        )
        self.desc_label.pack(anchor="w", pady=(1, 0))
        self.switch = Switch(self, variable, bg=SURFACE)
        self.switch.grid(row=0, column=1, sticky="e", padx=(10, 0))
        self._enabled = True

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self.switch.set_enabled(enabled)
        self.title_label.configure(text_color=TEXT if enabled else "#647696")
        self.desc_label.configure(text_color=MUTED if enabled else "#4B5E7E")


class NavItem(ctk.CTkFrame):
    """左侧工作台入口，带选中指示条。"""

    def __init__(self, master, title: str, subtitle: str, command):
        super().__init__(master, fg_color="transparent", corner_radius=14, cursor="hand2")
        self._command = command
        self._active = False
        self.grid_columnconfigure(1, weight=1)
        self.bar = ctk.CTkFrame(self, width=3, height=34, corner_radius=2, fg_color="transparent")
        self.bar.grid(row=0, column=0, rowspan=2, sticky="ns", padx=(0, 10), pady=2)
        self.title_label = ctk.CTkLabel(
            self, text=title, font=ctk.CTkFont(family="Microsoft YaHei UI", size=12, weight="bold"),
            text_color="#C4D2EB", anchor="w", cursor="hand2",
        )
        self.title_label.grid(row=0, column=1, sticky="w", pady=(0, 0))
        self.subtitle_label = ctk.CTkLabel(
            self, text=subtitle, font=ctk.CTkFont(family="Microsoft YaHei UI", size=8),
            text_color=DIM, anchor="w", cursor="hand2",
        )
        self.subtitle_label.grid(row=1, column=1, sticky="w", pady=(1, 0))
        for widget in (self, self.title_label, self.subtitle_label):
            widget.bind("<Button-1>", self._on_click)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        # 子控件可能拦截 Enter/Leave，合并一次即可。
        for widget in (self.title_label, self.subtitle_label):
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)

    def _on_click(self, _event=None) -> None:
        self._command()

    def _on_enter(self, _event=None) -> None:
        if not self._active:
            self.configure(fg_color="#101F37")

    def _on_leave(self, _event=None) -> None:
        if not self._active:
            self.configure(fg_color="transparent")

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.configure(fg_color="#13294A" if active else "transparent")
        self.bar.configure(fg_color=ACCENT if active else "transparent")
        self.title_label.configure(text_color=TEXT if active else "#C4D2EB")
        self.subtitle_label.configure(text_color="#A9C8FA" if active else DIM)


class RoundedCard(tk.Canvas):
    """圆角卡片：圆角外是透明的，露出与页面完全一致的壁纸采样，不再有方形补角。

    卡片本身是一个 Canvas：
    - 底层重绘与页面同一张全窗壁纸在该矩形上的裁剪；
    - 其上画只有圆角和圆润描边的卡片底图；
    - 内层 content 是一个内缩 8px 的普通 Frame，用来承载原有 CTk 控件。
    业务代码通过 `card.content` 放置内容，通过 `card.grid/pack` 放卡片。
    """

    def __init__(self, master, app, radius: int = 22):
        super().__init__(master, bg=BG, highlightthickness=0, bd=0, width=1, height=1)
        self.app = app
        self.radius = radius
        self._bg_photo = None
        self._card_photo = None
        self._sync_after = None
        self._refresh_job = None
        self._last_render_key = None
        self._corner_photos = []
        self.content = tk.Frame(self, bg=SURFACE, bd=0, highlightthickness=0)
        self.content.pack(fill="both", expand=True, padx=8, pady=8)
        self.bind("<Configure>", self._on_configure, add="+")
        self.content.bind("<Configure>", self._on_content_configure, add="+")

    def _on_configure(self, _event=None) -> None:
        if not self.winfo_exists():
            return
        if self._refresh_job is not None:
            try:
                self.after_cancel(self._refresh_job)
            except Exception:
                pass
        try:
            # 全屏/最大化的连续 Configure 合并到最后一帧，避免逐事件重算图片卡顿。
            self._refresh_job = self.after(22, self._scheduled_refresh)
        except Exception:
            self._refresh_job = None

    def _scheduled_refresh(self) -> None:
        self._refresh_job = None
        try:
            if self.winfo_exists() and self.winfo_ismapped():
                self.refresh()
        except Exception:
            pass

    def _on_content_configure(self, _event=None) -> None:
        if not self.winfo_exists() or self._sync_after is not None:
            return
        try:
            self._sync_after = self.after_idle(self.sync_requested_height)
        except Exception:
            self._sync_after = None

    def sync_requested_height(self) -> None:
        self._sync_after = None
        if not self.winfo_exists():
            return
        try:
            req_h = max(1, int(self.content.winfo_reqheight()) + 16)
            if int(float(self.cget("height"))) != req_h:
                self.configure(height=req_h)
        except Exception:
            pass

    def refresh(self) -> None:
        if not self.winfo_exists():
            return
        if self._refresh_job is not None:
            try:
                self.after_cancel(self._refresh_job)
            except Exception:
                pass
            self._refresh_job = None
        width, height = self.winfo_width(), self.winfo_height()
        if width <= 1 or height <= 1:
            self.delete("all")
            self._bg_photo = None
            self._card_photo = None
            self._last_render_key = None
            return
        ox = getattr(self.app, "sidebar_width_effective", SIDEBAR_WIDTH)
        oy = getattr(self.app, "header_height_effective", HEADER_HEIGHT)
        background = self.app._wallpaper_crop(ox + self.winfo_x(), oy + self.winfo_y(), width, height, BG)
        try:
            bg_token = id(self.app._background_pil) if self.app._background_active() else None
        except Exception:
            bg_token = None
        key = (
            width, height, self.winfo_x(), self.winfo_y(), ox, oy, self.radius,
            SURFACE, BORDER, BG, bg_token, round(float(self.app.background_transparency), 2),
            round(self.app._background_alpha(), 3),
        )
        if key == self._last_render_key and self._card_photo is not None:
            return
        try:
            self.configure(bg=BG)
            self.delete("all")
            self._bg_photo = None
            self._card_photo = None
            self._corner_photos = []
            if background is not None:
                self._bg_photo = ImageTk.PhotoImage(background)
                self.create_image(0, 0, image=self._bg_photo, anchor="nw")
            r = self.radius
            cs = r + 1
            if width < cs * 2 or height < cs * 2:
                fallback = _rounded_card_image(width, height, r, SURFACE, BORDER)
                self._card_photo = ImageTk.PhotoImage(fallback)
                self.create_image(0, 0, image=self._card_photo, anchor="nw")
            else:
                # 四角用缓存的小圆角贴片，其余用原生 Canvas 矩形/直线拼出，
                # 最大化时不再为每个卡片重采样 2 倍尺寸的整张大图。
                corners = _rounded_card_corners(r, SURFACE, BORDER)
                self._corner_photos = [ImageTk.PhotoImage(item) for item in corners]
                self.create_rectangle(r, 0, width - r, height, fill=SURFACE, outline="")
                self.create_rectangle(0, r, width, height - r, fill=SURFACE, outline="")
                self.create_rectangle(r, 0, width - r, 1, fill=BORDER, outline="")
                self.create_rectangle(r, height - 1, width - r, height, fill=BORDER, outline="")
                self.create_rectangle(0, r, 1, height - r, fill=BORDER, outline="")
                self.create_rectangle(width - 1, r, width, height - r, fill=BORDER, outline="")
                self.create_image(0, 0, image=self._corner_photos[0], anchor="nw")
                self.create_image(width - cs, 0, image=self._corner_photos[1], anchor="nw")
                self.create_image(0, height - cs, image=self._corner_photos[2], anchor="nw")
                self.create_image(width - cs, height - cs, image=self._corner_photos[3], anchor="nw")
                self._card_photo = True
            self._last_render_key = key
        except Exception:
            self._last_render_key = None


class App:
    def __init__(self, root: ctk.CTk):
        ctk.set_appearance_mode("dark")
        self.root = root
        self.root.title(f"{APP_NAME} v{APP_VERSION}")
        self.root.geometry("1340x860")
        self.root.minsize(1260, 800)
        self.root.configure(fg_color=BG)
        self.queue: queue.Queue = queue.Queue()
        self.runner: BotRunner | None = None
        self.worker: threading.Thread | None = None
        self.mode_var = tk.StringVar(value=MODE_ENV)
        self.mode_label_var = tk.StringVar(value=MODE_LABELS[MODE_ENV])
        self.target_var = tk.StringVar()
        self.affix_input_var = tk.StringVar()
        self.affix_count_var = tk.StringVar(value="0 条")
        self.auto_select_var = tk.BooleanVar(value=False)
        self.rest_var = tk.BooleanVar(value=False)
        self.override_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="待机 · 请先停在货币战争首页")
        self.selected_affixes: list[str] = []
        self._chip_buttons: dict[str, ctk.CTkButton] = {}
        self._icon_header: tk.PhotoImage | None = None
        self._icon_window: tk.PhotoImage | None = None
        self.active_page = "currency"
        self._nav_items: dict[str, NavItem] = {}
        self.account_uid = ""
        self.account_region = ""
        self.account_profile: dict | None = None
        self.account_selected = 0
        self.account_loading = False
        self.account_uid_var = tk.StringVar()
        self.account_status_var = tk.StringVar(value="未登录米游社")
        self.account_summary_var = tk.StringVar(value="未登录")
        self._account_buttons: list[ctk.CTkButton] = []
        self._account_char_buttons: list[ctk.CTkButton] = []
        self.miyoushe_session: dict | None = load_session()
        self.miyoushe_roles: list[dict] = []
        self.miyoushe_current_role: dict | None = None
        self.miyoushe_login_seq = 0
        self.miyoushe_op_seq = 0
        self._miyoushe_qr_window = None
        self._miyoushe_qr_stop = None
        self._miyoushe_login_active = False
        self._miyoushe_qr_image = None
        self._miyoushe_qr_status_var = None
        self._miyoushe_qr_thread = None
        # 界面个性化
        self.theme_mode = "light"
        self.accent_color = DEFAULT_ACCENT
        self.font_scale = DEFAULT_FONT_SCALE
        self.background_file = ""
        self.background_transparency = 75.0
        self.close_action = "exit"
        self.settings_window = None
        self._settings_background_source: str | None = None
        self._settings_remove_background = False
        self._settings_preview_image = None
        self._tray_icon = None
        self._background_pil = None
        self._window_alpha = 1.0
        self._fade_job = None
        self._page_transition_busy = False
        self._pending_page = None
        self._last_root_size = None
        self._settings_last_preview_job = None
        self._settings_save_job = None
        self._settings_font_apply_job = None
        self._settings_slider_vars: dict[str, tk.Variable] = {}
        self._load_settings()
        _apply_runtime_theme(self.theme_mode, self.accent_color, self.font_scale)
        ctk.set_appearance_mode(self.theme_mode)
        self.root.configure(fg_color=BG)
        self._init_fonts()
        self._build_ui()
        self._update_mode_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(90, self._apply_dark_titlebar)
        self.root.after(100, self._poll_queue)

    # ------------------------------------------------------------------ 资源
    def _init_fonts(self) -> None:
        def font(size: int, weight: str = "normal"):
            return ctk.CTkFont(family="Microsoft YaHei UI", size=size, weight=weight)

        self.font_eyebrow = ctk.CTkFont(family="Segoe UI", size=8, weight="bold")
        self.font_section = font(15, "bold")
        self.font_label = font(10)
        self.font_body = font(11)
        self.font_small = font(9)
        self.font_tiny = font(8)
        self.font_button = font(12, "bold")
        self.font_start = font(14, "bold")
        self.font_status = font(14, "bold")
        self.font_chip = font(9, "bold")
        self.font_mono = ctk.CTkFont(family="Consolas", size=10)
        self.font_account_name = font(22, "bold")
        self.font_stat_value = font(17, "bold")
        self.font_card_title = font(13, "bold")

    def _load_settings(self) -> None:
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            mode = data.get("mode", MODE_ENV)
            if mode not in MODE_LABELS:
                mode = MODE_ENV
            self.mode_var.set(mode)
            self.mode_label_var.set(MODE_LABELS[mode])
            self.target_var.set(str(data.get("target", "")))
            uid = str(data.get("account_uid") or "").strip()
            if uid:
                self.account_uid = uid
                self.account_uid_var.set(uid)
            self.account_region = str(data.get("account_region") or "").strip()
            schema = int(data.get("schema", 1))
            self.theme_mode = "light" if str(data.get("theme_mode") or "light").lower() == "light" else "dark"
            self.accent_color = _safe_hex(data.get("theme_accent"), DEFAULT_ACCENT)
            # v4 起 130% 是新的默认 100%。旧版保存过的字体百分比按新默认重置。
            self.font_scale = DEFAULT_FONT_SCALE
            if schema >= 4:
                try:
                    self.font_scale = max(0.845, min(MAX_FONT_SCALE, float(data.get("font_scale", DEFAULT_FONT_SCALE))))
                except (TypeError, ValueError):
                    self.font_scale = DEFAULT_FONT_SCALE
            bg_name = Path(str(data.get("background_image") or "")).name
            self.background_file = bg_name if bg_name and (BACKGROUND_DIR / bg_name).is_file() else ""
            try:
                if "background_transparency" in data:
                    transparency = float(data.get("background_transparency"))
                elif "background_opacity" in data:
                    # 旧版背景“不透明度”迁移：旧 25% 不透明 = 新 75% 透明。
                    transparency = 100.0 - float(data.get("background_opacity"))
                else:
                    transparency = 75.0
                self.background_transparency = max(0.0, min(100.0, transparency))
            except (TypeError, ValueError):
                self.background_transparency = 75.0
            action = str(data.get("close_action") or "exit").lower()
            self.close_action = action if action in ("exit", "tray") else "exit"
            affixes = data.get("affixes", [])
            if isinstance(affixes, list):
                for word in affixes:
                    text = str(word).strip()
                    if text and text not in self.selected_affixes:
                        self.selected_affixes.append(text)
            # 所有开关默认关闭。旧版没有 schema=2，升级后先全部归零。
            if int(data.get("schema", 1)) >= 2:
                self.auto_select_var.set(bool(data.get("auto_select", False)))
                self.rest_var.set(bool(data.get("safe_rest", False)))
                self.override_var.set(bool(data.get("env_overrides_affix", False)))
        except Exception:
            pass

    def _save_settings(self) -> None:
        try:
            SETTINGS_FILE.write_text(
                json.dumps(
                    {
                        "schema": 4,
                        "mode": self.mode_var.get(),
                        "target": self.target_var.get().strip(),
                        "affixes": list(self.selected_affixes),
                        "auto_select": self.auto_select_var.get(),
                        "safe_rest": self.rest_var.get(),
                        "env_overrides_affix": self.override_var.get(),
                        "account_uid": self.account_uid,
                        "account_region": self.account_region,
                        "theme_mode": self.theme_mode,
                        "theme_accent": self.accent_color,
                        "font_scale": round(float(self.font_scale), 3),
                        "background_image": self.background_file,
                        "background_transparency": round(float(self.background_transparency), 1),
                        "close_action": self.close_action,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _load_icon(self) -> None:
        assets = RESOURCE_DIR / "assets"
        png = assets / "app_icon_256.png"
        try:
            if png.exists():
                self._icon_window = tk.PhotoImage(file=str(png))
                self._icon_header = self._icon_window.subsample(4)
                self.root.iconphoto(True, self._icon_window)
        except Exception:
            self._icon_window = None
            self._icon_header = None

    def _load_background_image(self) -> None:
        self._background_pil = None
        self._wallpaper_cache = None
        self._sidebar_bg_cache_key = None
        if not self.background_file:
            return
        try:
            path = BACKGROUND_DIR / self.background_file
            with Image.open(path) as image:
                self._background_pil = image.convert("RGB").copy()
        except Exception:
            self._background_pil = None

    def _apply_dark_titlebar(self, window=None) -> None:
        """让 Windows 标题栏跟随深色主题。"""
        try:
            target = window or self.root
            target.update_idletasks()
            user32 = ctypes.windll.user32
            hwnd = user32.GetParent(target.winfo_id()) or target.winfo_id()
            value = ctypes.c_int(0 if _CURRENT_THEME_MODE == "light" else 1)
            for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE / older build
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
                )
        except Exception:
            pass

    # ------------------------------------------------------------------ UI 组件
    def _section_header(self, parent, number: str, title: str, tagline: str) -> None:
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(
            frame, text=number, font=self.font_eyebrow, text_color=ACCENT, width=24, anchor="w"
        ).pack(side="left")
        ctk.CTkLabel(
            frame, text=title, font=self.font_section, text_color=TEXT, anchor="w"
        ).pack(side="left", padx=(2, 0))
        ctk.CTkLabel(
            frame, text=tagline, font=self.font_eyebrow, text_color=DIM, anchor="e"
        ).pack(side="right")

    def _divider(self, parent) -> None:
        ctk.CTkFrame(parent, height=1, fg_color=BORDER_SOFT, corner_radius=0).pack(fill="x", pady=(0, 8))

    def _field_label(self, parent, text: str) -> None:
        ctk.CTkLabel(parent, text=text, font=self.font_label, text_color=MUTED, anchor="w").pack(anchor="w", pady=(0, 3))

    def _card(self, parent) -> RoundedCard:
        card = RoundedCard(parent, self, radius=22)
        if not hasattr(self, "_cards"):
            self._cards = []
        self._cards.append(card)
        return card

    def _refresh_layout_metrics(self) -> None:
        """随字体比例调整侧栏宽度和头图高度，避免大字号时品牌/标题互相覆盖。"""
        factor = max(1.0, float(self.font_scale) / DEFAULT_FONT_SCALE)
        self._compact_layout = factor >= 1.35
        self.sidebar_width_effective = min(340, int(round(SIDEBAR_WIDTH * factor))) if factor > 1.0 else SIDEBAR_WIDTH
        # v3.6：删除所有工作台上方的头图区域，页面从窗口顶部开始。
        self.header_height_effective = 0
        self.header_title_y = 0
        self.header_subtitle_y = 0

    def _build_ui(self) -> None:
        self._cards = []
        self._refresh_layout_metrics()
        self._load_icon()
        self._load_background_image()
        self.root.configure(fg_color=BG)
        self.root.grid_columnconfigure(0, weight=0)
        self.root.grid_columnconfigure(1, weight=1)
        self.root.grid_rowconfigure(0, weight=1)

        # 侧栏、顶部主视觉和工作台页面都是 Canvas，背景图取自同一张全窗图的对应裁剪，
        # 以得到从上到下连续的壁纸；覆盖在上面的控件仍是正常的不透明卡片。
        self.sidebar = tk.Canvas(self.root, width=self.sidebar_width_effective, bg=SIDEBAR_BG, highlightthickness=0, bd=0)
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.bind("<Configure>", self._on_sidebar_configure)
        self.sidebar.bind("<Button-1>", self._on_sidebar_click)
        self.sidebar.configure(cursor="hand2")
        self.main = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        self.main.grid(row=0, column=1, sticky="nsew")
        self._sidebar_hitboxes: dict[str, tuple[int, int, int, int]] = {}

        # v3.6：所有工作台不再有顶部头图区（无标题横幅、无装饰弧线/徽标）。
        self.header = None

        # 页面视口：页面可以随字体增大而变高，通过滚轮/右侧滚动条纵向查看。
        self.page_host = tk.Frame(self.main, bg=BG, highlightthickness=0, bd=0)
        self.page_host.pack(fill="both", expand=True)
        self.page_viewport = tk.Canvas(self.page_host, bg=BG, highlightthickness=0, bd=0)
        # 用原生 Tk Scrollbar：CTkScrollbar.set 内部会调用 update_idletasks，
        # 与页面尺寸联动时会递归重入；原生控件没有这个开销。
        self.page_scrollbar = tk.Scrollbar(
            self.page_host, orient="vertical", command=self.page_viewport.yview,
            width=13, highlightthickness=0, bd=0, relief="flat",
            bg=BORDER, troughcolor=BG, activebackground=ACCENT,
        )
        self.page_scrollbar.pack(side="right", fill="y", padx=(0, 3), pady=(4, 4))
        self.page_viewport.pack(side="left", fill="both", expand=True)
        self.page_viewport.configure(yscrollcommand=self.page_scrollbar.set, yscrollincrement=40)
        self.currency_page = tk.Canvas(self.page_viewport, bg=BG, highlightthickness=0, bd=0)
        self.account_page = tk.Canvas(self.page_viewport, bg=BG, highlightthickness=0, bd=0)
        self.rotation_page = tk.Canvas(self.page_viewport, bg=BG, highlightthickness=0, bd=0)
        self.pages = {
            "currency": self.currency_page,
            "account": self.account_page,
            "rotation": self.rotation_page,
        }
        self._page_window = self.page_viewport.create_window(
            0, 0, anchor="nw", window=self.currency_page, width=1, height=1,
        )
        self.page_viewport.bind("<Configure>", self._on_page_viewport_configure)
        if not getattr(self, "_global_wheel_bound", False):
            self.root.bind_all("<MouseWheel>", self._on_app_mousewheel, add="+")
            self._global_wheel_bound = True
        if not getattr(self, "_root_configure_bound", False):
            self.root.bind("<Configure>", self._on_root_configure, add="+")
            self._root_configure_bound = True
        for page in self.pages.values():
            page.bind("<Configure>", lambda _e, p=page: self._on_page_configure(p))
        self._build_currency_page(self.currency_page)
        self._build_account_page(self.account_page)
        self._build_rotation_page(self.rotation_page)
        self._load_cached_account()
        self._show_page("currency", animate=False)
        self.root.after_idle(self._redraw_wallpapers)
        if self.miyoushe_session:
            # 有会话时启动后自动核对绑定角色并刷新战绩；缓存先展示，不阻塞窗口。
            self.root.after(350, self._request_miyoushe_roles)

    def _build_sidebar(self) -> None:
        # 侧栏完全画在 Canvas 上：有壁纸时文字/高亮直接叠在连续的背景图上，
        # 不再有品牌块、导航块、设置按钮等不透明底色。
        self._sidebar_overlay_photos = []
        self._sidebar_bg_photo = None

    def _background_active(self) -> bool:
        return self._background_pil is not None and self.background_transparency < 100.0

    def _background_alpha(self) -> float:
        return max(0.0, min(1.0, 1.0 - float(self.background_transparency) / 100.0))

    def _wallpaper_crop(self, x: int, y: int, width: int, height: int,
                        base_color: str | None = None, scrim: float = 0.08) -> Image.Image | None:
        """从同一张全窗壁纸中裁出 (x,y,w,h)，保证侧栏、头图、页面拼起来是连续图片。"""
        if not self._background_active():
            return None
        rw, rh = max(1, self.root.winfo_width()), max(1, self.root.winfo_height())
        base_color = base_color or BG
        try:
            bg_token = id(self._background_pil)
        except Exception:
            bg_token = 0
        key = (rw, rh, base_color, round(float(scrim), 3), round(float(self.background_transparency), 2), bg_token)
        cache = getattr(self, "_wallpaper_cache", None)
        if not cache or cache.get("key") != key:
            # 整窗壁纸只缩放/混合一次，后续页面、侧栏、卡片全部直接裁剪同一张缓存。
            full = _cover_image(self._background_pil, rw, rh)
            base = Image.new("RGB", (rw, rh), base_color)
            merged = Image.blend(base, full, self._background_alpha())
            if scrim > 0:
                merged = Image.blend(merged, base, scrim)
            self._wallpaper_cache = {"key": key, "image": merged}
        else:
            merged = cache["image"]
        if x >= 0 and y >= 0 and x + width <= rw and y + height <= rh:
            return merged.crop((x, y, x + width, y + height))
        # 大字号页面可纵向滚动，内容可能比原始窗口更高；越界区域用主题底色延续。
        crop = Image.new("RGB", (width, height), base_color)
        left, top = max(0, x), max(0, y)
        right, bottom = min(rw, x + width), min(rh, y + height)
        if right > left and bottom > top:
            crop.paste(merged.crop((left, top, right, bottom)), (left - x, top - y))
        return crop

    def _draw_page_background(self, page) -> None:
        if not page.winfo_exists():
            return
        width, height = page.winfo_width(), page.winfo_height()
        if width <= 1 or height <= 1:
            page._bg_render_key = None
            return
        try:
            bg_token = id(self._background_pil) if self._background_active() else None
        except Exception:
            bg_token = None
        key = (
            width, height, self.root.winfo_width(), self.root.winfo_height(),
            getattr(self, "sidebar_width_effective", SIDEBAR_WIDTH),
            getattr(self, "header_height_effective", HEADER_HEIGHT),
            round(float(self.background_transparency), 2), bg_token,
            _CURRENT_THEME_MODE, BG, DIM, round(float(_FONT_SCALE), 3), APP_VERSION,
        )
        if getattr(page, "_bg_render_key", None) == key:
            return
        page.delete("bgimg")
        page.delete("footer_text")
        merged = self._wallpaper_crop(
            getattr(self, "sidebar_width_effective", SIDEBAR_WIDTH),
            getattr(self, "header_height_effective", HEADER_HEIGHT), width, height, BG,
        )
        page.configure(bg=BG)
        if merged is not None:
            try:
                photo = ImageTk.PhotoImage(merged)
                setattr(page, "_bg_photo", photo)
                page.create_image(0, 0, image=photo, anchor="nw", tags="bgimg")
                page.tag_lower("bgimg")
            except Exception:
                pass
        if page is getattr(self, "currency_page", None):
            # 底部文字直接画在页面 Canvas 上，不占用任何不透明 Label；壁纸可以透出来。
            page.create_text(
                26, height - 8, anchor="sw", fill=DIM, justify="left",
                width=max(120, width - 52), tags="footer_text",
                font=("Microsoft YaHei UI", max(7, int(round(8 * _FONT_SCALE)))),
                text=(
                    f"非官方工具 · v{APP_VERSION} · 自动化可能违反游戏用户协议，封号风险自担 · "
                    "所有开关默认关闭 · 运行中不要移动鼠标 · F8 随时停止"
                ),
            )
        page._bg_render_key = key

    def _draw_sidebar(self, event=None) -> None:
        canvas = self.sidebar
        if not canvas.winfo_exists():
            return
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width <= 1 or height <= 1:
            return
        canvas.delete("all")
        self._sidebar_overlay_photos = []
        self._sidebar_hitboxes = {}
        if self._background_active():
            try:
                sidebar_key = (
                    width, height, self.root.winfo_width(), self.root.winfo_height(),
                    round(float(self.background_transparency), 2), id(self._background_pil), _CURRENT_THEME_MODE,
                )
            except Exception:
                sidebar_key = None
            if (sidebar_key is not None and getattr(self, "_sidebar_bg_cache_key", None) == sidebar_key
                    and getattr(self, "_sidebar_bg_photo", None) is not None):
                canvas.configure(bg=BG)
                canvas.create_image(0, 0, image=self._sidebar_bg_photo, anchor="nw", tags="sidebar_bg")
                canvas.tag_lower("sidebar_bg")
            else:
                merged = self._wallpaper_crop(0, 0, width, height, BG)
                if merged is not None:
                    canvas.configure(bg=BG)
                    try:
                        self._sidebar_bg_photo = ImageTk.PhotoImage(merged)
                        self._sidebar_bg_cache_key = sidebar_key
                        canvas.create_image(0, 0, image=self._sidebar_bg_photo, anchor="nw", tags="sidebar_bg")
                        canvas.tag_lower("sidebar_bg")
                    except Exception:
                        self._sidebar_bg_photo = None
                        self._sidebar_bg_cache_key = None
                else:
                    self._sidebar_bg_photo = None
                    self._sidebar_bg_cache_key = None
                    canvas.configure(bg=SIDEBAR_BG)
        else:
            self._sidebar_bg_photo = None
            self._sidebar_bg_cache_key = None
            canvas.configure(bg=SIDEBAR_BG)
        fs = lambda size: max(6, int(round(size * _FONT_SCALE)))
        factor = max(1.0, float(self.font_scale) / DEFAULT_FONT_SCALE)
        family = "Microsoft YaHei UI"
        if self._icon_header is not None:
            canvas.create_image(20, 18, image=self._icon_header, anchor="nw")
        brand_fs = fs(12)
        brand_title_y = 17
        brand_sub_y = brand_title_y + int(round(brand_fs * 1.6))
        canvas.create_text(94, brand_title_y, text="星铁工具台", anchor="nw", fill=TEXT, font=(family, brand_fs, "bold"))
        canvas.create_text(95, brand_sub_y, text="AUTO TOOLKIT", anchor="nw", fill=_theme_color("#6F8FBF"), font=("Segoe UI", fs(7), "bold"))
        divider_y = max(96, brand_sub_y + int(round(fs(7) * 1.7)) + 6)
        canvas.create_line(14, divider_y, width - 14, divider_y, fill=_theme_color("#15243E"), width=1)
        work_fs = fs(8)
        work_label_y = divider_y + 12
        canvas.create_text(24, work_label_y, text="工作台", anchor="nw", fill=_theme_color("#5E789D"), font=(family, work_fs, "bold"))
        nav_specs = [
            ("currency", "货币战争工作台", "投资环境 · 词缀刷取"),
            ("account", "账号工作台", "角色 · 光锥 · 遗器"),
            ("rotation", "排轴工作台", "桌宠 · 实战建议 · 规划中"),
        ]
        row_h = max(64, int(round(64 * min(factor, 2.0) * 0.85)))
        y = work_label_y + int(round(work_fs * 1.7)) + 6
        for key, title, subtitle in nav_specs:
            active = key == self.active_page
            if active:
                overlay = _rounded_overlay(width - 20, row_h - 4, ACCENT, alpha=0.28, outline=ACCENT, outline_alpha=0.55, radius=12)
                photo = ImageTk.PhotoImage(overlay)
                self._sidebar_overlay_photos.append(photo)
                canvas.create_image(10, y, image=photo, anchor="nw")
                canvas.create_line(15, y + int(row_h * 0.22), 15, y + int(row_h * 0.78), fill=ACCENT, width=3, capstyle="round")
            title_off = max(8, int(round(row_h * 0.12)))
            sub_off = title_off + int(round(fs(12) * 1.55))
            canvas.create_text(28, y + title_off, text=title, anchor="nw",
                               fill=TEXT if active else _theme_color("#C4D2EB"), font=(family, fs(12), "bold"))
            canvas.create_text(28, y + sub_off, text=subtitle, anchor="nw",
                               fill=_theme_color("#A9C8FA") if active else DIM, font=(family, fs(8)))
            self._sidebar_hitboxes[key] = (8, y - 2, width - 8, y + row_h - 2)
            y += row_h
        # 底部：半透明设置按钮 + 版本信息（随字号增大而留出更多间距）
        footer_y = height - max(18, int(round(fs(8) * 1.9)))
        version_y = footer_y - max(20, int(round(fs(9) * 2.2)))
        settings_h = max(36, int(round(36 * min(factor, 1.55))))
        settings_y = version_y - max(18, int(round(18 * min(factor, 1.8)))) - settings_h
        overlay = _rounded_overlay(width - 40, settings_h, SURFACE, alpha=0.58, outline=BORDER, outline_alpha=0.7, radius=11)
        photo = ImageTk.PhotoImage(overlay)
        self._sidebar_overlay_photos.append(photo)
        canvas.create_image(20, settings_y, image=photo, anchor="nw")
        canvas.create_text(36, settings_y + settings_h / 2, text="⚙  设置", anchor="w", fill=TEXT, font=(family, fs(9)))
        self._sidebar_hitboxes["settings"] = (20, settings_y, width - 20, settings_y + settings_h)
        canvas.create_text(22, version_y, text=f"v{APP_VERSION}", anchor="w", fill=_theme_color("#7389A9"), font=("Segoe UI", fs(9)))
        canvas.create_text(22, footer_y, text="LOCAL  ·  非官方工具", anchor="w", fill=_theme_color("#526A8C"), font=(family, fs(8)))

    def _draw_sidebar_background(self, event=None) -> None:
        self._draw_sidebar(event)

    def _on_sidebar_click(self, event) -> None:
        for key, (x1, y1, x2, y2) in getattr(self, "_sidebar_hitboxes", {}).items():
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                if key == "settings":
                    self._open_settings_window()
                elif key in self.pages:
                    self._show_page(key)
                return

    # ------------------------------------------------------------------ 设置窗口（实时生效）
    def _open_settings_window(self, tab: str = "personal") -> None:
        if self.settings_window is not None and self.settings_window.winfo_exists():
            self._settings_show_tab(tab)
            try:
                self.settings_window.deiconify()
                self.settings_window.lift()
                # 点击侧栏后，主窗口可能在同一次鼠标事件结束时重新获得前台；
                # 稍后再抬升一次设置窗口，确保它能可靠地回到主界面之上。
                self.root.after(120, self._raise_settings_window)
                self.settings_window.after(180, self._raise_settings_window)
            except Exception:
                pass
            return
        self._settings_tab = tab
        self._settings_draft_accent = self.accent_color
        self._settings_preview_image = None
        self._settings_last_preview_job = None
        self._settings_save_job = None
        self._settings_font_apply_job = None
        self._settings_mode_var = tk.StringVar(value="浅色模式" if self.theme_mode == "light" else "深色模式")
        self._settings_accent_hex_var = tk.StringVar(value=self.accent_color)
        self._settings_font_var = tk.DoubleVar(value=round(self.font_scale / DEFAULT_FONT_SCALE * 100.0, 1))
        self._settings_transparency_var = tk.DoubleVar(value=round(self.background_transparency, 1))
        self._settings_close_var = tk.StringVar(value="退出程序" if self.close_action == "exit" else "隐藏到系统托盘")
        self._settings_transparency_label_var = tk.StringVar(value=f"透明度 {int(round(self.background_transparency))}%")
        self._settings_font_label_var = tk.StringVar(value=f"字体大小 {int(round(self.font_scale / DEFAULT_FONT_SCALE * 100))}%")
        self._settings_bg_info_var = tk.StringVar(value="")
        self._settings_swatch_buttons = {}

        win = ctk.CTkToplevel(self.root)
        self.settings_window = win
        win.title("设置 · 星铁工具台")
        win.geometry("900x720")
        win.minsize(820, 600)
        win.configure(fg_color=BG)
        # 刻意不使用 transient / grab_set：设置窗口是独立窗口，不再强制盖在主界面之上。
        win.protocol("WM_DELETE_WINDOW", self._close_settings_window)
        try:
            win.after(100, lambda: self._apply_dark_titlebar(win))
            self.root.update_idletasks()
            x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - 900) // 2)
            y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - 720) // 2)
            win.geometry(f"900x720+{x}+{y}")
        except Exception:
            pass
        self._build_settings_window_contents()
        try:
            # 首次打开时主动带到前台；不使用 transient / topmost，之后仍可被主窗口盖住。
            win.deiconify()
            win.after(160, self._raise_settings_window)
        except Exception:
            pass

    def _raise_settings_window(self) -> None:
        win = self.settings_window
        if win is None or not win.winfo_exists():
            return
        try:
            win.lift()
            win.focus_force()
        except Exception:
            pass

    def _build_settings_window_contents(self) -> None:
        win = self.settings_window
        if win is None or not win.winfo_exists():
            return
        old_scroll = None
        if hasattr(self, "_settings_content") and self._settings_content is not None:
            try:
                old_scroll = self._settings_content._parent_canvas.yview()[0]
            except Exception:
                old_scroll = None
        for child in list(win.winfo_children()):
            try:
                child.destroy()
            except Exception:
                pass
        win.configure(fg_color=BG)
        outer = ctk.CTkFrame(win, fg_color=BG, corner_radius=0)
        outer.pack(fill="both", expand=True)
        header = ctk.CTkFrame(outer, fg_color="transparent")
        header.pack(fill="x", padx=26, pady=(16, 6))
        ctk.CTkLabel(header, text="设置", font=ctk.CTkFont(family="Microsoft YaHei UI", size=24, weight="bold"), text_color=TEXT).pack(anchor="w")
        ctk.CTkLabel(
            header, text="所有更改实时生效并自动保存 · 滚轮可上下滚动",
            font=self.font_small, text_color=MUTED,
        ).pack(anchor="w", pady=(2, 0))

        tabs = ctk.CTkFrame(outer, fg_color="transparent")
        tabs.pack(fill="x", padx=26, pady=(4, 8))
        self._settings_tab_buttons: dict[str, ctk.CTkButton] = {}
        for key, label in (("personal", "个性化"), ("basic", "基础设置")):
            btn = ctk.CTkButton(
                tabs, text=label, command=lambda k=key: self._settings_show_tab(k), width=116, height=34,
                corner_radius=11, font=self.font_small,
            )
            btn.pack(side="left", padx=(0, 8))
            self._settings_tab_buttons[key] = btn

        self._settings_content = ctk.CTkScrollableFrame(
            outer, fg_color="transparent", corner_radius=0, scrollbar_button_color=BORDER,
            scrollbar_button_hover_color=ACCENT, label_text="",
        )
        self._settings_content.pack(fill="both", expand=True, padx=18, pady=(0, 0))
        self._settings_personal_frame = ctk.CTkFrame(self._settings_content, fg_color="transparent")
        self._settings_basic_frame = ctk.CTkFrame(self._settings_content, fg_color="transparent")
        self._build_settings_personal(self._settings_personal_frame)
        self._build_settings_basic(self._settings_basic_frame)

        hint = ctk.CTkLabel(
            outer, text="所有更改实时生效并已自动保存", font=self.font_tiny, text_color=DIM, anchor="e",
        )
        hint.pack(fill="x", padx=26, pady=(2, 10))

        self._settings_show_tab(self._settings_tab, reset_scroll=False)
        self._settings_set_accent(self.accent_color, apply=False)
        self._update_settings_preview()
        if old_scroll is not None:
            try:
                win.after_idle(lambda: self._settings_content._parent_canvas.yview_moveto(old_scroll))
            except Exception:
                pass

    def _settings_card(self, parent, title: str, hint: str = "") -> ctk.CTkFrame:
        card = ctk.CTkFrame(parent, fg_color=SURFACE, border_width=1, border_color=BORDER, corner_radius=16)
        card.pack(fill="x", pady=(0, 8))
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(8, 4))
        ctk.CTkLabel(top, text=title, font=self.font_card_title, text_color=TEXT).pack(side="left")
        if hint:
            ctk.CTkLabel(top, text=hint, font=self.font_tiny, text_color=DIM).pack(side="right")
        return card

    def _build_settings_personal(self, parent) -> None:
        # 外观模式
        card = self._settings_card(parent, "外观模式", "APPEARANCE")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 10))
        ctk.CTkLabel(row, text="选择深色或浅色界面", font=self.font_small, text_color=MUTED).pack(side="left")
        ctk.CTkSegmentedButton(
            row, values=["深色模式", "浅色模式"], variable=self._settings_mode_var,
            command=self._on_settings_mode_change, height=32, corner_radius=10,
            fg_color=SURFACE_2, selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
            unselected_color=SURFACE_2, unselected_hover_color=SURFACE_3,
            text_color=TEXT, font=self.font_small,
        ).pack(side="right")

        # 主题颜色
        card = self._settings_card(parent, "主题颜色", "ACCENT")
        self._settings_accent_value_label = ctk.CTkLabel(card, textvariable=self._settings_accent_hex_var, font=self.font_tiny, text_color=DIM)
        self._settings_accent_value_label.pack(anchor="e", padx=16)
        swatch_row = ctk.CTkFrame(card, fg_color="transparent")
        swatch_row.pack(fill="x", padx=16, pady=(2, 9))
        for color in ("#66B0FF", "#9B8CFF", "#53D4C4", "#FF8DB3", "#F2B45C", "#FF7F7F"):
            btn = ctk.CTkButton(
                swatch_row, text="", width=34, height=28, corner_radius=9, fg_color=color,
                hover_color=_mix_color(color, "#FFFFFF", 0.18), command=lambda c=color: self._settings_set_accent(c),
                border_width=0,
            )
            btn.pack(side="left", padx=(0, 6))
            self._settings_swatch_buttons[color.upper()] = btn
        ctk.CTkButton(
            swatch_row, text="自定义颜色…", command=self._settings_pick_accent, width=112, height=28,
            corner_radius=9, fg_color=SURFACE_2, hover_color=SURFACE_3, text_color=TEXT, font=self.font_small,
        ).pack(side="left", padx=(8, 0))

        # 背景图片
        card = self._settings_card(parent, "背景图片", "WALLPAPER")
        self._settings_preview_label = ctk.CTkLabel(
            card, text="未设置背景图", font=self.font_small, text_color=MUTED, width=360, height=110,
            fg_color=SURFACE_2, corner_radius=10, justify="center",
        )
        self._settings_preview_label.pack(padx=16, pady=(0, 5), anchor="w")
        bg_row = ctk.CTkFrame(card, fg_color="transparent")
        bg_row.pack(fill="x", padx=16, pady=(0, 9))
        ctk.CTkLabel(bg_row, textvariable=self._settings_bg_info_var, font=self.font_tiny, text_color=MUTED).pack(side="left")
        ctk.CTkButton(
            bg_row, text="移除背景", command=self._settings_remove_bg, width=86, height=28, corner_radius=9,
            fg_color="transparent", hover_color=SURFACE_2, border_width=1, border_color=BORDER,
            text_color=MUTED, font=self.font_small,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bg_row, text="选择图片…", command=self._settings_choose_bg, width=90, height=28, corner_radius=9,
            fg_color=SURFACE_2, hover_color=SURFACE_3, text_color=TEXT, font=self.font_small,
        ).pack(side="right")

        # 图片透明度（越大越透明）
        card = self._settings_card(parent, "图片透明度", "TRANSPARENCY")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkLabel(row, textvariable=self._settings_transparency_label_var, font=self.font_small, text_color=MUTED).pack(side="left", padx=(0, 14))
        ctk.CTkSlider(
            row, from_=0, to=100, number_of_steps=100, variable=self._settings_transparency_var,
            command=self._on_settings_transparency_change, height=16, fg_color=SURFACE_3,
            progress_color=ACCENT, button_color=ACCENT, button_hover_color=ACCENT_HOVER,
        ).pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(card, text="透明度越高，图片越透明：0% 完全不透明，100% 完全看不见（显示主题底色）。", font=self.font_tiny, text_color=DIM).pack(anchor="w", padx=16, pady=(0, 8))

        # 字体大小：100% = 旧版的 130%
        card = self._settings_card(parent, "字体大小", "TYPOGRAPHY")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkLabel(row, textvariable=self._settings_font_label_var, font=self.font_small, text_color=MUTED).pack(side="left", padx=(0, 14))
        ctk.CTkSlider(
            row, from_=65, to=200, number_of_steps=135, variable=self._settings_font_var,
            command=self._on_settings_font_change, height=16, fg_color=SURFACE_3,
            progress_color=ACCENT, button_color=ACCENT, button_hover_color=ACCENT_HOVER,
        ).pack(side="left", fill="x", expand=True)

    def _build_settings_basic(self, parent) -> None:
        card = self._settings_card(parent, "关闭主界面时", "BEHAVIOR")
        ctk.CTkLabel(
            card, text="点击主窗口右上角关闭按钮时，是直接退出程序，还是隐藏到系统托盘继续运行。",
            font=self.font_small, text_color=MUTED,
        ).pack(anchor="w", padx=16, pady=(0, 8))
        ctk.CTkSegmentedButton(
            card, values=["退出程序", "隐藏到系统托盘"], variable=self._settings_close_var,
            command=self._on_settings_close_change, height=34, corner_radius=11, fg_color=SURFACE_2,
            selected_color=ACCENT, selected_hover_color=ACCENT_HOVER, unselected_color=SURFACE_2,
            unselected_hover_color=SURFACE_3, text_color=TEXT, font=self.font_small,
        ).pack(anchor="w", padx=16, pady=(0, 10))
        ctk.CTkLabel(
            card,
            text="隐藏到托盘后：右键托盘图标可“显示主窗口”或“退出程序”；自动化任务继续运行，主窗口可从托盘恢复。",
            font=self.font_tiny, text_color=DIM, justify="left", wraplength=760, anchor="w",
        ).pack(anchor="w", padx=16, pady=(0, 12))

    def _settings_show_tab(self, tab: str, reset_scroll: bool = True) -> None:
        if tab not in ("personal", "basic"):
            tab = "personal"
        self._settings_tab = tab
        for key, frame in (("personal", self._settings_personal_frame), ("basic", self._settings_basic_frame)):
            if key == tab:
                frame.pack(fill="x", expand=True)
            else:
                frame.pack_forget()
        for key, btn in getattr(self, "_settings_tab_buttons", {}).items():
            active = key == tab
            btn.configure(
                fg_color=ACCENT if active else SURFACE_2,
                hover_color=ACCENT_HOVER if active else SURFACE_3,
                text_color=ON_ACCENT if active else MUTED,
            )
        if reset_scroll and getattr(self, "_settings_content", None) is not None:
            try:
                self.settings_window.after_idle(lambda: self._settings_content._parent_canvas.yview_moveto(0))
            except Exception:
                pass

    def _on_settings_mode_change(self, _value=None) -> None:
        self._live_apply_theme()

    def _live_apply_theme(self) -> None:
        self.theme_mode = "light" if self._settings_mode_var.get() == "浅色模式" else "dark"
        self.accent_color = _safe_hex(self._settings_draft_accent, DEFAULT_ACCENT)
        try:
            self.font_scale = max(0.845, min(MAX_FONT_SCALE, DEFAULT_FONT_SCALE * float(self._settings_font_var.get()) / 100.0))
        except Exception:
            pass
        if self._settings_font_apply_job is not None:
            try:
                self.root.after_cancel(self._settings_font_apply_job)
            except Exception:
                pass
            self._settings_font_apply_job = None
        _apply_runtime_theme(self.theme_mode, self.accent_color, self.font_scale)
        ctk.set_appearance_mode(self.theme_mode)
        self._save_settings()
        self._rebuild_ui()

    def _settings_set_accent(self, color: str, apply: bool = True) -> None:
        self._settings_draft_accent = _safe_hex(color, DEFAULT_ACCENT)
        self._settings_accent_hex_var.set(self._settings_draft_accent)
        for key, btn in getattr(self, "_settings_swatch_buttons", {}).items():
            selected = key == self._settings_draft_accent.upper()
            btn.configure(border_width=2 if selected else 0, border_color=TEXT if selected else btn.cget("fg_color"))
        if apply:
            self._live_apply_theme()

    def _settings_pick_accent(self) -> None:
        try:
            _rgb, hex_color = colorchooser.askcolor(color=self._settings_draft_accent, title="选择主题颜色")
        except Exception:
            hex_color = None
        if hex_color:
            self._settings_set_accent(hex_color)

    def _apply_background_file(self, path: str) -> None:
        try:
            BACKGROUND_DIR.mkdir(parents=True, exist_ok=True)
            with Image.open(path) as opened:
                image = opened.convert("RGB")
                image.thumbnail((2560, 2560), Image.Resampling.LANCZOS)
            image.save(BACKGROUND_DIR / "background.png", "PNG")
        except Exception as exc:
            messagebox.showerror("背景图片", f"保存背景图片失败：{exc}")
            return
        self.background_file = "background.png"
        self._load_background_image()
        self._redraw_wallpapers()
        self._update_settings_preview()
        self._save_settings()

    def _settings_choose_bg(self) -> None:
        path = filedialog.askopenfilename(
            title="选择背景图片",
            filetypes=[("图片文件", "*.png *.jpg *.jpeg *.webp *.bmp *.PNG *.JPG *.JPEG *.WEBP *.BMP"), ("所有文件", "*.*")],
        )
        if path:
            self._apply_background_file(path)

    def _settings_remove_bg(self) -> None:
        self.background_file = ""
        self._background_pil = None
        self._wallpaper_cache = None
        self._sidebar_bg_cache_key = None
        try:
            (BACKGROUND_DIR / "background.png").unlink(missing_ok=True)
        except Exception:
            pass
        self._redraw_wallpapers()
        self._update_settings_preview()
        self._save_settings()

    def _schedule_save_settings(self) -> None:
        if self._settings_save_job is not None:
            try:
                self.root.after_cancel(self._settings_save_job)
            except Exception:
                pass
        self._settings_save_job = self.root.after(280, self._flush_settings_save)

    def _flush_settings_save(self) -> None:
        self._settings_save_job = None
        self._save_settings()

    def _on_settings_transparency_change(self, value=None) -> None:
        try:
            trans = max(0.0, min(100.0, float(self._settings_transparency_var.get())))
        except Exception:
            trans = 0.0
        self.background_transparency = trans
        self._settings_transparency_label_var.set(f"透明度 {int(round(trans))}%")
        self._redraw_wallpapers()
        self._schedule_settings_preview()
        self._schedule_save_settings()

    def _on_settings_font_change(self, value=None) -> None:
        try:
            pct = max(65.0, min(200.0, float(self._settings_font_var.get())))
        except Exception:
            pct = 100.0
        self._settings_font_label_var.set(f"字体大小 {int(round(pct))}%")
        if self._settings_font_apply_job is not None:
            try:
                self.root.after_cancel(self._settings_font_apply_job)
            except Exception:
                pass
        self._settings_font_apply_job = self.root.after(280, self._commit_font_scale)

    def _commit_font_scale(self) -> None:
        self._settings_font_apply_job = None
        if self.settings_window is None or not self.settings_window.winfo_exists():
            return
        try:
            pct = max(65.0, min(200.0, float(self._settings_font_var.get())))
        except Exception:
            pct = 100.0
        scale = max(0.845, min(MAX_FONT_SCALE, DEFAULT_FONT_SCALE * pct / 100.0))
        if abs(scale - self.font_scale) < 0.001:
            return
        self.font_scale = scale
        _apply_runtime_theme(self.theme_mode, self.accent_color, self.font_scale)
        ctk.set_appearance_mode(self.theme_mode)
        self._save_settings()
        self._rebuild_ui()

    def _on_settings_close_change(self, _value=None) -> None:
        self.close_action = "tray" if self._settings_close_var.get() == "隐藏到系统托盘" else "exit"
        self._save_settings()

    def _settings_preview_source(self) -> str:
        if self.background_file:
            return str(BACKGROUND_DIR / self.background_file)
        return ""

    def _schedule_settings_preview(self) -> None:
        if self.settings_window is None or not self.settings_window.winfo_exists():
            return
        try:
            if self._settings_last_preview_job is not None:
                self.settings_window.after_cancel(self._settings_last_preview_job)
        except Exception:
            pass
        self._settings_last_preview_job = self.settings_window.after(90, self._update_settings_preview)

    def _update_settings_preview(self) -> None:
        self._settings_last_preview_job = None
        if self.settings_window is None or not self.settings_window.winfo_exists():
            return
        source = self._settings_preview_source()
        if source:
            self._settings_bg_info_var.set(Path(source).name)
        else:
            self._settings_bg_info_var.set("未设置背景图")
        mode = "light" if self._settings_mode_var.get() == "浅色模式" else "dark"
        width, height = 360, 110
        try:
            base = _header_gradient_image(width, height, mode)
            pic = None
            if source and Path(source).is_file():
                try:
                    with Image.open(source) as opened:
                        pic = opened.convert("RGB").copy()
                except Exception:
                    pic = None
            if pic is not None:
                transparency = float(self._settings_transparency_var.get())
                alpha = max(0.0, min(1.0, 1.0 - transparency / 100.0))
                merged = Image.blend(base, _cover_image(pic, width, height), alpha)
                merged = Image.blend(merged, base, 0.08)
            else:
                merged = base
            image = ctk.CTkImage(light_image=merged, dark_image=merged, size=(width, height))
            self._settings_preview_image = image
            self._settings_preview_label.configure(image=image, text="")
        except Exception:
            self._settings_preview_label.configure(image=None, text="预览不可用")

    def _close_settings_window(self) -> None:
        for job_attr in ("_settings_last_preview_job", "_settings_font_apply_job"):
            job = getattr(self, job_attr, None)
            if job is not None:
                try:
                    self.root.after_cancel(job)
                except Exception:
                    pass
                setattr(self, job_attr, None)
        if self._settings_save_job is not None:
            try:
                self.root.after_cancel(self._settings_save_job)
            except Exception:
                pass
            self._settings_save_job = None
        self._save_settings()
        win = self.settings_window
        self.settings_window = None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    def _redraw_wallpapers(self) -> None:
        # 只重绘当前可见页面；隐藏页面在下次 _show_page 前会一次性预渲染，避免无用重绘。
        page = getattr(self, "pages", {}).get(getattr(self, "active_page", ""))
        try:
            self._draw_sidebar()
        except Exception:
            pass
        if page is not None:
            try:
                self._draw_page_background(page)
            except Exception:
                pass
            for card in getattr(self, "_cards", []):
                try:
                    if card.master is page:
                        card.refresh()
                except Exception:
                    pass

    def _rebuild_ui(self) -> None:
        """重建主界面以应用主题、背景和字体大小；保留任务队列/日志/当前页/设置窗口。"""
        page = self.active_page
        log = ""
        try:
            log = self.log_text.get("1.0", "end-1c")
        except Exception:
            pass
        if self._miyoushe_qr_window is not None:
            self._cancel_miyoushe_login()
        settings = self.settings_window if (self.settings_window is not None and self.settings_window.winfo_exists()) else None
        for child in list(self.root.winfo_children()):
            if settings is not None and child is settings:
                continue
            try:
                child.destroy()
            except Exception:
                pass
        self._nav_items = {}
        self._account_buttons = []
        self._account_char_buttons = []
        self.root.configure(fg_color=BG)
        self._init_fonts()
        self._build_ui()
        if page in self.pages:
            self._show_page(page, animate=False)
        if log.strip():
            self._append_log(log)
        self._update_mode_ui()
        self._set_running(self.runner is not None)
        if settings is not None and settings.winfo_exists():
            self._build_settings_window_contents()
            # 重建主界面后把用户正在操作的设置窗口放回前面；只是普通 lift，不置顶。
            try:
                settings.after(20, settings.lift)
            except Exception:
                pass
        self.root.after(100, self._apply_dark_titlebar)

    def _on_sidebar_configure(self, _event=None) -> None:
        if getattr(self, "_sidebar_redraw_job", None) is not None:
            try:
                self.root.after_cancel(self._sidebar_redraw_job)
            except Exception:
                pass
        try:
            self._sidebar_redraw_job = self.root.after(28, self._sidebar_redraw_scheduled)
        except Exception:
            self._sidebar_redraw_job = None

    def _sidebar_redraw_scheduled(self) -> None:
        self._sidebar_redraw_job = None
        try:
            if self.sidebar.winfo_exists():
                self._draw_sidebar()
        except Exception:
            pass

    def _on_page_configure(self, page) -> None:
        if page is not getattr(self, "pages", {}).get(getattr(self, "active_page", "")):
            return
        if getattr(self, "_page_bg_job", None) is not None:
            try:
                self.root.after_cancel(self._page_bg_job)
            except Exception:
                pass
        try:
            self._page_bg_job = self.root.after(24, self._draw_scheduled_page_background)
        except Exception:
            self._page_bg_job = None

    def _draw_scheduled_page_background(self) -> None:
        self._page_bg_job = None
        page = getattr(self, "pages", {}).get(getattr(self, "active_page", ""))
        try:
            if page is not None and page.winfo_exists():
                self._draw_page_background(page)
        except Exception:
            pass

    def _on_page_viewport_configure(self, _event=None) -> None:
        if getattr(self, "_page_layout_job", None) is not None:
            try:
                self.root.after_cancel(self._page_layout_job)
            except Exception:
                pass
        try:
            self._page_layout_job = self.root.after(30, self._layout_active_page)
        except Exception:
            self._page_layout_job = None

    def _page_natural_height(self, page) -> int:
        def req(widget) -> int:
            try:
                return int(widget.winfo_reqheight()) if widget is not None and widget.winfo_exists() else 0
            except Exception:
                return 0
        name = next((key for key, value in self.pages.items() if value is page), "")
        if name == "currency":
            info = getattr(self, "_currency_cards", None)
            if not info:
                return 0
            left = req(info.get("left"))
            right = req(info.get("right"))
            log_h = req(info.get("log"))
            footer = info.get("footer_min", 30)
            if left <= 0 and right <= 0:
                return 0
            if getattr(self, "_compact_layout", False):
                return 10 + left + 10 + right + 10 + log_h + footer
            return 10 + max(left, right) + 10 + log_h + footer
        if name == "account":
            info = getattr(self, "_account_cards", None)
            if not info:
                return 0
            bind_h = req(info.get("bind"))
            char_h = req(info.get("char"))
            detail_h = req(info.get("detail"))
            if bind_h <= 0 and char_h <= 0 and detail_h <= 0:
                return 0
            if getattr(self, "_compact_layout", False):
                return 10 + bind_h + 10 + char_h + 10 + detail_h + 10
            return 10 + bind_h + 10 + max(char_h, detail_h) + 10
        if name == "rotation":
            card = getattr(self, "_rotation_card", None)
            if card is not None:
                value = req(card)
                if value > 0:
                    return 10 + value + 12
        return 0

    def _layout_active_page(self) -> None:
        self._page_layout_job = None
        viewport = getattr(self, "page_viewport", None)
        if viewport is None or not viewport.winfo_exists():
            return
        page = self.pages.get(self.active_page)
        if page is None or not page.winfo_exists():
            return
        for card in getattr(self, "_cards", []):
            try:
                if card.master is page:
                    card.sync_requested_height()
            except Exception:
                pass
        vw = max(1, viewport.winfo_width())
        vh = max(1, viewport.winfo_height())
        content_h = max(vh, self._page_natural_height(page))
        viewport.itemconfigure(self._page_window, width=vw, height=content_h)
        viewport.configure(scrollregion=(0, 0, vw, content_h))

    def _schedule_page_layout(self) -> None:
        if getattr(self, "_page_layout_job", None) is not None:
            return
        try:
            self._page_layout_job = self.root.after(30, self._layout_active_page)
        except Exception:
            self._page_layout_job = None

    def _is_descendant(self, widget, parent) -> bool:
        node = widget
        while node is not None:
            if node is parent:
                return True
            node = getattr(node, "master", None)
        return False

    def _is_scrollable_control(self, widget) -> bool:
        scroll_types = (ctk.CTkScrollableFrame, ctk.CTkTextbox, ctk.CTkSlider,
                        ctk.CTkComboBox, ctk.CTkScrollbar, tk.Scrollbar)
        node = widget
        while node is not None and node is not self.main:
            if isinstance(node, scroll_types):
                return True
            node = getattr(node, "master", None)
        return False

    def _on_app_mousewheel(self, event) -> None:
        """主页面空白/卡片区域的滚轮滚动整页；列表、详情、日志、下拉等保留各自滚轮。"""
        # Windows 的 Tk 鼠标滚轮事件有时发给当前焦点控件，而不是鼠标指针下的控件；
        # 因此用指针位置判断是否悬停在两个选择框上，保证真实滚轮一定能循环选项。
        try:
            pointer = self.root.winfo_containing(int(event.x_root), int(event.y_root))
        except Exception:
            pointer = None
        if pointer is not None:
            try:
                if hasattr(self, "target_box") and self._is_descendant(pointer, self.target_box):
                    return self._on_target_wheel(event)
                if hasattr(self, "affix_box") and self._is_descendant(pointer, self.affix_box):
                    return self._on_affix_wheel(event)
            except Exception:
                pass
        viewport = getattr(self, "page_viewport", None)
        if viewport is None or not viewport.winfo_exists():
            return
        widget = getattr(event, "widget", None)
        if widget is None or not self._is_descendant(widget, self.main):
            return
        if self._is_scrollable_control(widget):
            return
        delta = int(getattr(event, "delta", 0) or 0)
        if delta:
            notches = int(delta / 120)
            if notches == 0:
                notches = 1 if delta < 0 else -1
            viewport.yview_scroll(-notches * 3, "units")

    def _set_window_alpha(self, value: float) -> None:
        value = max(0.0, min(1.0, float(value)))
        try:
            self.root.attributes("-alpha", value)
        except Exception:
            pass
        self._window_alpha = value

    def _cancel_fade(self) -> None:
        job = getattr(self, "_fade_job", None)
        if job is not None:
            try:
                self.root.after_cancel(job)
            except Exception:
                pass
            self._fade_job = None

    def _fade_window(self, target: float, duration_ms: int, on_done=None) -> None:
        """PCL2 式过渡：只改变整窗透明度的少量 after 帧，不在动画帧里触发布局。"""
        self._cancel_fade()
        start = float(getattr(self, "_window_alpha", 1.0))
        target = max(0.0, min(1.0, float(target)))
        steps = max(1, int(duration_ms / 16))
        def tick(index: int) -> None:
            if not self.root.winfo_exists():
                return
            if index >= steps:
                self._set_window_alpha(target)
                self._fade_job = None
                if on_done is not None:
                    on_done()
                return
            self._set_window_alpha(start + (target - start) * (index / steps))
            try:
                self._fade_job = self.root.after(16, tick, index + 1)
            except Exception:
                self._fade_job = None
        try:
            self._fade_job = self.root.after(1, tick, 0)
        except Exception:
            self._fade_job = None

    def _show_page(self, name: str, animate: bool = True) -> None:
        if name not in self.pages:
            return
        if not animate:
            self._show_page_immediate(name)
            return
        if getattr(self, "_page_transition_busy", False):
            self._pending_page = name
            return
        if name == self.active_page:
            return
        self._pending_page = name
        self._page_transition_busy = True
        # 先淡出，再一次性完成新页面；淡入只在布局完成后进行，避免半帧残留。
        self._fade_window(0.0, 48, self._finish_page_transition)

    def _finish_page_transition(self) -> None:
        name = getattr(self, "_pending_page", None)
        if name is None or name not in self.pages:
            self._page_transition_busy = False
            self._set_window_alpha(1.0)
            return
        try:
            self._show_page_immediate(name)
            self._pending_page = None
        finally:
            self._fade_window(1.0, 105, self._page_transition_fade_in_done)

    def _page_transition_fade_in_done(self) -> None:
        self._page_transition_busy = False
        pending = getattr(self, "_pending_page", None)
        self._pending_page = None
        if pending is not None and pending != self.active_page:
            self._show_page(pending, animate=True)

    def _on_root_configure(self, event) -> None:
        if getattr(event, "widget", None) is not self.root:
            return
        size = (int(event.width), int(event.height))
        last = getattr(self, "_last_root_size", None)
        self._last_root_size = size
        if last is None:
            return
        if abs(size[0] - last[0]) >= 120 or abs(size[1] - last[1]) >= 120:
            self._begin_resize_transition()

    def _begin_resize_transition(self) -> None:
        self._resize_transition_active = True
        if getattr(self, "_resize_finish_job", None) is not None:
            try:
                self.root.after_cancel(self._resize_finish_job)
            except Exception:
                pass
        # 立即隐藏正在被 Windows 拉伸的旧像素；尺寸稳定后再一次性重排并淡入。
        self._cancel_fade()
        self._page_transition_busy = False
        self._pending_page = None
        self._set_window_alpha(0.0)
        try:
            self._resize_finish_job = self.root.after(45, self._finish_resize_transition)
        except Exception:
            self._resize_finish_job = None

    def _finish_resize_transition(self) -> None:
        self._resize_finish_job = None
        try:
            for attr in ("_page_layout_job", "_sidebar_redraw_job", "_page_bg_job"):
                job = getattr(self, attr, None)
                if job is not None:
                    try:
                        self.root.after_cancel(job)
                    except Exception:
                        pass
                    setattr(self, attr, None)
            self.root.update_idletasks()
            if hasattr(self, "page_viewport"):
                self._layout_active_page()
            self.root.update_idletasks()
            self._redraw_wallpapers()
        except Exception:
            pass
        finally:
            self._resize_transition_active = False
            self._fade_window(1.0, 115, None)

    def _show_page_immediate(self, name: str) -> None:
        if name not in self.pages:
            return
        self.active_page = name
        page = self.pages[name]
        viewport = self.page_viewport
        try:
            if getattr(self, "_page_bg_job", None) is not None:
                try:
                    self.root.after_cancel(self._page_bg_job)
                except Exception:
                    pass
                self._page_bg_job = None
            # 先把旧页面换下，再把新页面尺寸、背景、卡片底图全部画好后才返回事件循环，
            # 避免切换时出现“旧面板还留在屏幕上”的半帧。
            viewport.itemconfigure(self._page_window, window=page)
            viewport.yview_moveto(0)
            vw = max(1, viewport.winfo_width())
            vh = max(1, viewport.winfo_height())
            viewport.itemconfigure(self._page_window, width=vw, height=vh)
            self.root.update_idletasks()
            self._layout_active_page()
            self.root.update_idletasks()
            self._draw_page_background(page)
            if getattr(self, "_page_bg_job", None) is not None:
                try:
                    self.root.after_cancel(self._page_bg_job)
                except Exception:
                    pass
                self._page_bg_job = None
            for card in getattr(self, "_cards", []):
                if card.master is page and card.winfo_exists():
                    card.refresh()
            self._draw_sidebar()
        except Exception:
            pass

    def _build_currency_page(self, page) -> None:
        # 直接以 Canvas 作为网格容器，让卡片之间的留白显示页面背景图。
        compact = getattr(self, "_compact_layout", False)
        left = self._card(page)
        right = self._card(page)
        log_card = self._card(page)
        footer_min = max(30, int(round(30 * _FONT_SCALE / 1.3)))
        if compact:
            # 大字号：单列堆叠，给文字足够宽度；页面通过视口上下滚动。
            page.grid_columnconfigure(0, weight=1)
            page.grid_columnconfigure(1, weight=0)
            for row in range(4):
                page.grid_rowconfigure(row, weight=0)
            left.grid(row=0, column=0, columnspan=2, sticky="ew", padx=24, pady=(10, 0))
            right.grid(row=1, column=0, columnspan=2, sticky="ew", padx=24, pady=(10, 0))
            log_card.grid(row=2, column=0, columnspan=2, sticky="ew", padx=24, pady=(10, 0))
            page.grid_rowconfigure(3, weight=0, minsize=footer_min)
        else:
            page.grid_columnconfigure(0, weight=3, uniform="cols")
            page.grid_columnconfigure(1, weight=2, uniform="cols")
            page.grid_rowconfigure(0, weight=0)
            page.grid_rowconfigure(1, weight=1)
            page.grid_rowconfigure(2, weight=0)
            left.grid(row=0, column=0, sticky="nsew", padx=(24, 12), pady=(10, 0))
            right.grid(row=0, column=1, sticky="nsew", padx=(0, 24), pady=(10, 0))
            log_card.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=24, pady=(10, 0))
            page.grid_rowconfigure(2, weight=0, minsize=footer_min)
        self._build_left(left.content)
        self._build_right(right.content)
        self._build_log(log_card.content)
        self._currency_cards = {"left": left, "right": right, "log": log_card, "footer_min": footer_min}

    def _draw_header(self, event=None) -> None:
        if getattr(self, "header", None) is None:
            return
        canvas = self.header
        width = max(1, canvas.winfo_width())
        height = getattr(self, "header_height_effective", HEADER_HEIGHT)
        canvas.delete("all")
        # 头图：主题渐变；有壁纸时使用同一张全窗壁纸的顶部区域。
        gradient = _header_gradient_image(width, height, _CURRENT_THEME_MODE)
        merged = self._wallpaper_crop(getattr(self, "sidebar_width_effective", SIDEBAR_WIDTH), 0, width, height, BG)
        if merged is not None:
            # 很薄的渐变罩只用于标题可读性，仍与页面/侧栏是同一张连续图片。
            merged = Image.blend(merged, gradient, 0.18)
        else:
            merged = gradient
        try:
            photo = ImageTk.PhotoImage(merged)
            self._header_bg_photo = photo
            canvas.create_image(0, 0, image=photo, anchor="nw", tags="header_bg")
        except Exception:
            pass

        # 星点
        for fx, fy, radius, color in [
            (0.57, 0.24, 1.1, "#7F98CA"), (0.67, 0.19, 1.5, "#8EA8D7"),
            (0.76, 0.36, 1.0, "#8EA8D7"), (0.90, 0.17, 1.2, "#7F98CA"),
            (0.95, 0.38, 1.6, "#6F8FC7"), (0.62, 0.70, 1.0, "#6C86B9"),
        ]:
            x, y = width * fx, height * fy
            canvas.create_oval(x - radius, y - radius, x + radius, y + radius, fill=_theme_color(color), outline="")

        # 右侧轨道弧
        rx = width * 0.79
        canvas.create_arc(rx - 140, -108, rx + 140, 95, start=224, extent=92, style="arc", outline=_theme_color("#28437A"), width=2)
        canvas.create_arc(rx - 95, -55, rx + 95, 100, start=-78, extent=176, style="arc", outline=_theme_color("#3A5AA4"), width=1)
        canvas.create_oval(rx + 23, 5, rx + 29, 11, fill=GOLD, outline="")
        canvas.create_oval(rx - 56, 42, rx - 50, 48, fill=CYAN, outline="")
        # 工作台面板只保留文字：不再在顶栏重复绘制工具图标，避免和侧栏品牌区冲突。
        hero_meta = {
            "currency": ("LOCAL OCR  /  HUMANIZED INPUT", "货币战争", "投资环境 × 词缀刷取工作台"),
            "account": ("ACCOUNT WORKBENCH  /  MIYOUSHE LOGIN", "账号工作台", "米游社登录 · 角色 · 光锥 · 遗器"),
            "rotation": ("TEAM ROTATION  /  CONCEPT", "排轴工作台", "Q 版桌宠 · 实战排轴建议 · 规划中"),
        }
        eyebrow, title, subtitle = hero_meta.get(self.active_page, hero_meta["currency"])
        fs = lambda size: max(7, int(round(size * _FONT_SCALE)))
        title_y = getattr(self, "header_title_y", 26)
        subtitle_y = getattr(self, "header_subtitle_y", 70)
        canvas.create_text(28, 10, text=eyebrow, anchor="nw", fill=_theme_color("#789DD5"), font=("Segoe UI", fs(8), "bold"))
        canvas.create_text(26, title_y, text=title, anchor="nw", fill=TEXT, font=("Microsoft YaHei UI", fs(26), "bold"))
        canvas.create_text(30, subtitle_y, text=subtitle, anchor="nw", fill=_theme_color("#ADC2E8"), font=("Microsoft YaHei UI", fs(10)))
        canvas.create_text(width - 28, 18, text="非官方工具", anchor="ne", fill=GOLD, font=("Microsoft YaHei UI", fs(9), "bold"))
        canvas.create_text(width - 28, 40, text=f"v{APP_VERSION}", anchor="ne", fill=_theme_color("#7D93B8"), font=("Segoe UI", fs(9)))
        canvas.create_line(0, height - 1, width, height - 1, fill=_theme_color("#1B3154"), width=2)
        canvas.create_line(0, height - 1, min(440, width), height - 1, fill=ACCENT, width=2)

    # ------------------------------------------------------------------ 左卡片
    def _build_left(self, card) -> None:
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=20, pady=12)
        self._section_header(inner, "01", "刷取目标", "MODE / TARGETS")

        self._field_label(inner, "刷取模式")
        self.mode_control = ctk.CTkSegmentedButton(
            inner,
            values=[MODE_LABELS[k] for k in (MODE_ENV, MODE_AFFIX, MODE_BOTH)],
            variable=self.mode_label_var,
            command=self._on_mode_clicked,
            height=34,
            corner_radius=12,
            fg_color="#0A1222",
            selected_color=ACCENT,
            selected_hover_color=ACCENT_HOVER,
            unselected_color="#0A1222",
            unselected_hover_color="#1A2C4A",
            text_color=TEXT,
            text_color_disabled="#566989",
            font=ctk.CTkFont(family="Microsoft YaHei UI", size=10, weight="bold"),
        )
        self.mode_control.pack(fill="x", pady=(0, 6))
        self.mode_hint = ctk.CTkLabel(
            inner, text=MODE_HINTS[MODE_ENV], font=self.font_small, text_color=MUTED, justify="left", wraplength=590, anchor="w"
        )
        self.mode_hint.pack(fill="x", pady=(0, 8))
        self._divider(inner)

        self._field_label(inner, "目标投资环境")
        self.target_box = ctk.CTkComboBox(
            inner,
            variable=self.target_var,
            values=ENVIRONMENTS,
            height=36,
            corner_radius=12,
            fg_color=FIELD,
            border_color=BORDER,
            border_width=1,
            button_color="#172A4A",
            button_hover_color="#25416C",
            dropdown_fg_color="#0C182C",
            dropdown_hover_color="#1B3154",
            dropdown_text_color=TEXT,
            text_color=TEXT,
            dropdown_font=self.font_body,
            font=self.font_body,
        )
        self.target_box.pack(fill="x", pady=(0, 8))
        self._divider(inner)

        head = ctk.CTkFrame(inner, fg_color="transparent")
        head.pack(fill="x", pady=(0, 3))
        ctk.CTkLabel(head, text="规避词缀", font=self.font_label, text_color=MUTED).pack(side="left")
        ctk.CTkLabel(head, textvariable=self.affix_count_var, font=self.font_small, text_color=ACCENT).pack(side="left", padx=(8, 0))
        ctk.CTkLabel(head, text="出现任意一条即重开", font=self.font_small, text_color=DIM).pack(side="right")

        input_row = ctk.CTkFrame(inner, fg_color="transparent")
        input_row.pack(fill="x", pady=(0, 4))
        self.affix_box = ctk.CTkComboBox(
            input_row,
            variable=self.affix_input_var,
            values=AFFIXES,
            height=34,
            corner_radius=12,
            fg_color=FIELD,
            border_color=BORDER,
            border_width=1,
            button_color="#172A4A",
            button_hover_color="#25416C",
            dropdown_fg_color="#0C182C",
            dropdown_hover_color="#1B3154",
            dropdown_text_color=TEXT,
            text_color=TEXT,
            dropdown_font=self.font_body,
            font=self.font_body,
        )
        self.affix_box.pack(side="left", fill="x", expand=True)
        try:
            self.affix_box._entry.bind("<Return>", lambda _e: self._add_affix())
        except Exception:
            pass
        self.add_affix_btn = ctk.CTkButton(
            input_row,
            text="＋ 添加",
            command=self._add_affix,
            width=82,
            height=34,
            corner_radius=12,
            fg_color="#1B3760",
            hover_color="#28518B",
            text_color="#DCEBFF",
            font=self.font_small,
        )
        self.add_affix_btn.pack(side="left", padx=(8, 0))

        # 固定高度的滚动芯片区（CTkScrollableFrame 会按内容撑高，这里自绘容器）。
        self.chip_wrap = ctk.CTkFrame(
            inner, height=74, corner_radius=14, fg_color=FIELD, border_width=1, border_color=BORDER
        )
        self.chip_wrap.pack(fill="x", pady=(4, 6))
        self.chip_wrap.pack_propagate(False)
        self.chip_canvas = tk.Canvas(self.chip_wrap, bg=FIELD, highlightthickness=0, bd=0, yscrollincrement=22)
        self.chip_canvas.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=6)
        self.chip_scroll = ctk.CTkScrollbar(
            self.chip_wrap, command=self.chip_canvas.yview, fg_color=FIELD,
            button_color="#2A426A", button_hover_color="#3B5F97",
        )
        self.chip_scroll.pack(side="right", fill="y", padx=(0, 4), pady=4)
        self.chip_canvas.configure(yscrollcommand=self.chip_scroll.set)
        self.chip_inner = tk.Frame(self.chip_canvas, bg=FIELD)
        self.chip_inner.grid_columnconfigure(0, weight=1)
        self.chip_inner.grid_columnconfigure(1, weight=1)
        self.chip_window = self.chip_canvas.create_window((0, 0), window=self.chip_inner, anchor="nw")
        self.chip_inner.bind("<Configure>", lambda _e: self.chip_canvas.configure(scrollregion=self.chip_canvas.bbox("all")))
        self.chip_canvas.bind("<Configure>", lambda e: self.chip_canvas.itemconfigure(self.chip_window, width=e.width))
        self.chip_canvas.bind("<MouseWheel>", self._on_chip_wheel)
        self.chip_inner.bind("<MouseWheel>", self._on_chip_wheel)

        bottom = ctk.CTkFrame(inner, fg_color="transparent")
        bottom.pack(fill="x", pady=(1, 0))
        self.clear_affix_btn = ctk.CTkButton(
            bottom, text="清空", command=self._clear_affixes, width=56, height=24, corner_radius=9,
            fg_color="transparent", border_width=1, border_color=BORDER, hover_color="#172B49",
            text_color=MUTED, font=self.font_small,
        )
        self.clear_affix_btn.pack(side="left")
        ctk.CTkLabel(
            bottom, text="可选内置词缀，或输入自定义 / 逗号顿号批量添加", font=self.font_tiny, text_color=DIM
        ).pack(side="left", padx=(10, 0))

        self._refresh_affix_chips()
        self._bind_selector_wheels()

    # ------------------------------------------------------------------ 右卡片
    def _build_right(self, card) -> None:
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=20, pady=12)
        self._section_header(inner, "02", "运行控制", "SAFE PACED FARMING")

        status_panel = ctk.CTkFrame(inner, corner_radius=16, fg_color=SURFACE_2, border_width=1, border_color=BORDER_SOFT)
        status_panel.pack(fill="x", pady=(0, 8))
        status_head = ctk.CTkFrame(status_panel, fg_color="transparent")
        status_head.pack(anchor="w", padx=14, pady=(8, 0))
        self.status_dot = ctk.CTkLabel(status_head, text="●", font=ctk.CTkFont(family="Segoe UI", size=9), text_color=ACCENT)
        self.status_dot.pack(side="left")
        ctk.CTkLabel(status_head, text="当前状态", font=self.font_tiny, text_color=DIM).pack(side="left", padx=(5, 0))
        self.status_label = ctk.CTkLabel(
            status_panel, textvariable=self.status_var, font=self.font_status, text_color=ACCENT,
            anchor="w", justify="left", wraplength=290,
        )
        self.status_label.pack(anchor="w", padx=14, pady=(1, 8))

        self.start_btn = ctk.CTkButton(
            inner, text="开始自动刷取", command=self._start, height=44, corner_radius=14,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color=ON_ACCENT, font=self.font_start,
        )
        self.start_btn.pack(fill="x", pady=(0, 6))

        actions = ctk.CTkFrame(inner, fg_color="transparent")
        actions.pack(fill="x", pady=(0, 8))
        actions.grid_columnconfigure(0, weight=2)
        actions.grid_columnconfigure(1, weight=1)
        actions.grid_columnconfigure(2, weight=1)
        self.stop_btn = ctk.CTkButton(
            actions, text="停止  F8", command=self._stop, height=30, corner_radius=10,
            fg_color="#2B1828", hover_color="#3B2135", text_color="#FFB4C0", font=self.font_small,
            state="disabled",
        )
        self.stop_btn.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self.diag_btn = ctk.CTkButton(
            actions, text="诊断画面", command=self._diagnose, height=30, corner_radius=10,
            fg_color="#162842", hover_color="#223B60", text_color="#CFDEF5", font=self.font_small,
        )
        self.diag_btn.grid(row=0, column=1, sticky="ew", padx=(0, 5))
        self.log_btn = ctk.CTkButton(
            actions, text="日志", command=self._open_logs, height=30, corner_radius=10,
            fg_color="#162842", hover_color="#223B60", text_color="#CFDEF5", font=self.font_small,
        )
        self.log_btn.grid(row=0, column=2, sticky="ew")

        self._divider(inner)
        ctk.CTkLabel(inner, text="行为开关", font=self.font_label, text_color=MUTED).pack(anchor="w", pady=(0, 4))

        self.override_row = ToggleRow(
            inner, "目标环境优先", "出现目标环境时忽略词缀命中；默认关闭。", self.override_var
        )
        self.override_row.pack(fill="x", pady=(0, 7))
        self.auto_row = ToggleRow(inner, "命中后自动点击目标卡", "命中后只点目标卡，不点确认。", self.auto_select_var)
        self.auto_row.pack(fill="x", pady=(0, 7))
        self.rest_row = ToggleRow(inner, "安全休息", "每 6~11 轮随机休息 20~60 秒。", self.rest_var)
        self.rest_row.pack(fill="x", pady=(0, 2))

    def _build_log(self, card) -> None:
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=20, pady=(9, 5))
        ctk.CTkLabel(top, text="03", font=self.font_eyebrow, text_color=ACCENT, width=24, anchor="w").pack(side="left")
        ctk.CTkLabel(top, text="运行日志", font=self.font_section, text_color=TEXT).pack(side="left", padx=(2, 0))
        ctk.CTkLabel(top, text="LOCAL OCR  /  LIVE LOG", font=self.font_eyebrow, text_color=DIM).pack(side="right")

        self.log_text = ctk.CTkTextbox(
            card,
            height=145,
            corner_radius=14,
            border_width=1,
            border_color=BORDER_SOFT,
            fg_color=FIELD,
            text_color="#C9D9F1",
            font=self.font_mono,
            wrap="word",
            state="disabled",
            activate_scrollbars=True,
            scrollbar_button_color="#2A426A",
            scrollbar_button_hover_color="#3B5F97",
        )
        self.log_text.pack(fill="both", expand=True, padx=20, pady=(0, 12))
        self.log_text.tag_config("success", foreground=SUCCESS)
        self.log_text.tag_config("error", foreground=DANGER)
        self.log_text.tag_config("warn", foreground=GOLD)
        self.log_text.tag_config("muted", foreground=MUTED)
        self.log_text.tag_config("accent", foreground=ACCENT)

    # ------------------------------------------------------------------ 账号工作台
    def _build_account_page(self, page) -> None:
        # 直接用页面 Canvas 作为网格容器；绑卡与左右卡片之间留白显示背景图。
        compact = getattr(self, "_compact_layout", False)
        page.grid_rowconfigure(0, weight=0)
        if compact:
            page.grid_columnconfigure(0, weight=1)
            page.grid_columnconfigure(1, weight=0)
            page.grid_rowconfigure(1, weight=0)
            page.grid_rowconfigure(2, weight=0)
        else:
            page.grid_columnconfigure(0, weight=0, minsize=270)
            page.grid_columnconfigure(1, weight=1)
            page.grid_rowconfigure(1, weight=1)
        # 顶部登录条：米游社扫码，不输入密码；会话由 miyoushe.py 用 DPAPI 保存。
        bind_card = self._card(page)
        bind_card.grid(row=0, column=0, columnspan=2, sticky="ew", padx=24, pady=(10, 0))
        inner = ctk.CTkFrame(bind_card.content, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=11)

        top = ctk.CTkFrame(inner, fg_color="transparent")
        top.pack(fill="x", pady=(0, 5))
        ctk.CTkLabel(top, text="米游社账号", font=self.font_card_title, text_color=TEXT).pack(side="left")
        ctk.CTkLabel(top, textvariable=self.account_summary_var, font=self.font_small, text_color=ACCENT).pack(side="right")

        # 未登录：扫码登录 + 离线导入。
        self.miyoushe_guest_row = ctk.CTkFrame(inner, fg_color="transparent")
        self.miyoushe_guest_row.pack(fill="x")
        ctk.CTkLabel(
            self.miyoushe_guest_row, text="扫码登录后读取账号绑定的全部星铁角色战绩", font=self.font_small, text_color=MUTED,
        ).pack(side="left")
        self.miyoushe_login_btn = ctk.CTkButton(
            self.miyoushe_guest_row, text="米游社扫码登录", command=self._start_miyoushe_login,
            width=144, height=34, corner_radius=11, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=ON_ACCENT, font=self.font_small,
        )
        self.miyoushe_login_btn.pack(side="left", padx=(14, 0))
        self.account_import_btn = ctk.CTkButton(
            self.miyoushe_guest_row, text="导入 JSON", command=self._import_account_json,
            width=88, height=34, corner_radius=11, fg_color="#162842", hover_color="#223B60",
            text_color="#CFDEF5", font=self.font_small,
        )
        self.account_import_btn.pack(side="left", padx=(6, 0))

        # 已登录：角色选择 + 刷新 / 重新扫码 / 退出。
        self.miyoushe_user_row = ctk.CTkFrame(inner, fg_color="transparent")
        ctk.CTkLabel(self.miyoushe_user_row, text="游戏角色", font=self.font_small, text_color=MUTED).pack(side="left", padx=(0, 7))
        self.miyoushe_role_var = tk.StringVar(value="正在读取角色...")
        self.miyoushe_role_box = ctk.CTkComboBox(
            self.miyoushe_user_row, variable=self.miyoushe_role_var, values=["正在读取角色..."],
            command=self._on_miyoushe_role_change, width=300, height=34, corner_radius=11,
            fg_color=FIELD, border_color=BORDER, border_width=1, text_color=TEXT, button_color="#1A3154",
            button_hover_color="#284B7A", dropdown_fg_color="#0B1528", dropdown_text_color=TEXT,
            dropdown_hover_color="#1A3154", font=self.font_small, state="readonly",
        )
        self.miyoushe_role_box.pack(side="left")
        self.miyoushe_refresh_btn = ctk.CTkButton(
            self.miyoushe_user_row, text="刷新战绩", command=self._refresh_account, width=86, height=34,
            corner_radius=11, fg_color="#162842", hover_color="#223B60", text_color="#CFDEF5", font=self.font_small,
        )
        self.miyoushe_refresh_btn.pack(side="left", padx=(7, 0))
        self.miyoushe_relogin_btn = ctk.CTkButton(
            self.miyoushe_user_row, text="重新扫码", command=self._start_miyoushe_login, width=86, height=34,
            corner_radius=11, fg_color="#162842", hover_color="#223B60", text_color="#CFDEF5", font=self.font_small,
        )
        self.miyoushe_relogin_btn.pack(side="left", padx=(6, 0))
        self.miyoushe_logout_btn = ctk.CTkButton(
            self.miyoushe_user_row, text="退出登录", command=self._miyoushe_logout, width=82, height=34,
            corner_radius=11, fg_color="transparent", hover_color="#2B1828", border_width=1,
            border_color=BORDER, text_color="#D4A6B1", font=self.font_small,
        )
        self.miyoushe_logout_btn.pack(side="left", padx=(6, 0))

        self._account_buttons = [
            self.miyoushe_login_btn, self.miyoushe_refresh_btn, self.account_import_btn,
            self.miyoushe_relogin_btn, self.miyoushe_logout_btn,
        ]

        ctk.CTkLabel(
            inner, textvariable=self.account_status_var, font=self.font_tiny, text_color=DIM, anchor="w",
            justify="left", wraplength=1020,
        ).pack(anchor="w", pady=(5, 0))

        # 左侧角色列表 + 右侧角色详情，直接排在页面 Canvas 上。
        char_card = self._card(page)
        if compact:
            char_card.grid(row=1, column=0, columnspan=2, sticky="ew", padx=24, pady=(10, 0))
        else:
            char_card.grid(row=1, column=0, sticky="nsew", padx=(24, 12), pady=(10, 10))
        char_top = ctk.CTkFrame(char_card.content, fg_color="transparent")
        char_top.pack(fill="x", padx=16, pady=(13, 7))
        ctk.CTkLabel(char_top, text="角色列表", font=self.font_section, text_color=TEXT).pack(side="left")
        self.account_char_count_var = tk.StringVar(value="0")
        ctk.CTkLabel(char_top, textvariable=self.account_char_count_var, font=self.font_small, text_color=ACCENT).pack(side="right")
        self.account_list = ctk.CTkScrollableFrame(
            char_card.content, height=500, fg_color="transparent", corner_radius=0, scrollbar_button_color="#2A426A",
            scrollbar_button_hover_color="#3B5F97",
        )
        self.account_list.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        detail_card = self._card(page)
        if compact:
            detail_card.grid(row=2, column=0, columnspan=2, sticky="ew", padx=24, pady=(10, 10))
        else:
            detail_card.grid(row=1, column=1, sticky="nsew", padx=(0, 24), pady=(10, 10))
        detail_top = ctk.CTkFrame(detail_card.content, fg_color="transparent")
        detail_top.pack(fill="x", padx=18, pady=(13, 5))
        ctk.CTkLabel(detail_top, text="角色详情", font=self.font_section, text_color=TEXT).pack(side="left")
        ctk.CTkLabel(detail_top, text="BUILD  /  RELICS", font=self.font_eyebrow, text_color=DIM).pack(side="right")
        self.account_detail = ctk.CTkScrollableFrame(
            detail_card.content, fg_color="transparent", corner_radius=0, scrollbar_button_color="#2A426A",
            scrollbar_button_hover_color="#3B5F97",
        )
        self.account_detail.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        self._account_cards = {"bind": bind_card, "char": char_card, "detail": detail_card}
        self.account_status_var.set("使用米游社 App 扫码登录；不输入账号密码，不直接登录游戏。")
        self._refresh_account_ui()
        self._update_miyoushe_controls()

    def _space_count(self, profile: dict, keys: tuple[str, ...]) -> str:
        space = profile.get("space") or {}
        for key in keys:
            value = space.get(key)
            if value not in (None, ""):
                return str(value)
        return "—"

    def _load_cached_account(self) -> None:
        cached = load_cache()
        if not cached:
            return
        uid = str(cached.get("uid") or "")
        if self.account_uid and uid != self.account_uid:
            return
        try:
            profile = parse_profile(cached["payload"], uid)
        except Exception:
            return
        self.account_uid = uid
        self.account_uid_var.set(uid)
        self.account_region = str(profile.get("region") or self.account_region or "")
        self.account_profile = profile
        if "米游社" in str(profile.get("source") or ""):
            self.account_status_var.set("已读取本地缓存（米游社战绩）；点击“刷新战绩”可更新全部角色数据。")
        else:
            self.account_status_var.set("已读取本地缓存（MiHoMo 公共展示）；点击米游社扫码登录可读取全部角色。")
        self._refresh_account_ui()
        self._update_miyoushe_controls()

    def _set_account_loading(self, loading: bool) -> None:
        self.account_loading = bool(loading)
        for button in self._account_buttons:
            button.configure(state="disabled" if loading else "normal")
        if hasattr(self, "miyoushe_role_box"):
            self.miyoushe_role_box.configure(state="disabled" if loading else "readonly")

    def _update_miyoushe_controls(self) -> None:
        """按登录状态切换登录条里的两组控件，不重建控件。"""
        logged_in = bool(self.miyoushe_session)
        if logged_in:
            self.miyoushe_guest_row.pack_forget()
            self.miyoushe_user_row.pack(fill="x")
            if self.miyoushe_roles:
                labels = [self._role_label(role) for role in self.miyoushe_roles]
                self.miyoushe_role_box.configure(values=labels)
                current = self.miyoushe_current_role
                if current:
                    self.miyoushe_role_var.set(self._role_label(current))
            elif not self.account_loading:
                self.miyoushe_role_box.configure(values=["正在读取角色..."])
                self.miyoushe_role_var.set("正在读取角色...")
        else:
            self.miyoushe_user_row.pack_forget()
            self.miyoushe_guest_row.pack(fill="x")

    @staticmethod
    def _role_label(role: dict) -> str:
        return f"{role.get('nickname') or '未命名'} · {role.get('region_name') or role.get('region') or ''} · {role.get('uid') or ''}"

    def _start_miyoushe_login(self) -> None:
        if self.account_loading:
            return
        if self._miyoushe_qr_window is not None and self._miyoushe_qr_window.winfo_exists():
            try:
                self._miyoushe_qr_window.lift()
                self._miyoushe_qr_window.focus_force()
            except Exception:
                pass
            return
        self.miyoushe_login_seq += 1
        token = self.miyoushe_login_seq
        self._miyoushe_login_active = True
        stop_event = threading.Event()
        self._miyoushe_qr_stop = stop_event
        self._open_miyoushe_qr_window()
        self._miyoushe_qr_thread = threading.Thread(
            target=self._miyoushe_login_worker, args=(token, stop_event), daemon=True
        )
        self._miyoushe_qr_thread.start()

    def _open_miyoushe_qr_window(self) -> None:
        window = ctk.CTkToplevel(self.root)
        window.title("米游社扫码登录")
        window.geometry("420x560")
        window.minsize(420, 560)
        window.configure(fg_color=BG)
        window.transient(self.root)
        window.protocol("WM_DELETE_WINDOW", self._cancel_miyoushe_login)
        try:
            window.after(60, window.grab_set)
            window.after(90, lambda: self._apply_dark_titlebar(window))
            self.root.update_idletasks()
            x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - 420) // 2)
            y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - 560) // 2)
            window.geometry(f"420x560+{x}+{y}")
        except Exception:
            pass
        self._miyoushe_qr_window = window
        card = ctk.CTkFrame(window, fg_color=SURFACE, border_width=1, border_color=BORDER, corner_radius=22)
        card.pack(fill="both", expand=True, padx=18, pady=18)
        ctk.CTkLabel(card, text="米游社扫码登录", font=ctk.CTkFont(family="Microsoft YaHei UI", size=20, weight="bold"), text_color=TEXT).pack(pady=(22, 3))
        ctk.CTkLabel(
            card, text="打开米游社 App → 我的 → 扫一扫，扫码并在手机上确认", font=self.font_tiny, text_color=MUTED,
        ).pack()
        qr_box = ctk.CTkFrame(card, width=246, height=246, fg_color="#FFFFFF", corner_radius=14)
        qr_box.pack(padx=24, pady=(15, 8))
        qr_box.pack_propagate(False)
        self._miyoushe_qr_image = None
        self._miyoushe_qr_image_label = ctk.CTkLabel(qr_box, text="正在生成二维码...", text_color="#13213A", font=self.font_small)
        self._miyoushe_qr_image_label.pack(expand=True)
        self._miyoushe_qr_status_var = tk.StringVar(value="正在生成二维码，请稍候...")
        ctk.CTkLabel(card, textvariable=self._miyoushe_qr_status_var, font=self.font_small, text_color="#B9CCE8", wraplength=350, justify="center").pack(padx=18)
        ctk.CTkButton(
            card, text="取消登录", command=self._cancel_miyoushe_login, width=120, height=34, corner_radius=11,
            fg_color="#162842", hover_color="#223B60", text_color="#CFDEF5", font=self.font_small,
        ).pack(pady=(14, 0))

    def _miyoushe_login_worker(self, token: int, stop_event: threading.Event) -> None:
        try:
            qr = QRLogin()
            info = qr.create()
            self.queue.put(("miyoushe_qr", token, info.get("url") or ""))
            while not stop_event.is_set():
                expire_at = info.get("expire_at") or 0
                if expire_at and time.time() >= expire_at:
                    raise MiyousheError("二维码已失效，请关闭后重新生成。")
                if stop_event.wait(1.25):
                    return
                result = qr.poll()
                status = result.get("status")
                if status == "Scanned":
                    self.queue.put(("miyoushe_qr_status", token, "已扫码，请在米游社 App 中确认登录。"))
                elif status == "Confirmed":
                    if stop_event.is_set():
                        return
                    save_session(result["cookies"], qr.device_id)
                    self.queue.put(("miyoushe_login_ok", token, result["cookies"], qr.device_id))
                    return
        except Exception as exc:
            if not stop_event.is_set():
                self.queue.put(("miyoushe_login_error", token, str(exc)))

    def _cancel_miyoushe_login(self) -> None:
        self._miyoushe_login_active = False
        self.miyoushe_login_seq += 1
        if self._miyoushe_qr_stop is not None:
            self._miyoushe_qr_stop.set()
        window = self._miyoushe_qr_window
        self._miyoushe_qr_window = None
        if window is not None:
            try:
                window.destroy()
            except Exception:
                pass

    def _close_miyoushe_qr_window(self) -> None:
        self._miyoushe_login_active = False
        if self._miyoushe_qr_stop is not None:
            self._miyoushe_qr_stop.set()
        window = self._miyoushe_qr_window
        self._miyoushe_qr_window = None
        if window is not None:
            try:
                window.destroy()
            except Exception:
                pass

    def _on_miyoushe_login_success(self, cookies: dict, device_id: str) -> None:
        self._close_miyoushe_qr_window()
        self.miyoushe_session = {"cookies": cookies, "device_id": device_id}
        self._miyoushe_prefer_refresh = True
        self.miyoushe_roles = []
        self.miyoushe_current_role = None
        self.account_loading = False
        self.account_status_var.set("米游社已登录；正在读取账号绑定的星铁角色...")
        self.account_summary_var.set("已登录米游社")
        self._update_miyoushe_controls()
        self._request_miyoushe_roles()

    def _request_miyoushe_roles(self) -> None:
        session = self.miyoushe_session
        if not session:
            return
        self.miyoushe_op_seq += 1
        token = self.miyoushe_op_seq
        self._set_account_loading(True)
        self._miyoushe_roles_token = token
        self._miyoushe_session_token = token
        threading.Thread(target=self._miyoushe_roles_worker, args=(session, token), daemon=True).start()

    def _miyoushe_roles_worker(self, session: dict, token: int) -> None:
        try:
            roles = get_roles(session)
            self.queue.put(("miyoushe_roles", token, roles))
        except Exception as exc:
            self.queue.put(("miyoushe_roles_error", token, str(exc)))

    def _on_miyoushe_role_change(self, choice: str) -> None:
        for role in self.miyoushe_roles:
            if self._role_label(role) == choice:
                self._load_miyoushe_role(role)
                return

    def _load_miyoushe_role(self, role: dict) -> None:
        session = self.miyoushe_session
        if not session or self.account_loading:
            return
        self._miyoushe_prefer_refresh = False
        self.miyoushe_op_seq += 1
        token = self.miyoushe_op_seq
        self._miyoushe_session_token = token
        self.miyoushe_current_role = role
        self.account_uid = str(role.get("uid") or "")
        self.account_region = str(role.get("region") or "")
        self.account_uid_var.set(self.account_uid)
        self._save_settings()
        self._set_account_loading(True)
        self.miyoushe_role_var.set(self._role_label(role))
        self.account_status_var.set(f"正在读取米游社战绩：{role.get('nickname') or ''}（{self.account_uid}）...")
        threading.Thread(target=self._miyoushe_profile_worker, args=(session, role, token), daemon=True).start()

    def _miyoushe_profile_worker(self, session: dict, role: dict, token: int) -> None:
        try:
            raw = fetch_avatar_info(session, str(role.get("uid") or ""), str(role.get("region") or ""))
            payload = build_miyoushe_profile_payload(raw, role)
            profile = parse_profile(payload, str(role.get("uid") or ""))
            save_cache(str(role.get("uid") or ""), payload)
            self.queue.put(("miyoushe_profile_loaded", token, profile))
        except Exception as exc:
            self.queue.put(("miyoushe_profile_error", token, str(exc)))

    def _refresh_account(self) -> None:
        if self.account_loading:
            return
        role = self.miyoushe_current_role
        if not self.miyoushe_session or not role:
            messagebox.showinfo("账号工作台", "请先点击“米游社扫码登录”。")
            return
        self._load_miyoushe_role(role)

    def _miyoushe_logout(self) -> None:
        if self.account_loading:
            return
        if not self.miyoushe_session and not self.account_profile:
            return
        if not messagebox.askyesno("退出登录", "退出会清除本机保存的米游社会话和角色缓存，确定吗？"):
            return
        self.miyoushe_session = None
        self.miyoushe_roles = []
        self.miyoushe_current_role = None
        self.account_profile = None
        self.account_uid = ""
        self.account_region = ""
        self.account_uid_var.set("")
        clear_session()
        clear_cache()
        self._save_settings()
        self.account_status_var.set("已退出米游社登录。使用米游社 App 扫码登录；不输入账号密码。")
        self._update_miyoushe_controls()
        self._refresh_account_ui()

    def _handle_miyoushe_error(self, text: str, context: str) -> None:
        self._set_account_loading(False)
        risk_blocked = any(code in text for code in ("10035", "5003", "10041", "1034"))
        expired = "登录状态已失效" in text or "重新扫码" in text
        if self.account_profile:
            # 米游社临时风控/刷新失败时保留已有缓存，不把角色列表和详情清空。
            self._refresh_account_ui()
            self.account_status_var.set(f"当前显示本地缓存；{context}暂时失败：{text}")
        else:
            self.account_status_var.set(f"{context}失败：{text}")
        if expired:
            self.miyoushe_session = None
            self.miyoushe_roles = []
            self.miyoushe_current_role = None
            clear_session()
            self._update_miyoushe_controls()
            if self.account_profile:
                self._refresh_account_ui()
            else:
                self.account_summary_var.set("未登录")
            messagebox.showwarning("米游社账号", text)
        elif risk_blocked and self.account_profile:
            # 有缓存时只更新卡片内的状态文字，不弹阻塞对话框；稍后可直接点“刷新战绩”。
            pass
        else:
            messagebox.showwarning("米游社账号", text)

    def _import_account_json(self) -> None:
        if self.account_loading:
            return
        path = filedialog.askopenfilename(
            title="选择账号数据 JSON（MiHoMo 解析 / 本工具缓存 / 米游社原始战绩）",
            filetypes=[("JSON 文件", "*.json"), ("所有文件", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.loads(handle.read())
            payload = data.get("payload") if isinstance(data, dict) and isinstance(data.get("payload"), dict) else data
            player = payload.get("player") if isinstance(payload, dict) else {}
            wrapped_uid = data.get("uid") if isinstance(data, dict) else ""
            uid = str((player or {}).get("uid") or wrapped_uid or self.account_uid or self.account_uid_var.get().strip())
            if isinstance(payload, dict) and isinstance(payload.get("avatar_list"), list):
                # 原始米游社战绩 data（无 player 信息）：使用当前角色或导入文件的 UID。
                role = self.miyoushe_current_role or {
                    "uid": uid, "nickname": "导入账号", "level": 0,
                    "region": self.account_region, "region_name": "",
                }
                payload = build_miyoushe_profile_payload(payload, role, uid)
            profile = parse_profile(payload, uid)
        except Exception as exc:
            messagebox.showerror("导入失败", f"不是有效的账号 JSON：{exc}")
            return
        self.account_uid = uid
        self.account_uid_var.set(uid)
        self.account_region = str(profile.get("region") or self.account_region or "")
        self.account_profile = profile
        save_cache(uid, payload)
        self._save_settings()
        self.account_status_var.set("已导入本地 JSON 并缓存；数据来自导入文件。")
        self._refresh_account_ui()
        self._update_miyoushe_controls()

    def _wheel_units(self, event) -> int:
        delta = int(getattr(event, "delta", 0) or 0)
        if delta:
            if abs(delta) >= 6:
                return -int(delta / 6)
            return -1 if delta > 0 else 1
        return -1 if int(getattr(event, "num", 0) or 0) == 4 else 1

    def _on_account_list_wheel(self, event) -> str:
        try:
            self.account_list._parent_canvas.yview_scroll(self._wheel_units(event), "units")
        except Exception:
            pass
        return "break"

    def _on_account_detail_wheel(self, event) -> str:
        try:
            self.account_detail._parent_canvas.yview_scroll(self._wheel_units(event), "units")
        except Exception:
            pass
        return "break"

    def _bind_wheel_tree(self, widget, handler) -> None:
        try:
            widget.bind("<MouseWheel>", handler)
        except Exception:
            pass
        try:
            for child in widget.winfo_children():
                self._bind_wheel_tree(child, handler)
        except Exception:
            pass

    def _bind_account_wheels(self) -> None:
        """给列表/详情内每个控件直接绑定滚轮，避免 CTk 的全局绑定在重建后被遮挡。"""
        if not (hasattr(self, "account_list") and hasattr(self, "account_detail")):
            return
        for widget in (self.account_list, self.account_list._parent_canvas):
            self._bind_wheel_tree(widget, self._on_account_list_wheel)
        for widget in (self.account_detail, self.account_detail._parent_canvas):
            self._bind_wheel_tree(widget, self._on_account_detail_wheel)

    def _refresh_account_ui(self, select_index: Optional[int] = None) -> None:
        for child in list(self.account_list.winfo_children()):
            child.destroy()
        self._account_char_buttons = []
        profile = self.account_profile
        if not profile:
            self.account_summary_var.set("已登录米游社 · 等待读取" if self.miyoushe_session else "未登录")
            self.account_char_count_var.set("未读取")
            ctk.CTkLabel(
                self.account_list, text="扫码登录后\n显示角色", font=self.font_small, text_color="#5F7696",
                justify="center",
            ).pack(pady=46)
            self._render_account_empty(
                "还没有读取角色数据", "点击“米游社扫码登录”，用米游社 App 扫码；登录后读取账号绑定的星铁角色。"
            )
            return
        characters = profile.get("characters") or []
        source = str(profile.get("source") or "")
        is_miyoushe = "米游社" in source
        total = self._space_count(profile, ("avatar_count", "AvatarCount"))
        if is_miyoushe:
            self.account_summary_var.set(
                f"{profile.get('name', '未知')} · Lv.{profile.get('level', 0)} · {len(characters)} 位角色"
            )
            self.account_char_count_var.set(f"{len(characters)} / 全部角色")
        else:
            self.account_summary_var.set(
                f"{profile.get('name', '未知')} · Lv.{profile.get('level', 0)} · 展示 {len(characters)} 位"
                + (f" / 账号角色 {total}" if total != "—" else "")
            )
            self.account_char_count_var.set(f"{len(characters)} / 展示栏")
        if not characters:
            if is_miyoushe:
                placeholder = "米游社战绩里暂无角色"
                empty_title, empty_desc = "暂无角色战绩", "米游社账号已登录，但该角色的战绩接口没有返回角色。请确认账号已绑定角色并公开角色详情。"
            else:
                placeholder = "公开展示栏为空\n玩家未公开角色"
                empty_title, empty_desc = "公开展示栏为空", "该账号没有公开角色，或没有设置展示角色。UID 可查询不代表可以查看全部角色。"
            ctk.CTkLabel(
                self.account_list, text=placeholder, font=self.font_small, text_color="#5F7696",
                justify="center",
            ).pack(pady=46)
            self._render_account_empty(empty_title, empty_desc)
            return
        if select_index is not None:
            self.account_selected = select_index
        self.account_selected = max(0, min(self.account_selected, len(characters) - 1))
        for index, character in enumerate(characters):
            button = ctk.CTkButton(
                self.account_list,
                text=f"{character['name']}   Lv.{character['level']}\n{character['path']} / {character['element']}   ·   养成 {character['cultivation']}%",
                command=lambda i=index: self._select_account_char(i),
                height=62,
                corner_radius=12,
                anchor="w",
                font=self.font_small,
                text_color="#D8E6FA",
                fg_color="#11213A",
                hover_color="#1A3154",
            )
            button.pack(fill="x", padx=3, pady=4)
            self._account_char_buttons.append(button)
        self._highlight_account_char()
        self._render_account_detail(characters[self.account_selected])
        self._bind_account_wheels()
        self._schedule_page_layout()

    def _render_account_empty(self, title: str, desc: str) -> None:
        for child in list(self.account_detail.winfo_children()):
            child.destroy()
        box = ctk.CTkFrame(self.account_detail, fg_color=SURFACE_2, border_width=1, border_color=BORDER_SOFT, corner_radius=18)
        box.pack(fill="x", padx=18, pady=80)
        ctk.CTkLabel(box, text="◇", font=ctk.CTkFont(family="Segoe UI", size=38), text_color="#36577F").pack(pady=(28, 8))
        ctk.CTkLabel(box, text=title, font=self.font_account_name, text_color="#C8D9F3").pack()
        ctk.CTkLabel(box, text=desc, font=self.font_small, text_color=MUTED, justify="center", wraplength=470).pack(padx=20, pady=(8, 30))
        self._bind_account_wheels()
        self._schedule_page_layout()

    def _select_account_char(self, index: int) -> None:
        if not self.account_profile:
            return
        characters = self.account_profile.get("characters") or []
        if not (0 <= index < len(characters)):
            return
        self.account_selected = index
        self._highlight_account_char()
        self._render_account_detail(characters[index])

    def _highlight_account_char(self) -> None:
        for index, button in enumerate(self._account_char_buttons):
            if index == self.account_selected:
                button.configure(fg_color="#1D3F6A", hover_color="#1D3F6A", text_color="#F0F6FF")
            else:
                button.configure(fg_color="#11213A", hover_color="#1A3154", text_color="#D8E6FA")

    def _build_stat_tile(self, parent, name: str, value: str, row: int, column: int) -> None:
        tile = ctk.CTkFrame(parent, fg_color=SURFACE_2, border_width=1, border_color=BORDER_SOFT, corner_radius=12)
        tile.grid(row=row, column=column, sticky="ew", padx=4, pady=4)
        ctk.CTkLabel(tile, text=name, font=self.font_tiny, text_color=MUTED, anchor="w").pack(anchor="w", padx=11, pady=(7, 0))
        ctk.CTkLabel(tile, text=value, font=self.font_stat_value, text_color="#E8F2FF", anchor="w").pack(anchor="w", padx=11, pady=(0, 7))

    def _render_account_detail(self, character: dict) -> None:
        for child in list(self.account_detail.winfo_children()):
            child.destroy()

        head = ctk.CTkFrame(self.account_detail, fg_color="transparent")
        head.pack(fill="x", padx=6, pady=(4, 10))
        title_col = ctk.CTkFrame(head, fg_color="transparent")
        title_col.pack(side="left")
        ctk.CTkLabel(title_col, text=character["name"], font=self.font_account_name, text_color=TEXT, anchor="w").pack(anchor="w")
        meta = f"Lv.{character['level']}  ·  星魂 {character['rank']}  ·  {character['element']} / {character['path']}  ·  {character['rarity']}★"
        ctk.CTkLabel(title_col, text=meta, font=self.font_small, text_color=MUTED, anchor="w").pack(anchor="w", pady=(2, 0))
        ctk.CTkLabel(head, text=f"养成 {character['cultivation']}%", font=self.font_status, text_color=ACCENT).pack(side="right", padx=(10, 0))

        # 属性卡片
        stats = character.get("stats") or []
        if stats:
            grid = ctk.CTkFrame(self.account_detail, fg_color="transparent")
            grid.pack(fill="x", padx=2, pady=(0, 8))
            for i in range(4):
                grid.grid_columnconfigure(i, weight=1, uniform="stat")
            for index, item in enumerate(stats):
                self._build_stat_tile(grid, item["name"], item["display"], index // 4, index % 4)

        # 培养概览
        overview = ctk.CTkFrame(self.account_detail, fg_color=SURFACE_2, border_width=1, border_color=BORDER_SOFT, corner_radius=16)
        overview.pack(fill="x", padx=2, pady=(0, 10))
        ctk.CTkLabel(overview, text="培养概览", font=self.font_card_title, text_color=TEXT, anchor="w").pack(anchor="w", padx=14, pady=(10, 4))
        bar = ctk.CTkProgressBar(overview, height=8, corner_radius=4, fg_color="#1B2B45", progress_color=ACCENT)
        bar.set(character["cultivation"] / 100.0)
        bar.pack(fill="x", padx=14, pady=(0, 4))
        parts = character.get("cultivation_parts") or {}
        breakdown = (
            f"等级 {parts.get('level', 0):g}/20  ·  光锥 {parts.get('light_cone', 0):g}/15  ·  "
            f"技能 {parts.get('skills', 0):g}/25  ·  遗器等级 {parts.get('relic_levels', 0):g}/15  ·  "
            f"遗器质量 {parts.get('relic_quality', 0):g}/25"
        )
        ctk.CTkLabel(overview, text=breakdown, font=self.font_tiny, text_color=DIM, anchor="w").pack(anchor="w", padx=14, pady=(0, 8))
        lc = character.get("light_cone")
        lc_text = f"光锥：{lc['name']}  ·  Lv.{lc['level']}  ·  叠影 {lc['rank']}" if lc else "光锥：未装备或未公开"
        ctk.CTkLabel(overview, text=lc_text, font=self.font_small, text_color="#C8D9F2", anchor="w").pack(anchor="w", padx=14, pady=(0, 3))
        skills = character.get("skills") or []
        skill_text = "技能：" + "  ·  ".join(f"{item['type']} {item['level']}" for item in skills) if skills else "技能：未公开"
        ctk.CTkLabel(overview, text=skill_text, font=self.font_small, text_color="#C8D9F2", anchor="w").pack(anchor="w", padx=14, pady=(0, 10))

        # 遗器标题 / 评分口径
        relic_head = ctk.CTkFrame(self.account_detail, fg_color="transparent")
        relic_head.pack(fill="x", padx=4, pady=(4, 4))
        ctk.CTkLabel(relic_head, text="遗器评分", font=self.font_card_title, text_color=TEXT).pack(side="left")
        ctk.CTkLabel(
            relic_head,
            text=f"均分 {character['relic_average']} / 100  ·  最高 {character['relic_best']}  ·  仅副词条通用估算",
            font=self.font_tiny, text_color=ACCENT,
        ).pack(side="right")
        sets = character.get("relic_sets") or []
        if sets:
            set_text = "套装：" + "  ·  ".join(f"{item['name']} ×{item['count']}" for item in sets)
            ctk.CTkLabel(self.account_detail, text=set_text, font=self.font_small, text_color=MUTED, anchor="w").pack(anchor="w", padx=4, pady=(0, 6))

        relics = character.get("relics") or []
        if not relics:
            ctk.CTkLabel(self.account_detail, text="未公开遗器数据。", font=self.font_small, text_color=MUTED).pack(anchor="w", padx=4, pady=6)
        else:
            relic_grid = ctk.CTkFrame(self.account_detail, fg_color="transparent")
            relic_grid.pack(fill="x", padx=0, pady=(0, 10))
            relic_grid.grid_columnconfigure(0, weight=1, uniform="relic")
            relic_grid.grid_columnconfigure(1, weight=1, uniform="relic")
            for index, relic in enumerate(relics):
                self._build_relic_card(relic_grid, relic, index // 2, index % 2)

        ctk.CTkLabel(
            self.account_detail,
            text="评分说明：根据角色命途采用通用副词条权重估算（双暴/速度/输出或辅助/生存属性），不是米哈游官方评分，也不是角色专属 BD 评价；主词条和套装效果单独展示。",
            font=self.font_tiny, text_color="#5F7696", justify="left", wraplength=700, anchor="w",
        ).pack(fill="x", padx=4, pady=(0, 6))
        self._bind_account_wheels()
        self._schedule_page_layout()

    def _grade_color(self, grade: str) -> str:
        return {"S": GOLD, "A": SUCCESS, "B": ACCENT, "C": "#B6C7E3"}.get(grade, "#7A8DA8")

    def _build_relic_card(self, parent, relic: dict, row: int, column: int) -> None:
        card = ctk.CTkFrame(parent, fg_color=SURFACE_2, border_width=1, border_color=BORDER_SOFT, corner_radius=14)
        card.grid(row=row, column=column, sticky="nsew", padx=4, pady=4)
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=11, pady=(9, 0))
        ctk.CTkLabel(head, text=relic["slot_name"], font=self.font_tiny, text_color=MUTED).pack(side="left")
        ctk.CTkLabel(
            head, text=f"{relic['grade']}  {relic['score']}", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=self._grade_color(relic["grade"]),
        ).pack(side="right")
        ctk.CTkLabel(card, text=relic["name"], font=self.font_small, text_color="#E3EEFF", anchor="w").pack(anchor="w", padx=11, pady=(1, 0))
        ctk.CTkLabel(
            card, text=f"+{relic['level']}  ·  主 {relic['main']['name']} {relic['main']['display']}",
            font=self.font_tiny, text_color="#A7C0E8", anchor="w",
        ).pack(anchor="w", padx=11, pady=(1, 2))
        sub_text = "  ·  ".join(f"{item['name']} {item['display']}" for item in relic.get("subs", []))
        if sub_text:
            ctk.CTkLabel(
                card, text=sub_text, font=self.font_tiny, text_color="#89A0C3", anchor="w", justify="left", wraplength=330,
            ).pack(anchor="w", padx=11, pady=(0, 9))

    # ------------------------------------------------------------------ 排轴工作台（占位）
    def _build_rotation_page(self, page) -> None:
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(0, weight=1)
        card = self._card(page)
        card.grid(row=0, column=0, sticky="nsew", padx=24, pady=(10, 12))
        self._rotation_card = card
        inner = ctk.CTkFrame(card.content, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=24, pady=20)
        ctk.CTkLabel(inner, text="规划中  /  CONCEPT", font=self.font_eyebrow, text_color=GOLD).pack(anchor="w")
        ctk.CTkLabel(inner, text="Q 版桌宠 · 实时排轴建议", font=ctk.CTkFont(family="Microsoft YaHei UI", size=24, weight="bold"), text_color=TEXT).pack(anchor="w", pady=(6, 2))
        ctk.CTkLabel(
            inner, text="这个工作台目前不读取游戏、不操控战斗；以下是先想清楚的设计方向。",
            font=self.font_small, text_color=MUTED,
        ).pack(anchor="w", pady=(0, 13))

        cols = ctk.CTkFrame(inner, fg_color="transparent")
        cols.pack(fill="both", expand=True)
        cols.grid_columnconfigure(0, weight=1, uniform="plan")
        cols.grid_columnconfigure(1, weight=1, uniform="plan")
        left = ctk.CTkFrame(cols, fg_color=SURFACE_2, border_width=1, border_color=BORDER_SOFT, corner_radius=18)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        right = ctk.CTkFrame(cols, fg_color=SURFACE_2, border_width=1, border_color=BORDER_SOFT, corner_radius=18)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        ctk.CTkLabel(left, text="可行的落地路径", font=self.font_card_title, text_color=TEXT).pack(anchor="w", padx=16, pady=(14, 7))
        for text in [
            "第一阶段：离线排轴计算器。输入队伍、速度、光锥/遗器与命座，用行动值公式输出首轴，先不接游戏。",
            "第二阶段：战斗画面只识别行动序列、战技点、能量、关键增益/减益和敌方意图；桌宠用一句话气泡给“下一动建议”。",
            "第三阶段：把实际行动序列与理论轴对比，显示偏差和调整建议；只给建议，不自动出牌。",
        ]:
            ctk.CTkLabel(left, text="·" + text, font=self.font_small, text_color="#C5D6ED", justify="left", wraplength=430, anchor="w").pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkLabel(right, text="最大的不确定性", font=self.font_card_title, text_color=TEXT).pack(anchor="w", padx=16, pady=(14, 7))
        for text in [
            "行动条位置、角色/Boss 状态、临时速度/拉条/推条、技能冷却，截图 OCR 很难在所有特效中稳定读准；错一条就可能给错建议。",
            "当前没有官方实时数据接口；如果依赖截屏，延迟通常高于手动操作，适合“事前/事后提示”，不适合毫秒级抢轴。",
            "桌宠置顶窗口可能挡住游戏、影响 OCR；建议默认透明/可拖动、只在安全区域显示气泡。",
            "只读画面、不注入/不读内存可以做；但自动化或辅助工具仍可能违反用户协议，应明确“辅助建议、非官方”，且默认不行动。",
        ]:
            ctk.CTkLabel(right, text="·" + text, font=self.font_small, text_color="#C5D6ED", justify="left", wraplength=430, anchor="w").pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkLabel(
            inner, text="结论：可行，但先做离线计算器最稳；实时 OCR 建议从“提示”做起，不建议做全自动战斗。",
            font=self.font_small, text_color=GOLD, anchor="w",
        ).pack(anchor="w", pady=(11, 0))

    # ------------------------------------------------------------------ 词缀
    def _on_chip_wheel(self, event) -> str:
        if self.chip_canvas.winfo_exists():
            self.chip_canvas.yview_scroll(int(-event.delta / 120), "units")
        return "break"

    def _refresh_affix_chips(self) -> None:
        for child in list(self.chip_inner.winfo_children()):
            child.destroy()
        self._chip_buttons = {}
        self.affix_count_var.set(f"{len(self.selected_affixes)} 条")
        if not self.selected_affixes:
            placeholder = ctk.CTkLabel(
                self.chip_inner, text="尚未选择词缀  ·  从上方列表选择或输入自定义词缀", font=self.font_small,
                text_color="#536D91", anchor="w", bg_color=FIELD,
            )
            placeholder.grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=13)
            placeholder.bind("<MouseWheel>", self._on_chip_wheel)
        else:
            for index, word in enumerate(self.selected_affixes):
                width = max(130, 17 * len(word) + 58)
                button = ctk.CTkButton(
                    self.chip_inner,
                    text=f"{word}  ×",
                    command=lambda w=word: self._remove_affix(w),
                    width=width,
                    height=30,
                    corner_radius=10,
                    fg_color="#182D4F",
                    hover_color="#274875",
                    text_color="#D9E8FF",
                    font=self.font_chip,
                )
                button.grid(row=index // 2, column=index % 2, sticky="w", padx=4, pady=3)
                button.bind("<MouseWheel>", self._on_chip_wheel)
                self._chip_buttons[word] = button
        self.chip_canvas.yview_moveto(0)
        self.chip_canvas.configure(scrollregion=self.chip_canvas.bbox("all"))

    def _selector_wheel_step(self, event) -> int:
        delta = int(getattr(event, "delta", 0) or 0)
        if delta:
            return -1 if delta > 0 else 1
        return -1 if int(getattr(event, "num", 0) or 0) == 4 else 1

    def _on_target_wheel(self, event) -> str:
        try:
            if str(self.target_box.cget("state")) == "disabled":
                return "break"
            values = list(ENVIRONMENTS)
            current = self.target_var.get()
            idx = values.index(current) if current in values else 0
            self.target_var.set(values[(idx + self._selector_wheel_step(event)) % len(values)])
        except Exception:
            pass
        return "break"

    def _on_affix_wheel(self, event) -> str:
        try:
            if str(self.affix_box.cget("state")) == "disabled":
                return "break"
            values = list(AFFIXES)
            current = self.affix_input_var.get()
            step = self._selector_wheel_step(event)
            if current in values:
                value = values[(values.index(current) + step) % len(values)]
            else:
                value = values[0] if step > 0 else values[-1]
            self.affix_input_var.set(value)
        except Exception:
            pass
        return "break"

    def _bind_selector_wheels(self) -> None:
        for widget, handler in ((getattr(self, "target_box", None), self._on_target_wheel),
                                (getattr(self, "affix_box", None), self._on_affix_wheel)):
            if widget is not None:
                self._bind_wheel_tree(widget, handler)

    def _add_affix(self) -> None:
        if self.mode_var.get() == MODE_ENV:
            return
        raw = self.affix_input_var.get().strip()
        if not raw:
            return
        parts = [part.strip() for part in re.split(r"[,，、;；\n]+", raw) if part.strip()]
        for part in parts:
            if part not in self.selected_affixes:
                self.selected_affixes.append(part)
        self.affix_input_var.set("")
        self._refresh_affix_chips()
        self._update_mode_ui()

    def _remove_affix(self, word: str) -> None:
        if self.mode_var.get() == MODE_ENV:
            return
        if word in self.selected_affixes:
            self.selected_affixes.remove(word)
        self._refresh_affix_chips()
        self._update_mode_ui()

    def _clear_affixes(self) -> None:
        if self.mode_var.get() == MODE_ENV:
            return
        self.selected_affixes.clear()
        self._refresh_affix_chips()
        self._update_mode_ui()

    def _on_mode_clicked(self, label: str) -> None:
        self.mode_var.set(MODE_LABEL_TO_KEY.get(label, MODE_ENV))
        self._update_mode_ui()

    def _update_mode_ui(self) -> None:
        mode = self.mode_var.get()
        if self.mode_label_var.get() != MODE_LABELS.get(mode, MODE_LABELS[MODE_ENV]):
            self.mode_label_var.set(MODE_LABELS.get(mode, MODE_LABELS[MODE_ENV]))
        env_enabled = mode in (MODE_ENV, MODE_BOTH)
        affix_enabled = mode in (MODE_AFFIX, MODE_BOTH)
        self.mode_hint.configure(text=MODE_HINTS[mode])
        self.target_box.configure(state="normal" if env_enabled else "disabled")
        self.affix_box.configure(state="normal" if affix_enabled else "disabled")
        self.add_affix_btn.configure(state="normal" if affix_enabled else "disabled")
        self.clear_affix_btn.configure(state="normal" if affix_enabled else "disabled")
        for button in self._chip_buttons.values():
            button.configure(state="normal" if affix_enabled else "disabled")
        self.override_row.set_enabled(mode == MODE_BOTH)
        self.auto_row.set_enabled(env_enabled)
        if self.runner is None:
            self.rest_row.set_enabled(True)

    # ------------------------------------------------------------------ 运行
    def _collect_plan(self) -> dict:
        mode = self.mode_var.get()
        return {
            "mode": mode,
            "target": self.target_var.get().strip(),
            "affixes": list(self.selected_affixes),
            "scan_environment": mode in (MODE_ENV, MODE_BOTH),
            "scan_affixes": mode in (MODE_AFFIX, MODE_BOTH),
            "auto_select": self.auto_select_var.get() if mode in (MODE_ENV, MODE_BOTH) else False,
            "rest_every": 8 if self.rest_var.get() else 0,
            "env_overrides_affix": self.override_var.get() if mode == MODE_BOTH else False,
        }

    def _start(self) -> None:
        if self.runner is not None:
            return
        plan = self._collect_plan()
        if plan["scan_environment"] and not plan["target"]:
            messagebox.showwarning("缺少目标", "请填写目标投资环境名称。")
            return
        if plan["scan_affixes"] and not plan["affixes"]:
            messagebox.showwarning("缺少词缀", "请至少添加一个要规避的词缀。")
            return
        self._save_settings()
        self._set_running(True)
        self._clear_log()
        runner = BotRunner(
            target=plan["target"],
            target_type=TARGET_ENVIRONMENT,
            auto_select=plan["auto_select"],
            log_callback=lambda msg: self.queue.put(("log", msg)),
            status_callback=lambda msg: self.queue.put(("status", msg)),
            rest_every=plan["rest_every"],
            scan_environment=plan["scan_environment"],
            scan_affixes=plan["scan_affixes"],
            affixes=plan["affixes"],
            env_overrides_affix=plan["env_overrides_affix"],
        )
        self.runner = runner
        self.worker = threading.Thread(target=self._run_worker, args=(runner,), daemon=True)
        self.worker.start()
        self._set_status("启动中，正在激活游戏窗口...")
        self.root.after(600, self._maybe_iconify)

    def _run_worker(self, runner: BotRunner) -> None:
        try:
            result = runner.run()
        except Exception as exc:
            result = "error"
            self.queue.put(("log", f"线程异常：{exc}"))
        self.queue.put(("done", result, str(runner.run_dir), runner.result))

    def _set_running(self, running: bool) -> None:
        if running:
            self.start_btn.configure(state="disabled")
            self.stop_btn.configure(state="normal")
            self.diag_btn.configure(state="disabled")
            self.mode_control.configure(state="disabled")
            self.target_box.configure(state="disabled")
            self.affix_box.configure(state="disabled")
            self.add_affix_btn.configure(state="disabled")
            self.clear_affix_btn.configure(state="disabled")
            self.log_btn.configure(state="disabled")
            for button in self._chip_buttons.values():
                button.configure(state="disabled")
            self.override_row.set_enabled(False)
            self.auto_row.set_enabled(False)
            self.rest_row.set_enabled(False)
        else:
            self.start_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
            self.diag_btn.configure(state="normal")
            self.log_btn.configure(state="normal")
            self.mode_control.configure(state="normal")
            self.override_row.set_enabled(True)
            self.auto_row.set_enabled(True)
            self.rest_row.set_enabled(True)
            self._update_mode_ui()

    def _stop(self) -> None:
        if self.runner is not None:
            self.runner.stop()
            self._set_status("正在停止...")

    def _maybe_iconify(self) -> None:
        if self.runner is not None:
            try:
                self.root.iconify()
            except Exception:
                pass

    def _diagnose(self) -> None:
        if self.runner is not None:
            return
        target = self.target_var.get().strip()
        self.diag_btn.configure(state="disabled")
        self._set_status("正在截屏并识别当前画面...")
        threading.Thread(
            target=lambda: self.queue.put(("diag", *diagnose_current(target, TARGET_ENVIRONMENT))),
            daemon=True,
        ).start()

    def _open_logs(self) -> None:
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            os.startfile(str(LOG_DIR))
        except Exception as exc:
            messagebox.showinfo("日志", f"无法打开日志目录：{exc}")

    # ------------------------------------------------------------------ 状态/日志
    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _append_log(self, message: str) -> None:
        tag = "muted"
        if "★" in message or "成功" in message:
            tag = "success"
        elif "出错" in message or "错误" in message or "Traceback" in message:
            tag = "error"
        elif "安全休息" in message or "词缀命中" in message or "重开" in message:
            tag = "warn"
        elif "点击" in message or "状态" in message:
            tag = "accent"
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n", tag)
        if int(self.log_text.index("end-1c").split(".")[0]) > 2500:
            self.log_text.delete("1.0", "500.0")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _set_status(self, message: str) -> None:
        self.status_var.set(message)
        color = ACCENT
        if "成功" in message:
            color = SUCCESS
        elif "出错" in message or "失败" in message:
            color = DANGER
        elif "休息" in message:
            color = GOLD
        elif "停止" in message or "待机" in message:
            color = MUTED
        self.status_label.configure(text_color=color)
        self.status_dot.configure(text_color=color)

    # ------------------------------------------------------------------ 队列
    def _poll_queue(self) -> None:
        try:
            while True:
                item = self.queue.get_nowait()
                kind = item[0]
                if kind == "log":
                    self._append_log(item[1])
                elif kind == "status":
                    self._set_status(item[1])
                elif kind == "miyoushe_qr":
                    token, url = item[1], item[2]
                    if token != self.miyoushe_login_seq or self._miyoushe_qr_window is None:
                        continue
                    try:
                        qr_obj = qrcode.QRCode(
                            error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2
                        )
                        qr_obj.add_data(url)
                        qr_obj.make(fit=True)
                        pil_image = qr_obj.make_image(fill_color="#071021", back_color="#FFFFFF").get_image()
                        ctk_image = ctk.CTkImage(light_image=pil_image, dark_image=pil_image, size=(222, 222))
                        self._miyoushe_qr_image = ctk_image
                        if self._miyoushe_qr_window is not None:
                            self._miyoushe_qr_image_label.configure(image=ctk_image, text="")
                            self._miyoushe_qr_status_var.set("请用米游社 App 扫码并确认登录（二维码约 5 分钟内有效）。")
                    except Exception as exc:
                        self._miyoushe_qr_status_var.set("二维码生成失败：" + str(exc))
                elif kind == "miyoushe_qr_status":
                    token, text = item[1], item[2]
                    if token == self.miyoushe_login_seq and self._miyoushe_qr_status_var is not None:
                        self._miyoushe_qr_status_var.set(text)
                elif kind == "miyoushe_login_ok":
                    token = item[1]
                    if token != self.miyoushe_login_seq:
                        continue
                    self._on_miyoushe_login_success(item[2], item[3])
                elif kind == "miyoushe_login_error":
                    token, text = item[1], str(item[2])
                    if token != self.miyoushe_login_seq:
                        continue
                    self._miyoushe_login_active = False
                    self._close_miyoushe_qr_window()
                    self.account_status_var.set("扫码登录失败：" + text)
                    messagebox.showwarning("米游社扫码登录", text)
                elif kind == "miyoushe_roles":
                    token, roles = item[1], item[2]
                    if token != self.miyoushe_op_seq:
                        continue
                    self._set_account_loading(False)
                    self.miyoushe_roles = list(roles)
                    self.account_summary_var.set(f"已登录米游社 · 绑定 {len(self.miyoushe_roles)} 个星铁角色")
                    self._update_miyoushe_controls()
                    preferred = next(
                        (role for role in self.miyoushe_roles
                         if role.get("uid") == self.account_uid and role.get("region") == self.account_region),
                        None,
                    ) or next((role for role in self.miyoushe_roles if role.get("uid") == self.account_uid), None)
                    target_role = preferred or self.miyoushe_roles[0]
                    if self.account_profile and not getattr(self, "_miyoushe_prefer_refresh", False):
                        # 启动时已有本地战绩缓存：先展示缓存，不在后台自动请求角色面板，
                        # 避免每次启动都触发米游社的人机验证；需要更新时用户可手动点“刷新战绩”。
                        self.miyoushe_current_role = target_role
                        self.account_summary_var.set(f"已登录米游社 · 绑定 {len(self.miyoushe_roles)} 个星铁角色")
                        self.account_status_var.set("已载入本地战绩缓存；点击“刷新战绩”可向米游社更新。")
                        self._refresh_account_ui()
                        self._update_miyoushe_controls()
                    else:
                        self._load_miyoushe_role(target_role)
                elif kind == "miyoushe_roles_error":
                    token, text = item[1], str(item[2])
                    if token != self.miyoushe_op_seq:
                        continue
                    self._handle_miyoushe_error(text, "读取绑定角色")
                elif kind == "miyoushe_profile_loaded":
                    token, profile = item[1], item[2]
                    if token != self.miyoushe_op_seq:
                        continue
                    self._set_account_loading(False)
                    self.account_profile = profile
                    self.account_uid = str(profile.get("uid") or self.account_uid)
                    self.account_region = str(profile.get("region") or self.account_region)
                    self.account_selected = 0
                    self._refresh_account_ui()
                    self.account_status_var.set(
                        f"已读取米游社战绩 · 全部角色 {len(profile.get('characters') or [])} 位 · "
                        f"刷新于 {time.strftime('%H:%M:%S')} · 数据只保存在本机。"
                    )
                elif kind == "miyoushe_profile_error":
                    token, text = item[1], str(item[2])
                    if token != self.miyoushe_op_seq:
                        continue
                    self._handle_miyoushe_error(text, "读取米游社战绩")
                elif kind == "diag":
                    _path, text = item[1], item[2]
                    self._append_log("===== 当前画面诊断 =====\n" + text)
                    self._set_status("诊断完成，OCR 原文已输出到日志。")
                    self.diag_btn.configure(state="normal")
                elif kind == "done":
                    result, run_dir, outcome = item[1], item[2], item[3]
                    self.runner = None
                    self._set_running(False)
                    if result == "success":
                        if outcome == "AFFIX_CLEAN":
                            self._set_status("成功：本局未出现规避词缀，已停止。")
                        else:
                            self._set_status("成功：目标投资环境已出现，程序已停止。")
                    elif result in ("stopped", "rounds_done"):
                        self._set_status("已按设定停止。")
                    else:
                        self._set_status("运行出错，请查看日志和日志文件夹中的截图。")
                        try:
                            self.root.deiconify()
                            self.root.lift()
                        except Exception:
                            pass
                    self._append_log(f"本次日志目录：{run_dir}")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _on_close(self) -> None:
        if self.close_action == "tray":
            if self._miyoushe_qr_window is not None:
                self._cancel_miyoushe_login()
            if self.settings_window is not None and self.settings_window.winfo_exists():
                self._close_settings_window()
            if self._hide_to_tray():
                return
        self._quit_application()

    def _ensure_tray_icon(self) -> bool:
        if self._tray_icon is not None:
            return True
        try:
            try:
                from pystray._util import win32 as pystray_win32
                if not getattr(pystray_win32, "_hsr_safe_filter", False):
                    _orig_filter = pystray_win32.ChangeWindowMessageFilterEx
                    def _safe_filter(hwnd, message, action, change):
                        # 某些 Windows 环境会拒绝 ChangeWindowMessageFilterEx；
                        # 托盘仍能创建，只是资源管理器重启后可能需重新挂载图标。
                        try:
                            return _orig_filter(hwnd, message, action, change)
                        except Exception:
                            return True
                    pystray_win32.ChangeWindowMessageFilterEx = _safe_filter
                    pystray_win32._hsr_safe_filter = True
            except Exception:
                pass
            import pystray
            image = None
            icon_path = RESOURCE_DIR / "assets" / "app_icon_256.png"
            try:
                with Image.open(icon_path) as opened:
                    image = opened.convert("RGBA").copy()
            except Exception:
                image = Image.new("RGBA", (64, 64), (15, 31, 59, 255))
            def show_window(icon=None, item=None):
                try:
                    self.root.after(0, self._restore_from_tray)
                except Exception:
                    pass
            def quit_app(icon=None, item=None):
                try:
                    self.root.after(0, lambda: self._quit_application(from_tray=True))
                except Exception:
                    pass
            menu = pystray.Menu(
                pystray.MenuItem("显示主窗口", show_window, default=True),
                pystray.MenuItem("退出程序", quit_app),
            )
            tray = pystray.Icon("HSR-CurrencyWars-Auto", image, "星铁工具台", menu)
            tray.run_detached()
            deadline = time.time() + 2.0
            while time.time() < deadline and not getattr(tray, "_running", False):
                time.sleep(0.02)
            if not getattr(tray, "_running", False):
                try:
                    tray.stop()
                except Exception:
                    pass
                return False
            self._tray_icon = tray
            return True
        except Exception:
            self._tray_icon = None
            return False

    def _hide_to_tray(self) -> bool:
        if not self._ensure_tray_icon():
            return False
        try:
            self._cancel_fade()
            self._page_transition_busy = False
            self._set_window_alpha(1.0)
            self.root.withdraw()
            return True
        except Exception:
            return False

    def _restore_from_tray(self) -> None:
        try:
            self._cancel_fade()
            self._page_transition_busy = False
            self._set_window_alpha(1.0)
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
            self._apply_dark_titlebar()
        except Exception:
            pass

    def _stop_tray_icon(self) -> None:
        tray = self._tray_icon
        self._tray_icon = None
        if tray is not None:
            try:
                tray.stop()
            except Exception:
                pass

    def _quit_application(self, from_tray: bool = False) -> None:
        if self._miyoushe_qr_window is not None:
            self._cancel_miyoushe_login()
        if self.runner is not None:
            if not messagebox.askyesno("退出", "自动刷取仍在运行，确定停止并退出吗？"):
                return
            self.runner.stop()
            if self.worker is not None:
                self.worker.join(timeout=2.0)
        self._stop_tray_icon()
        self.root.destroy()


def main() -> None:
    ctk.set_appearance_mode("light")
    root = ctk.CTk()
    App(root)
    root.mainloop()
