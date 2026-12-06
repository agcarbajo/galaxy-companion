// SPDX-License-Identifier: MIT
import QtQuick
import org.kde.kirigamiaddons.formcard as FormCard

// The GNOME app's on-screen keyboard vibration lives in a GNOME Shell
// extension, so Plasma gets the notification vibration and the test.
FormCard.FormCardPage {
    id: page
    title: catalogue.tr("Haptics")

    property string testSubtitle: catalogue.hapticsTestSubtitle()
    Connections {
        target: catalogue
        function onViewsChanged() { page.testSubtitle = catalogue.hapticsTestSubtitle() }
    }

    FormCard.FormHeader { title: catalogue.tr("Notifications") }
    FormCard.FormCard {
        FormCard.FormTextDelegate {
            visible: !hardware.hapticsAvailable
            text: catalogue.tr("No vibration motor found")
            icon.name: "dialog-warning-symbolic"
        }
        SettingSwitch {
            key: "notification-haptics-enabled"
            icon.name: "preferences-desktop-notification-symbolic"
            text: catalogue.tr("Vibrate for notifications")
            description: catalogue.tr("Feel a vibration when a new notification arrives.")
        }
        FormCard.FormButtonDelegate {
            text: catalogue.tr("Test vibration")
            description: hardware.hapticsAvailable ? "" : page.testSubtitle
            icon.name: "media-playback-start-symbolic"
            enabled: hardware.hapticsAvailable
            onClicked: catalogue.testVibration()
        }
    }
}
