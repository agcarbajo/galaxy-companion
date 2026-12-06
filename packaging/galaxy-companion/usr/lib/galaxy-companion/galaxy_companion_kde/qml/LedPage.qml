// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

// The status LED: rules for when it lights up, in which colour and how
// (led_rules.RuleList, the same list the GNOME app edits).
FormCard.FormCardPage {
    id: page
    title: "LED"

    function tr(t) { return catalogue.tr(t) }
    property bool ledOn: companionSettings.getBool("led-enabled")
    property bool advanced: companionSettings.getBool("led-advanced")
    Connections {
        target: companionSettings
        function onChanged(key) {
            if (key === "led-enabled")
                page.ledOn = companionSettings.getBool(key)
            else if (key === "led-advanced")
                page.advanced = companionSettings.getBool(key)
        }
    }

    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        FormCard.FormSectionText {
            text: tr("The status LED lights up following the rules below. With it off, the LED goes back to what the system does on its own.")
        }
        SettingSwitch { key: "led-enabled"; text: tr("Use the status LED") }
        SettingSlider {
            key: "led-brightness"
            enabled: page.ledOn
            text: tr("Brightness")
            from: 10; to: 100; stepSize: 10
            showValue: false
        }
    }

    FormCard.FormHeader { title: tr("Rules") }
    FormCard.FormCard {
        enabled: page.ledOn
        FormCard.FormSectionText { text: tr("The first rule that holds, from the top, decides the colour.") }
        FormCard.FormTextDelegate {
            visible: led.rules.length === 0
            text: tr("No rules")
            description: tr("The LED stays off. Add a rule with +.")
        }
        Repeater {
            model: led.rules
            delegate: FormCard.AbstractFormDelegate {
                id: ruleRow
                required property var modelData
                required property int index
                onClicked: ruleDialog.edit(modelData.id, false)
                contentItem: RowLayout {
                    // Up and down instead of dragging: the priority order
                    ColumnLayout {
                        spacing: 0
                        QQC2.ToolButton {
                            icon.name: "arrow-up-symbolic"
                            enabled: ruleRow.index > 0
                            onClicked: led.move(ruleRow.modelData.id, -1)
                            QQC2.ToolTip.text: tr("Move Up")
                            QQC2.ToolTip.visible: hovered
                        }
                        QQC2.ToolButton {
                            icon.name: "arrow-down-symbolic"
                            enabled: ruleRow.index < led.rules.length - 1
                            onClicked: led.move(ruleRow.modelData.id, 1)
                            QQC2.ToolTip.text: tr("Move Down")
                            QQC2.ToolTip.visible: hovered
                        }
                    }
                    LedDot { color: ruleRow.modelData.color }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        QQC2.Label { Layout.fillWidth: true; text: ruleRow.modelData.title; wrapMode: Text.Wrap }
                        QQC2.Label {
                            Layout.fillWidth: true
                            text: ruleRow.modelData.subtitle
                            wrapMode: Text.Wrap
                            opacity: 0.7
                            font: Kirigami.Theme.smallFont
                        }
                    }
                    QQC2.Switch {
                        checked: ruleRow.modelData.enabled
                        onToggled: led.toggle(ruleRow.modelData.id, checked)
                    }
                    Kirigami.Icon {
                        source: "go-next-symbolic"
                        implicitWidth: Kirigami.Units.iconSizes.small
                        implicitHeight: implicitWidth
                    }
                }
            }
        }
        FormCard.FormButtonDelegate {
            icon.name: "list-add-symbolic"
            text: tr("Add Rule")
            onClicked: ruleDialog.edit(led.add(), true)
        }
    }

    FormCard.FormHeader { title: tr("Quiet Hours") }
    FormCard.FormCard {
        enabled: page.ledOn
        SettingSwitch {
            id: quiet
            key: "led-quiet-enabled"
            text: tr("Turn the LED off at night")
            description: led.quietHours
        }
        FormCard.FormSpinBoxDelegate {
            visible: quiet.checked
            label: tr("From")
            from: 0; to: 23
            value: companionSettings.getInt("led-quiet-start")
            textFromValue: function (value) { return led.hour(value) }
            onValueChanged: companionSettings.setInt("led-quiet-start", value)
        }
        FormCard.FormSpinBoxDelegate {
            visible: quiet.checked
            label: tr("Until")
            from: 0; to: 23
            value: companionSettings.getInt("led-quiet-end")
            textFromValue: function (value) { return led.hour(value) }
            onValueChanged: companionSettings.setInt("led-quiet-end", value)
        }
    }

    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        enabled: page.ledOn
        FormCard.FormButtonDelegate {
            icon.name: "edit-undo-symbolic"
            text: tr("Restore Default Rules")
            onClicked: led.reset()
        }
    }

    // Last, for people who script their machines
    FormCard.FormHeader { title: tr("Advanced") }
    FormCard.FormCard {
        enabled: page.ledOn
        SettingSwitch {
            key: "led-advanced"
            text: tr("Custom conditions")
            description: tr("Adds “A custom signal is on” and “A command succeeds” to the situations of a rule")
        }
        FormCard.FormButtonDelegate {
            visible: page.advanced
            icon.name: "edit-copy-symbolic"
            text: tr("Turn a signal on or off from a script")
            description: "galaxy-companion --led-signal NAME on|off"
            onClicked: led.copyUsage("galaxy-companion --led-signal NAME on")
        }
        FormCard.FormTextDelegate {
            visible: page.advanced
            text: tr("What NAME is")
            description: tr("The name of the signal, as written in a rule with “A custom signal is on”: letters, digits, - and _. For example, galaxy-companion --led-signal backup on lights the rules waiting for the signal “backup”, and off turns them off again.")
        }
        FormCard.FormTextDelegate {
            visible: page.advanced
            text: tr("Commands")
            description: tr("Run with sh as you, at most every 30 seconds; a command that takes longer than 10 seconds counts as failed. The rule holds while the last run succeeded.")
        }
    }

    LedRuleDialog { id: ruleDialog }
}
