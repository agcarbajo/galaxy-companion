# SPDX-License-Identifier: MIT
"""Simulated-key chords: evdev codes joined by "+", as action-targets stores
them, and the on-screen keyboard both key choosers draw."""

from .i18n import _

MODIFIERS = {
    29: "Ctrl",
    42: "Shift",
    56: "Alt",
    100: "AltGr",
    125: "Super",
}

KEY_ROWS = (
    (("Esc", 1), ("F1", 59), ("F2", 60), ("F3", 61), ("F4", 62),
     ("F5", 63), ("F6", 64), ("F7", 65), ("F8", 66), ("F9", 67),
     ("F10", 68), ("F11", 87), ("F12", 88)),
    (("`", 41), ("1", 2), ("2", 3), ("3", 4), ("4", 5), ("5", 6),
     ("6", 7), ("7", 8), ("8", 9), ("9", 10), ("0", 11), ("-", 12),
     ("=", 13), ("⌫", 14)),
    (("Tab", 15), ("Q", 16), ("W", 17), ("E", 18), ("R", 19),
     ("T", 20), ("Y", 21), ("U", 22), ("I", 23), ("O", 24),
     ("P", 25), ("[", 26), ("]", 27), ("\\", 43)),
    (("Caps Lock", 58), ("A", 30), ("S", 31), ("D", 32), ("F", 33),
     ("G", 34), ("H", 35), ("J", 36), ("K", 37), ("L", 38),
     (";", 39), ("'", 40), ("Enter", 28)),
    (("Shift", 42), ("Z", 44), ("X", 45), ("C", 46), ("V", 47),
     ("B", 48), ("N", 49), ("M", 50), (",", 51), (".", 52),
     ("/", 53), ("↑", 103)),
    (("Ctrl", 29), ("Super", 125), ("Alt", 56), ("Space", 57),
     ("AltGr", 100), ("←", 105), ("↓", 108), ("→", 106)),
    (("Insert", 110), ("Home", 102), ("Page Up", 104), ("Delete", 111),
     ("End", 107), ("Page Down", 109), ("Print", 99), ("Menu", 127),
     ("Pause", 119)),
)

KEY_NAMES = {code: label for row in KEY_ROWS for label, code in row}
KEY_NAMES.update(MODIFIERS)
# Toolkits report hardware key codes as the Linux evdev code plus eight (XKB).
XKB_OFFSET = 8


def parse_chord(value):
    try:
        codes = tuple(int(part) for part in value.split("+") if part)
    except ValueError:
        return ()
    if not codes or len(codes) > 8 or any(code < 1 or code > 767 for code in codes):
        return ()
    return codes


def chord_label(value):
    codes = parse_chord(value)
    if not codes:
        return _("No key selected")
    return " + ".join(_(KEY_NAMES.get(code, _("Key {code}").format(code=code))) for code in codes)


def split_chord(value):
    """(modifier codes, key code or None) of a stored chord."""
    codes = parse_chord(value)
    return (set(codes) & MODIFIERS.keys(),
            next((code for code in reversed(codes) if code not in MODIFIERS), None))


def join_chord(modifiers, key):
    """The stored form: modifiers in a fixed order, then the key; "" if empty."""
    codes = tuple(code for code in MODIFIERS if code in modifiers) + ((key,) if key is not None else ())
    return "+".join(map(str, codes))


def evdev_code(hardware_keycode):
    """The evdev code of a toolkit's hardware key code, or None if out of range."""
    code = int(hardware_keycode) - XKB_OFFSET
    return code if 1 <= code <= 767 else None
