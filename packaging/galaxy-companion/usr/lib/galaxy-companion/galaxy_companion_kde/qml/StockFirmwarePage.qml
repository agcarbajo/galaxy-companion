// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import QtQuick.Dialogs
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

FormCard.FormCardPage {
    id: page
    title: catalogue.tr("Stock firmware")

    function tr(t) { return catalogue.tr(t) }

    // Samsung's stock firmware, for the files the port takes from it
    readonly property var stock: stockFirmware.state
        FormCard.FormCard {
        visible: page.stock.available
        FormCard.FormSectionText {
            text: tr("Some features of this device run Samsung's own software, taken from its stock firmware. Download it from Samsung, or pick the AP file of a firmware you downloaded yourself.")
        }
        FormCard.FormTextDelegate {
            text: tr("Stock firmware")
            description: page.stock.summary
            trailing: QQC2.ToolButton {
                visible: page.stock.stored && !page.stock.busy
                icon.name: "user-trash-symbolic"
                QQC2.ToolTip.text: tr("Remove the downloaded firmware")
                QQC2.ToolTip.visible: hovered
                onClicked: stockFirmware.remove()
            }
        }
        FormCard.AbstractFormDelegate {
            visible: page.stock.busy
            contentItem: QQC2.ProgressBar {
                from: 0; to: 1
                indeterminate: page.stock.fraction < 0
                value: Math.max(0, page.stock.fraction)
            }
        }
        FormCard.FormButtonDelegate {
            text: tr("Download from Samsung")
            enabled: !page.stock.busy
            onClicked: stockFirmware.download()
        }
        FormCard.FormButtonDelegate {
            text: tr("Use a downloaded file…")
            enabled: !page.stock.busy
            onClicked: firmwareDialog.open()
        }
        FormCard.FormButtonDelegate {
            visible: page.stock.stored
            text: tr("Refresh device files")
            description: tr("Take the device's files from the stored firmware again, e.g. after an update")
            enabled: !page.stock.busy
            onClicked: stockFirmware.refresh()
        }
    }
    FileDialog {
        id: firmwareDialog
        title: tr("Firmware file (AP_….tar.md5 or the firmware zip)")
        nameFilters: [tr("Samsung firmware") + " (*.tar.md5 *.tar *.zip)"]
        onAccepted: stockFirmware.useFile(selectedFile.toString())
    }
}
