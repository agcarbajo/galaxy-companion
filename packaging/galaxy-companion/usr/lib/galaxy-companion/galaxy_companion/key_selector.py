# SPDX-License-Identifier: MIT
"""Graphical evdev key chooser used by the simulated-key action."""

from gi.repository import Adw, Gdk, Gtk

from .i18n import _
from .keys import KEY_NAMES, KEY_ROWS, MODIFIERS, chord_label, evdev_code, join_chord, parse_chord, split_chord  # noqa: F401  (re-exported)


MODIFIER_KEYVALS = {
    Gdk.KEY_Control_L: 29,
    Gdk.KEY_Control_R: 29,
    Gdk.KEY_Shift_L: 42,
    Gdk.KEY_Shift_R: 42,
    Gdk.KEY_Alt_L: 56,
    Gdk.KEY_Meta_L: 125,
    Gdk.KEY_Meta_R: 125,
    Gdk.KEY_Super_L: 125,
    Gdk.KEY_Super_R: 125,
    Gdk.KEY_ISO_Level3_Shift: 100,
}


class KeyChooser(Adw.Window):
    """Pick one key or shortcut graphically, or capture a physical key press."""

    def __init__(self, parent, current, selected):
        super().__init__(transient_for=parent, modal=True, title=_("Simulate a key"))
        self.set_default_size(900, 610)
        self._selected = selected
        self._modifiers, self._key = split_chord(current)
        self._modifier_buttons = {}
        self._key_buttons = {}

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(Adw.HeaderBar())
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        content.set_margin_top(16)
        content.set_margin_bottom(16)
        content.set_margin_start(16)
        content.set_margin_end(16)

        hint = Adw.ActionRow(
            title=_("Choose a key on screen or press it on a physical keyboard"),
            subtitle=_("Toggle modifiers, choose a key if needed, then save the combination."),
        )
        hint.add_prefix(Gtk.Image(icon_name="input-keyboard-symbolic"))
        content.append(hint)

        keyboard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        keyboard.set_halign(Gtk.Align.CENTER)
        for row_definition in KEY_ROWS:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
            row.set_halign(Gtk.Align.CENTER)
            for label, code in row_definition:
                button = Gtk.ToggleButton(label=_(label))
                button.add_css_class("keyboard-key")
                button.set_size_request(self._key_width(label), 42)
                if code in MODIFIERS:
                    button.set_active(code in self._modifiers)
                    button.connect("toggled", self._modifier_toggled, code)
                    self._modifier_buttons[code] = button
                else:
                    button.set_active(code == self._key)
                    button.connect("clicked", self._screen_key, code)
                    self._key_buttons[code] = button
                row.append(button)
            keyboard.append(row)

        scroll = Gtk.ScrolledWindow(
            vexpand=True,
            hscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
            vscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
        )
        scroll.set_child(keyboard)
        content.append(scroll)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self.current_label = Gtk.Label(
            label=_("No key selected"), css_classes=["accent", "title-2"],
            hexpand=True, halign=Gtk.Align.START, wrap=True,
        )
        footer.append(self.current_label)
        save = Gtk.Button(label=_("Save"), css_classes=["suggested-action"], valign=Gtk.Align.CENTER)
        save.connect("clicked", self._save)
        footer.append(save)
        content.append(footer)
        self._show_pending()
        toolbar.set_content(content)
        self.set_content(toolbar)

        controller = Gtk.EventControllerKey.new()
        controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        controller.connect("key-pressed", self._physical_key)
        self.add_controller(controller)

    @staticmethod
    def _key_width(label):
        if label in {"Space"}:
            return 220
        if len(label) >= 7:
            return 82
        if len(label) >= 4:
            return 66
        return 48

    def _modifier_toggled(self, button, code):
        if button.get_active():
            self._modifiers.add(code)
        else:
            self._modifiers.discard(code)
        self._show_pending()

    def _show_pending(self):
        self.current_label.set_label(chord_label(join_chord(self._modifiers, self._key)))

    def _set_key(self, code):
        previous = self._key_buttons.get(self._key)
        if previous is not None and self._key != code:
            previous.set_active(False)
        self._key = code
        button = self._key_buttons.get(code)
        if button is not None:
            button.set_active(True)
        self._show_pending()

    def _screen_key(self, _button, code):
        self._set_key(code)

    def _physical_key(self, _controller, keyval, keycode, state):
        modifier = MODIFIER_KEYVALS.get(keyval)
        if modifier is not None:
            button = self._modifier_buttons.get(modifier)
            if button is not None:
                button.set_active(not button.get_active())
            return True

        code = evdev_code(keycode)
        if code is None:
            return False
        self._set_key(code)
        return True

    def _save(self, _button):
        chord = join_chord(self._modifiers, self._key)
        if chord:
            self._selected(chord)
            self.close()
