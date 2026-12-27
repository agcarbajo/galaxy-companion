# SPDX-License-Identifier: MIT
"""The USB Gadgets page (usb_gadget)."""
from gi.repository import Adw, Gio, GLib, Gtk

from . import usb_gadget
from .i18n import _


class UsbGadgetPage(Adw.PreferencesPage):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.set_margin_top(18)
        self.set_margin_bottom(18)
        self.rows = {}
        self.updating = False

        status = Adw.PreferencesGroup(title=_("Connection"))
        self.link = Adw.ActionRow(title="USB")
        self.link.add_prefix(Gtk.Image.new_from_icon_name("drive-removable-media-symbolic"))
        status.add(self.link)
        self.add(status)

        profiles = Adw.PreferencesGroup(title=_("Profiles"))
        box = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3,
                          column_spacing=6, row_spacing=6)
        for i, (label, _funcs) in enumerate(usb_gadget.PROFILES):
            button = Gtk.Button(label=_(label))
            button.add_css_class("pill")
            button.connect("clicked", lambda _b, i=i: self.client.use_profile(i))
            box.append(button)
        profiles.add(box)
        self.add(profiles)

        self.functions = Adw.PreferencesGroup(title=_("Functions"), description=_(
            "The computer sees the device re-plugged on every change."))
        self.add(self.functions)

        disk = Adw.PreferencesGroup(title=_("Disk image"))
        self.disk_row = Adw.ActionRow()
        self.cdrom = Gtk.Switch(valign=Gtk.Align.CENTER, active=True)
        cd = Adw.ActionRow(title=_("As CD-ROM"), subtitle=_("Read-only optical drive (for ISOs)"))
        cd.add_suffix(self.cdrom)
        cd.set_activatable_widget(self.cdrom)
        pick = Gtk.Button(label=_("Choose…"), valign=Gtk.Align.CENTER)
        pick.connect("clicked", self._choose)
        self.eject = Gtk.Button(icon_name="media-eject-symbolic", valign=Gtk.Align.CENTER,
                                tooltip_text=_("Eject"))
        self.eject.add_css_class("flat")
        self.eject.connect("clicked", lambda *_a: self.client.eject())
        self.disk_row.add_suffix(pick)
        self.disk_row.add_suffix(self.eject)
        disk.add(self.disk_row)
        disk.add(cd)
        self.add(disk)

        self.client = usb_gadget.Client(self._changed, self._error)

    def _error(self, text):
        dialog = Adw.MessageDialog(transient_for=self.window, modal=True, heading=_("USB Gadgets"), body=text)
        dialog.add_response("ok", _("OK"))
        dialog.present()

    def _changed(self):
        self.updating = True
        for name, label, subtitle, icon, enabled in self.client.functions():
            row = self.rows.get(name)
            if not row:
                row = Adw.SwitchRow(title=label, subtitle=subtitle)
                row.add_prefix(Gtk.Image.new_from_icon_name(icon))
                row.connect("notify::active", self._toggled, name)
                self.functions.add(row)
                self.rows[name] = row
            row.set_active(enabled)
        self.updating = False
        self.link.set_subtitle(usb_gadget.link_text(self.client.state))
        title, subtitle = usb_gadget.storage_text(self.client.state)
        self.disk_row.set_title(title)
        self.disk_row.set_subtitle(subtitle)
        self.eject.set_sensitive(bool((self.client.state or {}).get("storage")))

    def _toggled(self, row, _pspec, name):
        if not self.updating:
            self.client.toggle(name, row.get_active())

    def _choose(self, *_args):
        dialog = Gtk.FileDialog(title=_("Disk image to share"))
        images = Gtk.FileFilter(name=_("Disk images"))
        for pattern in ("*.iso", "*.img", "*.raw", "*.bin"):
            images.add_pattern(pattern)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(images)
        dialog.set_filters(filters)

        def picked(source, result):
            try:
                chosen = source.open_finish(result)
            except GLib.Error:
                return
            if chosen and chosen.get_path():
                self.client.share(chosen.get_path(), self.cdrom.get_active())
        dialog.open(self.window, None, picked)
