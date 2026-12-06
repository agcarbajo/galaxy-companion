// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

// One S Pen gesture, cover key or Bixby press: what it does, as the GNOME
// app's action button shows it, and a button that opens the choosers.
FormCard.AbstractFormDelegate {
    id: root
    required property string key
    property string description
    property var shown: catalogue.actionDisplay(key)
    readonly property string current: companionSettings.getString(key)

    background: null
    contentItem: RowLayout {
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            QQC2.Label { text: root.text; Layout.fillWidth: true; wrapMode: Text.Wrap }
            QQC2.Label {
                text: root.description
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                opacity: 0.7
                font: Kirigami.Theme.smallFont
            }
        }
        QQC2.Button {
            Layout.maximumWidth: Kirigami.Units.gridUnit * 14
            icon.name: root.shown.icon
            text: root.shown.label
            QQC2.ToolTip.text: catalogue.tr("Choose action")
            QQC2.ToolTip.visible: hovered
            onClicked: applicationWindow().chooseAction(root.key, root.text)
        }
    }

    Connections {
        target: companionSettings
        function onChanged(changedKey) {
            if (changedKey === root.key || changedKey === "action-targets")
                root.shown = catalogue.actionDisplay(root.key)
        }
    }
}
