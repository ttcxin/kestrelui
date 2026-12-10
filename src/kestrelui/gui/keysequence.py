"""Keyboard shortcuts and platform-specific standard bindings."""

import re
import sys
from enum import IntEnum
from operator import index

from kestrelui.core import QCoreApplication, Qt


# Override sys.platform in tests. "x11" and "kde" select KDE, "gnome" selects GNOME.
_platform_override = None


def _platform():
    name = sys.platform if _platform_override is None else _platform_override
    if name in ("darwin", "mac", "macos"):
        return "mac"
    if name.startswith("win"):
        return "windows"
    return "gnome" if name == "gnome" else "kde"


_MODIFIERS = {
    "Ctrl": Qt.ControlModifier, "Alt": Qt.AltModifier, "Shift": Qt.ShiftModifier,
    "Meta": Qt.MetaModifier, "Num": Qt.KeypadModifier, "GroupSwitch": Qt.GroupSwitchModifier,
}
_MAC_MODIFIERS = {"⌃": "Meta", "⌥": "Alt", "⇧": "Shift", "⌘": "Ctrl"}

_MAC_KEYS = {
    Qt.Key_Backspace: "⌫", Qt.Key_Delete: "⌦", Qt.Key_Return: "↩", Qt.Key_Enter: "⌤",
    Qt.Key_Escape: "⎋", Qt.Key_Tab: "⇥", Qt.Key_Backtab: "⇤",
    Qt.Key_Left: "←", Qt.Key_Right: "→", Qt.Key_Up: "↑", Qt.Key_Down: "↓",
    Qt.Key_Home: "↖", Qt.Key_End: "↘", Qt.Key_PageUp: "⇞", Qt.Key_PageDown: "⇟",
}
_MAC_KEYS_BY_GLYPH = {glyph: key for key, glyph in _MAC_KEYS.items()}


def _mac_modifier(name):
    if QCoreApplication.testAttribute(Qt.AA_MacDontSwapCtrlAndMeta):
        return {"Ctrl": "Meta", "Meta": "Ctrl"}.get(name, name)
    return name

_MODIFIER_NAMES = {name.casefold(): name for name in _MODIFIERS}
_MODIFIER_NAMES.update(control="Ctrl", keypad="Num", cmd="Ctrl", command="Ctrl",
                       option="Alt", opt="Alt")
_MODIFIER_PREFIX = re.compile(r"([^+,]+)\+\s*")

_KEY_NAMES = {
    Qt.Key_Escape: "Esc", Qt.Key_Insert: "Ins", Qt.Key_Delete: "Del",
    Qt.Key_PageUp: "PgUp", Qt.Key_PageDown: "PgDown", Qt.Key_Space: "Space",
    Qt.Key_CapsLock: "CapsLock", Qt.Key_NumLock: "NumLock", Qt.Key_ScrollLock: "ScrollLock",
}
_KEYS_BY_NAME = {
    key.name[4:].replace("_", "").casefold(): int(key) for key in Qt.Key if key != Qt.Key_unknown
}
_KEYS_BY_NAME.update({name.casefold(): int(key) for key, name in _KEY_NAMES.items()})
_KEYS_BY_NAME.update(plus=Qt.Key_Plus, minus=Qt.Key_Minus, comma=Qt.Key_Comma,
                     period=Qt.Key_Period, forwarddelete=Qt.Key_Delete)


