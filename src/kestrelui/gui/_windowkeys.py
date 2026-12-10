"""Fallback key text shared by GUI and widget windows."""

from kestrelui.core import Qt

_SHIFT_PRINTABLE = str.maketrans("`1234567890-=[]\\;',./", "~!@#$%^&*()_+{}|:\"<>?")
_CONTROL_KEYS = {Qt.Key_Return: "\r", Qt.Key_Enter: "\r", Qt.Key_Tab: "\t",
                 Qt.Key_Backspace: "\x08", Qt.Key_Escape: "\x1b"}


def _key_text(key, modifiers, caps_lock, *, ime=False):
    if modifiers & Qt.ControlModifier and Qt.Key_A <= key <= Qt.Key_Z:
        return chr(key - Qt.Key_A + 1)
    if key in _CONTROL_KEYS:
        return _CONTROL_KEYS[key]
    if ime or modifiers & (Qt.AltModifier | Qt.MetaModifier | Qt.ControlModifier):
        return ""
    shift = bool(modifiers & Qt.ShiftModifier)
    if Qt.Key_A <= key <= Qt.Key_Z:
        return chr(key) if shift != caps_lock else chr(key).lower()
    if 32 <= key <= 126:
        character = chr(key)
        return character.translate(_SHIFT_PRINTABLE) if shift else character
    return ""
