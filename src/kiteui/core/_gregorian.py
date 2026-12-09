"""Gregorian cycle arithmetic for years outside the Python date range."""

from datetime import date


JULIAN_ORIGIN = 1_721_425
MIN_JULIAN_DAY = -784_350_574_879
MAX_JULIAN_DAY = 784_354_017_364
_CYCLE_DAYS = 146_097


def astronomical_year(year):
    """Convert a signed calendar year to numbering with a year zero."""
    return year + 1 if year < 0 else year


def calendar_year(year):
    """Convert an astronomical year to numbering without a year zero."""
    return year - 1 if year <= 0 else year


class _ExtendedDate:
    def __init__(self, cycle, equivalent):
        self._cycle = cycle
        self._equivalent = equivalent
        self.year = calendar_year(cycle * 400 + equivalent.year)
        self.month = equivalent.month
        self.day = equivalent.day

    def toordinal(self):
        return self._cycle * _CYCLE_DAYS + self._equivalent.toordinal()

    def weekday(self):
        return self._equivalent.weekday()

    def isoweekday(self):
        return self._equivalent.isoweekday()

    def isocalendar(self):
        year, week, weekday = self._equivalent.isocalendar()
        return calendar_year(self._cycle * 400 + year), week, weekday

    def replace(self, *, day):
        return _ExtendedDate(self._cycle, self._equivalent.replace(day=day))


def date_value(year, month, day):
    """Construct a Python date or its equivalent in a shifted 400-year cycle."""
    if 1 <= year <= 9999:
        return date(year, month, day)
    if year == 0:
        raise ValueError("the Gregorian calendar does not have a year zero")
    cycle, mapped = divmod(astronomical_year(year) - 2000, 400)
    value = _ExtendedDate(cycle, date(2000 + mapped, month, day))
    if not MIN_JULIAN_DAY <= value.toordinal() + JULIAN_ORIGIN <= MAX_JULIAN_DAY:
        raise ValueError("date is outside the Julian day range")
    return value


def date_from_julian(jd):
    """Construct the Gregorian day corresponding to a Julian day number."""
    if not MIN_JULIAN_DAY <= jd <= MAX_JULIAN_DAY:
        raise ValueError("date is outside the Julian day range")
    ordinal = jd - JULIAN_ORIGIN
    if 1 <= ordinal <= date.max.toordinal():
        return date.fromordinal(ordinal)
    base = date(2000, 1, 1).toordinal()
    cycle, remainder = divmod(ordinal - base, _CYCLE_DAYS)
    return _ExtendedDate(cycle, date.fromordinal(base + remainder))