def _parse_sequence(text, native):
    chords = []
    text = text.strip()
    while text and len(chords) < 4:
        modifiers = Qt.NoModifier
        if native:
            while text and text[0] in _MAC_MODIFIERS:
                modifiers |= _MODIFIERS[_mac_modifier(_MAC_MODIFIERS[text[0]])]
                text = text[1:].lstrip()
        while prefix := _MODIFIER_PREFIX.match(text):
            name = _MODIFIER_NAMES.get(prefix[1].strip().casefold())
            if name is None:
                break
            modifiers |= _MODIFIERS[name]
            text = text[prefix.end():]
        # A comma in the key position is a key. Only a subsequent comma separates chords.
        end = text.find(",", 1)
        key_text = text[:end].strip() if end != -1 else text.strip()
        if native and _platform() == "mac" and key_text in _MAC_KEYS_BY_GLYPH:
            key = _MAC_KEYS_BY_GLYPH[key_text]
        elif len(key_text) == 1:
            uppercase = key_text.upper()
            key = ord(uppercase if len(uppercase) == 1 else key_text)
        else:
            key = _KEYS_BY_NAME.get(re.sub(r"[\s_]+", "", key_text).casefold())
        if not key:
            return ()
        chords.append(int(modifiers) | key)
        if end == -1:
            return tuple(chords)
        text = text[end + 1:].lstrip()
    return tuple(chords) if not text else ()


def _format_chord(chord, mac_native):
    mask = int(Qt.KeyboardModifierMask)
    key = chord & ~mask
    if key in _KEY_NAMES:
        name = _KEY_NAMES[key]
    elif key in Qt.Key._value2member_map_ and key >= 0x01000000:
        name = Qt.Key(key).name[4:]
    else:
        name = chr(key) if 0 < key <= 0x10FFFF else ""
    if mac_native:
        glyphs = "".join(glyph for glyph, modifier in _MAC_MODIFIERS.items()
                         if chord & _MODIFIERS[_mac_modifier(modifier)])
        extra = "".join(f"{modifier}+" for modifier in ("Num", "GroupSwitch")
                        if chord & _MODIFIERS[modifier])
        return glyphs + extra + _MAC_KEYS.get(key, name)
    return "+".join([modifier for modifier, value in _MODIFIERS.items() if chord & value] + [name])


