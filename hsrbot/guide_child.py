# -*- coding: utf-8 -*-
"""Browser child process for the map-running workbench (pywebview + WebView2)."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path


def _video_js(body: str) -> str:
    return (
        "(function(){var vs=document.querySelectorAll('video'); if(!vs.length)return false; var v=null;"
        "for(var i=0;i<vs.length;i++){if(!v||(vs[i].duration||0)>(v.duration||0))v=vs[i];}"
        "try{" + body + "return true;}catch(e){return false;}})()"
    )


def main(url: str) -> int:
    import webview
    # Keep target=_blank / window.open links inside the guide window instead of the default browser.
    try:
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
    except Exception:
        pass
    cmd_file = os.environ.get("HSR_GUIDE_CMD_FILE")
    try:
        win_settings = json.loads(os.environ.get("HSR_GUIDE_WINDOW_SETTINGS") or "{}")
    except Exception:
        win_settings = {}
    frameless = bool(win_settings.get("frameless"))
    width, height = 1180, 760
    try:
        saved_size = json.loads(os.environ.get("HSR_GUIDE_WINDOW_SIZE") or "{}")
        if 320 <= int(saved_size.get("width", 0)) <= 4000 and 240 <= int(saved_size.get("height", 0)) <= 3000:
            width, height = int(saved_size["width"]), int(saved_size["height"])
    except Exception:
        pass
    size_file = os.environ.get("HSR_GUIDE_SIZE_FILE")
    window = webview.create_window(
        "跑图攻略浏览器", url, width=width, height=height,
        resizable=not frameless, frameless=frameless, easy_drag=True,
        on_top=bool(win_settings.get("always_on_top")), shadow=not frameless,
    )

    def remember_size(*_args):
        try:
            w, h = int(window.width), int(window.height)
            if size_file and 320 <= w <= 4000 and 240 <= h <= 3000:
                Path(size_file).write_text(json.dumps({"width": w, "height": h}), encoding="utf-8")
        except Exception:
            pass

    try:
        window.events.resized += remember_size
    except Exception:
        pass
    try:
        window.events.closing += remember_size
    except Exception:
        pass

    def poll_commands():
        last = -1
        while True:
            try:
                if cmd_file and Path(cmd_file).is_file():
                    data = json.loads(Path(cmd_file).read_text(encoding="utf-8"))
                    seq = int(data.get("seq", 0))
                    if seq != last:
                        last = seq
                        action = data.get("action")
                        if action == "seek":
                            delta = float(data.get("delta", 0))
                            js = _video_js(f"v.currentTime=Math.max(0,Math.min(isFinite(v.duration)?v.duration:1e9,v.currentTime+({delta})));")
                        elif action == "toggle":
                            js = _video_js("if(v.paused){v.play();}else{v.pause();}")
                        else:
                            js = None
                        if js:
                            try:
                                window.evaluate_js(js)
                            except Exception:
                                pass
            except Exception:
                pass
            time.sleep(0.12)

    def started():
        threading.Thread(target=poll_commands, daemon=True).start()

    webview.start(started, gui="edgechromium", private_mode=True)
    return 0
