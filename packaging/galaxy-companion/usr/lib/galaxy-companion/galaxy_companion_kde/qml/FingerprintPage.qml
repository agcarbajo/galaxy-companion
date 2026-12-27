// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

// The shared system's fingerprints (FingerprintManager), not a separate store
FormCard.FormCardPage {
    id: page
    title: catalogue.tr("Fingerprint")

    function tr(t) { return catalogue.tr(t) }
    readonly property var st: fingerprint.state
    readonly property var op: st.operation
    readonly property bool hasOperation: op.title !== undefined

    Component.onCompleted: fingerprint.refresh()

    // Under-display readers enroll full screen, the way the stock UI does
    property var enrollSensor: ({})
    property bool enrollOpen: false
    function startEnroll(finger) {
        enrollSensor = fingerprint.sensor()
        enrollOpen = enrollSensor.available === true
        fingerprint.begin("enroll", finger)
    }
    Loader {
        Layout.preferredHeight: 0
        active: page.enrollOpen
        sourceComponent: EnrollWindow {
            op: page.op
            sensor: page.enrollSensor
            fraction: page.op.fraction || 0
            onCancelRequested: fingerprint.cancel()
            onCloseRequested: page.enrollOpen = false
            Component.onCompleted: show()
        }
    }

    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        FormCard.FormButtonDelegate {
            icon.name: "preferences-system-users-symbolic"
            text: tr("Users in System Settings")
            description: tr("Fingerprints can also be managed there.")
            onClicked: {
                if (!fingerprint.openSettings())
                    applicationWindow().message(tr("Fingerprint"),
                        tr("Finish or cancel the current operation before opening System Settings."))
            }
        }
    }

    FormCard.FormHeader { title: tr("Saved fingerprints"); visible: !(page.hasOperation && page.op.hide_lists) }
    FormCard.FormCard {
        visible: !(page.hasOperation && page.op.hide_lists)
        FormCard.FormSectionText { text: page.st.listingError || page.st.count }
        FormCard.FormTextDelegate {
            visible: page.st.loaded && page.st.prints.length === 0
            icon.name: "fingerprint-symbolic"
            text: tr("No fingerprints yet")
            description: tr("Add a finger to use fingerprint login in Ubuntu.")
        }
        Repeater {
            model: page.st.prints
            delegate: FormCard.AbstractFormDelegate {
                id: printRow
                required property var modelData
                readonly property bool matched: page.hasOperation && page.op.matched === modelData.finger
                background: Rectangle {
                    color: printRow.matched ? Qt.alpha(Kirigami.Theme.positiveTextColor, 0.14) : "transparent"
                }
                contentItem: RowLayout {
                    Kirigami.Icon {
                        source: "fingerprint-symbolic"
                        implicitWidth: Kirigami.Units.iconSizes.smallMedium
                        implicitHeight: implicitWidth
                    }
                    QQC2.Label { Layout.fillWidth: true; text: modelData.label }
                    Kirigami.Icon {
                        visible: printRow.matched
                        source: "checkmark-symbolic"
                        color: Kirigami.Theme.positiveTextColor
                        implicitWidth: Kirigami.Units.iconSizes.small
                        implicitHeight: implicitWidth
                    }
                    QQC2.ToolButton {
                        icon.name: "edit-delete-symbolic"
                        enabled: !page.st.running
                        QQC2.ToolTip.text: tr("Delete {finger}").replace("{finger}", modelData.label)
                        QQC2.ToolTip.visible: hovered
                        onClicked: {
                            deleteDialog.finger = modelData.finger
                            deleteDialog.title = tr("Delete {finger}?").replace("{finger}", modelData.label)
                            deleteDialog.open()
                        }
                    }
                }
            }
        }
        FormCard.FormButtonDelegate {
            icon.name: "list-add-symbolic"
            text: tr("Add fingerprint")
            enabled: page.st.canAdd
            onClicked: fingerDialog.open()
        }
        FormCard.FormButtonDelegate {
            icon.name: "media-playback-start-symbolic"
            text: tr("Test fingerprints")
            enabled: page.st.canTest
            onClicked: fingerprint.begin("scan", "")
        }
    }

    FormCard.FormHeader { title: tr("Reader") }
    FormCard.FormCard {
        FormCard.AbstractFormDelegate {
            background: null
            contentItem: ColumnLayout {
                spacing: Kirigami.Units.largeSpacing
                Kirigami.Icon {
                    Layout.alignment: Qt.AlignHCenter
                    implicitWidth: Kirigami.Units.iconSizes.large
                    implicitHeight: implicitWidth
                    source: !page.hasOperation ? "fingerprint-symbolic"
                          : page.op.icon === "ok" ? "checkmark-symbolic"
                          : page.op.icon === "warning" ? "dialog-warning-symbolic" : "fingerprint-symbolic"
                }
                Kirigami.Heading {
                    Layout.alignment: Qt.AlignHCenter
                    level: 3
                    text: page.hasOperation ? page.op.title : tr("Ready")
                    color: !page.hasOperation ? Kirigami.Theme.textColor
                         : page.op.tone === "success" ? Kirigami.Theme.positiveTextColor
                         : page.op.tone === "error" ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
                }
                QQC2.Label {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    visible: text !== ""
                    text: page.hasOperation ? page.op.text : tr("Add a fingerprint or start a test.")
                    color: !page.hasOperation ? Kirigami.Theme.textColor
                         : page.op.feedback_tone === "success" ? Kirigami.Theme.positiveTextColor
                         : page.op.feedback_tone === "error" ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
                }
                QQC2.ProgressBar {
                    Layout.fillWidth: true
                    visible: page.hasOperation && page.op.enrolling
                    from: 0; to: 1
                    value: page.hasOperation ? page.op.fraction : 0
                }
                QQC2.Label {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    visible: page.hasOperation && page.op.enrolling
                    text: page.hasOperation ? page.op.samples : ""
                    opacity: 0.7
                }
                QQC2.Button {
                    Layout.alignment: Qt.AlignHCenter
                    visible: page.st.running
                    enabled: !page.hasOperation || page.op.cancel_sensitive
                    text: tr("Cancel")
                    onClicked: fingerprint.cancel()
                }
            }
        }
    }

    FormCard.FormHeader { title: tr("Diagnostics") }
    FormCard.FormCard {
        FormCard.FormSectionText { text: tr("Results are saved even when an operation is cancelled.") }
        FormCard.AbstractFormDelegate {
            visible: page.st.log !== ""
            background: null
            contentItem: QQC2.TextArea {
                readOnly: true
                wrapMode: Text.WrapAnywhere
                font.family: "monospace"
                text: page.st.log
            }
        }
    }

    Kirigami.Dialog {
        id: fingerDialog
        title: tr("Add fingerprint")
        preferredWidth: Kirigami.Units.gridUnit * 20
        standardButtons: Kirigami.Dialog.Cancel
        ColumnLayout {
            Repeater {
                model: page.st.free
                delegate: QQC2.ItemDelegate {
                    required property var modelData
                    Layout.fillWidth: true
                    text: modelData.label
                    icon.name: "go-next-symbolic"
                    onClicked: {
                        fingerDialog.close()
                        page.startEnroll(modelData.finger)
                    }
                }
            }
        }
    }

    Kirigami.PromptDialog {
        id: deleteDialog
        property string finger
        subtitle: fingerprint.deleteQuestion()
        standardButtons: Kirigami.Dialog.Cancel
        customFooterActions: [
            Kirigami.Action {
                text: tr("Delete")
                icon.name: "edit-delete-symbolic"
                onTriggered: { fingerprint.begin("delete", deleteDialog.finger); deleteDialog.close() }
            }
        ]
    }
}
