import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    anchors.fill: parent

    property var result: backend.rotationResult || ({})
    readonly property var solverResult: backend.solverResult || ({})
    readonly property bool hasResult: result.ok === true
    readonly property bool hasError: result.ok === false
    readonly property var slots: backend.teamSlots || []

    function fs(n) { return Math.max(9, Math.round(n * backend.fontScale)) }
    function fmt(n, digits) { return Number(n || 0).toFixed(digits) }
    function pickerOpen(slot) { charPicker.targetSlot = slot; charPicker.open() }
    function elationCount() {
        var n = 0
        for (var i = 0; i < slots.length; i++) if (slots[i].filled && slots[i].path === "欢愉") n++
        return n
    }
    function selectedCount() {
        var n = 0
        for (var i = 0; i < slots.length; i++) if (slots[i].filled) n++
        return n
    }

    component Card: Rectangle {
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
        height: 34; radius: 10
        implicitWidth: labelText.implicitWidth + 24
        color: !btn.enabled ? backend.palette.surface2 : (mouse.containsMouse ? (btn.primary ? backend.palette.accentHover : backend.palette.surface3) : (btn.primary ? backend.palette.accent : backend.palette.surface2))
        border.width: btn.primary ? 0 : 1
        border.color: btn.danger ? backend.palette.danger : backend.palette.borderSoft
        opacity: btn.enabled ? 1 : 0.48
        Behavior on color { ColorAnimation { duration: 110 } }
        Text { id: labelText; anchors.centerIn: parent; text: btn.label; color: btn.primary ? backend.palette.onAccent : (btn.danger ? backend.palette.danger : backend.palette.muted); font.pixelSize: page.fs(10) }
        MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; enabled: btn.enabled; cursorShape: Qt.PointingHandCursor; onClicked: btn.clicked() }
    }

    component ToggleRow: Item {
        id: row
        property string title: ""
        property string desc: ""
        property bool checked: false
        signal toggled(bool value)
        Layout.fillWidth: true
        implicitHeight: rowTitle.implicitHeight + rowDesc.implicitHeight + 6
        opacity: row.enabled ? 1 : 0.5
        Column {
            anchors.left: parent.left; anchors.right: switchBox.left; anchors.rightMargin: 10
            anchors.verticalCenter: parent.verticalCenter; spacing: 1
            Text { id: rowTitle; text: row.title; color: backend.palette.text; font.pixelSize: page.fs(10); font.bold: true }
            Text { id: rowDesc; text: row.desc; color: backend.palette.muted; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap; width: parent.width }
        }
        Rectangle {
            id: switchBox
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            width: 42; height: 23; radius: 12
            color: row.checked ? backend.palette.accent : backend.palette.surface3
            Behavior on color { ColorAnimation { duration: 140 } }
            Rectangle {
                width: 17; height: 17; radius: 9; y: 3
                x: row.checked ? 22 : 3
                color: row.checked ? backend.palette.onAccent : backend.palette.surface
                Behavior on x { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
            }
        }
        MouseArea { anchors.fill: parent; enabled: row.enabled; cursorShape: Qt.PointingHandCursor; onClicked: row.toggled(!row.checked) }
    }

    component EventRow: Rectangle {
        property var ev: ({})
        Layout.fillWidth: true
        implicitHeight: eventContent.implicitHeight + 14
        radius: 9
        color: (ev.kind === "aha" || ev.kind === "extra_aha") ? backend.palette.accentSoft : ((ev.kind === "ultimate" || ev.kind === "gear_start") ? backend.palette.surface3 : backend.palette.surface2)
        RowLayout {
            id: eventContent
            x: 10; y: 7; width: parent.width - 20; spacing: 8
            Text { text: (ev.av_text || "0.00") + " AV"; color: backend.palette.accent; font.pixelSize: page.fs(10); font.bold: true; Layout.preferredWidth: 62; horizontalAlignment: Text.AlignRight }
            ColumnLayout {
                Layout.fillWidth: true; spacing: 1
                RowLayout { Layout.fillWidth: true; spacing: 6
                    Text { text: ev.actor || ""; color: backend.palette.text; font.pixelSize: page.fs(11); font.bold: true }
                    Text { text: ev.action || ""; color: (ev.kind === "aha" || ev.kind === "extra_aha") ? backend.palette.accent : backend.palette.muted; font.pixelSize: page.fs(9) }
                    Item { Layout.fillWidth: true }
                    Text { text: ev.kind_label || ""; visible: (ev.kind_label || "") !== (ev.action || ""); color: backend.palette.dim; font.pixelSize: page.fs(8) }
                }
                Text { Layout.fillWidth: true; text: ev.detail || ""; visible: (ev.detail || "") !== ""; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
            }
        }
    }

    component MetricTile: Rectangle {
        property string label: ""
        property string value: ""
        property bool highlight: false
        Layout.fillWidth: true
        Layout.minimumWidth: 110
        implicitHeight: metricCol.implicitHeight + 18
        radius: 11
        color: highlight ? backend.palette.accentSoft : backend.palette.surface2
        border.width: 1; border.color: highlight ? backend.palette.accentBorder : backend.palette.borderSoft
        ColumnLayout { id: metricCol; x: 11; y: 8; width: parent.width - 22; spacing: 2
            Text { text: label; color: backend.palette.muted; font.pixelSize: page.fs(8) }
            Text { text: value; color: highlight ? backend.palette.accent : backend.palette.text; font.pixelSize: page.fs(15); font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 12

        // ============================================================ 配队 / 参数
        Card {
            Layout.preferredWidth: 382
            Layout.fillHeight: true
            ColumnLayout {
                anchors.fill: parent; anchors.leftMargin: 18; anchors.rightMargin: 18; anchors.topMargin: 15; anchors.bottomMargin: 13
                spacing: 6
                RowLayout { Layout.fillWidth: true
                    Text { text: "离线排轴计算器"; color: backend.palette.text; font.pixelSize: page.fs(19); font.bold: true }
                    Item { Layout.fillWidth: true }
                    Text { text: "LOCAL  /  AV ENGINE"; color: backend.palette.dim; font.pixelSize: page.fs(8); font.letterSpacing: 0.4 }
                }
                Text { Layout.fillWidth: true; text: "读取本机账号缓存中的速度、光锥、遗器套装；不读内存、不注入、不自动出牌。"; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                Text { Layout.fillWidth: true; Layout.topMargin: 2; text: "1 号位 = 主C（花火/布洛妮娅/星期日的指向拉条对象）；其余角色按选择顺序排列。"; color: backend.palette.accent; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap }
                Rectangle {
                    Layout.fillWidth: true; implicitHeight: solverCol.implicitHeight + 16; radius: 12; color: backend.palette.surface2; border.color: backend.palette.border
                    ColumnLayout { id: solverCol; anchors.fill: parent; anchors.margins: 8; spacing: 4
                        RowLayout { Layout.fillWidth: true
                            Text { text: "新求解器 · 当前配队 approx"; color: backend.palette.text; font.pixelSize: page.fs(10); font.bold: true }
                            Item { Layout.fillWidth: true }
                            Rectangle { width: 86; height: 26; radius: 8; color: backend.palette.accent
                                Text { anchors.centerIn: parent; text: "运行 approx"; color: backend.palette.onAccent; font.pixelSize: page.fs(9) }
                                MouseArea { anchors.fill: parent; onClicked: backend.computeSolverPreview() }
                            }
                        }
                        Text { Layout.fillWidth: true; text: solverResult.timeline ? ("状态: " + (solverResult.status || "") + " / " + (solverResult.mode || "") + " / 证明最优: " + (solverResult.proven_optimal ? "是" : "否") + " / 总伤害: " + (solverResult.total_damage || 0)) : "选择当前账号配队后点击“运行 approx”；使用真实账号面板+配队角色运行新求解器（非最优保证）。"; color: backend.palette.muted; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap }
                        Text { Layout.fillWidth: true; visible: (solverResult.error || "") !== ""; text: "求解器错误: " + (solverResult.error || ""); color: backend.palette.danger; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap }
                        Text { Layout.fillWidth: true; visible: (solverResult.unmodeled_for_request || []).length > 0; text: "未计入本请求(unmodeled_for_request): " + (solverResult.unmodeled_for_request || []).join("；"); color: backend.palette.accent; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap }
                        Text { Layout.fillWidth: true; visible: (solverResult.capability_gaps || []).length > 0; text: "全局能力缺口(capability_gaps): " + (solverResult.capability_gaps || []).join("；"); color: backend.palette.muted; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap }
                        Text { Layout.fillWidth: true; visible: solverResult.note !== undefined; text: solverResult.note || ""; color: backend.palette.dim; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap }
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true; spacing: 5; Layout.topMargin: 2
                    Repeater {
                        model: 4
                        Rectangle {
                            id: slotBox
                            Layout.fillWidth: true
                            readonly property var slotData: page.slots[index] || ({})
                            readonly property bool filled: slotData.filled === true
                            implicitHeight: slotContent.implicitHeight + 16
                            radius: 12
                            color: backend.palette.surface2
                            border.width: 1; border.color: filled ? backend.palette.border : backend.palette.borderSoft
                            ColumnLayout {
                                id: slotContent
                                x: 11; y: 8; width: parent.width - 22; spacing: 4
                                RowLayout { Layout.fillWidth: true; spacing: 8
                                    Rectangle { width: 24; height: 24; radius: 8; color: filled ? backend.palette.accent : backend.palette.surface3; Text { anchors.centerIn: parent; text: index + 1; color: filled ? backend.palette.onAccent : backend.palette.muted; font.pixelSize: page.fs(10); font.bold: true } }
                                    ColumnLayout { Layout.fillWidth: true; spacing: 1
                                        Text { text: slotBox.filled ? (slotData.name + (index === 0 ? "  · 主C" : "")) : (index === 0 ? "1号位 · 主C（点击选择）" : (index + 1) + "号位（点击选择）"); color: slotBox.filled ? backend.palette.text : backend.palette.muted; font.pixelSize: page.fs(11); font.bold: slotBox.filled; elide: Text.ElideRight; Layout.fillWidth: true }
                                        Text { visible: slotBox.filled; text: slotBox.filled ? (slotData.path + " / " + slotData.element + "  ·  速度 " + (slotData.speed || "?") + "  ·  " + slotData.lightCone) : ""; color: backend.palette.muted; font.pixelSize: page.fs(8); elide: Text.ElideRight; Layout.fillWidth: true }
                                    }
                                    SmallButton { label: slotBox.filled ? "更换" : "选择"; height: 28; onClicked: page.pickerOpen(index) }
                                }
                                RowLayout { Layout.fillWidth: true; visible: slotBox.filled; spacing: 6
                                    Text { text: "终结技节奏"; color: backend.palette.dim; font.pixelSize: page.fs(8) }
                                    ComboBox {
                                        id: cadenceBox
                                        Layout.fillWidth: true; height: 28
                                        model: backend.ultCadenceOptions
                                        currentIndex: slotBox.slotData.cadenceIndex || 0
                                        font.pixelSize: page.fs(9)
                                        onActivated: function(idx) { backend.setUltCadence(index, idx) }
                                        background: Rectangle { color: backend.palette.field; radius: 8; border.width: 1; border.color: backend.palette.borderSoft }
                                        contentItem: Text { leftPadding: 9; text: cadenceBox.displayText; color: backend.palette.textSoft; font.pixelSize: page.fs(9); verticalAlignment: Text.AlignVCenter }
                                    }
                                }
                            }
                        }
                    }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: backend.palette.borderSoft; Layout.topMargin: 2 }
                ToggleRow { title: "计入终结技 / 光锥 / 遗器拉条"; desc: "使用角色模板与装备识别（舞！舞！舞！、翁瓦克、晨昏交界的翔鹰4等）；关闭后只按面板速度与开场翁瓦克计算。"; checked: backend.calcUltimates; onToggled: function(v) { backend.setCalcUltimates(v) } }
                ToggleRow { title: "启用阿哈时刻（欢愉队）"; desc: page.elationCount() > 0 ? ("当前检测到 " + page.elationCount() + " 名欢愉角色；阿哈按 80 + 0.2×最快 + 0.1×第二快 的速度排到行动轴上。") : "队伍里至少要有 1 名欢愉命途角色；未选择时此开关不产生阿哈事件。"; checked: backend.calcAha; enabled: page.elationCount() > 0; opacity: page.elationCount() > 0 ? 1 : 0.5; onToggled: function(v) { backend.setCalcAha(v) } }

                RowLayout { Layout.fillWidth: true; spacing: 5; Layout.topMargin: 1
                    Text { text: "循环窗口"; color: backend.palette.muted; font.pixelSize: page.fs(9) }
                    Repeater { model: [1, 2, 3, 4]
                        Rectangle {
                            width: 30; height: 26; radius: 8
                            readonly property bool active: backend.anchorTurns === modelData
                            color: active ? backend.palette.accent : backend.palette.surface2
                            border.width: 1; border.color: active ? backend.palette.accent : backend.palette.borderSoft
                            Text { anchors.centerIn: parent; text: modelData; color: parent.active ? backend.palette.onAccent : backend.palette.muted; font.pixelSize: page.fs(9); font.bold: parent.active }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: backend.setAnchorTurns(modelData) }
                        }
                    }
                    Text { Layout.fillWidth: true; text: "1号位行动次数"; color: backend.palette.dim; font.pixelSize: page.fs(8); elide: Text.ElideRight }
                }

                Item { Layout.fillHeight: true; Layout.minimumHeight: 2 }
                RowLayout { Layout.fillWidth: true; spacing: 6
                    Rectangle {
                        Layout.fillWidth: true; height: 42; radius: 12
                        color: btnMouse.containsMouse ? backend.palette.accentHover : backend.palette.accent
                        Behavior on color { ColorAnimation { duration: 110 } }
                        Text { anchors.centerIn: parent; text: "计算排轴"; color: backend.palette.onAccent; font.pixelSize: page.fs(14); font.bold: true }
                        MouseArea { id: btnMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: backend.computeRotation() }
                    }
                    SmallButton { label: "清空"; height: 42; danger: true; onClicked: backend.clearTeam() }
                }
                Text { Layout.fillWidth: true; text: "配队、终结技节奏或开关变化后，旧结果会被清除，请重新点击“计算排轴”。"; color: backend.palette.dim; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap }
            }
        }

        // ============================================================ 结果区
        ScrollView {
            id: resultScroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            contentHeight: rightCol.implicitHeight + 6
            ScrollBar.vertical: ScrollBar { width: 8; policy: ScrollBar.AsNeeded }

            ColumnLayout {
                id: rightCol
                width: resultScroll.availableWidth
                spacing: 12

                // 空状态 / 未绑定账号
                Card {
                    Layout.fillWidth: true
                    visible: !page.hasResult && !page.hasError
                    implicitHeight: emptyCol.implicitHeight + 36
                    ColumnLayout {
                        id: emptyCol
                        x: 22; y: 18; width: parent.width - 44; spacing: 9
                        Text { text: "规划你的每一次行动"; color: backend.palette.text; font.pixelSize: page.fs(23); font.bold: true }
                        Text { Layout.fillWidth: true; text: "离线排轴 · 第一阶段：行动值与拉条 / 终结技 / 阿哈时刻"; color: backend.palette.accent; font.pixelSize: page.fs(11); font.bold: true }
                        Rectangle { Layout.fillWidth: true; implicitHeight: formulaCol.implicitHeight + 24; radius: 13; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.borderSoft
                            ColumnLayout { id: formulaCol; x: 14; y: 11; width: parent.width - 28; spacing: 4
                                Text { text: "行动值公式"; color: backend.palette.muted; font.pixelSize: page.fs(9) }
                                Text { text: "AV = (10000 − 当前行动点) ÷ 速度"; color: backend.palette.text; font.pixelSize: page.fs(16); font.bold: true }
                                Text { Layout.fillWidth: true; text: "每 1% 行动提前 ≈ 给目标 +100 行动点；行动延后则 −100。速度改变只影响之后的行进，不清空已有行动点。"; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                            }
                        }
                        Text { Layout.fillWidth: true; visible: backend.accountHasProfile; text: "① 在左侧 1–4 号位选择账号角色；1号位放主C。\n② 可调整每个角色的终结技节奏，并选择循环窗口。\n③ 点击“计算排轴”：启动轴列出开场一次性效果；没有开场效果时会明确提示“无独立启动轴”；循环轴取稳态窗口并逐条列出 AV、角色、行动与原因。"; color: backend.palette.textSoft; font.pixelSize: page.fs(10); wrapMode: Text.WordWrap; lineHeight: 1.25 }
                        Rectangle { Layout.fillWidth: true; visible: !backend.accountHasProfile; implicitHeight: noAccountCol.implicitHeight + 24; radius: 13; color: backend.palette.accentSoft; border.width: 1; border.color: backend.palette.accentBorder
                            ColumnLayout { id: noAccountCol; x: 14; y: 11; width: parent.width - 28; spacing: 6
                                Text { text: "还没有账号角色数据"; color: backend.palette.text; font.pixelSize: page.fs(13); font.bold: true }
                                Text { Layout.fillWidth: true; text: "排轴计算器会读取工具中的账号角色速度/光锥/遗器。请先到账号工作台完成米游社账号绑定并刷新战绩，再回来选择配队。"; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                                SmallButton { label: "去账号工作台"; primary: true; onClicked: backend.goPage("account") }
                            }
                        }
                        Text { Layout.fillWidth: true; text: "已识别的机制会逐条写入结果；未建模的专属机制会如实列出，不会猜测后混进 AV。"; color: backend.palette.dim; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                    }
                }

                // 错误
                Card {
                    Layout.fillWidth: true
                    visible: page.hasError
                    implicitHeight: errorCol.implicitHeight + 32
                    ColumnLayout { id: errorCol; x: 20; y: 15; width: parent.width - 40; spacing: 8
                        Text { text: "无法计算这次排轴"; color: backend.palette.danger; font.pixelSize: page.fs(18); font.bold: true }
                        Text { Layout.fillWidth: true; text: page.result.error || "未知错误"; color: backend.palette.text; font.pixelSize: page.fs(11); wrapMode: Text.WordWrap }
                        Text { Layout.fillWidth: true; text: "检查配队人数（1–4）、账号速度数据是否已经刷新，然后重试。"; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                    }
                }

                // 概览
                Card {
                    Layout.fillWidth: true
                    visible: page.hasResult
                    implicitHeight: summaryCol.implicitHeight + 30
                    ColumnLayout {
                        id: summaryCol
                        x: 18; y: 14; width: parent.width - 36; spacing: 7
                        RowLayout { Layout.fillWidth: true
                            Text { text: "排轴结果"; color: backend.palette.text; font.pixelSize: page.fs(17); font.bold: true }
                            Item { Layout.fillWidth: true }
                            Rectangle { implicitWidth: archetypeText.implicitWidth + 18; height: 26; radius: 9; color: backend.palette.accentSoft; border.width: 1; border.color: backend.palette.accentBorder; Text { id: archetypeText; anchors.centerIn: parent; text: page.result.archetype || ""; color: backend.palette.accent; font.pixelSize: page.fs(9); font.bold: true } }
                        }
                        Text { Layout.fillWidth: true; text: page.result.team_name || ""; color: backend.palette.text; font.pixelSize: page.fs(14); font.bold: true; wrapMode: Text.WordWrap }
                        Text { Layout.fillWidth: true; text: page.result.archetype_hint || ""; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                        RowLayout { Layout.fillWidth: true; spacing: 7
                            MetricTile { label: "启动轴"; value: page.result.has_opening ? (page.fmt(page.result.opening_av, 2) + " AV") : "无独立启动轴"; highlight: page.result.has_opening === true }
                            MetricTile { label: "循环窗口"; value: page.fmt(page.result.loop_av, 2) + " AV"; highlight: true }
                            MetricTile { label: "阿哈时刻速度"; value: page.result.has_aha ? page.fmt(page.result.aha_speed, 1) : "—"; highlight: page.result.has_aha === true }
                            MetricTile { label: "循环锚点"; value: "1号位 " + (page.result.anchor_turns || 0) + " 动"; highlight: false }
                        }
                        Text { Layout.fillWidth: true; text: page.result.notes && page.result.notes.length ? page.result.notes[0] : ""; color: backend.palette.textSoft; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                        Text { Layout.fillWidth: true; visible: page.result.has_aha === true; text: page.result.aha_speed_detail || ""; color: backend.palette.accent; font.pixelSize: page.fs(10); wrapMode: Text.WordWrap }
                    }
                }

                // 启动轴
                Card {
                    Layout.fillWidth: true
                    visible: page.hasResult
                    implicitHeight: startupCol.implicitHeight + 30
                    ColumnLayout {
                        id: startupCol
                        x: 18; y: 14; width: parent.width - 36; spacing: 7
                        RowLayout { Layout.fillWidth: true
                            Text { text: "启动轴"; color: backend.palette.text; font.pixelSize: page.fs(16); font.bold: true }
                            Item { Layout.fillWidth: true }
                            Text { text: page.result.has_opening ? ("开场至 " + page.fmt(page.result.opening_av, 2) + " AV") : "无独立启动轴"; color: backend.palette.accent; font.pixelSize: page.fs(9); font.bold: true }
                        }
                        Text { Layout.fillWidth: true; text: page.result.notes && page.result.notes.length ? page.result.notes[0] : ""; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                        Repeater { model: page.result.opening || []
                            EventRow { ev: modelData }
                        }
                        Rectangle { Layout.fillWidth: true; visible: !page.result.has_opening; implicitHeight: noOpeningText.implicitHeight + 22; radius: 11; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.borderSoft
                            Text { id: noOpeningText; x: 13; y: 10; width: parent.width - 26; text: "该配队没有独立启动轴：开场没有翁瓦克开场拉条、首动终结技或首次终结技额外效果；第一轮就是稳态循环，请看下方循环轴。"; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                        }
                    }
                }

                // 循环轴
                Card {
                    Layout.fillWidth: true
                    visible: page.hasResult
                    implicitHeight: loopCol.implicitHeight + 30
                    ColumnLayout {
                        id: loopCol
                        x: 18; y: 14; width: parent.width - 36; spacing: 7
                        RowLayout { Layout.fillWidth: true
                            Text { text: "循环轴（稳态窗口）"; color: backend.palette.text; font.pixelSize: page.fs(16); font.bold: true }
                            Item { Layout.fillWidth: true }
                            Text { text: page.fmt(page.result.loop_av, 2) + " AV  /  1号位 " + (page.result.anchor_turns || 0) + " 动"; color: backend.palette.accent; font.pixelSize: page.fs(9); font.bold: true }
                        }
                        Text { Layout.fillWidth: true; text: page.result.notes && page.result.notes.length > 1 ? page.result.notes[1] : ""; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                        Repeater { model: page.result.loop || []
                            EventRow { ev: modelData }
                        }
                    }
                }

                // 角色机制与节奏
                Card {
                    Layout.fillWidth: true
                    visible: page.hasResult && page.result.units && page.result.units.length > 0
                    implicitHeight: unitsCol.implicitHeight + 30
                    ColumnLayout {
                        id: unitsCol
                        x: 18; y: 14; width: parent.width - 36; spacing: 7
                        Text { text: "角色机制与终结技节奏"; color: backend.palette.text; font.pixelSize: page.fs(15); font.bold: true }
                        Repeater { model: page.result.units || []
                            Rectangle {
                                Layout.fillWidth: true
                                implicitHeight: unitCol.implicitHeight + 16
                                radius: 10; color: backend.palette.surface2; border.width: 1; border.color: backend.palette.borderSoft
                                ColumnLayout {
                                    id: unitCol
                                    x: 12; y: 8; width: parent.width - 24; spacing: 2
                                    RowLayout { Layout.fillWidth: true; spacing: 6
                                        Text { text: modelData.name; color: backend.palette.text; font.pixelSize: page.fs(11); font.bold: true }
                                        Text { text: "速度 " + modelData.speed + "  ·  " + modelData.path + " / " + modelData.element + "  ·  " + modelData.role; color: backend.palette.muted; font.pixelSize: page.fs(8) }
                                    }
                                    Text { Layout.fillWidth: true; text: "终结技：" + modelData.ultimate_rule; color: backend.palette.textSoft; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                                    Text { Layout.fillWidth: true; visible: modelData.notes && modelData.notes.length > 0; text: (modelData.notes || []).join("  ·  "); color: backend.palette.muted; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap }
                                    Text { Layout.fillWidth: true; visible: modelData.unmodeled && modelData.unmodeled.length > 0; text: "未建模：" + (modelData.unmodeled || []).join("  ·  "); color: backend.palette.gold; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap }
                                }
                            }
                        }
                    }
                }

                // 计算依据与边界
                Card {
                    Layout.fillWidth: true
                    visible: page.hasResult
                    implicitHeight: assumptionsCol.implicitHeight + 30
                    ColumnLayout {
                        id: assumptionsCol
                        x: 18; y: 14; width: parent.width - 36; spacing: 6
                        Text { text: "计算依据与未建模边界"; color: backend.palette.text; font.pixelSize: page.fs(15); font.bold: true }
                        Text { text: "已计入"; color: backend.palette.accent; font.pixelSize: page.fs(10); font.bold: true }
                        Repeater { model: page.result.included || []
                            Text { Layout.fillWidth: true; text: "· " + modelData; color: backend.palette.textSoft; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                        }
                        Text { text: "未建模 / 需谨慎"; color: backend.palette.gold; font.pixelSize: page.fs(10); font.bold: true; Layout.topMargin: 3 }
                        Repeater { model: page.result.not_modeled || []
                            Text { Layout.fillWidth: true; text: "· " + modelData; color: backend.palette.muted; font.pixelSize: page.fs(9); wrapMode: Text.WordWrap }
                        }
                        Text { Layout.fillWidth: true; text: "离线排轴是行动值规划工具，不是伤害计算器；实际对局中的受击回能、击杀、减速/推条、忆灵行动与随机目标都可能改变轴。请以游戏实测为准。"; color: backend.palette.dim; font.pixelSize: page.fs(8); wrapMode: Text.WordWrap; Layout.topMargin: 3 }
                    }
                }

                Item { height: 4 }
            }
        }
    }

    // ============================================================ 角色选择弹窗
    Popup {
        id: charPicker
        objectName: "rotationCharPicker"
        property int targetSlot: 0
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        anchors.centerIn: Overlay.overlay
        width: Math.min(600, page.width - 40)
        height: Math.min(650, page.height - 40)
        padding: 0
        background: Rectangle { radius: 18; color: backend.palette.surface; border.width: 1; border.color: backend.palette.border }
        contentItem: ColumnLayout {
            anchors.fill: parent; anchors.margins: 20; spacing: 9
            RowLayout { Layout.fillWidth: true
                ColumnLayout { spacing: 2
                    Text { text: "选择角色 · 第 " + (charPicker.targetSlot + 1) + " 号位"; color: backend.palette.text; font.pixelSize: page.fs(17); font.bold: true }
                    Text { text: "滚轮滚动列表 · 点击角色选中 · " + (charPicker.targetSlot === 0 ? "1号位是主C，也是指向拉条的默认目标" : "同一名角色不会重复出现在两个位置"); color: backend.palette.muted; font.pixelSize: page.fs(9) }
                }
                Item { Layout.fillWidth: true }
                SmallButton { label: "✕"; height: 28; onClicked: charPicker.close() }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: backend.palette.borderSoft }
            ListView {
                id: charPickerList
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true; spacing: 4
                model: backend.accountCharacters
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { width: 8; policy: ScrollBar.AsNeeded }
                delegate: Rectangle {
                    width: ListView.view.width - 14; height: 58; radius: 10
                    color: charMouse.containsMouse ? backend.palette.surface3 : backend.palette.surface2
                    border.width: 1; border.color: backend.palette.borderSoft
                    Behavior on color { ColorAnimation { duration: 100 } }
                    Text { x: 12; y: 7; text: modelData.name + "   Lv." + modelData.level; color: backend.palette.text; font.pixelSize: page.fs(11); font.bold: true }
                    Text { x: 12; y: 30; text: modelData.path + " / " + modelData.element + "  ·  速度 " + ((modelData.stats || []).filter(function(s) { return s.name === "速度" }).map(function(s) { return s.display })[0] || "?") + "  ·  " + ((modelData.light_cone || {}).name || "未装备光锥"); color: backend.palette.muted; font.pixelSize: page.fs(8); elide: Text.ElideRight; width: parent.width - 24 }
                    MouseArea { id: charMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { backend.setTeamSlot(charPicker.targetSlot, index); charPicker.close() } }
                }
            }
            Text { Layout.fillWidth: true; visible: backend.accountCharacters.length === 0; text: "账号里还没有角色数据。请先在账号工作台绑定米游社并刷新战绩。"; color: backend.palette.muted; font.pixelSize: page.fs(10); wrapMode: Text.WordWrap }
        }
    }
}
