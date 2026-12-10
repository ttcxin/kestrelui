"""Packed containers, natural ordering and Unicode cursor navigation."""

import operator

import pytest

from kestrelui.QtCore import (
    QBitArray, QByteArray, QByteArrayMatcher, QCollator, QCollatorSortKey,
    QLocale, QTextBoundaryFinder as Finder, Qt,
)


@pytest.mark.parametrize("size", [0, 1, 7, 8, 9, 17, 64, 65, 223])
@pytest.mark.parametrize("on", [False, True])
def test_bit_array_mutation_and_counts(size, on):
    bits = QBitArray(size, on)
    assert bits.count() == size
    assert bits.count(on) == size
    assert bits.count(not on) == 0
    copy = QBitArray(bits)
    if size:
        assert bits.toggleBit(size - 1) == on
        assert bits[size - 1] is not on
        assert copy.at(size - 1) is on
        bits[size - 1] = on
        bits.clearBit(size - 1)
        bits.setBit(size - 1, on)
        assert bits == copy
    bits.resize(size + 3)
    assert bits.count(False) == copy.count(False) + 3
    bits.truncate(size)
    assert bits == copy
    bits.clear()
    assert bits.isNull() and bits.isEmpty()


@pytest.mark.parametrize("left,right", [("01", "1001"), ("00011", "10"), ("", "1"), ("11", "11")])
@pytest.mark.parametrize("op", [operator.and_, operator.or_, operator.xor])
def test_bit_array_algebra(left, right, op):
    def array(value):
        bits = QBitArray(len(value))
        for index, digit in enumerate(value):
            bits[index] = digit == "1"
        return bits

    length = max(len(left), len(right))
    actual = op(array(left), array(right))
    assert list(actual) == [bool(op(int(a), int(b))) for a, b in
                            zip(left.ljust(length, "0"), right.ljust(length, "0"))]
    assert list(~actual) == [not value for value in actual]


def test_fill_range_and_swap():
    bits = QBitArray()
    assert bits.isNull()
    assert bits.fill(True, 12)
    bits.fill(False, 3, 10)
    assert list(bits) == [True] * 3 + [False] * 7 + [True] * 2
    with pytest.raises(IndexError):
        bits.setBit(12)
    with pytest.raises(IndexError):
        bits.fill(True, 5, 13)
    other = QBitArray(1, False)
    bits.swap(other)
    assert list(bits) == [False]
    assert other.count(True) == 5


@pytest.mark.parametrize("data,pattern", [
    (b"abcabc", b"abc"), (b"zero\0zero", b"\0z"),
    (b"aaa", b"aa"), (b"abc", b""), (b"", b""), (b"x", b"x"),
    (b"missing", b"needle"), (bytes(range(256)), b"\xfc\xfd"),
])
@pytest.mark.parametrize("start", [0, 1, 5, 300])
def test_byte_array_search(data, pattern, start):
    pattern_array = QByteArray(pattern)
    matcher = QByteArrayMatcher(pattern_array)
    pattern_array.append(b"unrelated")
    assert bytes(matcher.pattern()) == pattern
    assert matcher.indexIn(QByteArray(data), start) == data.find(pattern, start)
    end = len(data) // 2
    assert QByteArrayMatcher(matcher).indexIn(data, end, start) == data.find(pattern, start, end)


@pytest.mark.parametrize("locale,text,expected", [
    ("de_DE", ["z", "b", "ä", "a", "A"], ["a", "A", "ä", "b", "z"]),
    ("sv_SE", ["ö", "ä", "å", "z", "a"], ["a", "z", "å", "ä", "ö"]),
    ("sv_SE", ["z", "w", "v", "u"], ["u", "v", "w", "z"]),
    ("es_ES", ["o", "ñ", "n", "m"], ["m", "n", "ñ", "o"]),
    ("es_ES", ["conejo", "cielo", "chico", "casa"], ["casa", "chico", "cielo", "conejo"]),
    ("de_DE", ["Größe", "Zebra", "Apfel"], ["Apfel", "Größe", "Zebra"]),
    ("C", ["B", "b", "a", "c"], ["a", "b", "B", "c"]),
])
def test_collation_locales(locale, text, expected):
    collator = QCollator(QLocale(locale))
    assert collator.locale().name() == locale
    assert sorted(text, key=collator.sortKey) == expected
    for left, right in zip(expected, expected[1:]):
        assert collator.compare(left, right) < 0
        assert QCollatorSortKey(collator.sortKey(left)).compare(collator.sortKey(right)) < 0


