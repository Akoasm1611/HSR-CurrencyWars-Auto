# -*- coding: utf-8 -*-
"""v4 GPU UI backend: PySide6/QML controller for the workbench, account and settings pages.

The automation, OCR, account parsing and Miyoushe protocol modules are reused unchanged.
This module only owns UI state, background jobs and persistence.
"""
from __future__ import annotations

import json
import os
import queue
import re
import threading
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, Property, Signal, Slot, QTimer, QUrl
from PySide6.QtGui import QColor, QIcon, QDesktopServices
from PySide6.QtWidgets import QFileDialog, QColorDialog, QMessageBox, QSystemTrayIcon, QStyle, QApplication, QMenu

from .config import (
    AFFIXES, APP_NAME, APP_VERSION, BACKGROUND_DIR, ENVIRONMENTS, LOG_DIR,
    RESOURCE_DIR, SETTINGS_FILE, TARGET_ENVIRONMENT, BASE_DIR,
)
from .flow import BotRunner, diagnose_current
from .account import (
    build_miyoushe_profile_payload, clear_cache, load_cache, parse_profile, save_cache,
)
from .miyoushe import (
    QRLogin, clear_session, fetch_avatar_info, fetch_index_stats, get_roles, load_session, save_session,
)
from .rotation import (
    ANCHOR_TURNS, DEFAULT_ANCHOR as ROTATION_DEFAULT_ANCHOR, ULT_OPTIONS,
    build_result as build_rotation_result,
)

import qrcode
from PIL import Image

DEFAULT_ACCENT = "#9B8CFF"
DEFAULT_GUIDE_URL = "https://space.bilibili.com/431073645/lists/3241897?type=series"
ACCENT_PRESETS = ["#66B0FF", "#9B8CFF", "#53D4C4", "#FF8DB3", "#F2B45C", "#FF7F7F"]
BASE_FONT_SCALE = 1.3
DEFAULT_FONT_PERCENT = 120.0
DEFAULT_FONT_SCALE = BASE_FONT_SCALE * DEFAULT_FONT_PERCENT / 100.0
SETTINGS_SCHEMA = 5
MODE_ENV, MODE_AFFIX, MODE_BOTH = "env", "affix", "both"
MODE_LABELS = {MODE_ENV: "仅投资环境", MODE_AFFIX: "仅词缀", MODE_BOTH: "环境 + 词缀"}
MODE_HINTS = {
    MODE_ENV: "命中目标投资环境即停止；没命中则刷新一次，选择后重开。",
    MODE_AFFIX: "命中任意选定词缀 → 重开；未命中任何选定词缀 → 停止。",
    MODE_BOTH: "目标环境出现且未命中词缀 → 停止；命中词缀 → 重开；开启“目标环境优先”后，目标出现即停止。",
}
DARK_PALETTE = {
    "bg": "#111214", "surface": "#181A1D", "surface2": "#222529", "surface3": "#2B2E33",
    "field": "#0E1012", "border": "#34383E", "borderSoft": "#25282D", "text": "#F0F1F2",
    "muted": "#A8ADB4", "dim": "#747B83", "sidebar": "#0C0D0F", "success": "#62D2A6",
    "danger": "#FF7E7E", "gold": "#F1C66B", "cyan": "#70D8E8",
}
LIGHT_PALETTE = {
    "bg": "#EEF3FA", "surface": "#FFFFFF", "surface2": "#F4F8FD", "surface3": "#E6EFFA",
    "field": "#F8FBFF", "border": "#C8D7EA", "borderSoft": "#DEE8F3", "text": "#15243A",
    "muted": "#536A87", "dim": "#7B8EA7", "sidebar": "#E9F1FB", "success": "#1D8763",
    "danger": "#C2475F", "gold": "#A66A12", "cyan": "#1689A3",
}

ELEMENT_CN = {
    "physical": "物理", "fire": "火", "ice": "冰", "lightning": "雷",
    "wind": "风", "quantum": "量子", "imaginary": "虚数",
}
PATH_CN = {
    "destruction": "毁灭", "hunt": "巡猎", "erudition": "智识", "harmony": "同谐",
    "nihility": "虚无", "preservation": "存护", "abundance": "丰饶",
    "remembrance": "记忆", "elation": "欢愉", "trailblaze": "开拓",
}


def _clamp(value, low, high):
    return max(low, min(high, value))


def _hex(value, fallback=DEFAULT_ACCENT):
    try:
        value = str(value).strip()
        if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            return value.upper()
    except Exception:
        pass
    return fallback


def _rgb(value):
    value = _hex(value)
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def _mix(a, b, t):
    ra, rb = _rgb(a), _rgb(b)
    return "#" + "".join(f"{round(ra[i] * (1 - t) + rb[i] * t):02X}" for i in range(3))


def _luminance(value):
    r, g, b = [v / 255.0 for v in _rgb(value)]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


