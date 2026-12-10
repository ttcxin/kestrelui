"""Validate editor input, configuration changes and regular expressions."""

import math

import pytest

from kestrelui.core import QObject
from kestrelui.gui.validator import (
    QDoubleValidator, QIntValidator, QRegularExpression, QRegularExpressionValidator,
    QRegExpValidator, QValidator,
)


@pytest.mark.parametrize(("text", "state"), [
    ("", QValidator.Intermediate), ("+", QValidator.Intermediate),
    ("150", QValidator.Intermediate), ("1500", QValidator.Invalid),
    ("-1", QValidator.Invalid), ("-", QValidator.Invalid),
    ("0", QValidator.Acceptable), ("42", QValidator.Acceptable),
    ("+100", QValidator.Acceptable), ("001", QValidator.Acceptable),
    ("0150", QValidator.Invalid), ("１２", QValidator.Invalid),
    ("1,000", QValidator.Invalid), (" 2", QValidator.Invalid),
    ("3.14", QValidator.Invalid), ("1\n", QValidator.Invalid),
])
def test_integer_validation(text, state):
    validator = QIntValidator(0, 100)
    assert validator.validate(text, 3) == (state, text, 3)


@pytest.mark.parametrize(("text", "state"), [
    ("-100", QValidator.Acceptable), ("-60", QValidator.Acceptable),
    ("-4", QValidator.Intermediate), ("-", QValidator.Intermediate),
    ("-999", QValidator.Intermediate), ("-9999", QValidator.Invalid),
    ("+2", QValidator.Invalid),
])
def test_integer_negative_range(text, state):
    assert QIntValidator(-100, -50).validate(text, 1) == (state, text, 1)


def test_very_long_integer_input():
    assert QIntValidator(0, 100).validate("1" * 5000, 0)[0] is QValidator.Invalid
    assert QIntValidator(0, 100).validate("0" * 5000, 0)[0] is QValidator.Acceptable


def test_validator_base_and_integer_properties():
    parent = QObject()
    validator = QIntValidator(parent)
    assert isinstance(validator, QValidator)
    assert validator.parent() is parent
    assert (validator.bottom(), validator.top()) == (-2147483648, 2147483647)
    assert QValidator().validate("xyz", 2) == (QValidator.Acceptable, "xyz", 2)
    assert validator.fixup("xyz") == "xyz"
    history = []
    validator.changed.connect(lambda: history.append((validator.bottom(), validator.top())))
    validator.setRange(1, 9)
    validator.setRange(1, 9)
    validator.setBottom(2)
    validator.setTop(7)
    assert history == [(1, 9), (2, 9), (2, 7)]


@pytest.mark.parametrize(("text", "state"), [
    ("3.14", QValidator.Acceptable), ("3.141", QValidator.Invalid),
    ("11", QValidator.Intermediate), ("10.00", QValidator.Acceptable),
    ("10.01", QValidator.Intermediate), ("3e0", QValidator.Acceptable),
    ("12e-1", QValidator.Acceptable), ("1.24E+1", QValidator.Intermediate),
    ("1.244e-1", QValidator.Invalid), ("3e", QValidator.Intermediate),
    ("3e+", QValidator.Intermediate), ("3e-", QValidator.Intermediate),
    ("3.E-1", QValidator.Acceptable), ("e2", QValidator.Invalid),
    (".e2", QValidator.Invalid), ("3e--1", QValidator.Invalid),
    ("", QValidator.Intermediate), ("+", QValidator.Intermediate),
    (".", QValidator.Intermediate), ("+.", QValidator.Intermediate),
    (".25", QValidator.Acceptable), ("5.", QValidator.Acceptable),
    ("-0.1", QValidator.Invalid), ("3,14", QValidator.Invalid),
    ("nan", QValidator.Invalid), ("inf", QValidator.Invalid),
    ("١", QValidator.Invalid), ("7_0", QValidator.Invalid),
    ("3e10000", QValidator.Intermediate),
])
def test_double_scientific(text, state):
    validator = QDoubleValidator(0, 10, 2)
    assert validator.notation() is QDoubleValidator.ScientificNotation
    assert validator.validate(text, 1) == (state, text, 1)


@pytest.mark.parametrize(("text", "state"), [
    ("-3.14", QValidator.Acceptable), ("-3.141", QValidator.Invalid),
    ("11", QValidator.Intermediate), ("-11", QValidator.Intermediate),
    ("100", QValidator.Invalid), ("-100", QValidator.Invalid),
    ("1e0", QValidator.Invalid), ("1e", QValidator.Invalid),
    ("-.", QValidator.Intermediate), ("+3.10", QValidator.Acceptable),
])
def test_double_standard(text, state):
    validator = QDoubleValidator(-10, 10, 2)
    validator.setNotation(QDoubleValidator.Notation.StandardNotation)
    assert validator.validate(text, 3) == (state, text, 3)


