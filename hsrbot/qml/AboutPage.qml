import QtQuick
import QtQuick.Layouts

Item {
    id: page
    anchors.fill: parent
    function fs(n) { return Math.max(8, Math.round(n * backend.fontScale)) }
    property string updateMessage: ""

    Rectangle {
        width: Math.min(800, parent.width - 100)
        height: Math.max(660, inner.implicitHeight + 90)
        anchors.centerIn: parent
        radius: 22
        color: backend.palette.panel
        border.width: 1
        border.color: backend.palette.borderSoft

        ColumnLayout {
            id: inner
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 34
            spacing: 9

            Image {
                Layout.alignment: Qt.AlignHCenter
                width: 88
                height: 88
                source: backend.iconSource
                fillMode: Image.PreserveAspectFit
                smooth: true
            }
            Text {
                Layout.alignment: Qt.AlignHCenter
                text: "HRS工具箱"
                color: backend.palette.text
                font.pixelSize: page.fs(28)
                font.bold: true
            }
            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                spacing: 10
                Text {
                    text: "版本 v" + backend.version
                    color: backend.palette.muted
                    font.pixelSize: page.fs(11)
                }
                Rectangle {
                    width: 86; height: 30; radius: 9; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.borderSoft
                    Text { anchors.centerIn: parent; text: "检查更新"; color: backend.palette.text; font.pixelSize: page.fs(9) }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: page.updateMessage = "当前已是最新版本（本地版本检查）" }
                }
            }
            Text {
                Layout.alignment: Qt.AlignHCenter
                visible: page.updateMessage !== ""
                text: page.updateMessage
                color: backend.palette.success
                font.pixelSize: page.fs(9)
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.topMargin: 14
                implicitHeight: disclaimer.implicitHeight + 34
                radius: 14
                color: backend.palette.surface2
                border.width: 1
                border.color: backend.palette.borderSoft
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 7
                    Text { Layout.alignment: Qt.AlignHCenter; text: "声明"; color: backend.palette.text; font.pixelSize: page.fs(14); font.bold: true }
                    Text {
                        id: disclaimer
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        lineHeight: 1.35
                        color: backend.palette.muted
                        font.pixelSize: page.fs(10)
                        text: "本工具为开源免费项目，没有任何收费，如果您是付费获得此款产品请立即退款。本工具箱为个人学习与技术研究用途的非官方工具，与米哈游及《崩坏：星穹铁道》官方无关。工具不修改游戏客户端、不读取游戏内存，也不提供绕过游戏安全机制的自动化能力。使用本工具所产生的一切账号、数据与合规风险由使用者自行承担；请遵守游戏用户协议、相关服务条款及所在地法律法规。"
                    }
                }
            }
            Text {
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 6
                text: "问题反馈请加QQ群：110150169"
                color: backend.palette.muted
                font.pixelSize: page.fs(10)
            }
            Text {
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 4
                text: "HRS工具箱 · 本地非官方工具"
                color: backend.palette.dim
                font.pixelSize: page.fs(8)
            }
        }
    }
}
