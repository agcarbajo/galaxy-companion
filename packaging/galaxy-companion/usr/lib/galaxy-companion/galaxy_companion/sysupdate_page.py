# SPDX-License-Identifier: MIT
"""The System updates page: the whole system through pacman (Arch ports)."""
from gi.repository import Adw, Gio, GLib, Gtk

from . import pacman_update
from .i18n import _

def _button_row(title):
    """A row that acts as a button; ActionRow before libadwaita 1.6."""
    if hasattr(Adw, "ButtonRow"):
        return Adw.ButtonRow(title=title)
    return Adw.ActionRow(title=title, activatable=True)


class SystemUpdatesPage(Adw.PreferencesPage):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.set_margin_top(18)
        self.set_margin_bottom(18)
        self.add(self._pacman_group())

    def _pacman_group(self):
        group = Adw.PreferencesGroup(title=_("System updates"), description=_(
            "The system, the kernel and the device's packages update together through pacman."))
        self.pacman = pacman_update.Flow(self._pacman_changed)
        self.pacman_row = Adw.ActionRow(title=_("Updates"))
        group.add(self.pacman_row)
        self.pacman_check = _button_row(_("Check for updates"))
        self.pacman_check.connect("activated", lambda *_a: self.pacman.check())
        group.add(self.pacman_check)
        self.pacman_install = _button_row(_("Update now"))
        self.pacman_install.connect("activated", lambda *_a: self.pacman.install())
        group.add(self.pacman_install)
        self._pacman_changed()
        self.pacman.check()
        return group

    def _pacman_changed(self):
        flow = self.pacman
        self.pacman_row.set_subtitle(flow.summary)
        self.pacman_check.set_sensitive(not flow.busy)
        self.pacman_install.set_sensitive(not flow.busy and bool(flow.updates))
