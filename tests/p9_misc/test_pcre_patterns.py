"""PCRE2 pattern translation through Qt-style regex entry points."""

import re

import pytest

from kestrelui.QtCore import QObject, QRegularExpression, QSortFilterProxyModel, QStringListModel, Qt
from kestrelui.QtGui import QRegularExpressionValidator, QTextDocument
from kestrelui.core._pcre import compile_pattern


@pytest.mark.parametrize(("original", "translated"), [
    (r"(?<name>a)", r"(?P<name>a)"),
    (r"(?'name'a)", r"(?P<name>a)"),
    (r"(?P<name>a)", r"(?P<name>a)"),
    (r"(?<a>x)\k<a>", r"(?P<a>x)(?P=a)"),
    (r"(?<a>x)\k'a'", r"(?P<a>x)(?P=a)"),
    (r"(?<a>x)\k{a}", r"(?P<a>x)(?P=a)"),
    (r"(?<a>x)\g{a}", r"(?P<a>x)(?P=a)"),
    (r"(?<a>x)(?P=a)", r"(?P<a>x)(?P=a)"),
    (r"(a)(b)\g{1}\g{-1}", r"(a)(b)\1\2"),
    (r"(a)(b)\g{-2}", r"(a)(b)\1"),
    (r"(a)\g{1}2", r"(a)\1\x32"),
    (r"\Q(?.)#\E", r"\(\?\.\)\#"),
    (r"[\Q[]-\E]", r"[\[\]\-]"),
    (r"\\k<x>", r"\\k<x>"),
    (r"(?<=a)(?<!b)(?>c)++", r"(?<=a)(?<!b)(?>c)++"),
    (r"a*+b{2,4}+c?+", r"a*+b{2,4}+c?+"),
    (r"\Aabc\z", r"\Aabc\Z"),
    (r"abc\Z", r"abc(?=\n?\Z)"),
    (r"\x{4E2D}\o{101}\e\cj", r"\u4e2d\x41\x1b\x0a"),
    (r"\N+", r"[^\n]+"),
    (r"[[:alpha:][:digit:]_]", r"[A-Za-z0-9_]"),
    (r"[[:^alpha:]_]", r"(?:[_]|[^A-Za-z])"),
    (r"(?i)abc|def", r"(?i:abc)|(?i:def)"),
    (r"a(?i)b(?-i)c", r"a(?i:b)c"),
    (r"(?s:.)(?m:^a)", r"(?s:.)(?m:^a)"),
    (r"(?x: a # comment" "\n" r" \# b )", r"(?:a\#b)"),
    (r"(*UCP)(*UTF)(?<n>a)", r"(?P<n>a)"),
    (r"[a-b-c]", r"[a-b\-c]"),
    (r"\N{U+1F600}", r"\U0001f600"),
    (r"\x{10400}", r"\U00010400"),
    (r"\p{Zl}", r"[\u2028]"),
    (r"[\p{Zl}x]", r"[\u2028x]"),
    (r"\P{Zl}", r"[^\u2028]"),
    (r"\R", r"(?>\r\n|[\n\v\f\r\x85\u2028\u2029])"),
])
def test_translation(original, translated):
    assert compile_pattern(original, re.NOFLAG).pattern == translated


