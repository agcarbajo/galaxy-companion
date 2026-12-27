// SPDX-License-Identifier: MIT
import QtQuick
import Qt.labs.lottieqt

// Samsung's own enrollment animations (BiometricSetting.apk), taken from the
// device's stock firmware by the port: the fingerprint filling up with the
// progress, and a short hint animation in its place when a reading failed.
Item {
    id: root
    property string base: ""
    property real fraction: 0
    property string phase: ""

    function frameFor(anim, f) {
        return Math.round(anim.startFrame + Math.max(0, Math.min(1, f)) * (anim.endFrame - anim.startFrame))
    }

    LottieAnimation {
        id: progress
        // QtLottie paints at the file's own size and clips: scale that to fit
        width: implicitWidth > 0 ? implicitWidth : root.width
        height: implicitHeight > 0 ? implicitHeight : root.height
        anchors.centerIn: parent
        scale: Math.min(root.width / width, root.height / height)
        source: root.base + "/fingerprint_registration_progress.json"
        autoPlay: false
        loops: 1
        quality: LottieAnimation.HighQuality
        visible: !hint.visible
        property real shown: root.phase === "done" ? 1 : root.fraction
        Behavior on shown { NumberAnimation { duration: 350; easing.type: Easing.OutCubic } }
        onShownChanged: if (status === LottieAnimation.Ready) gotoAndStop(root.frameFor(progress, shown))
        onStatusChanged: if (status === LottieAnimation.Ready) gotoAndStop(root.frameFor(progress, shown))
    }

    LottieAnimation {
        id: hint
        // QtLottie paints at the file's own size and clips: scale that to fit
        width: implicitWidth > 0 ? implicitWidth : root.width
        height: implicitHeight > 0 ? implicitHeight : root.height
        anchors.centerIn: parent
        scale: Math.min(root.width / width, root.height / height)
        source: root.base + "/fingerprint_error_move.json"
        autoPlay: false
        loops: 1
        quality: LottieAnimation.HighQuality
        visible: root.phase === "retry"
        onVisibleChanged: if (visible) gotoAndPlay(startFrame)
    }
}
