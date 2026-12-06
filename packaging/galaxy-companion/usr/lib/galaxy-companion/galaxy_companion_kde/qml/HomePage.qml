// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard
import "pen.js" as Pen

FormCard.FormCardPage {
    title: catalogue.tr("Home")

    // Samsung's picture of this device when there is one, else a generic icon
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
        text: catalogue.model
        opacity: 0.7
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
            description: Pen.describe(hardware, function (t) { return catalogue.tr(t) })
            icon.name: "galaxy-companion-spen-symbolic"
        }
        FormCard.FormTextDelegate {
            visible: hardware.available && catalogue.has("keyboard-cover")
            text: catalogue.tr("Keyboard cover")
            description: hardware.keyboardPresent ? hardware.keyboardName : catalogue.tr("Not attached")
            icon.name: "input-keyboard-symbolic"
        }
    }
}
