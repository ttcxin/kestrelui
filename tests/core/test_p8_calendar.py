"""Calendar epoch, round-trip, year length and locale checks."""

from datetime import date
from itertools import product

import pytest

from kestrelui.QtCore import QCalendar, QDate, QLocale


@pytest.mark.parametrize("system", list(QCalendar.System))
@pytest.mark.parametrize("year", [-8000, -901, -1, 1, 200, 1403, 1600, 2000, 2800, 2900, 3230, 120000])
@pytest.mark.parametrize("month", [1, 2, 7, 12])
def test_first_and_last_day_round_trip(system, year, month):
    calendar = QCalendar(system)
    num_days = calendar.daysInMonth(month, year)
    assert 28 <= num_days <= 31 and calendar.monthsInYear(year) == 12
    first = calendar.dateFromParts(year, month, 1)
    last = calendar.dateFromParts(calendar.YearMonthDay(year, month, num_days))
    assert first == QDate(year, month, 1, calendar) and first.isValid()
    assert last == QDate(year, month, num_days, calendar) and last.isValid()
    assert first.daysTo(last) == num_days - 1
    assert calendar.partsFromDate(first) == calendar.YearMonthDay(year, month, 1)
    assert calendar.partsFromDate(last) == calendar.YearMonthDay(year, month, num_days)
    assert not calendar.isDateValid(year, month, 0)
    assert not calendar.isDateValid(year, month, num_days + 1)
    assert calendar.dayOfWeek(first) == first.dayOfWeek()


@pytest.mark.parametrize("system,parts,jd", [
    (QCalendar.Gregorian, (1, 1, 1), 1721426),
    (QCalendar.Julian, (1, 1, 1), 1721424),
    (QCalendar.Julian, (-4713, 1, 1), 0),
    (QCalendar.Milankovic, (1600, 3, 1), QDate(1600, 3, 1).toJulianDay()),
    (QCalendar.Milankovic, (1923, 10, 14), QDate(1923, 10, 14).toJulianDay()),
    (QCalendar.Jalali, (1, 1, 1), 1948321),
    (QCalendar.Jalali, (1403, 1, 1), QDate(2024, 3, 20).toJulianDay()),
    (QCalendar.IslamicCivil, (1, 1, 1), 1948440),
    (QCalendar.IslamicCivil, (1445, 9, 1), QDate(2024, 3, 11).toJulianDay()),
])
def test_conversion_anchor(system, parts, jd):
    calendar = QCalendar(system)
    assert calendar.dateFromParts(*parts).toJulianDay() == jd
    assert calendar.partsFromDate(QDate.fromJulianDay(jd)) == calendar.YearMonthDay(*parts)


@pytest.mark.parametrize("calendar,leap,common,leap_month", [
    ("gregorian", 2000, 1900, 2), ("Julian", 1900, 1901, 2),
    ("Milankovic", 2900, 2800, 2), ("Revised Julian", 2000, 2100, 2),
    ("Persian", 1399, 1400, 12), ("islamic-civil", 1445, 1446, 12),
])
def test_leap_year_and_unset_defaults(calendar, leap, common, leap_month):
    system = QCalendar(calendar)
    assert system.isValid() and system.isProleptic() and not system.hasYearZero()
    assert system.isLeapYear(leap) and not system.isLeapYear(common)
    assert system.daysInMonth(leap_month, leap) == system.daysInMonth(leap_month, common) + 1
    assert system.daysInMonth(leap_month) == system.daysInMonth(leap_month, leap)
    assert system.daysInYear(leap) == system.daysInYear(common) + 1
    assert system.maximumMonthsInYear() == 12 and system.minimumDaysInMonth() >= 28
    assert not system.dateFromParts(0, 1, 1).isValid()


@pytest.mark.parametrize("system,locale", list(product(list(QCalendar.System), ["C", "ar_EG", "fr_FR"])))
def test_locale_labels_and_format_width(system, locale):
    cal = QCalendar(system)
    locale = QLocale(locale)
    for month in (1, 5, 12):
        assert cal.monthName(locale, month)
        assert cal.standaloneMonthName(locale, month)
        assert len(cal.monthName(locale, month, cal.Unspecified, QLocale.NarrowFormat)) == 1
        if system in (cal.Gregorian, cal.Julian, cal.Milankovic):
            assert cal.monthName(locale, month) == locale.monthName(month)
    assert not cal.monthName(locale, 13) and not cal.standaloneMonthName(locale, 0)
    assert cal.weekDayName(locale, 3) == locale.dayName(3)
    assert cal.standaloneWeekDayName(locale, 5) == locale.dayName(5)
    assert not cal.weekDayName(locale, 8)
    if system == cal.IslamicCivil and locale.language() == QLocale.Arabic:
        assert cal.monthName(locale, 9) == "رمضان"


def test_invalid_calendar_and_date_representations():
    invalid = QCalendar("unknown-calendar")
    assert not invalid.isValid()
    assert not invalid.dateFromParts(2026, 12, 1).isValid()
    assert not invalid.partsFromDate(QDate(1, 1, 1)).isValid()
    assert not QCalendar().partsFromDate(QDate()).isValid()
    assert QCalendar().partsFromDate(date(2026, 12, 9)) == QCalendar.YearMonthDay(2026, 12, 9)
    assert all(QCalendar(name).isValid() for name in QCalendar.availableCalendars())
