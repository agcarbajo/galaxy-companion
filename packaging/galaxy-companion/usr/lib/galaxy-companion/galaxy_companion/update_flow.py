# SPDX-License-Identifier: MIT
"""System updates as the Updates page runs them, for both front ends.

The flow holds everything the page shows (the card's heading, the buttons,
the progress, the log, the release notes) and calls `on_change(flow)` when it
changes; the front end draws it.  Questions go to the front end too: it asks
the user with a dialog and calls back (`start`, `verify_local`, `restart`,
`remove_previous`).  All disk changes run in privileged helpers through
polkit; work runs on threads and comes back through the GLib main loop.
"""
import json
import subprocess
import threading
import time
from pathlib import Path

from gi.repository import GLib

from . import update_bundle as bundle
from . import update_core
from . import update_monitor
from .device import current as current_device
from .i18n import _

HELPER = "/usr/libexec/galaxy-companion-update"
LOG_LINES = 150
STEPS = ("Download", "Verify", "Prepare", "Ready")
STAGE_TITLES = {"preflight": "Checking the tablet…", "copy": "Copying the selected ZIP…",
                "download": "Downloading the update…", "verify": "Verifying the build…",
                "dependencies": "Preparing packages…", "ready": "Ready to install"}
STAGE_STEP = {"preflight": -1, "copy": 0, "download": 0, "verify": 1, "dependencies": 2, "ready": 4}
STAGE_DETAILS = {"preflight": "Checking power, storage and compatibility.",
                 "verify": "Checking integrity and extracting the update.",
                 "dependencies": "Downloading any required packages. This may take a few minutes."}
REPAIR_ERRORS = {
    "unknown": "The current version could not be found on GitHub because this installation has no recorded version.",
    "missing": "The current version could not be found on GitHub as a downloadable update for reinstallation.",
    "network": "Couldn't check the current version on GitHub. Check your connection and try again.",
}


def size_label(value):
    if value >= 1024**3:
        return f"{value / 1024**3:.2f} GB"
    return f"{value / 1024**2:.1f} MB"


def status():
    return update_core.status()


def step_names():
    return [_(name) for name in STEPS]


