# SPDX-License-Identifier: MIT
"""Shared-system fingerprint settings, not a separate biometric store."""
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from .fingerprint import FingerprintManager
from .fingerprint_state import FINGERS, MAX_PRINTS
from .i18n import _
from .page_models import FINGER_NAMES, finger_label, fingerprint_error, fingerprint_operation  # noqa: F401


class FingerprintPage(Adw.PreferencesPage):
    def __init__(self, window):
        super().__init__(margin_top=18, margin_bottom=18)
        self.window = window
        self.manager = FingerprintManager(self.updated, self.finished)
        self.prints = []
        self.loaded = False
        self.rows = []
        self.finger_rows = {}
        self.delete_buttons = []
        self.matched_finger = None
        self.closing = False
        self.last_line = None
        self.choosing = False
        self.match_css = Gtk.CssProvider()
        self.match_css.load_from_data(b"row.fingerprint-match { background-color: alpha(@success_color, 0.14); box-shadow: inset 4px 0 @success_color; }")
        Gtk.StyleContext.add_provider_for_display(window.get_display(), self.match_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        intro = Adw.PreferencesGroup(title=_("Fingerprint"))
        link = Gtk.Label(xalign=0, wrap=True, use_markup=True)
        link.set_markup(_("You can also manage these settings from <a href=\"ubuntu-settings\">Ubuntu Settings</a>."))
        link.connect("activate-link", self.open_settings)
        intro.add(link)
        self.add(intro)

        self.saved = Adw.PreferencesGroup(title=_("Saved fingerprints"))
        self.add_button = Gtk.Button(label=_("Add fingerprint"), css_classes=["suggested-action"], valign=Gtk.Align.CENTER, sensitive=False)
        self.add_button.connect("clicked", self.choose_finger)
        self.saved.set_header_suffix(self.add_button)
        self.add(self.saved)

        scan = Adw.PreferencesGroup()
        self.scan_group = scan
        row = Adw.ActionRow(title=_("Test fingerprints"))
        self.scan_button = Gtk.Button(label=_("Test"), valign=Gtk.Align.CENTER, sensitive=False)
        self.scan_button.connect("clicked", lambda _button: self.begin("scan"))
        row.add_suffix(self.scan_button)
        scan.add(row)
        self.add(scan)

        self.operation = Adw.PreferencesGroup(title=_("Reader"))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=12)
        self.symbol = Gtk.Image(icon_name="auth-fingerprint-symbolic", pixel_size=48)
        box.append(self.symbol)
        self.status = Gtk.Label(label=_("Ready"), wrap=True, css_classes=["title-3"])
        box.append(self.status)
        self.feedback = Gtk.Label(label=_("Add a fingerprint or start a test."), wrap=True, justify=Gtk.Justification.CENTER)
        box.append(self.feedback)
        self.progress = Gtk.ProgressBar(show_text=True, visible=False)
        box.append(self.progress)
        self.samples = Gtk.Label(wrap=True, css_classes=["dim-label"], visible=False)
        box.append(self.samples)
        self.cancel_button = Gtk.Button(label=_("Cancel"), halign=Gtk.Align.CENTER, visible=False)
        self.cancel_button.connect("clicked", lambda _b: self.cancel())
        box.append(self.cancel_button)
        self.operation.add(box)
        self.add(self.operation)

        diagnostics = Adw.PreferencesGroup()
        expander = Adw.ExpanderRow(title=_("Diagnostics"), subtitle=_("Results are saved even when an operation is cancelled."))
        self.log = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                top_margin=8, bottom_margin=8, left_margin=8, right_margin=8)
        scroll = Gtk.ScrolledWindow(min_content_height=120, max_content_height=180, propagate_natural_height=True,
                                   hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_child(self.log)
        expander.add_row(scroll)
        diagnostics.add(expander)
        self.add(diagnostics)
        self.connect("map", lambda _page: self.refresh())
        window.connect("notify::is-active", lambda *_args: self.refresh() if window.is_active() and self.get_mapped() else None)
        self.session_bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.lock_subscription = self.session_bus.signal_subscribe(
            "org.gnome.ScreenSaver", "org.gnome.ScreenSaver", "ActiveChanged", "/org/gnome/ScreenSaver",
            None, Gio.DBusSignalFlags.NONE, self.lock_changed)

    @property
    def running(self):
        return self.manager.running

    def lock_changed(self, _bus, _sender, _path, _interface, _signal, params):
        if params.unpack()[0]:
            self.cancel()

    def refresh(self):
        if not self.running and not self.closing and not self.choosing:
            self.manager.start("list")

    def set_controls(self):
        busy = self.running
        self.add_button.set_sensitive(self.loaded and not busy and len(self.prints) < MAX_PRINTS)
        self.scan_button.set_sensitive(self.loaded and not busy and bool(self.prints))
        for button in self.delete_buttons:
            button.set_sensitive(not busy)

    def render_prints(self):
        for row in self.rows:
            self.saved.remove(row)
        self.rows = []
        self.finger_rows = {}
        self.delete_buttons = []
        self.saved.set_description(_("{count} of {maximum} fingerprints registered").format(count=len(self.prints), maximum=MAX_PRINTS))
        if not self.prints:
            row = Adw.ActionRow(title=_("No fingerprints yet"), subtitle=_("Add a finger to use fingerprint login in Ubuntu."))
            row.add_prefix(Gtk.Image(icon_name="auth-fingerprint-symbolic"))
            self.saved.add(row)
            self.rows.append(row)
        for finger in self.prints:
            row = Adw.ActionRow(title=finger_label(finger))
            row.add_prefix(Gtk.Image(icon_name="auth-fingerprint-symbolic"))
            matched = Gtk.Image(icon_name="emblem-ok-symbolic", tooltip_text=_("Fingerprint recognized"), css_classes=["success"], visible=False)
            row.add_suffix(matched)
            remove = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text=_("Delete {finger}").format(finger=finger_label(finger)), valign=Gtk.Align.CENTER, css_classes=["flat"])
            remove.connect("clicked", self.confirm_delete, finger)
            row.add_suffix(remove)
            self.saved.add(row)
            self.rows.append(row)
            self.finger_rows[finger] = (row, matched)
            self.delete_buttons.append(remove)
        self.highlight_match()
        self.set_controls()

    def highlight_match(self):
        for finger, (row, indicator) in self.finger_rows.items():
            matched = finger == self.matched_finger
            indicator.set_visible(matched)
            if matched:
                row.add_css_class("fingerprint-match")
            else:
                row.remove_css_class("fingerprint-match")

    def choose_finger(self, _button):
        self.choosing = True
        chooser = Adw.Window(transient_for=self.window, modal=True, title=_("Add fingerprint"), default_width=400, default_height=560)
        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(Adw.HeaderBar())
        choices = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"],
                              margin_start=16, margin_end=16, margin_top=16, margin_bottom=16)
        for finger in FINGERS:
            if finger in self.prints:
                continue
            row = Adw.ActionRow(title=finger_label(finger), activatable=True)
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            row.connect("activated", self.finger_chosen, chooser, finger)
            choices.append(row)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_child(choices)
        toolbar.set_content(scroll)
        chooser.set_content(toolbar)
        chooser.connect("close-request", lambda _window: (setattr(self, "choosing", False), False)[1])
        chooser.present()

    def finger_chosen(self, _row, chooser, finger):
        self.begin("enroll", finger)
        chooser.close()

    def confirm_delete(self, _button, finger):
        self.choosing = True
        dialog = Adw.MessageDialog(transient_for=self.window, modal=True,
            heading=_("Delete {finger}?").format(finger=finger_label(finger)),
            body=_("This removes this fingerprint from Companion and Ubuntu login. Your other fingerprints and password are not changed."))
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("delete", _("Delete"))
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        def respond(_dialog, response):
            if response == "delete":
                self.begin("delete", finger)
            self.choosing = False
        dialog.connect("response", respond)
        dialog.present()

    def begin(self, mode, finger=None):
        if self.running:
            return
        self.log.get_buffer().set_text("")
        self.last_line = None
        self.matched_finger = None
        self.highlight_match()
        self.manager.start(mode, finger)
        self.set_controls()

    def cancel(self):
        self.manager.stop()

    def updated(self, state):
        if state["mode"] == "list":
            self.set_controls()
            return
        shown = fingerprint_operation(state, self.running)
        # Keep guidance/progress/Cancel on screen during enrollment, including
        # narrow portrait windows, instead of below the entire saved list.
        self.saved.set_visible(not shown["hide_lists"])
        self.scan_group.set_visible(not shown["hide_lists"])
        self.cancel_button.set_visible(shown["cancel_visible"])
        self.cancel_button.set_sensitive(shown["cancel_sensitive"])
        self.set_controls()
        self.progress.set_visible(shown["enrolling"])
        self.samples.set_visible(shown["enrolling"])
        self.progress.set_fraction(shown["fraction"])
        self.progress.set_text(shown["progress_text"])
        self.samples.set_label(shown["samples"])
        self.status.set_label(shown["title"])
        if state["status"] == "matched":
            self.matched_finger = shown["matched"]
            self.highlight_match()
        self.feedback.set_label(shown["text"])
        self.feedback.set_visible(bool(shown["text"]))
        for css in ("error", "success"):
            self.feedback.remove_css_class(css)
            self.status.remove_css_class(css)
        if shown["feedback_tone"]:
            self.feedback.add_css_class(shown["feedback_tone"])
        if shown["tone"]:
            self.status.add_css_class(shown["tone"])
        self.symbol.set_from_icon_name({"ok": "emblem-ok-symbolic", "warning": "dialog-warning-symbolic"}.get(
            shown["icon"], "auth-fingerprint-symbolic"))
        if shown["log_line"] != self.last_line:
            self.last_line = shown["log_line"]
            buffer = self.log.get_buffer()
            buffer.insert(buffer.get_end_iter(), shown["log_line"] + "\n")

    @staticmethod
    def error_text(error):
        return fingerprint_error(error)

    def finished(self, state):
        self.cancel_button.set_visible(False)
        self.saved.set_visible(True)
        self.scan_group.set_visible(True)
        if state["mode"] == "list":
            if state["status"] == "listed":
                self.prints = state["prints"]
                self.loaded = True
                self.render_prints()
            else:
                self.loaded = False
                self.saved.set_description(self.error_text(state.get("error")))
        elif self.manager.log_path:
            buffer = self.log.get_buffer()
            buffer.insert(buffer.get_end_iter(), self.manager.log_path + "\n")
        self.set_controls()
        if self.closing:
            self.window.close()
        elif state["mode"] != "list":
            self.refresh()

    def open_settings(self, _label, _uri):
        self.feedback.set_visible(True)
        if self.running:
            self.feedback.set_label(_("Finish or cancel the current operation before opening Ubuntu Settings."))
            return True
        try:
            app = Gio.DesktopAppInfo.new("gnome-users-panel.desktop")
            if app is None:
                app = Gio.AppInfo.create_from_commandline("gnome-control-center system users", None, Gio.AppInfoCreateFlags.NONE)
            app.launch([], Gdk.Display.get_default().get_app_launch_context())
        except GLib.Error:
            self.feedback.set_label(_("Could not open Ubuntu Settings."))
        return True

    def dispose(self):
        Gtk.StyleContext.remove_provider_for_display(self.window.get_display(), self.match_css)
        if self.lock_subscription:
            self.session_bus.signal_unsubscribe(self.lock_subscription)
            self.lock_subscription = 0
