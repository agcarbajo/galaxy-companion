# SPDX-License-Identifier: MIT
from gi.repository import Adw, Gtk
from .i18n import _
from .keyboard_diagnostics import record_report, save_report  # noqa: F401  (save_report re-exported)

def troubleshooting_group(about):
    # Actions go beside Debugging Information, inside Troubleshooting.
    def find_group(widget):
        if isinstance(widget, Adw.ActionRow):
            target = widget.get_action_target_value()
            if widget.get_action_name() == "navigation.push" and target and target.unpack() == "debuginfo":
                parent = widget.get_parent()
                while parent and not isinstance(parent, Adw.PreferencesGroup):
                    parent = parent.get_parent()
                return parent
        child = widget.get_first_child()
        while child:
            group = find_group(child)
            if group is not None:
                return group
            child = child.get_next_sibling()
        return None
    return find_group(about)


def add_to_about(about):
    group = troubleshooting_group(about)
    if group is None:
        return None
    row = Adw.ActionRow(title=_("Save keyboard cover logs…"),
        subtitle=_("Diagnose keyboard and touchpad connection problems."), activatable=True)
    row.add_suffix(Gtk.Image(icon_name="document-save-symbolic"))
    row.connect("activated", lambda *_args: confirm(about))
    group.add(row)
    return row


def message(parent, title, body):
    dialog = Adw.MessageDialog(transient_for=parent, modal=True, heading=title, body=body)
    dialog.add_response("close", _("Close"))
    dialog.present()


def confirm(parent):
    dialog = Adw.MessageDialog(transient_for=parent, modal=True,
        heading=_("Collect keyboard cover logs?"),
        body=_("For 20 seconds after authorization, this test records the cover keyboard’s key presses, releases and repeats, including keys that could reveal what you type. Do not enter passwords or sensitive information. The report is saved locally in your diagnostics folder; nothing is sent automatically."))
    dialog.add_response("cancel", _("Cancel"))
    dialog.add_response("collect", _("Collect logs"))
    dialog.set_response_appearance("collect", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_close_response("cancel")
    dialog.connect("response", lambda _dialog, response: collect(parent) if response == "collect" else None)
    dialog.present()


def collect(parent):
    progress = Adw.Window(transient_for=parent, modal=True, deletable=False,
                         title=_("Collecting keyboard cover logs…"), default_width=440)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16,
                  margin_top=24, margin_bottom=24, margin_start=24, margin_end=24)
    box.append(Gtk.Spinner(spinning=True, height_request=32))
    box.append(Gtk.Label(label=_("Keep the cover connected and try its keyboard and touchpad."),
                         wrap=True, max_width_chars=48))
    progress.set_content(box)
    progress.present()
    capture_label = Gtk.Label(wrap=True, max_width_chars=48)
    box.append(capture_label)

    def capturing():
        capture_label.set_text(_("Recording key presses for 20 seconds. Do not type sensitive information."))

    def finished(text, error):
        progress.close()
        if error:
            message(parent, _("Could not collect keyboard cover logs"), error)
        elif text:
            save(parent, text)
    record_report(capturing, finished)


def save(parent, text):
    try:
        path = save_report(text)
        message(parent, _("Keyboard cover logs saved"), _("Report saved to: {path}").format(path=path)
                + "\n\n" + _("Review the recorded key presses before sharing this report."))
    except OSError as error:
        # Keep the completed report alive so a transient storage error can be retried.
        dialog = Adw.MessageDialog(transient_for=parent, modal=True,
            heading=_("Could not save keyboard cover logs"), body=str(error))
        dialog.add_response("close", _("Close"))
        dialog.add_response("retry", _("Retry"))
        dialog.connect("response", lambda _d, response: save(parent, text) if response == "retry" else None)
        dialog.present()
