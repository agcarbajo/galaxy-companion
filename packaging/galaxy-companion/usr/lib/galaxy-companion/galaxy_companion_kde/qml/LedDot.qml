// SPDX-License-Identifier: MIT
import QtQuick
import org.kde.kirigami as Kirigami

// A small lit-LED dot: the colour with a soft glow (as the GNOME app draws it)
Item {
    id: dot
    property color color: "white"
    implicitWidth: Kirigami.Units.iconSizes.smallMedium
    implicitHeight: implicitWidth
    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: Qt.alpha(dot.color, 0.25)
    }
    Rectangle {
        anchors.centerIn: parent
        width: parent.width * 0.62
        height: width
        radius: width / 2
        color: dot.color
        border.color: Qt.rgba(0, 0, 0, 0.18)
        border.width: 1
    }
}
