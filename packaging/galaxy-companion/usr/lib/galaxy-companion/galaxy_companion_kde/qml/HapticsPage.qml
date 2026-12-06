// SPDX-License-Identifier: MIT
import QtQuick
import org.kde.kirigamiaddons.formcard as FormCard

FormCard.FormCardPage {
    title: catalogue.tr("Haptics")

    FormCard.FormHeader { title: catalogue.tr("Vibration") }
    FormCard.FormCard {
        FormCard.FormTextDelegate {
            visible: !hardware.hapticsAvailable
            text: catalogue.tr("No vibration motor found")
            icon.name: "dialog-warning-symbolic"
        }
        SettingSwitch {
            key: "keyboard-haptics-enabled"
            text: catalogue.tr("On-screen keyboard")
            description: catalogue.tr("Vibrate on each key press")
        }
        FormCard.FormComboBoxDelegate {
            text: catalogue.tr("Strength")
            model: [catalogue.tr("Light"), catalogue.tr("Medium"), catalogue.tr("Strong")]
            currentIndex: Math.max(0, companionSettings.getInt("keyboard-haptics-strength") - 1)
            onActivated: companionSettings.setInt("keyboard-haptics-strength", currentIndex + 1)
        }
        SettingSwitch {
            key: "notification-haptics-enabled"
            text: catalogue.tr("Notifications")
            description: catalogue.tr("Vibrate when a notification arrives")
        }
        FormCard.FormButtonDelegate {
            text: catalogue.tr("Test vibration")
            icon.name: "media-playback-start-symbolic"
            enabled: hardware.hapticsAvailable
            onClicked: hardware.vibrate(66, 65535)
        }
    }
}