@pytest.mark.parametrize(("pattern", "subject", "expected"), [
    (r"(?<pair>[a-z]{2})\k<pair>", "x-abab-cd", ["abab"]),
    (r"(?'pair'[a-z]{2})\k'pair'", "bbab ab-ab xyxy", ["xyxy"]),
    (r"(?P<letter>x)\k{letter}", "x xx x", ["xx"]),
    (r"(?<letter>λ)\g{letter}", "λ λλ", ["λλ"]),
    (r"(?<letter>a)(?P=letter)", "aaab aa", ["aa", "aa"]),
    (r"(a)(b)\g{-1}\g{-2}", "abba aba", ["abba"]),
    (r"((a)b)\g{-2}", "abab aba", ["abab"]),
    (r"((a)b)\g{-1}", "aba abb", ["aba"]),
    (r"(a)(?:b)(c)\g{2}", "acc abcc", ["abcc"]),
    (r"(a)\g{1}2", "aa2 aa12", ["aa2"]),
    (r"(?x)(a)\g{1} 2", "aa2", ["aa2"]),
    (r"(a)\g{1}\Q2\E", "aa2", ["aa2"]),
    (r"(?<ñ>a)\k<ñ>", "aa", ["aa"]),
    (r"(?<x>a)(b)\1\2", "aabb abab", ["abab"]),
    (r"(a)?(?(1)b|c)", "ab c b", ["ab", "c"]),
    (r"\Q(?<x>.) [a-z]\E", "X(?<x>.) [a-z]Y", ["(?<x>.) [a-z]"]),
    (r"\Qend[", "end[", ["end["]),
    (r"\Ea", "ab", ["a"]),
    (r"\Qab\E+", "abbb", ["abbb"]),
    (r"[\Q#.-[]\E]+", "#.[-] X", ["#.[-]"]),
    (r"\\Q", r"\Q", [r"\Q"]),
    (r"[\Q\p{L}\E]+", r"\p{L}漢", [r"\p{L}"]),
    (r"[\]\\]+", "]\\ A", ["]\\"]),
    (r"[]a]+", "]]]abc", ["]]]a"]),
    (r"\h+", "A\u00a0\t\u180e\u2009\u3000B\n", ["\u00a0\t\u180e\u2009\u3000"]),
    (r"\H+", "\u202f漢a\n \t", ["漢a\n"]),
    (r"[^\H]+", "\tA \xa0B", ["\t", " \xa0"]),
    (r"[x\h]+", "a x\tz", [" x\t"]),
    (r"[\H]+", "\u2002中\n", ["中\n"]),
    (r"\R", "\r\n\n\r\v\f\x85\u2028\u2029X", ["\r\n", "\n", "\r", "\v", "\f", "\x85", "\u2028", "\u2029"]),
    (r"\R\n", "\r\n", []),
    (r"\v+", "x\v\u2028\r \x1c", ["\v\u2028\r"]),
    (r"[\V]+", "\nabc\t\r", ["abc\t"]),
    (r"\A\w+\z", "abc", ["abc"]),
    (r"\A\w+\z", "abc\n", []),
    (r"\A\w+\Z", "abc\n", ["abc"]),
    (r"\A\w+\Z", "abc\n\n", []),
    (r"(?m)a\Z", "a\na\n", ["a"]),
    (r"(?m)\Ax", "a\nx", []),
    (r"\x{1F680}", "☀🚀", ["🚀"]),
    (r"[\x{3b1}-\x{3b3}]+", "aαβγδ", ["αβγ"]),
    (r"[\o{101}-\o{103}]+", "ABCD", ["ABC"]),
    (r"\x4Z", "\x04Z", ["\x04Z"]),
    (r"\xZ", "\0Z", ["\0Z"]),
    (r"\e\cA\cz\c?", "\x1b\x01\x1a\x7f", ["\x1b\x01\x1a\x7f"]),
    (r"[\cJ\e]", "\v\n\x1b", ["\n", "\x1b"]),
    (r"(?s)\N+", "x\n\rX", ["x", "\rX"]),
    (r"\N{2}", "xy\nx", ["xy"]),
    (r"\N{U+1F600}", "😀", ["😀"]),
    (r"\p{L}+", "汉字 Αβ العربية 42", ["汉字", "Αβ", "العربية"]),
    (r"\pL+", "7字λ", ["字λ"]),
    (r"[\p{Lu}_]+", "abc_ΑΒç", ["_ΑΒ"]),
    (r"\p{Titlecase_Letter}", "ǆǅǄ", ["ǅ"]),
    (r"\p{L&}+", "aǅA字", ["aǅA"]),
    (r"\P{N}+", "π３xⅧ漢٣", ["π", "x", "漢"]),
    (r"[\P{N}٣]+", "π３xⅧ漢٣", ["π", "x", "漢٣"]),
    (r"[^\P{N}]+", "abc٣２Ⅻx", ["٣２Ⅻ"]),
    (r"\p{^N}+", "a٣x", ["a", "x"]),
    (r"\p{Han}+", "かな世界𠀀β", ["世界𠀀"]),
    (r"[\p{Greek}_]+", "alpha_Ελληνικά عربي", ["_Ελληνικά"]),
    (r"\p{sc=Arab}+", "α العربية ABC", ["العربية"]),
    (r"[\p{Arabic}\p{Cyrillic}]+", "εعЖ字", ["عЖ"]),
    (r"\p{sc:Hiragana}+", "あーい", ["あ", "い"]),
    (r"\p{scx:Hiragana}+", "あーい", ["あーい"]),
    (r"\P{sc=Greek}+", "αAعβ字", ["Aع", "字"]),
    (r"\p{Todhri}", "α\U000105c0", ["\U000105c0"]),
    (r"\P{Any}", "X\n", []),
    (r"[[:alpha:]]+", "éABC漢xyz", ["ABC", "xyz"]),
    (r"[[:alnum:]]+", "ab7_+8", ["ab7", "8"]),
    (r"[[:digit:]]+", "٣A450", ["450"]),
    (r"[[:space:]]+", "\u2009 \v\tX", [" \v\t"]),
    (r"[[:blank:]]+", "\n\t A", ["\t "]),
    (r"[[:^alpha:]]+", "a_β10Z", ["_β10"]),
    (r"[^[:^alpha:]]+", "αa123z", ["a", "z"]),
    (r"(?i)[[:^lower:]]+", "aA8!Z", ["8!"]),
    (r"[[:lower:][:upper:]_]+", "Ab_π4", ["Ab_"]),
    (r"[[:ascii:]]+", "abµ\x00\x7f", ["ab", "\x00\x7f"]),
    (r"[[:cntrl:]]+", "\x07z\x7f", ["\x07", "\x7f"]),
    (r"[[:graph:]]+", "a_ \x7f", ["a_"]),
    (r"[[:print:]]+", "\t añ", [" a"]),
    (r"[[:punct:]]+", "az[!,]α", ["[!,]"]),
    (r"[[:word:]]+", "éabc_123-456", ["abc_123", "456"]),
    (r"[[:xdigit:]]+", "Z012abCq", ["012abC"]),
    (r"(?>ab|a)b", "ab abb", ["abb"]),
    (r"a++a", "aaa", []),
    (r"(?:ab){1,3}+b", "abab abb", ["abb"]),
    (r"a??b", "ab b", ["ab", "b"]),
    (r"(?<=a)b(?=c)", "Xabc ab", ["b"]),
    (r"(?i)ab(?-i)c", "ABc ABC", ["ABc"]),
    (r"a(?i)b|c", "aB AB C", ["aB", "C"]),
    (r"(a(?i)b|c)d", "aBd Cd ABd CD", ["aBd", "Cd"]),
    (r"(?i:a(?-i:b)c)d", "AbCd ABCd AbCD", ["AbCd"]),
    (r"(?i)a(?^)b", "Ab aB AB", ["Ab"]),
    (r"(?i)a(?^:b)c", "AbC ABC", ["AbC"]),
    (r"(?s:.)\N", "\nx\n\n", ["\nx"]),
    (r"(?m)^x$", "Xa\nx\nX", ["x"]),
    (r"(?x) a [ #]+ \# # ignored (?<name>[", "X a # #", ["a # #"]),
    (r"(?x)a\Q # \E(?-x: b)", "a #  b", ["a #  b"]),
    (r"(?x)ab(?-x) c", "ab c abc", ["ab c"]),
    (r"a(?# ignored [)b", "ab", ["ab"]),
    (r"(*UTF)(*UCP)\p{L}+", "1α漢", ["α漢"]),
    (r"a{2, 3}+", "aaaa", ["aaa"]),
])
def test_matches(pattern, subject, expected):
    regex = QRegularExpression(pattern)
    assert regex.pattern() == pattern
    assert regex.isValid(), regex.errorString()
    assert regex.patternErrorOffset() == -1
    assert [m.captured() for m in regex.globalMatch(subject)] == expected


