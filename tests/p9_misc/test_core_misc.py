"""Variant boundaries, selector priority, regex iteration and logging."""

from datetime import date, datetime, time
import sys

import pytest

from kestrelui.QtCore import (
    QByteArray, QDataStream, QDate, QDateTime, QFileSelector, QLocale, QLoggingCategory,
    QIODevice, QMessageLogger, QMetaType, QRegularExpression, QRegularExpressionMatchIterator, QSettings,
    QStringListModel, QTime, QUrl, QVariant, QWinEventNotifier, Qt, qInstallMessageHandler,
)
from kestrelui.QtGui import QColor, QStandardItemModel


@pytest.mark.parametrize(("value", "method", "expected"), [
    ("54", "toInt", (54, True)), ("  -7  ", "toLongLong", (-7, True)),
    ("", "toInt", (0, False)), ("12a", "toUInt", (0, False)),
    ("2.1", "toInt", (0, False)), ("7_1", "toInt", (0, False)),
    ("-1", "toUInt", (0, False)), (2**31, "toInt", (0, False)),
    ("0.5", "toDouble", (.5, True)), ("bad", "toFloat", (0., False)),
    (12.5, "toInt", (13, True)), (-2.5, "toInt", (-3, True)),
    (12, "toDouble", (12., True)), (False, "toInt", (0, True)),
    (True, "toDouble", (1., True)), (True, "toString", "true"),
    (False, "toString", "false"), (25, "toString", "25"),
    ("FALSE", "toBool", False), ("yes", "toBool", True), ("0", "toBool", False),
    ("", "toBool", False), (0., "toBool", False), (1., "toBool", True),
    (b"12", "toInt", (12, True)), ("aé", "toByteArray", QByteArray("aé".encode())),
    ([1, "a"], "toStringList", ["1", "a"]), ("a", "toStringList", ["a"]),
    ((1, 2), "toList", [1, 2]), ({"a": 3}, "toMap", {"a": 3}),
    ({"a": 3}, "toHash", {"a": 3}), ({}, "toList", []),
    ("#202a31", "toColor", QColor("#202a31")), (QColor("#202a31"), "toString", "#202a31"),
    ("bogus", "toColor", QColor()), ("2024-02-29", "toDate", QDate(2024, 2, 29)),
    ("2023-02-29", "toDate", QDate()), (date(2000, 1, 1), "toString", "2000-01-01"),
    (time(1, 2, 3), "toTime", QTime(1, 2, 3)), (datetime(2000, 1, 1), "toDate", QDate(2000, 1, 1)),
    (QDate(2024, 2, 29), "toDateTime", QDateTime(QDate(2024, 2, 29), QTime(0, 0))),
    (QUrl("https://example.com"), "toString", "https://example.com"),
])
def test_typed_variant_accessors(value, method, expected):
    variant = QVariant(value)
    assert getattr(variant, method)() == expected


@pytest.mark.parametrize(("name", "id_", "size"), [
    ("bool", 1, 1), ("int", 2, 4), ("unsigned int", 3, 4), ("qint64", 4, 8),
    ("qulonglong", 5, 8), ("double", 6, 8), ("QChar", 7, 2), ("QDate", 14, 8),
    ("QTime", 15, 4), ("QRect", 19, 16), ("QRectF", 20, 32), ("QSize", 21, 8),
    ("QLineF", 24, 32), ("QPoint", 25, 8), ("QUuid", 30, 16), ("short", 33, 2),
    ("float", 38, 4), ("signed char", 40, 1), ("void", 43, 0), ("QColor", 67, 16),
    ("QVector3D", 83, 12), ("NotRegistered", 0, 0),
])
def test_metatype_ids_and_sizes(name, id_, size):
    assert QMetaType.type(name) == id_
    obj = QMetaType(id_)
    assert obj.id() == id_
    assert obj.sizeOf() == QMetaType.sizeOf(id_) == size
    assert obj.isRegistered() == QMetaType.isRegistered(id_) == bool(id_)
    if id_:
        assert QMetaType.type(obj.typeName()) == id_


@pytest.mark.parametrize(("value", "target", "ok"), [
    ("20", QVariant.Int, True), ("two", QVariant.Int, False), (False, QMetaType.QString, True),
    (True, int, True), (32, b"double", True), ("2000-01-01", QDate, True),
    ("2023-02-29", QDate, False), ({},"QString", False), (QVariant(), QMetaType.Int, False),
    ([1, "foo"], QVariant.StringList, True),
])
def test_convert_updates_type_even_on_failed_cast(value, target, ok):
    source = QVariant(value)
    original = QVariant(source)
    matched_type = target if isinstance(target, int) else QMetaType.type(
        "int" if target is int else target.__name__ if isinstance(target, type) else target)
    assert source.convert(target) is ok
    assert source.userType() == matched_type
    assert source.isNull() == (not ok)
    assert original == QVariant(value)


