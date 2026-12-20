import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

ApplicationWindow {
    id: root
    width: 1340
    height: 860
    minimumWidth: 1120
    minimumHeight: 720
    visible: backend.mainVisible
    title: backend.appName + "  v" + backend.version
    color: backend.palette.bg
    font.family: backend.fontFamily
    flags: Qt.Window | Qt.FramelessWindowHint
    property int titlebarHeight: 38
    property bool wipeActive: false
    property real wipeRadius: 0
    property point wipeOrigin: Qt.point(100, 100)

    function fs(n) { return Math.max(8, Math.round(n * backend.fontScale)) }
    function sourceFor(page) {
        if (page === "account") return "AccountPage.qml"
        if (page === "rotation") return "RotationPage.qml"
        if (page === "guide") return "GuidePage.qml"
        if (page === "about") return "AboutPage.qml"
        if (page === "dlss") return "DlssPage.qml"
        return "CurrencyPage.qml"
    }
    property string pendingSource: ""
    property int currentNav: backend.currentPage === "guide" ? 1 : (backend.currentPage === "account" ? 2 : (backend.currentPage === "rotation" ? 3 : 0))

    onClosing: function(close) {
        if (backend.closeAction === "tray") {
            close.accepted = false
            backend.hideToTray()
        } else {
            close.accepted = true
            backend.exitApp()
        }
    }

    Connections {
        target: backend
        function onCurrentPageChanged() {
            var src = root.sourceFor(backend.currentPage)
            if (pageLoader.source.toString() === src) return
            root.pendingSource = src
            if (!outAnim.running) outAnim.restart()
        }
        function onMainVisibilityChanged() {
            if (!backend.mainVisible) {
                if (backend.trayReleaseUi) {
                    pageLoader.source = ""
                    root.pendingSource = ""
                }
            } else if (pageLoader.source.toString() === "") {
                pageLoader.source = root.sourceFor(backend.currentPage)
            }
        }
    }


    // 自定义标题栏：仿参考工具的圆形展开主题切换 + 原生窗口控制
    Rectangle {
        id: titleBar
        anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right
        height: root.titlebarHeight; z: 100
        color: backend.hasBackground ? "transparent" : backend.palette.sidebar
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: backend.palette.borderSoft }
        MouseArea {
            id: titleDrag
            anchors.fill: parent; acceptedButtons: Qt.LeftButton
            onPressed: root.startSystemMove()
            onDoubleClicked: root.visibility = root.visibility === Window.Maximized ? Window.Windowed : Window.Maximized
        }
        Image { x: 12; y: 8; width: 22; height: 22; source: backend.iconSource; fillMode: Image.PreserveAspectFit; smooth: true }
            Text { x: 42; y: 9; text: backend.appName + "  ·  v" + backend.version; color: backend.palette.text; font.pixelSize: root.fs(12); font.bold: true }
        Row {
            anchors.right: parent.right; anchors.top: parent.top
            spacing: 0
            Rectangle {
                id: themeButton; width: 44; height: root.titlebarHeight; color: themeArea.containsMouse ? backend.palette.sidebarHover : "transparent"
                Text { anchors.centerIn: parent; text: backend.themeMode === "dark" ? "☾" : "☀"; color: backend.palette.text; font.pixelSize: root.fs(17) }
                MouseArea { id: themeArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.toggleThemeAnimated() }
                Rectangle {
                    visible: themeArea.containsMouse; z: 300
                    x: -34; y: parent.height + 4; width: 112; height: 30; radius: 7; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.border
                    Text { anchors.centerIn: parent; text: backend.themeMode === "dark" ? "浅色模式" : "深色模式"; color: backend.palette.text; font.pixelSize: root.fs(9) }
                }
            }
            Rectangle { width: 42; height: root.titlebarHeight; color: minArea.containsMouse ? backend.palette.sidebarHover : "transparent"
                Text { anchors.centerIn: parent; text: "—"; color: backend.palette.text; font.pixelSize: root.fs(13) }
                MouseArea { id: minArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.showMinimized() }
            }
            Rectangle { width: 42; height: root.titlebarHeight; color: maxArea.containsMouse ? backend.palette.sidebarHover : "transparent"
                Text { anchors.centerIn: parent; text: "□"; color: backend.palette.text; font.pixelSize: root.fs(15) }
                MouseArea { id: maxArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.visibility = root.visibility === Window.Maximized ? Window.Windowed : Window.Maximized }
            }
            Rectangle { width: 46; height: root.titlebarHeight; color: closeArea.containsMouse ? "#C42B1C" : "transparent"
                Text { anchors.centerIn: parent; text: "✕"; color: closeArea.containsMouse ? "#FFFFFF" : backend.palette.text; font.pixelSize: root.fs(13) }
                MouseArea { id: closeArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.close() }
            }
        }
    }

    function toggleThemeAnimated() {
        var p = themeButton.mapToItem(root.contentItem, themeButton.width / 2, themeButton.height / 2)
        root.wipeOrigin = Qt.point(p.x, p.y)
        var snap = backend.captureThemeSnapshot(root)
        if (snap && snap.length > 0) {
            oldThemeImage.source = snap
            root.wipeRadius = 0
            root.wipeActive = true
            backend.toggleTheme()
            revealAnim.to = Math.sqrt(root.width * root.width + root.height * root.height)
            revealAnim.restart()
        } else {
            backend.toggleTheme()
        }
    }

    Image { id: oldThemeImage; anchors.fill: parent; visible: false; fillMode: Image.Stretch; source: ""; z: 400 }
    Canvas {
        id: themeWipe; anchors.fill: parent; visible: root.wipeActive; z: 401
        property real radius: root.wipeRadius
        property point center: root.wipeOrigin
        onRadiusChanged: requestPaint()
        onVisibleChanged: if (visible) requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            ctx.clearRect(0, 0, width, height)
            if (oldThemeImage.status !== Image.Ready) return
            ctx.save()
            ctx.beginPath()
            ctx.rect(0, 0, width, height)
            ctx.arc(center.x, center.y, Math.max(0, radius), 0, Math.PI * 2, true)
            ctx.clip("evenodd")
            ctx.drawImage(oldThemeImage, 0, 0, width, height)
            ctx.restore()
        }
    }
    NumberAnimation { id: revealAnim; target: root; property: "wipeRadius"; duration: 650; easing.type: Easing.OutCubic; onFinished: { root.wipeActive = false; oldThemeImage.source = "" } }

    // 背景：整窗连续的壁纸（GPU 合成），卡片保持不透明。
    Rectangle {
        anchors.fill: parent
        color: backend.palette.bg
        Image {
            anchors.fill: parent
            source: backend.backgroundSource
            fillMode: Image.PreserveAspectCrop
            asynchronous: false
            cache: false
            visible: backend.hasBackground
            opacity: backend.hasBackground ? Math.max(0, Math.min(1, 1 - backend.backgroundTransparency / 100)) : 0
        }
        Rectangle {
            anchors.fill: parent
            color: backend.palette.bg
            opacity: backend.hasBackground ? 0.10 : 0
        }
    }

    // 左侧导航。使用透明/半透明高亮而非整块不透明底色。
    Rectangle {
        id: sidebar
        width: 228
        anchors.left: parent.left
        anchors.top: titleBar.bottom
        anchors.bottom: parent.bottom
        color: backend.hasBackground ? "transparent" : backend.palette.sidebar
        Behavior on color { ColorAnimation { duration: 160 } }

        Item {
            x: 16; y: 18; width: parent.width - 32; height: 58
            Image {
                width: 50; height: 50
                source: backend.iconSource
                fillMode: Image.PreserveAspectFit
                smooth: true
                mipmap: true
            }
            Text {
                x: 62; y: 4
                text: backend.appName
                color: backend.palette.text
                font.pixelSize: root.fs(18)
                font.bold: true
            }
            Text {
                x: 63; y: 31
                text: "AUTO TOOLKIT"
                color: backend.palette.dim
                font.pixelSize: root.fs(8)
                font.letterSpacing: 0.8
            }
        }
        Rectangle {
            x: 16; y: 88; width: parent.width - 32; height: 1
            color: backend.palette.borderSoft
        }
        Text {
            x: 22; y: 101; text: "工作台"
            color: backend.palette.dim
            font.pixelSize: root.fs(9)
            font.bold: true
        }

        Column {
            x: 10; y: 126; width: sidebar.width - 20; spacing: 4
            Repeater {
                model: [
                    { key: "currency", title: "货币战争工作台", sub: "投资环境 · 词缀刷取" },
                    { key: "guide", title: "跑图工作台", sub: "攻略视频 · 跟跑" },
                    { key: "account", title: "账号工作台", sub: "角色 · 光锥 · 遗器" },
                    { key: "rotation", title: "排轴工作台", sub: "离线排轴 · 实战建议" },
                    { key: "dlss", title: "DLSS5部署", sub: "安全向导 · 备份还原" }
                ]
                Rectangle {
                    id: navItem
                    width: parent.width; height: 64; radius: 13
                    readonly property bool active: backend.currentPage === modelData.key
                    property bool hovered: false
                    color: active ? backend.palette.accentSoft : (hovered ? backend.palette.sidebarHover : "transparent")
                    border.width: active ? 1 : 0
                    border.color: active ? backend.palette.accentBorder : "transparent"
                    Behavior on color { ColorAnimation { duration: 120 } }
                    Rectangle {
                        x: 1; y: 16; width: 3; height: 32; radius: 2
                        color: backend.palette.accent
                        opacity: navItem.active ? 1 : 0
                        Behavior on opacity { NumberAnimation { duration: 120 } }
                    }
                    Text {
                        x: 16; y: 10
                        text: modelData.title
                        color: navItem.active ? backend.palette.text : backend.palette.textSoft
                        font.pixelSize: root.fs(14); font.bold: true
                    }
                    Text {
                        x: 16; y: 36
                        text: modelData.sub
                        color: navItem.active ? backend.palette.accent : backend.palette.muted
                        font.pixelSize: root.fs(9)
                    }
                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onEntered: navItem.hovered = true
                        onExited: navItem.hovered = false
                        onClicked: backend.goPage(modelData.key)
                    }
                }
            }
        }

        // 底部关于入口（在设置上方）
        Rectangle {
            id: aboutButton
            anchors.left: parent.left; anchors.leftMargin: 18
            anchors.right: parent.right; anchors.rightMargin: 18
            anchors.bottom: settingsButton.top; anchors.bottomMargin: 8
            height: 40; radius: 11
            color: aboutArea.containsMouse ? backend.palette.surface2 : "transparent"
            border.width: 1; border.color: backend.palette.borderSoft
            Behavior on color { ColorAnimation { duration: 120 } }
            Text { anchors.left: parent.left; anchors.leftMargin: 14; anchors.verticalCenter: parent.verticalCenter; text: "ⓘ  关于"; color: backend.palette.text; font.pixelSize: root.fs(11) }
            MouseArea { id: aboutArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: backend.goPage("about") }
        }
        // 底部设置入口
        Rectangle {
            id: settingsButton
            anchors.left: parent.left; anchors.leftMargin: 18
            anchors.right: parent.right; anchors.rightMargin: 18
            anchors.bottom: versionText.top; anchors.bottomMargin: 14
            height: 40; radius: 11
            color: settingsArea.containsMouse ? backend.palette.surface2 : "transparent"
            border.width: 1; border.color: backend.palette.borderSoft
            Behavior on color { ColorAnimation { duration: 120 } }
            Text {
                anchors.left: parent.left; anchors.leftMargin: 14
                anchors.verticalCenter: parent.verticalCenter
                text: "⚙  设置"
                color: backend.palette.text
                font.pixelSize: root.fs(11)
            }
            MouseArea {
                id: settingsArea
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: backend.openSettings()
            }
        }
        Text {
            id: versionText
            anchors.left: parent.left; anchors.leftMargin: 20
            anchors.bottom: footerText.top; anchors.bottomMargin: 6
            text: "v" + backend.version
            color: backend.palette.dim; font.pixelSize: root.fs(9)
        }
        Text {
            id: footerText
            anchors.left: parent.left; anchors.leftMargin: 20
            anchors.bottom: parent.bottom; anchors.bottomMargin: 14
            text: "LOCAL  ·  非官方工具"
            color: backend.palette.dim; font.pixelSize: root.fs(8)
        }
    }

    // 页面容器：每页是独立 GPU 图层，先淡出旧页再载入新页并上滑淡入。
    Item {
        id: pageHost
        anchors.left: sidebar.right
        anchors.top: titleBar.bottom
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        anchors.topMargin: 16
        anchors.bottomMargin: 14
        clip: false

        Loader {
            id: pageLoader
            anchors.fill: parent
            source: "CurrencyPage.qml"
            opacity: 1
            transform: Translate { id: pageOffset; x: 0 }
        }
    }

    NumberAnimation {
        id: outAnim
        target: pageLoader
        property: "opacity"
        to: 0
        duration: 85
        easing.type: Easing.InCubic
        onFinished: {
            if (root.pendingSource !== "") {
                pageLoader.source = root.pendingSource
                pageLoader.opacity = 0
                pageOffset.x = 16
                enterAnim.restart()
            }
        }
    }
    ParallelAnimation {
        id: enterAnim
        NumberAnimation { target: pageLoader; property: "opacity"; from: 0; to: 1; duration: 200; easing.type: Easing.OutCubic }
        NumberAnimation { target: pageOffset; property: "x"; from: 16; to: 0; duration: 250; easing.type: Easing.OutCubic }
    }

    SettingsWindow { id: settingsWindow }
}
