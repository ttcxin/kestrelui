"""Unicode 16 conformance data and representative always-run cases."""

import os
from pathlib import Path

import pytest

from kestrelui.core._sentencebreak import sentence_boundaries
from kestrelui.gui.text.bidi import mirrored_char, reorder_visual, resolve_bidi
from kestrelui.gui.text.graphemes import grapheme_boundaries
from kestrelui.gui.text.linebreak import line_breaks
from kestrelui.gui.text.words import word_boundaries

def _default_ucd():
    root = Path(__file__).resolve().parents[3]
    for base in (root, *root.parents):  # worktrees live under <repo>/tmp/wt/<name>
        candidate = base / "tmp" / "text-ucd"
        if candidate.is_dir():
            return candidate
    return root / "tmp" / "text-ucd"


_UCD = Path(os.environ.get("KESTRELUI_UCD_DIR", _default_ucd()))


def _vectors(relative_path):
    file = _UCD / relative_path
    if not file.is_file():
        file = _UCD / Path(relative_path).name
    if not file.is_file():
        pytest.skip(f"Unicode 16 test data missing: {file}")
    for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
        data = line.partition("#")[0].strip()
        if data:
            yield number, data


@pytest.mark.parametrize("relative_path,boundaries", [
    ("auxiliary/GraphemeBreakTest.txt", grapheme_boundaries),
    ("auxiliary/WordBreakTest.txt", word_boundaries),
    ("auxiliary/SentenceBreakTest.txt", sentence_boundaries),
    ("auxiliary/LineBreakTest.txt", line_breaks),
])
def test_official_segmentation(relative_path, boundaries):
    for number, data in _vectors(relative_path):
        fields = data.split()
        text = "".join(chr(int(cp, 16)) for cp in fields[1::2])
        expected = tuple(i for i, marker in enumerate(fields[::2]) if marker == "÷")
        assert boundaries(text) == expected, (relative_path, number, data)


def test_official_bidi():
    for number, data in _vectors("BidiCharacterTest.txt"):
        points, direction, base, levels, order = data.split(";")
        text = "".join(chr(int(cp, 16)) for cp in points.split())
        result = resolve_bidi(text, None if direction == "2" else int(direction))
        actual_levels = result.line_levels()
        assert result.paragraph_level == int(base), (number, data)
        assert actual_levels == tuple(None if level == "x" else int(level) for level in levels.split()), (number, data)
        assert reorder_visual(actual_levels) == tuple(map(int, order.split())), (number, data)


@pytest.mark.parametrize("text,boundaries", [
    ("", (0,)), ("a\u0308b", (0, 2, 3)), ("\r\na", (0, 2, 3)),
    ("👨‍👩‍👧!", (0, 5, 6)), ("🇯🇵🇨🇳🇰", (0, 2, 4, 5)), ("각a", (0, 3, 4)),
    ("क्\u200dष!", (0, 4, 5)), ("؀A", (0, 2)), ("a\u200bb", (0, 1, 2, 3)),
])
def test_grapheme_cases(text, boundaries):
    assert grapheme_boundaries(text) == boundaries


@pytest.mark.parametrize("text,boundaries", [
    ("", (0,)), ("can't stop", (0, 5, 6, 10)), ("12.3kg", (0, 6)),
    ("你好世界", (0, 1, 2, 3, 4)), ("カタカナ", (0, 4)), ("א\"ב", (0, 3)),
    ("a\u0308b\r\nc", (0, 3, 5, 6)), ("foo_bar", (0, 7)),
    ("👨‍👩‍👧!", (0, 5, 6)), ("a   b", (0, 1, 4, 5)),
    ("x\n🇦🇧", (0, 1, 2, 4)), ("🇦\u200d🇧🇨", (0, 3, 4)),
])
def test_word_cases(text, boundaries):
    assert word_boundaries(text) == boundaries


@pytest.mark.parametrize("text,boundaries", [
    ("", ()), ("a b", (2, 3)), ("a\r\nb", (3, 4)), ("foo-bar", (4, 7)),
    ("你，好。", (2, 4)), ("($12.50)", (8,)), ("a\u00a0b", (3,)),
    ("a\u200b b", (3, 4)), ("🇦🇧🇨🇩", (2, 4)), ("(  x )", (6,)),
])
def test_line_break_cases(text, boundaries):
    assert line_breaks(text) == boundaries


@pytest.mark.parametrize("text,base,levels,order", [
    ("abc", None, (0, 0, 0), (0, 1, 2)),
    ("אבג", None, (1, 1, 1), (2, 1, 0)),
    ("a (אב) 1", None, (0, 0, 0, 1, 1, 0, 0, 2), (0, 1, 2, 4, 3, 5, 6, 7)),
    ("a \u2067אב\u2069 b", 0, (0, 0, 0, 1, 1, 0, 0, 0), (0, 1, 2, 4, 3, 5, 6, 7)),
    ("\u202eabc\u202c", 0, (None, 1, 1, 1, None), (3, 2, 1)),
    ("אב ", 0, (1, 1, 0), (1, 0, 2)),
])
def test_bidi_cases(text, base, levels, order):
    actual = resolve_bidi(text, base).line_levels()
    assert actual == levels
    assert reorder_visual(actual) == order


def test_mirroring():
    assert mirrored_char("(") == ")"
    assert mirrored_char("A") == "A"