@pytest.mark.parametrize("value", [None, True, False, 0, 2**63, .5, "Grün", [1, "a"], {"key": [1, 2]}, ["x", "y"]])
def test_settings_stream_and_models_unwrap_values(value, tmp_path):
    wrapped = QVariant(value)
    path = str(tmp_path / "variants.ini")
    settings = QSettings(path, QSettings.IniFormat)
    settings.setValue("field", wrapped)
    settings.sync()
    assert QSettings(path, QSettings.IniFormat).value("field") == value
    assert settings.value("missing", wrapped) == value
    encoded = QByteArray()
    QDataStream(encoded, QIODevice.WriteOnly).writeQVariant(wrapped)
    assert QDataStream(encoded).readQVariant() == value
    model = QStandardItemModel(1, 1)
    index = model.index(0, 0)
    assert model.setData(index, wrapped)
    assert model.data(index) == value
    assert model.setItemData(index, {Qt.UserRole: QVariant([wrapped])})
    assert index.data(Qt.UserRole) == [value]


def test_variant_clear_swap_and_list_model():
    left, right = QVariant(), QVariant("text")
    assert not left.isValid() and left.value() is None
    left.swap(right)
    assert left.type() == QVariant.Type.String and not right.isValid()
    model = QStringListModel(["old"])
    index = model.index(0, 0)
    assert model.setData(index, left)
    assert index.data() == "text"
    left.clear()
    assert left.isNull() and not left.isValid()


@pytest.mark.parametrize(("pattern", "subject", "expected"), [
    (r"(?P<x>[a-z]+)-(\d+)", "a-2 xyz-68", [("a-2", 0, 3), ("xyz-68", 4, 10)]),
    (r"a*", "aba", [("a", 0, 1), ("", 1, 1), ("a", 2, 3), ("", 3, 3)]),
    (r"(?=.)|.", "äb", [("", 0, 0), ("ä", 0, 1), ("", 1, 1), ("b", 1, 2)]),
    (r"(a)?b", "b ab", [("b", 0, 1), ("ab", 2, 4)]),
    (r"\d+", "no match", []), (r"\w", "é字", [("é", 0, 1), ("字", 1, 2)]),
    (r"^", "", [("", 0, 0)]), (r"look(?=!)", "look! look?", [("look", 0, 4)]),
])
@pytest.mark.parametrize("copy_after_peek", [False, True])
def test_global_iterator_order_lookahead_and_copy(pattern, subject, expected, copy_after_peek):
    regex = QRegularExpression(pattern)
    iterator = regex.globalMatch(subject)
    assert iterator.isValid() and iterator.regularExpression() == regex
    if copy_after_peek:
        assert iterator.hasNext() == bool(expected)
    other = QRegularExpressionMatchIterator(iterator)
    while iterator.hasNext():
        assert iterator.peekNext().capturedTexts() == other.peekNext().capturedTexts()
        assert iterator.next().capturedStart() == other.next().capturedStart()

    hits = [(match.captured(), match.capturedStart(), match.capturedEnd())
            for match in regex.globalMatch(subject)]
    assert hits == expected
    assert not iterator.next().hasMatch()


@pytest.mark.parametrize(("offset", "anchored", "expected"), [
    (0, False, [0, 2, 4]), (1, False, [2, 4]), (2, False, [2, 4]),
    (-1, False, [4]), (-2, False, [4]), (-5, False, [0, 2, 4]),
    (0, True, [0]), (1, True, []), (2, True, [2]), (-1, True, [4]),
])
def test_global_options_and_offsets(offset, anchored, expected):
    regex = QRegularExpression("a", QRegularExpression.CaseInsensitiveOption)
    option = regex.AnchoredMatchOption if anchored else regex.NoMatchOption
    matches = regex.globalMatch("A-a-A", offset, regex.NormalMatch, option)
    assert matches.matchType() == regex.NormalMatch and matches.matchOptions() == option
    assert [match.capturedStart() for match in matches] == expected


def test_capture_groups_and_iterator_failures():
    regex = QRegularExpression(r"(?P<key>[a-z]+)=(\d+)(x)?")
    hit = regex.globalMatch("rate=10 speed=22x").next()
    assert hit.captured("key") == "rate"
    assert hit.capturedStart(2) == 5 and hit.capturedLength(2) == 2
    assert hit.capturedStart(3) == -1 and hit.captured("unknown") == ""
    assert regex.captureCount() == 3 and regex.namedCaptureGroups() == ["", "key", "", ""]
    assert not QRegularExpression("[").globalMatch("x").isValid()
    assert not regex.globalMatch("note", -5).isValid()
    assert not regex.globalMatch("note", 5).isValid()
    assert regex.globalMatch("rate=10", matchType=regex.NoMatch).isValid()
    assert not regex.globalMatch("rate=10", matchType=regex.NoMatch).hasNext()
    partial = QRegularExpression("abc").globalMatch("ab", matchType=regex.PartialPreferCompleteMatch).next()
    assert partial.hasPartialMatch() and partial.captured() == "ab"


