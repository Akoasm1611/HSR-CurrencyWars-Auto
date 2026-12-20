import QtQuick
import QtQuick.Layouts

Item {
    id: page
    anchors.fill: parent
    function fs(n) { return Math.max(8, Math.round(n * backend.fontScale)) }
    property bool acknowledged: false
    readonly property var info: backend.dlssInfo || ({})
    Component.onCompleted: backend.refreshDlssInfo()

    Rectangle {
        anchors.fill: parent
        radius: 22
        color: backend.palette.panel
        border.width: 1
        border.color: backend.palette.border
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 24; spacing: 10
            Text { text: "DLSS5部署 · 安全向导"; color: backend.palette.text; font.pixelSize: page.fs(21); font.bold: true }
            Rectangle {
                Layout.fillWidth: true; implicitHeight: warnText.implicitHeight + 26; radius: 12
                color: backend.palette.surface2; border.width: 1; border.color: backend.palette.gold
                Text { id: warnText; anchors.fill: parent; anchors.margins: 13; wrapMode: Text.WordWrap; color: backend.palette.gold; font.pixelSize: page.fs(10); text: "⚠ 重要：当前没有官方 DLSS5 支持。社区方案涉及 DLL 替换/注入、反作弊适配和第三方文件，可能导致账号处罚、游戏崩溃、更新失效或恶意软件风险。本页只做只读检测、教程链接和备份/还原，不会自动下载 DLL、不会注入进程、不会绕过反作弊。" }
            }
            RowLayout { Layout.fillWidth: true; spacing: 8
                Text { text: "游戏入口"; color: backend.palette.muted; font.pixelSize: page.fs(10); Layout.preferredWidth: 70 }
                Text { Layout.fillWidth: true; text: backend.dlssGamePath || "未检测到 StarRail.exe（可手动选择）"; color: backend.palette.text; font.pixelSize: page.fs(10); elide: Text.ElideMiddle }
                Rectangle { width: 92; height: 30; radius: 8; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.border
                    Text { anchors.centerIn: parent; text: "选择游戏"; color: backend.palette.text; font.pixelSize: page.fs(9) }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: backend.chooseDlssGame() }
                }
                Rectangle { width: 72; height: 30; radius: 8; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.border
                    Text { anchors.centerIn: parent; text: "重新检测"; color: backend.palette.text; font.pixelSize: page.fs(9) }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: backend.refreshDlssInfo() }
                }
            }
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "GPU / 驱动：" + (backend.dlssGpu.length > 0 ? backend.dlssGpu.map(function(g){ return g.name + "  " + g.driver }).join("；") : "未检测到独显信息"); color: backend.palette.muted; font.pixelSize: page.fs(10) }
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "官方 DLSS5 支持：未检测到（社区方案仅供参考，不等于官方功能）"; color: backend.palette.danger; font.pixelSize: page.fs(10) }

            Rectangle { Layout.fillWidth: true; height: 1; color: backend.palette.borderSoft }
            Text { text: "建议流程（手动部署）"; color: backend.palette.text; font.pixelSize: page.fs(13); font.bold: true }
            Repeater { model: backend.dlssInfo && backend.dlssInfo.steps ? backend.dlssInfo.steps : []
                RowLayout { Layout.fillWidth: true; spacing: 6
                    Text { text: (index + 1) + "."; color: backend.palette.accent; font.pixelSize: page.fs(10); font.bold: true }
                    Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: modelData; color: backend.palette.muted; font.pixelSize: page.fs(10) }
                }
            }
            Flow { Layout.fillWidth: true; spacing: 8
                Repeater { model: [
                    { label: "社区图文教程", url: backend.dlssInfo ? backend.dlssInfo.guide_url : "" },
                    { label: "社区项目 Releases", url: backend.dlssInfo ? backend.dlssInfo.project_url : "" },
                    { label: "视频教程（参考）", url: backend.dlssInfo ? backend.dlssInfo.tutorial_url : "" }
                ]
                    Rectangle { width: 140; height: 30; radius: 8; color: backend.palette.accentSoft; border.width: 1; border.color: backend.palette.accentBorder
                        Text { anchors.centerIn: parent; text: modelData.label; color: backend.palette.text; font.pixelSize: page.fs(9) }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: backend.openExternalUrl(modelData.url) }
                    }
                }
            }
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "上方链接会打开系统默认浏览器；工具箱不会自动下载或执行任何第三方程序。请自行核对来源、版本、SHA256 和发布者。" ; color: backend.palette.dim; font.pixelSize: page.fs(8) }

            Rectangle { Layout.fillWidth: true; height: 1; color: backend.palette.borderSoft }
            Text { text: "备份 / 还原（只操作你明确选择的文件）"; color: backend.palette.text; font.pixelSize: page.fs(13); font.bold: true }
            RowLayout { Layout.fillWidth: true; spacing: 8
                Rectangle { width: 180; height: 34; radius: 9; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.border
                    Text { anchors.centerIn: parent; text: "备份所选原版文件…"; color: backend.palette.text; font.pixelSize: page.fs(10) }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: backend.backupDlssFiles() }
                }
                Rectangle { width: 180; height: 34; radius: 9; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.border
                    Text { anchors.centerIn: parent; text: "从备份还原到游戏目录…"; color: backend.palette.text; font.pixelSize: page.fs(10) }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: backend.restoreDlssBackup() }
                }
                Item { Layout.fillWidth: true }
            }
            Text { Layout.fillWidth: true; wrapMode: Text.WrapAnywhere; text: "备份目录：" + backend.dlssBackupDir; color: backend.palette.dim; font.pixelSize: page.fs(8) }
            Text { Layout.fillWidth: true; visible: (backend.dlssMessage || "") !== ""; wrapMode: Text.WordWrap; text: backend.dlssMessage || ""; color: backend.palette.accent; font.pixelSize: page.fs(9) }
            RowLayout { Layout.fillWidth: true; spacing: 8
                Rectangle { width: 18; height: 18; radius: 4; color: page.acknowledged ? backend.palette.accent : backend.palette.surface2; border.width: 1; border.color: backend.palette.border
                    Text { anchors.centerIn: parent; text: page.acknowledged ? "✓" : ""; color: backend.palette.onAccent; font.pixelSize: page.fs(10); font.bold: true }
                    MouseArea { anchors.fill: parent; onClicked: page.acknowledged = !page.acknowledged }
                }
                Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "我已了解：这是非官方社区方案，存在封号、崩溃和安全风险；部署前我会自行备份原版文件，并独立核对第三方来源与哈希。"; color: backend.palette.muted; font.pixelSize: page.fs(9) }
            }
        }
    }
}