@pytest.mark.parametrize(("pattern", "offset", "message_fragment"), [
    ("[", 1, "terminating"),
    ("[abc", 4, "terminating"),
    ("[]", 2, "terminating"),
    ("(", 1, "parenthesis"),
    ("(?", 2, "parenthesis"),
    ("(?<x>a", 6, "parenthesis"),
    ("(?<x>a))", 7, "unmatched"),
    ("😀(?<x>a))", 9, "unmatched"),
    (r"(?<x>\p{L})[abc", 15, "terminating"),
    (r"(?<x>\p{L}))", 11, "unmatched"),
    (r"(?<x>\p{L})\q", 12, "escape"),
    (r"\q", 1, "escape"),
    ("a\\", 2, "backslash"),
    (r"\x{gg}", 3, "digits"),
    (r"\x{110000}", 9, "code point"),
    (r"\x{D800}", 7, "code point"),
    (r"\o{8}", 3, "digits"),
    (r"\o", 1, "opening brace"),
    (r"\c", 2, "control"),
    (r"\cé", 2, "control"),
    (r"\p{NoSuch}", 10, "property"),
    (r"\p{L", 4, "property"),
    (r"[[:ALPHA:]]", 10, "posix"),
    (r"[:alpha:]", 0, "posix"),
    (r"[z-a]", 3, "range"),
    (r"[a-\p{L}]", 8, "range"),
    (r"[\R]", 2, "character class"),
    (r"[\N]", 3, "character class"),
    (r"(?<1>a)", 3, "capture name"),
    (r"(?<foo-bar>a)", 6, "capture name"),
    (r"(?<x>a)(?<x>b)", 12, "duplicate"),
    (r"\k<x>", 3, "reference"),
    (r"(?P=x)", 4, "reference"),
    (r"x\g{9}", 5, "reference"),
    (r"(a)\g{-2}", 5, "backreference"),
    (r"\g{-0}", 2, "relative"),
    (r"a{5,3}", 5, "repeat"),
    (r"a{65536}", 7, "quantifier"),
    (r"\p{L}**", 6, "repeat"),
    (r"(?<=a+)b", 0, "look-behind"),
    (r"(?# comment", 11, "comment"),
    (r"a(*SKIP)b", 7, "verb"),
    (r"a(*UTF)", 6, "verb"),
    (r"(?|a|b)", 2, "branch-reset"),
    (r"a(?R)", 3, "recursion"),
    (r"(a)(?1)", 5, "subroutine"),
    (r"(?<a>x)(?(a)y|z)", 10, "conditional"),
    (r"(?C1)a", 2, "callout"),
    (r"(?J)a", 2, "option"),
    (r"a(?^i-m:b)", 5, "hyphen"),
    (r"\Gx", 1, "anchor"),
])
def test_invalid_error_reports_original_offset(pattern, offset, message_fragment):
    regex = QRegularExpression(pattern)
    assert not regex.isValid()
    assert regex.patternErrorOffset() == offset
    assert message_fragment in regex.errorString().lower()
    assert regex.namedCaptureGroups() == []
    assert regex.captureCount() == -1
    assert not regex.globalMatch("aaa").isValid()


