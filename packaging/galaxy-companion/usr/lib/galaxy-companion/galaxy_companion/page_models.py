# SPDX-License-Identifier: MIT
"""What each page shows, for both front ends (GTK for GNOME, Qt for Plasma).

Only toolkit-free decisions live here: which pages a device gets, their rows,
and the words and states a page shows for the hardware's state and the
settings.  Each front end draws them its own way.
"""

from gi.repository import Gio, GLib

from . import boot_sets, charge_limit, pacman_update, sleep_options, stock_firmware, update_bundle, usb_gadget
from .actions import action_for, action_label
from .fingerprint_state import FINGERS
from .i18n import N_, _
from .keys import chord_label
from .spen_status import remote_status_phase

# -- pages ---------------------------------------------------------------------

PAGE_TITLES = {
    "home": N_("Home"), "pen": "S Pen", "keyboard": N_("Cover keyboard"), "haptics": N_("Haptics"),
    "led": "LED", "dualboot": N_("Dualboot"), "fingerprint": N_("Fingerprint"), "usbgadget": N_("USB Gadgets"), "stockfirmware": N_("Stock firmware"),
    "systemupdates": N_("System updates"), "other": N_("Other"),
    "updates": N_("Updates"),
}


def has_other_options(device):
    return charge_limit.available() or device.has("bixby-key") or sleep_options.available(device)


def pages(device):
    """The pages this device gets, in order: one per piece of hardware it has."""
    has = device.has
    found = ["home"]
    # A digitizer alone has nothing to configure: the options live on the
    # silo's driver and the button actions arrive over Bluetooth.
    if has("spen") and (has("spen-dock") or has("spen-remote")):
        found.append("pen")
    if has("keyboard-cover"):
        found.append("keyboard")
    if has("haptics"):
        found.append("haptics")
    if has("notification-led"):
        found.append("led")
    if boot_sets.available():
        found.append("dualboot")
    if has("fingerprint"):
        found.append("fingerprint")
    if usb_gadget.available(device):
        found.append("usbgadget")
    if stock_firmware.available(device):
        found.append("stockfirmware")
    if pacman_update.available(device):
        found.append("systemupdates")
    if has_other_options(device):
        found.append("other")
    if update_bundle.supported():
        found.append("updates")
    return found


def page_title(page):
    return _(PAGE_TITLES[page])


def empty_note(device):
    """For a home page that is the only page."""
    return _(
        "Galaxy Companion did not find an S Pen, a keyboard cover, a vibration "
        "motor or a fingerprint reader on this {device}. A device profile can "
        "describe the hardware it cannot find on its own."
    ).format(device=device.name)


# -- actions (S Pen gestures, cover keys, Bixby button) --------------------------

GESTURES = (
    ("single-press", N_("Single press"), N_("Press and release the S Pen button")),
    ("double-press", N_("Double press"), N_("Press the button twice")),
    ("long-press", N_("Press and hold"), N_("Keep the button pressed")),
    ("swipe-up", N_("Swipe up"), N_("Hold the button and move up")),
    ("swipe-down", N_("Swipe down"), N_("Hold the button and move down")),
    ("swipe-left", N_("Swipe left"), N_("Hold the button and move left")),
    ("swipe-right", N_("Swipe right"), N_("Hold the button and move right")),
    ("circle-clockwise", N_("Clockwise circle"), N_("Draw a clockwise circle in the air")),
    ("circle-counterclockwise", N_("Counter-clockwise circle"), N_("Draw a counter-clockwise circle")),
)

BIXBY_GESTURES = (
    ("single-press", N_("Single press"), N_("Press and release the Bixby button")),
    ("double-press", N_("Double press"), N_("Press the button twice")),
    ("long-press", N_("Press and hold"), N_("Keep the button pressed")),
)

KEYS = (
    ("galaxy-ai", "Galaxy AI", N_("Galaxy Companion by default")),
    ("dex", "DeX", N_("Maximize or restore the current window by default")),
    ("finder", "Finder", N_("System search by default")),
    ("settings", N_("Settings"), N_("System Settings by default")),
    ("fn-f1", "Fn + F1", N_("Files by default")),
    ("fn-f2", "Fn + F2", N_("Web browser by default")),
    ("fn-f3", "Fn + F3", N_("Terminal by default")),
    ("fn-f4", "Fn + F4", N_("Applications by default")),
    ("fn-f5", "Fn + F5", N_("Overview by default")),
    ("fn-f6", "Fn + F6", N_("Home by default")),
    ("fn-f7", "Fn + F7", N_("Brightness down by default")),
    ("fn-f8", "Fn + F8", N_("Brightness up by default")),
    ("fn-f9", "Fn + F9", N_("Mute by default")),
    ("fn-f10", "Fn + F10", N_("Volume down by default")),
    ("fn-f11", "Fn + F11", N_("Volume up by default")),
)


