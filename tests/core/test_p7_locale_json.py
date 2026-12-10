"""Locale conversion, numeric widget integration and JSON value semantics."""

import json

import pytest

from kestrelui.QtCore import (
    QByteArray, QDate, QJsonDocument, QJsonParseError, QJsonValue, QLocale, Qt, QUrl,
)
from kestrelui.QtWidgets import QDoubleSpinBox, QLineEdit, QSpinBox, QTextBrowser, QWidget
from kestrelui.test import QTest, offscreen as offscreen_app


LOCALES = (
    ("C", ".", ",", "5 Mar 2024", "March", "Tuesday"),
    ("en_US", ".", ",", "3/5/24", "March", "Tuesday"),
    ("en_GB", ".", ",", "05/03/2024", "March", "Tuesday"),
    ("de_DE", ",", ".", "05.03.24", "März", "Dienstag"),
    ("fr_FR", ",", "\u202f", "05/03/2024", "mars", "mardi"),
    ("es_ES", ",", ".", "5/3/24", "marzo", "martes"),
    ("it_IT", ",", ".", "05/03/24", "marzo", "martedì"),
    ("pt_BR", ",", ".", "05/03/2024", "março", "terça-feira"),
    ("ru_RU", ",", "\u00a0", "05.03.2024", "марта", "вторник"),
    ("ja_JP", ".", ",", "2024/03/05", "3月", "火曜日"),
    ("zh_CN", ".", ",", "2024/3/5", "三月", "星期二"),
    ("zh_TW", ".", ",", "2024/3/5", "三月", "星期二"),
    ("ko_KR", ".", ",", "24. 3. 5.", "3월", "화요일"),
    ("ar_EG", "٫", "٬", "5\u200f/3\u200f/2024", "مارس", "الثلاثاء"),
    ("he_IL", ".", ",", "5.3.2024", "מרץ", "יום שלישי"),
    ("hi_IN", ".", ",", "5/3/24", "मार्च", "मंगलवार"),
)


@pytest.mark.parametrize("name,decimal,group,short_date,month,day", LOCALES)
def test_locale_data(name, decimal, group, short_date, month, day):
    """Check each built-in locale's format and calendar labels."""
    locale = QLocale(name)
    assert locale.name() == name
    assert locale.decimalPoint() == decimal and locale.groupSeparator() == group
    assert locale.toString(QDate(2024, 3, 5), QLocale.ShortFormat) == short_date
    assert locale.monthName(3) == month and locale.dayName(Qt.Tuesday) == day
    if name == "C":
        assert locale.language() == QLocale.C
    else:
        assert locale.nativeCountryName() and locale.nativeLanguageName()
    assert locale.amText() and locale.pmText()
    assert locale.uiLanguages() and locale.bcp47Name()
    assert locale.textDirection() == (Qt.RightToLeft if name in ("ar_EG", "he_IL") else Qt.LeftToRight)


@pytest.mark.parametrize("name,decimal,group,short_date,month,day", LOCALES)
@pytest.mark.parametrize("number", (-1234567.125, -0.25, 0.0, 1234.5, 12345678.25))
def test_locale_numeric_round_trip(name, decimal, group, short_date, month, day, number):
    """Fixed formatting and localized parsing agree across punctuation and grouping."""
    locale = QLocale(name)
    text = locale.toString(number, "f", 3)
    assert locale.toDouble(text) == (number, True)
    assert locale.toDouble(locale.toString(number, "e", 10)) == pytest.approx((number, True))
    whole = int(number)
    assert locale.toInt(locale.toString(whole)) == (whole, True)


@pytest.mark.parametrize("text,expected", (
    ("1.234,5", (1234.5, True)), ("1234,5", (1234.5, True)),
    ("1.234.567,89", (1234567.89, True)), ("1,25e+02", (125.0, True)),
    ("  -1.234,50  ", (-1234.5, True)), ("1.23,4", (0, False)),
    ("1,,2", (0, False)), ("1,2.34", (0, False)), ("12.34.56", (0, False)),
    ("1,234_5", (0, False)), ("1,2e", (0, False)), ("+NaN", (0, False)),
))
def test_german_numeric_input(text, expected):
    """Group punctuation can be omitted or must be correctly placed."""
    assert QLocale("de_DE").toDouble(text) == expected


