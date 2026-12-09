"""Calendar arithmetic on the same Julian day axis used by QDate."""

from bisect import bisect_right
from dataclasses import dataclass
from enum import IntEnum
from operator import index

from ._gregorian import astronomical_year, calendar_year, date_value, JULIAN_ORIGIN
from .datetime import QDate
from .locale import QLocale


class _System(IntEnum):
    """Calendar systems supported by QCalendar."""

    Gregorian = 0
    Julian = 8
    Milankovic = 9
    Jalali = 10
    IslamicCivil = 11


_UNSPECIFIED = -(2 ** 31)
_NAMES = {system.name.casefold(): system for system in _System}
_NAMES.update({
    "persian": _System.Jalali, "revised julian": _System.Milankovic,
    "islamic-civil": _System.IslamicCivil,
})
_CYCLES = {
    _System.Julian: (4, 1461), _System.Milankovic: (900, 328718),
    _System.Jalali: (2820, 1029983), _System.IslamicCivil: (30, 10631),
}
_ROMAN_MONTHS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
_PERSIAN_MONTHS = "Farvardin Ordibehesht Khordad Tir Mordad Shahrivar Mehr Aban Azar Dey Bahman Esfand".split()
_ISLAMIC_MONTHS = ("Muharram", "Safar", "Rabi I", "Rabi II", "Jumada I", "Jumada II",
                   "Rajab", "Sha'ban", "Ramadan", "Shawwal", "Dhu al-Qi'dah", "Dhu al-Hijjah")
_ARABIC_MONTHS = ("محرم", "صفر", "ربيع الأول", "ربيع الآخر", "جمادى الأولى", "جمادى الآخرة",
                  "رجب", "شعبان", "رمضان", "شوال", "ذو القعدة", "ذو الحجة")


def _persian_cycle():
    # Birashk's 2820-year arithmetic cycle, starting in 475 AP. Each
    # subdivision skips its first four-year leap slot.
    starts = [0]
    for group in range(22):
        for span in (29, 33, 33, 37 if group == 21 else 33):
            for year in range(span):
                starts.append(starts[-1] + 365 + (year > 0 and year % 4 == 0))
    return tuple(starts)


_PERSIAN_STARTS = _persian_cycle()
_PERSIAN_BASE = 1948321 + _PERSIAN_STARTS[-1] - _PERSIAN_STARTS[2820 + 1 - 475]


def _revised_julian_days(year):
    prior = year - 1
    century_leaps = (prior + 700) // 900 + (prior + 300) // 900
    return 365 * prior + prior // 4 - prior // 100 + century_leaps


# The two calendars agree on the first day of March 1600.
_REVISED_JULIAN_BASE = date_value(1600, 3, 1).toordinal() + JULIAN_ORIGIN - 59 - _revised_julian_days(1600)


def _start_of_year(system, year):
    if system == _System.Julian:
        prior = year - 1
        return 1721424 + 365 * prior + prior // 4
    if system == _System.Milankovic:
        return _REVISED_JULIAN_BASE + _revised_julian_days(year)
    if system == _System.Jalali:
        completed, remainder = divmod(year - 475, 2820)
        return _PERSIAN_BASE + completed * _PERSIAN_STARTS[-1] + _PERSIAN_STARTS[remainder]
    prior = year - 1
    return 1948440 + 354 * prior + (11 * prior + 14) // 30


def _year_months(system, leap):
    if system == _System.Jalali:
        return (31,) * 6 + (30,) * 5 + (29 + leap,)
    if system == _System.IslamicCivil:
        return (30, 29) * 5 + (30, 29 + leap)
    return (_ROMAN_MONTHS[0], 28 + leap, *_ROMAN_MONTHS[2:])


@dataclass
class _YearMonthDay:
    """Calendar parts, with unspecified fields representing missing values."""

    year: int = _UNSPECIFIED
    month: int = _UNSPECIFIED
    day: int = _UNSPECIFIED

    def isValid(self):
        """Return whether all three calendar fields are specified."""
        return _UNSPECIFIED not in (self.year, self.month, self.day)


