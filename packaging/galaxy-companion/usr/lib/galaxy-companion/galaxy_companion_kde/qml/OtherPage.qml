// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

FormCard.FormCardPage {
    id: page
    title: catalogue.tr("Other")

    function tr(t) { return catalogue.tr(t) }

    FormCard.FormHeader { title: tr("Bixby button"); visible: catalogue.has("bixby-key") }
    FormCard.FormCard {
        visible: catalogue.has("bixby-key")
        FormCard.FormSectionText { text: tr("Choose what the side button below the volume keys does.") }
        Repeater {
            model: catalogue.bixbyRows
            delegate: ActionDelegate {
                required property var modelData
                key: modelData.key
                text: modelData.title
                description: modelData.subtitle
            }
        }
    }

    // The charge limit, where the device's profile confirms it works
    readonly property var charge: chargeLimit.state
    readonly property bool hasLimit: charge.available
    FormCard.FormHeader { title: tr("Battery"); visible: page.hasLimit }
    FormCard.FormCard {
        visible: page.hasLimit
        FormCard.FormSectionText {
            text: tr("Keeping the battery below a full charge makes it last longer, which helps a device that stays plugged in most of the time.")
        }
        FormCard.FormSwitchDelegate {
            text: tr("Limit charging")
            description: tr("Stop charging before the battery is full")
            checked: page.charge.enabled
            onToggled: chargeLimit.request(checked, page.charge.limit)
        }
        FormCard.FormComboBoxDelegate {
            visible: page.charge.enabled
            text: tr("Charge up to")
            description: page.charge.subtitle
            model: page.charge.levels.map(function (level) { return level + " %" })
            currentIndex: page.charge.levels.indexOf(page.charge.limit)
            onActivated: chargeLimit.request(true, page.charge.levels[currentIndex])
        }
    }

    // What the device does while it sleeps, where the port offers a choice
    readonly property var sleep: sleepOptions.state
    FormCard.FormHeader { title: tr("Sleep"); visible: page.sleep.available }
    FormCard.FormCard {
        visible: page.sleep.available
        FormCard.FormSwitchDelegate {
            text: tr("Lock the screen when sleeping")
            description: tr("Off, the device goes to sleep a few seconds sooner")
            checked: page.sleep.lock
            onToggled: sleepOptions.setLock(checked)
        }
        FormCard.FormSwitchDelegate {
            visible: page.sleep.wifi
            text: tr("Stay connected to Wi-Fi while sleeping")
            description: page.sleep.error || tr("Messages arrive while the screen is off, but the battery lasts about a third as long")
            checked: page.sleep.stayConnected
            onToggled: sleepOptions.setStayConnected(checked)
        }
    }
}