def test_double_properties_and_notifications():
    parent = QObject()
    validator = QDoubleValidator(parent)
    assert validator.parent() is parent
    assert (validator.bottom(), validator.top(), validator.decimals()) == (-math.inf, math.inf, 1000)
    values, changes = [], []
    validator.bottomChanged.connect(values.append)
    validator.topChanged.connect(values.append)
    validator.decimalsChanged.connect(values.append)
    validator.notationChanged.connect(values.append)
    validator.changed.connect(lambda: changes.append((validator.bottom(), validator.top())))
    validator.setRange(-3, 8, 2)
    validator.setRange(-3, 8, 2)
    validator.setBottom(-4)
    validator.setTop(9)
    validator.setDecimals(3)
    validator.setNotation(QDoubleValidator.StandardNotation)
    assert values == [-3, 8, 2, -4, 9, 3, QDoubleValidator.StandardNotation]
    assert changes == [(-3, 8), (-4, 8), (-4, 9), (-4, 9), (-4, 9)]


@pytest.mark.parametrize(("pattern", "options", "text", "captured"), [
    ("(hello)", QRegularExpression.CaseInsensitiveOption, "Oh HELLO", "HELLO"),
    ("^x$", QRegularExpression.MultilineOption, "z\nx\nz", "x"),
    ("x.y", QRegularExpression.DotMatchesEverythingOption, "x\ny", "x\ny"),
    ("x.y", QRegularExpression.NoPatternOption, "x\ny", ""),
])
def test_regular_expression_options(pattern, options, text, captured):
    expression = QRegularExpression(pattern, options)
    assert expression.pattern() == pattern
    assert expression.patternOptions() == options
    assert expression.isValid()
    match = expression.match(text)
    assert match.hasMatch() is bool(captured)
    assert match.captured() == captured


def test_regular_expression_capture_and_update():
    expression = QRegularExpression(r"(?P<word>[A-Z]+)(?:-(\d+))?")
    match = expression.match("ABC-12 XYZ", offset=7)
    assert match.captured() == match.captured("word") == match.captured(1) == "XYZ"
    assert match.captured(2) == match.captured("absent") == ""
    clone = QRegularExpression(expression)
    expression.setPattern("(")
    assert not expression.isValid()
    assert not expression.match("ABC").hasMatch()
    assert clone.isValid()
    clone.setPatternOptions(QRegularExpression.CaseInsensitiveOption)
    assert clone.match("lower").captured("word") == "lower"


@pytest.mark.parametrize(("pattern", "text", "state"), [
    (r"[A-Z][0-9]", "A2", QValidator.Acceptable),
    (r"[A-Z][0-9]", "A", QValidator.Intermediate),
    (r"[A-Z][0-9]", "", QValidator.Intermediate),
    (r"[A-Z][0-9]", "2", QValidator.Invalid),
    (r"[A-Z][0-9]", "A23", QValidator.Invalid),
    (r"[A-Z][0-9]", "@A2", QValidator.Invalid),
    (r"\d{3}", "12", QValidator.Intermediate),
    (r"\d{3}", "1x", QValidator.Invalid),
    (r"cat|dog", "do", QValidator.Intermediate),
    (r"cat|dog", "cog", QValidator.Invalid),
    (r"(?:ab){2}", "aba", QValidator.Intermediate),
    (r"(?:ab){2}", "abab", QValidator.Acceptable),
    (r"(?:ab){2}", "ababa", QValidator.Invalid),
    (r"(?:xy)+!", "xyx", QValidator.Intermediate),
    (r"^abc$", "ab", QValidator.Intermediate),
    (r"^abc$", "abc\n", QValidator.Invalid),
    (r"(?i:abc)\d", "AbC", QValidator.Intermediate),
    (r"(?i:abc)\d", "AbC8", QValidator.Acceptable),
    (r"([A-Z])\1", "AA", QValidator.Acceptable),
    ("[", "", QValidator.Invalid),
    ("", "anything", QValidator.Acceptable),
])
def test_regex_validator_anchored_states(pattern, text, state):
    validator = QRegularExpressionValidator(QRegularExpression(pattern))
    assert validator.validate(text, 1) == (state, text, len(text) if state == QValidator.Invalid else 1)


def test_regex_validator_copies_expression_and_signals():
    parent = QObject()
    validator = QRegularExpressionValidator(parent)
    assert QRegExpValidator is not QRegularExpressionValidator
    assert validator.parent() is parent
    assert validator.validate("unrestricted", 3)[0] is QValidator.Acceptable
    expression = QRegularExpression("[a-z]{2}", QRegularExpression.CaseInsensitiveOption)
    changes = []
    validator.regularExpressionChanged.connect(lambda rx: changes.append(rx.pattern()))
    validator.changed.connect(lambda: changes.append("changed"))
    validator.setRegularExpression(expression)
    validator.setRegularExpression(expression)
    expression.setPattern("x")
    validator.regularExpression().setPattern("y")
    assert validator.validate("AB", 2)[0] is QValidator.Acceptable
    assert validator.validate("A", 1)[0] is QValidator.Intermediate
    assert validator.validate("123", 1)[0] is QValidator.Invalid
    assert validator.regularExpression().pattern() == "[a-z]{2}"
    assert changes == ["[a-z]{2}", "changed"]
