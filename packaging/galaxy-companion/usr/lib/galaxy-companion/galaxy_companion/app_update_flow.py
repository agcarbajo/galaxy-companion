# SPDX-License-Identifier: MIT
"""Galaxy Companion's own update, as the home page offers it, for both front
ends: check, download, install, restart.

The flow holds what the row shows (`subtitle`, `busy`, and the button's
`label` and `suggested`) and calls `on_change` whenever that changes; the
front end draws it and calls `activate()` when the button is pressed.  Work
runs on a thread and comes back through the GLib main loop.
"""
import threading

from gi.repository import Gio, GLib

from . import app_update
from .i18n import _

SCHEDULE_HELPER = "/usr/libexec/galaxy-companion-update-schedule"


def schedule_weekly_checks():
    """Arm the weekly check timer after the setting is turned on."""
    try:
        Gio.Subprocess.new([SCHEDULE_HELPER], Gio.SubprocessFlags.NONE)
    except GLib.Error:
        pass


class AppUpdateFlow:
    def __init__(self, on_change, on_quit=None, command="galaxy-companion"):
        self.on_change = on_change
        self.on_quit = on_quit
        self.command = command  # what Restart starts again
        self.busy = False
        self.info = None
        self.subtitle = ""
        self.label = ""
        self.suggested = False
        self._action = None
        self._idle(app_update.installed())

    # -- what the row shows ------------------------------------------------------

    def _changed(self):
        self.on_change(self)

    def _button(self, label, action, suggested=False):
        self.label, self._action, self.suggested = label, action, suggested

    def _working(self, subtitle):
        self.busy = True
        self.subtitle = subtitle
        self._changed()

    def _idle(self, version, subtitle=None):
        self.busy = False
        self.subtitle = subtitle or _("Version {version}").format(version=app_update.shown_version(version))
        self._button(_("Check for Updates"), self.check)

    def activate(self):
        if not self.busy and self._action is not None:
            self._action()

    # -- steps -----------------------------------------------------------------------

    @staticmethod
    def _background(work, finished):
        def worker():
            try:
                result, error = work(), None
            except Exception as exc:  # network, TLS, malformed release
                result, error = None, str(exc)
            GLib.idle_add(finished, result, error)
        threading.Thread(target=worker, daemon=True).start()

    def check(self):
        self._working(_("Checking for updates…"))
        self._background(lambda: (app_update.check(), app_update.installed()), self._checked)

    def checked(self, info, available):
        """A result from elsewhere (the weekly check); ignored while busy."""
        if not self.busy:
            self._checked(((info, available), app_update.installed()), None)

    def _checked(self, result, error):
        self.busy = False
        if error:
            self._idle(app_update.installed(), _("Couldn't check for updates"))
        else:
            (info, available), installed = result
            if available:
                self.info = info
                self.subtitle = _("Version {version} is available").format(version=info["version"])
                self._button(_("Update"), self.download, suggested=True)
            elif info is None:     # a pacman port: Companion updates with the system
                self._idle(installed, _("Version {version} · Updates with the system").format(
                    version=app_update.shown_version(installed)))
            else:
                self._idle(installed, _("Version {version} · Up to date").format(
                    version=app_update.shown_version(installed)))
        self._changed()
        return False

    def download(self):
        info = self.info
        self._working(_("Downloading version {version}…").format(version=info["version"]))
        self._background(lambda: app_update.download(info), self._downloaded)

    def _downloaded(self, path, error):
        if error:
            self.busy = False
            self.subtitle = _("Couldn't download the update")
            self._button(_("Try Again"), self.download, suggested=True)
            self._changed()
            return False
        self._working(_("Installing version {version}…").format(version=self.info["version"]))
        self._background(lambda: app_update.install(path, self.info["sha256"]), self._installed)
        return False

    def _installed(self, result, error):
        self.busy = False
        ok, message = result if result else (False, error)
        if not ok:
            self.subtitle = (_("The update was cancelled") if message == "cancelled"
                             else _("Couldn't install the update"))
            self._button(_("Try Again"), self.download, suggested=True)
        else:
            self.subtitle = _("Version {version} is installed. Restart Galaxy Companion to use it.").format(
                version=self.info["version"])
            self._button(_("Restart"), self.restart, suggested=True)
        self._changed()
        return False

    def restart(self):
        # The session backend runs the old code until it restarts too.
        for argv in (["systemctl", "--user", "try-restart", "galaxy-companion-hardware.service"],
                     ["sh", "-c", "sleep 1; exec " + self.command]):
            try:
                Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE)
            except GLib.Error:
                pass
        if self.on_quit is not None:
            self.on_quit()