@pytest.mark.parametrize(("subject", "offsets"), [
    ("pi=314 r n=007", (0, 7, 9)),
    ("pi=314, r, n=007", (0, 8, 11)),
])
def test_verifier_global_named_captures(subject, offsets):
    expression = QRegularExpression(r"(?<name>[a-z]+)(?:=(\d+))?")
    assert expression.captureCount() == 2
    assert expression.namedCaptureGroups() == ["", "name", ""]
    matches = expression.globalMatch(subject)
    assert matches.isValid()
    assert matches.peekNext().captured("name") == "pi"
    assert [(m.captured("name"), m.captured(2), m.capturedStart(), m.capturedEnd())
            for m in matches] == [
        ("pi", "314", offsets[0], offsets[0] + 6),
        ("r", "", offsets[1], offsets[1] + 1),
        ("n", "007", offsets[2], offsets[2] + 5),
    ]


def test_group_numbers_survive_inserted_pattern_syntax():
    expression = QRegularExpression(r"(?<one>\p{Han})(?:[^\H])(?i)(?'two'[[:alpha:]])\R(\g{-2})")
    assert expression.captureCount() == 3
    assert expression.namedCaptureGroups() == ["", "one", "two", ""]
    assert expression.match("字 A\r\na").capturedTexts() == ["字 A\r\na", "字", "A", "a"]