class QKeySequence:
    """Up to four keyboard chords represented as combined key and modifier codes."""

    __slots__ = ("_chords",)

    class SequenceFormat(IntEnum):
        """Display or interchange format for a shortcut."""

        NativeText = 0
        PortableText = 1

    class SequenceMatch(IntEnum):
        """Result of comparing two sequences."""

        NoMatch = 0
        PartialMatch = 1
        ExactMatch = 2

    StandardKey = IntEnum(
        "StandardKey",
        """UnknownKey HelpContents WhatsThis Open Close Save New Delete Cut Copy Paste Undo Redo
        Back Forward Refresh ZoomIn ZoomOut Print AddTab NextChild PreviousChild Find FindNext
        FindPrevious Replace SelectAll Bold Italic Underline
        MoveToNextChar MoveToPreviousChar MoveToNextWord MoveToPreviousWord
        MoveToNextLine MoveToPreviousLine MoveToNextPage MoveToPreviousPage
        MoveToStartOfLine MoveToEndOfLine MoveToStartOfBlock MoveToEndOfBlock
        MoveToStartOfDocument MoveToEndOfDocument
        SelectNextChar SelectPreviousChar SelectNextWord SelectPreviousWord
        SelectNextLine SelectPreviousLine SelectNextPage SelectPreviousPage
        SelectStartOfLine SelectEndOfLine SelectStartOfBlock SelectEndOfBlock
        SelectStartOfDocument SelectEndOfDocument DeleteStartOfWord DeleteEndOfWord DeleteEndOfLine
        InsertParagraphSeparator InsertLineSeparator SaveAs Preferences Quit FullScreen Deselect
        DeleteCompleteLine Backspace Cancel""".split(),
        start=0,
        qualname="QKeySequence.StandardKey",
    )
    StandardKey.__doc__ = "Actions with shortcut bindings chosen by the platform."

    def __init__(self, *keys, format=None):
        first = keys[0] if keys else 0
        if isinstance(first, str):
            if len(keys) > 2 or (len(keys) == 2 and format is not None):
                raise TypeError("expected a shortcut string and optional format")
            if len(keys) == 2:
                format = keys[1]
            selected = self.NativeText if format is None else self.SequenceFormat(format)
            self._chords = _parse_sequence(first, selected == self.NativeText and _platform() == "mac")
        elif format is not None or len(keys) > 4:
            raise TypeError("expected up to four key codes")
        elif isinstance(first, self.StandardKey) and len(keys) == 1:
            bindings = self.keyBindings(first)
            self._chords = bindings[0]._chords if bindings else ()
        elif isinstance(first, QKeySequence) and len(keys) == 1:
            self._chords = first._chords
        else:
            codes = tuple(map(index, keys))
            self._chords = codes[:codes.index(0)] if 0 in codes else codes

    def toString(self, format=SequenceFormat.PortableText):
        """Format the shortcut, using Apple glyphs for native text on macOS."""
        mac_native = self.SequenceFormat(format) == self.NativeText and _platform() == "mac"
        return ", ".join(_format_chord(chord, mac_native) for chord in self._chords)

    @staticmethod
    def fromString(text, format=SequenceFormat.PortableText):
        """Parse a shortcut from the specified text format."""
        return QKeySequence(text, format)

    def count(self):
        """Return the number of chords."""
        return len(self._chords)

    def __getitem__(self, position):
        return self._chords[index(position)]

    def isEmpty(self):
        """Return whether the sequence contains no chords."""
        return not self._chords

    def matches(self, other):
        """Compare this sequence with a candidate that may extend it."""
        if not isinstance(other, QKeySequence):
            other = QKeySequence(other)
        if self == other:
            return self.ExactMatch
        if self._chords and other._chords[:self.count()] == self._chords:
            return self.PartialMatch
        return self.NoMatch

    def __eq__(self, other):
        if not isinstance(other, QKeySequence):
            return NotImplemented
        return self._chords == other._chords

    def __hash__(self):
        return hash(self._chords)

    @staticmethod
    def keyBindings(key):
        """Return the platform's shortcuts for a standard action in priority order."""
        name = QKeySequence.StandardKey(key).name
        platform = _platform()
        bindings = _PLATFORM_BINDINGS[platform].get(name, _COMMON_BINDINGS.get(name, ()))
        sequences = [QKeySequence(binding, QKeySequence.PortableText) for binding in bindings]
        if platform == "mac" and _mac_modifier("Ctrl") == "Meta":
            mask = int(Qt.ControlModifier | Qt.MetaModifier)
            sequences = [QKeySequence(*(chord ^ mask if chord & mask in
                                       (Qt.ControlModifier, Qt.MetaModifier) else chord
                                       for chord in sequence)) for sequence in sequences]
        return sequences

    @staticmethod
    def mnemonic(text):
        """Return the Alt shortcut marked by the first unescaped ampersand."""
        for match in re.finditer(r"&&|&([^&\s])", text):
            if match[1] is not None and match[1].isprintable():
                return QKeySequence("Alt+" + match[1], QKeySequence.PortableText)
        return QKeySequence()


for _enum in (QKeySequence.SequenceFormat, QKeySequence.SequenceMatch, QKeySequence.StandardKey):
    for _name, _member in _enum.__members__.items():
        setattr(QKeySequence, _name, _member)


