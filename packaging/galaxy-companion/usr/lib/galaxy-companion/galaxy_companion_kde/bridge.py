# SPDX-License-Identifier: MIT
"""Qt objects that hand the shared Galaxy Companion logic to QML.

Nothing here decides what a page shows: page_models, the flows and the
other galaxy_companion modules do, exactly as for the GNOME app.  These
objects only turn their state into properties QML can bind to, and their
signals into Qt signals.  GLib's main context is pumped from a Qt timer, so
GSettings, D-Bus and the shared modules' GLib.idle_add callbacks all run.
"""
import json
import os

from gi.repository import Gio, GLib
from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication

from galaxy_companion import (VERSION, boot_sets, charge_limit, device, device_image, keyboard_diagnostics,
                              keys, led_rules, page_models, system_summary)
from galaxy_companion.actions import actions_for
from galaxy_companion.app_update_flow import AppUpdateFlow, schedule_weekly_checks
from galaxy_companion.fingerprint import FingerprintManager
from galaxy_companion.fingerprint_state import FINGERS, MAX_PRINTS
from galaxy_companion.hardware import HardwareClient
from galaxy_companion.i18n import _
from galaxy_companion.update_flow import UpdateFlow, step_names

SCHEMA = "io.github.agcarbajo.GalaxyCompanion"
# <prefix>/share/galaxy-companion next to <prefix>/lib/galaxy-companion: the
# S Pen drawings the GNOME app also reads (from a GResource built from them)
ART_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        "..", "..", "..", "share", "galaxy-companion"))
# Breeze-style icons for the pages; page_models decides which pages exist.
PAGE_ICONS = {
    "home": "go-home-symbolic", "pen": "galaxy-companion-spen-symbolic", "keyboard": "input-keyboard-symbolic",
    "haptics": "galaxy-companion-vibration-symbolic", "led": "galaxy-companion-led-symbolic",
    "dualboot": "drive-multidisk-symbolic", "fingerprint": "fingerprint-symbolic",
    "other": "view-more-symbolic", "updates": "update-none-symbolic",
}


def icon_name(gicon, fallback="application-x-executable-symbolic"):
    """A GIcon as a name or path Qt's icon loader understands."""
    if gicon is None:
        return fallback
    if isinstance(gicon, Gio.ThemedIcon):
        names = gicon.get_names()
        return names[0] if names else fallback
    if isinstance(gicon, Gio.FileIcon):
        return QUrl.fromLocalFile(gicon.get_file().get_path()).toString()
    return gicon.to_string() or fallback


def pump_glib(parent):
    """Run GLib's default main context from Qt's loop."""
    context = GLib.MainContext.default()

    def run():
        for _ in range(64):  # bounded: a busy source must not starve Qt
            if not context.iteration(False):
                break
    timer = QTimer(parent, interval=15)
    timer.timeout.connect(run)
    timer.start()
    return timer


class Settings(QObject):
    """GSettings for QML; `changed` carries the key."""

    changed = Signal(str)

    def __init__(self):
        super().__init__()
        self.gsettings = Gio.Settings.new(SCHEMA)
        self.gsettings.connect("changed", lambda _s, key: self.changed.emit(key))

    @Slot(str, result=bool)
    def getBool(self, key):
        return self.gsettings.get_boolean(key)

    @Slot(str, bool)
    def setBool(self, key, value):
        self.gsettings.set_boolean(key, value)

    @Slot(str, result=int)
    def getInt(self, key):
        return self.gsettings.get_int(key)

    @Slot(str, int)
    def setInt(self, key, value):
        self.gsettings.set_int(key, value)

    @Slot(str, result=str)
    def getString(self, key):
        return self.gsettings.get_string(key)

    @Slot(str, str)
    def setString(self, key, value):
        self.gsettings.set_string(key, value)

    @Slot(str)
    def reset(self, key):
        self.gsettings.reset(key)


class Hardware(QObject):
    """The hardware service (galaxy_companion.hardware.HardwareClient)."""

    stateChanged = Signal()

    def __init__(self):
        super().__init__()
        self.client = HardwareClient()
        self.client.connect("state-changed", lambda *_args: self.stateChanged.emit())

    @property
    def state(self):
        return self.client.state

    available = Property(bool, lambda self: self.client.available, notify=stateChanged)
    penState = Property(str, lambda self: self.client.state.pen_state, notify=stateChanged)
    bluetoothAvailable = Property(bool, lambda self: self.client.state.bluetooth_available, notify=stateChanged)
    keyboardPresent = Property(bool, lambda self: self.client.state.keyboard_present, notify=stateChanged)
    keyboardName = Property(str, lambda self: self.client.state.keyboard_name, notify=stateChanged)
    hapticsAvailable = Property(bool, lambda self: self.client.state.haptics_available, notify=stateChanged)

    @Slot(str)
    def triggerMapping(self, mapping):
        self.client.trigger_mapping(mapping)

    @Slot(int, int)
    def vibrate(self, duration_ms, magnitude):
        self.client.vibrate(duration_ms, magnitude)


