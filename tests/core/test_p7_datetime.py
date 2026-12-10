"""Qt patterns, Gregorian arithmetic and time-zone boundaries."""

from datetime import date, datetime, time, timezone
import os

import pytest

from kestrelui.QtCore import QDate, QDateTime, QFileInfo, QLocale, QTime, QTimeZone, Qt


@pytest.mark.parametrize("day", (
    date(1582, 10, 15), date(1900, 1, 1), date(1970, 1, 1), date(1999, 12, 31),
    date(2023, 1, 1), date(2024, 2, 29), date(2024, 3, 5), date(9999, 12, 31),
))
@pytest.mark.parametrize("pattern", (
    "yyyy-MM-dd", "dddd, d MMMM yyyy", "ddd MMM dd yyyy",
    "d 'of' MMMM yyyy", "'On' d.M.yyyy 'it''s' dddd",
    Qt.ISODate, Qt.TextDate, Qt.RFC2822Date,
))
def test_date_patterns(day, pattern):
    """Textual labels, quoted literals and standard formats round-trip."""
    actual = QDate(day)
    text = actual.toString(pattern)
    assert text
    assert QDate.fromString(text, pattern) == actual
    assert actual.toPyDate() == day
    assert QDate.fromJulianDay(actual.toJulianDay()) == actual


@pytest.mark.parametrize("clock", (
    time(0, 0, 0, 0), time(1, 2, 3, 4000), time(11, 59, 59, 999000), time(12, 0, 0, 70000),
    time(13, 2, 5, 120000), time(23, 59, 59, 990000),
))
@pytest.mark.parametrize("pattern", (
    "hh:mm:ss.zzz AP", "h:m:s.z ap", "H:mm:ss.zzz",
    "HH 'hours' mm 'minutes' ss.zzz", "h''m''s.zzz A", Qt.ISODateWithMs,
))
def test_time_patterns(clock, pattern):
    """Twelve-hour, 24-hour and fractional fields retain the original time."""
    actual = QTime(clock)
    text = actual.toString(pattern)
    assert QTime.fromString(text, pattern) == actual


@pytest.mark.parametrize("source,shift,expected", (
    ((2024, 1, 31), 1, (2024, 2, 29)), ((2023, 1, 31), 1, (2023, 2, 28)),
    ((2024, 3, 31), -1, (2024, 2, 29)), ((2024, 12, 31), 2, (2025, 2, 28)),
    ((2024, 2, 29), 12, (2025, 2, 28)), ((2024, 5, 31), -15, (2023, 2, 28)),
    ((2024, 1, 31), 0, (2024, 1, 31)), ((1582, 9, 15), 1, (1582, 10, 15)),
))
def test_month_end(source, shift, expected):
    """Month arithmetic crosses year boundaries and clamps the destination day."""
    assert QDate(*source).addMonths(shift) == QDate(*expected)


@pytest.mark.parametrize("millis", (-2_147_483_649_123, -1_001, -999, -1, 0, 1, 999, 1000, 1_709_251_234_567))
@pytest.mark.parametrize("spec,offset", ((Qt.UTC, 0), (Qt.OffsetFromUTC, 19800), (Qt.TimeZone, 0)))
def test_epoch_milliseconds(millis, spec, offset):
    """Conversion retains exact milliseconds on both sides of the epoch."""
    if spec == Qt.TimeZone:
        spec = QTimeZone("Europe/Berlin")
    value = QDateTime.fromMSecsSinceEpoch(millis, spec, offset)
    assert value.isValid()
    assert value.toMSecsSinceEpoch() == millis
    assert value.toSecsSinceEpoch() == millis // 1000
    assert value.toUTC() == value
    assert value.toOffsetFromUtc(-14400) == value
    assert hash(value.toUTC()) == hash(value)


def test_calendar_metadata():
    """Calendar and ISO week metadata use proleptic Gregorian dates."""
    leap = QDate(2024, 2, 29)
    assert leap.getDate() == (2024, 2, 29)
    assert leap.dayOfWeek() == Qt.Thursday
    assert leap.dayOfYear() == 60
    assert leap.daysInMonth() == 29
    assert leap.daysInYear() == 366
    assert leap.addYears(1) == QDate(2025, 2, 28)
    assert leap.daysTo(leap.addDays(-7)) == -7
    assert QDate(2023, 1, 1).weekNumber() == (52, 2022)
    assert QDate(1582, 10, 15).toJulianDay() == 2299161
    assert QDate(1582, 10, 4).addDays(1) == QDate(1582, 10, 5)
    assert QDate(2023, 2, 29).isNull()
    assert repr(QDate(2024, 1, 31)) == "kestrelui.QtCore.QDate(2024, 1, 31)"


