// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigamiaddons.formcard as FormCard

// An integer GSettings key as a slider with its value
FormCard.AbstractFormDelegate {
    id: root
    required property string key
    property real from: 0
    property real to: 100
    property real stepSize: 1

    background: null
    contentItem: ColumnLayout {
        QQC2.Label { text: root.text }
        RowLayout {
            QQC2.Slider {
                id: slider
                Layout.fillWidth: true
                from: root.from; to: root.to; stepSize: root.stepSize
                value: companionSettings.getInt(root.key)
                onMoved: companionSettings.setInt(root.key, Math.round(value))
            }
            QQC2.Label { text: Math.round(slider.value) }
        }
    }

    Connections {
        target: companionSettings
        function onChanged(changedKey) {
            if (changedKey === root.key)
                slider.value = companionSettings.getInt(root.key)
        }
    }
}