class Catalogue(QObject):
    """The device, its pages, and the views page_models computes for them."""

    deviceImageChanged = Signal()
    viewsChanged = Signal()

    def __init__(self, settings, hardware):
        super().__init__()
        self._dev = device.current()
        self._settings = settings
        self._hardware = hardware
        self._apps = None
        self._image = ""
        # A view depends on the hardware state and the settings; QML re-reads
        # the views when either changes.
        settings.changed.connect(lambda _key: self.viewsChanged.emit())
        hardware.stateChanged.connect(self.viewsChanged.emit)
        device_image.load(self._dev, settings.gsettings, self._image_ready)

    def _image_ready(self, path):
        self._image = QUrl.fromLocalFile(str(path)).toString()
        self.deviceImageChanged.emit()

    @Slot(str, result=str)
    def tr(self, text):
        return _(text)

    @Slot(str, result=bool)
    def has(self, feature):
        return self._dev.has(feature)

    deviceImage = Property(str, lambda self: self._image, notify=deviceImageChanged)
    deviceName = Property(str, lambda self: self._dev.name, constant=True)
    model = Property(str, lambda self: self._dev.model or "", constant=True)
    formFactor = Property(str, lambda self: self._dev.form_factor or "tablet", constant=True)
    version = Property(str, lambda self: VERSION, constant=True)

    # -- pages ------------------------------------------------------------------

    @Property("QVariantList", constant=True)
    def pages(self):
        return [{"id": name, "title": page_models.page_title(name), "icon": PAGE_ICONS[name]}
                for name in page_models.pages(self._dev)]

    @Property(str, constant=True)
    def emptyNote(self):
        return page_models.empty_note(self._dev) if len(page_models.pages(self._dev)) == 1 else ""

    @Property("QVariantList", constant=True)
    def systemRows(self):
        unknown = _("Unknown")
        rows = [[_("Processor"), system_summary.processor() or unknown],
                [_("Memory"), system_summary.marketed_memory(system_summary.memory_kib()) or unknown]]
        name = system_summary.os_release().get("PRETTY_NAME")
        if name:
            rows.append([_("System"), name])
        return rows

    @Property(bool, constant=True)
    def systemUpdates(self):
        return "updates" in page_models.pages(self._dev)

    # -- actions ------------------------------------------------------------------

    @staticmethod
    def _rows(prefix, rows):
        return [{"key": key, "title": title, "subtitle": subtitle}
                for key, title, subtitle in page_models.action_rows(prefix, rows)]

    gestures = Property("QVariantList", lambda self: self._rows("gesture-", page_models.GESTURES), constant=True)
    keyRows = Property("QVariantList", lambda self: self._rows("key-", page_models.KEYS), constant=True)
    bixbyRows = Property("QVariantList", lambda self: self._rows("bixby-", page_models.BIXBY_GESTURES), constant=True)

    @Slot(str, result="QVariantList")
    def actionsFor(self, setting):
        return [{"id": action.action_id, "label": _(action.label), "icon": action.icon_name}
                for action in actions_for(setting)]

    @Slot(str, result="QVariantMap")
    def actionDisplay(self, setting):
        shown = page_models.action_display(self._settings.gsettings, setting)
        return {"label": shown["label"], "icon": icon_name(shown["gicon"], shown["icon"])}

    @Slot(str, result=str)
    def target(self, setting):
        return page_models.target(self._settings.gsettings, setting)

    @Slot(str, str, str)
    def saveTarget(self, setting, action, value):
        page_models.save_target(self._settings.gsettings, setting, action, value)

    @Property("QVariantList", constant=True)
    def applications(self):
        if self._apps is None:
            self._apps = [{"id": app_id, "name": name, "icon": icon_name(icon)}
                          for app_id, name, icon in page_models.applications()]
        return self._apps

    # -- simulated keys --------------------------------------------------------------

    @Property("QVariantList", constant=True)
    def keyboardLayout(self):
        return [[{"label": _(label), "code": code, "modifier": code in keys.MODIFIERS} for label, code in row]
                for row in keys.KEY_ROWS]

    @Slot(str, result=str)
    def chordLabel(self, value):
        return keys.chord_label(value)

    @Slot("QVariantList", int, result=str)
    def joinChord(self, modifiers, key):
        return keys.join_chord({int(code) for code in modifiers}, key if key > 0 else None)

    @Slot(str, result="QVariantMap")
    def splitChord(self, value):
        modifiers, key = keys.split_chord(value)
        return {"modifiers": sorted(modifiers), "key": key or 0}

    @Slot(int, result=int)
    def evdevCode(self, native_scan_code):
        return keys.evdev_code(native_scan_code) or 0

    @Slot(int, result=bool)
    def isModifier(self, code):
        return code in keys.MODIFIERS

    # -- S Pen -------------------------------------------------------------------------

    @Slot(result="QVariantMap")
    def penView(self):
        state, gsettings = self._hardware.state, self._settings.gsettings
        shown = page_models.pen_status(state, gsettings)
        shown.update(page_models.remote_view(state, gsettings, self._dev))
        return shown

    @Slot(str, result=str)
    def penArt(self, orientation):
        """The GNOME app's drawing of the docked pen, as a file URL."""
        if orientation not in ("tip-left", "tip-right"):
            return ""
        return QUrl.fromLocalFile(os.path.join(ART_DIR, f"spen-{orientation}.svg")).toString()

    # -- cover keyboard ------------------------------------------------------------------

    @Slot(result="QVariantMap")
    def coverView(self):
        return page_models.cover(self._hardware.state, self._settings.gsettings, self._dev)

    @Property("QVariantList", constant=True)
    def compatibleKeyboards(self):
        return [{"name": name, "subtitle": subtitle} for name, subtitle in page_models.compatible_keyboard_rows(self._dev)]

    @Slot()
    def resetKeyMappings(self):
        page_models.reset_key_mappings(self._settings.gsettings)

    @Slot()
    def forgetCover(self):
        page_models.forget_cover(self._settings.gsettings)

    # -- haptics --------------------------------------------------------------------------

    @Property(str, constant=True)
    def hapticsDescription(self):
        return page_models.haptics_description(self._dev)

    @Slot(result=str)
    def hapticsTestSubtitle(self):
        return page_models.haptics_test_subtitle(self._hardware.state)

    @Slot()
    def testVibration(self):
        self._hardware.client.vibrate(page_models.haptics_test_duration(self._settings.gsettings), 65535)

    # -- about -------------------------------------------------------------------------------

    @Slot(result="QVariantMap")
    def about(self):
        summary = system_summary.rows()
        credits = []
        for section, people in page_models.about_credits(self._dev):
            for person in people:
                name, _space, url = person.partition(" http")
                credits.append({"section": section, "name": name, "url": ("http" + url) if url else ""})
        return {
            "comments": page_models.about_comments(self._dev, self._settings.gsettings),
            "summary": [[title, value] for title, value in summary],
            "credits": credits,
            "links": [{"title": title, "url": url} for title, url in page_models.about_links(self._dev)],
            "debug": page_models.debug_info(self._dev, self._hardware.state, system_summary.text(summary)),
            "website": page_models.PROJECT_URL,
            "issues": page_models.PROJECT_URL + "/issues",
        }

    @Slot(str)
    def copyText(self, text):
        QGuiApplication.clipboard().setText(text)


