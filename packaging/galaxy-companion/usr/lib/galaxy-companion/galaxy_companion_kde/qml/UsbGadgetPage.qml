// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import QtQuick.Dialogs
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

FormCard.FormCardPage {
    id: page
    title: catalogue.tr("USB Gadgets")

    function tr(t) { return catalogue.tr(t) }
    readonly property var gadget: usbGadget.state

    Connections {
        target: usbGadget
        function onMessage(text) { applicationWindow().message(tr("USB Gadgets"), text) }
    }

    FormCard.FormHeader { title: tr("Connection") }
    FormCard.FormCard {
        FormCard.FormTextDelegate {
            icon.name: "drive-removable-media-usb"
            text: "USB"
            description: page.gadget.link
        }
    }

    FormCard.FormHeader { title: tr("Profiles") }
    FormCard.FormCard {
        Flow {
            Layout.fillWidth: true
            Layout.margins: Kirigami.Units.largeSpacing
            spacing: Kirigami.Units.smallSpacing
            Repeater {
                model: page.gadget.profiles
                delegate: QQC2.Button {
                    required property string modelData
                    required property int index
                    text: modelData
                    onClicked: usbGadget.useProfile(index)
                }
            }
        }
    }

    FormCard.FormHeader { title: tr("Functions") }
    FormCard.FormCard {
        FormCard.FormSectionText { text: tr("The computer sees the device re-plugged on every change.") }
        Repeater {
            model: page.gadget.functions
            delegate: FormCard.FormSwitchDelegate {
                required property var modelData
                icon.name: modelData.icon
                text: modelData.label
                description: modelData.subtitle
                checked: modelData.enabled
                onToggled: usbGadget.toggle(modelData.name, checked)
            }
        }
    }

    FormCard.FormHeader { title: tr("Disk image") }
    FormCard.FormCard {
        FormCard.FormTextDelegate {
            text: page.gadget.storageTitle
            description: page.gadget.storageSubtitle
            trailing: QQC2.ToolButton {
                visible: page.gadget.shared
                icon.name: "media-eject"
                QQC2.ToolTip.text: tr("Eject")
                QQC2.ToolTip.visible: hovered
                onClicked: usbGadget.eject()
            }
        }
        FormCard.FormSwitchDelegate {
            id: cdrom
            text: tr("As CD-ROM")
            description: tr("Read-only optical drive (for ISOs)")
            checked: true
        }
        FormCard.FormButtonDelegate {
            text: tr("Choose…")
            onClicked: imageDialog.open()
        }
    }
    FileDialog {
        id: imageDialog
        title: tr("Disk image to share")
        nameFilters: [tr("Disk images") + " (*.iso *.img *.raw *.bin)"]
        onAccepted: usbGadget.share(selectedFile.toString(), cdrom.checked)
    }
}
