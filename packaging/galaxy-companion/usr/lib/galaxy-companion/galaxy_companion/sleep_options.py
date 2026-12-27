# SPDX-License-Identifier: MIT
"""What the device does while it sleeps, where the port offers a choice.

- Lock the screen when the device goes to sleep: the desktop's own setting
  (Plasma: kscreenlockerrc LockOnResume; GNOME: lock-enabled), per user, no root.
  Off, closing the cover suspends a few seconds sooner.
- Wi-Fi while asleep (profile `sleep.wifi_config`, a shell-style file the port's
  sleep hook reads): "off" saves battery, "wow" stays connected and wakes the
  device for incoming messages. Written by the privileged helper.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import device

HELPER = "/usr/libexec/galaxy-companion-sleep"
WIFI_MODES = ("off", "wow")


def config(dev=None):
    dev = dev or device.current()
    return dev.sleep if dev.has("sleep-options") else {}


def available(dev=None):
    return bool(config(dev))


def has_wifi(dev=None):
    return bool(config(dev).get("wifi_config"))


# -- Wi-Fi while asleep ------------------------------------------------------------

def wifi_mode(dev=None):
    path = config(dev).get("wifi_config")
    try:
        text = Path(path).read_text() if path else ""
    except OSError:
        text = ""
    match = re.search(r"^\s*WIFI_IN_SLEEP=(\w+)", text, re.M)
    return match.group(1) if match and match.group(1) in WIFI_MODES else "off"


def write_wifi_mode(mode, dev=None):
    """Root side: set WIFI_IN_SLEEP, keeping the rest of the file."""
    if mode not in WIFI_MODES:
        raise ValueError(mode)
    path = Path(config(dev)["wifi_config"])
    try:
        lines = path.read_text().splitlines()
    except OSError:
        lines = []
    lines = [l for l in lines if not re.match(r"^\s*WIFI_IN_SLEEP=", l)] + [f"WIFI_IN_SLEEP={mode}"]
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text("\n".join(lines) + "\n")
    os.chmod(temp, 0o644)
    os.replace(temp, path)


def request_wifi(mode, on_done):
    from gi.repository import Gio, GLib
    try:
        process = Gio.Subprocess.new(["pkexec", HELPER, "wifi", mode], Gio.SubprocessFlags.STDERR_SILENCE)
    except GLib.Error:
        on_done(False)
        return

    def finished(process, result):
        try:
            process.wait_check_finish(result)
        except GLib.Error:
            on_done(False)
            return
        on_done(True)
    process.wait_check_async(None, finished)


# -- lock the screen on sleep --------------------------------------------------------

def _desktop():
    current = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    if "KDE" in current:
        return "kde"
    if "GNOME" in current:
        return "gnome"
    return ""


def lock_on_sleep():
    if _desktop() == "kde":
        tool = shutil.which("kreadconfig6")
        if tool:
            out = subprocess.run([tool, "--file", "kscreenlockerrc", "--group", "Daemon",
                                  "--key", "LockOnResume", "--default", "true"],
                                 capture_output=True, text=True).stdout.strip()
            return out != "false"
    if _desktop() == "gnome":
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.screensaver", "lock-enabled"],
                             capture_output=True, text=True).stdout.strip()
        return out != "false"
    return True


def set_lock_on_sleep(on):
    value = "true" if on else "false"
    if _desktop() == "kde" and shutil.which("kwriteconfig6"):
        subprocess.run(["kwriteconfig6", "--file", "kscreenlockerrc", "--group", "Daemon",
                        "--key", "LockOnResume", "--type", "bool", value], check=False)
        # The screen locker reads its configuration again when told so
        subprocess.run(["dbus-send", "--session", "--type=signal", "/ScreenSaver",
                        "org.kde.screensaver.configure"], check=False)
        return True
    if _desktop() == "gnome":
        for key in ("lock-enabled", "ubuntu-lock-on-suspend"):
            subprocess.run(["gsettings", "set", "org.gnome.desktop.screensaver", key, value],
                           check=False, stderr=subprocess.DEVNULL)
        return True
    return False