class AppUpdate(QObject):
    """Galaxy Companion's own update row (app_update_flow)."""

    changed = Signal()

    def __init__(self, app):
        super().__init__()
        self.flow = AppUpdateFlow(lambda _flow: self.changed.emit(), on_quit=app.quit,
                                  command="galaxy-companion-kde")

    state = Property("QVariantMap", lambda self: {
        "subtitle": self.flow.subtitle, "busy": self.flow.busy,
        "label": self.flow.label, "suggested": self.flow.suggested}, notify=changed)

    @Slot()
    def activate(self):
        self.flow.activate()

    @Slot(bool)
    def weeklyChanged(self, enabled):
        if enabled:
            schedule_weekly_checks()


class SystemUpdate(QObject):
    """The Updates page (update_flow)."""

    changed = Signal()
    confirmRequested = Signal("QVariantList", str)
    message = Signal(str, str)

    FIELDS = ("busy", "title", "description", "icon", "spinning", "release", "notes", "installed_tag",
              "installed_notes", "installed_notes_markdown", "progress_visible", "phase", "fraction",
              "indeterminate", "progress_text", "transfer", "step", "details_visible", "details_expanded",
              "check_visible", "check_sensitive", "install_visible", "install_sensitive", "restart_visible",
              "restart_sensitive", "cancel_visible", "cancel_sensitive", "local_sensitive",
              "previous_available", "previous_subtitle", "previous_sensitive")

    def __init__(self):
        super().__init__()
        self.flow = UpdateFlow(lambda _flow: self.changed.emit(),
                               lambda args, label: self.confirmRequested.emit(list(args), str(label)),
                               lambda title, body: self.message.emit(title, body))

    @Property("QVariantMap", notify=changed)
    def state(self):
        shown = {name: getattr(self.flow, name) for name in self.FIELDS}
        shown["log"] = "\n".join(self.flow.log)
        return shown

    steps = Property("QVariantList", lambda self: step_names(), constant=True)

    @Slot()
    def shown(self):
        self.flow.shown()

    @Slot()
    def check(self):
        self.flow.check()

    @Slot()
    def installLatest(self):
        self.flow.install_latest()

    @Slot("QVariantList")
    def start(self, args):
        self.flow.start([str(arg) for arg in args])

    @Slot(str)
    def verifyLocal(self, url):
        self.flow.verify_local(QUrl(url).toLocalFile() if url.startswith("file:") else url)

    @Slot()
    def cancelPrepared(self):
        self.flow.cancel_prepared()

    @Slot()
    def requestRepair(self):
        self.flow.request_repair()

    @Slot()
    def restart(self):
        self.flow.restart()

    @Slot()
    def removePrevious(self):
        self.flow.remove_previous()

    @Slot("QVariantList", str, result="QVariantList")
    def confirmQuestion(self, args, label):
        return list(UpdateFlow.confirm_question([str(arg) for arg in args], label))

    @Slot(result="QVariantList")
    def restartQuestion(self):
        return list(UpdateFlow.restart_question())

    @Slot(result="QVariantList")
    def previousQuestion(self):
        return list(self.flow.previous_question())

    @Slot(bool)
    def weeklyChanged(self, enabled):
        if enabled:
            schedule_weekly_checks()


