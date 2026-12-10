"""Legacy regex match state, validation and proxy integration."""

import pytest

from kestrelui.QtCore import QRegExp as RX, QSortFilterProxyModel, QStringListModel, Qt
from kestrelui.QtGui import QRegExpValidator as Validator


@pytest.mark.parametrize("pattern,subject,offset,index,capture", [
    ("foo", "afoofoo", 0, 1, "foo"), ("foo", "afoofoo", 2, 4, "foo"),
    ("foo", "FOO", 0, -1, ""), ("foo", "afoofoo", -3, 4, "foo"),
    ("foo", "afoofoo", -90, -1, ""), ("foo", "foo", 10, -1, ""),
    (".", "\n", 0, 0, "\n"), ("a.b", "axba\nb", 3, 3, "a\nb"),
    ("ab$", "abcdab", 0, 4, "ab"), ("ab$", "ab\n", 0, -1, ""),
    ("^ab", "zab", 0, -1, ""), ("^ab", "ab", 0, 0, "ab"),
    ("^ab", "ab", 1, -1, ""), ("^$", "", 0, 0, ""),
    (r"\d+", "x٤٢", 0, 1, "٤٢"), (r"\D+", "2ab3", 0, 1, "ab"),
    (r"\s+", "a \t\n!", 0, 1, " \t\n"), (r"\S+", " beta ", 0, 1, "beta"),
    (r"\bcat\b", "scat cat", 0, 5, "cat"), (r"\Bcat", "scat cat", 0, 1, "cat"),
    (r"\w+", "—café_2", 0, 1, "café_2"), (r"\W+", "a—!", 0, 1, "—!"),
    ("[A-Z]+", "xABCx", 0, 1, "ABC"), ("[^a-c]+", "bcxyd", 0, 2, "xyd"),
    ("x{2,3}", "xaxxxx", 0, 2, "xxx"), ("x{,2}z", "xxz", 0, 0, "xxz"),
    ("x{2}", "yxxz", 0, 1, "xx"), ("x{2,}z", "yxxxz", 0, 1, "xxxz"),
    ("ab?c", "abbc ac", 0, 5, "ac"), ("(?:ab)+", "zabab", 0, 1, "abab"),
    ("cat|dog", "adogcat", 0, 1, "dog"), ("a(?=b)", "aab", 0, 1, "a"),
    ("a(?!b)", "aba", 0, 2, "a"), (r"(\w+)\s+\1", "abc abc", 0, 0, "abc abc"),
    (r"\x03a9", "aΩ", 0, 1, "Ω"), (r"[\x0061-\x0063]+", "xabc", 0, 1, "abc"),
    (r"\+\?\$", "a+?$b", 0, 1, "+?$"), (r"[^]]+", "]abc]", 1, 1, "abc"),
    ("", "abc", 2, 2, ""), ("", "abc", 3, 3, ""),
    ("é{2}", "héé", 0, 1, "éé"), ("🙂.", "a🙂!", 0, 1, "🙂!"),
    ("a{0}b", "abc", 0, 1, "b"), ("\t", "a\tb", 0, 1, "\t"),
])
def test_search_table(pattern, subject, offset, index, capture):
    rx = RX(pattern)
    assert rx.isValid(), rx.errorString()
    assert rx.indexIn(subject, offset) == index
    assert rx.matchedLength() == (len(capture) if index >= 0 else -1)
    assert rx.cap() == capture
    assert rx.pos() == index


@pytest.mark.parametrize("syntax,pattern,subject,expected", [
    (RX.Wildcard, "*.tx?", "a.txt", True), (RX.Wildcard, "*.tx?", "a.tx", False),
    (RX.Wildcard, "*.tx?", "a.txt.bak", False), (RX.Wildcard, "*.tx?", ".txp", True),
    (RX.Wildcard, "a[bx]?", "ab1", True), (RX.Wildcard, "a[^x]?", "ax1", False),
    (RX.Wildcard, "*/data/*", "C:/data/picture", True),
    (RX.Wildcard, r"path\*", r"path\abcdef", True),
    (RX.WildcardUnix, r"a\*?", "a*b", True), (RX.WildcardUnix, r"a\?*", "a?more", True),
    (RX.WildcardUnix, r"a\*?", "abcd", False),
    (RX.FixedString, "a.+[x]", "a.+[x]", True),
    (RX.FixedString, "$|^", "$|^", True), (RX.FixedString, "$|^", "", False),
    (RX.FixedString, r"\d", "2", False),
    (RX.RegExp2, "(a+)(a*)", "aaa", True),
    (RX.W3CXmlSchema11, "[0-9]{2}", "19", True),
    (RX.W3CXmlSchema11, "^a$", "^a$", True),
    (RX.W3CXmlSchema11, ".", "\n", False),
])
def test_syntax(syntax, pattern, subject, expected):
    rx = RX(pattern, Qt.CaseSensitive, syntax)
    assert rx.isValid()
    assert rx.exactMatch(subject) == expected