class UpdateFlow:
    """What the Updates page shows, and the steps behind its buttons.

    Front ends implement three callbacks:
      on_change(flow)                 redraw from the attributes below
      on_confirm(args, label)         ask "prepare/reinstall?", then call start(args)
      on_message(title, body)         an error to show in a dialog
    """

    def __init__(self, on_change, on_confirm, on_message):
        self.on_change = on_change
        self.on_confirm = on_confirm
        self.on_message = on_message
        self.busy = False
        self.checked = False
        self.latest = None
        self.repair_tag = None
        self.repair_pending = False
        self.stage = None
        self._transfer_start = None
        self.last_line = ""
        # the card
        self.title = _("System updates")
        self.description = _("Keep your tablet up to date.")
        self.icon = "update"          # update, ok, warning, offline, info
        self.spinning = False
        self.release = ""             # tag, file or "" (hidden)
        self.notes = ""               # Markdown of the candidate build; "" hides it
        self.installed_tag = bundle.current().get("tag") or ""
        self.installed_notes = _("Check for updates to load this build's release notes.")
        self.installed_notes_markdown = False
        self._installed_notes_tag = None
        self._installed_notes_loading = None
        # progress
        self.progress_visible = False
        self.phase = ""
        self.fraction = 0.0
        self.indeterminate = False
        self.progress_text = ""
        self.transfer = ""
        self.step = -1                # index of the current step in STEPS
        # log
        self.log = []
        self.details_visible = False
        self.details_expanded = False
        # buttons
        self.check_visible = self.check_sensitive = True
        self.install_visible = self.install_sensitive = False
        self.restart_visible = self.restart_sensitive = False
        self.cancel_visible = self.cancel_sensitive = False
        self.local_sensitive = True
        self.previous_system = current_device().updates.get("previous_system", {})
        self.previous_available = False
        self.previous_bytes = 0
        self.previous_subtitle = ""
        self.previous_sensitive = False
        self.load_previous(notify=False)
        self.refresh(notify=False)
        self.restore_status(notify=False)

    def _changed(self):
        self.on_change(self)

    # -- state ----------------------------------------------------------------------

    def hero(self, title, description, icon="update", spinning=False):
        self.title = _(title)
        self.description = _(description) if description else ""
        self.icon = icon
        self.spinning = spinning

    def refresh(self, notify=True):
        ready = status().get("state") == "ready"
        available = bool(self.latest) and bundle.release_state(self.latest) in ("newer", "unknown")
        self.check_visible = not ready and not self.busy
        self.check_sensitive = not self.busy
        self.install_visible = available and not ready and not self.busy
        self.install_sensitive = available and not self.busy and not ready
        self.local_sensitive = not self.busy and not ready
        self.restart_visible = ready
        self.cancel_visible = ready
        self.restart_sensitive = not self.busy
        self.cancel_sensitive = not self.busy
        self.previous_sensitive = not self.busy and not ready
        if notify:
            self._changed()

    def restore_status(self, notify=True):
        state = status()
        if state.get("state") == "ready":
            self.progress({"stage": "ready", "completed": 1, "total": 1}, notify=False)
            self.hero("Ready to restart", "Save your work. The update will install when you restart.", "ok")
            self.release = state.get("tag", "")
        elif state.get("state") == "failed":
            self.hero("The update did not complete", "Open the technical details to see what happened.", "warning")
            self.line(state.get("error", ""), notify=False)
        elif state.get("state") == "complete":
            self.hero("Update installed", "Your tablet is ready to use.", "ok")
        if notify:
            self._changed()

    def shown(self):
        """The page became visible: check once, unless something is pending."""
        self.load_previous()
        if not self.checked and not self.busy and status().get("state") not in ("ready", "failed"):
            self.check()

    # -- previous installation -----------------------------------------------------

    def load_previous(self, notify=True):
        try:
            file = Path(self.previous_system["status_file"])
            info = json.loads(file.read_text())
            available = bool(info.get("available")) and Path(self.previous_system["helper"]).is_file()
            self.previous_bytes = max(0, int(info.get("bytes", 0)))
        except (KeyError, OSError, ValueError, TypeError):
            available = False
        self.previous_available = available
        if available:
            self.previous_subtitle = _(
                "Previous installation: {size}. Automatically removed after seven days of healthy use."
            ).format(size=size_label(self.previous_bytes))
        self.previous_sensitive = not self.busy
        if notify:
            self._changed()

    def previous_question(self):
        """(heading, body) of the confirmation before removing it."""
        return (_("Remove the previous installation?"), _(
            "This frees {size} and removes the option to return to the previous Ubuntu installation. "
            "Your current system and home folder are preserved.").format(size=size_label(self.previous_bytes)))

    def remove_previous(self):
        if self.busy:
            return
        self.busy = True
        self.refresh(notify=False)
        self.previous_sensitive = False
        self._changed()

        def worker():
            try:
                subprocess.run(["pkexec", self.previous_system["helper"], "--cleanup"],
                               capture_output=True, text=True, check=True)
                error = None
            except Exception as exc:
                error = str(exc)
            GLib.idle_add(self._previous_removed, error)
        threading.Thread(target=worker, daemon=True).start()

    def _previous_removed(self, error):
        self.busy = False
        self.refresh(notify=False)
        self.load_previous(notify=False)
        self._changed()
        if error:
            self.on_message(_("Could not remove the previous installation"), error)
        return False

    # -- release notes of the installed build ----------------------------------------

    def _load_installed_notes(self, latest):
        tag = bundle.current().get("tag")
        if not tag:
            self.installed_notes, self.installed_notes_markdown = _("Version not recorded by this build"), False
            return
        if latest and latest.get("tag") == tag:
            self._installed_notes_ready(tag, latest.get("notes", ""), None)
            return
        if self._installed_notes_tag == tag or self._installed_notes_loading == tag:
            return
        self._installed_notes_loading = tag
        self.installed_notes, self.installed_notes_markdown = _("Loading release notes…"), False

        def worker():
            try:
                notes, error = bundle.release_notes(tag), None
            except Exception as exc:
                notes, error = "", str(exc)
            GLib.idle_add(self._installed_notes_ready, tag, notes, error)
        threading.Thread(target=worker, daemon=True).start()

    def _installed_notes_ready(self, tag, notes, error):
        self._installed_notes_loading = None
        if tag != bundle.current().get("tag"):
            return False
        if error:
            self.installed_notes = _("Couldn't load this build's release notes. Check again to retry.")
            self.installed_notes_markdown = False
        elif notes:
            self._installed_notes_tag = tag
            self.installed_notes, self.installed_notes_markdown = notes, True
        else:
            self._installed_notes_tag = tag
            self.installed_notes = _("No release notes were published for this build.")
            self.installed_notes_markdown = False
        self._changed()
        return False

    # -- check -------------------------------------------------------------------------

    def check(self):
        if self.busy or self.repair_pending:
            return
        self.checked = True
        self.busy = True
        self.progress_visible = False
        self.refresh(notify=False)
        self.hero("Checking for updates…", "Looking for the latest build on GitHub.", spinning=True)
        self._changed()

        def worker():
            try:
                latest, error = bundle.release(), None
            except Exception as exc:
                latest, error = None, str(exc)
            GLib.idle_add(self.checked_result, latest, error)
        threading.Thread(target=worker, daemon=True).start()

    def checked_result(self, latest, error):
        self.checked = True
        self.busy = False
        self.latest = latest
        self.refresh(notify=False)
        if error:
            self.hero("Couldn't check for updates", "Check your connection and try again.", "offline")
            self.line(error, notify=False)
        elif bundle.release_state(latest) == "unsupported":
            self.hero("Unable to determine update availability",
                      "This build or the published release has no compatible update information.", "info")
        elif bundle.release_state(latest) == "older":
            self.hero("Your build is newer", "The latest GitHub release is older than your installed build.", "ok")
        elif bundle.release_state(latest) == "unknown":
            self.hero("Installed version not identified",
                      "A published build is available, but it cannot be compared with this installation. "
                      "Review its release notes.")
        elif latest["tag"] == bundle.current().get("tag"):
            self.hero("You are up to date", "You're running the latest published build.", "ok")
        else:
            self.hero("A new build is available", None)
        self.release = ""
        if latest:
            update_monitor.record(latest)
            self.release = latest["tag"] + ("  ·  " + size_label(latest["size"]) if latest.get("size") else "")
        # The installed build owns its own notes. Candidate notes belong only
        # to the upper update card, including an unidentifiable installation.
        candidate = latest and bundle.release_state(latest) in ("newer", "unknown")
        self.notes = latest.get("notes", "") if candidate else ""
        self._load_installed_notes(latest)
        self._changed()
        return False

    # -- reinstall the current build ------------------------------------------------------

    def request_repair(self):
        if self.busy or self.repair_pending or status().get("state") == "ready":
            return
        self.repair_pending = True
        tag = bundle.current().get("tag")
        if not tag:
            self.repair_result(None, "unknown")
            return

        def worker():
            try:
                info = bundle.release(tag)
                error = None if info.get("supports_updates") and info.get("url") and info.get("tag") == tag else "missing"
            except Exception as exc:
                # Only a missing release means it was not found; network errors
                # should invite retry instead of claiming the release is absent.
                error = "missing" if getattr(exc, "code", None) == 404 or isinstance(exc, ValueError) else "network"
            GLib.idle_add(self.repair_result, tag, error)
        threading.Thread(target=worker, daemon=True).start()

    def repair_result(self, tag, error):
        self.repair_pending = False
        if error:
            self.on_message(_("Unable to reinstall"), _(REPAIR_ERRORS[error]))
        else:
            self.repair_tag = tag
            self.on_confirm(["--repair"], tag)
        return False

    # -- a local ZIP ------------------------------------------------------------------------

    def verify_local(self, path):
        self.busy = True
        self.refresh(notify=False)
        self.hero("Verifying the build…", str(path), spinning=True)
        self._changed()

        def worker():
            # Hash and read the manifest off the main loop: a release ZIP is
            # over a gigabyte.  The digest is what the user confirms.
            try:
                file = Path(path)
                if file.is_symlink() or not file.is_file():
                    raise ValueError("Select a regular build ZIP")
                manifest = bundle.inspect(path)
                digest, error = bundle.sha256(path), None
            except Exception as exc:
                manifest, digest, error = None, None, str(exc)
            GLib.idle_add(self._local_verified, path, manifest, digest, error)
        threading.Thread(target=worker, daemon=True).start()

    def _local_verified(self, path, manifest, digest, error):
        self.busy = False
        self.refresh(notify=False)
        self.spinning = False
        if error:
            self.hero("The update did not complete", "Open the technical details to see what happened.", "warning")
            self.line(error, notify=False)
            self.details_expanded = True
            self._changed()
        else:
            self._changed()
            label = str(path) + "\n\nSHA-256: " + digest
            if manifest.get("update_kind") == "distribution":
                label += "\n\n" + _("This ZIP upgrades the Ubuntu release. The previous system root is retained for recovery.")
            self.on_confirm(["--zip", path, "--trust-local-sha256", digest], label)
        return False

    # -- confirmation texts ------------------------------------------------------------------

    @staticmethod
    def confirm_question(args, label):
        """(heading, body, accept label) for on_confirm's dialog."""
        repair = args == ["--repair"]
        return (_("Reinstall the current version?" if repair else "Prepare system update?"),
                str(label) + "\n\n" + _("Below 20% battery, connect the charger. Installation happens after "
                                       "restart. Only install local ZIPs from a trusted build of this port."),
                _("Reinstall" if repair else "Prepare update"))

    @staticmethod
    def restart_question():
        return (_("Restart and install?"), _(
            "Save your work. Below 20% battery, keep the charger connected. Do not turn off the tablet during installation."),
            _("Restart and install"))

    def install_latest(self):
        """The Download update button: confirm, then prepare the latest build."""
        if self.latest:
            self.on_confirm(["--latest"], self.latest["tag"])

    # -- prepare (or cancel) through the privileged helper -------------------------------------

    def start(self, args):
        if self.busy:
            return
        self.busy = True
        self.stage = None
        self.last_line = ""
        self.refresh(notify=False)
        if args and args[0] == "--zip":
            self.release = Path(args[1]).name
            self.notes = ""
        elif args == ["--repair"]:
            self.release = self.repair_tag or ""
            self.notes = ""
        self.log = []
        self.hero("Preparing your update", "You can install it once everything is ready.", spinning=True)
        if args != ["--cancel"]:
            self.progress({"stage": "preflight"}, notify=False)
        else:
            self.hero("Cancelling prepared update…", "Removing the prepared download.", spinning=True)
        self._changed()

        def worker():
            try:
                process = subprocess.Popen(["pkexec", HELPER, "--progress-json", *args],
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                for line in process.stdout:
                    GLib.idle_add(self.line, line.rstrip())
                ok = process.wait() == 0
            except Exception as error:
                GLib.idle_add(self.line, str(error))
                ok = False
            GLib.idle_add(self.finished, ok)
        threading.Thread(target=worker, daemon=True).start()

    def progress(self, event, notify=True):
        stage = event.get("stage")
        if stage not in STAGE_TITLES:
            return False
        if stage != self.stage:
            self._transfer_start = time.monotonic()
        self.stage = stage
        self.progress_visible = True
        self.phase = _(STAGE_TITLES[stage])
        self.step = STAGE_STEP[stage]
        done, total = event.get("completed"), event.get("total")
        definite = isinstance(done, (int, float)) and isinstance(total, (int, float)) and total > 0
        if definite:
            self.indeterminate = False
            self.fraction = max(0.0, min(1.0, done / total))
            self.progress_text = _("Ready") if stage == "ready" else f"{self.fraction:.0%}"
            if stage in ("copy", "download"):
                text = _("{done} of {total}").format(done=size_label(done), total=size_label(total))
                elapsed = time.monotonic() - self._transfer_start
                if elapsed > 1 and done > 0:
                    rate = done / elapsed
                    remaining = max(0, round((total - done) / rate))
                    text += "  ·  " + size_label(rate) + "/s"
                    if remaining > 0:
                        text += "  ·  " + (_("About {minutes} min left").format(minutes=max(1, round(remaining / 60)))
                                           if remaining >= 60 else _("Less than a minute left"))
                self.transfer = text
            else:
                self.transfer = _("Everything is prepared. Installation happens after restart.")
        else:
            self.indeterminate = True
            self.fraction = 0.0
            self.progress_text = _("Working…")
            self.transfer = _(STAGE_DETAILS.get(stage, "Working…"))
        if notify:
            self._changed()
        return False

    def line(self, text, notify=True):
        try:
            event = json.loads(text)
        except (ValueError, TypeError):
            event = None
        if isinstance(event, dict) and event.get("event") == "progress":
            return self.progress(event, notify)
        if not text:
            return False
        self.last_line = text
        self.details_visible = True
        self.log.append(text)
        del self.log[:-LOG_LINES]
        if notify:
            self._changed()
        return False

    def finished(self, ok):
        self.busy = False
        self.refresh(notify=False)
        if not ok:
            self.hero("The update was not prepared",
                      "Your tablet has not restarted. Check the details and try again.", "warning")
            self.phase = _("Preparation stopped")
            self.indeterminate = False
            self.progress_text = _("Stopped")
            self.transfer = self.last_line[:300]
            self.details_expanded = True
        elif status().get("state") == "idle":
            self.progress_visible = False
            self.hero("Prepared update cancelled", "You can choose another build or check again.")
        else:
            self.restore_status(notify=False)
        self._changed()
        return False

    def cancel_prepared(self):
        self.start(["--cancel"])

    def restart(self):
        """Reboot into the prepared update (after the restart question)."""
        completed = subprocess.run(["systemctl", "reboot"], capture_output=True, text=True)
        if completed.returncode:
            self.line(completed.stderr)