@pytest.mark.parametrize("first,second", [
    ("file2", "file10"), ("a2b1", "a2b10"), ("chapter١", "chapter٣"),
    ("a9", "a100"), ("005", "12"), ("a00", "a1"),
    ("file" + "9" * 5000, "file1" + "0" * 5000),
])
def test_numeric_mode(first, second):
    collator = QCollator("de_DE")
    collator.setNumericMode(True)
    assert collator.compare(first, second) < 0
    assert collator.sortKey(first) < collator.sortKey(second)


@pytest.mark.parametrize("left,right", [("A", "a"), ("Straße", "STRASSE"), ("A-b", "ab"), ("Ä.", "a\u0308")])
def test_canonical_case_and_punctuation(left, right):
    collator = QCollator("de_DE")
    collator.setCaseSensitivity(Qt.CaseInsensitive)
    collator.setIgnorePunctuation(True)
    assert collator.compare(left, right) == 0
    assert QCollator(collator).compare(left, right) == 0


@pytest.mark.parametrize("kind,text,expected", [
    (Finder.Word, "Hello 👩‍💻 世界", (0, 5, 6, 9, 10, 11, 12)),
    (Finder.Word, "we can't 3.14", (0, 2, 3, 8, 9, 13)),
    (Finder.Word, "東京", (0, 1, 2)),
    (Finder.Word, "🇳🇿 🇦🇺", (0, 2, 3, 5)),
    (Finder.Grapheme, "A\r\n🇸🇪", (0, 1, 3, 5)),
    (Finder.Grapheme, "e\u0301🙂", (0, 2, 3)),
    (Finder.Grapheme, "👨‍👩‍👧‍👦!", (0, 7, 8)),
    (Finder.Grapheme, "", (0,)),
    (Finder.Line, "a b c", (0, 2, 4, 5)),
    (Finder.Line, "a\r\nb\nc", (0, 3, 5, 6)),
    (Finder.Line, "a\u00a0b", (0, 3)),
    (Finder.Sentence, "Hello! World.", (0, 7, 13)),
    (Finder.Sentence, "Value 3.14. Next.", (0, 12, 17)),
    (Finder.Sentence, "A.B.", (0, 4)),
    (Finder.Sentence, "First\r\nSecond", (0, 7, 13)),
    (Finder.Sentence, "“One!” “Two?”", (0, 7, 13)),
])
def test_boundary_traversal_and_copy(kind, text, expected):
    finder = Finder(kind, text)
    assert finder.isValid() and finder.isAtBoundary()
    assert finder.type() == kind and finder.string() == text
    positions = [finder.position()]
    while (pos := finder.toNextBoundary()) != -1:
        assert finder.boundaryReasons() & Finder.BreakOpportunity
        positions.append(pos)
        for actual in range(positions[-2] + 1, pos):
            copy = Finder(finder)
            copy.setPosition(actual)
            assert not copy.isAtBoundary()
    assert tuple(positions) == expected
    assert finder.position() == -1
    finder.toEnd()
    for position in reversed(expected[:-1]):
        assert finder.toPreviousBoundary() == position
    assert finder.toPreviousBoundary() == -1


def test_specific_boundary_flags():
    line = Finder(Finder.Line, "a\nb\u00adc")
    assert line.toNextBoundary() == 2
    assert line.boundaryReasons() & Finder.MandatoryBreak
    assert line.toNextBoundary() == 4
    assert line.boundaryReasons() & Finder.SoftHyphen
    word = Finder(Finder.Word, "hi there")
    assert word.boundaryReasons() & Finder.StartOfItem
    assert word.toNextBoundary() == 2
    assert word.boundaryReasons() & Finder.EndOfItem
    assert not word.boundaryReasons() & Finder.StartOfItem
