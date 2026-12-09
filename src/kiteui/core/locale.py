"""Deterministic locale formatting independent of installed C locales."""

from datetime import date, datetime, time
from enum import IntEnum, IntFlag
import locale as _platform_locale
import math
import os
import re
import struct

from ._datetime_format import format_pattern, parse_pattern
from ._locale_data import LABELS, LOCALES, TIME_PATTERNS
from .datetime import QDate, QDateTime, QTime, _parse_zone
from .qt import Qt


class QLocale:
    """Locale value backed by a built-in table.

    All supported locales use ASCII digits. Egyptian Arabic uses Arabic
    punctuation with ASCII digits and accepts Arabic-Indic digits on input.
    """

    Language = IntEnum("Language", dict(AnyLanguage=0, C=1, Arabic=8, Chinese=25, English=31, French=37,
                                       German=42, Hebrew=48, Hindi=49, Italian=58, Japanese=59, Korean=66,
                                       Portuguese=91, Russian=96, Spanish=111, Swedish=114), qualname="QLocale.Language")
    Country = IntEnum("Country", dict(AnyCountry=0, Brazil=30, China=44, Egypt=64, France=74, Germany=82,
                                     India=100, Israel=105, Italy=106, Japan=108, Russia=178, SouthKorea=114,
                                     Spain=197, Sweden=205, Taiwan=208, UnitedKingdom=224, UnitedStates=225),
                      qualname="QLocale.Country")
    Script = IntEnum("Script", dict(AnyScript=0, ArabicScript=1, CyrillicScript=2, SimplifiedHanScript=5,
                                    TraditionalHanScript=6, LatinScript=7, DevanagariScript=13, HebrewScript=18,
                                    JapaneseScript=19, KoreanScript=22), qualname="QLocale.Script")

    class FormatType(IntEnum):
        """Locale pattern width."""

        LongFormat = 0
        ShortFormat = 1
        NarrowFormat = 2

    class NumberOption(IntFlag):
        """Controls for grouping and scientific notation."""

        DefaultNumberOptions = 0
        OmitGroupSeparator = 1
        RejectGroupSeparator = 2
        OmitLeadingZeroInExponent = 4
        RejectLeadingZeroInExponent = 8
        IncludeTrailingZeroesAfterDot = 16
        RejectTrailingZeroesAfterDot = 32

    NumberOptions = NumberOption
    FloatingPointShortest = -128
    _default = None

    def __init__(self, language=None, country=None, *args):
        if language is None:
            language = self._default or self.system()
        options = None
        if isinstance(language, QLocale):
            name, options = language._name, language._options
        elif isinstance(language, str):
            name = self._match_name(language)
        else:
            label = self.Language(language).name
            script = country.name if isinstance(country, self.Script) else "AnyScript"
            if args:
                country = args[0]
            elif isinstance(country, self.Script):
                country = None
            region = self.Country(country or 0).name
            matches = [key for key, row in LOCALES.items() if row[0] == label]
            name = next((key for key in matches if (region == "AnyCountry" or LOCALES[key][1] == region)
                         and (script == "AnyScript" or LOCALES[key][2] == script)), matches[0] if matches else "C")
        self._name = name
        self._row = LOCALES[name]
        self._labels = LABELS.get(name[:2], LABELS["en"])
        self._options = (self.OmitGroupSeparator if name == "C" else self.DefaultNumberOptions) if options is None else options

    @staticmethod
    def _match_name(name):
        name = re.split(r"[.@]", name, maxsplit=1)[0].replace("-", "_")
        if name.upper() in ("C", "POSIX"):
            return "C"
        parts = name.split("_")
        lang, region = parts[0].lower(), parts[-1].upper()
        if lang == "iw":
            lang = "he"
        if lang == "zh" and region in ("HANT", "HK", "MO"):
            region = "TW"
        key = f"{lang}_{region}"
        return key if key in LOCALES else next((key for key in LOCALES if key.startswith(lang + "_")), "C")

    @staticmethod
    def c():
        """Return the C locale."""
        return QLocale("C")

    @staticmethod
    def system():
        """Read the locale from the environment or the platform."""
        name = (os.environ.get("LC_ALL") or os.environ.get("LC_NUMERIC") or os.environ.get("LANG")
                or _platform_locale.getlocale()[0] or "C")
        return QLocale(name)

    @staticmethod
    def setDefault(locale):
        """Set the locale copied by subsequent default constructors."""
        QLocale._default = QLocale(locale)

    def name(self):
        """Return the language and country separated by an underscore."""
        return self._name

    def bcp47Name(self):
        """Return the locale's BCP 47 language tag."""
        if self._name == "C":
            return "en"
        if self._name == "zh_TW":
            return "zh-TW"
        defaults = {"en_US", "de_DE", "fr_FR", "es_ES", "it_IT", "pt_BR", "ru_RU",
                    "ja_JP", "zh_CN", "ko_KR", "ar_EG", "he_IL", "hi_IN"}
        return self._name[:2] if self._name in defaults else self._name.replace("_", "-")

    def language(self):
        """Return the language enum."""
        return self.Language[self._row[0]]

    def country(self):
        """Return the country enum."""
        return self.Country[self._row[1]]

    def script(self):
        """Return the writing system enum."""
        return self.Script[self._row[2]]

    def nativeLanguageName(self):
        """Return the language's name in its own language."""
        return self._row[3]

    def nativeCountryName(self):
        """Return the country name in the locale's language."""
        return self._row[4]

    def decimalPoint(self):
        """Return the decimal separator."""
        return self._row[5]

    def groupSeparator(self):
        """Return the digit grouping separator."""
        return self._row[6]

    def negativeSign(self):
        """Return the minus sign."""
        return "-"

    def positiveSign(self):
        """Return the plus sign."""
        return "+"

    def percent(self):
        """Return the locale's percent character."""
        return "٪" if self._name == "ar_EG" else "%"

    def zeroDigit(self):
        """Return the zero digit used for output."""
        return "0"

    def numberOptions(self):
        """Return the current number conversion flags."""
        return self._options

    def setNumberOptions(self, options):
        """Set the options for numeric parsing and formatting."""
        self._options = self.NumberOptions(options)

    def _group_sizes(self):
        return (3, 2) if self._name == "hi_IN" else (3, 3)

    def _group(self, number):
        sign = ""
        if number.startswith(("-", "+")):
            sign, number = number[0], number[1:]
        primary, secondary = self._group_sizes()
        groups = [number[-primary:]]
        number = number[:-primary]
        while number:
            groups.append(number[-secondary:])
            number = number[:-secondary]
        return sign + self.groupSeparator().join(reversed(groups))

    def _localize(self, number, grouping):
        match = re.fullmatch(r"([+-]?[0-9]+)(\.[0-9]*)?([eE][+-][0-9]+)?", number)
        if not match:
            return number
        integer, fraction, exponent = match.groups()
        if grouping and not exponent:
            integer = self._group(integer)
        if exponent and self._options & self.OmitLeadingZeroInExponent:
            exponent = exponent[:2] + str(int(exponent[2:]))
        return integer + (self.decimalPoint() + fraction[1:] if fraction else "") + (exponent or "")

    def _ascii_number(self, text, *, grouped=True, partial=False):
        text = text.strip().replace("−", "-")
        if self._name == "ar_EG":
            text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
        sep = self.groupSeparator()
        if sep in ("\u00a0", "\u202f"):
            text = text.replace(" ", sep)
        point = self.decimalPoint()
        if sep in text:
            if not grouped or self._options & self.RejectGroupSeparator:
                raise ValueError("grouped input disabled")
            whole = re.split(re.escape(point) + "|[eE]", text, maxsplit=1)[0]
            digits = whole.lstrip("+-").split(sep)
            primary, secondary = self._group_sizes()
            if sep in text[len(whole):]:
                raise ValueError("group separator outside the integer portion")
            if not partial and (not 1 <= len(digits[0]) <= secondary or len(digits[-1]) != primary
                                or any(len(digit) != secondary for digit in digits[1:-1])
                                or any(not re.fullmatch(r"[0-9]+", digit) for digit in digits)):
                raise ValueError("incorrect grouping")
            text = text.replace(sep, "")
        if point != "." and "." in text:
            raise ValueError("incorrect decimal separator")
        return text.replace(point, ".")

    def toString(self, value, format=None, precision=6):
        """Format a number, date, time or date-time using this locale."""
        if isinstance(value, datetime):
            value = QDateTime(value)
        elif isinstance(value, date):
            value = QDate(value)
        elif isinstance(value, time):
            value = QTime(value)
        if isinstance(value, (QDate, QTime, QDateTime)):
            if not value.isValid():
                return ""
            fmt = self.LongFormat if format is None else format
            if isinstance(value, QDate):
                return format_pattern(fmt if isinstance(fmt, str) else self.dateFormat(fmt),
                                      value._value, None, names=self._labels)
            if isinstance(value, QTime):
                pattern = fmt if isinstance(fmt, str) else self.timeFormat(fmt).removesuffix(" t")
                return format_pattern(pattern, None, value._value, names=self._labels)
            zone = value.timeZoneAbbreviation()
            return format_pattern(fmt if isinstance(fmt, str) else self.dateTimeFormat(fmt),
                                  value.date()._value, value.time()._value, zone, self._labels)
        grouping = not self._options & self.OmitGroupSeparator
        if isinstance(value, int):
            return self._localize(str(value), grouping)
        fmt = format or "g"
        if fmt not in "fFeEgG" or len(fmt) != 1:
            raise ValueError("unsupported floating-point format")
        if precision == self.FloatingPointShortest:
            number = repr(float(value))
            if number.endswith(".0"):
                number = number[:-2]
        else:
            precision = 6 if precision < 0 else precision
            alternate = "#" if fmt.lower() == "g" and self._options & self.IncludeTrailingZeroesAfterDot else ""
            number = f"{value:{alternate}.{precision}{fmt}}"
        return self._localize(number, grouping)

    def toInt(self, text):
        """Return a signed 32-bit integer and a success flag."""
        try:
            number = self._ascii_number(text)
            if re.fullmatch(r"[+-]?[0-9]+", number):
                result = int(number)
                if -2**31 <= result < 2**31:
                    return result, True
        except ValueError:
            pass
        return 0, False

    def toDouble(self, text):
        """Return a double and a success flag."""
        try:
            number = self._ascii_number(text)
            numeric = re.fullmatch(r"[+-]?(?:[0-9]+(?:\.([0-9]*))?|\.([0-9]+))(?:[eE][+-]?([0-9]+))?", number)
            if numeric:
                fraction = numeric[1] or numeric[2] or ""
                if fraction.endswith("0") and self._options & self.RejectTrailingZeroesAfterDot:
                    return 0.0, False
                if numeric[3] and len(numeric[3]) > 1 and numeric[3].startswith("0") and self._options & self.RejectLeadingZeroInExponent:
                    return 0.0, False
                result = float(number)
                return result, math.isfinite(result)
            if re.fullmatch(r"[+-]?inf|nan", number, re.I):
                return float(number), True
        except ValueError:
            pass
        return 0.0, False

    def toFloat(self, text):
        """Return a single-precision float and a success flag."""
        value, ok = self.toDouble(text)
        if not ok:
            return value, False
        try:
            return struct.unpack("f", struct.pack("f", value))[0], True
        except OverflowError:
            return math.copysign(math.inf, value), False

    def dateFormat(self, format=FormatType.LongFormat):
        """Return the date pattern for the requested width."""
        return self._row[8 if format == self.LongFormat else 7]

    def timeFormat(self, format=FormatType.LongFormat):
        """Return the time pattern for the requested width."""
        return TIME_PATTERNS.get(self._name, ("HH:mm", "HH:mm:ss t"))[format == self.LongFormat]

    def dateTimeFormat(self, format=FormatType.LongFormat):
        """Return the combined local date and time pattern."""
        return self.dateFormat(format) + " " + self.timeFormat(format)

    def _parse_temporal(self, cls, text, pattern):
        try:
            day, clock, zone = parse_pattern(text, pattern, cls is not QTime, cls is not QDate, self._labels)
            if cls is QDate:
                return cls(day)
            clock = QTime(*clock)
            if cls is QTime:
                return clock
            if not clock.isValid():
                return cls()
            spec, offset = _parse_zone(zone)
            return cls(day, clock, spec, offset)
        except (ValueError, OverflowError):
            return cls()

    def toDate(self, text, format=FormatType.LongFormat):
        """Parse a string as a localized date."""
        return self._parse_temporal(QDate, text, format if isinstance(format, str) else self.dateFormat(format))

    def toTime(self, text, format=FormatType.LongFormat):
        """Parse a string as a localized time."""
        pattern = format if isinstance(format, str) else self.timeFormat(format).removesuffix(" t")
        return self._parse_temporal(QTime, text, pattern)

    def toDateTime(self, text, format=FormatType.LongFormat):
        """Parse a string as a localized date and time."""
        return self._parse_temporal(QDateTime, text, format if isinstance(format, str) else self.dateTimeFormat(format))

    def monthName(self, month, format=FormatType.LongFormat):
        """Return a month label, using calendar-context grammatical form."""
        if not 1 <= month <= 12:
            return ""
        label = self._labels[0 if format == self.LongFormat else 1][month - 1]
        return label[0] if format == self.NarrowFormat else label

    def standaloneMonthName(self, month, format=FormatType.LongFormat):
        """Return a month label suitable for use outside a full date."""
        if self._name == "ru_RU" and format == self.LongFormat and 1 <= month <= 12:
            return "январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь".split()[month - 1]
        return self.monthName(month, format)

    def dayName(self, day, format=FormatType.LongFormat):
        """Return a weekday label, with Monday numbered one."""
        if not 1 <= day <= 7:
            return ""
        label = self._labels[2 if format == self.LongFormat else 3][day - 1]
        return label[0] if format == self.NarrowFormat else label

    def amText(self):
        """Return the localized morning marker."""
        return self._labels[4]

    def pmText(self):
        """Return the localized afternoon marker."""
        return self._labels[5]

    def textDirection(self):
        """Return the normal reading direction of the locale."""
        return Qt.RightToLeft if self.language() in (self.Arabic, self.Hebrew) else Qt.LeftToRight

    def uiLanguages(self):
        """Return preferred translation tags from specific to general."""
        if self._name == "C":
            return ["en"]
        lang, region = self._name.split("_")
        specific = {"zh_CN": "zh-Hans-CN", "zh_TW": "zh-Hant-TW"}.get(self._name)
        return ([specific] if specific else []) + [f"{lang}-{region}", lang]

    def __eq__(self, other):
        if not isinstance(other, QLocale):
            return NotImplemented
        return (self._name, self._options) == (other._name, other._options)

    def __repr__(self):
        return f"kiteui.QtCore.QLocale({self._name!r})"


for _enum in (QLocale.Language, QLocale.Country, QLocale.Script, QLocale.FormatType, QLocale.NumberOption):
    if not _enum.__doc__ or _enum.__doc__ == "An enumeration.":
        _enum.__doc__ = f"Supported {_enum.__name__.lower()} identifiers."
    for _name, _member in _enum.__members__.items():
        setattr(QLocale, _name, _member)
del _enum, _name, _member
