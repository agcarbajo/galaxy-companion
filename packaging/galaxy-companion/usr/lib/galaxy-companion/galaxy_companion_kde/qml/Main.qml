// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: root
    title: "Galaxy Companion"
    width: Kirigami.Units.gridUnit * 44
    height: Kirigami.Units.gridUnit * 42
    minimumWidth: Kirigami.Units.gridUnit * 20

    property string currentPage: "home"

    // The pages this device gets, in order: page_models decides, as for GNOME
    readonly property var pageIds: catalogue.pages.map(function (p) { return p.id })
    function hasPage(name) { return pageIds.indexOf(name) >= 0 }
    function pageTitle(name) {
        for (var i = 0; i < catalogue.pages.length; i++)
            if (catalogue.pages[i].id === name)
                return catalogue.pages[i].title
        return ""
    }
    function pageIcon(name) {
        for (var i = 0; i < catalogue.pages.length; i++)
            if (catalogue.pages[i].id === name)
                return catalogue.pages[i].icon
        return ""
    }

    function message(title, body) {
        messageDialog.title = title
        messageDialog.subtitle = body
        messageDialog.open()
    }

    globalDrawer: Kirigami.GlobalDrawer {
        id: drawer
        modal: !root.wideScreen
        collapsible: true
        collapsed: !root.wideScreen
        // A wide window shows the pages as a sidebar; a narrow one behind
        // the menu button. Kirigami does not open a drawer that stops being
        // modal, so a window made wider would keep only the menu button.
        onModalChanged: drawerOpen = !modal
        Component.onCompleted: drawerOpen = !modal

        actions: [
            PageAction { page: "home" },
            PageAction { page: "pen" },
            PageAction { page: "keyboard" },
            PageAction { page: "haptics" },
            PageAction { page: "led" },
            PageAction { page: "dualboot" },
            PageAction { page: "fingerprint" },
            PageAction { page: "usbgadget" },
            PageAction { page: "stockfirmware" },
            PageAction { page: "systemupdates" },
            PageAction { page: "other" },
            PageAction { page: "updates" },
            Kirigami.Action { separator: true },
            Kirigami.Action {
                text: catalogue.tr("About")
                icon.name: "help-about-symbolic"
                checked: root.currentPage === "about"
                onTriggered: root.show("about")
            }
        ]
    }

    component PageAction: Kirigami.Action {
        required property string page
        text: root.pageTitle(page)
        icon.name: root.pageIcon(page)
        visible: root.hasPage(page)
        checked: root.currentPage === page
        onTriggered: root.show(page)
    }

    function show(name) {
        var pages = {
            "home": homePage, "pen": penPage, "keyboard": keyboardPage, "haptics": hapticsPage,
            "led": ledPage, "dualboot": dualBootPage, "fingerprint": fingerprintPage,
            "usbgadget": usbGadgetPage, "stockfirmware": stockFirmwarePage, "systemupdates": systemUpdatesPage,
            "other": otherPage, "updates": updatesPage, "about": aboutPage
        }
        if (!pages[name] || (name !== "about" && !hasPage(name)))
            name = "home"
        currentPage = name
        pageStack.clear()
        pageStack.push(pages[name])
        if (drawer.modal)
            drawer.drawerOpen = false
    }

    Component { id: homePage; HomePage {} }
    Component { id: penPage; PenPage {} }
    Component { id: keyboardPage; KeyboardPage {} }
    Component { id: hapticsPage; HapticsPage {} }
    Component { id: ledPage; LedPage {} }
    Component { id: dualBootPage; DualBootPage {} }
    Component { id: fingerprintPage; FingerprintPage {} }
    Component { id: usbGadgetPage; UsbGadgetPage {} }
    Component { id: stockFirmwarePage; StockFirmwarePage {} }
    Component { id: systemUpdatesPage; SystemUpdatesPage {} }
    Component { id: otherPage; OtherPage {} }
    Component { id: updatesPage; UpdatesPage {} }
    Component { id: aboutPage; AboutPage {} }

    Kirigami.PromptDialog {
        id: messageDialog
        standardButtons: Kirigami.Dialog.Close
    }

    // -- choosing what a gesture, key or button does (as the GNOME app) --
    function chooseAction(setting, heading) {
        actionChooser.choose(setting, heading)
    }

    ActionChooser {
        id: actionChooser
        onTargetNeeded: (action, setting) => {
            var current = catalogue.target(setting)
            if (action === "app")
                appChooser.choose(current, function (value) { catalogue.saveTarget(setting, "app", value) })
            else if (action === "key")
                keyChooser.choose(current, function (value) { catalogue.saveTarget(setting, "key", value) })
            else {
                commandDialog.setting = setting
                commandField.text = current
                commandDialog.open()
                commandField.forceActiveFocus()
            }
        }
    }
    AppChooser { id: appChooser }
    KeyChooser { id: keyChooser }
    Kirigami.PromptDialog {
        id: commandDialog
        property string setting
        title: catalogue.tr("Run a command")
        subtitle: catalogue.tr("Enter the command exactly as it should run in your user session.")
        standardButtons: Kirigami.Dialog.Save | Kirigami.Dialog.Cancel
        QQC2.TextField {
            id: commandField
            placeholderText: catalogue.tr("Command to execute")
            onAccepted: commandDialog.accept()
        }
        onAccepted: {
            if (commandField.text.trim() !== "")
                catalogue.saveTarget(setting, "command", commandField.text.trim())
        }
    }

    // An operation that must not be cut off (a fingerprint enrollment, an
    // update being prepared) keeps the window open, as in the GNOME app.
    onClosing: (close) => {
        if (systemUpdate.state.busy) {
            close.accepted = false
            show("updates")
        } else if (fingerprint.state.running) {
            close.accepted = false
            fingerprint.cancel()
        }
    }

    Component.onCompleted: root.show(startPage)
}
