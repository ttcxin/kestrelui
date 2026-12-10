"""Calendar dates, wall times, and timestamp conversions."""

import calendar
from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from enum import IntEnum
from functools import total_ordering
import os
from pathlib import Path
import re
from time import monotonic_ns, time_ns
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from ._datetime_format import format_pattern, parse_pattern
from ._gregorian import (
    JULIAN_ORIGIN, _ExtendedDate, astronomical_year, calendar_year, date_from_julian, date_value,
)
from .bytearray import QByteArray
from .qt import Qt


_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_DAY_MS = 86_400_000
_LOCALE_FORMATS = {Qt.SystemLocaleDate, Qt.LocaleDate, Qt.SystemLocaleShortDate,
                   Qt.SystemLocaleLongDate, Qt.DefaultLocaleShortDate, Qt.DefaultLocaleLongDate}


def _locale_format(value, fmt, has_date, has_time):
    from .locale import QLocale

    loc = QLocale.system() if fmt in (Qt.SystemLocaleDate, Qt.SystemLocaleShortDate,
                                      Qt.SystemLocaleLongDate) else QLocale()
    width = loc.LongFormat if fmt in (Qt.SystemLocaleLongDate, Qt.DefaultLocaleLongDate) else loc.ShortFormat
    if has_date and has_time:
        pattern = loc.dateTimeFormat(width)
    else:
        pattern = loc.dateFormat(width) if has_date else loc.timeFormat(width)
    return loc, pattern


def _whole_seconds(ms):
    return abs(ms) // 1000 * (-1 if ms < 0 else 1)


def _local_zone():
    key = os.environ.get("TZ")
    if key:
        try:
            return ZoneInfo(key.lstrip(":"))
        except (ZoneInfoNotFoundError, ValueError):
            pass
    try:
        path = Path("/etc/localtime")
        resolved = str(path.resolve())
        if "/zoneinfo/" in resolved:
            return ZoneInfo(resolved.split("/zoneinfo/", 1)[1])
        with path.open("rb") as data:
            return ZoneInfo.from_file(data)
    except (OSError, ZoneInfoNotFoundError, ValueError):
        return datetime.now().astimezone().tzinfo


def _offset_text(seconds, colon=True):
    minutes = abs(seconds) // 60
    return f"{'-' if seconds < 0 else '+'}{minutes // 60:02}{':' if colon else ''}{minutes % 60:02}"


def _parse_zone(text):
    if not text:
        return Qt.LocalTime, 0
    if text.upper() in ("UTC", "GMT", "Z"):
        return Qt.UTC, 0
    match = re.fullmatch(r"(?:UTC|GMT)?([+-])([0-9]{1,2})(?::?([0-9]{2}))?", text, re.I)
    if match:
        sign, hours, minutes = match.groups()
        hours, minutes = int(hours), int(minutes or 0)
        if hours >= 24 or minutes >= 60:
            raise ValueError("invalid UTC offset")
        return Qt.OffsetFromUTC, (hours * 3600 + minutes * 60) * (-1 if sign == "-" else 1)
    return QTimeZone(text), 0