def action_rows(prefix, rows):
    """(settings key, title, subtitle) translated, for a list of actions."""
    return [(prefix + key, _(title), _(subtitle)) for key, title, subtitle in rows]


def targets(settings):
    return settings.get_value("action-targets").unpack()


def target(settings, setting):
    return targets(settings).get(setting, "")


def save_target(settings, setting, action, value):
    """Store an action that needs a target (app, key, command) with it."""
    values = targets(settings)
    values[setting] = value
    settings.set_value("action-targets", GLib.Variant("a{ss}", values))
    settings.set_string(setting, action)


def action_display(settings, setting):
    """What the action button of a row shows: label, icon name, and the
    application's GIcon when the action opens one."""
    action_id = settings.get_string(setting)
    action = action_for(setting, action_id)
    value = target(settings, setting)
    shown = {"label": action_label(setting, action_id), "icon": action.icon_name, "gicon": None}
    if action_id == "app" and value:
        app = Gio.DesktopAppInfo.new(value)
        if app is not None:
            shown["label"] = app.get_display_name()
            shown["gicon"] = app.get_icon()
    elif action_id == "key" and value:
        shown["label"] = chord_label(value)
    return shown


def applications():
    """(desktop id, name, GIcon or None) of every app shown in menus, by name."""
    apps = (app for app in Gio.AppInfo.get_all() if app.should_show() and app.get_id())
    return [(app.get_id(), app.get_display_name(), app.get_icon())
            for app in sorted(apps, key=lambda app: app.get_display_name().casefold())]


# -- S Pen ---------------------------------------------------------------------

def remote_view(state, settings, device):
    """Which parts of the S Pen page apply now."""
    bluetooth = state.bluetooth_available
    enabled = bluetooth and settings.get_boolean("spen-remote-enabled") and device.has("spen-remote")
    pointer = settings.get_string("spen-remote-mode") == "pointer"
    return {"bluetooth": bluetooth, "enabled": enabled, "pointer": pointer,
            "show_battery": enabled, "show_gestures": enabled and not pointer,
            "show_pointer": enabled and pointer}


def pen_status(state, settings):
    """The S Pen page's two status lines and its battery row."""
    remote_enabled = state.bluetooth_available and settings.get_boolean("spen-remote-enabled")
    pointer = settings.get_string("spen-remote-mode") == "pointer"
    phase = remote_status_phase(
        bluetooth=state.bluetooth_available,
        enabled=settings.get_boolean("spen-remote-enabled"),
        docked=state.pen_state == "docked",
        paired=state.pen_bluetooth_paired,
        connected=state.pen_bluetooth_connected,
        ready=state.gesture_available,
        pairing_active=state.pen_pairing_active,
    )
    remote = {
        "bluetooth-off": _("Bluetooth is off; remote gestures are unavailable"),
        "remote-off": _("Bluetooth remote features are off"),
        "preparing": _("Bluetooth connected · Preparing remote features"),
        "reconnecting": _("Paired · Reconnecting"),
        "sleeping": _("Paired · Insert the S Pen to reconnect"),
        "pairing": _("Pairing S Pen…"),
        "pairing-needed": _("Could not pair · Remove and reinsert S Pen"),
        "unpaired": _("Not paired · Insert the S Pen to pair"),
    }.get(phase)
    if phase == "ready":
        remote = (_("Connected and ready for pointer mode") if pointer
                  else _("Connected and ready for air gestures"))
    if not remote_enabled:
        status = _("Inserted") if state.pen_state == "docked" else _("Not inserted")
    else:
        status = {
            "docked": _("Docked and charging") if state.pen_charging else _("Docked"),
            "nearby": _("Connected"),
            "paired": _("Insert the S Pen to reconnect it"),
            "unpaired": _("Not paired"),
            "unavailable": _("Hardware service unavailable"),
        }.get(state.pen_state, _("Unknown state"))
    if state.pen_battery >= 0:
        battery = {"known": True, "level": state.pen_battery, "text": f"{state.pen_battery}%",
                   "subtitle": _("Last measured level") if state.pen_state == "paired" else ""}
    else:
        battery = {"known": False, "level": 0, "text": _("Unknown"),
                   "subtitle": _("Insert the S Pen to read its battery")}
    orientation = state.pen_orientation if state.pen_orientation in ("tip-left", "tip-right") else ""
    return {"status": status, "remote": remote or "", "battery": battery, "orientation": orientation}


