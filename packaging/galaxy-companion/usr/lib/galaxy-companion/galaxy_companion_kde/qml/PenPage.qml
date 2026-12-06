// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

FormCard.FormCardPage {
    id: page
    title: "S Pen"

    function tr(t) { return catalogue.tr(t) }

    // What page_models says about the pen and which sections apply now
    property var view: catalogue.penView()
    Connections {
        target: catalogue
        function onViewsChanged() { page.view = catalogue.penView() }
    }

    // The docked pen pointing the way it is inserted, where the device
    // reports it; the pen icon otherwise
    readonly property bool showsOrientation: catalogue.has("spen-dock") && view.orientation !== ""
    Image {
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: Kirigami.Units.largeSpacing * 2
        Layout.fillWidth: true
        Layout.maximumWidth: Kirigami.Units.gridUnit * 24
        Layout.preferredHeight: Kirigami.Units.gridUnit * 5
        visible: page.showsOrientation
        source: page.showsOrientation ? catalogue.penArt(page.view.orientation) : ""
        sourceSize.width: 760
        fillMode: Image.PreserveAspectFit
    }
    Kirigami.Icon {
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: Kirigami.Units.largeSpacing * 2
        visible: !page.showsOrientation
        implicitWidth: Kirigami.Units.iconSizes.huge
        implicitHeight: implicitWidth
        source: "galaxy-companion-spen-symbolic"
    }
    Kirigami.Heading {
        Layout.alignment: Qt.AlignHCenter
        level: 2
        text: page.view.status
    }
    QQC2.Label {
        Layout.alignment: Qt.AlignHCenter
        Layout.fillWidth: true
        horizontalAlignment: Text.AlignHCenter
        visible: catalogue.has("spen-remote") && text !== ""
        text: page.view.remote
        wrapMode: Text.Wrap
        opacity: 0.7
    }

    FormCard.FormHeader { title: tr("Battery"); visible: page.view.show_battery }
    FormCard.FormCard {
        visible: page.view.show_battery
        FormCard.AbstractFormDelegate {
            background: null
            contentItem: RowLayout {
                Kirigami.Icon {
                    source: page.view.battery.known ? "battery-good-symbolic" : "battery-missing-symbolic"
                    implicitWidth: Kirigami.Units.iconSizes.smallMedium
                    implicitHeight: implicitWidth
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    QQC2.Label { text: tr("S Pen battery") }
                    QQC2.Label {
                        visible: text !== ""
                        text: page.view.battery.subtitle
                        opacity: 0.7
                        font: Kirigami.Theme.smallFont
                    }
                }
                QQC2.ProgressBar {
                    Layout.preferredWidth: Kirigami.Units.gridUnit * 10
                    from: 0; to: 100
                    value: page.view.battery.level
                }
                QQC2.Label { text: page.view.battery.text }
            }
        }
    }

    FormCard.FormHeader { title: tr("S Pen behaviour"); visible: catalogue.has("spen-dock") }
    FormCard.FormCard {
        visible: catalogue.has("spen-dock")
        FormCard.FormSectionText { text: tr("Control touch rejection and when the digitizer is active.") }
        SettingSwitch {
            key: "ignore-finger-while-hovering"
            icon.name: "tool-pointer-symbolic"
            text: tr("Ignore finger touches while hovering")
            description: tr("Reject finger input as soon as the S Pen approaches the screen.")
        }
        SettingSwitch {
            key: "disable-digitizer-when-docked"
            icon.name: "system-shutdown-symbolic"
            text: tr("Disable the digitizer while docked")
            description: tr("Ignore every S Pen on the screen while the bundled pen is inserted.")
        }
    }

    FormCard.FormHeader { title: tr("Remote features"); visible: catalogue.has("spen-remote") }
    FormCard.FormCard {
        visible: catalogue.has("spen-remote")
        FormCard.FormSectionText { text: tr("Use Bluetooth for air gestures or pointer mode.") }
        FormCard.FormTextDelegate {
            visible: !page.view.bluetooth
            text: tr("Bluetooth is turned off")
            description: tr("Turn on Bluetooth to use S Pen remote features.")
            icon.name: "network-bluetooth-inactive-symbolic"
        }
        FormCard.FormSwitchDelegate {
            text: tr("Enable S Pen remote features")
            description: tr("When disabled, Bluetooth disconnects and the S Pen remains available for writing.")
            icon.name: "network-bluetooth-symbolic"
            enabled: page.view.bluetooth
            checked: page.view.enabled
            onToggled: companionSettings.setBool("spen-remote-enabled", checked)
        }
        FormCard.FormComboBoxDelegate {
            text: tr("Remote mode")
            description: tr("Air gestures and pointer mode cannot be used at the same time.")
            icon.name: "input-mouse-symbolic"
            enabled: page.view.enabled
            model: [tr("Air gestures"), tr("Pointer")]
            currentIndex: page.view.pointer ? 1 : 0
            onActivated: companionSettings.setString("spen-remote-mode", currentIndex === 1 ? "pointer" : "gestures")
        }
    }

    FormCard.FormHeader { title: tr("Air actions"); visible: page.view.show_gestures }
    FormCard.FormCard {
        visible: page.view.show_gestures
        FormCard.FormSectionText { text: tr("Choose what the S Pen button and each air gesture should do.") }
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

    FormCard.FormHeader { title: tr("Pointer mode"); visible: page.view.show_pointer }
    FormCard.FormCard {
        visible: page.view.show_pointer
        FormCard.FormSectionText {
            text: tr("Move the S Pen in the air like a Wii Remote. Its button acts as the primary mouse button and supports dragging. Automatic screen rotation is unavailable while this mode is active.")
        }
        SettingSlider {
            key: "pointer-sensitivity"
            text: tr("Sensitivity")
            description: tr("Controls how far the pointer moves.")
            from: 25; to: 500; stepSize: 5
        }
        SettingSlider {
            key: "pointer-smoothing"
            text: tr("Smoothing")
            description: tr("Reduces hand jitter at the cost of a little response time.")
            from: 0; to: 90; stepSize: 5
        }
        SettingSwitch {
            key: "pointer-acceleration"
            text: tr("Pointer acceleration")
            description: tr("Move farther when the S Pen is swung faster.")
        }
    }
}