def test_locale_options_and_environment(monkeypatch):
    """Locale identifiers, flags and explicit defaults remain independently owned."""
    monkeypatch.setenv("LC_ALL", "fr_FR.UTF-8")
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    monkeypatch.setattr(QLocale, "_default", None)
    assert QLocale.system().name() == QLocale().name() == "fr_FR"
    loc = QLocale(QLocale.Language.English, QLocale.Country.UnitedKingdom)
    assert loc.name() == "en_GB" and loc.script() == QLocale.LatinScript
    QLocale.setDefault(loc)
    original = loc.numberOptions()
    loc.setNumberOptions(QLocale.OmitGroupSeparator | QLocale.RejectGroupSeparator)
    assert loc.toString(1234) == "1234"
    assert loc.toInt("1,234") == (0, False)
    assert QLocale().numberOptions() == original
    assert QLocale.system().name() == "fr_FR"
    assert QLocale("ar_EG").toInt("١٬٢٣٤") == (1234, True)
    assert QLocale("ar_EG").zeroDigit() == "0"
    assert QLocale("hi_IN").toString(12345678) == "1,23,45,678"
    assert QLocale("ru_RU").standaloneMonthName(3) == "март"
    assert QLocale("de_DE").toString(1234567.891, "f", 2) == "1.234.567,89"
    assert QLocale("de_DE").toFloat("1,25") == (1.25, True)


@pytest.fixture
def gui_app():
    """Create only an in-process offscreen application for widget contracts."""
    with offscreen_app() as app:
        yield app


@pytest.mark.parametrize("cls,value,grouped,ungrouped,typed,expected", (
    (QSpinBox, 1234, "1.234", "1234", "5678", 5678),
    (QDoubleSpinBox, 1234.5, "1.234,50", "1234,50", "5678,25", 5678.25),
))
def test_localized_spinbox(gui_app, cls, value, grouped, ungrouped, typed, expected):
    """Localized text refreshes, round-trips and commits through raw input."""
    parent = QWidget()
    parent.setLocale(QLocale("en_US"))
    spin = cls(parent)
    spin.setRange(-99999, 99999)
    spin.setValue(value)
    spin.setGroupSeparatorShown(True)
    parent.setLocale(QLocale("de_DE"))
    assert spin.locale().name() == "de_DE"
    assert spin.text() == grouped
    assert spin.valueFromText(grouped) == value
    spin.setGroupSeparatorShown(False)
    assert spin.text() == ungrouped
    parent.show()
    spin.show()
    gui_app.processEvents()
    spin.lineEdit().setFocus()
    spin.selectAll()
    QTest.keyClicks(spin.lineEdit(), typed)
    QTest.keyClick(spin.lineEdit(), Qt.Key_Return)
    assert spin.value() == expected


def test_widget_locale_override_and_reparent(gui_app):
    """Explicit locales survive reparenting and unset restores inheritance."""
    german, english = QWidget(), QWidget()
    german.setLocale(QLocale("de_DE"))
    english.setLocale(QLocale("en_GB"))
    spin = QDoubleSpinBox(german)
    spin.setValue(1.25)
    assert spin.text() == "1,25"
    spin.setParent(english)
    assert spin.text() == "1.25"
    spin.setLocale(QLocale("fr_FR"))
    english.setLocale(QLocale("en_US"))
    assert spin.locale().name() == "fr_FR"
    spin.unsetLocale()
    assert spin.text() == "1.25" and spin.locale().name() == "en_US"
    edit = QLineEdit(spin)
    assert edit.locale() == spin.locale()


def test_text_browser_and_document_accept_qurl(gui_app, tmp_path):
    """A QUrl navigates to a local source with reserved filename characters."""
    path = tmp_path / "a #b.html"
    path.write_text("<p>Localized source</p>", encoding="utf-8")
    url = QUrl.fromLocalFile(path)
    browser = QTextBrowser()
    browser.setSource(url)
    assert browser.toPlainText() == "Localized source"
    browser.document().setBaseUrl(url)
    assert browser.document().baseUrl() == url.toString()