def test_time_wrap_and_precision():
    """Arithmetic wraps at midnight and truncates Python microseconds."""
    end = QTime(23, 59, 59, 999)
    start = QTime(0, 0)
    assert end.addMSecs(1) == start
    assert start.addSecs(-1) == QTime(23, 59, 59)
    assert end.secsTo(start) == -86399
    assert start.msecsTo(end) == 86399999
    assert QTime(time(0, 0, 0, 1999)).toPyTime() == time(0, 0, 0, 1000)
    assert not QTime(24, 0).isValid()
    assert QTime().isNull()


def test_berlin_gap_and_fold():
    """Nonexistent wall times are invalid and repeated instants stay distinct."""
    berlin = QTimeZone(b"Europe/Berlin")
    assert berlin.isValid() and bytes(berlin.id()) == b"Europe/Berlin"
    assert not QDateTime(QDate(2024, 3, 31), QTime(2, 30), berlin).isValid()
    before = QDateTime(QDate(2024, 3, 31), QTime(1, 30), berlin)
    after = before.addSecs(3600)
    assert after.time() == QTime(3, 30)
    assert before.offsetFromUtc() == 3600
    assert after.offsetFromUtc() == 7200
    first = QDateTime.fromString("2024-10-27T00:30:00Z", Qt.ISODate).toTimeZone(berlin)
    second = first.addSecs(3600)
    assert first.time() == second.time() == QTime(2, 30)
    assert first.secsTo(second) == 3600
    assert first < second
    assert second.toPyDateTime().fold == 1


@pytest.mark.parametrize("text,format,expected", (
    ("2024-03-05T12:30:45Z", Qt.ISODate, "2024-03-05T12:30:45Z"),
    ("2024-03-05T12:30:45.006-03:30", Qt.ISODateWithMs, "2024-03-05T12:30:45.006-03:30"),
    ("Tue, 05 Mar 2024 12:30:45 +0100", Qt.RFC2822Date, "05 Mar 2024 12:30:45 +0100"),
    ("Tue Mar 5 12:30:45 2024 GMT", Qt.TextDate, "Tue Mar 5 12:30:45 2024 GMT"),
    ("2024-03-05 12:30:45 UTC+02:00", "yyyy-MM-dd HH:mm:ss t", "2024-03-05 12:30:45 UTC+02:00"),
))
def test_datetime_formats(text, format, expected):
    """ISO, RFC, text and custom zone-bearing patterns parse and render."""
    value = QDateTime.fromString(text, format)
    assert value.isValid()
    assert value.toString(format) == expected


def test_time_spec_and_python():
    """Changing interpretation preserves the wall time, unlike zone conversion."""
    source = datetime(2024, 2, 29, 1, 2, 3, 456789, timezone.utc)
    value = QDateTime(source)
    assert value.timeSpec() == Qt.UTC
    assert value.toPyDateTime() == source.replace(microsecond=456000)
    moved = value.toOffsetFromUtc(3600)
    assert moved.time() == QTime(2, 2, 3, 456)
    moved.setTimeSpec(Qt.UTC)
    assert value.secsTo(moved) == 3600
    assert moved.time() == QTime(2, 2, 3, 456)
    assert QDateTime.currentDateTimeUtc().timeSpec() == Qt.UTC
    assert abs(QDateTime.currentDateTime().toMSecsSinceEpoch() - QDateTime.currentMSecsSinceEpoch()) < 2000
    assert QDate.currentDate().isValid() and QTime.currentTime().isValid()


def test_locale_date_formats(monkeypatch):
    """Qt default locale formats delegate to the locale's calendar data."""
    monkeypatch.setattr(QLocale, "_default", QLocale("de_DE"))
    value = QDate(2024, 3, 5)
    rendered = value.toString(Qt.DefaultLocaleLongDate)
    assert rendered == "Dienstag, 5. März 2024"
    assert QDate.fromString(rendered, Qt.DefaultLocaleLongDate) == value


