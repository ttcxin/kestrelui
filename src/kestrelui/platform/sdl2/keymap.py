"""Translate SDL keyboard input into the integer values used by KestrelUI."""

from __future__ import annotations

import sys

from kestrelui.core import QCoreApplication, Qt

from .. import qtvalues as qt
from ._bindings import KMOD_ALT, KMOD_CTRL, KMOD_GUI, KMOD_MODE, KMOD_SHIFT, SDLK_SCANCODE_MASK


_ASCII_CONTROLS = {
    8: qt.KEY_BACKSPACE,
    9: qt.KEY_TAB,
    13: qt.KEY_RETURN,
    27: qt.KEY_ESCAPE,
    127: qt.KEY_DELETE,
}

# SDL scancodes use USB physical key positions. Prefer SDL's layout-aware
# printable keycode whenever it's available.
_SCANCODES = {
    **dict(zip(range(4, 30), range(qt.KEY_A, qt.KEY_Z + 1))),
    **dict(zip(range(30, 39), range(qt.KEY_1, qt.KEY_9 + 1))),
    39: qt.KEY_0,
    40: qt.KEY_RETURN,
    41: qt.KEY_ESCAPE,
    42: qt.KEY_BACKSPACE,
    43: qt.KEY_TAB,
    44: qt.KEY_SPACE,
    45: qt.KEY_MINUS,
    46: qt.KEY_EQUAL,
    47: qt.KEY_BRACKET_LEFT,
    48: qt.KEY_BRACKET_RIGHT,
    49: qt.KEY_BACKSLASH,
    50: qt.KEY_NUMBER_SIGN,
    51: qt.KEY_SEMICOLON,
    52: qt.KEY_APOSTROPHE,
    53: qt.KEY_QUOTE_LEFT,
    54: qt.KEY_COMMA,
    55: qt.KEY_PERIOD,
    56: qt.KEY_SLASH,
    57: qt.KEY_CAPS_LOCK,
    **dict(zip(range(58, 70), range(qt.KEY_F1, qt.KEY_F12 + 1))),
    70: qt.KEY_PRINT,
    71: qt.KEY_SCROLL_LOCK,
    72: qt.KEY_PAUSE,
    73: qt.KEY_INSERT,
    74: qt.KEY_HOME,
    75: qt.KEY_PAGE_UP,
    76: qt.KEY_DELETE,
    77: qt.KEY_END,
    78: qt.KEY_PAGE_DOWN,
    79: qt.KEY_RIGHT,
    80: qt.KEY_LEFT,
    81: qt.KEY_DOWN,
    82: qt.KEY_UP,
    83: qt.KEY_NUM_LOCK,
    100: qt.KEY_BACKSLASH,
    101: qt.KEY_MENU,  # SDL_APPLICATION
    **dict(zip(range(104, 116), range(qt.KEY_F13, qt.KEY_F24 + 1))),
    118: qt.KEY_MENU,
    156: qt.KEY_CLEAR,
    158: qt.KEY_RETURN,
    224: qt.KEY_CONTROL,
    225: qt.KEY_SHIFT,
    226: qt.KEY_ALT,
    227: qt.KEY_META,
    228: qt.KEY_CONTROL,
    229: qt.KEY_SHIFT,
    230: qt.KEY_ALT,
    231: qt.KEY_META,
    257: qt.KEY_ALT_GR,  # SDL_MODE
}

_KEYPAD = {
    84: qt.KEY_SLASH,
    85: qt.KEY_ASTERISK,
    86: qt.KEY_MINUS,
    87: qt.KEY_PLUS,
    88: qt.KEY_ENTER,
    **dict(zip(range(89, 98), range(qt.KEY_1, qt.KEY_9 + 1))),
    98: qt.KEY_0,
    99: qt.KEY_PERIOD,
    103: qt.KEY_EQUAL,
    133: qt.KEY_COMMA,
    134: qt.KEY_EQUAL,
}


def map_modifiers(mods: int, *, macos: bool | None = None) -> int:
    """Translate SDL's modifier bitmask to Qt's, including the macOS swap."""
    if macos is None:
        macos = sys.platform == "darwin"
    macos = macos and not QCoreApplication.testAttribute(Qt.AA_MacDontSwapCtrlAndMeta)
    mappings = (
        (KMOD_SHIFT, qt.SHIFT_MODIFIER),
        (KMOD_CTRL, qt.META_MODIFIER if macos else qt.CONTROL_MODIFIER),
        (KMOD_ALT, qt.ALT_MODIFIER),
        (KMOD_GUI, qt.CONTROL_MODIFIER if macos else qt.META_MODIFIER),
        (KMOD_MODE, qt.GROUP_SWITCH_MODIFIER),
    )
    return sum(qt_flag for sdl_mask, qt_flag in mappings if mods & sdl_mask)


def map_key(
    keycode: int, scancode: int, mods: int, *, macos: bool | None = None,
) -> tuple[int, int]:
    """Return the Qt key and modifiers for an SDL keysym."""
    if macos is None:
        macos = sys.platform == "darwin"
    macos = macos and not QCoreApplication.testAttribute(Qt.AA_MacDontSwapCtrlAndMeta)
    modifiers = map_modifiers(mods, macos=macos)
    # SDL's extended keycodes encode the physical key directly.
    encoded_scancode = keycode ^ SDLK_SCANCODE_MASK if keycode >= SDLK_SCANCODE_MASK else 0
    physical = encoded_scancode or scancode
    if physical in _KEYPAD:
        return _KEYPAD[physical], modifiers | qt.KEYPAD_MODIFIER

    if qt.KEY_SPACE <= keycode <= qt.KEY_ASCII_TILDE:
        key = ord(chr(keycode).upper())
    elif keycode in _ASCII_CONTROLS:
        key = _ASCII_CONTROLS[keycode]
    elif keycode == 0 or encoded_scancode:
        key = _SCANCODES.get(physical, qt.KEY_UNKNOWN)
    else:
        key = qt.KEY_UNKNOWN

    if key == qt.KEY_TAB and modifiers & qt.SHIFT_MODIFIER:
        key = qt.KEY_BACKTAB
    if macos and key in (qt.KEY_CONTROL, qt.KEY_META):
        key = qt.KEY_META if key == qt.KEY_CONTROL else qt.KEY_CONTROL
    return key, modifiers
