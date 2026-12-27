// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Window
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

// Full-screen enrollment for an under-display reader, after the stock one: black,
// what to do written right above the sensor (where the finger goes), and how
// much is scanned as a large fingerprint on the other side. The sensor itself is
// marked and lit by the port's overlay. Shown while an enroll runs on a device
// whose profile knows where the sensor is.
Window {
    id: win
    property var op: ({})
    property var sensor: ({})
    property real fraction: 0
    signal cancelRequested()
    signal closeRequested()

    function tr(t) { return catalogue.tr(t) }

    color: "black"
    flags: Qt.Window | Qt.FramelessWindowHint
    visibility: Window.FullScreen
    title: tr("Add fingerprint")

    readonly property real cx: (sensor.x || 0.5) * width
    readonly property real cy: (sensor.y || 0.5) * height
    readonly property real d: (sensor.diameter || 0.035) * Math.max(width, height)
    readonly property bool portrait: height > width
    readonly property bool sensorRight: cx > width / 2
    readonly property real unit: Math.min(width, height)
    readonly property bool running: op.status === "running" || op.status === "starting"
    readonly property bool done: op.status === "completed"
    readonly property bool failed: !running && !done && op.status !== undefined
    readonly property bool late: fraction >= 0.6
    readonly property string phase: done ? "done"
        : failed ? "failed"
        : op.status === "starting" ? "starting"
        : op.finger_down ? (op.feedback === "accepted" ? "lift" : "hold")
        : op.feedback === "accepted" ? "again"
        : op.feedback === "retry" ? "retry" : "place"

    readonly property var texts: ({
        "starting": [tr("Getting ready"), tr("Don't touch the sensor yet.")],
        "place": [tr("Touch the sensor"), tr("Place your finger here and hold it.")],
        "hold": [tr("Hold still"), ""],
        "lift": [tr("Lift your finger"), ""],
        "again": late ? [tr("Now the edges"), tr("Touch again with the edges of your finger.")]
                      : [tr("Touch again"), tr("Move your finger a little each time.")],
        "retry": [tr("Try again"), tr("Cover the whole sensor and hold still.")],
        "done": [tr("Fingerprint added"), tr("You can now unlock with this finger.")],
        "failed": [op.title || tr("Could not add the fingerprint"), op.text || ""],
    })

    // --- how much is scanned: large, on the side away from the sensor ----------------
    Item {
        id: visual
        readonly property real size: portrait ? Math.min(win.width * 0.55, win.height * 0.3)
                                              : Math.min(win.height * 0.5, win.width * 0.3)
        width: size
        height: size + percent.height + Kirigami.Units.largeSpacing
        x: portrait ? (win.width - width) / 2 : (win.sensorRight ? win.width * 0.3 : win.width * 0.7) - width / 2
        y: portrait ? (win.cy > win.height / 2 ? win.height * 0.12 : win.height * 0.55)
                    : (win.height - height) / 2

        Loader {
            id: lottie
            active: (win.sensor.animations || "") !== ""
            source: "EnrollLottie.qml"
            width: visual.size
            height: visual.size
            onLoaded: {
                item.base = win.sensor.animations
                item.fraction = Qt.binding(() => win.fraction)
                item.phase = Qt.binding(() => win.phase)
            }
        }
        Item {
            visible: !lottie.active || lottie.status !== Loader.Ready
            width: visual.size
            height: visual.size
            Canvas {
                id: arc
                anchors.fill: parent
                property real value: win.done ? 1 : win.fraction
                Behavior on value { NumberAnimation { duration: 350; easing.type: Easing.OutCubic } }
                onValueChanged: requestPaint()
                onPaint: {
                    const g = getContext("2d"), r = width / 2 - 8
                    g.reset()
                    g.lineWidth = 10
                    g.lineCap = "round"
                    g.strokeStyle = "#2a2a2a"
                    g.beginPath(); g.arc(width / 2, height / 2, r, 0, 2 * Math.PI); g.stroke()
                    g.strokeStyle = win.phase === "retry" ? "#ff6b5e" : "#3e91ff"
                    g.beginPath(); g.arc(width / 2, height / 2, r, -Math.PI / 2, -Math.PI / 2 + 2 * Math.PI * value); g.stroke()
                }
            }
            Kirigami.Icon {
                anchors.centerIn: parent
                width: parent.width * 0.5
                height: width
                source: win.done ? "checkmark-symbolic" : "fingerprint-symbolic"
                color: win.done ? "#3e91ff" : "#d0d0d0"
                isMask: true
            }
        }
        QQC2.Label {
            id: percent
            y: visual.size + Kirigami.Units.largeSpacing
            width: visual.width
            horizontalAlignment: Text.AlignHCenter
            text: Math.round((win.done ? 1 : win.fraction) * 100) + "%"
            color: win.phase === "retry" ? "#ff6b5e" : "#f0f0f0"
            font.pixelSize: Math.round(win.unit * 0.05)
            font.weight: Font.Light
            visible: win.running || win.done
        }
    }

    // --- what to do: right above where the finger goes --------------------------------
    ColumnLayout {
        id: guide
        width: portrait ? win.width * 0.8 : win.width * 0.32
        readonly property real margin: win.unit * 0.04
        x: Math.max(margin, Math.min(win.cx - width / 2, win.width - width - margin))
        y: Math.max(margin, win.cy - win.d * 1.4 - height)
        spacing: Kirigami.Units.smallSpacing

        QQC2.Label {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            text: win.texts[win.phase][0]
            color: win.phase === "retry" ? "#ff6b5e" : "#f0f0f0"
            font.pixelSize: Math.round(win.unit * 0.042)
            wrapMode: Text.Wrap
        }
        QQC2.Label {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            text: win.texts[win.phase][1]
            color: "#a6a6a6"
            font.pixelSize: Math.round(win.unit * 0.024)
            wrapMode: Text.Wrap
            visible: text !== ""
        }
    }

    QQC2.Button {
        x: win.unit * 0.05
        y: win.height - height - win.unit * 0.05
        text: win.running ? tr("Cancel") : win.done ? tr("Done") : tr("Close")
        font.pixelSize: Math.round(win.unit * 0.022)
        onClicked: win.running ? win.cancelRequested() : win.closeRequested()
    }
}