def test_file_timestamp_precision(tmp_path):
    """File information exposes an exact millisecond timestamp and invalid sentinel."""
    path = tmp_path / "file"
    path.touch()
    ns = 1_709_251_234_567_892_000
    os.utime(path, ns=(ns, ns))
    value = QFileInfo(path).lastModified()
    assert isinstance(value, QDateTime)
    assert value.toMSecsSinceEpoch() == ns // 1_000_000
    assert isinstance(value.toPyDateTime(), datetime)
    assert not QFileInfo(tmp_path / "missing").lastModified().isValid()


@pytest.mark.parametrize("julian,parts", (
    (0, (-4714, 11, 24)),
    (1_721_425, (-1, 12, 31)),
    (1_721_426, (1, 1, 1)),
    (-784_350_574_879, (-2147483648, 1, 1)),
    (784_354_017_364, (2147483647, 12, 31)),
))
def test_extended_gregorian_range(julian, parts):
    """Julian conversion also covers dates outside Python's date range."""
    value = QDate(*parts)
    assert value.isValid()
    assert QDate.isValid(*parts)
    assert value.toJulianDay() == julian
    assert QDate.fromJulianDay(julian).getDate() == parts
    assert QDate.fromString(value.toString("yyyy-MM-dd"), "yyyy-MM-dd") == value


def test_era_boundary():
    """Day, month and year arithmetic cross directly from 1 BCE to 1 CE."""
    before = QDate(-1, 12, 31)
    after = QDate(1, 1, 1)
    assert before < after and before.daysTo(after) == 1
    assert before.addDays(1) == after
    assert before.addMonths(1) == QDate(1, 1, 31)
    assert QDate(-1, 2, 29).addYears(1) == QDate(1, 2, 28)
    assert QDate.isLeapYear(-1)
    assert not QDate.isValid(0, 1, 1)
    assert QTime.isValid(23, 59, 59, 999) and not QTime.isValid(24, 0, 0)
    assert before.toPyDate() is None


def test_offset_zone_and_time_spec():
    """Fixed-zone IDs and the zone-less Qt.TimeZone spec follow their overloads."""
    zone = QTimeZone(b"UTC+02:30")
    assert zone == QTimeZone(9000)
    value = QDateTime(QDate(2024, 1, 1), QTime(), zone)
    assert value.isValid() and value.time() == QTime(0, 0)
    assert value.timeZoneAbbreviation() == "UTC+02:30"
    assert value.timeZone() == zone
    assert value.toTimeSpec(Qt.TimeZone).timeSpec() == Qt.LocalTime
    value.setTimeSpec(Qt.TimeZone)
    assert value.timeSpec() == Qt.LocalTime
    assert Qt.LocalDate == Qt.SystemLocaleDate


def test_rfc_time_and_invalid_clock():
    """RFC time parsing reads the clock from a dated string."""
    assert QTime.fromString("Tue, 05 Mar 2024 12:30:45 +0100", Qt.RFC2822Date) == QTime(12, 30, 45)
    assert not QTime.fromString("12:30:45", Qt.RFC2822Date).isValid()
    assert not QDateTime.fromString("2024-03-05 25:22", "yyyy-MM-dd HH:mm").isValid()


def test_pyqt_datetime_repr_and_component_constructor():
    """The repr uses PyQt's flattened date-time components and time spec."""
    local = QDateTime(2024, 3, 5, 12, 30)
    assert local.date() == QDate(2024, 3, 5)
    assert local.time() == QTime(12, 30)
    assert repr(local) == "kestrelui.QtCore.QDateTime(2024, 3, 5, 12, 30, 0, 0)"
    utc = QDateTime(2024, 3, 5, 12, 30, 1, 2, Qt.UTC)
    assert repr(utc) == "kestrelui.QtCore.QDateTime(2024, 3, 5, 12, 30, 1, 2, kestrelui.QtCore.Qt.TimeSpec(1))"
    fixed = QDateTime(2024, 3, 5, 12, 30, 1, 2, Qt.OffsetFromUTC, 3600)
    assert fixed.offsetFromUtc() == 3600
    assert fixed.date() == local.date()
