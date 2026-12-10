"""Check shortcut text, matching and platform conventions."""

import pytest

from kestrelui.core import Qt
from kestrelui.gui import keysequence
from kestrelui.gui.keysequence import QKeySequence


@pytest.mark.parametrize(("text", "portable", "codes"), [
    ("ctrl+shift+s", "Ctrl+Shift+S", [Qt.ControlModifier | Qt.ShiftModifier | Qt.Key_S]),
    (" Ctrl + shift + s ", "Ctrl+Shift+S", [Qt.ControlModifier | Qt.ShiftModifier | Qt.Key_S]),
    ("Ctrl++", "Ctrl++", [Qt.ControlModifier | Qt.Key_Plus]),
    ("Ctrl + +", "Ctrl++", [Qt.ControlModifier | Qt.Key_Plus]),
    ("+", "+", [Qt.Key_Plus]),
    ("Ctrl+,", "Ctrl+,", [Qt.ControlModifier | Qt.Key_Comma]),
    (",", ",", [Qt.Key_Comma]),
    ("Ctrl+,, +", "Ctrl+,, +", [Qt.ControlModifier | Qt.Key_Comma, Qt.Key_Plus]),
    ("Ctrl+K, Ctrl+C", "Ctrl+K, Ctrl+C", [Qt.ControlModifier | Qt.Key_K, Qt.ControlModifier | Qt.Key_C]),
    ("a,b,c,d", "A, B, C, D", [Qt.Key_A, Qt.Key_B, Qt.Key_C, Qt.Key_D]),
    ("delete", "Del", [Qt.Key_Delete]),
    (" page up ", "PgUp", [Qt.Key_PageUp]),
    ("eScApE", "Esc", [Qt.Key_Escape]),
    ("Space", "Space", [Qt.Key_Space]),
    ("f35", "F35", [Qt.Key_F35]),
    ("Num+3", "Num+3", [Qt.KeypadModifier | Qt.Key_3]),
    ("Ctrl+Alt+Shift+Meta+Ж", "Ctrl+Alt+Shift+Meta+Ж",
     [Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier | Qt.MetaModifier | ord("Ж")]),
])
def test_portable_round_trip(text, portable, codes):
    seq = QKeySequence(text, QKeySequence.PortableText)
    assert seq.count() == len(codes)
    assert list(seq) == list(map(int, codes))
    assert seq.toString() == portable
    assert QKeySequence.fromString(portable) == QKeySequence(*codes) == seq
    assert hash(QKeySequence(seq)) == hash(seq)


@pytest.mark.parametrize("text", ["", " ", "Hyper+X", "Ctrl+", "A, B, C, D, E", "garbage"])
def test_empty_or_invalid_shortcut(text):
    assert QKeySequence(text).isEmpty()


@pytest.mark.parametrize(("left", "right", "result"), [
    ("Ctrl+S", "Ctrl+S", QKeySequence.ExactMatch),
    ("Ctrl+Shift+S", "Ctrl+Shift+S, X", QKeySequence.PartialMatch),
    ("Ctrl+S, A", "Ctrl+S", QKeySequence.NoMatch),
    ("Ctrl+S", "Ctrl+X", QKeySequence.NoMatch),
    ("X, X", "X, Y", QKeySequence.NoMatch),
    ("", "", QKeySequence.ExactMatch),
    ("", "Ctrl+X", QKeySequence.NoMatch),
])
def test_matches(left, right, result):
    assert QKeySequence(left).matches(QKeySequence(right)) is result


@pytest.mark.parametrize(("text", "expected"), [
    ("Ctrl+C", "⌘C"), ("Meta+Alt+Shift+Ctrl+S", "⌃⌥⇧⌘S"),
    ("Ctrl+K, Ctrl+C", "⌘K, ⌘C"), ("Alt+Ctrl++", "⌥⌘+"),
    ("Meta+Ctrl+Alt+Shift+,", "⌃⌥⇧⌘,"), ("Num+Ctrl+1", "⌘Num+1"),
])
def test_mac_native_round_trip(monkeypatch, text, expected):
    monkeypatch.setattr(keysequence, "_platform_override", "darwin")
    sequence = QKeySequence(text)
    assert sequence.toString(QKeySequence.NativeText) == expected
    assert QKeySequence(expected, QKeySequence.NativeText) == sequence
    assert QKeySequence(expected, QKeySequence.PortableText) != sequence


