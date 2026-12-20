import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    anchors.fill: parent
    function fs(n) { return Math.max(8, Math.round(n * backend.fontScale)) }
    property string urlText: backend.guideInputUrl || ""

    Rectangle {
        anchors.fill: parent
        radius: 22
        color: backend.palette.panel
        border.color: backend.palette.border
        border.width: 1

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 26
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                ColumnLayout { spacing: 2
                    Text { text: "跑图工作台"; color: backend.palette.text; font.pixelSize: page.fs(21); font.bold: true }
                    Text { text: "粘贴攻略视频链接，打开专门的跟跑浏览器窗口；视频按键全局可控制。"; color: backend.palette.muted; font.pixelSize: page.fs(10) }
                }
                Item { Layout.fillWidth: true }
                Text { text: "GUIDE RUNNER  /  LOCAL"; color: backend.palette.dim; font.pixelSize: page.fs(8); font.letterSpacing: 1 }
            }

            RowLayout {
                Layout.fillWidth: true; spacing: 8
                Rectangle {
                    Layout.fillWidth: true; height: 42; radius: 12
                    color: backend.palette.field; border.width: 1; border.color: backend.palette.border
                    TextInput {
                        id: urlInput; anchors.fill: parent; anchors.leftMargin: 13; anchors.rightMargin: 13
                        verticalAlignment: TextInput.AlignVCenter
                        text: page.urlText; color: backend.palette.text; selectionColor: backend.palette.accent
                        font.pixelSize: page.fs(11); selectByMouse: true
                        onTextChanged: page.urlText = text
                        onAccepted: backend.runGuide(page.urlText)
                        clip: true
                        Text { anchors.verticalCenter: parent.verticalCenter; visible: urlInput.text.length === 0; text: "输入攻略视频网址，例如 https://www.bilibili.com/video/..."; color: backend.palette.dim; font.pixelSize: page.fs(10) }
                    }
                }
                Rectangle {
                    width: 66; height: 42; radius: 12; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.borderSoft
                    Text { anchors.centerIn: parent; text: "清除"; color: backend.palette.muted; font.pixelSize: page.fs(10) }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { page.urlText = ""; backend.clearGuideInputUrl() } }
                }
                Rectangle {
                    width: 94; height: 42; radius: 12; color: backend.palette.accent
                    Text { anchors.centerIn: parent; text: "运行"; color: backend.palette.onAccent; font.pixelSize: page.fs(12); font.bold: true }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { backend.setGuideInputUrl(page.urlText); backend.runGuide(page.urlText) } }
                }
            }
            Text { Layout.fillWidth: true; visible: (backend.guideMessage || "") !== ""; text: backend.guideMessage || ""; color: backend.palette.accent; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }

            Rectangle { Layout.fillWidth: true; height: 1; color: backend.palette.borderSoft; Layout.topMargin: 2 }

            Text { text: "窗口设置"; color: backend.palette.text; font.pixelSize: page.fs(12); font.bold: true }
            Flow {
                Layout.fillWidth: true; spacing: 10
                Repeater {
                    model: [
                        { key: "transparent", title: "窗口透明度", checked: backend.guideTransparent },
                        { key: "always_on_top", title: "窗口置顶", checked: backend.guideAlwaysOnTop },
                        { key: "frameless", title: "无边框", checked: backend.guideFrameless },
                        { key: "mouse_through", title: "鼠标穿透", checked: backend.guideMouseThrough }
                    ]
                    Rectangle {
                        width: 138; height: 34; radius: 10
                        color: modelData.checked ? backend.palette.accentSoft : backend.palette.surface2
                        border.width: 1; border.color: modelData.checked ? backend.palette.accentBorder : backend.palette.borderSoft
                        Text { anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter; text: (modelData.checked ? "✓ " : "○ ") + modelData.title; color: modelData.checked ? backend.palette.text : backend.palette.muted; font.pixelSize: page.fs(10) }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { if (modelData.key === "transparent") backend.setGuideSetting("transparent", !backend.guideTransparent); else if (modelData.key === "always_on_top") backend.setGuideSetting("always_on_top", !backend.guideAlwaysOnTop); else if (modelData.key === "frameless") backend.setGuideSetting("frameless", !backend.guideFrameless); else backend.setGuideSetting("mouse_through", !backend.guideMouseThrough) } }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 10; visible: backend.guideTransparent
                Text { text: "不透明度"; color: backend.palette.muted; font.pixelSize: page.fs(9) }
                Slider { Layout.preferredWidth: 210; from: 25; to: 100; stepSize: 1; value: backend.guideOpacity; onMoved: backend.setGuideSetting("opacity", Math.round(value)) }
                Text { text: backend.guideOpacity + "%"; color: backend.palette.text; font.pixelSize: page.fs(10); Layout.preferredWidth: 40 }
            }

            Text { text: "快捷键（浏览器窗口未聚焦时也生效）"; color: backend.palette.text; font.pixelSize: page.fs(11); font.bold: true; Layout.topMargin: 2 }
            RowLayout {
                Layout.fillWidth: true; spacing: 10
                Repeater {
                    model: [
                        { key: "hotkey_forward", title: "快进 5 秒", value: backend.guideHotkeyForward, hint: "=" },
                        { key: "hotkey_back", title: "后退 5 秒", value: backend.guideHotkeyBack, hint: "-" },
                        { key: "hotkey_play", title: "暂停 / 播放", value: backend.guideHotkeyPlay, hint: "0" }
                    ]
                    RowLayout {
                        spacing: 5
                        Text { text: modelData.title; color: backend.palette.muted; font.pixelSize: page.fs(9) }
                        Rectangle { width: 54; height: 30; radius: 8; color: backend.palette.field; border.width: 1; border.color: backend.palette.border
                            TextInput { id: hk; anchors.fill: parent; horizontalAlignment: TextInput.AlignHCenter; verticalAlignment: TextInput.AlignVCenter; text: modelData.value; color: backend.palette.text; font.pixelSize: page.fs(11); maximumLength: 8; selectByMouse: true; onEditingFinished: backend.setGuideSetting(modelData.key, text) }
                        }
                    }
                }
            }
            Text { Layout.fillWidth: true; text: "默认：快进 =，后退 -，暂停/播放 0。快捷键可修改为单个字符或 Left / Right / Space。" ; color: backend.palette.dim; font.pixelSize: page.fs(8) }

            Rectangle { Layout.fillWidth: true; height: 1; color: backend.palette.borderSoft }

            RowLayout {
                Layout.fillWidth: true
                Text { text: "历史浏览记录"; color: backend.palette.text; font.pixelSize: page.fs(12); font.bold: true }
                Item { Layout.fillWidth: true }
                Rectangle { width: 82; height: 28; radius: 8; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.borderSoft
                    Text { anchors.centerIn: parent; text: "清空历史"; color: backend.palette.muted; font.pixelSize: page.fs(9) }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: backend.clearGuideHistory() }
                }
            }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true; radius: 12; color: backend.palette.bg; border.width: 1; border.color: backend.palette.borderSoft
                ListView {
                    id: historyList; anchors.fill: parent; anchors.margins: 8; spacing: 6; clip: true
                    model: backend.guideHistory
                    delegate: Rectangle {
                        width: historyList.width; height: 48; radius: 9; color: historyMouse.containsMouse ? backend.palette.surface2 : backend.palette.surface
                        ColumnLayout { anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10; anchors.topMargin: 5; anchors.bottomMargin: 5; spacing: 1
                            Text { Layout.fillWidth: true; text: modelData.url; color: backend.palette.text; font.pixelSize: page.fs(9); elide: Text.ElideRight }
                            Text { text: modelData.time || ""; color: backend.palette.dim; font.pixelSize: page.fs(8) }
                        }
                        MouseArea { id: historyMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { page.urlText = modelData.url; backend.runGuide(modelData.url) } }
                    }
                    Text { anchors.centerIn: parent; visible: historyList.count === 0; text: "还没有浏览记录，输入网址开始跟跑吧"; color: backend.palette.dim; font.pixelSize: page.fs(10) }
                }
            }
        }
    }
}
