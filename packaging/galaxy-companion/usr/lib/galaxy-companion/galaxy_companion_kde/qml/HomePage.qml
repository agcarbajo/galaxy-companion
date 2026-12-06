// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

FormCard.FormCardPage {
    id: page
    title: catalogue.tr("Home")

    property var pen: catalogue.penView()
    Connections {
        target: catalogue
        function onViewsChanged() { page.pen = catalogue.penView() }
    }

    // Samsung's picture of this device when there is one, else the icon
    Image {
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: Kirigami.Units.largeSpacing * 2
        visible: catalogue.deviceImage !== ""
        source: catalogue.deviceImage
        sourceSize.width: Kirigami.Units.gridUnit * 11
        fillMode: Image.PreserveAspectFit
    }
    Kirigami.Icon {
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: Kirigami.Units.largeSpacing * 2
        visible: catalogue.deviceImage === ""
        implicitWidth: Kirigami.Units.iconSizes.enormous
        implicitHeight: implicitWidth
        source: "galaxy-companion-" + catalogue.formFactor
    }
    Kirigami.Heading {
        Layout.alignment: Qt.AlignHCenter
        text: catalogue.deviceName
    }
    QQC2.Label {
        Layout.alignment: Qt.AlignHCenter
        visible: catalogue.model !== ""
        text: catalogue.model
        opacity: 0.7
    }

    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        Repeater {
            model: catalogue.systemRows
            delegate: FormCard.FormTextDelegate {
                required property var modelData
                text: modelData[0]
                description: modelData[1]
            }
        }
    }

    FormCard.FormHeader { title: catalogue.tr("Status") }
    FormCard.FormCard {
        FormCard.FormTextDelegate {
            visible: !hardware.available
            text: catalogue.tr("Hardware service not running")
            description: "galaxy-companion-hardware.service"
            icon.name: "dialog-warning-symbolic"
        }
        FormCard.FormTextDelegate {
            visible: hardware.available && catalogue.has("spen")
            text: "S Pen"
            description: page.pen.status
            icon.name: "galaxy-companion-spen-symbolic"
        }
        FormCard.FormTextDelegate {
            visible: hardware.available && catalogue.has("keyboard-cover")
            text: catalogue.tr("Cover keyboard")
            description: hardware.keyboardPresent ? hardware.keyboardName : catalogue.tr("Disconnected")
            icon.name: "input-keyboard-symbolic"
        }
    }

    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        FormCard.AbstractFormDelegate {
            background: null
            contentItem: RowLayout {
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    QQC2.Label { text: "Galaxy Companion" }
                    QQC2.Label {
                        Layout.fillWidth: true
                        text: appUpdate.state.subtitle
                        wrapMode: Text.Wrap
                        opacity: 0.7
                        font: Kirigami.Theme.smallFont
                    }
                }
                QQC2.BusyIndicator { visible: appUpdate.state.busy; running: visible }
                QQC2.Button {
                    visible: !appUpdate.state.busy
                    text: appUpdate.state.label
                    highlighted: appUpdate.state.suggested
                    onClicked: appUpdate.activate()
                }
            }
        }
        // With system updates, their page holds the weekly switch for both
        SettingSwitch {
            visible: !catalogue.systemUpdates
            key: "weekly-update-checks"
            text: catalogue.tr("Check for updates weekly")
            description: catalogue.tr("Notify me when a new version of Galaxy Companion is available.")
            onToggled: appUpdate.weeklyChanged(checked)
        }
    }

    QQC2.Label {
        Layout.fillWidth: true
        Layout.margins: Kirigami.Units.largeSpacing
        visible: catalogue.emptyNote !== ""
        text: catalogue.emptyNote
        wrapMode: Text.Wrap
        opacity: 0.7
    }
}