@pytest.mark.parametrize("language", ["de_DE", "en_US"])
@pytest.mark.parametrize("extra", ["", "holiday", "missing"])
@pytest.mark.parametrize("url", [False, True])
def test_file_selector_priority_nesting_and_url(language, extra, url, tmp_path, monkeypatch):
    import kestrelui.core.fileselector as module

    old_locale = QLocale()
    QLocale.setDefault(QLocale(language))
    monkeypatch.setattr(module, "_platform_selectors", lambda: ["linux", "unix"])
    monkeypatch.setattr(module, "_environment_selectors", lambda: ())
    monkeypatch.delenv("QT_NO_BUILTIN_SELECTORS", raising=False)
    try:
        for directory in ("", "+de", "+linux", "+de/+linux", "+holiday", "+holiday/+linux"):
            child = tmp_path / directory
            child.mkdir(parents=True, exist_ok=True)
            (child / "menu.txt").write_text(directory)
        selector = QFileSelector()
        selector.setExtraSelectors([extra] if extra else [])
        base = tmp_path / "menu.txt"
        expected = ("+holiday/+linux" if extra == "holiday" else
                    "+de/+linux" if language == "de_DE" else "+linux")
        assert selector.extraSelectors() == ([extra] if extra else [])
        if url:
            source = QUrl.fromLocalFile(str(base))
            source.setQuery("a=1")
            source.setFragment("part")
            selected = selector.select(source)
            assert selected.toLocalFile() == (tmp_path / expected / "menu.txt").as_posix()
            assert selected.query() == "a=1" and selected.fragment() == "part"
            other = QUrl("https://example.org/menu.txt")
            assert selector.select(other) == other
        else:
            assert selector.select(base) == str(tmp_path / expected / "menu.txt")
        base.unlink()
        assert selector.select(base) == str(base)
    finally:
        QLocale.setDefault(old_locale)


@pytest.mark.parametrize("severity", ["debug", "info", "warning", "critical"])
@pytest.mark.parametrize("category", ["report", "", "overridden"])
def test_message_logger_context_and_categories(severity, category):
    events = []
    old = qInstallMessageHandler(lambda kind, context, text: events.append((kind, context, text)))
    try:
        logger = QMessageLogger("module.py", 35, "work", category or "default")
        log = getattr(logger, severity)
        if category == "overridden":
            log(QLoggingCategory("run"), "value=%d", 4)
        else:
            log("value=%d", 4)
        _, context, message = events[0]
        assert len(events) == 1 and message == "value=4"
        expected = "run" if category == "overridden" else category or "default"
        assert (context.file, context.line, context.function, context.category) == ("module.py", 35, "work", expected)
    finally:
        qInstallMessageHandler(old)


@pytest.mark.skipif(sys.platform == "win32", reason="off-platform behavior")
def test_win_notifier_requires_windows():
    with pytest.raises(NotImplementedError, match="Windows"):
        QWinEventNotifier()


@pytest.mark.parametrize("archive", [False, True])
def test_file_selector_mounted_resources(archive, tmp_path, monkeypatch):
    from zipfile import ZipFile

    from kestrelui.QtCore import QResource

    monkeypatch.setenv("QT_NO_BUILTIN_SELECTORS", "1")
    mount = tmp_path / "app.zip" if archive else tmp_path
    entries = {"parts/menu.xml": "<menu/>", "parts/+night/menu.xml": "<night/>",
               "parts/+night/+wide/menu.xml": "<wide/>"}
    if archive:
        with ZipFile(mount, "w") as table:
            for name, text in entries.items():
                table.writestr(name, text)
    else:
        for name, text in entries.items():
            entry = mount / name
            entry.parent.mkdir(parents=True, exist_ok=True)
            entry.write_text(text)
    assert QResource.registerResource(str(mount), "/package")
    try:
        selector = QFileSelector()
        selector.setExtraSelectors(["night", "wide"])
        assert selector.select(":/package/parts/menu.xml") == ":/package/parts/+night/+wide/menu.xml"
        url = QUrl("qrc:/package/parts/menu.xml?q=1#theme")
        assert selector.select(url) == QUrl("qrc:/package/parts/+night/+wide/menu.xml?q=1#theme")
    finally:
        QResource.unregisterResource(str(mount), "/package")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux selector behavior")
def test_file_selector_uses_host_linux_token(tmp_path):
    base = tmp_path / "data"
    base.touch()
    target = tmp_path / "+linux" / "data"
    target.parent.mkdir()
    target.touch()
    assert "linux" in QFileSelector().allSelectors()
    assert QFileSelector().select(base) == str(target)
