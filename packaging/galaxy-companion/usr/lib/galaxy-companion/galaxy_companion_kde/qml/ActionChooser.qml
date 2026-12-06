// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

// The list of actions for a gesture or key (actions.actions_for), as the
// GNOME app's chooser: one that needs a target opens its own dialog next.
Kirigami.Dialog {
    id: dialog
    property string setting
    property var choices: []
    property string current
    signal targetNeeded(string action, string setting)

    function choose(setting, heading) {
        dialog.setting = setting
        dialog.title = catalogue.tr("Action for {title}").replace("{title}", heading)
        dialog.choices = catalogue.actionsFor(setting)
        dialog.current = companionSettings.getString(setting)
        open()
    }

    preferredWidth: Kirigami.Units.gridUnit * 22
    preferredHeight: Kirigami.Units.gridUnit * 28
    standardButtons: Kirigami.Dialog.NoButton

    ListView {
        implicitHeight: contentHeight
        clip: true
        model: dialog.choices
        delegate: QQC2.ItemDelegate {
            required property var modelData
            width: ListView.view.width
            icon.name: modelData.icon
            text: modelData.label
            highlighted: modelData.id === dialog.current
            onClicked: {
                dialog.close()
                if (modelData.id === "app" || modelData.id === "key" || modelData.id === "command")
                    dialog.targetNeeded(modelData.id, dialog.setting)
                else
                    companionSettings.setString(dialog.setting, modelData.id)
            }
        }
    }
}
