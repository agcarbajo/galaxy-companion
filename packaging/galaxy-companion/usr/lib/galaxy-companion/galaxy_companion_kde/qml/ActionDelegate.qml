// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

// One gesture: which action it runs, plus the target for "app", "key" and
// "command" (stored in action-targets, as the GNOME app does)
FormCard.AbstractFormDelegate {
    id: root
    required property string key
    property string description
    readonly property var choices: catalogue.penActions
    property string current: companionSettings.getString(key)
    property string target: companionSettings.target(key)
    // By id: each read of catalogue.penActions gives new objects, so
    // indexOf(choice) never found the stored action and the list always
    // showed the first one
    readonly property int choiceIndex: {
        for (var i = 0; i < choices.length; i++)
            if (choices[i].id === current)
                return i
        return 0
    }
    readonly property var choice: choices[choiceIndex]

    background: null
    contentItem: ColumnLayout {
        RowLayout {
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
            QQC2.ComboBox {
                id: combo
                model: root.choices
                textRole: "label"
                currentIndex: root.choiceIndex
                onActivated: companionSettings.setString(root.key, root.choices[currentIndex].id)
            }
            QQC2.Button {
                icon.name: "media-playback-start-symbolic"
                display: QQC2.AbstractButton.IconOnly
                text: catalogue.tr("Try it")
                enabled: root.current !== "nothing"
                onClicked: hardware.triggerMapping(root.key)
                QQC2.ToolTip.visible: hovered
                QQC2.ToolTip.text: text
            }
        }
        // "app": a desktop file id
        QQC2.ComboBox {
            Layout.fillWidth: true
            visible: root.current === "app"
            model: catalogue.applications
            textRole: "name"
            currentIndex: {
                for (var i = 0; i < catalogue.applications.length; i++)
                    if (catalogue.applications[i].id === root.target)
                        return i
                return -1
            }
            displayText: currentIndex < 0 ? catalogue.tr("Choose an application") : currentText
            onActivated: companionSettings.setTarget(root.key, catalogue.applications[currentIndex].id)
        }
        // "key": evdev codes joined by "+"; Wayland scan codes are evdev + 8
        RowLayout {
            visible: root.current === "key"
            QQC2.Button {
                id: record
                checkable: true
                icon.name: "media-record-symbolic"
                text: checked ? catalogue.tr("Press the keys…") : catalogue.tr("Record keys")
                property var codes: []
                Keys.onPressed: (event) => {
                    if (!checked)
                        return
                    var code = event.nativeScanCode - 8
                    if (code > 0 && codes.indexOf(code) < 0)
                        codes = codes.concat([code])
                    event.accepted = true
                }
                Keys.onReleased: (event) => {
                    if (!checked || codes.length === 0)
                        return
                    companionSettings.setTarget(root.key, codes.join("+"))
                    codes = []
                    checked = false
                    event.accepted = true
                }
                onToggled: { codes = []; if (checked) forceActiveFocus() }
            }
            QQC2.Label {
                text: root.target || catalogue.tr("None")
                opacity: 0.7
            }
        }
        // "command": a shell command line
        QQC2.TextField {
            Layout.fillWidth: true
            visible: root.current === "command"
            placeholderText: catalogue.tr("Command")
            text: root.target
            onEditingFinished: companionSettings.setTarget(root.key, text)
        }
    }

    Connections {
        target: companionSettings
        function onChanged(changedKey) {
            if (changedKey === root.key)
                root.current = companionSettings.getString(root.key)
            else if (changedKey === "action-targets")
                root.target = companionSettings.target(root.key)
        }
    }
}