@pytest.mark.parametrize("value,type_,default_int", (
    (None, QJsonValue.Null, -1), (True, QJsonValue.Bool, -1), (False, QJsonValue.Bool, -1),
    (123, QJsonValue.Double, 123), (7.0, QJsonValue.Double, 7), (1.25, QJsonValue.Double, -1),
    (2147483648, QJsonValue.Double, -1), ("123", QJsonValue.String, -1),
    ("", QJsonValue.String, -1), ([1, None], QJsonValue.Array, -1),
    ([], QJsonValue.Array, -1), ({}, QJsonValue.Object, -1), ({"x": False}, QJsonValue.Object, -1),
))
def test_value_types(value, type_, default_int):
    """JSON types remain distinct even where Python compares their values equal."""
    wrapper = QJsonValue.fromVariant(value)
    assert wrapper.type() == type_
    assert wrapper.toVariant() == value
    assert wrapper.toInt(-1) == default_int
    assert wrapper == QJsonValue(wrapper)
    assert (wrapper == QJsonValue(True)) is (value is True)


@pytest.mark.parametrize("value", (
    [], {}, [1, 2, 3], {"empty": {}}, {"empty": []},
    [None, True, False], {"nested": {"arr": ["blue", "海", 1.5]}},
    {"newline": "\n\r\t\u0000"}, {"emoji": "🪁"}, {"quotes": '"\\"'},
    [{"z": False, "a": {"b": []}}], ["[]", "{}", ' " '],
))
@pytest.mark.parametrize("format", (QJsonDocument.Indented, QJsonDocument.Compact))
def test_document_round_trip(value, format):
    """Both layouts preserve Unicode, nested containers and their JSON types."""
    doc = QJsonDocument.fromVariant(value)
    assert doc.isArray() == isinstance(value, list)
    assert doc.isObject() == isinstance(value, dict)
    assert not doc.isNull() and not doc.isEmpty()
    serialized = doc.toJson(format)
    assert isinstance(serialized, QByteArray)
    assert bytes(serialized).endswith(b"\n") == (format == QJsonDocument.Indented)
    assert json.loads(bytes(serialized)) == value
    assert QJsonDocument.fromJson(serialized) == doc


@pytest.mark.parametrize("raw,code,offset", (
    (b"", QJsonParseError.IllegalValue, 0),
    (b"  null", QJsonParseError.IllegalValue, 2),
    (b'{"a" 1}', QJsonParseError.MissingNameSeparator, 5),
    (b'{"a": 1', QJsonParseError.UnterminatedObject, 7),
    (b'[1,', QJsonParseError.UnterminatedArray, 3),
    (b'[1 2]', QJsonParseError.MissingValueSeparator, 3),
    (b'[1]!', QJsonParseError.GarbageAtEnd, 3),
    ('["é" true]'.encode(), QJsonParseError.MissingValueSeparator, 6),
    (b'["\xff"]', QJsonParseError.IllegalUTF8String, 2),
    (b'["abc', QJsonParseError.UnterminatedString, 5),
))
def test_json_error_offsets(raw, code, offset):
    """Diagnostics identify a byte offset and reset on a subsequent parse."""
    error = QJsonParseError()
    assert QJsonDocument.fromJson(QByteArray(raw), error).isNull()
    assert (error.error, error.offset) == (code, offset)
    assert error.errorString() != "no error"
    assert QJsonDocument.fromJson(b"[]", error).isArray()
    assert (error.error, error.offset) == (QJsonParseError.NoError, 0)


def test_nested_layout_and_variants():
    """Four-space indentation, sorted keys and nested wrapper interop."""
    doc = QJsonDocument({"b": QJsonValue([2, {"c": True}]), "a": "é"})
    assert doc.toJson() == '{\n    "a": "é",\n    "b": [\n        2,\n        {\n            "c": true\n        }\n    ]\n}\n'.encode()
    assert doc.object()["b"].toArray()[1]["c"].toBool()
    assert doc["nonexistent"].isUndefined()
    variant = doc.toVariant()
    variant["b"].append(3)
    assert doc.toVariant() == {"a": "é", "b": [2, {"c": True}]}
    assert doc.toJson(QJsonDocument.Compact) == '{"a":"é","b":[2,{"c":true}]}'.encode()
