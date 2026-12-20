# -*- coding: utf-8 -*-
"""Safe DLSS5 deployment assistant: read-only detection, guide links and explicit backup/restore.

This module deliberately does NOT download DLLs, inject processes, patch game binaries or bypass anti-cheat.
"""
from __future__ import annotations

import os
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

COMMUNITY_GUIDE_URL = "https://blog.csdn.net/weixin_32612263/article/details/166038257"
COMMUNITY_PROJECT_URL = "https://github.com/TheAutomatic/dlss-5-amd-project/releases"
COMMUNITY_TUTORIAL_URL = "https://b23.tv/i6Tf46A"


def detect_game_exe():
    """Find StarRail.exe via uninstall registry / common paths; never modify anything."""
    candidates = []
    if sys.platform == "win32":
        try:
            import winreg
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                    try:
                        root = winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", 0, winreg.KEY_READ | view)
                    except Exception:
                        continue
                    for i in range(256):
                        try:
                            name = winreg.EnumKey(root, i)
                            sub = winreg.OpenKey(root, name)
                            disp = ""
                            try: disp = str(winreg.QueryValueEx(sub, "DisplayName")[0])
                            except Exception: pass
                            if "星穹铁道" in disp or "Star Rail" in disp:
                                for val in ("InstallLocation", "DisplayIcon"):
                                    try:
                                        raw = str(winreg.QueryValueEx(sub, val)[0]).strip('"').split(",")[0]
                                        if raw:
                                            p = Path(raw)
                                            candidates.append(p / "StarRail.exe" if p.is_dir() else p)
                                    except Exception: pass
                        except OSError:
                            break
        except Exception:
            pass
    for base in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")), Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))):
        for rel in (r"Star Rail\Game\StarRail.exe", r"Star Rail\StarRail.exe", r"Microsoft Games\Star Rail\Game\StarRail.exe", r"Steam\steamapps\common\Star Rail\Game\StarRail.exe", r"SteamLibrary\steamapps\common\Star Rail\Game\StarRail.exe"):
            candidates.append(base / rel)
    for drive in ("C:\\", "D:\\", "E:\\", "F:\\"):
        candidates.append(Path(drive) / "Star Rail" / "Game" / "StarRail.exe")
        candidates.append(Path(drive) / "SteamLibrary" / "steamapps" / "common" / "Star Rail" / "Game" / "StarRail.exe")
    for c in candidates:
        try:
            if c.is_file() and c.name.lower() == "starrail.exe":
                return str(c)
        except Exception:
            pass
    return ""


def detect_gpu():
    """Read GPU name/driver from Windows display adapter registry (read-only)."""
    gpus = []
    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}")
            for i in range(32):
                try:
                    sub = winreg.OpenKey(key, f"{i:04d}")
                    desc = str(winreg.QueryValueEx(sub, "DriverDesc")[0])
                    ver = str(winreg.QueryValueEx(sub, "DriverVersion")[0])
                    if desc and "Microsoft Basic" not in desc:
                        gpus.append({"name": desc, "driver": ver})
                except Exception:
                    continue
        except Exception:
            pass
    return gpus


def make_backup(files, backup_dir):
    """Zip explicitly selected original files; returns zip path. Never touches the source files."""
    chosen = [Path(f) for f in (files or []) if Path(f).is_file()]
    if not chosen:
        raise ValueError("没有选择可备份的文件")
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    out = backup_dir / ("dlss_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for src in chosen:
            zf.write(src, arcname=src.name)
    return str(out)


def restore_backup(zip_path, target_dir):
    """Restore files from a backup zip to an explicitly chosen directory (basename only)."""
    zip_path = Path(zip_path); target = Path(target_dir)
    if not zip_path.is_file():
        raise ValueError("备份文件不存在")
    if not target.is_dir():
        raise ValueError("还原目标目录不存在，请先选择游戏目录")
    restored = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            name = Path(info.filename).name
            if not name or info.is_dir():
                continue
            dest = target / name
            with zf.open(info) as src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
            restored.append(str(dest))
    return restored
