import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    anchors.fill: parent
    readonly property var stats: backend.accountStats || ({})

    function fs(n) { return Math.max(9, Math.round(n * backend.fontScale)) }

    component Card: Rectangle { radius: 18; color: backend.palette.panel; border.width: 1; border.color: backend.palette.borderSoft }

    component SmallButton: Rectangle {
        id: btn
        property string label: ""
        property bool primary: false
        property bool danger: false
        signal clicked()
        height: 32; radius: 10
        implicitWidth: labelText.implicitWidth + 24
        color: !enabled ? backend.palette.surface2 : (mouse.containsMouse ? (primary ? backend.palette.accentHover : backend.palette.surface3) : (primary ? backend.palette.accent : backend.palette.surface2))
        border.width: primary ? 0 : 1; border.color: danger ? backend.palette.danger : backend.palette.borderSoft
        opacity: enabled ? 1 : 0.5
        Behavior on color { ColorAnimation { duration: 110 } }
        Text { id: labelText; anchors.centerIn: parent; text: btn.label; color: btn.primary ? backend.palette.onAccent : (btn.danger ? backend.palette.danger : backend.palette.muted); font.pixelSize: page.fs(10) }
        MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; enabled: btn.enabled; cursorShape: Qt.PointingHandCursor; onClicked: btn.clicked() }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 12

        // 账号绑定卡
        Card {
            Layout.fillWidth: true
            implicitHeight: bindCol.implicitHeight + 28
            ColumnLayout {
                id: bindCol
                x: 20; y: 14; width: parent.width - 40; spacing: 7
                RowLayout { Layout.fillWidth: true
                    Text { text: "米游社账号"; color: backend.palette.text; font.pixelSize: page.fs(17); font.bold: true }
                    Item { Layout.fillWidth: true }
                    Text { text: backend.accountSummary; color: backend.palette.accent; font.pixelSize: page.fs(10) }
                }
                // 未登录
                RowLayout { Layout.fillWidth: true; visible: !backend.loggedIn; spacing: 10
                    Text { text: "扫码登录后读取账号绑定的全部星铁角色战绩"; color: backend.palette.muted; font.pixelSize: page.fs(10); Layout.fillWidth: true; wrapMode: Text.WordWrap }
                    SmallButton { label: "米游社扫码登录"; primary: true; onClicked: backend.startQrLogin() }
                    SmallButton { label: "导入 JSON"; onClicked: backend.importAccountJson() }
                }
                // 已登录
                RowLayout { Layout.fillWidth: true; visible: backend.loggedIn; spacing: 7
                    Text { text: "游戏角色"; color: backend.palette.muted; font.pixelSize: page.fs(10) }
                    ComboBox {
                        id: roleBox
                        Layout.preferredWidth: 330
                        height: 34
                        model: backend.roleLabels
                        currentIndex: backend.selectedRoleIndex
                        enabled: !backend.accountLoading && backend.roleLabels.length > 0
                        font.pixelSize: page.fs(10)
                        onActivated: function(index) { backend.selectRole(index) }
                        background: Rectangle { color: backend.palette.field; radius: 10; border.width: 1; border.color: backend.palette.border }
                        contentItem: Text { leftPadding: 12; text: roleBox.displayText; color: backend.palette.text; font.pixelSize: page.fs(10); verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
                    }
                    SmallButton { label: backend.accountLoading ? "读取中…" : "刷新战绩"; enabled: !backend.accountLoading; onClicked: backend.refreshAccount() }
                    SmallButton { label: "重新扫码"; enabled: !backend.accountLoading; onClicked: backend.startQrLogin() }
                    SmallButton { label: "退出登录"; danger: true; enabled: !backend.accountLoading; onClicked: backend.logoutAccount() }
                    Item { Layout.fillWidth: true }
                }
                Text { Layout.fillWidth: true; text: backend.accountStatus; color: backend.palette.dim; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
            }
        }

        // 战绩概览统计（来自米游社战绩概览）
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Repeater {
                model: [
                    { key: "active_days", label: "活跃天数" },
                    { key: "unlocked_characters", label: "已解锁角色" },
                    { key: "loot_opened", label: "战利品开启" },
                    { key: "achievements", label: "达成成就数" }
                ]
                Card {
                    Layout.fillWidth: true
                    implicitHeight: 72
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 12; spacing: 3
                        Text { text: modelData.label; color: backend.palette.muted; font.pixelSize: page.fs(9) }
                        Text { text: page.stats[modelData.key] !== undefined ? String(page.stats[modelData.key]) : "—"; color: backend.palette.text; font.pixelSize: page.fs(20); font.bold: true }
                    }
                }
            }
        }

        // 角色列表 + 详情
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 12

            Card {
                Layout.preferredWidth: 320
                Layout.fillHeight: true
                Layout.minimumWidth: 260
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 14; spacing: 8
                    RowLayout { Layout.fillWidth: true
                        Text { text: "角色列表"; color: backend.palette.text; font.pixelSize: page.fs(17); font.bold: true }
                        Item { Layout.fillWidth: true }
                        Text { text: backend.accountCharacters.length + " / 全部角色"; color: backend.palette.accent; font.pixelSize: page.fs(9) }
                    }
                    Item {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        ListView {
                            id: charList
                            anchors.fill: parent; clip: true; spacing: 5
                            model: backend.accountCharacters
                            boundsBehavior: Flickable.StopAtBounds
                            ScrollBar.vertical: ScrollBar { width: 8; policy: ScrollBar.AsNeeded }
                            delegate: Rectangle {
                                width: ListView.view.width - 10
                                height: 60; radius: 11
                                readonly property bool selected: index === backend.accountSelected
                                color: selected ? backend.palette.accentSoft : (hover.containsMouse ? backend.palette.surface3 : backend.palette.surface2)
                                border.width: selected ? 1 : 0; border.color: selected ? backend.palette.accentBorder : "transparent"
                                Behavior on color { ColorAnimation { duration: 110 } }
                                Image { x: 8; y: 7; width: 46; height: 46; source: backend.avatarSource(modelData.id); fillMode: Image.PreserveAspectCrop; smooth: true; mipmap: true; sourceSize.width: 92; sourceSize.height: 92 }
                                Text { x: 64; y: 9; width: parent.width - 74; elide: Text.ElideRight; text: modelData.name + "   Lv." + modelData.level; color: backend.palette.text; font.pixelSize: page.fs(11); font.bold: true }
                                Text { x: 64; y: 32; width: parent.width - 74; elide: Text.ElideRight; text: modelData.path + " / " + modelData.element + "   ·   养成 " + modelData.cultivation + "%"; color: backend.palette.muted; font.pixelSize: page.fs(9) }
                                MouseArea { id: hover; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: backend.selectCharacter(index) }
                            }
                        }
                        Text { anchors.centerIn: parent; visible: backend.accountCharacters.length === 0; horizontalAlignment: Text.AlignHCenter; text: backend.loggedIn ? "正在读取角色…\n也可以点击“刷新战绩”" : "扫码登录后\n显示角色"; color: backend.palette.dim; font.pixelSize: page.fs(11) }
                    }
                }
            }

            Card {
                Layout.fillWidth: true
                Layout.fillHeight: true
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 16; spacing: 8
                    RowLayout { Layout.fillWidth: true
                        Text { text: "角色详情"; color: backend.palette.text; font.pixelSize: page.fs(17); font.bold: true }
                        Item { Layout.fillWidth: true }
                        Text { text: "BUILD  /  RELICS"; color: backend.palette.dim; font.pixelSize: page.fs(8); font.letterSpacing: 0.5 }
                    }
                    ScrollView {
                        id: detailScroll
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true
                        contentWidth: availableWidth
                        contentHeight: detailCol.implicitHeight
                        ScrollBar.vertical: ScrollBar { width: 8; policy: ScrollBar.AsNeeded }
                        ColumnLayout {
                            id: detailCol
                            width: detailScroll.availableWidth
                            spacing: 9
                            visible: backend.accountHasProfile && backend.accountDetail.name !== undefined

                            RowLayout { Layout.fillWidth: true; Layout.topMargin: 4
                                ColumnLayout { spacing: 2
                                    Text { text: backend.accountDetail.name || ""; color: backend.palette.text; font.pixelSize: page.fs(24); font.bold: true }
                                    Text { text: "Lv." + (backend.accountDetail.level || "-") + "  ·  星魂 " + (backend.accountDetail.rank || 0) + "  ·  " + (backend.accountDetail.element || "") + " / " + (backend.accountDetail.path || "") + "  ·  " + (backend.accountDetail.rarity || "") + "★"; color: backend.palette.muted; font.pixelSize: page.fs(9) }
                                }
                                Item { Layout.fillWidth: true }
                                Text { text: "养成 " + (backend.accountDetail.cultivation || 0) + "%"; color: backend.palette.accent; font.pixelSize: page.fs(16); font.bold: true; Layout.alignment: Qt.AlignTop }
                            }

                            GridLayout {
                                Layout.fillWidth: true
                                columns: 4; columnSpacing: 7; rowSpacing: 7
                                Repeater {
                                    model: backend.accountDetail.stats || []
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 62
                                        radius: 11; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.borderSoft
                                        Column { x: 11; y: 8; spacing: 2
                                            Text { text: modelData.name; color: backend.palette.muted; font.pixelSize: page.fs(8) }
                                            Text { text: modelData.display; color: backend.palette.text; font.pixelSize: page.fs(16); font.bold: true }
                                        }
                                    }
                                }
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                implicitHeight: overviewCol.implicitHeight + 22
                                radius: 13; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.borderSoft
                                ColumnLayout {
                                    id: overviewCol
                                    x: 13; y: 11; width: parent.width - 26; spacing: 4
                                    Text { text: "培养概览"; color: backend.palette.text; font.pixelSize: page.fs(13); font.bold: true }
                                    Rectangle {
                                        Layout.fillWidth: true; height: 8; radius: 4; color: backend.palette.surface3
                                        Rectangle { height: parent.height; radius: 4; width: parent.width * Math.min(1, Math.max(0, (backend.accountDetail.cultivation || 0) / 100)); color: backend.palette.accent }
                                    }
                                    Text { Layout.fillWidth: true; color: backend.palette.muted; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap
                                        text: {
                                            var p = backend.accountDetail.cultivation_parts || {}
                                            return "等级 " + (p.level || 0) + "/20  ·  光锥 " + (p.light_cone || 0) + "/15  ·  技能 " + (p.skills || 0) + "/25  ·  遗器等级 " + (p.relic_levels || 0) + "/15  ·  遗器质量 " + (p.relic_quality || 0) + "/25"
                                        }
                                    }
                                    Text { Layout.fillWidth: true; color: backend.palette.textSoft; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap
                                        text: backend.accountDetail.light_cone ? ("光锥：" + backend.accountDetail.light_cone.name + "  ·  Lv." + backend.accountDetail.light_cone.level + "  ·  叠影 " + backend.accountDetail.light_cone.rank) : "光锥：未装备或未公开"
                                    }
                                    Text { Layout.fillWidth: true; color: backend.palette.textSoft; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap
                                        text: {
                                            var s = backend.accountDetail.skills || []
                                            return s.length ? ("技能：" + s.map(function(x) { return x.type + " " + x.level }).join("  ·  ")) : "技能：未公开"
                                        }
                                    }
                                }
                            }

                            Text { text: "遗器评分"; color: backend.palette.text; font.pixelSize: page.fs(13); font.bold: true; Layout.topMargin: 2 }
                            Text { Layout.fillWidth: true; color: backend.palette.accent; font.pixelSize: page.fs(9)
                                text: "均分 " + (backend.accountDetail.relic_average || 0) + " / 100  ·  最高 " + (backend.accountDetail.relic_best || 0) + "  ·  仅副词条通用估算"
                            }
                            Text { Layout.fillWidth: true; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap
                                text: {
                                    var sets = backend.accountDetail.relic_sets || []
                                    return sets.length ? ("套装：" + sets.map(function(x) { return x.name + " ×" + x.count }).join("  ·  ")) : "套装：未公开"
                                }
                            }
                            GridLayout {
                                Layout.fillWidth: true
                                columns: 2; columnSpacing: 8; rowSpacing: 8
                                Repeater {
                                    model: backend.accountDetail.relics || []
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: relicCol.implicitHeight + 18
                                        radius: 12; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.borderSoft
                                        ColumnLayout {
                                            id: relicCol
                                            x: 11; y: 9; width: parent.width - 22; spacing: 2
                                            RowLayout { Layout.fillWidth: true
                                                Text { text: (modelData.slot_name || modelData.slot || "") + "  ·  " + (modelData.name || ""); color: backend.palette.text; font.pixelSize: page.fs(10); font.bold: true; Layout.fillWidth: true; elide: Text.ElideRight }
                                                Text { text: (modelData.grade || "") + "  " + (modelData.score || 0); color: backend.palette.accent; font.pixelSize: page.fs(10); font.bold: true }
                                            }
                                            Text { text: "Lv." + (modelData.level || 0) + "  ·  " + (modelData.rarity || 0) + "★  ·  主词条 " + (modelData.main ? (modelData.main.name + " " + modelData.main.display) : "-"); color: backend.palette.muted; font.pixelSize: page.fs(8) }
                                            Text { Layout.fillWidth: true; color: backend.palette.muted; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap
                                                text: {
                                                    var subs = modelData.subs || []
                                                    return subs.map(function(x) { return (x.name || x.type || "") + " +" + (x.display || x.value || "") }).join("  ·  ")
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                            Text { Layout.fillWidth: true; color: backend.palette.dim; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap; Layout.bottomMargin: 4
                                text: "评分说明：根据角色命途采用通用副词条权重估算（双暴/速度/输出或辅助/生存属性），不是米哈游官方评分，也不是角色专属 BD 评价；主词条和套装效果单独展示。"
                            }
                        }
                        ColumnLayout {
                            width: detailScroll.availableWidth
                            visible: !backend.accountHasProfile || backend.accountDetail.name === undefined
                            Rectangle {
                                Layout.fillWidth: true; Layout.preferredHeight: 220; Layout.topMargin: 40
                                radius: 16; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.borderSoft
                                ColumnLayout { anchors.centerIn: parent; width: parent.width - 60; spacing: 8
                                    Text { text: "◇"; color: backend.palette.dim; font.pixelSize: page.fs(34); Layout.alignment: Qt.AlignHCenter }
                                    Text { text: backend.loggedIn ? "还没有读取角色数据" : "未登录米游社"; color: backend.palette.text; font.pixelSize: page.fs(18); font.bold: true; Layout.alignment: Qt.AlignHCenter }
                                    Text { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; text: backend.loggedIn ? "点击“刷新战绩”读取账号全部角色；若米游社返回人机验证，请稍后重试。" : "点击“米游社扫码登录”，用米游社 App 扫码后读取账号绑定的星铁角色。"; color: backend.palette.muted; font.pixelSize: page.fs(10) }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    Popup {
        id: qrPopup
        visible: backend.qrOpen
        modal: true
        closePolicy: Popup.NoAutoClose
        anchors.centerIn: Overlay.overlay
        width: 370; height: 440; padding: 0
        background: Rectangle { radius: 18; color: backend.palette.surface; border.width: 1; border.color: backend.palette.border }
        contentItem: ColumnLayout {
            anchors.fill: parent; anchors.margins: 20; spacing: 10
            RowLayout { Layout.fillWidth: true
                Text { text: "米游社扫码登录"; color: backend.palette.text; font.pixelSize: page.fs(17); font.bold: true; Layout.fillWidth: true }
                SmallButton { label: "✕"; height: 28; onClicked: backend.cancelQrLogin() }
            }
            Text { text: "使用米游社 App 扫码并在手机上确认"; color: backend.palette.muted; font.pixelSize: page.fs(10) }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true
                radius: 13; color: "#FFFFFF"; border.width: 1; border.color: backend.palette.borderSoft
                Image { id: qrImage; anchors.centerIn: parent; width: Math.min(parent.width - 36, parent.height - 30); height: width; source: backend.qrImageSource; fillMode: Image.PreserveAspectFit; visible: backend.qrImageSource !== ""; smooth: true }
                BusyIndicator { anchors.centerIn: parent; running: backend.qrBusy && backend.qrImageSource === ""; width: 52; height: 52 }
            }
            Text { Layout.fillWidth: true; text: backend.qrStatus; color: backend.palette.muted; font.pixelSize: page.fs(10); wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignLeft }
            SmallButton { label: "取消登录"; Layout.alignment: Qt.AlignHCenter; onClicked: backend.cancelQrLogin() }
        }
    }
}
