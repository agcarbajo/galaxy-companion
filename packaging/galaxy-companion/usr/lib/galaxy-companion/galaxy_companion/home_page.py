# SPDX-License-Identifier: MIT
"""Home page: which device this is, and updates of Galaxy Companion itself."""

from gi.repository import Adw, Gio, Gtk

from .app_update_flow import AppUpdateFlow, schedule_weekly_checks
from . import device_image
from . import page_models
from . import system_summary
from . import update_bundle
from .i18n import _

FORM_FACTOR_ICONS = {
    "tablet": "galaxy-companion-tablet",
    "phone": "galaxy-companion-phone",
    "foldable": "galaxy-companion-foldable",
}


def info_row(title, value):
    row = Adw.ActionRow(title=title)
    # One line while it fits; a long SoC name wraps instead of widening the row.
    label = Gtk.Label(label=value, selectable=True, wrap=True, natural_wrap_mode=Gtk.NaturalWrapMode.NONE,
                      xalign=1, justify=Gtk.Justification.RIGHT, css_classes=["dim-label"])
    row.add_suffix(label)
    return row


class HomePage(Adw.PreferencesPage):
    # 330 px source; the icon it replaces is 160
    IMAGE_SIZE = 220

    def __init__(self, window):
        super().__init__()
        self.window = window
        device = window.device
        self.set_margin_top(18)
        self.set_margin_bottom(18)

        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.CENTER)
        icon = Gtk.Image(icon_name=FORM_FACTOR_ICONS.get(device.form_factor, FORM_FACTOR_ICONS["phone"]),
                         pixel_size=160, margin_bottom=12)
        icon.update_property([Gtk.AccessibleProperty.LABEL], [{
            "tablet": _("Tablet"), "phone": _("Phone"), "foldable": _("Foldable"),
        }.get(device.form_factor, _("Phone"))])
        self.hero_icon = icon
        hero.append(icon)
        self._show_device_image(window, device)
        hero.append(Gtk.Label(label=device.name, wrap=True, justify=Gtk.Justification.CENTER,
                              css_classes=["title-1"]))
        if device.model:
            hero.append(Gtk.Label(label=device.model, css_classes=["title-4", "dim-label"]))
        top = Adw.PreferencesGroup()
        top.add(hero)
        self.add(top)

        details = Adw.PreferencesGroup()
        unknown = _("Unknown")
        details.add(info_row(_("Processor"), system_summary.processor() or unknown))
        details.add(info_row(_("Memory"), system_summary.marketed_memory(system_summary.memory_kib()) or unknown))
        system = system_summary.os_release().get("PRETTY_NAME")
        if system:
            details.add(info_row(_("System"), system))
        self.add(details)

        updates = Adw.PreferencesGroup()
        self.update_row = Adw.ActionRow(title="Galaxy Companion")
        self.update_spinner = Gtk.Spinner(valign=Gtk.Align.CENTER, visible=False)
        self.update_button = Gtk.Button(valign=Gtk.Align.CENTER)
        self.update_button.connect("clicked", lambda _button: self.flow.activate())
        self.update_row.add_suffix(self.update_spinner)
        self.update_row.add_suffix(self.update_button)
        updates.add(self.update_row)
        # On a port with system updates the switch lives on that page and
        # covers both; elsewhere this is the only place it can be turned on.
        if not update_bundle.supported():
            weekly = Adw.SwitchRow(title=_("Check for updates weekly"),
                                   subtitle=_("Notify me when a new version of Galaxy Companion is available."))
            window.settings.bind("weekly-update-checks", weekly, "active", Gio.SettingsBindFlags.DEFAULT)
            weekly.connect("notify::active", self._weekly_changed)
            updates.add(weekly)
        self.add(updates)
        self.flow = AppUpdateFlow(self._render, on_quit=lambda: window.get_application().quit())
        self._render(self.flow)

    def _show_device_image(self, window, device):
        """Samsung's picture of this device in place of the generic icon."""
        device_image.load(device, window.settings, self._set_device_image)

    def _set_device_image(self, path):
        icon = self.hero_icon
        parent = icon.get_parent()
        if parent is None:
            return False
        picture = Gtk.Picture.new_for_filename(str(path))
        picture.set_content_fit(Gtk.ContentFit.CONTAIN)
        picture.set_can_shrink(True)
        picture.set_size_request(self.IMAGE_SIZE, self.IMAGE_SIZE)
        picture.set_margin_bottom(12)
        picture.update_property([Gtk.AccessibleProperty.LABEL], [self.window.device.name])
        parent.insert_child_after(picture, icon)
        parent.remove(icon)
        self.hero_icon = picture
        return False

    def show_empty_note(self):
        """Explain an otherwise lonely home page: there is nothing else to show."""
        self.add(Adw.PreferencesGroup(description=page_models.empty_note(self.window.device)))

    # -- Galaxy Companion updates (app_update_flow decides, this draws) --------

    @property
    def busy(self):
        return self.flow.busy

    def _render(self, flow):
        self.update_row.set_subtitle(flow.subtitle)
        self.update_spinner.set_visible(flow.busy)
        self.update_spinner.set_spinning(flow.busy)
        self.update_button.set_visible(not flow.busy)
        self.update_button.set_label(flow.label)
        self.update_button.set_css_classes(["suggested-action"] if flow.suggested else [])

    def checked(self, info, available):
        """A result from elsewhere (the weekly check); ignored while busy."""
        self.flow.checked(info, available)

    def _weekly_changed(self, row, *_args):
        if row.get_active():
            schedule_weekly_checks()
        elif self.window.get_application():
            self.window.get_application().withdraw_notification("app-update")
