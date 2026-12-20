# -*- coding: utf-8 -*-
"""v4 GPU UI entry: PySide6 + Qt Quick (QML) with Direct3D 11 RHI."""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Qt Quick selects the GPU renderer; Direct3D 11 is Qt's Windows default.
def _prefer_d3d11() -> None:
    try:
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Direct3D11)
    except Exception:
        pass


def main(smoke_ms: int = 0) -> int:
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    _prefer_d3d11()
    from PySide6.QtCore import QUrl, Qt, QTimer
    from PySide6.QtGui import QFont, QIcon, QGuiApplication
    from PySide6.QtWidgets import QApplication
    from PySide6.QtQml import QQmlApplicationEngine

    from .config import APP_NAME, APP_VERSION, RESOURCE_DIR
    from .qt_backend import UiBackend

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("LocalToolkit")
    app.setQuitOnLastWindowClosed(False)
    icon_path = RESOURCE_DIR / "assets" / "app_icon_256.png"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    qml_dir = RESOURCE_DIR / "hsrbot" / "qml"
    if not (qml_dir / "Main.qml").is_file():
        qml_dir = Path(__file__).resolve().parent / "qml"

    backend = UiBackend()

    def build_ui():
        """Create a fresh QML engine/window; used initially and after tray memory release."""
        eng = QQmlApplicationEngine()
        eng.rootContext().setContextProperty("backend", backend)
        eng.addImportPath(str(qml_dir))
        eng.load(QUrl.fromLocalFile(str(qml_dir / "Main.qml")))
        if not eng.rootObjects():
            return None
        win = eng.rootObjects()[0]
        try:
            if hasattr(win, "setIcon") and icon_path.is_file():
                win.setIcon(QIcon(str(icon_path)))
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                geo = screen.availableGeometry()
                w = min(1340, max(1120, geo.width() - 80))
                h = min(860, max(720, geo.height() - 80))
                win.setWidth(w); win.setHeight(h)
                win.setX(geo.x() + (geo.width() - w) // 2)
                win.setY(geo.y() + (geo.height() - h) // 2)
        except Exception:
            pass
        backend.attachWindow(win, eng)
        return eng

    backend.setUiFactory(build_ui)
    engine = build_ui()
    if engine is None:
        return 1
    # Only the backend keeps the active engine/window references; local refs must not pin old UI in memory.
    engine = None
    window = None
    app.aboutToQuit.connect(backend.shutdown)
    if smoke_ms > 0:
        QTimer.singleShot(max(500, int(smoke_ms)), app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