_COMMON_BINDINGS = {
    "HelpContents": ("F1",), "WhatsThis": ("Shift+F1",),
    "Open": ("Ctrl+O",), "Close": ("Ctrl+W",), "Save": ("Ctrl+S",),
    "SaveAs": ("Ctrl+Shift+S",), "New": ("Ctrl+N",), "Delete": ("Del",),
    "Cut": ("Ctrl+X",), "Copy": ("Ctrl+C",), "Paste": ("Ctrl+V",),
    "Undo": ("Ctrl+Z",), "Redo": ("Ctrl+Shift+Z",), "Quit": ("Ctrl+Q",),
    "Back": ("Alt+Left", "Back"), "Forward": ("Alt+Right", "Forward"),
    "Refresh": ("F5", "Refresh"), "ZoomIn": ("Ctrl++",), "ZoomOut": ("Ctrl+-",),
    "Print": ("Ctrl+P",), "AddTab": ("Ctrl+T",),
    "NextChild": ("Ctrl+Tab", "Forward"), "PreviousChild": ("Ctrl+Shift+Tab", "Back"),
    "Find": ("Ctrl+F",), "FindNext": ("F3",), "FindPrevious": ("Shift+F3",),
    "Replace": ("Ctrl+H",), "SelectAll": ("Ctrl+A",),
    "Bold": ("Ctrl+B",), "Italic": ("Ctrl+I",), "Underline": ("Ctrl+U",),
    "MoveToNextChar": ("Right",), "MoveToPreviousChar": ("Left",),
    "MoveToNextWord": ("Ctrl+Right",), "MoveToPreviousWord": ("Ctrl+Left",),
    "MoveToNextLine": ("Down",), "MoveToPreviousLine": ("Up",),
    "MoveToNextPage": ("PgDown",), "MoveToPreviousPage": ("PgUp",),
    "MoveToStartOfLine": ("Home",), "MoveToEndOfLine": ("End",),
    "MoveToStartOfDocument": ("Ctrl+Home",), "MoveToEndOfDocument": ("Ctrl+End",),
    "SelectNextChar": ("Shift+Right",), "SelectPreviousChar": ("Shift+Left",),
    "SelectNextWord": ("Ctrl+Shift+Right",), "SelectPreviousWord": ("Ctrl+Shift+Left",),
    "SelectNextLine": ("Shift+Down",), "SelectPreviousLine": ("Shift+Up",),
    "SelectNextPage": ("Shift+PgDown",), "SelectPreviousPage": ("Shift+PgUp",),
    "SelectStartOfLine": ("Shift+Home",), "SelectEndOfLine": ("Shift+End",),
    "SelectStartOfDocument": ("Ctrl+Shift+Home",), "SelectEndOfDocument": ("Ctrl+Shift+End",),
    "DeleteStartOfWord": ("Ctrl+Backspace",), "DeleteEndOfWord": ("Ctrl+Del",),
    "InsertParagraphSeparator": ("Return", "Enter"),
    "InsertLineSeparator": ("Shift+Return", "Shift+Enter"),
    "Backspace": ("Backspace",), "Cancel": ("Esc",), "FullScreen": ("F11",),
}

_X11_BINDINGS = {
    "Copy": ("Ctrl+C", "F16", "Ctrl+Ins"), "Cut": ("Ctrl+X", "F20", "Shift+Del"),
    "Paste": ("Ctrl+V", "F18", "Shift+Ins"), "Undo": ("Ctrl+Z", "F14"),
    "Delete": ("Del", "Ctrl+D"), "Deselect": ("Ctrl+Shift+A",),
    "MoveToEndOfLine": ("End", "Ctrl+E"), "DeleteEndOfLine": ("Ctrl+K",),
    "DeleteCompleteLine": ("Ctrl+U",),
}

