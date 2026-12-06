# SPDX-License-Identifier: MIT
"""The Updates page for GNOME: draws update_flow.UpdateFlow and asks its
questions with Adwaita dialogs. All disk changes go through polkit."""
import threading  # noqa: F401  (tests patch update_page.threading.Thread)

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from . import update_bundle as bundle  # noqa: F401  (tests patch update_page.bundle)
from . import update_flow
from .app_update_flow import schedule_weekly_checks
from .release_markdown import markup
from .update_flow import UpdateFlow, size_label  # noqa: F401  (size_label kept importable)
from .i18n import _

ICONS = {"update": "software-update-available-symbolic", "ok": "emblem-ok-symbolic",
         "warning": "dialog-warning-symbolic", "offline": "network-offline-symbolic",
         "info": "dialog-information-symbolic"}


class UpdatePage(Adw.PreferencesPage):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self._hold_id = None
        self._pulse_id = None
        self._mapped_once = False
        self.add_css_class("updates-page")
        self._css = Gtk.CssProvider()
        self._css.load_from_data(b".updates-page .card, .updates-page .boxed-list { box-shadow: none; }")
        Gtk.StyleContext.add_provider_for_display(self.get_display(), self._css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.set_margin_top(18)
        self.set_margin_bottom(18)
        group = Adw.PreferencesGroup()
        self.add(group)
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                       css_classes=["card"], margin_top=2, margin_bottom=2)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      margin_top=28, margin_bottom=24, margin_start=24, margin_end=24)
        hero.append(body)
        group.add(hero)
        self.icon = Gtk.Image(icon_name=ICONS["update"], pixel_size=52,
                              css_classes=["accent"], halign=Gtk.Align.CENTER)
        self.spinner = Gtk.Spinner(width_request=52, height_request=52, halign=Gtk.Align.CENTER)
        self.icon_stack = Gtk.Stack()
        self.icon_stack.add_named(self.icon, "icon")
        self.icon_stack.add_named(self.spinner, "spinner")
        body.append(self.icon_stack)
        self.heading = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, css_classes=["title-1"])
        self.description = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, css_classes=["dim-label"])
        body.append(self.heading)
        body.append(self.description)
        self.release_label = Gtk.Label(wrap=True, css_classes=["accent", "heading"], visible=False)
        body.append(self.release_label)
        actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, halign=Gtk.Align.CENTER)
        body.append(actions)
        self.notes = Adw.ExpanderRow(title=_("What's new"), visible=False)
        self.notes_text = self._notes_label()
        self.notes.add_row(self.notes_text)
        body.append(self.notes)
        self.check = self._button(actions, _("Check for updates"), self._check)
        # Hold the button for three seconds, or Shift-click it, to reinstall the
        # current build: a repair path most people should never stumble on.
        self._check_gesture = Gtk.GestureClick(button=1)
        self._check_gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self._check_gesture.connect("pressed", self._check_pressed)
        self._check_gesture.connect("released", lambda *_: self._cancel_hold())
        self._check_gesture.connect("cancel", lambda *_: self._cancel_hold())
        self.check.add_controller(self._check_gesture)
        motion = Gtk.EventControllerMotion()
        motion.connect("leave", lambda *_: self._cancel_hold())
        self.check.add_controller(motion)
        self.install = self._button(actions, _("Download update"), lambda *_: self.flow.install_latest(), True)
        self.restart = self._button(actions, _("Restart and install"), self._restart, True)
        self.cancel = self._button(actions, _("Cancel prepared update"), lambda *_: self.flow.cancel_prepared())
        actions.reorder_child_after(self.install, None)
        self.progress_group = Adw.PreferencesGroup(visible=False)
        self.add(self.progress_group)
        progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                              margin_top=12, margin_bottom=12)
        self.phase_label = Gtk.Label(xalign=0, wrap=True, css_classes=["heading"])
        self.progress_bar = Gtk.ProgressBar(show_text=True)
        self.transfer_label = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label", "caption"])
        for widget in (self.phase_label, self.progress_bar, self.transfer_label):
            progress_box.append(widget)
        steps = Gtk.Box(spacing=8, homogeneous=True, margin_top=4)
        self.steps = []
        for label in update_flow.step_names():
            step = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            icon = Gtk.Image(icon_name="radio-symbolic")
            step.append(icon)
            step.append(Gtk.Label(label=label, wrap=True, justify=Gtk.Justification.CENTER,
                                  css_classes=["caption"]))
            steps.append(step)
            self.steps.append((step, icon))
        progress_box.append(steps)
        self.progress_group.add(progress_box)

        information = Adw.PreferencesGroup()
        self.add(information)
        self.weekly = Adw.SwitchRow(title=_("Check for updates weekly"),
            subtitle=_("Notify me when a new build is available."))
        settings = getattr(window, "settings", None) or Gio.Settings.new("io.github.agcarbajo.GalaxyCompanion")
        settings.bind("weekly-update-checks", self.weekly, "active", Gio.SettingsBindFlags.DEFAULT)
        self.weekly.connect("notify::active", self._weekly_changed)
        information.add(self.weekly)
        self.version = Adw.ExpanderRow(title=_("Installed build"))
        self.version.add_prefix(Gtk.Image(icon_name="computer-symbolic"))
        information.add(self.version)
        self.installed_notes = self._notes_label()
        self.version.add_row(self.installed_notes)

        other = Adw.PreferencesGroup(title=_("Other installation options"))
        self.add(other)
        row = Adw.ActionRow(title=_("Install from a ZIP"), subtitle=_("Choose a build saved on your tablet."))
        row.add_prefix(Gtk.Image(icon_name="package-x-generic-symbolic"))
        self.local = Gtk.Button(label=_("Choose file…"), valign=Gtk.Align.CENTER)
        self.local.connect("clicked", self._choose)
        row.add_suffix(self.local)
        row.set_activatable_widget(self.local)
        other.add(row)
        self.previous_row = Adw.ActionRow(title=_("Remove previous installation"), visible=False)
        self.previous_row.add_prefix(Gtk.Image(icon_name="user-trash-symbolic"))
        self.previous_remove = Gtk.Button(label=_("Remove…"), valign=Gtk.Align.CENTER,
                                         css_classes=["destructive-action"])
        self.previous_remove.connect("clicked", self._remove_previous)
        self.previous_row.add_suffix(self.previous_remove)
        other.add(self.previous_row)
        details_group = Adw.PreferencesGroup()
        self.add(details_group)
        self.details = Adw.ExpanderRow(title=_("Technical details"), visible=False)
        self.log = Gtk.TextView(editable=False, cursor_visible=False, monospace=True,
            wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=12, right_margin=12, top_margin=12, bottom_margin=12)
        scroll = Gtk.ScrolledWindow(min_content_height=150, max_content_height=200, propagate_natural_height=True)
        scroll.set_child(self.log)
        self.details.add_row(scroll)
        details_group.add(self.details)
        self._shown_log = []
        self.flow = UpdateFlow(self._render, lambda args, label: self._confirm(args, label), self._message)
        self._render(self.flow)
        self.connect("map", self._mapped)
        self.connect("unmap", lambda *_: (self._stop_pulse(), self._cancel_hold()))

    @property
    def busy(self):
        return self.flow.busy

    # -- drawing the flow ---------------------------------------------------------

    def _render(self, flow):
        self.heading.set_text(flow.title)
        self.description.set_text(flow.description)
        self.description.set_visible(bool(flow.description))
        self.icon.set_from_icon_name(ICONS.get(flow.icon, ICONS["update"]))
        self.icon_stack.set_visible_child_name("spinner" if flow.spinning else "icon")
        self.spinner.set_spinning(flow.spinning)
        self.release_label.set_text(flow.release)
        self.release_label.set_visible(bool(flow.release))
        self.notes.set_visible(bool(flow.notes))
        self.notes_text.set_markup(markup(flow.notes) if flow.notes else "")
        self.version.set_subtitle(flow.installed_tag or _("Version not recorded by this build"))
        if flow.installed_notes_markdown:
            self.installed_notes.set_markup(markup(flow.installed_notes))
        else:
            self.installed_notes.set_text(flow.installed_notes)
        for button, visible, sensitive in (
                (self.check, flow.check_visible, flow.check_sensitive),
                (self.install, flow.install_visible, flow.install_sensitive),
                (self.restart, flow.restart_visible, flow.restart_sensitive),
                (self.cancel, flow.cancel_visible, flow.cancel_sensitive)):
            button.set_visible(visible)
            button.set_sensitive(sensitive)
        self.local.set_sensitive(flow.local_sensitive)
        self.previous_row.set_visible(flow.previous_available)
        self.previous_row.set_subtitle(flow.previous_subtitle)
        self.previous_remove.set_sensitive(flow.previous_sensitive)
        self._render_progress(flow)
        self._render_log(flow)
        if hasattr(self.window, "refresh_update_badge"):
            self.window.refresh_update_badge()

    def _render_progress(self, flow):
        self.progress_group.set_visible(flow.progress_visible)
        self.phase_label.set_text(flow.phase)
        for n, (box, icon) in enumerate(self.steps):
            box.set_css_classes(["success"] if n < flow.step else (["accent"] if n == flow.step else ["dim-label"]))
            icon.set_from_icon_name("emblem-ok-symbolic" if n < flow.step else
                                    ("media-playback-start-symbolic" if n == flow.step else "radio-symbolic"))
        self.progress_bar.set_text(flow.progress_text)
        self.transfer_label.set_text(flow.transfer)
        if flow.indeterminate and flow.busy:
            self.progress_bar.set_fraction(0)
            self._start_pulse()
        else:
            self._stop_pulse()
            self.progress_bar.set_fraction(flow.fraction)

    def _render_log(self, flow):
        self.details.set_visible(flow.details_visible)
        if flow.details_expanded:
            self.details.set_expanded(True)
        if flow.log != self._shown_log:
            self.log.get_buffer().set_text("\n".join(flow.log))
            self._shown_log = list(flow.log)

    @staticmethod
    def _notes_label():
        label = Gtk.Label(xalign=0, yalign=0, wrap=True,
            wrap_mode=Pango.WrapMode.WORD_CHAR, selectable=False, hexpand=True,
            max_width_chars=70, margin_top=18, margin_bottom=18,
            margin_start=20, margin_end=20)
        note_style = Pango.AttrList()
        note_style.insert(Pango.attr_scale_new(1.12))
        label.set_attributes(note_style)
        # Let the page scroll the complete notes instead of nesting a short
        # viewport inside the expander. Height follows the wrapped text.
        return label

    def _stop_pulse(self):
        if self._pulse_id is not None:
            GLib.source_remove(self._pulse_id)
            self._pulse_id = None

    def _start_pulse(self):
        if self._pulse_id is None and self.get_mapped():
            def pulse():
                self.progress_bar.pulse()
                return True
            self._pulse_id = GLib.timeout_add(100, pulse)

    # -- the flow's steps, under the names the page has always had -------------------

    def _refresh(self):
        self.flow.refresh()

    def _restore_status(self):
        self.flow.restore_status()

    def _check(self, *_args):
        self.flow.check()

    def _checked(self, latest, error):
        return self.flow.checked_result(latest, error)

    def _progress(self, event):
        result = self.flow.progress(event)
        # A pulse only runs on a visible page; tests and a hidden page still
        # need to know one is wanted.
        if self.flow.indeterminate and self._pulse_id is None:
            self._pulse_id = GLib.timeout_add(100, lambda: (self.progress_bar.pulse(), True)[1])
        return result

    def _line(self, text):
        return self.flow.line(text)

    def _finished(self, ok):
        return self.flow.finished(ok)

    def _start(self, args):
        self.flow.start(args)

    def _request_repair(self):
        self.flow.request_repair()

    def _repair_result(self, tag, error):
        return self.flow.repair_result(tag, error)

    def _mapped(self, *_args):
        self.flow.shown()
        if self.flow.busy and self.flow.indeterminate:
            self._start_pulse()

    def _weekly_changed(self, row, *_args):
        # User service is unprivileged. Disabling leaves the periodic timer
        # inert through GSettings, and removes a notification already shown.
        app = self.window.get_application()
        if row.get_active():
            schedule_weekly_checks()
        elif app:
            app.withdraw_notification("system-update")

    @staticmethod
    def _button(container, title, callback, primary=False):
        button = Gtk.Button(label=title, css_classes=["pill", "suggested-action"] if primary else ["pill"])
        button.connect("clicked", callback)
        container.append(button)
        return button

    # -- hold to reinstall ---------------------------------------------------------

    def _cancel_hold(self):
        if self._hold_id is not None:
            GLib.source_remove(self._hold_id)
            self._hold_id = None

    def _check_pressed(self, gesture, _count, _x, _y):
        self._cancel_hold()
        if gesture.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self._request_repair()
        else:
            self._hold_id = GLib.timeout_add(3000, self._held_check)

    def _held_check(self):
        self._hold_id = None
        self._check_gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        self._request_repair()
        return False

    # -- questions -----------------------------------------------------------------

    def _message(self, heading, body):
        dialog = Adw.MessageDialog(transient_for=self.window, modal=True, heading=heading, body=body)
        dialog.add_response("close", _("Close"))
        dialog.set_close_response("close")
        dialog.present()

    def _remove_previous(self, *_args):
        if self.flow.busy:
            return
        heading, body = self.flow.previous_question()
        dialog = Adw.MessageDialog(transient_for=self.window, modal=True, heading=heading, body=body)
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("remove", _("Remove previous installation"))
        dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.connect("response", lambda _d, response: self.flow.remove_previous() if response == "remove" else None)
        dialog.present()

    def _choose(self, *_args):
        chooser = Gtk.FileChooserNative(title=_("Choose a build ZIP…"), transient_for=self.window,
            action=Gtk.FileChooserAction.OPEN, accept_label=_("Open"), cancel_label=_("Cancel"))
        file_filter = Gtk.FileFilter()
        file_filter.set_name("ZIP")
        file_filter.add_pattern("*.zip")
        chooser.add_filter(file_filter)
        chooser.connect("response", self._chosen)
        self.chooser = chooser
        chooser.show()

    def _chosen(self, chooser, response):
        path = chooser.get_file().get_path() if response == Gtk.ResponseType.ACCEPT else None
        chooser.destroy()
        if path:
            self.flow.verify_local(path)

    def _confirm(self, args, label):
        heading, body, accept = UpdateFlow.confirm_question(args, label)
        dialog = Adw.MessageDialog(transient_for=self.window, modal=True, heading=heading, body=body)
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("prepare", accept)
        dialog.set_response_appearance("prepare", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, response: self.flow.start(args) if response == "prepare" else None)
        dialog.present()

    def _restart(self, *_args):
        heading, body, accept = UpdateFlow.restart_question()
        dialog = Adw.MessageDialog(transient_for=self.window, modal=True, heading=heading, body=body)
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("restart", accept)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, response: self.flow.restart() if response == "restart" else None)
        dialog.present()
