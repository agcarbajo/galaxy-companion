// SPDX-License-Identifier: MIT
.pragma library

// One line for the S Pen's state, like the GNOME app's home page
function describe(hw, tr) {
    var parts = []
    switch (hw.penState) {
    case "docked": parts.push(hw.penCharging ? tr("Docked, charging") : tr("Docked")); break
    case "nearby": parts.push(tr("Connected")); break
    case "paired": parts.push(tr("Paired, not connected")); break
    case "unpaired": parts.push(tr("Not paired")); break
    default: parts.push(tr("Unavailable"))
    }
    if (hw.penBattery >= 0)
        parts.push(hw.penBattery + "%")
    return parts.join(" · ")
}
