# SPDX-License-Identifier: MIT
"""Galaxy Companion for KDE Plasma: a Kirigami front end.

It is the same application as the GNOME one: the pages, what they show and
what they do come from the shared galaxy_companion modules (see bridge.py);
this front end only draws them with Kirigami.  The hardware service, the
S Pen pairing service and every setting are shared too.
"""

import os
import sys

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine

from . import bridge

APP_ID = "io.github.agcarbajo.GalaxyCompanion"
# Kept for code that imported them from here.
ART_DIR = bridge.ART_DIR
SCHEMA = bridge.SCHEMA


def main():
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "org.kde.desktop")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("Galaxy Companion")
    app.setOrganizationDomain("agcarbajo.github.io")
    app.setDesktopFileName(APP_ID + ".KDE")
    app.setWindowIcon(QIcon.fromTheme(APP_ID, QIcon.fromTheme("input-tablet")))
    pump = bridge.pump_glib(app)  # noqa: F841  (kept alive with the app)

    settings = bridge.Settings()
    hardware = bridge.Hardware()
    objects = {
        "companionSettings": settings,
        "hardware": hardware,
        "catalogue": bridge.Catalogue(settings, hardware),
        "appUpdate": bridge.AppUpdate(app),
        "systemUpdate": bridge.SystemUpdate(),
        "dualBoot": bridge.DualBoot(),
        "fingerprint": bridge.Fingerprint(),
        "led": bridge.Led(settings),
        "chargeLimit": bridge.ChargeLimit(),
        "stockFirmware": bridge.StockFirmware(),
        "pacmanUpdate": bridge.PacmanUpdate(),
        "usbGadget": bridge.UsbGadget(),
        "sleepOptions": bridge.SleepOptions(),
        "keyboardReport": bridge.KeyboardReport(),
    }
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    for name, value in objects.items():
        context.setContextProperty(name, value)
    # --page NAME opens that page first (also GALAXY_COMPANION_PAGE, as the GNOME app)
    page = os.environ.get("GALAXY_COMPANION_PAGE", "home")
    if "--page" in sys.argv[1:-1]:
        page = sys.argv[sys.argv.index("--page") + 1]
    context.setContextProperty("startPage", page)
    engine.load(QUrl.fromLocalFile(os.path.join(os.path.dirname(__file__), "qml", "Main.qml")))
    if not engine.rootObjects():
        return 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
