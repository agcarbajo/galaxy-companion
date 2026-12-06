// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

// Pick one key or shortcut on screen, or press it on a physical keyboard
// (the shared keys module: same layout and chord format as the GNOME app).
Kirigami.Dialog {
    id: dialog
    property var modifiers: []
    property int key: 0
    property var chosen: function (chord) {}
    readonly property string chord: catalogue.joinChord(modifiers, key)

    function choose(current, chosen) {
        var parts = catalogue.splitChord(current)
        dialog.modifiers = parts.modifiers
        dialog.key = parts.key
        dialog.chosen = chosen
        open()
        capture.forceActiveFocus()
    }

    function toggleModifier(code) {
        var copy = modifiers.slice()
        var at = copy.indexOf(code)
        if (at >= 0)
            copy.splice(at, 1)
        else
            copy.push(code)
        modifiers = copy
    }

    title: catalogue.tr("Simulate a key")
    preferredWidth: Kirigami.Units.gridUnit * 46
    standardButtons: Kirigami.Dialog.NoButton
    customFooterActions: [
        Kirigami.Action {
            text: catalogue.tr("Save")
            icon.name: "document-save-symbolic"
            enabled: dialog.chord !== ""
            onTriggered: {
                dialog.chosen(dialog.chord)
                dialog.close()
            }
        }
    ]

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        // Physical keys: Qt reports XKB codes, evdev + 8
        FocusScope {
            id: capture
            Layout.fillWidth: true
            implicitHeight: hint.implicitHeight
            focus: true
            Keys.onPressed: (event) => {
                var code = catalogue.evdevCode(event.nativeScanCode)
                if (code <= 0)
                    return
                if (catalogue.isModifier(code))
                    dialog.toggleModifier(code)
                else
                    dialog.key = code
                event.accepted = true
            }
            ColumnLayout {
                id: hint
                width: parent.width
                spacing: 0
                QQC2.Label {
                    Layout.fillWidth: true
                    text: catalogue.tr("Choose a key on screen or press it on a physical keyboard")
                    wrapMode: Text.Wrap
                }
                QQC2.Label {
                    Layout.fillWidth: true
                    text: catalogue.tr("Toggle modifiers, choose a key if needed, then save the combination.")
                    wrapMode: Text.Wrap
                    opacity: 0.7
                    font: Kirigami.Theme.smallFont
                }
            }
        }
        QQC2.ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(contentHeight + Kirigami.Units.largeSpacing, Kirigami.Units.gridUnit * 18)
            ColumnLayout {
                spacing: Kirigami.Units.smallSpacing
                Repeater {
                    model: catalogue.keyboardLayout
                    delegate: RowLayout {
                        required property var modelData
                        Layout.alignment: Qt.AlignHCenter
                        spacing: Kirigami.Units.smallSpacing
                        Repeater {
                            model: modelData
                            delegate: QQC2.Button {
                                required property var modelData
                                text: modelData.label
                                checkable: true
                                focusPolicy: Qt.NoFocus
                                implicitWidth: modelData.code === 57 ? Kirigami.Units.gridUnit * 10
                                             : Math.max(Kirigami.Units.gridUnit * 2.4, implicitContentWidth + Kirigami.Units.largeSpacing * 2)
                                Layout.minimumWidth: implicitWidth
                                checked: modelData.modifier ? dialog.modifiers.indexOf(modelData.code) >= 0
                                                            : dialog.key === modelData.code
                                onClicked: {
                                    if (modelData.modifier)
                                        dialog.toggleModifier(modelData.code)
                                    else
                                        dialog.key = modelData.code
                                    capture.forceActiveFocus()
                                }
                            }
                        }
                    }
                }
            }
        }
        Kirigami.Heading {
            Layout.fillWidth: true
            level: 3
            color: Kirigami.Theme.highlightColor
            text: catalogue.chordLabel(dialog.chord)
            wrapMode: Text.Wrap
        }
    }
}