class QTimeZone:
    """IANA time zone or fixed UTC offset, backed by Python's zoneinfo."""

    def __init__(self, zoneId=None):
        self._tz = None
        self._id = b""
        if isinstance(zoneId, QTimeZone):
            self._tz, self._id = zoneId._tz, zoneId._id
        elif isinstance(zoneId, int) and abs(zoneId) <= 14 * 3600:
            self._id = ("UTC" + (_offset_text(zoneId) if zoneId else "")).encode()
            self._tz = timezone(timedelta(seconds=zoneId), self._id.decode())
        elif isinstance(zoneId, (str, bytes, bytearray, QByteArray)):
            try:
                name = zoneId if isinstance(zoneId, str) else bytes(zoneId).decode("ascii")
                if re.fullmatch(r"UTC[+-][0-9]{2}:[0-9]{2}", name):
                    _, offset = _parse_zone(name)
                    fixed = QTimeZone(offset)
                    self._tz, self._id = fixed._tz, fixed._id
                else:
                    self._tz = ZoneInfo(name)
                    self._id = name.encode("ascii")
            except (ZoneInfoNotFoundError, ValueError, UnicodeError):
                pass

    @classmethod
    def _from_tz(cls, tz):
        result = cls()
        result._tz = tz
        key = getattr(tz, "key", None)
        result._id = (key or str(tz)).encode()
        return result

    def isValid(self):
        """Return whether this zone can represent timestamps."""
        return self._tz is not None

    def id(self):
        """Return the IANA or fixed-offset identifier."""
        return QByteArray(self._id)

    def offsetFromUtc(self, atDateTime):
        """Return the total offset in seconds at the given instant."""
        if not atDateTime.isValid() or not self.isValid():
            return 0
        return int(atDateTime._value.astimezone(self._tz).utcoffset().total_seconds())

    def abbreviation(self, atDateTime):
        """Return the abbreviated zone name at the given instant."""
        if not atDateTime.isValid() or not self.isValid():
            return ""
        return atDateTime._value.astimezone(self._tz).tzname() or ""

    @staticmethod
    def utc():
        """Return the UTC zone."""
        return QTimeZone(0)

    @staticmethod
    def systemTimeZone():
        """Return the system's local time zone."""
        return QTimeZone._from_tz(_local_zone())

    @staticmethod
    def systemTimeZoneId():
        """Return the local zone identifier."""
        return QTimeZone.systemTimeZone().id()

    @staticmethod
    def availableTimeZoneIds():
        """Return IANA identifiers in sorted order."""
        return [QByteArray(name.encode()) for name in sorted(available_timezones())]

    @staticmethod
    def isTimeZoneIdAvailable(zoneId):
        """Return whether the IANA identifier can be loaded."""
        return QTimeZone(zoneId).isValid()

    def __eq__(self, other):
        if not isinstance(other, QTimeZone):
            return NotImplemented
        return self._id == other._id

    def __hash__(self):
        return hash(self._id)

    def __repr__(self):
        args = repr(self._id) if self.isValid() else ""
        return f"kestrelui.QtCore.QTimeZone({args})"


@total_ordering
class _TemporalValue:
    def _key(self):
        return self._value

    def __eq__(self, other):
        if type(self) is not type(other):
            return NotImplemented
        return self._key() == other._key()

    def __lt__(self, other):
        if type(self) is not type(other):
            return NotImplemented
        left, right = self._key(), other._key()
        return right is not None and (left is None or left < right)

    def __hash__(self):
        return hash(self._key())

    def isValid(self):
        """Return whether the represented date or time is valid."""
        return self._value is not None

    def isNull(self):
        """Return whether the date or time has no value."""
        return not self.isValid()