class DualBoot(QObject):
    """The dual-boot page (boot_sets, page_models.boot_view)."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self._view = {"face": "loading", "rows": [], "unknown": False, "storage": None}
        self._noask = False
        self._noask_known = False
        self._progress = ""
        self._switching = False
        self.refresh()

    @Slot()
    def refresh(self):
        boot_sets.read_status(self._status_ready)

    def _status_ready(self, status):
        if "noask" in status:
            self._noask, self._noask_known = bool(status["noask"]), True
        self._view = page_models.boot_view(status)
        if self._view.get("storage"):
            self._view["storage"] = {
                "segments": [{"fraction": f, "part": p} for f, p in self._view["storage"]["segments"]],
                "legend": [{"part": p, "title": t, "detail": d} for p, t, d in self._view["storage"]["legend"]],
                "note": self._view["storage"]["note"]}
        self.changed.emit()
        return False

    @Property("QVariantMap", notify=changed)
    def state(self):
        return {"view": self._view, "noask": self._noask, "noaskKnown": self._noask_known,
                "noaskAvailable": boot_sets.noask_available(), "progress": self._progress,
                "switching": self._switching,
                "partitions": page_models.boot_partitions_note(device.current())}

    @Slot(str)
    def switchTo(self, set_id):
        self._switching = True
        self._progress = _("Writing the boot partitions…")
        self.changed.emit()
        boot_sets.switch(set_id, True, self._switch_progress, self._switch_finished)

    def _switch_progress(self, event):
        self._progress = boot_sets.describe(event)
        self.changed.emit()
        return False

    def _switch_finished(self, ok):
        self._switching = False
        if not ok:
            self._progress = _("It did not finish. Nothing was restarted; check the message above.")
            self.refresh()
        self.changed.emit()
        return False

    @Slot(bool)
    def setNoask(self, enabled):
        # Back from the helper comes what is really in effect, so cancelling
        # the password dialog puts the switch back by itself.
        self._noask_known = False
        self.changed.emit()
        boot_sets.set_noask(enabled, self._noask_settled)

    def _noask_settled(self, enabled):
        self._noask, self._noask_known = bool(enabled), True
        self.changed.emit()
        return False


class Fingerprint(QObject):
    """The fingerprint page (FingerprintManager, page_models' fingerprint view)."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self.manager = FingerprintManager(self._updated, self._finished)
        self._prints = []
        self._loaded = False
        self._listing_error = ""
        self._operation = None
        self._log = []
        self._last_line = None
        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        # Locking the screen stops an operation, on GNOME and on Plasma.
        for name, path in (("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver"),
                           ("org.freedesktop.ScreenSaver", "/ScreenSaver")):
            self._bus.signal_subscribe(name, name, "ActiveChanged", path, None, Gio.DBusSignalFlags.NONE,
                                       self._lock_changed)

    def _lock_changed(self, _bus, _sender, _path, _interface, _signal, params):
        if params.unpack()[0]:
            self.cancel()

    @Property("QVariantMap", notify=changed)
    def state(self):
        running = self.manager.running
        return {
            "running": running, "loaded": self._loaded,
            "prints": [{"finger": finger, "label": page_models.finger_label(finger)} for finger in self._prints],
            "count": _("{count} of {maximum} fingerprints registered").format(
                count=len(self._prints), maximum=MAX_PRINTS),
            "listingError": self._listing_error,
            "canAdd": self._loaded and not running and len(self._prints) < MAX_PRINTS,
            "canTest": self._loaded and not running and bool(self._prints),
            "free": [{"finger": finger, "label": page_models.finger_label(finger)}
                     for finger in FINGERS if finger not in self._prints],
            "operation": self._operation or {},
            "log": "\n".join(self._log),
        }

    @Slot()
    def refresh(self):
        if not self.manager.running:
            self.manager.start("list")

    @Slot(str, str)
    def begin(self, mode, finger):
        if self.manager.running:
            return
        self._log, self._last_line, self._operation = [], None, None
        self.manager.start(mode, finger or None)
        self.changed.emit()

    @Slot()
    def cancel(self):
        self.manager.stop()

    def _updated(self, state):
        if state["mode"] != "list":
            self._operation = page_models.fingerprint_operation(state, self.manager.running)
            line = self._operation["log_line"]
            if line != self._last_line:
                self._last_line = line
                self._log.append(line)
        self.changed.emit()

    def _finished(self, state):
        if state["mode"] == "list":
            if state["status"] == "listed":
                self._prints, self._loaded, self._listing_error = state["prints"], True, ""
            else:
                self._loaded, self._listing_error = False, page_models.fingerprint_error(state.get("error"))
        else:
            if self._operation:
                self._operation = dict(self._operation, cancel_visible=False, hide_lists=False)
            if self.manager.log_path:
                self._log.append(self.manager.log_path)
            self.refresh()
        self.changed.emit()

    @Slot(result=str)
    def deleteQuestion(self):
        return _("This removes this fingerprint from Companion and Ubuntu login. "
                 "Your other fingerprints and password are not changed.")

    @Slot(result=bool)
    def openSettings(self):
        """Plasma's Users page, where fingerprints are managed too."""
        if self.manager.running:
            return False
        for argv in (["systemsettings", "kcm_users"], ["kcmshell6", "kcm_users"]):
            try:
                Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE)
                return True
            except GLib.Error:
                continue
        return False