def test_copy_and_recompile_keep_diagnostics_local():
    expression = QRegularExpression(r"\p{L}[")
    clone = QRegularExpression(expression)
    expression.setPattern(r"(?-i:a)(?^:x)")
    expression.setPatternOptions(expression.CaseInsensitiveOption)
    assert expression.isValid() and expression.errorString() == "no error"
    assert expression.match("ax").hasMatch() and not expression.match("AX").hasMatch()
    assert not clone.isValid() and clone.patternErrorOffset() == 6


def test_validator_uses_translation_and_extended_option():
    expression = QRegularExpression(r" (?<key>\p{Greek}{2}) = [[:digit:]]{2} ",
                                    QRegularExpression.ExtendedPatternSyntaxOption)
    validator = QRegularExpressionValidator(expression)
    assert validator.validate("αβ=10", 5)[0] == validator.Acceptable
    assert validator.validate("αβ=1", 4)[0] == validator.Intermediate
    assert validator.validate("aβ=10", 5)[0] == validator.Invalid
    validator.setRegularExpression(QRegularExpression(r"\Q[x]\E"))
    assert validator.validate("[x]", 3)[0] == validator.Acceptable


def test_proxy_compiles_value_and_string_filters():
    source = QStringListModel(["世界=1", "κόσμος=2", "ABC99", "abc\n"])
    proxy = QSortFilterProxyModel()
    proxy.setSourceModel(source)
    expression = QRegularExpression(r"\A(?<word>\p{Han}+)=\d+\z")
    proxy.setFilterRegularExpression(expression)
    assert proxy.filterRegularExpression() == expression
    assert proxy.rowCount() == 1 and proxy.index(0, 0).data() == "世界=1"
    proxy.setFilterRegularExpression(r"(?<key>[a-z]+)[[:digit:]]+")
    assert proxy.rowCount() == 0
    proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
    assert proxy.rowCount() == 1 and proxy.index(0, 0).data() == "ABC99"
    proxy.setFilterWildcard("abc")
    assert proxy.rowCount() == 0
    assert not proxy.filterRegularExpression().match("abc\n").hasMatch()


def test_document_search_combines_find_flags_and_pcre_syntax():
    document = QTextDocument("a\nÄλ = 69\nÄλ=12")
    expression = QRegularExpression(r"(?x) (?<word>ä\p{Greek}) \h* = \h* [[:digit:]]+")
    assert document.find(expression).selectedText() == "Äλ = 69"
    assert document.find(expression, 0, document.FindCaseSensitively).isNull()
    assert document.find(expression, document.characterCount(), document.FindBackward).selectedText() == "Äλ=12"


def test_object_tree_regex_search_uses_translated_pattern():
    parent = QObject()
    first, second = QObject(parent), QObject(parent)
    first.setObjectName("漢-47")
    second.setObjectName("α-31")
    regex = QRegularExpression(r"(?<name>\p{Han}+)-[[:digit:]]+\z")
    assert parent.findChild(QObject, regex) is first
    assert parent.findChildren(QObject, regex) == [first]
    assert parent.findChildren(QObject, QRegularExpression(r"\G")) == []