class QCalendar:
    """Convert dates and query five built-in proleptic calendar systems."""

    System = _System
    YearMonthDay = _YearMonthDay
    Unspecified = _UNSPECIFIED
    locals().update(System.__members__)

    def __init__(self, system=Gregorian):
        if isinstance(system, QCalendar):
            self._system = system._system
        elif isinstance(system, str):
            self._system = _NAMES.get(system.strip().casefold())
        else:
            self._system = self.System(system)

    @staticmethod
    def availableCalendars():
        """Return names and aliases accepted by the built-in calendars."""
        return [*(system.name for system in _System), "Persian", "Revised Julian", "Islamic-Civil"]

    def name(self):
        """Return the canonical name of this calendar."""
        return self._system.name if self._system is not None else ""

    def isValid(self):
        """Return whether a calendar system was recognized."""
        return self._system is not None

    def isGregorian(self):
        """Return whether the calendar is Gregorian."""
        return self._system == self.Gregorian

    def isProleptic(self):
        """Return whether this calendar extends before its first named year."""
        return self.isValid()

    def hasYearZero(self):
        """Return whether this calendar numbers the year before 1 as zero."""
        return False

    def isSolar(self):
        """Return whether this calendar follows the solar year."""
        return self.isValid() and self._system != self.IslamicCivil

    def isLunar(self):
        """Return whether this calendar follows lunar months alone."""
        return self._system == self.IslamicCivil

    def isLuniSolar(self):
        """Return whether this calendar combines solar and lunar cycles."""
        return False

    def isLeapYear(self, year):
        """Return whether this year contains an extra day."""
        if year in (0, self.Unspecified) or not self.isValid():
            return False
        if self.isGregorian():
            return QDate.isLeapYear(year)
        mapped = astronomical_year(year)
        whole_year = _start_of_year(self._system, mapped + 1) - _start_of_year(self._system, mapped)
        return whole_year == (355 if self.isLunar() else 366)

    def monthsInYear(self, year=Unspecified):
        """Return the month count for a supported year."""
        return 12 if self.isValid() and year != 0 else 0

    def maximumMonthsInYear(self):
        """Return the maximum number of months in this calendar."""
        return self.monthsInYear()

    def daysInMonth(self, month, year=Unspecified):
        """Return the length of a month, using its maximum when year is omitted."""
        if not 1 <= month <= self.monthsInYear(year):
            return 0
        leap = year == self.Unspecified or self.isLeapYear(year)
        return _year_months(self._system, leap)[month - 1]

    def maximumDaysInMonth(self):
        """Return the longest possible month length."""
        return (30 if self.isLunar() else 31) if self.isValid() else 0

    def minimumDaysInMonth(self):
        """Return the shortest possible month length."""
        return (29 if self._system in (self.Jalali, self.IslamicCivil) else 28) if self.isValid() else 0

    def daysInYear(self, year):
        """Return the total number of days in the specified year."""
        if not self.monthsInYear(year) or year == self.Unspecified:
            return 0
        return (354 if self.isLunar() else 365) + self.isLeapYear(year)

    def isDateValid(self, year, month, day):
        """Return whether the parts describe a valid date."""
        return self.dateFromParts(year, month, day).isValid()

    def dateFromParts(self, year, month=None, day=None):
        """Construct a QDate from year, month and day in this calendar."""
        if isinstance(year, self.YearMonthDay):
            year, month, day = year.year, year.month, year.day
        year, month, day = index(year), index(month), index(day)
        if year == self.Unspecified or not 1 <= day <= self.daysInMonth(month, year):
            return QDate()
        if self.isGregorian():
            return QDate(year, month, day)
        lengths = _year_months(self._system, self.isLeapYear(year))
        first = _start_of_year(self._system, astronomical_year(year))
        return QDate.fromJulianDay(first + sum(lengths[:month - 1]) + day - 1)

    def partsFromDate(self, date):
        """Return calendar-specific parts for a QDate or Python date."""
        value = QDate(date)
        if not self.isValid() or not value.isValid():
            return self.YearMonthDay()
        if self.isGregorian():
            return self.YearMonthDay(*value.getDate())
        day = value.toJulianDay()
        years, days = _CYCLES[self._system]
        period = (day - _start_of_year(self._system, 1)) // days
        first = 1 + period * years
        year = first + bisect_right(range(first, first + years), day,
                                   key=lambda y: _start_of_year(self._system, y)) - 1
        offset = day - _start_of_year(self._system, year)
        year = calendar_year(year)
        if not self.Unspecified < year < 2 ** 31:
            return self.YearMonthDay()
        for month, count in enumerate(_year_months(self._system, self.isLeapYear(year)), 1):
            if offset < count:
                return self.YearMonthDay(year, month, offset + 1)
            offset -= count
        return self.YearMonthDay()

    def dayOfWeek(self, date):
        """Return the common weekday number, with Monday numbered one."""
        return QDate(date).dayOfWeek() if self.isValid() else 0

    def monthName(self, locale, month, year=Unspecified, format=QLocale.LongFormat):
        """Return the month label used in dates for this calendar."""
        return self._month_name(locale, month, year, format, standalone=False)

    def standaloneMonthName(self, locale, month, year=Unspecified, format=QLocale.LongFormat):
        """Return the month label used outside dates for this calendar."""
        return self._month_name(locale, month, year, format, standalone=True)

    def _month_name(self, locale, month, year, format, *, standalone):
        if not self.daysInMonth(month, year):
            return ""
        locale = QLocale(locale)
        if self._system in (self.Jalali, self.IslamicCivil):
            names = _PERSIAN_MONTHS if self._system == self.Jalali else (
                _ARABIC_MONTHS if locale.language() == QLocale.Arabic else _ISLAMIC_MONTHS)
            name = names[month - 1]
            if format == QLocale.NarrowFormat:
                return name[:1]
            if format == QLocale.ShortFormat and names is not _ARABIC_MONTHS:
                return name[:3]
            return name
        return (locale.standaloneMonthName if standalone else locale.monthName)(month, format)

    def weekDayName(self, locale, day, format=QLocale.LongFormat):
        """Return the locale's weekday label, with Monday numbered one."""
        return QLocale(locale).dayName(day, format) if self.isValid() else ""

    def standaloneWeekDayName(self, locale, day, format=QLocale.LongFormat):
        """Return the weekday label for use outside a full date."""
        return self.weekDayName(locale, day, format)
