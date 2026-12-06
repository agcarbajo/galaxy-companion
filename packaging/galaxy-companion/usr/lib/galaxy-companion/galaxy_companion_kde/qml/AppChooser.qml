// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

// Pick an installed application, with a search field.
Kirigami.Dialog {
    id: dialog
    property string current
    property var chosen: function (appId) {}

    function choose(current, chosen) {
        dialog.current = current
        dialog.chosen = chosen
        search.text = ""
        open()
        search.forceActiveFocus()
    }

    title: catalogue.tr("Choose an application")
    preferredWidth: Kirigami.Units.gridUnit * 26
    preferredHeight: Kirigami.Units.gridUnit * 32
    standardButtons: Kirigami.Dialog.NoButton

    ColumnLayout {
        spacing: Kirigami.Units.smallSpacing
        Kirigami.SearchField {
            id: search
            Layout.fillWidth: true
            placeholderText: catalogue.tr("Search applications")
        }
        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: Kirigami.Units.gridUnit * 24
            clip: true
            model: catalogue.applications.filter(function (app) {
                var query = search.text.trim().toLowerCase()
                return !query || (app.name + " " + app.id).toLowerCase().indexOf(query) >= 0
            })
            delegate: QQC2.ItemDelegate {
                required property var modelData
                width: ListView.view.width
                icon.name: modelData.icon
                icon.source: modelData.icon.indexOf("file:") === 0 ? modelData.icon : ""
                text: modelData.name
                highlighted: modelData.id === dialog.current
                onClicked: {
                    dialog.close()
                    dialog.chosen(modelData.id)
                }
            }
        }
    }
}
