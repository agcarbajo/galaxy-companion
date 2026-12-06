// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

// Which system boots next, how much room each has, and how to swap
// (boot_sets through polkit; page_models.boot_view decides what shows).
FormCard.FormCardPage {
    id: page
    title: catalogue.tr("Dualboot")

    function tr(t) { return catalogue.tr(t) }
    readonly property var st: dualBoot.state
    readonly property var view: st.view
    readonly property var partColours: ({ "used": Kirigami.Theme.highlightColor,
                                          "free": Qt.alpha(Kirigami.Theme.highlightColor, 0.3),
                                          "android": Qt.alpha(Kirigami.Theme.positiveTextColor, 0.6) })

    Component.onCompleted: dualBoot.refresh()

    Kirigami.PlaceholderMessage {
        Layout.fillWidth: true
        Layout.margins: Kirigami.Units.gridUnit
        visible: page.view.face === "empty"
        icon.name: "drive-multidisk-symbolic"
        text: tr("Dual boot is not set up")
        explanation: tr("Only one system is saved. Start Android once and open the Dualboot app there: it saves Android's boot partitions, and then either system can restart into the other.")
    }

    FormCard.FormHeader { title: tr("Systems"); visible: page.view.face !== "empty" }
    FormCard.FormCard {
        visible: page.view.face !== "empty"
        FormCard.FormSectionText { text: page.st.partitions }
        FormCard.FormTextDelegate {
            visible: page.view.face === "loading"
            text: tr("Reading…")
            description: tr("Checking the boot partitions.")
        }
        FormCard.FormTextDelegate {
            visible: page.view.face === "error"
            text: tr("Could not read the system")
            description: page.view.error || ""
            icon.name: "dialog-warning-symbolic"
        }
        FormCard.FormTextDelegate {
            visible: page.view.unknown === true
            text: tr("Unknown system")
            description: tr("The boot partitions hold images that are not saved, such as a new kernel. Restart Linux once and it saves them by itself.")
            icon.name: "dialog-warning-symbolic"
        }
        Repeater {
            model: page.view.rows
            delegate: FormCard.AbstractFormDelegate {
                required property var modelData
                background: null
                contentItem: RowLayout {
                    Kirigami.Icon {
                        source: modelData.kind === "linux" ? "computer-symbolic" : "smartphone-symbolic"
                        implicitWidth: Kirigami.Units.iconSizes.smallMedium
                        implicitHeight: implicitWidth
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        QQC2.Label { Layout.fillWidth: true; text: modelData.label }
                        QQC2.Label {
                            Layout.fillWidth: true
                            text: modelData.subtitle
                            wrapMode: Text.Wrap
                            opacity: 0.7
                            font: Kirigami.Theme.smallFont
                        }
                    }
                    Kirigami.Icon {
                        visible: modelData.state === "current"
                        source: "checkmark-symbolic"
                        color: Kirigami.Theme.highlightColor
                        implicitWidth: Kirigami.Units.iconSizes.small
                        implicitHeight: implicitWidth
                    }
                    QQC2.Button {
                        visible: modelData.state === "ready"
                        enabled: !page.st.switching
                        highlighted: true
                        text: tr("Restart into this system")
                        onClicked: dualBoot.switchTo(modelData.id)
                    }
                }
            }
        }
    }

    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        visible: page.st.progress !== ""
        FormCard.FormTextDelegate { text: page.st.progress }
    }

    FormCard.FormHeader { title: tr("Storage"); visible: !!page.view.storage }
    FormCard.FormCard {
        visible: !!page.view.storage
        FormCard.FormSectionText { text: tr("Each system has its own share of the internal storage.") }
        FormCard.AbstractFormDelegate {
            background: null
            contentItem: ColumnLayout {
                spacing: Kirigami.Units.largeSpacing
                // One bar for the whole disk, split by system
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: Kirigami.Units.gridUnit
                    radius: height / 2
                    color: Qt.alpha(Kirigami.Theme.textColor, 0.12)
                    clip: true
                    Row {
                        anchors.fill: parent
                        Repeater {
                            model: page.view.storage ? page.view.storage.segments : []
                            delegate: Rectangle {
                                required property var modelData
                                width: parent.width * modelData.fraction
                                height: parent.height
                                color: page.partColours[modelData.part]
                            }
                        }
                    }
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.gridUnit
                    Repeater {
                        model: page.view.storage ? page.view.storage.legend : []
                        delegate: RowLayout {
                            required property var modelData
                            Rectangle {
                                width: Kirigami.Units.largeSpacing * 1.5
                                height: width
                                radius: width / 2
                                color: page.partColours[modelData.part]
                            }
                            ColumnLayout {
                                spacing: 0
                                QQC2.Label { text: modelData.title; font.bold: true }
                                QQC2.Label { text: modelData.detail; opacity: 0.7; font: Kirigami.Theme.smallFont }
                            }
                        }
                    }
                }
                QQC2.Label {
                    Layout.fillWidth: true
                    text: page.view.storage ? page.view.storage.note : ""
                    wrapMode: Text.Wrap
                    opacity: 0.7
                    font: Kirigami.Theme.smallFont
                }
            }
        }
    }

    FormCard.FormHeader { title: tr("Password"); visible: page.st.noaskAvailable && page.view.face !== "empty" }
    FormCard.FormCard {
        visible: page.st.noaskAvailable && page.view.face !== "empty"
        FormCard.FormSwitchDelegate {
            icon.name: "dialog-password-symbolic"
            text: tr("Switch systems without the password")
            description: tr("There is no confirmation window: the password is the confirmation. Without it, anyone holding the unlocked device can restart it into the other system.")
            enabled: page.st.noaskKnown
            checked: page.st.noask
            onToggled: dualBoot.setNoask(checked)
        }
    }
}
