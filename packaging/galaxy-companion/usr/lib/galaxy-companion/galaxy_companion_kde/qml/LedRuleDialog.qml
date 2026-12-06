// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import QtQuick.Dialogs as Dialogs
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

// One LED rule: when it holds and how the LED shows it. Every change is
// saved at once (led_rules.RuleList), as in the GNOME app.
Kirigami.Dialog {
    id: dialog
    property string ruleId
    property var rule: ({})
    property var conditions: []
    property var apps: []
    property bool previewing: false

    function tr(t) { return catalogue.tr(t) }
    function edit(id, isNew) {
        ruleId = id
        title = isNew ? tr("New rule") : tr("Rule")
        reload()
        open()
    }
    function reload() {
        rule = led.rule(ruleId)
        conditions = led.conditions(ruleId)
        apps = led.apps(ruleId)
    }
    function set(field, value) {
        var ok = led.update(ruleId, field, value)
        reload()
        return ok
    }
    function indexOfId(list, id) {
        for (var i = 0; i < list.length; i++)
            if (list[i].id === id)
                return i
        return -1
    }

    // Leaving the dialog ends a try at once, not when its time is up
    onClosed: if (previewing) { led.preview(""); previewing = false }

    preferredWidth: Kirigami.Units.gridUnit * 26
    preferredHeight: Kirigami.Units.gridUnit * 36
    standardButtons: Kirigami.Dialog.Close
    padding: 0

    QQC2.ScrollView {
        ColumnLayout {
            width: dialog.preferredWidth - Kirigami.Units.largeSpacing * 2
            spacing: 0

            FormCard.FormHeader { title: dialog.tr("When") }
            FormCard.FormCard {
                FormCard.FormComboBoxDelegate {
                    text: dialog.tr("Situation")
                    model: dialog.conditions
                    textRole: "label"
                    currentIndex: dialog.indexOfId(dialog.conditions, dialog.rule.condition)
                    onActivated: dialog.set("condition", dialog.conditions[currentIndex].id)
                }
                FormCard.FormComboBoxDelegate {
                    visible: dialog.rule.condition === "notification"
                    text: dialog.tr("App")
                    model: dialog.apps
                    textRole: "name"
                    currentIndex: dialog.indexOfId(dialog.apps, dialog.rule.app)
                    onActivated: dialog.set("app", dialog.apps[currentIndex].id)
                }
                FormCard.FormTextFieldDelegate {
                    id: signalField
                    visible: dialog.rule.condition === "signal"
                    label: dialog.tr("Signal name")
                    text: dialog.rule.signal || ""
                    onAccepted: status = dialog.set("signal", text) ? Kirigami.MessageType.Information : Kirigami.MessageType.Error
                    onEditingFinished: status = dialog.set("signal", text) ? Kirigami.MessageType.Information : Kirigami.MessageType.Error
                }
                FormCard.FormTextFieldDelegate {
                    visible: dialog.rule.condition === "command"
                    label: dialog.tr("Command")
                    text: dialog.rule.command || ""
                    onEditingFinished: dialog.set("command", text)
                }
                FormCard.FormSpinBoxDelegate {
                    visible: dialog.rule.condition === "command"
                    label: dialog.tr("Run every")
                    from: led.intervalRange[0]; to: led.intervalRange[1]; stepSize: 30
                    value: dialog.rule.interval || 60
                    onValueModified: dialog.set("interval", value)
                }
                FormCard.FormSpinBoxDelegate {
                    visible: dialog.rule.condition === "battery"
                    label: dialog.tr("At least")
                    from: 0; to: 100; stepSize: 5
                    value: dialog.rule.battery_min || 0
                    onValueModified: dialog.set("battery", [value, dialog.rule.battery_max, "min"])
                }
                FormCard.FormSpinBoxDelegate {
                    visible: dialog.rule.condition === "battery"
                    label: dialog.tr("At most")
                    from: 0; to: 100; stepSize: 5
                    value: dialog.rule.battery_max || 100
                    onValueModified: dialog.set("battery", [dialog.rule.battery_min, value, "max"])
                }
                FormCard.FormComboBoxDelegate {
                    visible: dialog.rule.condition === "battery"
                    text: dialog.tr("Charger")
                    model: led.powers
                    textRole: "label"
                    currentIndex: dialog.indexOfId(led.powers, dialog.rule.power)
                    onActivated: dialog.set("power", led.powers[currentIndex].id)
                }
            }

            FormCard.FormHeader { title: dialog.tr("How") }
            FormCard.FormCard {
                FormCard.AbstractFormDelegate {
                    background: null
                    contentItem: ColumnLayout {
                        RowLayout {
                            QQC2.Label { Layout.fillWidth: true; text: dialog.tr("Colour") }
                            QQC2.Label { text: dialog.rule.colorName || ""; opacity: 0.7 }
                            QQC2.Button {
                                icon.name: "color-picker-symbolic"
                                QQC2.ToolTip.text: dialog.tr("Custom colour")
                                QQC2.ToolTip.visible: hovered
                                onClicked: { colorDialog.selectedColor = dialog.rule.color; colorDialog.open() }
                            }
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: Kirigami.Units.smallSpacing
                            Repeater {
                                model: led.palette
                                delegate: QQC2.AbstractButton {
                                    required property var modelData
                                    width: Kirigami.Units.gridUnit * 2
                                    height: width
                                    QQC2.ToolTip.text: modelData.name
                                    QQC2.ToolTip.visible: hovered
                                    onClicked: dialog.set("color", modelData.color)
                                    background: Rectangle {
                                        radius: width / 2
                                        color: modelData.color
                                        border.width: modelData.color === dialog.rule.color ? 3 : 1
                                        border.color: modelData.color === dialog.rule.color
                                                      ? Kirigami.Theme.highlightColor : Qt.rgba(0, 0, 0, 0.15)
                                    }
                                    contentItem: Kirigami.Icon {
                                        visible: modelData.color === dialog.rule.color
                                        source: "checkmark-symbolic"
                                        color: "white"
                                    }
                                }
                            }
                        }
                    }
                }
                FormCard.FormComboBoxDelegate {
                    text: dialog.tr("Effect")
                    model: led.effects
                    textRole: "label"
                    currentIndex: dialog.indexOfId(led.effects, dialog.rule.effect)
                    onActivated: dialog.set("effect", led.effects[currentIndex].id)
                }
                FormCard.FormButtonDelegate {
                    icon.name: "media-playback-start-symbolic"
                    text: dialog.tr("Try it on the LED")
                    description: dialog.tr("Shows this rule for five seconds")
                    onClicked: { dialog.previewing = true; led.preview(dialog.ruleId) }
                }
            }

            FormCard.FormHeader { title: dialog.tr("Priority") }
            FormCard.FormCard {
                FormCard.FormSectionText { text: dialog.tr("When several rules hold at once, the one higher in the list wins.") }
                FormCard.FormButtonDelegate {
                    icon.name: "arrow-up-symbolic"
                    text: dialog.tr("Move Up")
                    enabled: dialog.rule.canUp === true
                    onClicked: { led.move(dialog.ruleId, -1); dialog.reload() }
                }
                FormCard.FormButtonDelegate {
                    icon.name: "arrow-down-symbolic"
                    text: dialog.tr("Move Down")
                    enabled: dialog.rule.canDown === true
                    onClicked: { led.move(dialog.ruleId, 1); dialog.reload() }
                }
                FormCard.FormButtonDelegate {
                    icon.name: "edit-delete-symbolic"
                    text: dialog.tr("Delete Rule")
                    onClicked: { led.remove(dialog.ruleId); dialog.close() }
                }
            }
        }
    }

    Dialogs.ColorDialog {
        id: colorDialog
        title: dialog.tr("Custom colour")
        onAccepted: dialog.set("color", selectedColor.toString().substring(0, 7))
    }
}
