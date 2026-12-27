# SPDX-License-Identifier: MIT
"""System updates through pacman, for ports that ship as an Arch Linux repo.

A device profile opts in with "updates": {"backend": "pacman", "meta_package": ...}.
Checking needs no root: checkupdates (pacman-contrib) syncs a temporary copy of
the databases.  Installing runs galaxy-companion-pacman-update through pkexec:
a full pacman -Syu (Arch does not support partial upgrades), the meta package
that pulls in everything the device needs, then the port's stock firmware hooks
so new versions find their files.  The same root-side code lives here.
"""
import json
import os
import shutil
import subprocess
import threading

from gi.repository import GLib

from . import device
from .i18n import _, N_

HELPER = "/usr/libexec/galaxy-companion-pacman-update"

STAGE_TITLES = {
    "sync": N_("Checking for updates…"),
    "upgrade": N_("Installing updates…"),
    "device": N_("Making sure the device packages are installed…"),
    "hooks": N_("Taking the device's files from the stock firmware…"),
    "done": N_("Up to date"),
}


def config(dev=None):
    return (dev or device.current()).updates or {}


def available(dev=None):
    return config(dev).get("backend") == "pacman" and bool(shutil.which("pacman"))


def manages_app(dev=None):
    """On a pacman port, Companion itself updates with the system."""
    return available(dev)


def pending():
    """[(name, old, new)] from checkupdates; [] when up to date; None when unknown."""
    if not shutil.which("checkupdates"):
        return None
    try:
        result = subprocess.run(["checkupdates", "--nocolor"], capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode == 2:       # nothing to update
        return []
    if result.returncode != 0:
        return None
    found = []
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[2] == "->":
            found.append((parts[0], parts[1], parts[3]))
    return found


class Flow:
    """What both front ends show: pending updates and a running upgrade."""

    def __init__(self, changed):
        self.changed = changed
        self.busy = False
        self.updates = None          # None: not checked yet
        self.text = ""
        self.error = ""

    @property
    def summary(self):
        if self.error:
            return self.error
        if self.busy:
            return self.text
        if self.updates is None:
            return _("Not checked yet")
        if not self.updates:
            return _("Up to date")
        names = ", ".join(n for n, _o, _n in self.updates[:4])
        more = len(self.updates) - 4
        return (_("{count} updates: {names}").format(count=len(self.updates), names=names)
                + (_(" and {more} more").format(more=more) if more > 0 else ""))

    def check(self):
        if self.busy:
            return
        self.busy, self.error, self.text = True, "", _(STAGE_TITLES["sync"])
        self.changed()

        def worker():
            found = pending()
            GLib.idle_add(self._checked, found)
        threading.Thread(target=worker, daemon=True).start()

    def _checked(self, found):
        self.busy = False
        self.updates = found
        if found is None:
            self.error = _("Couldn't check for updates (is pacman-contrib installed?)")
        self.changed()
        return False

    def install(self):
        if self.busy:
            return
        self.busy, self.error, self.text = True, "", _(STAGE_TITLES["upgrade"])
        self.changed()

        def worker():
            ok = False
            try:
                proc = subprocess.Popen(["pkexec", HELPER, "--progress-json"], stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True)
                for line in proc.stdout:
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    GLib.idle_add(self._event, event)
                ok = proc.wait() == 0
            except OSError as error:
                GLib.idle_add(self._event, {"stage": "error", "message": str(error)})
            GLib.idle_add(self._installed, ok)
        threading.Thread(target=worker, daemon=True).start()

    def _event(self, event):
        stage = event.get("stage")
        if stage == "error":
            self.error = event.get("message") or _("The update did not finish.")
        elif stage in STAGE_TITLES:
            self.text = _(STAGE_TITLES[stage])
            if event.get("message"):
                self.text += "  ·  " + event["message"]
        self.changed()
        return False

    def _installed(self, ok):
        self.busy = False
        if ok:
            self.updates = []
            self.text = _(STAGE_TITLES["done"])
        elif not self.error:
            self.error = _("The update did not finish.")
        self.changed()
        return False


# -- the root side, run by the helper -------------------------------------------

def upgrade(emit):
    cfg = config()
    env = dict(os.environ, LC_ALL="C")
    emit(stage="upgrade")
    proc = subprocess.Popen(["pacman", "-Syu", "--noconfirm"], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, env=env)
    for line in proc.stdout:
        line = line.strip()
        if line.startswith(("upgrading ", "installing ", "::")) or line.startswith("("):
            emit(stage="upgrade", message=line[:120])
    if proc.wait():
        raise RuntimeError(_("pacman -Syu failed"))
    meta = cfg.get("meta_package")
    if meta:
        emit(stage="device", message=meta)
        if subprocess.run(["pacman", "-S", "--needed", "--noconfirm", meta], capture_output=True,
                          env=env).returncode:
            raise RuntimeError(_("{package} could not be installed").format(package=meta))
    from . import stock_firmware
    if stock_firmware.available() and stock_firmware.status():
        stock_firmware.Job(emit).hooks()
    emit(stage="done")