class QDate(_TemporalValue):
    """Proleptic Gregorian calendar date with no year zero."""

    class MonthNameType(IntEnum):
        """Select the form of a localized calendar name."""

        DateFormat, StandaloneFormat = range(2)

    DateFormat, StandaloneFormat = MonthNameType

    def __init__(self, year=None, month=None, day=None, cal=None):
        if cal is not None:
            self._value = cal.dateFromParts(year, month, day)._value
        elif isinstance(year, QDate) and month is None:
            self._value = year._value
        elif isinstance(year, (date, _ExtendedDate)) and month is None:
            self._value = date_value(year.year, year.month, year.day)
        else:
            self._value = None
            if year is not None or month is not None or day is not None:
                self.setDate(year, month, day)

    def setDate(self, year, month, day):
        """Set the date and report whether the components are valid."""
        try:
            self._value = date_value(year, month, day)
        except (ValueError, OverflowError):
            self._value = None
        return self.isValid()

    def isValid(self, month=None, day=None):
        """Check this date or validate components via QDate.isValid(year, month, day)."""
        if isinstance(self, QDate):
            return self._value is not None
        return QDate(self, month, day).isValid()

    def _key(self):
        return self._value.toordinal() if self._value is not None else None

    def year(self):
        """Return the calendar year, or zero for an invalid date."""
        return self._value.year if self._value else 0

    def month(self):
        """Return the month from 1 to 12, or zero when invalid."""
        return self._value.month if self._value else 0

    def day(self):
        """Return the day of the month, or zero when invalid."""
        return self._value.day if self._value else 0

    def getDate(self):
        """Return the year, month and day as a tuple."""
        return self.year(), self.month(), self.day()

    @staticmethod
    def longMonthName(month, type=DateFormat):
        """Return the system locale's full month name."""
        from .locale import QLocale

        locale = QLocale.system()
        method = locale.standaloneMonthName if type == QDate.StandaloneFormat else locale.monthName
        return method(month, QLocale.LongFormat)

    @staticmethod
    def shortMonthName(month, type=DateFormat):
        """Return the system locale's abbreviated month name."""
        from .locale import QLocale

        locale = QLocale.system()
        method = locale.standaloneMonthName if type == QDate.StandaloneFormat else locale.monthName
        return method(month, QLocale.ShortFormat)

    @staticmethod
    def longDayName(weekday, type=DateFormat):
        """Return the system locale's full weekday name, counting from Monday."""
        from .locale import QLocale

        return QLocale.system().dayName(weekday, QLocale.LongFormat)

    @staticmethod
    def shortDayName(weekday, type=DateFormat):
        """Return the system locale's abbreviated weekday name."""
        from .locale import QLocale

        return QLocale.system().dayName(weekday, QLocale.ShortFormat)

    def startOfDay(self, spec=Qt.LocalTime, offsetSeconds=0):
        """Return the first valid instant on this date in the requested zone."""
        return self._day_boundary(QTime(0, 0), spec, offsetSeconds, 1)

    def endOfDay(self, spec=Qt.LocalTime, offsetSeconds=0):
        """Return the last valid millisecond on this date in the requested zone."""
        return self._day_boundary(QTime(23, 59, 59, 999), spec, offsetSeconds, -1)

    def _day_boundary(self, time, spec, offset, direction):
        value = QDateTime(self, time, spec, offset)
        if value.isValid() or not self.toPyDate() or value._tz() is None:
            return value
        zone = value._zone if value._spec == Qt.TimeZone else value._spec
        initial = time.msecsSinceStartOfDay()
        for minutes in range(1, 1440):
            candidate = initial + direction * minutes * 60_000
            value = QDateTime(self, QTime.fromMSecsSinceStartOfDay(candidate), zone, offset)
            if value.isValid():
                lo, hi = (minutes - 1) * 60_000, minutes * 60_000
                while hi - lo > 1:
                    mid = (lo + hi) // 2
                    clock = QTime.fromMSecsSinceStartOfDay(initial + direction * mid)
                    if QDateTime(self, clock, zone, offset).isValid():
                        hi = mid
                    else:
                        lo = mid
                return QDateTime(self, QTime.fromMSecsSinceStartOfDay(initial + direction * hi), zone, offset)
        return QDateTime()

    def dayOfWeek(self):
        """Return the weekday number, Monday being 1."""
        return self._value.isoweekday() if self._value else 0

    def dayOfYear(self):
        """Return the one-based day of the year."""
        return self._value.toordinal() - QDate(self.year(), 1, 1)._value.toordinal() + 1 if self._value else 0

    def daysInMonth(self):
        """Return the length of the represented month."""
        return calendar.monthrange(astronomical_year(self.year()), self.month())[1] if self._value else 0

    def daysInYear(self):
        """Return the length of the represented year."""
        return 365 + self.isLeapYear(self.year()) if self._value else 0

    def weekNumber(self):
        """Return the ISO week and its corresponding year."""
        if not self._value:
            return 0, 0
        year, week, _ = self._value.isocalendar()
        return week, year

    def addDays(self, ndays):
        """Return the date shifted by whole days."""
        return self.fromJulianDay(self.toJulianDay() + ndays) if self._value else QDate()

    def addMonths(self, nmonths):
        """Shift by calendar months, clamping the day to the destination month."""
        if not self._value:
            return QDate()
        year, month = divmod(astronomical_year(self.year()) * 12 + self.month() - 1 + nmonths, 12)
        month += 1
        return QDate(calendar_year(year), month, min(self.day(), calendar.monthrange(year, month)[1]))

    def addYears(self, nyears):
        """Shift by calendar years, clamping leap day as necessary."""
        return self.addMonths(nyears * 12)

    def daysTo(self, other):
        """Return the signed number of days to the other date."""
        other = QDate(other)
        return other.toJulianDay() - self.toJulianDay() if self._value and other._value else 0

    @staticmethod
    def currentDate():
        """Return today's date in the local time zone."""
        return QDate(datetime.now(_local_zone()).date())

    @staticmethod
    def isLeapYear(year):
        """Return Gregorian leap-year status."""
        return year != 0 and calendar.isleap(astronomical_year(year))

    def toJulianDay(self):
        """Return the Julian day number in the proleptic Gregorian calendar."""
        return self._value.toordinal() + JULIAN_ORIGIN if self._value else -2**63

    @staticmethod
    def fromJulianDay(jd):
        """Construct the Gregorian date at the given Julian day number."""
        try:
            return QDate(date_from_julian(jd))
        except (ValueError, OverflowError):
            return QDate()

    def toPyDate(self):
        """Return a Python date when its year is representable, otherwise None."""
        return self._value if isinstance(self._value, date) else None

    def toString(self, format=Qt.TextDate):
        """Render the date using a Qt pattern or a standard format."""
        return _render(self, self._value, None, format) if self._value else ""

    @staticmethod
    def fromString(text, format=Qt.TextDate):
        """Parse a date in a Qt pattern or a standard format."""
        return _parse(QDate, text, format)

    def __repr__(self):
        args = f"{self.year()}, {self.month()}, {self.day()}" if self._value else ""
        return f"kestrelui.QtCore.QDate({args})"