# -- cover keyboard ----------------------------------------------------------------

def compatible_keyboards(device):
    """(model, name, AI key, touchpad) for every cover this device accepts."""
    return tuple(
        (entry["model"], entry["name"], bool(entry.get("ai_key")), bool(entry.get("touchpad")))
        for entry in device.keyboard_cover.get("models", ())
    )


def compatible_keyboard_rows(device):
    """(name, subtitle) per compatible cover, as the list shows them."""
    rows = []
    for model, name, has_ai, has_touchpad in compatible_keyboards(device):
        details = ([_("AI key")] if has_ai else []) + ([_("touchpad")] if has_touchpad else [])
        rows.append((name, model + (" · " + ", ".join(details) if details else "")))
    return rows


def cover(state, settings, device):
    """The connected cover, else the one remembered, for the keyboard page."""
    connected = state.keyboard_present and bool(state.keyboard_model)
    model = state.keyboard_model if connected else settings.get_string("known-keyboard-model")
    name = state.keyboard_name if connected else settings.get_string("known-keyboard-name")
    if not model:
        return {"known": False}
    return {
        "known": True, "connected": connected, "model": model,
        "name": name or _("Samsung Book Cover Keyboard"),
        "subtitle": f"{model} · " + (_("Connected") if connected else _("Disconnected")),
        "can_forget": not connected,
        "ai_key": any(entry[0] == model and entry[2] for entry in compatible_keyboards(device)),
    }


def reset_key_mappings(settings):
    for key, _title, _subtitle in KEYS:
        settings.reset("key-" + key)
    settings.reset("keyboard-source-codes")
    values = {key: value for key, value in targets(settings).items() if not key.startswith("key-")}
    settings.set_value("action-targets", GLib.Variant("a{ss}", values))


def forget_cover(settings):
    settings.reset("known-keyboard-model")
    settings.reset("known-keyboard-name")


# -- haptics -------------------------------------------------------------------------

# The on-screen keyboard's pulse per strength (Light, Medium, Strong).
KEYBOARD_HAPTIC_DURATIONS_MS = (24, 42, 66)


def haptics_strength(settings):
    return min(3, max(1, settings.get_int("keyboard-haptics-strength")))


def haptics_test_duration(settings):
    return KEYBOARD_HAPTIC_DURATIONS_MS[haptics_strength(settings) - 1]


def haptics_description(device):
    return (_("The vibration motor has a fixed intensity; strength changes the pulse duration.")
            if device.haptics.get("fixed_intensity", True)
            else _("Strength changes how long each pulse lasts."))


def haptics_test_subtitle(state):
    return (_("Reproduces exactly one on-screen keyboard key press.") if state.haptics_available
            else _("No vibration motor is available right now"))


# -- dual boot -------------------------------------------------------------------------

def disk_size(value):
    """Sizes people recognise: GB as the disk is sold, not GiB."""
    gb = value / 1_000_000_000
    return f"{gb:.0f} GB" if gb >= 100 else f"{gb:.1f} GB"


def boot_partitions_note(device):
    parts = [name for name, _size, _fallback in device.boot_partitions]
    return _(
        "The systems take turns on the boot partitions ({partitions}). "
        "The device restarts into the one you choose; your files stay "
        "where they are."
    ).format(partitions=", ".join(parts))


def boot_system_kind(entry):
    # Older helpers report no kind; their Linux set was always "ubuntu".
    return entry.get("kind") or ("linux" if "ubuntu" in entry["id"].lower() else "android")


def boot_view(status):
    """The dual-boot page for a boot-status reading.

    face: "loading", "error", "empty" (one system only) or "systems"; rows:
    the running system first, then where else the device can go.
    """
    if status.get("error"):
        return {"face": "error", "error": status["error"], "rows": [], "unknown": False, "storage": None}
    sets = status.get("sets", [])
    current = status.get("current")
    if len(sets) < 2:
        return {"face": "empty", "rows": [], "unknown": False, "storage": None}
    rows = []
    for entry in sorted(sets, key=lambda e: e["id"] != current):
        if entry["id"] == current:
            state, subtitle = "current", _("In use now")
        elif entry["complete"]:
            state, subtitle = "ready", _("Ready to boot.")
        else:
            state, subtitle = "broken", _("Its images are missing or the wrong size.")
        rows.append({"id": entry["id"], "label": entry["label"], "kind": boot_system_kind(entry),
                     "state": state, "subtitle": subtitle})
    return {"face": "systems", "rows": rows, "unknown": current is None,
            "storage": boot_storage(status.get("storage", {}))}


