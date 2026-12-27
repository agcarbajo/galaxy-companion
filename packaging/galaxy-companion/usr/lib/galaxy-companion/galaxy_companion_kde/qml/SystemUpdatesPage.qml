// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import QtQuick.Dialogs
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

FormCard.FormCardPage {
    id: page
    title: catalogue.tr("System updates")

    function tr(t) { return catalogue.tr(t) }

    // System updates through pacman (ports that ship as an Arch Linux repo)
    readonly property var pacman: pacmanUpdate.state
        FormCard.FormCard {
        visible: page.pacman.available
        FormCard.FormSectionText {
            text: tr("The system, the kernel and the device's packages update together through pacman.")
        }
        FormCard.FormTextDelegate { text: tr("Updates"); description: page.pacman.summary }
        FormCard.AbstractFormDelegate {
            visible: page.pacman.busy
            contentItem: QQC2.ProgressBar { indeterminate: true }
        }
        FormCard.FormButtonDelegate {
            text: tr("Check for updates")
            enabled: !page.pacman.busy
            onClicked: pacmanUpdate.check()
        }
        FormCard.FormButtonDelegate {
            text: tr("Update now")
            enabled: !page.pacman.busy && page.pacman.pending > 0
            onClicked: pacmanUpdate.install()
        }
    }
}