@pytest.mark.parametrize("pattern,subject,greedy,short", [
    ("a+", "aaa", "aaa", "a"),
    ("a.*b", "a1ba2b", "a1ba2b", "a1b"),
    ("[a-z]{2,4}", "abcde", "abcd", "ab"),
    ("a?b?", "ab", "ab", ""),
    (r"a\+b+", "a+bbb", "a+bbb", "a+b"),
    ("a.*?x", "a12x34x", "a12x", None),
])
def test_minimal(pattern, subject, greedy, short):
    rx = RX(pattern)
    assert rx.indexIn(subject) == 0
    assert rx.cap() == greedy
    if short is not None:
        rx.setMinimal(True)
        assert rx.isMinimal()
        assert rx.indexIn(subject) == 0
        assert rx.cap() == short


@pytest.mark.parametrize("pattern", ["[", "(", "a{5,1}", "a**", "[z-a]", "\\"])
def test_invalid_patterns(pattern):
    rx = RX(pattern)
    assert not rx.isValid()
    assert rx.errorString()
    assert rx.indexIn("abcdef") == -1


@pytest.mark.parametrize("subject,state", [
    ("AB123", Validator.Acceptable), ("XY000", Validator.Acceptable),
    ("", Validator.Intermediate), ("A", Validator.Intermediate),
    ("AB", Validator.Intermediate), ("AB1", Validator.Intermediate), ("AB12", Validator.Intermediate),
    ("abc", Validator.Invalid), ("A123", Validator.Invalid), ("AB1234", Validator.Invalid),
    ("12AB", Validator.Invalid), ("ABx", Validator.Invalid),
])
def test_regexp_validator(subject, state):
    validator = Validator(RX("[A-Z]{2}[0-9]{3}"))
    position = len(subject) // 2
    assert validator.validate(subject, position) == (
        state, subject, len(subject) if state == Validator.Invalid else position
    )


@pytest.mark.parametrize("mode,expected", [(RX.CaretAtZero, -1), (RX.CaretAtOffset, 2), (RX.CaretWontMatch, -1)])
def test_caret_mode(mode, expected):
    rx = RX("^ab")
    assert rx.indexIn("xxab", 2, mode) == expected
    assert rx.lastIndexIn("xxab", 2, mode) == expected


@pytest.mark.parametrize("subject,length", [("bluebell", 4), ("blutak", 3), ("lightblue", 0)])
def test_exact_match_retains_partial_progress(subject, length):
    rx = RX("blue")
    assert not rx.exactMatch(subject)
    assert rx.matchedLength() == length


def test_captures_and_replacement():
    rx = RX(r"(\w+):(\d+)(x)?")
    assert rx.indexIn("…name:24!") == 1
    assert rx.captureCount() == 3
    assert rx.capturedTexts() == ["name:24", "name", "24", ""]
    assert rx.pos(2) == 6
    assert rx.pos(3) == -1
    copy = RX(rx)
    rx.setPattern("other")
    assert copy.capturedTexts() == ["name:24", "name", "24", ""]
    assert RX(r"(a)(\d+)").replace("a1 a22", r"\2-\1") == "1-a 22-a"
    assert RX(RX.escape(r"\\a.+[$]")).exactMatch(r"\\a.+[$]")
    assert RX("aba").lastIndexIn("ababa") == 2


def test_validator_and_proxy_keep_independent_copies():
    rx = RX("*.tx?", Qt.CaseInsensitive, RX.Wildcard)
    validator = Validator()
    seen = []
    validator.regExpChanged.connect(lambda value: seen.append(value))
    validator.setRegExp(rx)
    proxy = QSortFilterProxyModel()
    source = QStringListModel(["first.TXT", "image.png", "other.txp", "plain"])
    proxy.setSourceModel(source)
    proxy.setFilterRegExp(rx)
    rx.setPattern("something else")
    assert [proxy.index(i, 0).data() for i in range(proxy.rowCount())] == ["first.TXT", "other.txp"]
    assert seen == [proxy.filterRegExp()]
    assert validator.validate("x.TXT", 3)[0] == validator.Acceptable
    proxy.setFilterCaseSensitivity(Qt.CaseSensitive)
    assert proxy.filterRegExp().patternSyntax() == RX.Wildcard
    assert proxy.rowCount() == 1
    proxy.setFilterRegularExpression("image")
    assert proxy.index(0, 0).data() == "image.png"


@pytest.mark.parametrize("pattern,subject,expected", [
    (r"\p{L}+", "Français日本", True),
    (r"\p{Nd}+", "٤٢", True),
    (r"\p{Lu}+", "Üä", False),
    (r"[\p{Lu}\d]+", "Ω7", True),
    (r"[\P{L}]+", "22•", True),
    (r"\i\c*", "n:item-17", True),
    (r"\i\c*", "0name", False),
    (r"[\I]+", "012", True),
    (r"\w+", "A+é", True),
    (r"\w+", "A!", False),
    (r"\s+", "\u00a0", False),
    (r".", "\r", False),
])
def test_xml_schema_classes(pattern, subject, expected):
    rx = RX(pattern, Qt.CaseSensitive, RX.W3CXmlSchema11)
    assert rx.isValid(), rx.errorString()
    assert rx.exactMatch(subject) is expected


@pytest.mark.parametrize("pattern", [r"[a-z-[aeiou]]", r"\p{IsBasicLatin}"])
def test_unsupported_xml_schema_constructs_are_reported(pattern):
    rx = RX(pattern, Qt.CaseSensitive, RX.W3CXmlSchema11)
    assert not rx.isValid()
    assert "unsupported" in rx.errorString().lower()