class Led(QObject):
    """The status LED page (led_rules.RuleList)."""

    changed = Signal()

    def __init__(self, settings):
        super().__init__()
        self._settings = settings
        self.list = led_rules.RuleList(settings.gsettings)
        settings.changed.connect(self._setting_changed)

    def _setting_changed(self, key):
        if key in ("led-rules", "led-advanced", "led-quiet-start", "led-quiet-end"):
            self.list.reload()
            self.changed.emit()

    @Property("QVariantList", notify=changed)
    def rules(self):
        shown = []
        for rule in self.list.rules:
            title, subtitle = self.list.row(rule)
            shown.append(dict(rule, title=title, subtitle=subtitle))
        return shown

    quietHours = Property(str, lambda self: led_rules.quiet_hours(self._settings.gsettings), notify=changed)
    palette = Property("QVariantList", lambda self: [{"color": c, "name": _(n)} for c, n in led_rules.PALETTE],
                       constant=True)
    effects = Property("QVariantList", lambda self: [{"id": k, "label": _(n)} for k, n in led_rules.EFFECTS],
                       constant=True)
    powers = Property("QVariantList", lambda self: [{"id": k, "label": _(n)} for k, n in led_rules.POWER],
                      constant=True)
    intervalRange = Property("QVariantList", lambda self: list(led_rules.COMMAND_INTERVAL), constant=True)

    def _rule(self, rule_id):
        return next((dict(rule) for rule in self.list.rules if rule["id"] == rule_id), None)

    @Slot(str, result="QVariantMap")
    def rule(self, rule_id):
        rule = self._rule(rule_id)
        if rule is None:
            return {}
        index = self.list.index_of(rule)
        return dict(rule, colorName=led_rules.color_name(rule["color"]),
                    canUp=index > 0, canDown=0 <= index < len(self.list.rules) - 1)

    @Slot(str, result="QVariantList")
    def conditions(self, rule_id):
        rule = self._rule(rule_id)
        return [{"id": k, "label": label} for k, label in self.list.conditions(rule)] if rule else []

    @Slot(str, result="QVariantList")
    def apps(self, rule_id):
        return [{"id": k, "name": name} for k, name in led_rules.notification_apps(self._rule(rule_id))]

    @Slot(str, str, "QVariant", result=bool)
    def update(self, rule_id, field, value):
        """Change one field of a rule and save; False when the value is refused."""
        rule = self._rule(rule_id)
        if rule is None:
            return False
        if field == "signal":
            value = str(value).strip()
            if not led_rules.SIGNAL.match(value):
                return False  # letters, digits, - and _ only
        elif field == "command":
            value = str(value).strip()
        elif field == "app":
            app_id = str(value)
            names = dict(led_rules.notification_apps(rule))
            rule["app"], rule["app_name"] = app_id, names.get(app_id, "") if app_id else ""
            self.list.changed(rule)
            return True
        elif field in ("interval",):
            value = int(value)
        elif field == "battery":
            low, high, moved = value
            led_rules.battery_range(rule, low, high, moved)
            self.list.changed(rule)
            return True
        rule[field] = value
        self.list.changed(rule)
        return True

    @Slot(str, bool)
    def toggle(self, rule_id, active):
        rule = self._rule(rule_id)
        if rule is not None:
            self.list.toggle(rule, active)

    @Slot(str, int)
    def move(self, rule_id, step):
        self.list.move({"id": rule_id}, step)

    @Slot(str, int)
    def moveTo(self, rule_id, index):
        self.list.move_to(rule_id, index)

    @Slot(str)
    def remove(self, rule_id):
        self.list.delete({"id": rule_id})

    @Slot(result=str)
    def add(self):
        return self.list.add()["id"]

    @Slot()
    def reset(self):
        self.list.reset()

    @Slot(str)
    def preview(self, rule_id):
        led_rules.preview(self._rule(rule_id) if rule_id else None)

    @Slot(int, result=str)
    def hour(self, value):
        return led_rules.hour(value)

    @Slot(str)
    def copyUsage(self, text):
        QGuiApplication.clipboard().setText(text)


