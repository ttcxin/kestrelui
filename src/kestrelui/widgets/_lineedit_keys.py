"""Platform standard shortcuts used by the single-line editor."""

from functools import lru_cache

from kestrelui.core import Qt
from kestrelui.gui import QKeySequence
from kestrelui.gui.keysequence import _platform


@lru_cache(maxsize=4)
def _bindings(platform):
    bindings = {}
    groups = (
        ("cursorForward", "NextChar"), ("cursorBackward", "PreviousChar"),
        ("cursorWordForward", "NextWord"), ("cursorWordBackward", "PreviousWord"),
        ("home", "StartOfLine"), ("end", "EndOfLine"),
        ("home", "StartOfBlock"), ("end", "EndOfBlock"),
        ("home", "StartOfDocument"), ("end", "EndOfDocument"),
    )
    for method, movement in groups:
        for prefix, mark in (("MoveTo", False), ("Select", True)):
            for seq in QKeySequence.keyBindings(getattr(QKeySequence, prefix + movement)):
                bindings[seq[0]] = (method, (mark,))
    for standard, method in (
        ("SelectAll", "selectAll"), ("Deselect", "deselect"), ("Copy", "copy"),
        ("Cut", "cut"), ("Paste", "paste"), ("Undo", "undo"), ("Redo", "redo"),
        ("Delete", "del_"), ("Backspace", "backspace"),
        ("DeleteStartOfWord", "_delete_word_backward"), ("DeleteEndOfWord", "_delete_word_forward"),
        ("DeleteEndOfLine", "_delete_to_end"), ("DeleteCompleteLine", "_delete_line"),
    ):
        for seq in QKeySequence.keyBindings(getattr(QKeySequence, standard)):
            bindings[seq[0]] = (method, ())
    if platform != "mac":
        bindings[int(Qt.Key_Y) | int(Qt.ControlModifier)] = ("redo", ())
    return bindings


def command(event):
    """Look up the editing method and arguments for a key event."""
    modifiers = event.modifiers() & ~Qt.KeypadModifier
    return _bindings(_platform()).get(int(event.key()) | int(modifiers))


def printable(event):
    """Check whether the event may insert printable text."""
    return (event.text() and all(char.isprintable() for char in event.text())
            and not (event.modifiers() & (Qt.ControlModifier | Qt.MetaModifier)
                     and not event.modifiers() & (Qt.AltModifier | Qt.GroupSwitchModifier)))
