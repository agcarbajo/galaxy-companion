// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: root
    title: "Galaxy Companion"
    width: Kirigami.Units.gridUnit * 36
    height: Kirigami.Units.gridUnit * 42
    minimumWidth: Kirigami.Units.gridUnit * 20

    property string currentPage: "home"
    readonly property bool hasPen: catalogue.has("spen") && (catalogue.has("spen-dock") || catalogue.has("spen-remote"))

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
            Kirigami.Action {
                text: catalogue.tr("Home")
                icon.name: "go-home-symbolic"
                checked: root.currentPage === "home"
                onTriggered: root.show("home")
            },
            Kirigami.Action {
                text: "S Pen"
                icon.name: "galaxy-companion-spen-symbolic"
                visible: root.hasPen
                checked: root.currentPage === "pen"
                onTriggered: root.show("pen")
            },
            Kirigami.Action {
                text: catalogue.tr("Haptics")
                icon.name: "galaxy-companion-vibration-symbolic"
                visible: catalogue.has("haptics")
                checked: root.currentPage === "haptics"
                onTriggered: root.show("haptics")
            }
        ]
    }

    function show(name) {
        var pages = { "home": homePage, "pen": penPage, "haptics": hapticsPage }
        if (!pages[name])
            name = "home"
        currentPage = name
        pageStack.clear()
        pageStack.push(pages[name])
    }

    Component { id: homePage; HomePage {} }
    Component { id: penPage; PenPage {} }
    Component { id: hapticsPage; HapticsPage {} }

    Component.onCompleted: root.show(startPage)
}