@pytest.mark.parametrize(("platform", "standard", "primary"), [
    ("win32", "Copy", "Ctrl+C"), ("darwin", "Copy", "Ctrl+C"), ("linux", "Copy", "Ctrl+C"),
    ("win32", "Redo", "Ctrl+Y"), ("darwin", "Redo", "Ctrl+Shift+Z"),
    ("linux", "Redo", "Ctrl+Shift+Z"), ("win32", "Close", "Ctrl+F4"),
    ("darwin", "Close", "Ctrl+W"), ("linux", "Close", "Ctrl+W"),
    ("darwin", "Preferences", "Ctrl+,"), ("linux", "Preferences", "Ctrl+Shift+,"),
    ("darwin", "MoveToNextWord", "Alt+Right"), ("linux", "MoveToNextWord", "Ctrl+Right"),
    ("win32", "SelectStartOfLine", "Shift+Home"), ("darwin", "SelectStartOfLine", "Ctrl+Shift+Left"),
    ("linux", "DeleteEndOfLine", "Ctrl+K"), ("linux", "Deselect", "Ctrl+Shift+A"),
    ("win32", "FullScreen", "F11"), ("darwin", "FullScreen", "Ctrl+Meta+F"),
    ("gnome", "FullScreen", "Ctrl+F11"), ("kde", "AddTab", "Ctrl+Shift+N"),
    ("gnome", "AddTab", "Ctrl+T"), ("win32", "Cancel", "Esc"),
    ("darwin", "HelpContents", "Ctrl+?"), ("linux", "FindPrevious", "Shift+F3"),
    ("darwin", "Back", "Ctrl+["), ("win32", "Forward", "Alt+Right"),
])
def test_bindings(monkeypatch, platform, standard, primary):
    monkeypatch.setattr(keysequence, "_platform_override", platform)
    standard_key = QKeySequence.StandardKey[standard]
    assert getattr(QKeySequence, standard) is standard_key
    bindings = QKeySequence.keyBindings(standard_key)
    assert bindings[0] == QKeySequence(standard_key) == QKeySequence(primary)
    assert all(binding.count() == 1 for binding in bindings)
    assert len(bindings) == len(set(bindings))


@pytest.mark.parametrize("platform", ["win32", "darwin", "kde", "gnome"])
def test_entire_binding_table_is_parseable(monkeypatch, platform):
    monkeypatch.setattr(keysequence, "_platform_override", platform)
    for standard in QKeySequence.StandardKey:
        for binding in QKeySequence.keyBindings(standard):
            assert not binding.isEmpty(), standard
            assert binding == QKeySequence(binding.toString())


@pytest.mark.parametrize(("caption", "expected"), [
    ("&File", "Alt+F"), ("E&xit", "Alt+X"), ("Fish && &Chips", "Alt+C"),
    ("&&&Open", "Alt+O"), ("Plain", ""), ("Escaped &&", ""), ("End&", ""),
    ("&Édit", "Alt+É"), ("Plus &+", "Alt++"),
])
def test_mnemonic(caption, expected):
    assert QKeySequence.mnemonic(caption) == QKeySequence(expected)


def test_platform_defaults_to_sys_platform(monkeypatch):
    monkeypatch.setattr(keysequence, "_platform_override", None)
    monkeypatch.setattr(keysequence.sys, "platform", "darwin")
    assert QKeySequence(QKeySequence.Copy).toString(QKeySequence.NativeText) == "⌘C"


def test_sequence_immutability_and_index_errors():
    seq = QKeySequence(Qt.Key_A, Qt.Key_B, 0, 0)
    assert seq.count() == 2
    assert seq[1] == Qt.Key_B
    assert len({seq, QKeySequence("A, B"), QKeySequence("A")}) == 2
    with pytest.raises(IndexError):
        _ = seq[2]
    with pytest.raises(TypeError):
        QKeySequence(1, 2, 3, 4, 5)
