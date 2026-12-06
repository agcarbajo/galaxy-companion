# SPDX-License-Identifier: MIT
"""Galaxy Companion for KDE Plasma: a Kirigami front end.

The hardware service, the S Pen pairing service and every setting are the
same as for the GNOME app: this window only reads the hardware state from the
session bus and writes the io.github.agcarbajo.GalaxyCompanion GSettings,
which the services already follow.
"""

import os
import sys
import threading

from gi.repository import Gio, GLib
from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine

from galaxy_companion import actions, device
from galaxy_companion.i18n import _

try:  # the device's official picture, where this version has it
    from galaxy_companion import device_image
except ImportError:
    device_image = None

APP_ID = "io.github.agcarbajo.GalaxyCompanion"
# <prefix>/share/galaxy-companion next to <prefix>/lib/galaxy-companion: the
# S Pen drawings the GNOME app also reads (from a GResource built from them)
ART_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        "..", "..", "..", "share", "galaxy-companion"))
SCHEMA = "io.github.agcarbajo.GalaxyCompanion"
HW_BUS = "io.github.agcarbajo.GalaxyCompanion.Hardware"
HW_PATH = "/io/github/agcarbajo/GalaxyCompanion/Hardware"

# Same rows as the GNOME pen page (window.GESTURES)
GESTURES = (
    ("single-press", "Single press", "Press and release the S Pen button"),
    ("double-press", "Double press", "Press the button twice"),
    ("long-press", "Press and hold", "Keep the button pressed"),
    ("swipe-up", "Swipe up", "Hold the button and move up"),
    ("swipe-down", "Swipe down", "Hold the button and move down"),
    ("swipe-left", "Swipe left", "Hold the button and move left"),
    ("swipe-right", "Swipe right", "Hold the button and move right"),
    ("circle-clockwise", "Clockwise circle", "Draw a clockwise circle in the air"),
    ("circle-counterclockwise", "Counter-clockwise circle", "Draw a counter-clockwise circle"),
)
# Actions that need a target, as the GNOME app stores them in action-targets
TARGET_ACTIONS = {"app", "key", "command"}


class Settings(QObject):
    """GSettings for QML. GLib's default context is pumped from a Qt timer so
    changes made elsewhere (the GNOME app, gsettings) show up here too."""

    changed = Signal(str)

    def __init__(self):
        super().__init__()
        self._s = Gio.Settings.new(SCHEMA)
        self._s.connect("changed", lambda _s, key: self.changed.emit(key))
        self._pump = QTimer(self, interval=250)
        self._pump.timeout.connect(lambda: GLib.MainContext.default().iteration(False))
        self._pump.start()

    @Slot(str, result=bool)
    def getBool(self, key):
        return self._s.get_boolean(key)

    @Slot(str, bool)
    def setBool(self, key, value):
        self._s.set_boolean(key, value)

    @Slot(str, result=int)
    def getInt(self, key):
        return self._s.get_int(key)

    @Slot(str, int)
    def setInt(self, key, value):
        self._s.set_int(key, value)

    @Slot(str, result=str)
    def getString(self, key):
        return self._s.get_string(key)

    @Slot(str, str)
    def setString(self, key, value):
        self._s.set_string(key, value)

    @Slot(str, result=str)
    def target(self, setting):
        return self._s.get_value("action-targets").unpack().get(setting, "")

    @Slot(str, str)
    def setTarget(self, setting, value):
        targets = self._s.get_value("action-targets").unpack()
        if value:
            targets[setting] = value
        else:
            targets.pop(setting, None)
        self._s.set_value("action-targets", GLib.Variant("a{ss}", targets))


class Hardware(QObject):
    """The hardware service's state through a Gio proxy: properties are
    cached and PropertiesChanged arrives through the pumped GLib context."""

    stateChanged = Signal()

    def __init__(self):
        super().__init__()
        self._props = {}
        try:
            self._proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE, None, HW_BUS, HW_PATH, HW_BUS, None)
        except GLib.Error:
            # The service could not be started (it failed, or this device has
            # nothing it drives): keep the window, say so on the home page,
            # and pick the service up if it starts later
            self._proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None,
                HW_BUS, HW_PATH, HW_BUS, None)
        self._proxy.connect("g-properties-changed", lambda *_args: self.refresh())
        # The service may start after us or restart
        self._proxy.connect("notify::g-name-owner", lambda *_args: self.refresh())
        self.refresh()

    @Slot()
    def refresh(self):
        props = {}
        if self._proxy.get_name_owner():
            for name in self._proxy.get_cached_property_names() or []:
                props[name] = self._proxy.get_cached_property(name).unpack()
        if props != self._props:
            self._props = props
            self.stateChanged.emit()

    def _call(self, method, signature, args):
        try:
            result = self._proxy.call_sync(method, GLib.Variant(signature, args),
                                           Gio.DBusCallFlags.NONE, 3000, None)
            return bool(result.unpack()[0])
        except GLib.Error:
            return False

    def _get(self, name, default):
        value = self._props.get(name, default)
        return type(default)(value) if value is not None else default

    available = Property(bool, lambda self: bool(self._props), notify=stateChanged)
    penState = Property(str, lambda self: self._get("PenState", "unavailable"), notify=stateChanged)
    penBattery = Property(int, lambda self: self._get("PenBattery", -1), notify=stateChanged)
    penCharging = Property(bool, lambda self: self._get("PenCharging", False), notify=stateChanged)
    penOrientation = Property(str, lambda self: self._get("PenOrientation", "unknown"),
                              notify=stateChanged)
    bluetoothAvailable = Property(bool, lambda self: self._get("BluetoothAvailable", False),
                                  notify=stateChanged)
    penConnected = Property(bool, lambda self: self._get("PenBluetoothConnected", False),
                            notify=stateChanged)
    penPaired = Property(bool, lambda self: self._get("PenBluetoothPaired", False),
                         notify=stateChanged)
    pairingActive = Property(bool, lambda self: self._get("PenPairingActive", False),
                             notify=stateChanged)
    keyboardPresent = Property(bool, lambda self: self._get("KeyboardPresent", False),
                               notify=stateChanged)
    keyboardName = Property(str, lambda self: self._get("KeyboardName", ""), notify=stateChanged)
    hapticsAvailable = Property(bool, lambda self: self._get("HapticsAvailable", False),
                                notify=stateChanged)

    @Slot(str, result=bool)
    def triggerMapping(self, mapping):
        return self._call("TriggerMapping", "(s)", (mapping,))

    @Slot(int, int)
    def vibrate(self, duration_ms, magnitude):
        self._call("Vibrate", "(uu)", (duration_ms, magnitude))


