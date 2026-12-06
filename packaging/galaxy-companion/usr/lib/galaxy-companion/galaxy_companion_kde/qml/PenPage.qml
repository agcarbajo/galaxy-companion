// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard
import "pen.js" as Pen

FormCard.FormCardPage {
    id: page
    title: "S Pen"

    function tr(t) { return catalogue.tr(t) }

    // GSettings-backed values, refreshed when the schema changes
    property bool remoteEnabled: companionSettings.getBool("spen-remote-enabled")
    property bool pointerMode: companionSettings.getString("spen-remote-mode") === "pointer"
    readonly property bool remoteOn: remoteEnabled && hardware.bluetoothAvailable && catalogue.has("spen-remote")

    Connections {
        target: companionSettings
        function onChanged(key) {
            if (key === "spen-remote-enabled")
                page.remoteEnabled = companionSettings.getBool(key)
            else if (key === "spen-remote-mode")
                page.pointerMode = companionSettings.getString(key) === "pointer"
        }
    }

    Kirigami.Icon {
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: Kirigami.Units.largeSpacing * 2
        implicitWidth: Kirigami.Units.iconSizes.enormous
        implicitHeight: implicitWidth
        source: "input-tablet"
    }
    Kirigami.Heading {
        Layout.alignment: Qt.AlignHCenter
        level: 2
        text: Pen.describe(hardware, page.tr)
    }

    FormCard.FormHeader { title: tr("Battery"); visible: hardware.penBattery >= 0 }
    FormCard.FormCard {
        visible: hardware.penBattery >= 0
        FormCard.AbstractFormDelegate {
            background: null
            contentItem: RowLayout {
                Kirigami.Icon {
                    source: hardware.penCharging ? "battery-charging" : "battery-good"
                    implicitWidth: Kirigami.Units.iconSizes.smallMedium
                    implicitHeight: implicitWidth
                }
                QQC2.ProgressBar {
                    Layout.fillWidth: true
                    from: 0; to: 100
                    value: hardware.penBattery
                }
                QQC2.Label { text: hardware.penBattery + "%" }
            }
        }
    }

    FormCard.FormHeader {
        title: tr("Remote features")
        visible: catalogue.has("spen-remote")
    }
    FormCard.FormCard {
        visible: catalogue.has("spen-remote")
        FormCard.FormTextDelegate {
            visible: !hardware.bluetoothAvailable
            text: tr("Bluetooth is turned off")
            description: tr("Turn on Bluetooth to use S Pen remote features.")
            icon.name: "network-bluetooth-inactive"
        }
        FormCard.FormSwitchDelegate {
            text: tr("Enable S Pen remote features")
            description: tr("When disabled, Bluetooth disconnects and the S Pen remains available for writing.")
            icon.name: "network-bluetooth"
            enabled: hardware.bluetoothAvailable
            checked: page.remoteOn
            onToggled: companionSettings.setBool("spen-remote-enabled", checked)
        }
        FormCard.FormComboBoxDelegate {
            text: tr("Remote mode")
            description: tr("Air gestures and pointer mode cannot be used at the same time.")
            enabled: page.remoteOn
            model: [tr("Air gestures"), tr("Pointer")]
            currentIndex: page.pointerMode ? 1 : 0
            onActivated: companionSettings.setString("spen-remote-mode", currentIndex === 1 ? "pointer" : "gestures")
        }
    }

    FormCard.FormHeader {
        title: tr("S Pen behaviour")
        visible: catalogue.has("spen-dock")
    }
    FormCard.FormCard {
        visible: catalogue.has("spen-dock")
        SettingSwitch {
            key: "ignore-finger-while-hovering"
            text: tr("Ignore finger touches while hovering")
            description: tr("Reject finger input as soon as the S Pen approaches the screen.")
        }
        SettingSwitch {
            key: "disable-digitizer-when-docked"
            text: tr("Disable the digitizer while docked")
            description: tr("Ignore every S Pen on the screen while the bundled pen is inserted.")
        }
    }

    FormCard.FormHeader {
        title: tr("Air actions")
        visible: page.remoteOn && !page.pointerMode
    }
    FormCard.FormCard {
        visible: page.remoteOn && !page.pointerMode
        Repeater {
            model: catalogue.gestures
            delegate: ActionDelegate {
                required property var modelData
                key: modelData.key
                text: modelData.title
                description: modelData.subtitle
            }
        }
    }

    FormCard.FormHeader {
        title: tr("Pointer mode")
        visible: page.remoteOn && page.pointerMode
    }
    FormCard.FormCard {
        visible: page.remoteOn && page.pointerMode
        SettingSlider {
            key: "pointer-sensitivity"
            text: tr("Sensitivity")
            from: 25; to: 500; stepSize: 5
        }
        SettingSlider {
            key: "pointer-smoothing"
            text: tr("Smoothing")
            from: 0; to: 90; stepSize: 5
        }
        SettingSwitch {
            key: "pointer-acceleration"
            text: tr("Pointer acceleration")
            description: tr("Move farther when the S Pen is swung faster.")
        }
    }
}
