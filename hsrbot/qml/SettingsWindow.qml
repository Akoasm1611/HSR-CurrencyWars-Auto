import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

Window {
    id: win
    width: 900
    height: 720
    minimumWidth: 820
    minimumHeight: 600
    visible: backend.settingsOpen && backend.mainVisible
    title: "设置 · " + backend.appName
    flags: Qt.Window
    transientParent: null
    color: backend.palette.bg
    property int tab: 0

    function fs(n) { return Math.max(9, Math.round(n * backend.fontScale)) }

    onClosing: backend.closeSettings()
    onVisibleChanged: {
        if (visible) Qt.callLater(win.requestActivate)
    }
    Connections {
        target: backend
        function onSettingsRaiseRequested() {
            win.raise()
            win.requestActivate()
        }
    }

    component SmallButton: Rectangle {
        id: btn
        property string label: ""
        property bool primary: false
        signal clicked()
        height: 32; radius: 10
        implicitWidth: labelText.implicitWidth + 24
        color: !enabled ? backend.palette.surface2 : (mouse.containsMouse ? (primary ? backend.palette.accentHover : backend.palette.surface3) : (primary ? backend.palette.accent : backend.palette.surface2))
        border.width: primary ? 0 : 1; border.color: backend.palette.border
        opacity: enabled ? 1 : 0.5
        Behavior on color { ColorAnimation { duration: 110 } }
        Text { id: labelText; anchors.centerIn: parent; text: btn.label; color: btn.primary ? backend.palette.onAccent : backend.palette.muted; font.pixelSize: win.fs(10) }
        MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; enabled: btn.enabled; cursorShape: Qt.PointingHandCursor; onClicked: btn.clicked() }
    }

    component TabButton: Rectangle {
        id: tabBtn
        property int index: 0
        property string label: ""
        width: 112; height: 34; radius: 10
        readonly property bool active: win.tab === index
        color: active ? backend.palette.accent : backend.palette.surface2
        Behavior on color { ColorAnimation { duration: 110 } }
        Text { anchors.centerIn: parent; text: tabBtn.label; color: tabBtn.active ? backend.palette.onAccent : backend.palette.muted; font.pixelSize: win.fs(10) }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: win.tab = tabBtn.index }
    }

    component ChoiceButton: Rectangle {
        property string label: ""
        property bool active: false
        signal clicked()
        width: 118; height: 32; radius: 10
        color: active ? backend.palette.accent : backend.palette.surface2
        Behavior on color { ColorAnimation { duration: 110 } }
        Text { anchors.centerIn: parent; text: parent.label; color: parent.active ? backend.palette.onAccent : backend.palette.textSoft; font.pixelSize: win.fs(10); font.bold: parent.active }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: parent.clicked() }
    }

    component SliderRow: RowLayout {
        id: srow
        property real value: 0
        property real minimum: 0
        property real maximum: 100
        property string label: ""
        signal moved(real value)
        Layout.fillWidth: true
        spacing: 14
        Text { text: srow.label; color: backend.palette.muted; font.pixelSize: win.fs(10); Layout.preferredWidth: 150 }
        Slider {
            id: slider
            Layout.fillWidth: true
            from: srow.minimum; to: srow.maximum; stepSize: 1
            value: srow.value
            onMoved: srow.moved(value)
            background: Rectangle {
                x: slider.leftPadding; y: slider.topPadding + slider.availableHeight / 2 - height / 2
                width: slider.availableWidth; height: 6; radius: 3; color: backend.palette.surface3
                Rectangle { width: parent.width * Math.max(0, Math.min(1, (slider.value - slider.from) / (slider.to - slider.from))); height: parent.height; radius: 3; color: backend.palette.accent }
            }
            handle: Rectangle {
                x: slider.leftPadding + slider.visualPosition * (slider.availableWidth - width)
                y: slider.topPadding + slider.availableHeight / 2 - height / 2
                width: 20; height: 20; radius: 10; color: backend.palette.accent; border.width: 2; border.color: backend.palette.surface
            }
        }
    }

    Rectangle {
        anchors.fill: parent
        color: backend.palette.bg
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 26; spacing: 8
            Text { text: "设置"; color: backend.palette.text; font.pixelSize: win.fs(25); font.bold: true }
            Text { text: "所有更改实时生效并自动保存 · 滚轮可上下滚动"; color: backend.palette.muted; font.pixelSize: win.fs(10) }
            Item { height: 3 }
            Row { spacing: 8
                TabButton { index: 0; label: "个性化" }
                TabButton { index: 1; label: "基础设置" }
            }
            Item { height: 2 }

            ScrollView {
                id: settingsScroll
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true
                contentWidth: availableWidth
                contentHeight: win.tab === 0 ? personalCol.implicitHeight + 8 : basicCol.implicitHeight + 8
                ScrollBar.vertical: ScrollBar { width: 8; policy: ScrollBar.AsNeeded }

                ColumnLayout {
                    id: personalCol
                    width: settingsScroll.availableWidth
                    visible: win.tab === 0
                    spacing: 8

                    Rectangle { Layout.fillWidth: true; implicitHeight: modeCol.implicitHeight + 22; radius: 15; color: backend.palette.surface; border.width: 1; border.color: backend.palette.borderSoft
                        ColumnLayout { id: modeCol; x: 16; y: 10; width: parent.width - 32; spacing: 8
                            RowLayout { Layout.fillWidth: true
                                Text { text: "外观模式"; color: backend.palette.text; font.pixelSize: win.fs(15); font.bold: true }
                                Item { Layout.fillWidth: true }
                                Text { text: "APPEARANCE"; color: backend.palette.dim; font.pixelSize: win.fs(8); font.letterSpacing: 0.5 }
                            }
                            RowLayout { Layout.fillWidth: true
                                Text { text: "选择深色或浅色界面"; color: backend.palette.muted; font.pixelSize: win.fs(10); Layout.fillWidth: true }
                                Row { spacing: 4
                                    ChoiceButton { label: "深色模式"; active: backend.themeMode === "dark"; onClicked: backend.setThemeMode("dark") }
                                    ChoiceButton { label: "浅色模式"; active: backend.themeMode === "light"; onClicked: backend.setThemeMode("light") }
                                }
                            }
                        }
                    }

                    Rectangle { Layout.fillWidth: true; implicitHeight: accentCol.implicitHeight + 22; radius: 15; color: backend.palette.surface; border.width: 1; border.color: backend.palette.borderSoft
                        ColumnLayout { id: accentCol; x: 16; y: 10; width: parent.width - 32; spacing: 7
                            RowLayout { Layout.fillWidth: true
                                Text { text: "主题颜色"; color: backend.palette.text; font.pixelSize: win.fs(15); font.bold: true }
                                Item { Layout.fillWidth: true }
                                Text { text: "ACCENT  " + backend.accent; color: backend.palette.dim; font.pixelSize: win.fs(8) }
                            }
                            Row {
                                spacing: 6
                                Repeater { model: backend.accentPresets
                                    Rectangle {
                                        width: 32; height: 28; radius: 9; color: modelData
                                        border.width: backend.accent === modelData ? 2 : 0; border.color: backend.palette.text
                                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: backend.setAccent(modelData) }
                                    }
                                }
                                SmallButton { label: "自定义颜色…"; height: 28; onClicked: backend.chooseAccent() }
                            }
                        }
                    }

                    Rectangle { Layout.fillWidth: true; implicitHeight: bgCol.implicitHeight + 22; radius: 15; color: backend.palette.surface; border.width: 1; border.color: backend.palette.borderSoft
                        ColumnLayout { id: bgCol; x: 16; y: 10; width: parent.width - 32; spacing: 7
                            RowLayout { Layout.fillWidth: true
                                Text { text: "背景图片"; color: backend.palette.text; font.pixelSize: win.fs(15); font.bold: true }
                                Item { Layout.fillWidth: true }
                                Text { text: "WALLPAPER"; color: backend.palette.dim; font.pixelSize: win.fs(8); font.letterSpacing: 0.5 }
                            }
                            Rectangle {
                                Layout.preferredWidth: 360; Layout.preferredHeight: 110; radius: 10; color: backend.palette.surface2; clip: true
                                Image { anchors.fill: parent; source: backend.backgroundSource; fillMode: Image.PreserveAspectCrop; visible: backend.hasBackground; opacity: backend.hasBackground ? Math.max(0, Math.min(1, 1 - backend.backgroundTransparency / 100)) : 0 }
                                Text { anchors.centerIn: parent; visible: !backend.hasBackground; text: "未设置背景图"; color: backend.palette.muted; font.pixelSize: win.fs(10) }
                            }
                            RowLayout { Layout.fillWidth: true
                                Text { Layout.fillWidth: true; text: backend.hasBackground ? "background.png" : "未设置背景图"; color: backend.palette.muted; font.pixelSize: win.fs(9) }
                                SmallButton { label: "移除背景"; height: 28; onClicked: backend.removeBackground() }
                                SmallButton { label: "选择图片…"; height: 28; onClicked: backend.chooseBackground() }
                            }
                        }
                    }

                    Rectangle { Layout.fillWidth: true; implicitHeight: transCol.implicitHeight + 20; radius: 15; color: backend.palette.surface; border.width: 1; border.color: backend.palette.borderSoft
                        ColumnLayout { id: transCol; x: 16; y: 10; width: parent.width - 32; spacing: 6
                            Text { text: "图片透明度"; color: backend.palette.text; font.pixelSize: win.fs(15); font.bold: true }
                            SliderRow { label: "透明度 " + Math.round(backend.backgroundTransparency) + "%"; value: backend.backgroundTransparency; minimum: 0; maximum: 100; onMoved: function(v) { backend.setBackgroundTransparency(v) } }
                            Text { Layout.fillWidth: true; text: "透明度越高，图片越透明：0% 完全不透明，100% 完全看不见（显示主题底色）。"; color: backend.palette.dim; font.pixelSize: win.fs(8); wrapMode: Text.WordWrap }
                            Rectangle { Layout.fillWidth: true; height: 1; color: backend.palette.borderSoft; Layout.topMargin: 4 }
                            RowLayout { Layout.fillWidth: true; spacing: 12; Layout.topMargin: 2
                                ColumnLayout { Layout.fillWidth: true; spacing: 2
                                    Text { text: "工作台卡片透明"; color: backend.palette.text; font.pixelSize: win.fs(11); font.bold: true }
                                    Text { Layout.fillWidth: true; text: backend.hasBackground ? "开启后工作台卡片改为半透明，让背景图透出。" : "选择背景图片后生效：开启后工作台卡片改为半透明，让背景图透出。"; color: backend.palette.dim; font.pixelSize: win.fs(9); wrapMode: Text.WordWrap }
                                }
                                Rectangle {
                                    id: panelSwitch
                                    Layout.alignment: Qt.AlignVCenter
                                    width: 44; height: 24; radius: 12
                                    opacity: backend.hasBackground ? 1 : 0.55
                                    color: backend.transparentPanels ? backend.palette.accent : backend.palette.surface3
                                    Behavior on color { ColorAnimation { duration: 150 } }
                                    Rectangle {
                                        width: 18; height: 18; radius: 9; y: 3
                                        x: backend.transparentPanels ? 23 : 3
                                        color: backend.transparentPanels ? backend.palette.onAccent : backend.palette.surface
                                        Behavior on x { NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }
                                    }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: backend.setTransparentPanels(!backend.transparentPanels) }
                                }
                            }
                        }
                    }

                    Rectangle { Layout.fillWidth: true; implicitHeight: fontCol.implicitHeight + 20; radius: 15; color: backend.palette.surface; border.width: 1; border.color: backend.palette.borderSoft
                        ColumnLayout { id: fontCol; x: 16; y: 10; width: parent.width - 32; spacing: 6
                            Text { text: "字体大小"; color: backend.palette.text; font.pixelSize: win.fs(15); font.bold: true }
                            SliderRow { label: "字体大小 " + Math.round(backend.fontPercent) + "%"; value: backend.fontPercent; minimum: 65; maximum: 200; onMoved: function(v) { backend.setFontPercent(v) } }
                        }
                    }
                }

                ColumnLayout {
                    id: basicCol
                    width: settingsScroll.availableWidth
                    visible: win.tab === 1
                    spacing: 8
                    Rectangle { Layout.fillWidth: true; implicitHeight: closeCol.implicitHeight + 22; radius: 15; color: backend.palette.surface; border.width: 1; border.color: backend.palette.borderSoft
                        ColumnLayout { id: closeCol; x: 16; y: 10; width: parent.width - 32; spacing: 8
                            RowLayout { Layout.fillWidth: true
                                Text { text: "关闭主界面时"; color: backend.palette.text; font.pixelSize: win.fs(15); font.bold: true }
                                Item { Layout.fillWidth: true }
                                Text { text: "BEHAVIOR"; color: backend.palette.dim; font.pixelSize: win.fs(8); font.letterSpacing: 0.5 }
                            }
                            Text { Layout.fillWidth: true; text: "点击主窗口右上角关闭按钮时，是直接退出程序，还是隐藏到系统托盘继续运行。"; color: backend.palette.muted; font.pixelSize: win.fs(10); wrapMode: Text.WordWrap }
                            Row { spacing: 4
                                ChoiceButton { label: "退出程序"; width: 112; active: backend.closeAction === "exit"; onClicked: backend.setCloseAction("exit") }
                                ChoiceButton { label: "隐藏到系统托盘"; width: 150; active: backend.closeAction === "tray"; onClicked: backend.setCloseAction("tray") }
                            }
                            Text { Layout.fillWidth: true; text: "隐藏到托盘后：右键托盘图标可“显示主窗口”或“退出程序”；自动化任务继续运行，主窗口可从托盘恢复。"; color: backend.palette.dim; font.pixelSize: win.fs(8); wrapMode: Text.WordWrap }
                        }
                    }
                    Rectangle { Layout.fillWidth: true; implicitHeight: trayCol.implicitHeight + 20; radius: 15; color: backend.palette.surface; border.width: 1; border.color: backend.palette.borderSoft
                        ColumnLayout { id: trayCol; x: 16; y: 10; width: parent.width - 32; spacing: 6
                            RowLayout { Layout.fillWidth: true
                                ColumnLayout { Layout.fillWidth: true; spacing: 2
                                    Text { text: "隐藏到托盘时释放界面内存"; color: backend.palette.text; font.pixelSize: win.fs(11); font.bold: true }
                                    Text { Layout.fillWidth: true; text: backend.closeAction === "tray" ? "隐藏主界面后卸载页面并释放图形资源，降低后台常驻内存；从托盘恢复时重新加载当前页面。" : "只有关闭行为选择“隐藏到系统托盘”后才能开启。当前关闭行为为退出程序。"; color: backend.palette.dim; font.pixelSize: win.fs(9); wrapMode: Text.WordWrap }
                                }
                                Rectangle { width: 44; height: 24; radius: 12; opacity: backend.closeAction === "tray" ? 1 : 0.4
                                    color: backend.trayReleaseUi ? backend.palette.accent : backend.palette.surface3
                                    Behavior on color { ColorAnimation { duration: 150 } }
                                    Rectangle { width: 18; height: 18; radius: 9; y: 3; x: backend.trayReleaseUi ? 23 : 3; color: backend.trayReleaseUi ? backend.palette.onAccent : backend.palette.surface; Behavior on x { NumberAnimation { duration: 150; easing.type: Easing.OutCubic } } }
                                    MouseArea { anchors.fill: parent; enabled: backend.closeAction === "tray"; cursorShape: Qt.PointingHandCursor; onClicked: backend.setTrayReleaseUi(!backend.trayReleaseUi) }
                                }
                            }
                        }
                    }
                }
            }
            Text { Layout.fillWidth: true; horizontalAlignment: Text.AlignRight; text: "所有更改实时生效并已自动保存"; color: backend.palette.dim; font.pixelSize: win.fs(8) }
        }
    }
}
