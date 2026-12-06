// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

// An integer GSettings key as a slider with its value
FormCard.AbstractFormDelegate {
    id: root
    required property string key
    property string description
    property real from: 0
    property real to: 100
    property real stepSize: 1
    property bool showValue: true
    property var format: function (v) { return Math.round(v) }

    background: null
    contentItem: ColumnLayout {
        spacing: 0
        QQC2.Label { text: root.text; Layout.fillWidth: true; wrapMode: Text.Wrap }
        QQC2.Label {
            visible: root.description !== ""
            text: root.description
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            opacity: 0.7
            font: Kirigami.Theme.smallFont
        }
        RowLayout {
            QQC2.Slider {
                id: slider
                Layout.fillWidth: true
                from: root.from; to: root.to; stepSize: root.stepSize
                value: companionSettings.getInt(root.key)
                onMoved: companionSettings.setInt(root.key, Math.round(value))
            }
            QQC2.Label { visible: root.showValue; text: root.format(slider.value) }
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
