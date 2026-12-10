"""Qt date/time pattern scanning, formatting, and parsing."""

import re
from functools import lru_cache

from ._gregorian import date_value


MONTHS = tuple("January February March April May June July August September October November December".split())
DAYS = tuple("Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split())
ENGLISH = (MONTHS, tuple(x[:3] for x in MONTHS), DAYS, tuple(x[:3] for x in DAYS), "AM", "PM")

_DATE_TOKENS = "dddd ddd dd d MMMM MMM MM M yyyy yy".split()
_TIME_TOKENS = "hh h HH H mm m ss s zzz z AP ap A a t".split()


@lru_cache(maxsize=512)
def _tokens(pattern, has_date, has_time):
    tokens = (_DATE_TOKENS if has_date else []) + (_TIME_TOKENS if has_time else [])
    result = []
    quoted = False
    index = 0
    while index < len(pattern):
        if pattern.startswith("''", index):
            result.append((False, "'"))
            index += 2
        elif pattern[index] == "'":
            quoted = not quoted
            index += 1
        else:
            token = None if quoted else next((x for x in tokens if pattern.startswith(x, index)), None)
            result.append((token is not None, token or pattern[index]))
            index += len(token or pattern[index])
    return tuple(result)


def format_pattern(pattern, day, clock, zone="", names=ENGLISH):
    months, short_months, days, short_days, am, pm = names
    tokens = _tokens(pattern, day is not None, clock is not None)
    values = {}
    if day is not None:
        values.update(d=str(day.day), dd=f"{day.day:02}", ddd=short_days[day.weekday()],
                      dddd=days[day.weekday()], M=str(day.month), MM=f"{day.month:02}",
                      MMM=short_months[day.month - 1], MMMM=months[day.month - 1],
                      yy=f"{day.year % 100:02}", yyyy=("-" if day.year < 0 else "") + f"{abs(day.year):04}")
    if clock is not None:
        hour = clock.hour
        meridiem = am if hour < 12 else pm
        if any(code and token in ("AP", "A", "ap", "a") for code, token in tokens):
            hour = hour % 12 or 12
        ms = clock.microsecond // 1000
        values.update(h=str(hour), hh=f"{hour:02}", H=str(clock.hour), HH=f"{clock.hour:02}",
                      m=str(clock.minute), mm=f"{clock.minute:02}", s=str(clock.second),
                      ss=f"{clock.second:02}", z=f"{ms:03}".rstrip("0") or "0", zzz=f"{ms:03}",
                      AP=meridiem.upper(), A=meridiem.upper(), ap=meridiem.lower(), a=meridiem.lower(),
                      t=zone)
    return "".join(values[token] if code else token for code, token in tokens)


def parse_pattern(text, pattern, has_date, has_time, names=ENGLISH):
    months, short_months, days, short_days, am, pm = names
    name_fields = {"MMMM": months, "MMM": short_months, "dddd": days, "ddd": short_days}
    expressions = []
    fields = []
    for code, token in _tokens(pattern, has_date, has_time):
        if not code:
            expressions.append(re.escape(token))
            continue
        if token in name_fields:
            expr = "|".join(map(re.escape, name_fields[token]))
        elif token in ("AP", "ap", "A", "a"):
            expr = f"{re.escape(am)}|{re.escape(pm)}"
        elif token == "t":
            expr = r"(?:UTC|GMT)?[+-][0-9]{1,2}(?::?[0-9]{2})?|[A-Z0-9_+./-]+"
        elif token == "yyyy":
            expr = r"-?[0-9]{4,10}"
        elif token == "z":
            expr = r"[0-9]{1,3}"
        elif len(token) == 1:
            expr = r"[0-9]{1,2}"
        else:
            expr = f"[0-9]{{{len(token)}}}"
        expressions.append(f"({expr})")
        fields.append(token)
    match = re.fullmatch("".join(expressions), text, re.IGNORECASE)
    if match is None:
        raise ValueError("text does not match format")
    parts = {}
    for token, raw in zip(fields, match.groups()):
        if token in name_fields:
            value = tuple(x.casefold() for x in name_fields[token]).index(raw.casefold()) + 1
            field = "weekday" if token.startswith("d") else "M"
        elif token in ("AP", "ap", "A", "a"):
            field, value = "meridiem", raw.casefold()
        elif token == "t":
            field, value = token, raw
        elif token.startswith("z"):
            field, value = "z", int(raw.ljust(3, "0"))
        elif token == "yy":
            field, value = "year2", int(raw)
        else:
            field, value = token[0], int(raw)
        if field in parts and parts[field] != value:
            raise ValueError("conflicting date or time fields")
        parts[field] = value
    day = None
    if has_date:
        year = parts.get("y", 1900 + parts.get("year2", 0))
        if "year2" in parts and year % 100 != parts["year2"]:
            raise ValueError("conflicting years")
        day = date_value(year, parts.get("M", 1), parts.get("d", 1))
        weekday = parts.get("weekday")
        if weekday is not None and day.isoweekday() != weekday:
            if "d" in parts:
                raise ValueError("weekday does not match date")
            day = day.replace(day=1 + (weekday - day.isoweekday()) % 7)
    hour = parts.get("h", 0)
    if "meridiem" in parts and "h" in parts:
        if not 1 <= hour <= 12:
            raise ValueError("invalid 12-hour value")
        hour = hour % 12 + 12 * (parts["meridiem"] == pm.casefold())
    return day, (parts.get("H", hour), parts.get("m", 0), parts.get("s", 0), parts.get("z", 0)), parts.get("t")