_PLATFORM_BINDINGS = {
    "windows": {
        "Close": ("Ctrl+F4", "Ctrl+W"), "Copy": ("Ctrl+C", "Ctrl+Ins"),
        "Cut": ("Ctrl+X", "Shift+Del"), "Paste": ("Ctrl+V", "Shift+Ins"),
        "Undo": ("Ctrl+Z", "Alt+Backspace"),
        "Redo": ("Ctrl+Y", "Ctrl+Shift+Z", "Alt+Shift+Backspace"),
        "Back": ("Alt+Left", "Backspace"),
        "Forward": ("Alt+Right", "Shift+Backspace"),
        "FullScreen": ("F11", "Alt+Enter"), "Quit": (),
        "NextChild": ("Ctrl+Tab", "Forward", "Ctrl+F6"),
        "PreviousChild": ("Ctrl+Shift+Tab", "Back", "Ctrl+Shift+F6"),
        "FindNext": ("F3", "Ctrl+G"), "FindPrevious": ("Shift+F3", "Ctrl+Shift+G"),
    },
    "mac": {
        "HelpContents": ("Ctrl+?",), "Close": ("Ctrl+W", "Ctrl+F4"),
        "Delete": ("Del", "Meta+D"), "Cut": ("Ctrl+X", "Meta+K"),
        "Paste": ("Ctrl+V", "Meta+Y"), "Preferences": ("Ctrl+,",),
        "Back": ("Ctrl+[",), "Forward": ("Ctrl+]",),
        "FullScreen": ("Ctrl+Meta+F",),
        "NextChild": ("Ctrl+}", "Forward", "Ctrl+Tab"),
        "PreviousChild": ("Ctrl+{", "Back", "Ctrl+Shift+Tab"),
        "FindNext": ("Ctrl+G",), "FindPrevious": ("Ctrl+Shift+G",), "Replace": (),
        "MoveToNextChar": ("Right", "Meta+F"), "MoveToPreviousChar": ("Left", "Meta+B"),
        "MoveToNextWord": ("Alt+Right",), "MoveToPreviousWord": ("Alt+Left",),
        "MoveToNextLine": ("Down", "Meta+N"), "MoveToPreviousLine": ("Up", "Meta+P"),
        "MoveToNextPage": ("PgDown", "Alt+PgDown", "Meta+Down", "Meta+PgDown", "Meta+V"),
        "MoveToPreviousPage": ("PgUp", "Alt+PgUp", "Meta+Up", "Meta+PgUp"),
        "MoveToStartOfLine": ("Ctrl+Left", "Meta+Left"),
        "MoveToEndOfLine": ("Ctrl+Right", "Meta+Right"),
        "MoveToStartOfBlock": ("Alt+Up", "Meta+A"), "MoveToEndOfBlock": ("Alt+Down", "Meta+E"),
        "MoveToStartOfDocument": ("Ctrl+Up", "Home"), "MoveToEndOfDocument": ("Ctrl+Down", "End"),
        "SelectNextWord": ("Alt+Shift+Right",), "SelectPreviousWord": ("Alt+Shift+Left",),
        "SelectStartOfLine": ("Ctrl+Shift+Left",), "SelectEndOfLine": ("Ctrl+Shift+Right",),
        "SelectStartOfBlock": ("Alt+Shift+Up", "Meta+Shift+A"),
        "SelectEndOfBlock": ("Alt+Shift+Down", "Meta+Shift+E"),
        "SelectStartOfDocument": ("Ctrl+Shift+Up", "Shift+Home"),
        "SelectEndOfDocument": ("Ctrl+Shift+Down", "Shift+End"),
        "DeleteStartOfWord": ("Alt+Backspace",), "DeleteEndOfWord": (),
        "InsertLineSeparator": ("Meta+Return", "Meta+Enter", "Meta+O"),
        "Backspace": ("Backspace", "Meta+H"), "Cancel": ("Esc", "Ctrl+."),
    },
    "kde": {
        **_X11_BINDINGS,
        "Preferences": ("Ctrl+Shift+,",), "FullScreen": ("F11", "Ctrl+Shift+F"),
        "AddTab": ("Ctrl+Shift+N", "Ctrl+T"), "Replace": ("Ctrl+R",),
        "NextChild": ("Ctrl+Tab", "Forward", "Ctrl+,"),
        "PreviousChild": ("Ctrl+Shift+Tab", "Back", "Ctrl+."),
    },
    "gnome": {
        **_X11_BINDINGS,
        "Refresh": ("Ctrl+R", "F5", "Refresh"), "FullScreen": ("Ctrl+F11",),
        "FindNext": ("Ctrl+G", "F3"), "FindPrevious": ("Ctrl+Shift+G", "Shift+F3"),
    },
}