class UiBackend(QObject):
    paletteChanged = Signal()
    themeChanged = Signal()
    backgroundChanged = Signal()
    fontChanged = Signal()
    pageChanged = Signal()
    settingsVisibilityChanged = Signal()
    settingsRaiseRequested = Signal()
    mainVisibilityChanged = Signal()
    closeActionChanged = Signal()
    modeChanged = Signal()
    targetChanged = Signal()
    affixChanged = Signal()
    optionsChanged = Signal()
    runningChanged = Signal()
    statusChanged = Signal()
    logChanged = Signal()
    accountChanged = Signal()
    qrChanged = Signal()
    roleChanged = Signal()
    characterChanged = Signal()
    teamChanged = Signal()
    rotationChanged = Signal()
    solverChanged = Signal()
    guideChanged = Signal()
    dlssChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._app = QApplication.instance()
        self._window = None
        self._engine = None
        self._ui_factory = None
        self._tray = None
        self._tray_menu = None
        self._palette_cache = {}
        self._theme_mode = "light"
        self._accent = DEFAULT_ACCENT
        self._font_scale = DEFAULT_FONT_SCALE
        self._background_file = ""
        self._background_saved_for_dark = ""
        self._bg_revision = 0
        self._background_transparency = 62.0
        self._transparent_panels = False
        self._close_action = "exit"
        self._tray_release_ui = False
        self._current_page = "currency"
        self._main_visible = True
        self._settings_open = False
        self._team_ids: list[str | None] = [None, None, None, None]
        self._ult_overrides: list[str] = ["auto", "auto", "auto", "auto"]
        self._anchor_turns = ROTATION_DEFAULT_ANCHOR
        self._calc_ultimates = True
        self._calc_aha = True
        self._rotation_result: dict = {}
        self._solver_result: dict = {}
        self._guide_controller = None
        self._guide_message = ""
        self._guide_input_url = DEFAULT_GUIDE_URL
        self._guide_default_cleared = False
        self._guide_transparent = False
        self._guide_opacity = 100
        self._guide_always_on_top = False
        self._guide_frameless = False
        self._guide_mouse_through = False
        self._guide_hotkey_forward = "="
        self._guide_hotkey_back = "-"
        self._guide_hotkey_play = "0"
        self._guide_history = []
        self._dlss_game_exe = ""
        self._dlss_gpu = []
        self._dlss_message = ""
        self._dlss_backup_dir = BASE_DIR / "dlss_backups"
        self._mode = MODE_ENV
        self._target = ""
        self._affix_input = ""
        self._selected_affixes = []
        self._auto_select = False
        self._env_overrides_affix = False
        self._safe_rest = False
        self._running = False
        self._diagnosing = False
        self._status = "待机 · 请先停在货币战争首页"
        self._log = ""
        self._runner = None
        self._worker = None
        self._queue = queue.Queue()
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_events)
        self._poll_timer.start(70)
        # account state
        self._session = None
        self._roles = []
        self._role_index = -1
        self._current_role = None
        self._profile = None
        self._selected_char = 0
        self._account_uid = ""
        self._account_region = ""
        self._account_loading = False
        self._account_summary = "未登录"
        self._account_status = "使用米游社 App 扫码登录；不输入账号密码，不直接登录游戏。"
        self._account_seq = 0
        self._prefer_refresh = False
        self._qr_open = False
        self._qr_busy = False
        self._qr_status = ""
        self._qr_image_source = ""
        self._qr_revision = 0
        self._qr_seq = 0
        self._qr_stop = None
        self._load_settings()
        self._load_guide_history()
        self._session = load_session()
        self._load_cached_account()
        self._refresh_palette(emit=False)

    # ------------------------------------------------------------------ properties
    def _p(self, name, signal):
        return Property("QVariant", lambda self, n=name: getattr(self, n), notify=signal)

    @Property(str, constant=True)
    def version(self): return APP_VERSION

    @Property(str, constant=True)
    def appName(self): return APP_NAME

    @Property("QVariant", notify=paletteChanged)
    def palette(self): return self._palette_cache

    @Property(str, notify=themeChanged)
    def themeMode(self): return self._theme_mode

    @Property(str, notify=themeChanged)
    def accent(self): return self._accent

    @Property("QVariant", constant=True)
    def accentPresets(self): return ACCENT_PRESETS

    @Property(str, notify=backgroundChanged)
    def backgroundSource(self): return self._background_url()

    @Property("QVariant", notify=backgroundChanged)
    def hasBackground(self): return bool(self._background_file)

    @Property("QVariant", notify=backgroundChanged)
    def backgroundTransparency(self): return self._background_transparency

    @Property("QVariant", notify=fontChanged)
    def fontScale(self): return self._font_scale / BASE_FONT_SCALE

    @Property("QVariant", notify=fontChanged)
    def fontPercent(self): return self._font_scale / BASE_FONT_SCALE * 100.0

    @Property(str, notify=fontChanged)
    def fontFamily(self): return "Microsoft YaHei UI"

    @Property(str, notify=pageChanged)
    def currentPage(self): return self._current_page

    @Property("QVariant", notify=mainVisibilityChanged)
    def mainVisible(self): return self._main_visible

    @Property("QVariant", notify=settingsVisibilityChanged)
    def settingsOpen(self): return self._settings_open

    @Property(str, notify=closeActionChanged)
    def closeAction(self): return self._close_action

    @Property(str, notify=modeChanged)
    def mode(self): return self._mode

    @Property(str, notify=modeChanged)
    def modeHint(self): return MODE_HINTS.get(self._mode, MODE_HINTS[MODE_ENV])

    @Property("QVariant", notify=modeChanged)
    def modeEnv(self): return self._mode in (MODE_ENV, MODE_BOTH)

    @Property("QVariant", notify=modeChanged)
    def modeAffix(self): return self._mode in (MODE_AFFIX, MODE_BOTH)

    @Property(str, notify=targetChanged)
    def target(self): return self._target

    @Property("QVariant", constant=True)
    def environmentOptions(self): return list(ENVIRONMENTS)

    @Property("QVariant", constant=True)
    def affixOptions(self): return list(AFFIXES)

    @Property(str, notify=affixChanged)
    def affixInput(self): return self._affix_input

    @Property("QVariant", notify=affixChanged)
    def selectedAffixes(self): return list(self._selected_affixes)

    @Property("QVariant", notify=optionsChanged)
    def autoSelect(self): return self._auto_select

    @Property("QVariant", notify=optionsChanged)
    def envOverridesAffix(self): return self._env_overrides_affix

    @Property("QVariant", notify=optionsChanged)
    def safeRest(self): return self._safe_rest

    @Property("QVariant", notify=optionsChanged)
    def transparentPanels(self): return self._transparent_panels

    @Property(bool, notify=optionsChanged)
    def trayReleaseUi(self): return self._tray_release_ui

    @Slot(bool)
    def setTrayReleaseUi(self, value):
        self._tray_release_ui = bool(value) and self._close_action == "tray"
        self.optionsChanged.emit()
        self.saveSettings()

    @Property("QVariant", notify=runningChanged)
    def running(self): return self._running

    @Property("QVariant", notify=runningChanged)
    def diagnosing(self): return self._diagnosing

    @Property(str, notify=statusChanged)
    def statusText(self): return self._status

    @Property(str, notify=logChanged)
    def logText(self): return self._log

    @Property(str, constant=True)
    def iconSource(self): return QUrl.fromLocalFile(str(RESOURCE_DIR / "assets" / "app_icon_256.png")).toString()

    @Property(str, notify=accountChanged)
    def accountSummary(self): return self._account_summary

    @Property(str, notify=accountChanged)
    def accountStatus(self): return self._account_status

    @Property("QVariant", notify=accountChanged)
    def accountLoading(self): return self._account_loading

    @Property("QVariant", notify=accountChanged)
    def loggedIn(self): return bool(self._session)

    @Property("QVariant", notify=roleChanged)
    def roleLabels(self):
        if self._roles:
            return [self._role_label(r) for r in self._roles]
        return ["正在读取角色..." if self._session else "未登录米游社"]

    @Property("QVariant", notify=roleChanged)
    def selectedRoleIndex(self): return self._role_index

    @Property("QVariant", notify=accountChanged)
    def accountCharacters(self):
        if not self._profile:
            return []
        # 后端解析保留英文枚举；展示层统一转成中文，避免列表/详情里混入 physical、quantum 等英文。
        result = []
        for character in self._profile.get("characters") or []:
            item = dict(character)
            element = str(item.get("element") or "")
            path = str(item.get("path") or "")
            item["element"] = ELEMENT_CN.get(element.lower(), element)
            item["path"] = PATH_CN.get(path.lower(), path)
            result.append(item)
        return result

    @Property("QVariant", notify=characterChanged)
    def accountSelected(self): return self._selected_char

    @Property("QVariant", notify=characterChanged)
    def accountDetail(self):
        chars = self.accountCharacters
        if 0 <= self._selected_char < len(chars):
            return chars[self._selected_char]
        return {}

    @Property("QVariant", notify=accountChanged)
    def accountStats(self):
        stats = dict((self._profile or {}).get("stats") or {})
        # Old cache created before the HSR field-name fix may contain all zeros; show '—'
        # and let the next "刷新战绩" populate the real overview values.
        if stats and all(int(v or 0) == 0 for v in stats.values()):
            return {}
        return stats

    @Slot(str, result=str)
    def avatarSource(self, character_id):
        path = RESOURCE_DIR / "hsrbot" / "assets" / "avatars" / (str(character_id or "") + ".png")
        if path.is_file():
            return QUrl.fromLocalFile(str(path)).toString()
        return self.iconSource

    @Property("QVariant", notify=accountChanged)
    def accountHasProfile(self): return bool(self._profile)

    @Property("QVariant", notify=qrChanged)
    def qrOpen(self): return self._qr_open

    @Property(str, notify=qrChanged)
    def qrStatus(self): return self._qr_status

    @Property(str, notify=qrChanged)
    def qrImageSource(self): return self._qr_image_source

    @Property("QVariant", notify=qrChanged)
    def qrBusy(self): return self._qr_busy

    # ------------------------------------------------------------------ DLSS5 safe deployment assistant
    @Property("QVariant", notify=dlssChanged)
    def dlssInfo(self):
        from .dlss_assistant import COMMUNITY_GUIDE_URL, COMMUNITY_PROJECT_URL, COMMUNITY_TUTORIAL_URL
        return {"guide_url": COMMUNITY_GUIDE_URL, "project_url": COMMUNITY_PROJECT_URL, "tutorial_url": COMMUNITY_TUTORIAL_URL,
                "official_supported": False,
                "warning": "当前没有官方 DLSS5 支持；社区方案涉及 DLL 替换/注入与反作弊适配，存在封号、崩溃与安全风险。",
                "steps": ["先备份你准备替换的原版文件（工具箱只做显式备份，不自动注入）", "核对 GPU、驱动与游戏版本，并阅读上游教程", "手工从上游项目下载并校验 SHA256/发布说明", "仅在你了解并接受账号风险后，按上游教程手动部署", "游戏更新后先还原备份，再重新评估兼容性"]}

    @Property(str, notify=dlssChanged)
    def dlssGamePath(self): return self._dlss_game_exe

    @Property("QVariant", notify=dlssChanged)
    def dlssGpu(self): return list(self._dlss_gpu)

    @Property(str, notify=dlssChanged)
    def dlssMessage(self): return self._dlss_message

    @Property(str, notify=dlssChanged)
    def dlssBackupDir(self): return str(self._dlss_backup_dir)

    def _refresh_dlss_detection(self, keep_message=False):
        from .dlss_assistant import detect_game_exe, detect_gpu
        if not self._dlss_game_exe:
            try: self._dlss_game_exe = detect_game_exe()
            except Exception: self._dlss_game_exe = ""
        try: self._dlss_gpu = detect_gpu()
        except Exception: self._dlss_gpu = []
        if not keep_message:
            self._dlss_message = "检测完成（只读）：未修改任何游戏文件"
        self.dlssChanged.emit()

    @Slot()
    def refreshDlssInfo(self):
        self._refresh_dlss_detection(keep_message=False)

    @Slot()
    def chooseDlssGame(self):
        path, _ = QFileDialog.getOpenFileName(None, "选择 StarRail.exe", str(Path(self._dlss_game_exe).parent) if self._dlss_game_exe else "", "StarRail.exe (StarRail.exe);;所有文件 (*.*)")
        if path:
            self._dlss_game_exe = path
            self._dlss_message = "已选择游戏入口：" + Path(path).name
            self.saveSettings()
            self.dlssChanged.emit()

    @Slot()
    def backupDlssFiles(self):
        try:
            from .dlss_assistant import make_backup
            start = str(Path(self._dlss_game_exe).parent) if self._dlss_game_exe else ""
            files, _ = QFileDialog.getOpenFileNames(None, "选择要备份的原版文件（如原 DLL / 配置）", start, "所有文件 (*.*)")
            if not files:
                return
            out = make_backup(files, self._dlss_backup_dir)
            self._dlss_message = "已备份 " + str(len(files)) + " 个文件：" + Path(out).name
        except Exception as exc:
            self._dlss_message = "备份失败：" + str(exc)
        self.dlssChanged.emit()

    @Slot()
    def restoreDlssBackup(self):
        try:
            from .dlss_assistant import restore_backup
            zip_path, _ = QFileDialog.getOpenFileName(None, "选择要还原的备份", str(self._dlss_backup_dir), "备份 (*.zip)")
            if not zip_path:
                return
            if not self._dlss_game_exe or not Path(self._dlss_game_exe).parent.is_dir():
                self._dlss_message = "请先选择游戏目录/StarRail.exe，再还原备份"
                self.dlssChanged.emit()
                return
            restored = restore_backup(zip_path, str(Path(self._dlss_game_exe).parent))
            self._dlss_message = "已还原 " + str(len(restored)) + " 个文件。请确认来自你自己的备份。"
        except Exception as exc:
            self._dlss_message = "还原失败：" + str(exc)
        self.dlssChanged.emit()

    @Slot(str)
    def openExternalUrl(self, url):
        text = str(url or "")
        if text.startswith("https://") or text.startswith("http://"):
            QDesktopServices.openUrl(QUrl(text))

    # ------------------------------------------------------------------ map running workbench
    @Property("QVariant", notify=guideChanged)
    def guideHistory(self): return list(self._guide_history)

    @Property(str, notify=guideChanged)
    def guideMessage(self): return self._guide_message

    @Property(str, notify=guideChanged)
    def guideInputUrl(self): return self._guide_input_url

    @Property(str, constant=True)
    def guideDefaultUrl(self): return DEFAULT_GUIDE_URL

    @Slot(str)
    def setGuideInputUrl(self, url):
        text = str(url or "").strip()
        self._guide_input_url = text
        if not text:
            self._guide_default_cleared = True
        elif text != DEFAULT_GUIDE_URL:
            self._guide_default_cleared = True
        self.guideChanged.emit()
        self.saveSettings()

    @Slot()
    def clearGuideInputUrl(self):
        self._guide_input_url = ""
        self._guide_default_cleared = True
        self.guideChanged.emit()
        self.saveSettings()

    @Property(bool, notify=guideChanged)
    def guideTransparent(self): return self._guide_transparent

    @Property(int, notify=guideChanged)
    def guideOpacity(self): return self._guide_opacity

    @Property(bool, notify=guideChanged)
    def guideAlwaysOnTop(self): return self._guide_always_on_top

    @Property(bool, notify=guideChanged)
    def guideFrameless(self): return self._guide_frameless

    @Property(bool, notify=guideChanged)
    def guideMouseThrough(self): return self._guide_mouse_through

    @Property(str, notify=guideChanged)
    def guideHotkeyForward(self): return self._guide_hotkey_forward

    @Property(str, notify=guideChanged)
    def guideHotkeyBack(self): return self._guide_hotkey_back

    @Property(str, notify=guideChanged)
    def guideHotkeyPlay(self): return self._guide_hotkey_play

    def _guide_settings(self):
        return {"transparent": self._guide_transparent, "opacity": self._guide_opacity,
                "always_on_top": self._guide_always_on_top, "frameless": self._guide_frameless,
                "mouse_through": self._guide_mouse_through, "hotkey_forward": self._guide_hotkey_forward,
                "hotkey_back": self._guide_hotkey_back, "hotkey_play": self._guide_hotkey_play}

    def _guide_history_file(self):
        return BASE_DIR / "guide_history.json"

    def _load_guide_history(self):
        try:
            raw = json.loads(self._guide_history_file().read_text(encoding="utf-8"))
            if isinstance(raw, list):
                self._guide_history = [x for x in raw[:50] if isinstance(x, dict) and x.get("url")][:50]
        except Exception:
            self._guide_history = []

    def _save_guide_history(self):
        try:
            self._guide_history_file().write_text(json.dumps(self._guide_history[:50], ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _guide_controller_obj(self):
        if self._guide_controller is None:
            from .guide_browser import GuideBrowserController
            self._guide_controller = GuideBrowserController(self)
            self._guide_controller.errorChanged.connect(self._on_guide_error)
        return self._guide_controller

    def _on_guide_error(self, message):
        self._guide_message = str(message)
        self.guideChanged.emit()

    @Slot(str)
    def runGuide(self, url):
        try:
            from .guide_browser import normalize_url
            clean = normalize_url(url)
        except Exception as exc:
            self._guide_message = str(exc)
            self.guideChanged.emit()
            return
        self._guide_input_url = clean
        if clean != DEFAULT_GUIDE_URL:
            self._guide_default_cleared = True
        ok = self._guide_controller_obj().open(clean, self._guide_settings())
        if not ok:
            self.guideChanged.emit()
            return
        now = time.strftime("%Y-%m-%d %H:%M")
        self._guide_history = [{"url": clean, "time": now}] + [x for x in self._guide_history if x.get("url") != clean][:49]
        self._save_guide_history()
        self._guide_message = ("已用系统默认浏览器打开（窗口设置与快捷键可能不可用）"
                               if getattr(self._guide_controller, "_fallback", False) else "已打开攻略浏览器窗口")
        self.guideChanged.emit()

    @Slot(str, "QVariant")
    def setGuideSetting(self, key, value):
        if key == "transparent":
            self._guide_transparent = bool(value)
        elif key == "opacity":
            self._guide_opacity = int(_clamp(float(value), 25, 100))
        elif key == "always_on_top":
            self._guide_always_on_top = bool(value)
        elif key == "frameless":
            self._guide_frameless = bool(value)
        elif key == "mouse_through":
            self._guide_mouse_through = bool(value)
        elif key in ("hotkey_forward", "hotkey_back", "hotkey_play"):
            text = str(value or "").strip()[:16]
            if not text:
                self._guide_message = "快捷键不能为空"
                self.guideChanged.emit()
                return
            setattr(self, "_guide_" + key, text)
        else:
            return
        if self._guide_controller is not None:
            try:
                self._guide_controller.update(self._guide_settings())
            except Exception as exc:
                self._guide_message = str(exc)
        self.guideChanged.emit()
        self.saveSettings()

    @Slot()
    def clearGuideHistory(self):
        self._guide_history = []
        self._save_guide_history()
        self.guideChanged.emit()

    @Slot(str)
    def removeGuideHistory(self, url):
        self._guide_history = [x for x in self._guide_history if x.get("url") != url]
        self._save_guide_history()
        self.guideChanged.emit()

    # ------------------------------------------------------------------ rotation workbench
    @Property("QVariant", notify=teamChanged)
    def teamSlots(self):
        by_id = {}
        for ch in self.accountCharacters:
            cid = str(ch.get("id") or ch.get("name") or "")
            by_id[cid] = ch
        out = []
        for i in range(4):
            cid = self._team_ids[i] if i < len(self._team_ids) else None
            ch = by_id.get(str(cid)) if cid else None
            if ch is None:
                out.append({
                    "slot": i, "filled": False, "name": "", "speed": "", "path": "", "element": "",
                    "level": 0, "eidolon": 0, "lightCone": "", "cadenceIndex": self._cadence_index(self._ult_overrides[i]),
                })
            else:
                out.append({
                    "slot": i, "filled": True, "name": ch.get("name") or "",
                    "speed": next((s.get("display") for s in (ch.get("stats") or []) if s.get("name") == "速度"), "?"),
                    "path": ch.get("path") or "", "element": ch.get("element") or "",
                    "level": ch.get("level") or 0, "eidolon": ch.get("rank") or 0,
                    "lightCone": (ch.get("light_cone") or {}).get("name") or "未装备光锥",
                    "cadenceIndex": self._cadence_index(self._ult_overrides[i]),
                })
        return out

    @Property("QVariant", notify=rotationChanged)
    def rotationResult(self): return self._rotation_result

    @Property("QVariant", constant=True)
    def ultCadenceOptions(self): return list(ULT_OPTIONS)

    @Property("QVariant", notify=rotationChanged)
    def calcUltimates(self): return self._calc_ultimates

    @Property("QVariant", notify=rotationChanged)
    def calcAha(self): return self._calc_aha

    @Property("QVariant", notify=rotationChanged)
    def anchorTurns(self): return self._anchor_turns

    @staticmethod
    def _cadence_index(value):
        return {"auto": 0, "1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "none": 6}.get(str(value), 0)

    # ------------------------------------------------------------------ helpers
    def _background_url(self):
        if not self._background_file:
            return ""
        path = BACKGROUND_DIR / self._background_file
        if not path.is_file():
            return ""
        return QUrl.fromLocalFile(str(path)).toString() + f"?v={self._bg_revision}"

    @staticmethod
    def _role_label(role):
        return f"{role.get('nickname') or '未命名'} · {role.get('region_name') or role.get('region') or ''} · {role.get('uid') or ''}"

    def _refresh_palette(self, emit=True):
        base = dict(DARK_PALETTE if self._theme_mode == "dark" else LIGHT_PALETTE)
        if self._theme_mode == "light":
            accent = _mix(self._accent, "#000000", 0.20)
            hover = _mix(self._accent, "#000000", 0.08)
        else:
            accent = _hex(self._accent)
            hover = _mix(self._accent, "#FFFFFF", 0.16)
        on_accent = "#FFFFFF" if _luminance(accent) < 0.58 else "#0B1728"
        base.update(
            accent=accent, accentHover=hover, onAccent=on_accent, accentRaw=self._accent,
            accentSoft="#" + "33" + accent[1:], accentBorder="#" + "99" + accent[1:],
            sidebarHover="#DDE9F8" if self._theme_mode == "light" else "#202226",
            textSoft="#203653" if self._theme_mode == "light" else "#D5D7DA",
        )
        # 工作台卡片专用颜色：仅在用户开启该开关且确实使用背景图时半透明。
        if self._transparent_panels and self._background_file:
            base["panel"] = "#8C" + base["surface"][1:]
        else:
            base["panel"] = base["surface"]
        self._palette_cache = base
        if emit:
            self.paletteChanged.emit()

    def _set_status(self, text):
        self._status = str(text)
        self.statusChanged.emit()

    def _append_log(self, message):
        message = str(message)
        self._log = (self._log + message + "\n")[-80000:]
        self.logChanged.emit()

    def _clear_log(self):
        self._log = ""
        self.logChanged.emit()

    # ------------------------------------------------------------------ settings
    def _load_settings(self):
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            return
        try:
            mode = data.get("mode", MODE_ENV)
            self._mode = mode if mode in MODE_LABELS else MODE_ENV
            self._target = str(data.get("target", ""))
            self._account_uid = str(data.get("account_uid") or "").strip()
            self._account_region = str(data.get("account_region") or "").strip()
            schema = int(data.get("schema", 1))
            self._theme_mode = "light" if str(data.get("theme_mode") or "light").lower() == "light" else "dark"
            _stored_accent = str(data.get("theme_accent") or "").upper()
            self._accent = DEFAULT_ACCENT if not _stored_accent or _stored_accent == "#66B0FF" else _hex(data.get("theme_accent"), DEFAULT_ACCENT)
            self._font_scale = DEFAULT_FONT_SCALE
            if schema >= SETTINGS_SCHEMA:
                try:
                    self._font_scale = _clamp(
                        float(data.get("font_scale", DEFAULT_FONT_SCALE)),
                        BASE_FONT_SCALE * 0.65, BASE_FONT_SCALE * 2.0,
                    )
                except Exception:
                    self._font_scale = DEFAULT_FONT_SCALE
            elif schema >= 4:
                try:
                    old_scale = _clamp(
                        float(data.get("font_scale", BASE_FONT_SCALE)),
                        BASE_FONT_SCALE * 0.65, BASE_FONT_SCALE * 2.0,
                    )
                    old_percent = old_scale / BASE_FONT_SCALE * 100.0
                    # 旧 schema 4 的 100% 是旧默认值；新版本默认改为 120%。
                    # 用户自己调过的其他百分比保留原百分比。
                    self._font_scale = (
                        DEFAULT_FONT_SCALE
                        if abs(old_percent - 100.0) < 0.5
                        else old_scale
                    )
                except Exception:
                    self._font_scale = DEFAULT_FONT_SCALE
            bg_name = Path(str(data.get("background_image") or "")).name
            self._background_file = bg_name if bg_name and (BACKGROUND_DIR / bg_name).is_file() else ""
            saved_bg = Path(str(data.get("dark_cleared_background") or "")).name
            self._background_saved_for_dark = saved_bg if saved_bg and (BACKGROUND_DIR / saved_bg).is_file() else ""
            try:
                if "background_transparency" in data:
                    tr = float(data.get("background_transparency"))
                elif "background_opacity" in data:
                    tr = 100.0 - float(data.get("background_opacity"))
                else:
                    tr = 62.0
                self._background_transparency = _clamp(tr, 0, 100)
            except Exception:
                self._background_transparency = 62.0
            action = str(data.get("close_action") or "exit").lower()
            self._close_action = action if action in ("exit", "tray") else "exit"
            self._selected_affixes = []
            affixes = data.get("affixes", [])
            if isinstance(affixes, list):
                for word in affixes:
                    text = str(word).strip()
                    if text and text not in self._selected_affixes:
                        self._selected_affixes.append(text)
            if schema >= 2:
                self._auto_select = bool(data.get("auto_select", False))
                self._safe_rest = bool(data.get("safe_rest", False))
                self._env_overrides_affix = bool(data.get("env_overrides_affix", False))
            self._transparent_panels = bool(data.get("transparent_panels", False))
            self._tray_release_ui = bool(data.get("tray_release_ui", False)) and self._close_action == "tray"
            self._guide_transparent = bool(data.get("guide_transparent", False))
            try:
                self._guide_opacity = int(_clamp(float(data.get("guide_opacity", 100)), 25, 100))
            except Exception:
                self._guide_opacity = 100
            self._guide_always_on_top = bool(data.get("guide_always_on_top", False))
            self._guide_frameless = bool(data.get("guide_frameless", False))
            self._guide_mouse_through = bool(data.get("guide_mouse_through", False))
            self._guide_hotkey_forward = str(data.get("guide_hotkey_forward") or "=")
            self._guide_hotkey_back = str(data.get("guide_hotkey_back") or "-")
            self._guide_hotkey_play = str(data.get("guide_hotkey_play") or "0")
            self._guide_default_cleared = bool(data.get("guide_default_cleared", False))
            if "guide_input_url" in data:
                self._guide_input_url = str(data.get("guide_input_url") or "")
            else:
                self._guide_input_url = "" if self._guide_default_cleared else DEFAULT_GUIDE_URL
            self._dlss_game_exe = str(data.get("dlss_game_exe") or "")
            raw_team = data.get("rotation_team")
            if isinstance(raw_team, list):
                cleaned = [str(x) if x not in (None, "") else None for x in raw_team[:4]]
                self._team_ids = cleaned + [None] * (4 - len(cleaned))
            raw_ov = data.get("rotation_cadence")
            if isinstance(raw_ov, list):
                valid = {"auto", "none", "1", "2", "3", "4", "5"}
                cleaned_ov = [str(x) if str(x) in valid else "auto" for x in raw_ov[:4]]
                self._ult_overrides = cleaned_ov + ["auto"] * (4 - len(cleaned_ov))
            try:
                anchor = int(data.get("rotation_anchor", ROTATION_DEFAULT_ANCHOR))
                if anchor in ANCHOR_TURNS:
                    self._anchor_turns = anchor
            except Exception:
                pass
            self._calc_ultimates = bool(data.get("rotation_calc_ult", True))
            self._calc_aha = bool(data.get("rotation_calc_aha", True))
        except Exception:
            pass

    def saveSettings(self):
        try:
            SETTINGS_FILE.write_text(json.dumps({
                "schema": SETTINGS_SCHEMA, "mode": self._mode, "target": self._target.strip(),
                "affixes": list(self._selected_affixes), "auto_select": self._auto_select,
                "safe_rest": self._safe_rest, "env_overrides_affix": self._env_overrides_affix,
                "account_uid": self._account_uid, "account_region": self._account_region,
                "theme_mode": self._theme_mode, "theme_accent": self._accent,
                "font_scale": round(self._font_scale, 3), "background_image": self._background_file,
                "background_transparency": round(self._background_transparency, 1),
                "transparent_panels": self._transparent_panels,
                "dark_cleared_background": self._background_saved_for_dark,
                "tray_release_ui": self._tray_release_ui,
                "guide_transparent": self._guide_transparent, "guide_opacity": self._guide_opacity,
                "guide_always_on_top": self._guide_always_on_top, "guide_frameless": self._guide_frameless,
                "guide_mouse_through": self._guide_mouse_through,
                "guide_hotkey_forward": self._guide_hotkey_forward, "guide_hotkey_back": self._guide_hotkey_back,
                "guide_hotkey_play": self._guide_hotkey_play,
                "guide_input_url": self._guide_input_url,
                "guide_default_cleared": self._guide_default_cleared,
                "dlss_game_exe": self._dlss_game_exe,
                "rotation_team": list(self._team_ids),
                "rotation_cadence": list(self._ult_overrides),
                "rotation_anchor": self._anchor_turns,
                "rotation_calc_ult": self._calc_ultimates,
                "rotation_calc_aha": self._calc_aha,
                "close_action": self._close_action,
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    @Slot(str)
    def setThemeMode(self, mode):
        new_mode = "dark" if mode == "dark" else "light"
        old_mode = self._theme_mode
        bg_changed = False
        if new_mode == "dark" and old_mode != "dark":
            if self._background_file:
                self._background_saved_for_dark = self._background_file
                self._background_file = ""
                bg_changed = True
        elif new_mode == "light" and old_mode == "dark":
            if not self._background_file and self._background_saved_for_dark:
                if (BACKGROUND_DIR / self._background_saved_for_dark).is_file():
                    self._background_file = self._background_saved_for_dark
                    bg_changed = True
                self._background_saved_for_dark = ""
        self._theme_mode = new_mode
        self._refresh_palette()
        self.themeChanged.emit()
        if bg_changed:
            self.backgroundChanged.emit()
        self.saveSettings()

    @Slot()
    def toggleTheme(self):
        self.setThemeMode("light" if self._theme_mode == "dark" else "dark")

    @Slot("QVariant", result=str)
    def captureThemeSnapshot(self, window):
        """Synchronously capture the visible QML window before the circular theme reveal."""
        try:
            image = window.grabWindow()
            path = BASE_DIR / "theme_snapshot.png"
            if image is None or not image.save(str(path), "PNG"):
                return ""
            return QUrl.fromLocalFile(str(path)).toString() + f"?v={time.time_ns()}"
        except Exception:
            return ""

    @Slot(str)
    def setAccent(self, color):
        self._accent = _hex(color)
        self._refresh_palette()
        self.themeChanged.emit()
        self.saveSettings()

    @Slot()
    def chooseAccent(self):
        c = QColorDialog.getColor(QColor(self._accent), None, "选择主题颜色")
        if c.isValid():
            self.setAccent(c.name())

    @Slot(float)
    def setFontPercent(self, pct):
        pct = _clamp(float(pct), 65.0, 200.0)
        self._font_scale = BASE_FONT_SCALE * pct / 100.0
        self.fontChanged.emit()
        self.saveSettings()

    @Slot(float)
    def setBackgroundTransparency(self, value):
        self._background_transparency = _clamp(float(value), 0.0, 100.0)
        self.backgroundChanged.emit()
        self.saveSettings()

    @Slot()
    def chooseBackground(self):
        path, _ = QFileDialog.getOpenFileName(None, "选择背景图片", "", "图片文件 (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return
        try:
            BACKGROUND_DIR.mkdir(parents=True, exist_ok=True)
            with Image.open(path) as opened:
                image = opened.convert("RGB")
                image.thumbnail((2560, 2560), Image.Resampling.LANCZOS)
            image.save(BACKGROUND_DIR / "background.png", "PNG")
            self._background_file = "background.png"
            self._bg_revision += 1
            self._refresh_palette()
            self.backgroundChanged.emit()
            self.saveSettings()
        except Exception as exc:
            QMessageBox.warning(None, "背景图片", f"保存背景图片失败：{exc}")

    @Slot()
    def removeBackground(self):
        self._background_file = ""
        self._background_saved_for_dark = ""
        self._bg_revision += 1
        try:
            (BACKGROUND_DIR / "background.png").unlink(missing_ok=True)
        except Exception:
            pass
        self._refresh_palette()
        self.backgroundChanged.emit()
        self.saveSettings()

    @Slot(bool)
    def setTransparentPanels(self, value):
        self._transparent_panels = bool(value)
        self._refresh_palette()
        self.optionsChanged.emit()
        self.saveSettings()

    @Slot(str)
    def setCloseAction(self, action):
        self._close_action = "tray" if action == "tray" else "exit"
        if self._close_action != "tray":
            self._tray_release_ui = False
        self.closeActionChanged.emit()
        self.optionsChanged.emit()
        self.saveSettings()

    @Slot()
    def openSettings(self):
        if not self._settings_open:
            self._settings_open = True
            self.settingsVisibilityChanged.emit()
        else:
            # 设置窗口已经在显示时，不再改变可见性绑定；显式请求抬回主界面前面。
            self.settingsRaiseRequested.emit()

    @Slot()
    def closeSettings(self):
        self._settings_open = False
        self.settingsVisibilityChanged.emit()

    @Slot(str)
    def goPage(self, page):
        if page not in ("currency", "account", "rotation", "guide", "about", "dlss") or page == self._current_page:
            return
        self._current_page = page
        self.pageChanged.emit()
        if page == "account":
            self._account_summary = self._account_summary or ("已登录米游社" if self._session else "未登录")
            self.accountChanged.emit()

    # ------------------------------------------------------------------ rotation workbench
    def _drop_rotation_result(self):
        had = bool(self._rotation_result)
        self._rotation_result = {}
        if had:
            self.rotationChanged.emit()

    @Slot(int, int)
    def setTeamSlot(self, slot, character_index):
        if not 0 <= slot < 4:
            return
        chars = self.accountCharacters
        if not 0 <= character_index < len(chars):
            return
        ch = chars[character_index]
        cid = str(ch.get("id") or ch.get("name") or character_index)
        for i in range(4):
            if i != slot and self._team_ids[i] == cid:
                self._team_ids[i] = None
        self._team_ids[slot] = cid
        self._drop_rotation_result()
        self.teamChanged.emit()
        self.saveSettings()

    @Slot(int)
    def clearTeamSlot(self, slot):
        if 0 <= slot < 4 and self._team_ids[slot] is not None:
            self._team_ids[slot] = None
            self._drop_rotation_result()
            self.teamChanged.emit()
            self.saveSettings()

    @Slot()
    def clearTeam(self):
        self._team_ids = [None, None, None, None]
        self._drop_rotation_result()
        self.teamChanged.emit()
        self.saveSettings()

    @Slot(int, int)
    def setUltCadence(self, slot, index):
        if not 0 <= slot < 4:
            return
        modes = ["auto", "1", "2", "3", "4", "5", "none"]
        if not 0 <= index < len(modes):
            return
        self._ult_overrides[slot] = modes[index]
        self._drop_rotation_result()
        self.teamChanged.emit()
        self.saveSettings()

    @Slot(int)
    def setAnchorTurns(self, value):
        if int(value) not in ANCHOR_TURNS:
            return
        self._anchor_turns = int(value)
        self._drop_rotation_result()
        self.rotationChanged.emit()
        self.saveSettings()

    @Slot(bool)
    def setCalcUltimates(self, value):
        self._calc_ultimates = bool(value)
        self._drop_rotation_result()
        self.rotationChanged.emit()
        self.saveSettings()

    @Slot(bool)
    def setCalcAha(self, value):
        self._calc_aha = bool(value)
        self._drop_rotation_result()
        self.rotationChanged.emit()
        self.saveSettings()

    @Property("QVariant", notify=solverChanged)
    def solverResult(self): return self._solver_result

    @Slot()
    def computeSolverPreview(self):
        try:
            from .solver.ui_adapter import run_account_team_preview
            by_id = {str(ch.get("id") or ch.get("name") or ""): ch for ch in self.accountCharacters}
            team = [by_id.get(str(cid)) for cid in self._team_ids if cid]
            team = [ch for ch in team if ch is not None]
            self._solver_result = run_account_team_preview(team)
        except Exception as exc:
            self._solver_result = {"status": "error", "error": str(exc), "unmodeled_for_request": [], "capability_gaps": [], "timeline": []}
        self.solverChanged.emit()

    @Slot()
    def computeRotation(self):
        by_id = {}
        for ch in self.accountCharacters:
            by_id[str(ch.get("id") or ch.get("name") or "")] = ch
        team = [by_id.get(str(cid)) for cid in self._team_ids if cid]
        team = [ch for ch in team if ch is not None]
        if not team:
            self._rotation_result = {"ok": False, "error": "还没有选择配队角色。请点击左侧 1–4 号位，从账号角色中选择。"}
            self.rotationChanged.emit()
            return
        try:
            result = build_rotation_result(
                team,
                aha_enabled=self._calc_aha,
                anchor_turns=self._anchor_turns,
                cadence_overrides=list(self._ult_overrides),
                allow_ultimates=self._calc_ultimates,
            )
            result["team_size"] = len(team)
            self._rotation_result = result
        except Exception as exc:
            self._rotation_result = {"ok": False, "error": str(exc)}
        self.rotationChanged.emit()

    # ------------------------------------------------------------------ currency controls
    @Slot(str)
    def setMode(self, mode):
        if self._running or mode not in MODE_LABELS:
            return
        self._mode = mode
        self.modeChanged.emit()

    @Slot(str)
    def setTarget(self, text):
        self._target = str(text).strip()
        self.targetChanged.emit()

    @Slot(int)
    def cycleTarget(self, step):
        if self._running or self._mode not in (MODE_ENV, MODE_BOTH):
            return
        values = list(ENVIRONMENTS)
        idx = values.index(self._target) if self._target in values else (-1 if step > 0 else len(values))
        self._target = values[(idx + step) % len(values)]
        self.targetChanged.emit()

    @Slot(str)
    def setAffixInput(self, text):
        self._affix_input = str(text)
        self.affixChanged.emit()

    @Slot(int)
    def cycleAffix(self, step):
        if self._running or self._mode not in (MODE_AFFIX, MODE_BOTH):
            return
        values = list(AFFIXES)
        cur = self._affix_input.strip()
        if cur in values:
            val = values[(values.index(cur) + step) % len(values)]
        else:
            val = values[0] if step > 0 else values[-1]
        self._affix_input = val
        self.affixChanged.emit()

    @Slot()
    def addAffix(self):
        if self._running or self._mode == MODE_ENV:
            return
        raw = self._affix_input.strip()
        if not raw:
            return
        for part in [p.strip() for p in re.split(r"[,，、;；\n]+", raw) if p.strip()]:
            if part not in self._selected_affixes:
                self._selected_affixes.append(part)
        self._affix_input = ""
        self.affixChanged.emit()
        self.saveSettings()

    @Slot(str)
    def removeAffix(self, word):
        if self._running or self._mode == MODE_ENV:
            return
        if word in self._selected_affixes:
            self._selected_affixes.remove(word)
        self.affixChanged.emit()
        self.saveSettings()

    @Slot()
    def clearAffixes(self):
        if self._running or self._mode == MODE_ENV:
            return
        self._selected_affixes.clear()
        self.affixChanged.emit()
        self.saveSettings()

    @Slot(bool)
    def setAutoSelect(self, value):
        if self._running:
            return
        self._auto_select = bool(value)
        self.optionsChanged.emit()

    @Slot(bool)
    def setEnvOverridesAffix(self, value):
        if self._running:
            return
        self._env_overrides_affix = bool(value)
        self.optionsChanged.emit()

    @Slot(bool)
    def setSafeRest(self, value):
        if self._running:
            return
        self._safe_rest = bool(value)
        self.optionsChanged.emit()

    @Slot()
    def clearLog(self):
        self._clear_log()

    @Slot()
    def openLogs(self):
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            os.startfile(str(LOG_DIR))
        except Exception as exc:
            self._set_status(f"无法打开日志目录：{exc}")

    @Slot()
    def startBot(self):
        if self._running:
            return
        mode = self._mode
        scan_env = mode in (MODE_ENV, MODE_BOTH)
        scan_affix = mode in (MODE_AFFIX, MODE_BOTH)
        if scan_env and not self._target.strip():
            self._set_status("请填写目标投资环境名称。")
            return
        if scan_affix and not self._selected_affixes:
            self._set_status("请至少添加一个要规避的词缀。")
            return
        self.saveSettings()
        self._clear_log()
        self._running = True
        self.runningChanged.emit()
        runner = BotRunner(
            target=self._target.strip(), target_type=TARGET_ENVIRONMENT,
            auto_select=self._auto_select and scan_env,
            log_callback=lambda msg: self._queue.put(("log", msg)),
            status_callback=lambda msg: self._queue.put(("status", msg)),
            rest_every=8 if self._safe_rest else 0,
            scan_environment=scan_env, scan_affixes=scan_affix,
            affixes=list(self._selected_affixes),
            env_overrides_affix=self._env_overrides_affix if mode == MODE_BOTH else False,
        )
        self._runner = runner
        self._worker = threading.Thread(target=self._run_worker, args=(runner,), daemon=True)
        self._worker.start()
        self._set_status("启动中，正在激活游戏窗口...")

    def _run_worker(self, runner):
        try:
            result = runner.run()
        except Exception as exc:
            result = "error"
            self._queue.put(("log", f"线程异常：{exc}"))
        self._queue.put(("done", result, str(getattr(runner, "run_dir", "")), getattr(runner, "result", "")))

    @Slot()
    def stopBot(self):
        if self._runner is not None:
            self._runner.stop()
            self._set_status("正在停止...")

    @Slot()
    def diagnose(self):
        if self._running or self._diagnosing:
            return
        self._diagnosing = True
        self.runningChanged.emit()
        self._set_status("正在截屏并识别当前画面...")
        target = self._target.strip()
        def worker():
            try:
                path, text = diagnose_current(target, TARGET_ENVIRONMENT)
                self._queue.put(("diag", path, text))
            except Exception as exc:
                self._queue.put(("diag", "", f"诊断失败：{exc}"))
        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------ account
    def _load_cached_account(self):
        cached = load_cache()
        if not cached:
            return
        uid = str(cached.get("uid") or "")
        if self._account_uid and uid != self._account_uid:
            return
        try:
            profile = parse_profile(cached["payload"], uid)
        except Exception:
            return
        self._account_uid = uid
        self._profile = profile
        self._selected_char = 0
        self._account_region = str(profile.get("region") or self._account_region)
        if "米游社" in str(profile.get("source") or ""):
            self._account_status = "已读取本地缓存（米游社战绩）；点击“刷新战绩”可更新全部角色数据。"
        else:
            self._account_status = "已读取本地缓存（MiHoMo 公共展示）；点击米游社扫码登录可读取全部角色。"
        self._account_summary = self._profile_summary(profile)

    @staticmethod
    def _profile_summary(profile):
        name = profile.get("name") or "已登录"
        lv = profile.get("level") or ""
        chars = len(profile.get("characters") or [])
        return f"{name} · Lv.{lv} · {chars} 位角色" if lv else f"{name} · {chars} 位角色"

    def _schedule_roles(self):
        if not self._session:
            return
        QTimer.singleShot(250, self.requestRoles)

    @Slot()
    def requestRoles(self):
        if not self._session:
            return
        self._account_seq += 1
        token = self._account_seq
        self._account_loading = True
        self.accountChanged.emit()
        session = self._session
        def worker():
            try:
                roles = get_roles(session)
                self._queue.put(("roles", token, roles))
            except Exception as exc:
                self._queue.put(("roles_error", token, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def _load_role(self, role):
        if not self._session or self._account_loading:
            return
        self._prefer_refresh = False
        self._account_seq += 1
        token = self._account_seq
        self._current_role = role
        self._account_uid = str(role.get("uid") or "")
        self._account_region = str(role.get("region") or "")
        self.saveSettings()
        self._account_loading = True
        self._account_status = f"正在读取米游社战绩：{role.get('nickname') or ''}（{self._account_uid}）..."
        self.accountChanged.emit()
        self.roleChanged.emit()
        session = self._session
        def worker():
            try:
                raw = fetch_avatar_info(session, self._account_uid, self._account_region)
                try:
                    overview_stats = fetch_index_stats(session, self._account_uid, self._account_region)
                except Exception:
                    overview_stats = {}
                payload = build_miyoushe_profile_payload(raw, role, stats=overview_stats)
                profile = parse_profile(payload, self._account_uid)
                save_cache(self._account_uid, payload)
                self._queue.put(("profile", token, profile))
            except Exception as exc:
                self._queue.put(("profile_error", token, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    @Slot(int)
    def selectRole(self, index):
        if 0 <= index < len(self._roles):
            self._role_index = index
            self.roleChanged.emit()
            self._load_role(self._roles[index])

    @Slot()
    def refreshAccount(self):
        if self._account_loading:
            return
        if not self._session or not self._current_role:
            self._account_status = "请先点击“米游社扫码登录”。"
            self.accountChanged.emit()
            return
        self._load_role(self._current_role)

    @Slot(int)
    def selectCharacter(self, index):
        chars = self.accountCharacters
        if 0 <= index < len(chars):
            self._selected_char = index
            self.characterChanged.emit()

    @Slot()
    def logoutAccount(self):
        if self._account_loading:
            return
        if not self._session and not self._profile:
            return
        ans = QMessageBox.question(None, "退出登录", "退出会清除本机保存的米游社会话和角色缓存，确定吗？")
        if ans != QMessageBox.StandardButton.Yes:
            return
        self._session = None
        self._roles = []
        self._role_index = -1
        self._current_role = None
        self._profile = None
        self._selected_char = 0
        self._account_uid = ""
        self._account_region = ""
        self._account_summary = "未登录"
        self._account_status = "已退出米游社登录。使用米游社 App 扫码登录；不输入账号密码。"
        clear_session()
        clear_cache()
        self._team_ids = [None, None, None, None]
        self._rotation_result = {}
        self.saveSettings()
        self.accountChanged.emit()
        self.roleChanged.emit()
        self.characterChanged.emit()
        self.teamChanged.emit()
        self.rotationChanged.emit()

    @Slot()
    def importAccountJson(self):
        path, _ = QFileDialog.getOpenFileName(None, "导入账号 JSON", "", "JSON 文件 (*.json);;所有文件 (*.*)")
        if not path:
            return
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            wrapped_uid = str(payload.get("uid") or (payload.get("player") or {}).get("uid") or "") if isinstance(payload, dict) else ""
            uid = wrapped_uid or self._account_uid or ""
            if isinstance(payload, dict) and isinstance(payload.get("avatar_list"), list):
                role = self._current_role or {"uid": uid, "nickname": "导入账号", "level": 0, "region": self._account_region, "region_name": ""}
                payload = build_miyoushe_profile_payload(payload, role)
            profile = parse_profile(payload, uid)
            self._account_uid = uid
            self._account_region = str(profile.get("region") or self._account_region)
            self._profile = profile
            self._selected_char = 0
            save_cache(uid, payload)
            self._account_summary = self._profile_summary(profile)
            self._account_status = "已导入本地账号 JSON。"
            self.accountChanged.emit()
            self.characterChanged.emit()
            self._drop_rotation_result()
            self.teamChanged.emit()
        except Exception as exc:
            self._account_status = f"导入失败：{exc}"
            self.accountChanged.emit()

    @Slot()
    def startQrLogin(self):
        if self._qr_busy:
            return
        if self._qr_stop is not None:
            self._qr_stop.set()
        self._qr_seq += 1
        token = self._qr_seq
        stop = threading.Event()
        self._qr_stop = stop
        self._qr_busy = True
        self._qr_open = True
        self._qr_status = "正在生成二维码，请稍候..."
        self._qr_image_source = ""
        self.qrChanged.emit()
        def worker():
            try:
                qr = QRLogin()
                info = qr.create()
                self._queue.put(("qr", token, "created", info.get("url") or ""))
                while not stop.is_set():
                    expire = info.get("expire_at") or 0
                    if expire and time.time() >= expire:
                        self._queue.put(("qr", token, "error", "二维码已失效，请关闭后重新生成。"))
                        return
                    if stop.wait(1.25):
                        return
                    result = qr.poll()
                    status = result.get("status")
                    if status == "Scanned":
                        self._queue.put(("qr", token, "scanned", "已扫码，请在米游社 App 中确认登录。"))
                    elif status == "Confirmed":
                        if stop.is_set():
                            return
                        save_session(result["cookies"], qr.device_id)
                        self._queue.put(("qr", token, "confirmed", (result["cookies"], qr.device_id)))
                        return
            except Exception as exc:
                if not stop.is_set():
                    self._queue.put(("qr", token, "error", str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    @Slot()
    def cancelQrLogin(self):
        self._qr_seq += 1
        if self._qr_stop is not None:
            self._qr_stop.set()
        self._qr_stop = None
        self._qr_busy = False
        self._qr_open = False
        self.qrChanged.emit()

    def _handle_qr_event(self, token, kind, data):
        if token != self._qr_seq:
            return
        if kind == "created":
            try:
                LOG_DIR.mkdir(parents=True, exist_ok=True)
                qr_path = LOG_DIR / "miyoushe_qr.png"
                qrcode.make(data).save(str(qr_path))
                self._qr_revision += 1
                self._qr_image_source = QUrl.fromLocalFile(str(qr_path)).toString() + f"?v={self._qr_revision}"
                self._qr_status = "请使用米游社 App 扫码登录"
            except Exception as exc:
                self._qr_status = f"二维码生成失败：{exc}"
            self.qrChanged.emit()
        elif kind == "scanned":
            self._qr_status = str(data)
            self.qrChanged.emit()
        elif kind == "confirmed":
            cookies, device_id = data
            self._qr_stop = None
            self._qr_busy = False
            self._qr_open = False
            self._session = {"cookies": cookies, "device_id": device_id}
            self._prefer_refresh = True
            self._roles = []
            self._role_index = -1
            self._current_role = None
            self._account_loading = False
            self._account_summary = "已登录米游社"
            self._account_status = "米游社已登录；正在读取账号绑定的星铁角色..."
            self.qrChanged.emit()
            self.accountChanged.emit()
            self.roleChanged.emit()
            self.requestRoles()
        elif kind == "error":
            self._qr_stop = None
            self._qr_busy = False
            self._qr_status = str(data)
            self.qrChanged.emit()

    # ------------------------------------------------------------------ event queue
    def _poll_events(self):
        processed = 0
        while processed < 120:
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                break
            processed += 1
            kind = item[0]
            if kind == "log":
                self._append_log(item[1])
            elif kind == "status":
                self._set_status(item[1])
            elif kind == "done":
                result, run_dir, outcome = item[1], item[2], item[3]
                self._runner = None
                self._running = False
                self.runningChanged.emit()
                if result == "success":
                    self._set_status("成功：满足停止条件，已停止。")
                elif result == "stopped":
                    self._set_status("已停止。")
                elif result == "error":
                    self._set_status("运行结束：发生错误，请查看日志。")
                else:
                    self._set_status(f"已结束：{result}")
                self._append_log(f"结束状态：{result}；日志目录：{run_dir}")
            elif kind == "diag":
                path, text = item[1], item[2]
                self._diagnosing = False
                self.runningChanged.emit()
                self._append_log("===== 当前画面诊断 =====\n" + text)
                self._set_status("诊断完成，OCR 原文已输出到日志。")
            elif kind == "roles":
                token, roles = item[1], item[2]
                if token != self._account_seq:
                    continue
                self._account_loading = False
                self._roles = list(roles)
                self._role_index = -1
                preferred = next((i for i, r in enumerate(self._roles) if r.get("uid") == self._account_uid and r.get("region") == self._account_region), None)
                if preferred is None:
                    preferred = next((i for i, r in enumerate(self._roles) if r.get("uid") == self._account_uid), 0 if self._roles else -1)
                self._role_index = preferred
                self._account_summary = f"已登录米游社 · 绑定 {len(self._roles)} 个星铁角色" if self._roles else "已登录米游社"
                self.roleChanged.emit()
                self.accountChanged.emit()
                if preferred >= 0:
                    target_role = self._roles[preferred]
                    if self._profile and not self._prefer_refresh:
                        self._current_role = target_role
                        self._account_status = "已载入本地战绩缓存；点击“刷新战绩”可向米游社更新。"
                        self.accountChanged.emit()
                    else:
                        self._load_role(target_role)
            elif kind == "roles_error":
                token, text = item[1], str(item[2])
                if token != self._account_seq:
                    continue
                self._account_loading = False
                self._handle_account_error(text, "读取绑定角色")
            elif kind == "profile":
                token, profile = item[1], item[2]
                if token != self._account_seq:
                    continue
                self._account_loading = False
                self._profile = profile
                self._selected_char = 0
                self._account_uid = str(profile.get("uid") or self._account_uid)
                self._account_region = str(profile.get("region") or self._account_region)
                self._account_summary = self._profile_summary(profile)
                self._account_status = f"已读取米游社战绩 · 全部角色 {len(profile.get('characters') or [])} 位 · 刷新于 {time.strftime('%H:%M:%S')} · 数据只保存在本机。"
                self.accountChanged.emit()
                self.characterChanged.emit()
                self._drop_rotation_result()
                self.teamChanged.emit()
            elif kind == "profile_error":
                token, text = item[1], str(item[2])
                if token != self._account_seq:
                    continue
                self._handle_account_error(text, "读取米游社战绩")
            elif kind == "qr":
                self._handle_qr_event(item[1], item[2], item[3])

    def _handle_account_error(self, text, context):
        self._account_loading = False
        risk = any(code in text for code in ("10035", "5003", "10041", "1034"))
        expired = "登录状态已失效" in text or "重新扫码" in text
        if self._profile:
            self._account_status = f"当前显示本地缓存；{context}暂时失败：{text}"
        else:
            self._account_status = f"{context}失败：{text}"
        if expired:
            self._session = None
            self._roles = []
            self._role_index = -1
            self._current_role = None
            clear_session()
            self.accountChanged.emit()
            self.roleChanged.emit()
        else:
            self.accountChanged.emit()
        if risk and self._profile:
            # 有缓存时只显示状态文字，不弹阻塞对话框。
            return
        QMessageBox.warning(None, "米游社账号", text)

    # ------------------------------------------------------------------ tray / lifecycle
    def attachWindow(self, window, engine=None):
        self._window = window
        self._engine = engine
        if self._session:
            self._schedule_roles()
        if self._tray is None:
            self._setup_tray()

    def setUiFactory(self, factory):
        self._ui_factory = factory

    def _purge_ui_memory(self):
        import gc
        gc.collect()
        try:
            if sys.platform == "win32":
                import ctypes
                psapi = ctypes.WinDLL("psapi")
                kernel32 = ctypes.WinDLL("kernel32")
                psapi.EmptyWorkingSet(kernel32.GetCurrentProcess())
        except Exception:
            pass

    def _setup_tray(self):
        try:
            icon_path = RESOURCE_DIR / "assets" / "app_icon_256.png"
            icon = QIcon(str(icon_path)) if icon_path.is_file() else self._app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
            self._tray = QSystemTrayIcon(icon, self)
            self._tray.setToolTip("星铁工具台")
            menu = QMenu()
            a_show = menu.addAction("显示主窗口")
            a_exit = menu.addAction("退出程序")
            a_show.triggered.connect(self.showMainWindow)
            a_exit.triggered.connect(self.exitApp)
            self._tray.setContextMenu(menu)
            self._tray_menu = menu
            self._tray.activated.connect(self._tray_activated)
            self._tray.show()
        except Exception:
            self._tray = None

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.showMainWindow()

    @Slot()
    def hideToTray(self):
        self._main_visible = False
        self._settings_open = False
        self.mainVisibilityChanged.emit()
        self.settingsVisibilityChanged.emit()
        if self._tray is not None:
            self._tray.show()
        if self._tray_release_ui and self._window is not None:
            try:
                self._window.hide()
                old_window, old_engine = self._window, self._engine
                self._window = None
                self._engine = None
                try:
                    old_window.deleteLater()
                except Exception:
                    pass
                if old_engine is not None:
                    try:
                        old_engine.deleteLater()
                    except Exception:
                        pass
                # let Qt event loop process deleteLater, then trim working set
                QTimer.singleShot(80, self._purge_ui_memory)
            except Exception:
                pass

    @Slot()
    def showMainWindow(self):
        self._main_visible = True
        if self._window is None and self._ui_factory is not None:
            try:
                self._ui_factory()
            except Exception:
                pass
        self.mainVisibilityChanged.emit()
        if self._window is not None:
            try:
                self._window.show()
                self._window.raise_()
                self._window.requestActivate()
            except Exception:
                pass

    @Slot()
    def shutdown(self):
        try:
            if self._qr_stop is not None:
                self._qr_stop.set()
            if self._runner is not None:
                self._runner.stop()
                if self._worker is not None:
                    self._worker.join(timeout=2.0)
            self.saveSettings()
        except Exception:
            pass

    @Slot()
    def exitApp(self):
        self.shutdown()
        if self._tray is not None:
            self._tray.hide()
        self._app.quit()
