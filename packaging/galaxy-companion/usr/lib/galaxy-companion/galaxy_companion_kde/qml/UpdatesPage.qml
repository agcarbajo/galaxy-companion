// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import QtQuick.Dialogs as Dialogs
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

// System updates: update_flow decides every state and step, as for GNOME.
FormCard.FormCardPage {
    id: page
    title: catalogue.tr("Updates")

    function tr(t) { return catalogue.tr(t) }
    readonly property var st: systemUpdate.state
    readonly property var icons: ({ "update": "update-none-symbolic", "ok": "checkmark-symbolic",
                                    "warning": "dialog-warning-symbolic", "offline": "network-offline-symbolic",
                                    "info": "dialog-information-symbolic" })

    Component.onCompleted: systemUpdate.shown()

    Connections {
        target: systemUpdate
        function onConfirmRequested(args, label) {
            var q = systemUpdate.confirmQuestion(args, label)
            confirmDialog.args = args
            confirmDialog.title = q[0]
            confirmDialog.subtitle = q[1]
            confirmDialog.acceptText = q[2]
            confirmDialog.open()
        }
        function onMessage(title, body) { applicationWindow().message(title, body) }
    }

    // -- the card ------------------------------------------------------------
    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        FormCard.AbstractFormDelegate {
            background: null
            contentItem: ColumnLayout {
                spacing: Kirigami.Units.largeSpacing
                Item {
                    Layout.alignment: Qt.AlignHCenter
                    implicitWidth: Kirigami.Units.iconSizes.huge
                    implicitHeight: implicitWidth
                    Kirigami.Icon {
                        anchors.fill: parent
                        visible: !page.st.spinning
                        source: page.icons[page.st.icon] || page.icons.update
                        color: Kirigami.Theme.highlightColor
                    }
                    QQC2.BusyIndicator { anchors.fill: parent; visible: page.st.spinning; running: visible }
                }
                Kirigami.Heading {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    text: page.st.title
                }
                QQC2.Label {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    visible: text !== ""
                    text: page.st.description
                    opacity: 0.7
                }
                QQC2.Label {
                    Layout.alignment: Qt.AlignHCenter
                    visible: text !== ""
                    text: page.st.release
                    font.bold: true
                    color: Kirigami.Theme.highlightColor
                }
                ColumnLayout {
                    Layout.alignment: Qt.AlignHCenter
                    QQC2.Button {
                        Layout.fillWidth: true
                        visible: page.st.install_visible
                        enabled: page.st.install_sensitive
                        highlighted: true
                        text: tr("Download update")
                        onClicked: systemUpdate.installLatest()
                    }
                    QQC2.Button {
                        id: checkButton
                        Layout.fillWidth: true
                        visible: page.st.check_visible
                        enabled: page.st.check_sensitive
                        text: tr("Check for updates")
                        // Hold it for three seconds, or Shift-click it, to reinstall
                        // the current build: a repair path nobody stumbles on.
                        property bool held: false
                        Timer {
                            id: holdTimer
                            interval: 3000
                            onTriggered: { checkButton.held = true; systemUpdate.requestRepair() }
                        }
                        onPressed: { held = false; holdTimer.start() }
                        onReleased: holdTimer.stop()
                        onCanceled: holdTimer.stop()
                        onClicked: {
                            if (held)
                                return
                            if (Qt.application.keyboardModifiers & Qt.ShiftModifier)
                                systemUpdate.requestRepair()
                            else
                                systemUpdate.check()
                        }
                    }
                    QQC2.Button {
                        Layout.fillWidth: true
                        visible: page.st.restart_visible
                        enabled: page.st.restart_sensitive
                        highlighted: true
                        text: tr("Restart and install")
                        onClicked: {
                            var q = systemUpdate.restartQuestion()
                            restartDialog.title = q[0]
                            restartDialog.subtitle = q[1]
                            restartDialog.acceptText = q[2]
                            restartDialog.open()
                        }
                    }
                    QQC2.Button {
                        Layout.fillWidth: true
                        visible: page.st.cancel_visible
                        enabled: page.st.cancel_sensitive
                        text: tr("Cancel prepared update")
                        onClicked: systemUpdate.cancelPrepared()
                    }
                }
            }
        }
        FormCard.FormTextDelegate {
            visible: page.st.notes !== ""
            text: tr("What's new")
        }
        FormCard.AbstractFormDelegate {
            visible: page.st.notes !== ""
            background: null
            contentItem: QQC2.Label {
                textFormat: Text.MarkdownText
                wrapMode: Text.Wrap
                text: page.st.notes
                onLinkActivated: (link) => Qt.openUrlExternally(link)
            }
        }
    }

    // -- progress --------------------------------------------------------------
    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        visible: page.st.progress_visible
        FormCard.AbstractFormDelegate {
            background: null
            contentItem: ColumnLayout {
                spacing: Kirigami.Units.largeSpacing
                QQC2.Label { Layout.fillWidth: true; text: page.st.phase; font.bold: true; wrapMode: Text.Wrap }
                RowLayout {
                    QQC2.ProgressBar {
                        Layout.fillWidth: true
                        from: 0; to: 1
                        indeterminate: page.st.indeterminate && page.st.busy
                        value: page.st.fraction
                    }
                    QQC2.Label { text: page.st.progress_text }
                }
                QQC2.Label {
                    Layout.fillWidth: true
                    text: page.st.transfer
                    wrapMode: Text.Wrap
                    opacity: 0.7
                    font: Kirigami.Theme.smallFont
                }
                RowLayout {
                    Layout.fillWidth: true
                    Repeater {
                        model: systemUpdate.steps
                        delegate: ColumnLayout {
                            required property var modelData
                            required property int index
                            Layout.fillWidth: true
                            Kirigami.Icon {
                                Layout.alignment: Qt.AlignHCenter
                                implicitWidth: Kirigami.Units.iconSizes.small
                                implicitHeight: implicitWidth
                                source: index < page.st.step ? "checkmark-symbolic"
                                      : index === page.st.step ? "media-playback-start-symbolic" : "draw-circle-symbolic"
                                color: index < page.st.step ? Kirigami.Theme.positiveTextColor
                                     : index === page.st.step ? Kirigami.Theme.highlightColor : Kirigami.Theme.disabledTextColor
                            }
                            QQC2.Label {
                                Layout.alignment: Qt.AlignHCenter
                                text: modelData
                                font: Kirigami.Theme.smallFont
                                opacity: index <= page.st.step ? 1 : 0.6
                            }
                        }
                    }
                }
            }
        }
    }

    // -- this installation -------------------------------------------------------
    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        SettingSwitch {
            key: "weekly-update-checks"
            text: tr("Check for updates weekly")
            description: tr("Notify me when a new build is available.")
            onToggled: systemUpdate.weeklyChanged(checked)
        }
        FormCard.FormTextDelegate {
            icon.name: "computer-symbolic"
            text: tr("Installed build")
            description: page.st.installed_tag || tr("Version not recorded by this build")
        }
        FormCard.AbstractFormDelegate {
            background: null
            contentItem: QQC2.Label {
                textFormat: page.st.installed_notes_markdown ? Text.MarkdownText : Text.PlainText
                wrapMode: Text.Wrap
                text: page.st.installed_notes
                opacity: page.st.installed_notes_markdown ? 1 : 0.7
                onLinkActivated: (link) => Qt.openUrlExternally(link)
            }
        }
    }

    FormCard.FormHeader { title: tr("Other installation options") }
    FormCard.FormCard {
        FormCard.FormButtonDelegate {
            icon.name: "package-x-generic-symbolic"
            text: tr("Install from a ZIP")
            description: tr("Choose a build saved on your tablet.")
            enabled: page.st.local_sensitive
            onClicked: zipDialog.open()
        }
        FormCard.FormButtonDelegate {
            visible: page.st.previous_available
            enabled: page.st.previous_sensitive
            icon.name: "edit-delete-symbolic"
            text: tr("Remove previous installation")
            description: page.st.previous_subtitle
            onClicked: {
                var q = systemUpdate.previousQuestion()
                previousDialog.title = q[0]
                previousDialog.subtitle = q[1]
                previousDialog.open()
            }
        }
    }

    FormCard.FormHeader { title: tr("Technical details"); visible: page.st.details_visible }
    FormCard.FormCard {
        visible: page.st.details_visible
        FormCard.AbstractFormDelegate {
            background: null
            contentItem: QQC2.TextArea {
                readOnly: true
                wrapMode: Text.WrapAnywhere
                font.family: "monospace"
                text: page.st.log
            }
        }
    }

    // -- questions -----------------------------------------------------------------
    component Question: Kirigami.PromptDialog {
        id: question
        property string acceptText
        signal confirmed()
        standardButtons: Kirigami.Dialog.Cancel
        customFooterActions: [
            Kirigami.Action {
                text: question.acceptText
                onTriggered: { question.close(); question.confirmed() }
            }
        ]
    }
    Question {
        id: confirmDialog
        property var args: []
        onConfirmed: systemUpdate.start(args)
    }
    Question {
        id: restartDialog
        onConfirmed: systemUpdate.restart()
    }
    Question {
        id: previousDialog
        acceptText: page.tr("Remove previous installation")
        onConfirmed: systemUpdate.removePrevious()
    }
    Dialogs.FileDialog {
        id: zipDialog
        title: page.tr("Choose a build ZIP…")
        nameFilters: ["ZIP (*.zip)"]
        onAccepted: systemUpdate.verifyLocal(selectedFile.toString())
    }
}
