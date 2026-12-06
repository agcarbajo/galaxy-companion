// SPDX-License-Identifier: MIT
import QtQuick
import org.kde.kirigamiaddons.formcard as FormCard

// A boolean GSettings key as a switch
FormCard.FormSwitchDelegate {
    required property string key
    checked: companionSettings.getBool(key)
    onToggled: companionSettings.setBool(key, checked)

    Connections {
        target: companionSettings
        function onChanged(changedKey) {
            if (changedKey === key)
                checked = companionSettings.getBool(key)
        }
    }
}