class Catalogue(QObject):
    """Device profile and action list, translated like the GNOME app."""

    deviceImageChanged = Signal()

    def __init__(self):
        super().__init__()
        self._dev = device.current()
        self._apps = None
        self._image = ""
        self._load_image()

    def _load_image(self):
        """Samsung's picture of this device: from the cache, else downloaded in
        the background as the GNOME home page does; empty keeps the icon."""
        settings = Gio.Settings.new(SCHEMA)
        if device_image is None or (settings.props.settings_schema.has_key("official-device-image")
                                    and not settings.get_boolean("official-device-image")):
            return
        code = device_image.product_code(self._dev)
        path = device_image.cached(self._dev.model, code)
        if path:
            self._image = QUrl.fromLocalFile(str(path)).toString()
            return

        def download():
            try:
                found = device_image.fetch(self._dev.model, code)
            except OSError:
                return
            self._image = QUrl.fromLocalFile(str(found)).toString()
            self.deviceImageChanged.emit()

        threading.Thread(target=download, daemon=True).start()

    @Property(str, notify=deviceImageChanged)
    def deviceImage(self):
        return self._image

    @Property(str, constant=True)
    def deviceName(self):
        return self._dev.name

    @Property(str, constant=True)
    def model(self):
        return getattr(self._dev, "model", "") or ""

    @Property(str, constant=True)
    def formFactor(self):
        return getattr(self._dev, "form_factor", "") or "tablet"

    @Slot(str, result=bool)
    def has(self, feature):
        return self._dev.has(feature)

    @Property("QVariantList", constant=True)
    def penActions(self):
        return [{"id": a.action_id, "label": _(a.label), "icon": a.icon_name,
                 "needsTarget": a.action_id in TARGET_ACTIONS}
                for a in actions.PEN_ACTIONS]

    @Property("QVariantList", constant=True)
    def gestures(self):
        return [{"key": "gesture-" + key, "title": _(title), "subtitle": _(subtitle)}
                for key, title, subtitle in GESTURES]

    @Property("QVariantList", constant=True)
    def applications(self):
        # Built once: every gesture row reads it, and QML reads it often
        if self._apps is None:
            apps = [{"id": a.get_id(), "name": a.get_display_name(),
                     "icon": a.get_icon().to_string() if a.get_icon() else ""}
                    for a in Gio.AppInfo.get_all() if a.should_show() and a.get_id()]
            self._apps = sorted(apps, key=lambda a: a["name"].lower())
        return self._apps

    @Slot(str, result=str)
    def penArt(self, orientation):
        """The GNOME app's drawing of the docked pen for tip-left or
        tip-right, as a file URL; empty for anything else."""
        if orientation not in ("tip-left", "tip-right"):
            return ""
        return QUrl.fromLocalFile(os.path.join(ART_DIR, f"spen-{orientation}.svg")).toString()

    @Slot(str, result=str)
    def tr(self, text):
        return _(text)


def main():
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "org.kde.desktop")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("Galaxy Companion")
    app.setOrganizationDomain("agcarbajo.github.io")
    app.setDesktopFileName(APP_ID + ".KDE")
    app.setWindowIcon(QIcon.fromTheme(APP_ID, QIcon.fromTheme("input-tablet")))

    settings, hardware, catalogue = Settings(), Hardware(), Catalogue()
    engine = QQmlApplicationEngine()
    ctx = engine.rootContext()
    ctx.setContextProperty("companionSettings", settings)
    ctx.setContextProperty("hardware", hardware)
    ctx.setContextProperty("catalogue", catalogue)
    # --page home|pen|haptics opens that page first
    page = "home"
    if "--page" in sys.argv[1:-1]:
        page = sys.argv[sys.argv.index("--page") + 1]
    ctx.setContextProperty("startPage", page)
    engine.load(QUrl.fromLocalFile(os.path.join(os.path.dirname(__file__), "qml", "Main.qml")))
    if not engine.rootObjects():
        return 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
