import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    anchors.fill: parent

    function fs(n) { return Math.max(9, Math.round(n * backend.fontScale)) }
    function openValuePicker(kind) {
        var options = kind === "target" ? backend.environmentOptions : backend.affixOptions
        var current = kind === "target" ? backend.target : backend.affixInput
        valuePicker.kind = kind
        valuePicker.pickerTitle = kind === "target" ? "选择目标投资环境" : "选择规避词缀"
        valuePicker.pickerOptions = options
        valuePicker.pickerValue = current
        valuePicker.open()
        Qt.callLater(function() {
            var idx = options.indexOf(current)
            if (idx >= 0) optionsList.positionViewAtIndex(idx, ListView.Center)
            else optionsList.positionViewAtBeginning()
        })
    }

    component Card: Rectangle {
        id: card
        radius: 18
        color: backend.palette.panel
        border.width: 1
        border.color: backend.palette.borderSoft
    }

    component SmallButton: Rectangle {
        id: btn
        property string label: ""
        property bool primary: false
        property bool danger: false
        signal clicked()
        height: 32
        radius: 10
        implicitWidth: labelText.implicitWidth + 24
        color: !enabled ? backend.palette.surface2 : (mouse.containsMouse ? (primary ? backend.palette.accentHover : backend.palette.surface3) : (primary ? backend.palette.accent : backend.palette.surface2))
        border.width: primary ? 0 : 1
        border.color: danger ? backend.palette.danger : backend.palette.borderSoft
        opacity: enabled ? 1 : 0.48
        Behavior on color { ColorAnimation { duration: 110 } }
        Text {
            id: labelText
            anchors.centerIn: parent
            text: btn.label
            color: btn.primary ? backend.palette.onAccent : (btn.danger ? backend.palette.danger : backend.palette.muted)
            font.pixelSize: page.fs(10)
        }
        MouseArea {
            id: mouse
            anchors.fill: parent
            hoverEnabled: true
            enabled: btn.enabled
            cursorShape: Qt.PointingHandCursor
            onClicked: btn.clicked()
        }
    }

    component SectionTitle: RowLayout {
        property string number: ""
        property string title: ""
        property string tagline: ""
        width: parent ? parent.width : 0
        spacing: 8
        Text { text: number; color: backend.palette.accent; font.pixelSize: page.fs(10); font.bold: true }
        Text { text: title; color: backend.palette.text; font.pixelSize: page.fs(18); font.bold: true }
        Item { Layout.fillWidth: true }
        Text { text: tagline; color: backend.palette.dim; font.pixelSize: page.fs(8); font.letterSpacing: 0.5 }
    }

    component Divider: Rectangle {
        width: parent ? parent.width : 0
        height: 1
        color: backend.palette.borderSoft
    }

    component ModeButton: Rectangle {
        property string key: ""
        property string label: ""
        readonly property bool active: backend.mode === key
        readonly property bool canUse: !backend.running
        Layout.fillWidth: true
        height: 36
        radius: 11
        color: active ? backend.palette.accent : (mouse.containsMouse && canUse ? backend.palette.surface3 : backend.palette.surface2)
        opacity: canUse ? 1 : 0.55
        Behavior on color { ColorAnimation { duration: 120 } }
        Text {
            anchors.centerIn: parent
            text: label
            color: active ? backend.palette.onAccent : backend.palette.textSoft
            font.pixelSize: page.fs(11); font.bold: active
        }
        MouseArea {
            id: mouse
            anchors.fill: parent
            hoverEnabled: true
            enabled: parent.canUse
            cursorShape: Qt.PointingHandCursor
            onClicked: backend.setMode(parent.key)
        }
    }

    component ToggleRow: Item {
        id: row
        property string title: ""
        property string desc: ""
        property bool checked: false
        signal toggled(bool value)
        Layout.fillWidth: true
        implicitHeight: rowTitle.implicitHeight + rowDesc.implicitHeight + 8
        opacity: enabled ? 1 : 0.5
        Column {
            anchors.left: parent.left; anchors.right: switchBox.left; anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Text { id: rowTitle; text: row.title; color: backend.palette.text; font.pixelSize: page.fs(12); font.bold: true }
            Text { id: rowDesc; text: row.desc; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap; width: parent.width }
        }
        Rectangle {
            id: switchBox
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            width: 44; height: 24; radius: 12
            color: row.checked ? backend.palette.accent : backend.palette.surface3
            Behavior on color { ColorAnimation { duration: 150 } }
            Rectangle {
                width: 18; height: 18; radius: 9; y: 3
                x: row.checked ? 23 : 3
                color: row.checked ? backend.palette.onAccent : backend.palette.surface
                Behavior on x { NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }
            }
        }
        MouseArea {
            anchors.fill: parent
            enabled: row.enabled
            cursorShape: Qt.PointingHandCursor
            onClicked: row.toggled(!row.checked)
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 12

        Row {
            id: topRow
            Layout.fillWidth: true
            spacing: 12
            readonly property real leftW: Math.floor((width - 12) * 0.59)
            readonly property real rightW: width - leftW - 12

            // ------------------------------ 左卡片：刷取目标
            Card {
                id: leftCard
                objectName: "leftCard"
                width: topRow.leftW
                height: leftContent.implicitHeight + 40
                ColumnLayout {
                    id: leftContent
                    x: 20; y: 16; width: parent.width - 40; spacing: 0
                    SectionTitle { number: "01"; title: "刷取目标"; tagline: "MODE / TARGETS" }
                    Text { text: "刷取模式"; color: backend.palette.muted; font.pixelSize: page.fs(10); Layout.topMargin: 8; Layout.bottomMargin: 5 }
                    RowLayout { Layout.fillWidth: true; spacing: 4
                        ModeButton { key: "env"; label: "仅投资环境" }
                        ModeButton { key: "affix"; label: "仅词缀" }
                        ModeButton { key: "both"; label: "环境 + 词缀" }
                    }
                    Text { Layout.fillWidth: true; Layout.topMargin: 7; Layout.bottomMargin: 10; text: backend.modeHint; color: backend.palette.muted; font.pixelSize: page.fs(10); wrapMode: Text.WordWrap }
                    Divider { Layout.fillWidth: true; Layout.bottomMargin: 9 }
                    Text { text: "目标投资环境"; color: backend.palette.muted; font.pixelSize: page.fs(10); Layout.bottomMargin: 5 }
                    Rectangle {
                        id: targetBox
                        Layout.fillWidth: true; height: 38; radius: 12
                        color: backend.palette.field; border.width: 1; border.color: (targetField.activeFocus || targetHover.hovered) ? backend.palette.accent : backend.palette.border
                        opacity: backend.modeEnv && !backend.running ? 1 : 0.45
                        TextField {
                            id: targetField
                            objectName: "targetField"
                            anchors.fill: parent; anchors.rightMargin: 40
                            text: backend.target
                            enabled: backend.modeEnv && !backend.running
                            color: backend.palette.text
                            placeholderText: "输入目标，或点击右侧 ∨ 选取"
                            placeholderTextColor: backend.palette.dim
                            font.pixelSize: page.fs(11)
                            leftPadding: 12; rightPadding: 8; topPadding: 0; bottomPadding: 0
                            verticalAlignment: TextInput.AlignVCenter
                            selectByMouse: true
                            onTextEdited: backend.setTarget(text)
                            Keys.onReturnPressed: backend.saveSettings()
                            Keys.onEnterPressed: backend.saveSettings()
                            background: Rectangle { color: "transparent"; radius: 12 }
                        }
                        Rectangle {
                            id: targetDrop
                            anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
                            width: 40; radius: 11
                            color: targetDropMouse.containsMouse ? backend.palette.accentSoft : "transparent"
                            Behavior on color { ColorAnimation { duration: 110 } }
                            Text { anchors.centerIn: parent; text: "⌄"; color: backend.palette.accent; font.pixelSize: page.fs(13) }
                            MouseArea {
                                id: targetDropMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                enabled: backend.modeEnv && !backend.running
                                cursorShape: Qt.PointingHandCursor
                                onClicked: page.openValuePicker("target")
                            }
                        }
                        HoverHandler { id: targetHover }
                        WheelHandler { enabled: backend.modeEnv && !backend.running; onWheel: function(event) { backend.cycleTarget(event.angleDelta.y > 0 ? -1 : 1) } }
                    }
                    Item { height: 8 }
                    Divider { Layout.fillWidth: true; Layout.bottomMargin: 7 }
                    RowLayout { Layout.fillWidth: true
                        Text { text: "规避词缀"; color: backend.palette.muted; font.pixelSize: page.fs(10) }
                        Text { text: backend.selectedAffixes.length + " 条"; color: backend.palette.accent; font.pixelSize: page.fs(10); Layout.leftMargin: 3 }
                        Item { Layout.fillWidth: true }
                        Text { text: "出现任意一条即重开"; color: backend.palette.dim; font.pixelSize: page.fs(9) }
                    }
                    Item { height: 5 }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 6; Layout.preferredHeight: 40
                        TextField {
                            id: affixField
                            objectName: "affixField"
                            Layout.fillWidth: true
                            Layout.preferredHeight: 40
                            Layout.minimumHeight: 40
                            Layout.maximumHeight: 40
                            text: backend.affixInput
                            enabled: backend.modeAffix && !backend.running
                            opacity: enabled ? 1 : 0.45
                            color: backend.palette.text
                            placeholderText: "滚轮选取内置，或输入自定义词缀"
                            placeholderTextColor: backend.palette.dim
                            font.pixelSize: page.fs(10)
                            leftPadding: 12; rightPadding: 10; topPadding: 0; bottomPadding: 0
                            verticalAlignment: TextInput.AlignVCenter
                            selectByMouse: true
                            onTextEdited: backend.setAffixInput(text)
                            background: Rectangle { color: backend.palette.field; radius: 11; border.width: 1; border.color: affixField.activeFocus ? backend.palette.accent : backend.palette.border }
                            WheelHandler { enabled: backend.modeAffix && !backend.running; onWheel: function(event) { backend.cycleAffix(event.angleDelta.y > 0 ? -1 : 1) } }
                            Keys.onReturnPressed: backend.addAffix()
                            Keys.onEnterPressed: backend.addAffix()
                        }
                        SmallButton { objectName: "affixPickerButton"; label: "⌄ 选取"; Layout.preferredHeight: 40; Layout.minimumHeight: 40; Layout.maximumHeight: 40; enabled: backend.modeAffix && !backend.running; onClicked: page.openValuePicker("affix") }
                        SmallButton { objectName: "addAffixButton"; label: "＋ 添加"; Layout.preferredHeight: 40; Layout.minimumHeight: 40; Layout.maximumHeight: 40; enabled: backend.modeAffix && !backend.running; onClicked: backend.addAffix() }
                    }
                    Item { height: 6 }
                    Rectangle {
                        Layout.fillWidth: true; height: 108; radius: 12
                        color: backend.palette.field; border.width: 1; border.color: backend.palette.borderSoft
                        Text { anchors.centerIn: parent; visible: backend.selectedAffixes.length === 0; text: "尚未选择词缀  ·  从上方选择或输入自定义词缀"; color: backend.palette.dim; font.pixelSize: page.fs(10) }
                        ScrollView {
                            anchors.fill: parent; anchors.margins: 7; clip: true; visible: backend.selectedAffixes.length > 0
                            contentWidth: availableWidth
                            Flow {
                                width: parent.width; spacing: 7
                                Repeater {
                                    model: backend.selectedAffixes
                                    Rectangle {
                                        radius: 9; height: 30
                                        width: chipLabel.implicitWidth + 24
                                        color: backend.palette.surface2; border.width: 1; border.color: backend.palette.border
                                        opacity: backend.modeAffix && !backend.running ? 1 : 0.55
                                        Text { id: chipLabel; anchors.centerIn: parent; text: modelData + "  ×"; color: backend.palette.textSoft; font.pixelSize: page.fs(10) }
                                        MouseArea { anchors.fill: parent; enabled: backend.modeAffix && !backend.running; cursorShape: Qt.PointingHandCursor; onClicked: backend.removeAffix(modelData) }
                                    }
                                }
                            }
                        }
                    }
                    Item { height: 7 }
                    RowLayout {
                        Layout.fillWidth: true
                        SmallButton { label: "清空"; height: 26; enabled: backend.modeAffix && !backend.running; onClicked: backend.clearAffixes() }
                        Item { width: 4 }
                        Text { Layout.fillWidth: true; text: "可选内置词缀，或输入自定义 / 逗号顿号批量添加"; color: backend.palette.dim; font.pixelSize: page.fs(9); elide: Text.ElideRight }
                    }
                }
            }

            // ------------------------------ 右卡片：运行控制
            Card {
                id: rightCard
                objectName: "rightCard"
                width: topRow.rightW
                // 与左侧目标卡底边对齐，把运行控制下方原本的空白收进卡片本体。
                height: Math.max(leftCard.height, rightContent.implicitHeight + 36)
                ColumnLayout {
                    id: rightContent
                    x: 18; y: 16; width: parent.width - 36; spacing: 0
                    SectionTitle { number: "02"; title: "运行控制"; tagline: "SAFE PACED FARMING" }
                    Item { height: 10 }
                    Rectangle {
                        Layout.fillWidth: true; implicitHeight: statusCol.implicitHeight + 24; radius: 13
                        color: backend.palette.surface2; border.width: 1; border.color: backend.palette.borderSoft
                        Column {
                            id: statusCol
                            x: 14; y: 12; width: parent.width - 28; spacing: 5
                            Row { spacing: 6
                                Rectangle { width: 6; height: 6; radius: 3; color: backend.palette.accent; anchors.verticalCenter: parent.verticalCenter }
                                Text { text: "当前状态"; color: backend.palette.muted; font.pixelSize: page.fs(9) }
                            }
                            Text { width: parent.width; text: backend.statusText; color: backend.palette.accent; font.pixelSize: page.fs(15); font.bold: true; wrapMode: Text.WordWrap }
                        }
                    }
                    Item { height: 10 }
                    Rectangle {
                        Layout.fillWidth: true; height: 44; radius: 13
                        color: !backend.running ? (startMouse.containsMouse ? backend.palette.accentHover : backend.palette.accent) : backend.palette.surface3
                        opacity: backend.running ? 0.55 : 1
                        Behavior on color { ColorAnimation { duration: 120 } }
                        Text { anchors.centerIn: parent; text: "开始自动刷取"; color: backend.running ? backend.palette.dim : backend.palette.onAccent; font.pixelSize: page.fs(15); font.bold: true }
                        MouseArea { id: startMouse; anchors.fill: parent; hoverEnabled: true; enabled: !backend.running; cursorShape: Qt.PointingHandCursor; onClicked: backend.startBot() }
                    }
                    Item { height: 7 }
                    RowLayout { Layout.fillWidth: true; spacing: 6
                        SmallButton { Layout.fillWidth: true; Layout.preferredWidth: 100; label: "停止  F8"; danger: true; enabled: backend.running; onClicked: backend.stopBot() }
                        SmallButton { Layout.fillWidth: true; Layout.preferredWidth: 100; label: "诊断画面"; enabled: !backend.running && !backend.diagnosing; onClicked: backend.diagnose() }
                        SmallButton { Layout.fillWidth: true; Layout.preferredWidth: 100; label: "日志"; onClicked: backend.openLogs() }
                    }
                    Item { height: 12 }
                    Text { text: "行为开关"; color: backend.palette.muted; font.pixelSize: page.fs(10); Layout.bottomMargin: 4 }
                    ToggleRow { title: "目标环境优先"; desc: "出现目标环境时忽略词缀命中；默认关闭。"; checked: backend.envOverridesAffix; enabled: backend.mode === "both" && !backend.running; onToggled: function(v) { backend.setEnvOverridesAffix(v) } }
                    ToggleRow { title: "命中后自动点击目标卡"; desc: "命中后只点目标卡，不点确认。"; checked: backend.autoSelect; enabled: (backend.mode === "env" || backend.mode === "both") && !backend.running; onToggled: function(v) { backend.setAutoSelect(v) } }
                    ToggleRow { title: "安全休息"; desc: "每 6~11 轮随机休息 20~60 秒。"; checked: backend.safeRest; enabled: !backend.running; onToggled: function(v) { backend.setSafeRest(v) } }
                }
            }
        }

        // ------------------------------ 日志卡片
        Card {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 190
            ColumnLayout {
                anchors.fill: parent; anchors.leftMargin: 20; anchors.rightMargin: 20; anchors.topMargin: 15; anchors.bottomMargin: 15; spacing: 8
                SectionTitle { number: "03"; title: "运行日志"; tagline: "LOCAL OCR / LIVE LOG" }
                RowLayout { Layout.fillWidth: true
                    Item { Layout.fillWidth: true }
                    SmallButton { label: "清空日志"; height: 27; onClicked: backend.clearLog() }
                    SmallButton { label: "打开目录"; height: 27; onClicked: backend.openLogs() }
                }
                ScrollView {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    clip: true
                    contentWidth: availableWidth
                    TextArea {
                        id: logArea
                        width: parent.width
                        text: backend.logText
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.WrapAnywhere
                        color: backend.palette.text
                        font.family: "Consolas"; font.pixelSize: page.fs(10)
                        padding: 12
                        background: Rectangle { color: backend.palette.field; radius: 12; border.width: 1; border.color: backend.palette.borderSoft }
                        onTextChanged: cursorPosition = length
                    }
                }
            }
        }

        Text {
            Layout.fillWidth: true
            Layout.topMargin: -2
            text: "非官方工具 · v" + backend.version + " · 自动化可能违反游戏用户协议，封号风险自担 · 所有开关默认关闭 · 运行中不要移动鼠标 · F8 随时停止"
            color: backend.palette.dim
            font.pixelSize: page.fs(8)
            wrapMode: Text.WordWrap
        }
    }

    Popup {
        id: valuePicker
        objectName: "valuePicker"
        property string kind: "target"
        property string pickerTitle: ""
        property var pickerOptions: []
        property string pickerValue: ""
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        anchors.centerIn: Overlay.overlay
        width: Math.min(520, page.width - 60)
        height: Math.min(560, page.height - 70)
        padding: 0
        background: Rectangle { radius: 18; color: backend.palette.surface; border.width: 1; border.color: backend.palette.border }
        contentItem: ColumnLayout {
            anchors.fill: parent; anchors.margins: 20; spacing: 10
            RowLayout { Layout.fillWidth: true
                ColumnLayout { spacing: 2
                    Text { text: valuePicker.pickerTitle; color: backend.palette.text; font.pixelSize: page.fs(17); font.bold: true }
                    Text { text: "鼠标滚轮滚动列表 · 点击选项选定 · Esc 取消"; color: backend.palette.muted; font.pixelSize: page.fs(9) }
                }
                Item { Layout.fillWidth: true }
                SmallButton { label: "✕"; height: 28; onClicked: valuePicker.close() }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: backend.palette.borderSoft }
            ListView {
                id: optionsList
                objectName: "optionsList"
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true; spacing: 4
                model: valuePicker.pickerOptions
                boundsBehavior: Flickable.StopAtBounds
                currentIndex: Math.max(0, valuePicker.pickerOptions.indexOf(valuePicker.pickerValue))
                ScrollBar.vertical: ScrollBar { width: 8; policy: ScrollBar.AsNeeded }
                delegate: Rectangle {
                    width: ListView.view.width - 14
                    height: 38; radius: 10
                    readonly property bool chosen: modelData === valuePicker.pickerValue
                    color: chosen ? backend.palette.accentSoft : (optionMouse.containsMouse ? backend.palette.surface3 : backend.palette.surface2)
                    border.width: chosen ? 1 : 0; border.color: chosen ? backend.palette.accentBorder : "transparent"
                    Behavior on color { ColorAnimation { duration: 100 } }
                    Text {
                        anchors.left: parent.left; anchors.leftMargin: 12
                        anchors.right: parent.right; anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData
                        color: chosen ? backend.palette.text : backend.palette.textSoft
                        font.pixelSize: page.fs(11); font.bold: chosen
                        elide: Text.ElideRight
                    }
                    MouseArea {
                        id: optionMouse
                        anchors.fill: parent; hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (valuePicker.kind === "target") backend.setTarget(modelData)
                            else backend.setAffixInput(modelData)
                            valuePicker.close()
                        }
                    }
                }
            }
        }
    }
}
