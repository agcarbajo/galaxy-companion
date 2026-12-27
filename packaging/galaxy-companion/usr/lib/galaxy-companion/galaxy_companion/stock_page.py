# SPDX-License-Identifier: MIT
"""The Stock firmware page: Samsung's firmware for the port's device files."""
from gi.repository import Adw, Gio, GLib, Gtk

from . import stock_firmware
from .i18n import _

def _button_row(title):
    """A row that acts as a button; ActionRow before libadwaita 1.6."""
    if hasattr(Adw, "ButtonRow"):
        return Adw.ButtonRow(title=title)
    return Adw.ActionRow(title=title, activatable=True)


class StockFirmwarePage(Adw.PreferencesPage):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.set_margin_top(18)
        self.set_margin_bottom(18)
        self.add(self._stock_group())

    def _stock_group(self):
        group = Adw.PreferencesGroup(title=_("Stock firmware"), description=_(
            "Some features of this device run Samsung's own software, taken from its stock "
            "firmware. Download it from Samsung, or pick the AP file of a firmware you "
            "downloaded yourself."))
        self.stock = stock_firmware.Flow(self._stock_changed)
        self.stock_row = Adw.ActionRow(title=_("Stock firmware"))
        self.stock_remove = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER,
                                       tooltip_text=_("Remove the downloaded firmware"))
        self.stock_remove.add_css_class("flat")
        self.stock_remove.connect("clicked", lambda *_a: self.stock.remove())
        self.stock_row.add_suffix(self.stock_remove)
        group.add(self.stock_row)
        self.stock_download = _button_row(_("Download from Samsung"))
        self.stock_download.connect("activated", lambda *_a: self.stock.download())
        group.add(self.stock_download)
        self.stock_file = _button_row(_("Use a downloaded file…"))
        self.stock_file.connect("activated", self._stock_pick)
        group.add(self.stock_file)
        self.stock_refresh = _button_row(_("Refresh device files"))
        self.stock_refresh.set_tooltip_text(_("Take the device's files from the stored firmware again, e.g. after an update"))
        self.stock_refresh.connect("activated", lambda *_a: self.stock.refresh())
        group.add(self.stock_refresh)
        self.stock_progress = Gtk.ProgressBar(show_text=True, margin_top=12, visible=False)
        group.add(self.stock_progress)
        self._stock_changed()
        return group

    def _stock_pick(self, *_args):
        dialog = Gtk.FileDialog(title=_("Firmware file (AP_….tar.md5 or the firmware zip)"))
        filters = Gio.ListStore.new(Gtk.FileFilter)
        firmware = Gtk.FileFilter(name=_("Samsung firmware"))
        for pattern in ("*.tar.md5", "*.tar", "*.zip"):
            firmware.add_pattern(pattern)
        filters.append(firmware)
        dialog.set_filters(filters)

        def chosen(source, result):
            try:
                picked = source.open_finish(result)
            except GLib.Error:
                return
            if picked and picked.get_path():
                self.stock.use_file(picked.get_path())
        dialog.open(self.window, None, chosen)

    def _stock_changed(self):
        flow = self.stock
        self.stock_row.set_subtitle(flow.error or (flow.text if flow.busy else flow.summary))
        self.stock_remove.set_visible(flow.stored and not flow.busy)
        self.stock_download.set_sensitive(not flow.busy)
        self.stock_file.set_sensitive(not flow.busy)
        self.stock_refresh.set_visible(flow.stored)
        self.stock_refresh.set_sensitive(not flow.busy)
        self.stock_progress.set_visible(flow.busy)
        if flow.fraction is None:
            self.stock_progress.pulse()
            self.stock_progress.set_text(flow.text)
        else:
            self.stock_progress.set_fraction(flow.fraction)
            self.stock_progress.set_text(flow.text)

