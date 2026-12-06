// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

FormCard.FormCardPage {
    id: page
    title: catalogue.tr("Cover keyboard")

    function tr(t) { return catalogue.tr(t) }

    // The connected cover, else the remembered one (page_models.cover)
    property var cover: catalogue.coverView()
    Connections {
        target: catalogue
        function onViewsChanged() { page.cover = catalogue.coverView() }
    }

    Kirigami.PlaceholderMessage {
        Layout.fillWidth: true
        Layout.margins: Kirigami.Units.gridUnit
        visible: !page.cover.known
        icon.name: "input-keyboard-symbolic"
        text: tr("Connect a compatible keyboard cover to continue")
        explanation: tr("Galaxy Companion will remember it, so you can configure it later even when it is disconnected.")
        helpfulAction: Kirigami.Action {
            icon.name: "view-list-symbolic"
            text: tr("Compatible keyboards")
            onTriggered: compatibleDialog.open()
        }
    }

    FormCard.FormHeader { title: tr("Cover keyboard"); visible: page.cover.known }
    FormCard.FormCard {
        visible: page.cover.known
        FormCard.AbstractFormDelegate {
            background: null
            contentItem: RowLayout {
                Kirigami.Icon {
                    source: "input-keyboard-symbolic"
                    implicitWidth: Kirigami.Units.iconSizes.smallMedium
                    implicitHeight: implicitWidth
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    QQC2.Label { text: page.cover.name || ""; Layout.fillWidth: true; wrapMode: Text.Wrap }
                    QQC2.Label {
                        text: page.cover.subtitle || ""
                        opacity: 0.7
                        font: Kirigami.Theme.smallFont
                    }
                }
                QQC2.ToolButton {
                    visible: page.cover.can_forget === true
                    icon.name: "edit-delete-remove-symbolic"
                    QQC2.ToolTip.text: tr("Forget this keyboard")
                    QQC2.ToolTip.visible: hovered
                    onClicked: forgetDialog.open()
                }
            }
        }
        FormCard.FormButtonDelegate {
            icon.name: "view-list-symbolic"
            text: tr("Compatible keyboards")
            onClicked: compatibleDialog.open()
        }
    }

    FormCard.FormHeader { title: tr("Special keys"); visible: page.cover.known }
    FormCard.FormCard {
        visible: page.cover.known
        FormCard.FormSectionText { text: tr("Choose what each dedicated or Fn shortcut should do.") }
        Repeater {
            model: catalogue.keyRows
            delegate: ActionDelegate {
                required property var modelData
                key: modelData.key
                text: modelData.title
                description: modelData.subtitle
                // The Galaxy AI key exists only on some covers
                visible: modelData.key !== "key-galaxy-ai" || page.cover.ai_key === true
            }
        }
        FormCard.FormButtonDelegate {
            icon.name: "edit-undo-symbolic"
            text: tr("Restore defaults")
            onClicked: resetDialog.open()
        }
    }

    Kirigami.Dialog {
        id: compatibleDialog
        title: tr("Compatible keyboards")
        preferredWidth: Kirigami.Units.gridUnit * 26
        standardButtons: Kirigami.Dialog.Close
        ColumnLayout {
            QQC2.Label {
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.largeSpacing
                text: tr("These covers work with this {device}.").replace("{device}", catalogue.deviceName)
                wrapMode: Text.Wrap
            }
            Repeater {
                model: catalogue.compatibleKeyboards
                delegate: QQC2.ItemDelegate {
                    required property var modelData
                    Layout.fillWidth: true
                    icon.name: "input-keyboard-symbolic"
                    contentItem: ColumnLayout {
                        spacing: 0
                        QQC2.Label { text: modelData.name }
                        QQC2.Label { text: modelData.subtitle; opacity: 0.7; font: Kirigami.Theme.smallFont }
                    }
                }
            }
        }
    }

    Kirigami.PromptDialog {
        id: resetDialog
        title: tr("Restore all keyboard mappings?")
        subtitle: tr("Every special key will return to its original action.")
        standardButtons: Kirigami.Dialog.Cancel
        customFooterActions: [
            Kirigami.Action {
                text: tr("Restore")
                icon.name: "edit-undo-symbolic"
                onTriggered: { catalogue.resetKeyMappings(); resetDialog.close() }
            }
        ]
    }

    Kirigami.PromptDialog {
        id: forgetDialog
        title: tr("Forget this keyboard?")
        subtitle: tr("It will appear again automatically the next time you connect it.")
        standardButtons: Kirigami.Dialog.Cancel
        customFooterActions: [
            Kirigami.Action {
                text: tr("Forget")
                icon.name: "edit-delete-remove-symbolic"
                onTriggered: { catalogue.forgetCover(); forgetDialog.close() }
            }
        ]
    }
}