class ChargeLimit(QObject):
    """The battery charge limit (charge_limit)."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self._error = ""

    @Property("QVariantMap", notify=changed)
    def state(self):
        current = charge_limit.load()
        level = charge_limit.battery_level()
        subtitle = self._error or (_("The battery is at {percent} %").format(percent=level) if level is not None else "")
        return {"available": charge_limit.available(), "enabled": current["enabled"],
                "limit": current["limit"], "subtitle": subtitle, "levels": list(charge_limit.levels())}

    @Slot(bool, int)
    def request(self, enabled, limit):
        def done(ok):
            self._error = "" if ok else _("Couldn't change the charge limit")
            self.changed.emit()
        charge_limit.request(enabled, limit, done)


class KeyboardReport(QObject):
    """Save keyboard cover logs (keyboard_diagnostics)."""

    capturing = Signal()
    finished = Signal(str, str)  # saved path or "", error or ""

    @Slot()
    def collect(self):
        def done(text, error):
            if error:
                self.finished.emit("", error)
            elif text:
                self._save(text)
            else:
                self.finished.emit("", "")  # authorization dismissed
        keyboard_diagnostics.record_report(lambda: self.capturing.emit(), done)

    def _save(self, text):
        try:
            self.finished.emit(str(keyboard_diagnostics.save_report(text)), "")
        except OSError as error:
            self.finished.emit("", str(error))

    @Slot(str, result=str)
    def saveDebugInfo(self, text):
        """The About page's debugging information, saved like the cover logs."""
        try:
            return str(keyboard_diagnostics.save_report(json.dumps({"debug_info": text}, ensure_ascii=False,
                                                                   indent=2) + "\n"))
        except OSError as error:
            return "error: " + str(error)