def boot_storage(store):
    """One bar for the whole disk, split by system: (fraction, part) segments
    with part "used", "free" or "android", and the legend under it.

    Linux shows what it uses inside its own share; Android's share is plain,
    because its usage cannot be read from here: it encrypts its data.
    """
    linux, android = store.get("linux"), store.get("android")
    total = (linux["total"] if linux else 0) + (android["total"] if android else 0)
    if not total:
        return None
    segments, legend = [], []
    if linux:
        if linux["known"] and linux["used"]:
            segments.append((linux["used"] / total, "used"))
            segments.append(((linux["total"] - linux["used"]) / total, "free"))
        else:
            segments.append((linux["total"] / total, "free"))
        legend.append(("used", "Linux", _("{used} of {total} used").format(
            used=disk_size(linux["used"]), total=disk_size(linux["total"]))))
    if android:
        segments.append((android["total"] / total, "android"))
        legend.append(("android", "Android", disk_size(android["total"])))
    return {"segments": segments, "legend": legend,
            "note": _("Android's usage cannot be read from Linux: it encrypts its data.")}


# -- fingerprint -----------------------------------------------------------------------

FINGER_NAMES = dict(zip(FINGERS, (
    N_("Right index finger"), N_("Left index finger"), N_("Right thumb"), N_("Left thumb"),
    N_("Right middle finger"), N_("Left middle finger"), N_("Right ring finger"),
    N_("Left ring finger"), N_("Right little finger"), N_("Left little finger"))))


def finger_label(finger):
    return _(FINGER_NAMES.get(finger, "Fingerprint"))


def fingerprint_error(error):
    if error in ("AlreadyInUse", "ClaimDevice"):
        return _("The reader is in use. Close the fingerprint dialog in Ubuntu Settings and try again.")
    if error in ("PermissionDenied", "NotAuthorized"):
        return _("Authorization was denied. Unlock your session and try again.")
    if error in ("NoEnrolledPrints",):
        return _("No saved fingerprints were found. Add one first.")
    if error == "AlreadyEnrolled":
        return _("That finger is already registered, or all ten spaces are occupied.")
    if error in ("ServiceUnknown", "NoSuchDevice"):
        return _("No fingerprint reader is available: fprintd or this device's reader driver is not installed.")
    return _("The reader could not complete the request. Try again; details are saved in Diagnostics.")