class QTime(_TemporalValue):
    """Time of day with millisecond precision."""

    def __init__(self, h=None, m=None, s=0, ms=0):
        self._value = None
        self._started_at = None
        self._null = h is None and m is None
        if isinstance(h, QTime):
            self._value, self._null = h._value, h._null
            self._started_at = h._started_at
        elif isinstance(h, time):
            self._value = h.replace(microsecond=h.microsecond // 1000 * 1000, tzinfo=None)
        elif not self._null:
            self.setHMS(h, m, s, ms)

    def isValid(self, m=None, s=0, ms=0):
        """Check this time or its components via QTime.isValid(h, m, s, ms)."""
        if isinstance(self, QTime):
            return self._value is not None
        return QTime(self, m, s, ms).isValid()

    def isNull(self):
        """Return whether the time has the default null state."""
        return self._null

    def setHMS(self, h, m, s, ms=0):
        """Set hours, minutes, seconds and milliseconds."""
        self._null = False
        try:
            self._value = time(h, m, s, ms * 1000)
        except (ValueError, OverflowError):
            self._value = None
        return self.isValid()

    def hour(self):
        """Return the hour, or -1 when invalid."""
        return self._value.hour if self._value else -1

    def minute(self):
        """Return the minute, or -1 when invalid."""
        return self._value.minute if self._value else -1

    def second(self):
        """Return the second, or -1 when invalid."""
        return self._value.second if self._value else -1

    def msec(self):
        """Return the millisecond component, or -1 when invalid."""
        return self._value.microsecond // 1000 if self._value else -1

    def msecsSinceStartOfDay(self):
        """Return milliseconds since midnight, or zero when invalid."""
        return ((self.hour() * 60 + self.minute()) * 60 + self.second()) * 1000 + self.msec() if self._value else 0

    @staticmethod
    def fromMSecsSinceStartOfDay(msecs):
        """Construct a time from milliseconds since midnight."""
        if not 0 <= msecs < _DAY_MS:
            return QTime()
        seconds, ms = divmod(msecs, 1000)
        hours, seconds = divmod(seconds, 3600)
        minutes, seconds = divmod(seconds, 60)
        return QTime(hours, minutes, seconds, ms)

    def addSecs(self, secs):
        """Shift by seconds and wrap at midnight."""
        return self.addMSecs(secs * 1000)

    def addMSecs(self, ms):
        """Shift by milliseconds and wrap at midnight."""
        return self.fromMSecsSinceStartOfDay((self.msecsSinceStartOfDay() + ms) % _DAY_MS) if self._value else QTime()

    def secsTo(self, other):
        """Return the difference between the two whole-second fields."""
        other = QTime(other)
        if not self._value or not other._value:
            return 0
        return other.msecsSinceStartOfDay() // 1000 - self.msecsSinceStartOfDay() // 1000

    def msecsTo(self, other):
        """Return the signed millisecond difference within the day."""
        other = QTime(other)
        return other.msecsSinceStartOfDay() - self.msecsSinceStartOfDay() if self._value and other._value else 0

    @staticmethod
    def currentTime():
        """Return the current local wall time."""
        return QTime(datetime.now(_local_zone()).time())

    def toPyTime(self):
        """Return a Python time, or None for an invalid value."""
        return self._value

    def start(self):
        """Store the current time and start measuring elapsed milliseconds."""
        self._value = self.currentTime()._value
        self._null = False
        self._started_at = monotonic_ns()

    def elapsed(self):
        """Return the elapsed milliseconds since start or the stored time of day."""
        if self._started_at is not None:
            return (monotonic_ns() - self._started_at) // 1_000_000
        return self.msecsTo(self.currentTime()) % _DAY_MS

    def restart(self):
        """Return elapsed milliseconds and start the stopwatch again."""
        elapsed = self.elapsed()
        self.start()
        return elapsed

    def toString(self, format=Qt.TextDate):
        """Render the time using a Qt pattern or a standard format."""
        return _render(self, None, self._value, format) if self._value else ""

    @staticmethod
    def fromString(text, format=Qt.TextDate):
        """Parse a time in a Qt pattern or a standard format."""
        return _parse(QTime, text, format)

    def __repr__(self):
        args = f"{self.hour()}, {self.minute()}" if self._value else ""
        if self._value and (self.second() or self.msec()):
            args += f", {self.second()}"
        if self._value and self.msec():
            args += f", {self.msec()}"
        return f"kestrelui.QtCore.QTime({args})"


class QDateTime(_TemporalValue):
    """A millisecond-precision date and wall time in a specific zone."""

    def __init__(self, date=None, time=None, spec=Qt.LocalTime, offsetSeconds=0, *parts):
        if isinstance(date, int):
            if not 1 <= len(parts) <= 5:
                raise TypeError("QDateTime requires a year, month, day, hour and minute")
            minute, second, msec, time_spec, offset = (*parts, *([0] * (5 - len(parts))))
            date = QDate(date, time, spec)
            time = QTime(offsetSeconds, minute, second, msec)
            spec, offsetSeconds = time_spec, offset
        elif parts:
            raise TypeError("unexpected QDateTime arguments")
        if isinstance(date, QDateTime):
            self._date = QDate(date._date)
            self._time = QTime(date._time)
            self._spec, self._zone, self._offset = date._spec, date._zone, date._offset
            self._value = date._value
            return
        fold = 0
        if isinstance(date, datetime):
            original = date
            date, time, fold = original.date(), original.time(), original.fold
            if original.utcoffset() is not None:
                if isinstance(original.tzinfo, ZoneInfo):
                    spec = QTimeZone._from_tz(original.tzinfo)
                else:
                    offsetSeconds = int(original.utcoffset().total_seconds())
                    spec = Qt.OffsetFromUTC if offsetSeconds else Qt.UTC
        self._date = QDate(date)
        self._time = QTime(time)
        if self._date.isValid() and not self._time.isValid():
            self._time = QTime(0, 0)
        self._configure(spec, offsetSeconds)
        self._attach(fold)

    def _configure(self, spec, offset):
        self._zone = QTimeZone(spec) if isinstance(spec, QTimeZone) else QTimeZone()
        self._spec = Qt.TimeZone if isinstance(spec, QTimeZone) else Qt.TimeSpec(spec)
        if self._spec == Qt.TimeZone and not isinstance(spec, QTimeZone):
            self._spec = Qt.LocalTime
        if self._spec == Qt.OffsetFromUTC and not offset:
            self._spec = Qt.UTC
        self._offset = offset if self._spec == Qt.OffsetFromUTC else 0

    def _tz(self):
        if self._spec == Qt.UTC:
            return timezone.utc
        if self._spec == Qt.TimeZone:
            return self._zone._tz
        if self._spec == Qt.OffsetFromUTC:
            return timezone(timedelta(seconds=self._offset)) if abs(self._offset) < 86400 else None
        return _local_zone()

    def _attach(self, fold=0):
        self._value = None
        if self._date.toPyDate() is None or not self._time.isValid():
            return
        tz = self._tz()
        if tz is None:
            return
        wall = datetime.combine(self._date._value, self._time._value)
        candidate = wall.replace(tzinfo=tz, fold=fold)
        try:
            utc = candidate.astimezone(timezone.utc)
            if utc.astimezone(tz).replace(tzinfo=None) == wall:
                self._value = candidate
        except (ValueError, OverflowError):
            pass

    def _key(self):
        return self.toMSecsSinceEpoch() if self._value is not None else None

    def isNull(self):
        """Return whether both the date and the time are null."""
        return self._date.isNull() and self._time.isNull()

    def date(self):
        """Return a copy of the wall date."""
        return QDate(self._date)

    def time(self):
        """Return a copy of the wall time."""
        return QTime(self._time)

    def setDate(self, date):
        """Replace the wall date, keeping the time specification."""
        self._date = QDate(date)
        if self._date.isValid() and not self._time.isValid():
            self._time = QTime(0, 0)
        self._attach()

    def setTime(self, time):
        """Replace the wall time, keeping the time specification."""
        self._time = QTime(time)
        if not self._time.isValid():
            self._time = QTime(0, 0)
        self._attach()

    def timeSpec(self):
        """Return how the wall time is interpreted."""
        return self._spec

    def setTimeSpec(self, spec):
        """Reinterpret the existing wall time with a different specification."""
        self._configure(spec, 0)
        self._attach()

    def timeZone(self):
        """Return the date-time's effective time zone."""
        if self._spec == Qt.TimeZone:
            return QTimeZone(self._zone)
        tz = self._tz()
        return QTimeZone._from_tz(tz) if tz is not None else QTimeZone()

    def setTimeZone(self, toZone):
        """Reinterpret the wall time in the supplied zone."""
        self._configure(toZone, 0)
        self._attach()

    def offsetFromUtc(self):
        """Return the UTC offset in seconds at this date-time."""
        return int(self._value.utcoffset().total_seconds()) if self._value is not None else 0

    def setOffsetFromUtc(self, offsetSeconds):
        """Reinterpret this wall time with a fixed UTC offset."""
        self._configure(Qt.OffsetFromUTC, offsetSeconds)
        self._attach()

    def timeZoneAbbreviation(self):
        """Return the zone abbreviation at this instant."""
        if self._value is None:
            return ""
        if self._spec == Qt.OffsetFromUTC:
            return "UTC" + _offset_text(self.offsetFromUtc())
        return self._value.tzname() or ""

    def toTimeSpec(self, spec):
        """Express this instant in the requested time specification."""
        return self._convert(spec)

    def toUTC(self):
        """Keep the instant and express it in UTC."""
        return self._convert(Qt.UTC)

    def toLocalTime(self):
        """Keep the instant and express it in local time."""
        return self._convert(Qt.LocalTime)

    def toOffsetFromUtc(self, offsetSeconds):
        """Keep the instant and express it with the given UTC offset."""
        return self._convert(Qt.OffsetFromUTC, offsetSeconds)

    def toTimeZone(self, toZone):
        """Keep the instant and express it in the supplied zone."""
        return self._convert(toZone)

    def _convert(self, spec, offset=0):
        if not self.isValid():
            return QDateTime(self._date, self._time, spec, offset)
        return self.fromMSecsSinceEpoch(self.toMSecsSinceEpoch(), spec, offset)

    def _with_date(self, day):
        spec = self._zone if self._spec == Qt.TimeZone else self._spec
        result = QDateTime(day, self._time, spec, self._offset)
        if not result.isValid() and day.toPyDate() is not None and self._time.isValid() and result._tz() is not None:
            wall = datetime.combine(day._value, self._time._value)
            candidate = wall.replace(tzinfo=result._tz())
            try:
                adjusted = candidate.astimezone(timezone.utc).astimezone(result._tz())
                if adjusted.replace(tzinfo=None) != wall:
                    return QDateTime(adjusted.date(), adjusted.time(), spec, self._offset)
            except (ValueError, OverflowError):
                pass
        return result

    def addDays(self, days):
        """Shift the calendar date, preserving the local clock where possible."""
        return self._with_date(self._date.addDays(days)) if self.isValid() else QDateTime(self)

    def addMonths(self, months):
        """Shift the calendar month with month-end clamping."""
        return self._with_date(self._date.addMonths(months)) if self.isValid() else QDateTime(self)

    def addYears(self, years):
        """Shift the calendar year with leap-day clamping."""
        return self.addMonths(years * 12)

    def daysTo(self, other):
        """Return the number of calendar day boundaries between the values."""
        other = QDateTime(other)
        return self._date.daysTo(other._date) if self.isValid() and other.isValid() else 0

    def addSecs(self, secs):
        """Shift the instant by elapsed seconds."""
        return self.addMSecs(secs * 1000)

    def addMSecs(self, msecs):
        """Shift the instant by elapsed milliseconds."""
        if not self.isValid():
            return QDateTime(self)
        spec = self._zone if self._spec == Qt.TimeZone else self._spec
        return self.fromMSecsSinceEpoch(self.toMSecsSinceEpoch() + msecs, spec, self._offset)

    def secsTo(self, other):
        """Return the signed difference in whole elapsed seconds."""
        return _whole_seconds(self.msecsTo(other))

    def msecsTo(self, other):
        """Return the signed elapsed millisecond difference."""
        other = QDateTime(other)
        return other.toMSecsSinceEpoch() - self.toMSecsSinceEpoch() if self.isValid() and other.isValid() else 0

    @staticmethod
    def currentMSecsSinceEpoch():
        """Return the current Unix timestamp in milliseconds."""
        return time_ns() // 1_000_000

    @staticmethod
    def currentSecsSinceEpoch():
        """Return the current Unix timestamp in seconds."""
        return time_ns() // 1_000_000_000

    @staticmethod
    def currentDateTime():
        """Return the current instant in local time."""
        return QDateTime.fromMSecsSinceEpoch(QDateTime.currentMSecsSinceEpoch())

    @staticmethod
    def currentDateTimeUtc():
        """Return the current instant in UTC."""
        return QDateTime.fromMSecsSinceEpoch(QDateTime.currentMSecsSinceEpoch(), Qt.UTC)

    @staticmethod
    def fromMSecsSinceEpoch(msecs, spec=Qt.LocalTime, offsetSeconds=0):
        """Construct an instant from Unix milliseconds."""
        result = QDateTime(None, None, spec, offsetSeconds)
        tz = result._tz()
        if tz is None:
            return result
        try:
            result._value = (_EPOCH + timedelta(milliseconds=msecs)).astimezone(tz)
        except (ValueError, OverflowError):
            return result
        result._date = QDate(result._value.date())
        result._time = QTime(result._value.time())
        return result

    @staticmethod
    def fromSecsSinceEpoch(secs, spec=Qt.LocalTime, offsetSeconds=0):
        """Construct an instant from Unix seconds."""
        return QDateTime.fromMSecsSinceEpoch(secs * 1000, spec, offsetSeconds)

    def toMSecsSinceEpoch(self):
        """Return milliseconds since the Unix epoch."""
        if self._value is None:
            return 0
        diff = self._value.astimezone(timezone.utc) - _EPOCH
        return diff.days * _DAY_MS + diff.seconds * 1000 + diff.microseconds // 1000

    def toSecsSinceEpoch(self):
        """Return the Unix timestamp in whole seconds."""
        return self.toMSecsSinceEpoch() // 1000

    @staticmethod
    def fromTime_t(seconds, spec=Qt.LocalTime, offsetSeconds=0):
        """Create a date-time from an unsigned 32-bit Unix timestamp."""
        if not 0 <= seconds <= 0xffffffff:
            raise OverflowError("timestamp must fit an unsigned 32-bit integer")
        return QDateTime.fromSecsSinceEpoch(seconds, spec, offsetSeconds)

    def toTime_t(self):
        """Return unsigned Unix seconds or the maximum value if out of range."""
        seconds = self.toSecsSinceEpoch()
        return seconds if self.isValid() and 0 <= seconds < 0xffffffff else 0xffffffff

    def setTime_t(self, seconds):
        """Set unsigned Unix seconds while retaining the current time specification."""
        if not 0 <= seconds <= 0xffffffff:
            raise OverflowError("timestamp must fit an unsigned 32-bit integer")
        self.setSecsSinceEpoch(seconds)

    def setSecsSinceEpoch(self, seconds):
        """Set the instant from whole Unix seconds."""
        self.setMSecsSinceEpoch(seconds * 1000)

    def setMSecsSinceEpoch(self, msecs):
        """Set the instant from Unix milliseconds in the current time specification."""
        zone = self._zone if self._spec == Qt.TimeZone else self._spec
        value = self.fromMSecsSinceEpoch(msecs, zone, self._offset)
        self._date, self._time, self._value = value._date, value._time, value._value

    def isDaylightTime(self):
        """Return whether the timestamp falls within daylight saving time."""
        return self._value is not None and bool(self._value.dst())

    def swap(self, other):
        """Exchange the full timestamp and zone of both date-time values."""
        for name in ("_date", "_time", "_spec", "_zone", "_offset", "_value"):
            first, second = getattr(self, name), getattr(other, name)
            setattr(self, name, second)
            setattr(other, name, first)

    def toPyDateTime(self):
        """Return a Python datetime, with tzinfo for explicit time specifications."""
        if self._value is None or self._spec != Qt.LocalTime:
            return self._value
        return self._value.replace(tzinfo=None)

    def toString(self, format=Qt.TextDate):
        """Render the date and time using a Qt pattern or a standard format."""
        return _render(self, self._date._value, self._time._value, format) if self.isValid() else ""

    @staticmethod
    def fromString(text, format=Qt.TextDate):
        """Parse a date-time in a Qt pattern or a standard format."""
        return _parse(QDateTime, text, format)

    def __repr__(self):
        if not self.isValid():
            return "kestrelui.QtCore.QDateTime()"
        clock = self._time
        fields = (*self._date.getDate(), clock.hour(), clock.minute(), clock.second(), clock.msec())
        args = ", ".join(map(str, fields))
        if self._spec == Qt.TimeZone:
            args += f", {self._zone!r}"
        elif self._spec != Qt.LocalTime:
            args += f", kestrelui.QtCore.Qt.TimeSpec({int(self._spec)})"
            if self._spec == Qt.OffsetFromUTC:
                args += f", {self._offset}"
        return f"kestrelui.QtCore.QDateTime({args})"


def _render(value, day, clock, fmt):
    zone = ""
    if isinstance(value, QDateTime):
        zone = value.timeZoneAbbreviation()
    if isinstance(fmt, str):
        return format_pattern(fmt, day, clock, zone)
    if fmt in _LOCALE_FORMATS:
        loc, pattern = _locale_format(value, fmt, day is not None, clock is not None)
        return loc.toString(value, pattern)
    if fmt in (Qt.ISODate, Qt.ISODateWithMs):
        if day is not None and not isinstance(day, date):
            return ""
        date_text = day.isoformat() if day else ""
        time_text = clock.isoformat(timespec="milliseconds" if fmt == Qt.ISODateWithMs else "seconds") if clock else ""
        suffix = ""
        if isinstance(value, QDateTime):
            if value._spec == Qt.UTC:
                suffix = "Z"
            elif value._spec in (Qt.OffsetFromUTC, Qt.TimeZone):
                suffix = _offset_text(value.offsetFromUtc())
        return "T".join(part for part in (date_text, time_text) if part) + suffix
    if fmt == Qt.RFC2822Date:
        if day is None:
            return format_pattern("HH:mm:ss", day, clock)
        base = format_pattern("dd MMM yyyy" + (" HH:mm:ss" if clock else ""), day, clock)
        return base + (" " + _offset_text(value.offsetFromUtc(), False) if clock else "")
    pattern = "ddd MMM d HH:mm:ss yyyy" if day and clock else "ddd MMM d yyyy" if day else "HH:mm:ss"
    suffix = ""
    if isinstance(value, QDateTime) and value._spec != Qt.LocalTime:
        suffix = " GMT" + (_offset_text(value.offsetFromUtc(), False) if value._spec != Qt.UTC else "")
    return format_pattern(pattern, day, clock) + suffix


def _parse(cls, text, fmt):
    has_date, has_time = cls is not QTime, cls is not QDate
    try:
        if fmt in _LOCALE_FORMATS:
            loc, fmt = _locale_format(None, fmt, has_date, has_time)
            return loc._parse_temporal(cls, text, fmt)
        if fmt in (Qt.ISODate, Qt.ISODateWithMs):
            if cls is QDate:
                if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
                    return cls()
                return cls(date.fromisoformat(text))
            day = None
            if cls is QDateTime:
                if len(text) == 10:
                    return cls(date.fromisoformat(text))
                day, text = date.fromisoformat(text[:10]), text[11:] if text[10:11] in ("T", "t", " ") else ""
            match = re.fullmatch(r"([0-9]{2}:[0-9]{2}(?::[0-9]{2})?(?:[.,][0-9]+)?)(Z|[+-][0-9:]+)?", text)
            if not match:
                return cls()
            clock = time.fromisoformat(match[1])
            if cls is QTime:
                return cls(clock) if not match[2] else cls()
            spec, offset = _parse_zone(match[2])
            return cls(day, clock, spec, offset)
        if fmt == Qt.RFC2822Date:
            try:
                parsed = parsedate_to_datetime(text)
            except ValueError:
                if cls is QTime:
                    return cls()
                parsed = parsedate_to_datetime(text + " 00:00:00")
            if cls is QDate:
                return cls(parsed.date())
            if cls is QTime:
                return cls(parsed.time())
            return cls(parsed)
        if fmt == Qt.TextDate:
            text = " ".join(text.split())
            if cls is QDateTime:
                fmt = "ddd MMM d HH:mm:ss yyyy" + (" t" if len(text.split()) > 5 else "")
            elif cls is QDate:
                fmt = "ddd MMM d yyyy"
            else:
                fmt = "HH:mm:ss"
        day, parts, zone = parse_pattern(text, fmt, has_date, has_time)
        if cls is QDate:
            return cls(day)
        clock = QTime(*parts)
        if cls is QTime:
            return clock
        if not clock.isValid():
            return cls()
        spec, offset = _parse_zone(zone)
        return cls(day, clock, spec, offset)
    except (ValueError, OverflowError, TypeError, IndexError):
        return cls()
