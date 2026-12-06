// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

// The GNOME app's About window, as a page: the same text, credits, links
// and troubleshooting (page_models), drawn with Kirigami.
FormCard.FormCardPage {
    id: page
    title: catalogue.tr("About")

    function tr(t) { return catalogue.tr(t) }
    readonly property var info: catalogue.about()

    Kirigami.Icon {
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: Kirigami.Units.largeSpacing * 2
        implicitWidth: Kirigami.Units.iconSizes.enormous
        implicitHeight: implicitWidth
        source: "io.github.agcarbajo.GalaxyCompanion"
    }
    Kirigami.Heading { Layout.alignment: Qt.AlignHCenter; text: "Galaxy Companion" }
    QQC2.Label { Layout.alignment: Qt.AlignHCenter; text: catalogue.version; opacity: 0.7 }
    QQC2.Label {
        Layout.alignment: Qt.AlignHCenter
        text: tr("Galaxy Companion contributors")
        opacity: 0.7
    }

    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        FormCard.FormSectionText { text: page.info.comments }
        Repeater {
            model: page.info.summary
            delegate: FormCard.FormTextDelegate {
                required property var modelData
                text: modelData[0]
                description: modelData[1]
            }
        }
    }

    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        FormCard.FormButtonDelegate {
            icon.name: "internet-services-symbolic"
            text: tr("Website")
            description: page.info.website
            onClicked: Qt.openUrlExternally(page.info.website)
        }
        FormCard.FormButtonDelegate {
            icon.name: "tools-report-bug-symbolic"
            text: tr("Report an Issue")
            onClicked: Qt.openUrlExternally(page.info.issues)
        }
        Repeater {
            model: page.info.links
            delegate: FormCard.FormButtonDelegate {
                required property var modelData
                icon.name: "link-symbolic"
                text: modelData.title
                onClicked: Qt.openUrlExternally(modelData.url)
            }
        }
        FormCard.FormTextDelegate {
            icon.name: "license-symbolic"
            text: tr("License")
            description: "MIT"
        }
    }

    FormCard.FormHeader { title: tr("Credits") }
    FormCard.FormCard {
        Repeater {
            model: page.info.credits
            delegate: FormCard.FormButtonDelegate {
                required property var modelData
                text: modelData.name
                description: modelData.section
                icon.name: modelData.url ? "link-symbolic" : "user-symbolic"
                enabled: true
                onClicked: if (modelData.url) Qt.openUrlExternally(modelData.url)
            }
        }
    }

    FormCard.FormHeader { title: tr("Troubleshooting") }
    FormCard.FormCard {
        FormCard.FormButtonDelegate {
            icon.name: "edit-copy-symbolic"
            text: tr("Copy debugging information")
            onClicked: catalogue.copyText(page.info.debug)
        }
        FormCard.FormButtonDelegate {
            icon.name: "document-save-symbolic"
            text: tr("Save debugging information")
            onClicked: {
                var saved = keyboardReport.saveDebugInfo(page.info.debug)
                if (saved.indexOf("error: ") === 0)
                    applicationWindow().message(tr("Could not save keyboard cover logs"), saved.substring(7))
                else
                    applicationWindow().message(tr("Save debugging information"),
                                                tr("Report saved to: {path}").replace("{path}", saved))
            }
        }
        FormCard.FormButtonDelegate {
            visible: catalogue.has("keyboard-cover")
            icon.name: "document-save-symbolic"
            text: tr("Save keyboard cover logs…")
            description: tr("Diagnose keyboard and touchpad connection problems.")
            onClicked: collectDialog.open()
        }
    }

    Kirigami.PromptDialog {
        id: collectDialog
        title: tr("Collect keyboard cover logs?")
        subtitle: tr("For 20 seconds after authorization, this test records the cover keyboard’s key presses, releases and repeats, including keys that could reveal what you type. Do not enter passwords or sensitive information. The report is saved locally in your diagnostics folder; nothing is sent automatically.")
        standardButtons: Kirigami.Dialog.Cancel
        customFooterActions: [
            Kirigami.Action {
                text: page.tr("Collect logs")
                onTriggered: {
                    collectDialog.close()
                    progressDialog.capturing = false
                    progressDialog.open()
                    keyboardReport.collect()
                }
            }
        ]
    }

    Kirigami.Dialog {
        id: progressDialog
        property bool capturing: false
        title: page.tr("Collecting keyboard cover logs…")
        standardButtons: Kirigami.Dialog.NoButton
        closePolicy: QQC2.Popup.NoAutoClose
        showCloseButton: false
        ColumnLayout {
            QQC2.BusyIndicator { Layout.alignment: Qt.AlignHCenter; running: true }
            QQC2.Label {
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.largeSpacing
                wrapMode: Text.Wrap
                text: page.tr("Keep the cover connected and try its keyboard and touchpad.")
            }
            QQC2.Label {
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.largeSpacing
                visible: progressDialog.capturing
                wrapMode: Text.Wrap
                text: page.tr("Recording key presses for 20 seconds. Do not type sensitive information.")
            }
        }
    }

    Connections {
        target: keyboardReport
        function onCapturing() { progressDialog.capturing = true }
        function onFinished(path, error) {
            progressDialog.close()
            if (error)
                applicationWindow().message(page.tr("Could not collect keyboard cover logs"), error)
            else if (path)
                applicationWindow().message(page.tr("Keyboard cover logs saved"),
                    page.tr("Report saved to: {path}").replace("{path}", path) + "\n\n"
                    + page.tr("Review the recorded key presses before sharing this report."))
        }
    }
}