def fingerprint_operation(state, running):
    """The reader card for an enroll, scan or delete update.

    tone: "success", "error" or ""; feedback_tone likewise for the guidance
    line; icon: "ok", "warning" or "fingerprint".
    """
    status = state["status"]
    enrolling = state["mode"] == "enroll"
    if state["aggregates"] or not state["contact_seen"] or status == "completed":
        fraction = state["coverage"] / 100
        progress_text = f"{state['coverage']}%"
        samples = _("{accepted} valid readings · approximately {remaining} more · {retries} retries").format(
            accepted=state["accepted"],
            remaining=max(0, 17 - state["accepted"]) if status != "completed" else 0,
            retries=state["retries"])
    else:
        # Native stages measure algorithm progress, NOT finger placements.
        fraction = min(0.99, state["stages"] / max(1, state["total_stages"]))
        progress_text = f"{round(fraction * 100)}%"
        samples = _("{stages} of {total} processing stages · {retries} retries").format(
            stages=state["stages"], total=state["total_stages"], retries=state["retries"])
    title = {
        "starting": _("Preparing reader…"),
        "running": (_("Registering {finger}").format(finger=finger_label(state.get("finger")))
                    if enrolling else _("Reading fingerprint…")),
        "stopping": _("Stopping safely…"), "completed": _("Fingerprint registered"),
        "matched": _("Fingerprint recognized"),
        "not-matched": _("Fingerprint not recognized"), "deleted": _("Fingerprint deleted"),
        "cancelled": _("Cancelled"), "timeout": _("Cancelled"), "failed": _("Could not complete the operation"),
    }.get(status, _("Ready"))
    text = {
        "place": (_("Place your finger on the fingerprint icon, hold briefly, then lift it completely.")
                  if enrolling else _("Place your finger on the reader and hold until the result.")),
        "hold": _("Keep your finger still while the reader lights up."),
        "accepted": _("Good reading. Lift your finger and touch again at a slightly different angle."),
        "retry": _("The reading was not clear. Lift your finger, cover the reader fully and try again."),
    }.get(state.get("feedback"), "")
    matched = None
    if status == "completed":
        text = _("Ready to use in Ubuntu login and the lock screen. The reader has been released.")
    elif status == "matched":
        text = ""
        matched = state.get("matched_finger")
    elif status == "not-matched":
        text = _("None of your saved fingerprints matched. You can scan again.")
    elif status == "deleted":
        text = _("Your other fingerprints and password are unchanged.")
    elif status in ("cancelled", "timeout"):
        text = _("The reader is available again. You can start another operation.")
    elif status == "failed":
        text = fingerprint_error(state.get("error"))
    elif status == "starting":
        text = _("Ubuntu may ask for authorization. Do not touch the reader until the icon appears.")
    feedback_tone = ""
    if status == "running" and state.get("feedback") == "retry":
        feedback_tone = "error"
    elif status == "running" and state.get("feedback") == "accepted":
        feedback_tone = "success"
    return {
        "title": title, "text": text, "feedback_tone": feedback_tone,
        "tone": "success" if status in ("completed", "matched") else "error" if status in ("failed", "not-matched") else "",
        "icon": ("ok" if status in ("completed", "matched", "deleted")
                 else "warning" if status in ("failed", "not-matched") else "fingerprint"),
        "enrolling": enrolling, "hide_lists": running and enrolling,
        "cancel_visible": running, "cancel_sensitive": status != "stopping",
        "fraction": fraction, "progress_text": progress_text, "samples": samples,
        "matched": matched,
        "status": status, "feedback": state.get("feedback", ""),
        "finger_down": bool(state.get("finger_down")),
        "log_line": (f"{status} · {state.get('last_result', '')} · {state['coverage']}% · "
                     f"{state['accepted']} · {state['retries']}"),
    }


# -- about ------------------------------------------------------------------------------

PROJECT_URL = "https://github.com/agcarbajo/galaxy-companion"


def about_comments(device, settings):
    """The description under the name, before the system summary."""
    text = _("Hardware settings for the {device}.").format(device=device.name)
    if settings.get_boolean("official-device-image"):
        text += "\n\n" + _("The picture on Home is Samsung's official one for this device, downloaded once from Samsung.")
    return text


def about_credits(device):
    """(section, [people]) in the About window; a person is "name url" or a name."""
    credits = [(_("Original port creator"), ["@agcarbajo https://github.com/agcarbajo"])]
    port = device.port
    if port.get("name"):
        credits.append((_("Hardware enablement"),
                        [port["name"] + (" " + port["website"] if port.get("website") else "")]))
    credits.append((_("Official device pictures"), ["JeyKul https://github.com/JeyKul"]))
    if device.has("spen-remote"):
        credits.append((_("Air pointer inspiration"), ["PenMouse S — Jakub J (@jojczak)"]))
    return credits


def about_links(device):
    """(title, url) extra links in the About window."""
    return [(_("PenMouse S on GitHub"), "https://github.com/jojczak/PenMouseS")] if device.has("spen-remote") else []


def debug_info(device, state, summary_text):
    """The troubleshooting text both windows offer to copy or save."""
    import os

    from . import VERSION

    profile = device.profile_path or "none (generic device)"
    return summary_text + "\n\n" + (
        f"Application version: {VERSION}\n"
        f"Device: {device.name} ({device.id})\n"
        f"Device profile: {profile}\n"
        f"Features: {', '.join(sorted(device.features)) or 'none'}\n"
        f"Kernel: {os.uname().release}\n"
        f"S Pen: {state.pen_state}\n"
        f"Orientation: {state.pen_orientation}\n"
        f"Battery: {state.pen_battery}\n"
        f"Cover keyboard: {state.keyboard_model or 'not reported'}\n"
        f"Remapping: {'available' if state.remapping_available else 'unavailable'}\n"
        f"S Pen button actions: {'available' if state.button_actions_available else 'unavailable'}"
        f"\nHaptics: {'available' if state.haptics_available else 'unavailable'}"
    )
