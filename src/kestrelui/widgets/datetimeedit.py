"""Section-based editing of dates, wall times, and date-time values."""

from datetime import date as pydate, datetime as pydatetime, time as pytime
from enum import IntFlag

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QDate, QDateTime, QEvent, QLocale, QPoint, QSize, QTime, Qt, Signal
from kestrelui.core._datetime_format import _tokens
from kestrelui.gui import QPainter, QValidator

from .abstractbutton import QAbstractButton
from .abstractspinbox import QAbstractSpinBox
from .calendarwidget import QCalendarWidget
from .style import QStyleOption
from .style.kestrel._p7_widgets_b import DATE_POPUP_BUTTON, DATE_POPUP_PANEL
from .widget import QWidget


_BASE_DATE = QDate(2000, 1, 1)
_MIN_DATE = QDate(1752, 9, 14)
_MAX_DATE = QDate(9999, 12, 31)
_MIN_TIME = QTime(0, 0)
_MAX_TIME = QTime(23, 59, 59, 999)
_POPUP_BUTTON = 24


class _CalendarButton(QAbstractButton):
    def __init__(self, parent):
        super().__init__(parent)
        type(self).setFocusPolicy(self, Qt.NoFocus)
        type(self).setToolTip(self, "Open calendar")
        _signal(self, "clicked").connect(parent._show_calendar)

    def paintEvent(self, event):
        option = QStyleOption()
        option.initFrom(self)
        with QPainter(self) as painter:
            type(self).style(self).drawPrimitive(DATE_POPUP_BUTTON, option, painter, self)


class _CalendarPopup(QWidget):
    def __init__(self, parent):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)

    def paintEvent(self, event):
        option = QStyleOption()
        option.initFrom(self)
        with QPainter(self) as painter:
            type(self).style(self).drawPrimitive(DATE_POPUP_PANEL, option, painter, self)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            type(self).hide(self)
            event.accept()
        else:
            event.ignore()


class QDateTimeEdit(QAbstractSpinBox):
    """Edit a date and time through sections parsed from a display format."""

    class Section(IntFlag):
        """Editable parts of a displayed date or time."""

        NoSection = 0
        AmPmSection = 0x1
        MSecSection = 0x2
        SecondSection = 0x4
        MinuteSection = 0x8
        HourSection = 0x10
        DaySection = 0x100
        MonthSection = 0x200
        YearSection = 0x400
        DateSections_Mask = 1792
        TimeSections_Mask = 31

    Sections = Section
    locals().update(Section.__members__)

    dateTimeChanged = Signal(QDateTime)
    dateChanged = Signal(QDate)
    timeChanged = Signal(QTime)
    _user_property_name = "dateTime"
    _kind = "datetime"
    _section_types = {
        "A": AmPmSection, "a": AmPmSection, "z": MSecSection, "s": SecondSection,
        "m": MinuteSection, "h": HourSection, "H": HourSection, "d": DaySection,
        "M": MonthSection, "y": YearSection,
    }

    def __init__(self, datetime=None, parent=None):
        if isinstance(datetime, QWidget):
            datetime, parent = None, datetime
        if isinstance(datetime, (QTime, pytime)):
            initial = QDateTime(_BASE_DATE, QTime(datetime))
        elif isinstance(datetime, (QDate, pydate)) and not isinstance(datetime, pydatetime):
            initial = QDateTime(QDate(datetime), _MIN_TIME)
        elif datetime is None:
            initial = QDateTime(_BASE_DATE, _MIN_TIME)
        else:
            initial = QDateTime(datetime)
        if not initial.isValid():
            initial = QDateTime(_BASE_DATE, _MIN_TIME)
        self._value = initial
        self._spec = initial.timeSpec()
        self._zone = initial.timeZone() if self._spec == Qt.TimeZone else None
        self._offset = initial.offsetFromUtc() if self._spec == Qt.OffsetFromUTC else 0
        date_bounds = (_BASE_DATE, _BASE_DATE) if self._kind == "time" else (_MIN_DATE, _MAX_DATE)
        self._min_datetime = self._make(date_bounds[0], _MIN_TIME)
        self._max_datetime = self._make(date_bounds[1], _MAX_TIME)
        self._value = self._clamp(self._value)
        self._format = ""
        self._explicit_format = False
        self._pattern = ()
        self._sections = ()
        self._spans = []
        self._section = 0
        self._has_meridiem = False
        self._digits = ""
        self._draft = None
        self._selecting = False
        self._use_popup = False
        self._calendar_popup_window = None
        self._calendar = None
        self._calendar_button = None
        self._preferred_day = None
        super().__init__(parent)
        self._calendar_button = _CalendarButton(self)
        type(self._calendar_button).hide(self._calendar_button)
        self._install_format(self._locale_format())

    def _make(self, date, time):
        return QDateTime(date, time, self._zone if self._zone is not None else self._spec, self._offset)

    def _normalize(self, value):
        if self._spec == Qt.TimeZone:
            return value.toTimeZone(self._zone)
        if self._spec == Qt.OffsetFromUTC:
            return value.toOffsetFromUtc(self._offset)
        return value if value.timeSpec() == self._spec else value.toTimeSpec(self._spec)

    @staticmethod
    def _key(value):
        return value.date().toJulianDay(), value.time().msecsSinceStartOfDay()

    def _clamp(self, value):
        if self._key(value) < self._key(self._min_datetime):
            return QDateTime(self._min_datetime)
        if self._key(value) > self._key(self._max_datetime):
            return QDateTime(self._max_datetime)
        return value

    def dateTime(self):
        """Return the current date-time value."""
        return QDateTime(self._value)

    def setDateTime(self, dateTime):
        """Set the date-time, converted to this editor's time specification."""
        value = QDateTime(dateTime)
        if value.isValid():
            self._set_value(self._normalize(value))

    def date(self):
        """Return the current calendar date."""
        return self._value.date()

    def setDate(self, date):
        """Set the date, preserving the current time when possible."""
        date = QDate(date)
        if date.isValid():
            self._set_value(self._make(date, type(self).time(self)))

    def time(self):
        """Return the current wall time."""
        return self._value.time()

    def setTime(self, time):
        """Set the wall time, preserving the date when possible."""
        time = QTime(time)
        if time.isValid():
            self._set_value(self._make(type(self).date(self), time))

    def _set_value(self, value, *, editing=False, stepping=False):
        if not value.isValid():
            return
        old = self._value
        self._value = self._clamp(value)
        if not editing:
            self._digits, self._draft = "", None
        if not stepping:
            self._preferred_day = None
        self._sync_editor()
        if self._calendar is not None and self._calendar.selectedDate() != type(self).date(self):
            self._calendar.setSelectedDate(type(self).date(self))
        if self._value != old or self._value.timeSpec() != old.timeSpec():
            _signal(self, "dateTimeChanged").emit(type(self).dateTime(self))
        if self._value.date() != old.date():
            _signal(self, "dateChanged").emit(type(self).date(self))
        if self._value.time() != old.time():
            _signal(self, "timeChanged").emit(type(self).time(self))

    def timeSpec(self):
        """Return the currently displayed time specification."""
        return self._spec

    def setTimeSpec(self, spec):
        """Display date-times in a different time specification."""
        spec = Qt.TimeSpec(spec)
        if spec == self._spec or spec in (Qt.TimeZone, Qt.OffsetFromUTC):
            return
        old = self._value
        self._spec, self._zone, self._offset = spec, None, 0
        if self._kind == "time":
            # A time-only editor retains its wall-time bounds and reference date.
            self._min_datetime = self._make(self._min_datetime.date(), self._min_datetime.time())
            self._max_datetime = self._make(self._max_datetime.date(), self._max_datetime.time())
            value = self._make(old.date(), old.time())
        else:
            low, high = self._normalize(self._min_datetime), self._normalize(self._max_datetime)
            self._min_datetime = low if low.isValid() else self._make(self._min_datetime.date(), self._min_datetime.time())
            self._max_datetime = high if high.isValid() else self._make(self._max_datetime.date(), self._max_datetime.time())
            value = self._normalize(old)
        self._set_value(value)

    def minimumDateTime(self):
        """Return the earliest selectable date-time."""
        return QDateTime(self._min_datetime)

    def maximumDateTime(self):
        """Return the latest selectable date-time."""
        return QDateTime(self._max_datetime)

    def setDateTimeRange(self, minimum, maximum):
        """Set both date-time bounds and clamp the current value."""
        low, high = QDateTime(minimum), QDateTime(maximum)
        if low.isValid() and high.isValid():
            low, high = self._normalize(low), self._normalize(high)
            if low.isValid() and high.isValid():
                self._min_datetime = low
                self._max_datetime = high if self._key(high) >= self._key(low) else QDateTime(low)
                self._set_value(self._value)
                if self._calendar is not None:
                    self._sync_calendar()

    def setMinimumDateTime(self, dateTime):
        """Set the lower bound, raising the upper bound when needed."""
        type(self).setDateTimeRange(self, dateTime, self._max_datetime)

    def setMaximumDateTime(self, dateTime):
        """Set the upper bound, lowering the lower bound when needed."""
        value = QDateTime(dateTime)
        if value.isValid():
            value = self._normalize(value)
            low = self._min_datetime if self._key(self._min_datetime) <= self._key(value) else value
            type(self).setDateTimeRange(self, low, value)

    def clearMinimumDateTime(self):
        """Reset the lower date-time bound to the default."""
        date = _BASE_DATE if self._kind == "time" else _MIN_DATE
        type(self).setMinimumDateTime(self, self._make(date, _MIN_TIME))

    def clearMaximumDateTime(self):
        """Reset the upper date-time bound to the default."""
        date = _BASE_DATE if self._kind == "time" else _MAX_DATE
        type(self).setMaximumDateTime(self, self._make(date, _MAX_TIME))

    def minimumDate(self):
        """Return the date part of the lower bound."""
        return self._min_datetime.date()

    def maximumDate(self):
        """Return the date part of the upper bound."""
        return self._max_datetime.date()

    def setDateRange(self, minimum, maximum):
        """Set the date bounds and preserve their time components."""
        minimum, maximum = QDate(minimum), QDate(maximum)
        if minimum.isValid() and maximum.isValid():
            type(self).setDateTimeRange(self, self._make(minimum, type(self).minimumTime(self)), self._make(maximum, type(self).maximumTime(self)))

    def setMinimumDate(self, date):
        """Set the date part of the lower bound."""
        date = QDate(date)
        if date.isValid():
            type(self).setMinimumDateTime(self, self._make(date, type(self).minimumTime(self)))

    def setMaximumDate(self, date):
        """Set the date part of the upper bound."""
        date = QDate(date)
        if date.isValid():
            type(self).setMaximumDateTime(self, self._make(date, type(self).maximumTime(self)))

    def clearMinimumDate(self):
        """Reset the date part of the lower bound."""
        type(self).setMinimumDate(self, _BASE_DATE if self._kind == "time" else _MIN_DATE)

    def clearMaximumDate(self):
        """Reset the date part of the upper bound."""
        type(self).setMaximumDate(self, _BASE_DATE if self._kind == "time" else _MAX_DATE)

    def minimumTime(self):
        """Return the time part of the lower bound."""
        return self._min_datetime.time()

    def maximumTime(self):
        """Return the time part of the upper bound."""
        return self._max_datetime.time()

    def setTimeRange(self, minimum, maximum):
        """Set the time bounds and preserve their dates."""
        minimum, maximum = QTime(minimum), QTime(maximum)
        if minimum.isValid() and maximum.isValid():
            type(self).setDateTimeRange(self, self._make(type(self).minimumDate(self), minimum), self._make(type(self).maximumDate(self), maximum))

    def setMinimumTime(self, time):
        """Set the time part of the lower bound."""
        time = QTime(time)
        if time.isValid():
            type(self).setMinimumDateTime(self, self._make(type(self).minimumDate(self), time))

    def setMaximumTime(self, time):
        """Set the time part of the upper bound."""
        time = QTime(time)
        if time.isValid():
            type(self).setMaximumDateTime(self, self._make(type(self).maximumDate(self), time))

    def clearMinimumTime(self):
        """Reset the time part of the lower bound."""
        type(self).setMinimumTime(self, _MIN_TIME)

    def clearMaximumTime(self):
        """Reset the time part of the upper bound."""
        type(self).setMaximumTime(self, _MAX_TIME)

    def _locale_format(self):
        locale = type(self).locale(self)
        formatter = {"date": locale.dateFormat, "time": locale.timeFormat,
                     "datetime": locale.dateTimeFormat}[self._kind]
        return formatter(QLocale.ShortFormat)

    def displayFormat(self):
        """Return the pattern used to display dates and times."""
        return self._format

    def setDisplayFormat(self, format):
        """Change the visible sections using a Qt date-time pattern."""
        if self._install_format(str(format)):
            self._explicit_format = True

    def _install_format(self, pattern):
        parts = _tokens(pattern, True, True)
        sections = tuple((i, token, self._section_types[token[0]]) for i, (code, token) in enumerate(parts)
                         if code and token[0] in self._section_types)
        if not sections:
            return False
        self._digits, self._draft = "", None
        self._format, self._pattern, self._sections = pattern, parts, sections
        self._has_meridiem = any(section == self.AmPmSection for _, _, section in sections)
        self._section = min(self._section, len(sections) - 1)
        self._sync_editor()
        self._position_editor()
        type(self).updateGeometry(self)
        return True

    def displayedSections(self):
        """Return the section flags represented by the current display format."""
        flags = self.NoSection
        for _, _, section in self._sections:
            flags |= section
        return flags

    def sectionCount(self):
        """Return the number of editable fields, including repeated fields."""
        return len(self._sections)

    def sectionAt(self, index):
        """Return the section at the given display position."""
        return self._sections[index][2] if 0 <= index < type(self).sectionCount(self) else self.NoSection

    def currentSection(self):
        """Return the section currently receiving keyboard input."""
        return type(self).sectionAt(self, self._section)

    def setCurrentSection(self, section):
        """Select the first occurrence of a displayed section."""
        if section == type(self).currentSection(self):
            self._select_section()
            return
        index = next((i for i, (_, _, target) in enumerate(self._sections) if target == section), -1)
        type(self).setCurrentSectionIndex(self, index)

    def setSelectedSection(self, section):
        """Select the given displayed section for editing."""
        type(self).setCurrentSection(self, section)

    def currentSectionIndex(self):
        """Return the index of the section receiving keyboard input."""
        return self._section

    def setCurrentSectionIndex(self, index):
        """Select the editable section at the given position."""
        if 0 <= index < type(self).sectionCount(self):
            if index != self._section:
                self._finish_digits()
                self._section = index
                self._preferred_day = None
            self._select_section()

    def sectionText(self, section):
        """Return the text shown for the first occurrence of this section."""
        for (_, _, current), (start, end) in zip(self._sections, self._spans):
            if current == section:
                return type(self).lineEdit(self).text()[start:end]
        return ""

    def _render(self, value, digits=""):
        locale = type(self).locale(self)
        display = []
        spans = []
        length = 0
        for code, token in self._pattern:
            if code:
                if token in ("h", "hh") and self._has_meridiem:
                    hour = value.time().hour() % 12 or 12
                    segment = str(hour).zfill(len(token))
                else:
                    segment = locale.toString(value, token)
                if token[0] in self._section_types:
                    if len(spans) == self._section and digits:
                        segment = digits
                    spans.append((length, length + len(segment)))
            else:
                segment = token
            display.append(segment)
            length += len(segment)
        return "".join(display), spans

    def textFromDateTime(self, dateTime):
        """Format a date-time using the active pattern and locale."""
        value = QDateTime(dateTime)
        return self._render(value)[0] if value.isValid() else ""

    def dateTimeFromText(self, text):
        """Parse date and time sections from a complete editor string."""
        locale = type(self).locale(self)
        flags = type(self).displayedSections(self)
        has_date = flags & (self.YearSection | self.MonthSection | self.DaySection)
        has_time = flags & (self.AmPmSection | self.HourSection | self.MinuteSection | self.SecondSection | self.MSecSection)
        if has_date and has_time:
            parsed = locale.toDateTime(text, self._format)
            return self._make(parsed.date(), parsed.time()) if parsed.isValid() else QDateTime()
        if has_date:
            date = locale.toDate(text, self._format)
            date = self._complete_date(date) if date.isValid() else date
            return self._make(date, type(self).time(self)) if date.isValid() else QDateTime()
        time = locale.toTime(text, self._format)
        if time.isValid():
            present = type(self).time(self)
            time = QTime(time.hour() if flags & self.HourSection else present.hour(),
                         time.minute() if flags & self.MinuteSection else present.minute(),
                         time.second() if flags & self.SecondSection else present.second(),
                         time.msec() if flags & self.MSecSection else present.msec())
        return self._make(type(self).date(self), time) if time.isValid() else QDateTime()

    def _complete_date(self, date):
        current = type(self).date(self)
        sections = type(self).displayedSections(self)
        year = date.year() if sections & self.YearSection else current.year()
        if any(token == "yy" for _, token, _ in self._sections) and not any(
                token == "yyyy" for _, token, _ in self._sections):
            year = current.year() // 100 * 100 + year % 100
        month = date.month() if sections & self.MonthSection else current.month()
        day = date.day() if sections & self.DaySection else current.day()
        return QDate(year, month, min(day, QDate(year, month, 1).daysInMonth()))

    def _sync_editor(self):
        editor = type(self).lineEdit(self)
        if editor is None or not self._pattern:
            return
        text, self._spans = self._render(self._draft or self._value, self._digits)
        if not self._digits and self._draft is None and self._value == self._min_datetime and type(self).specialValueText(self):
            text = type(self).specialValueText(self)
        type(editor).setText(editor, text)
        if type(editor).hasFocus(editor):
            self._select_section()
        self._request_update()

    def _select_section(self):
        if self._selecting or not self._spans:
            return
        self._selecting = True
        try:
            start, end = self._spans[self._section]
            _class_method(type(self).lineEdit(self), "setSelection")(start, end - start)
        finally:
            self._selecting = False

    def validate(self, input, pos):
        """Classify a complete pattern or a possible partial section entry."""
        if not self._pattern or self._digits or not input:
            return QValidator.Intermediate, input, pos
        if input == self._render(self._draft or self._value)[0] or input == type(self).specialValueText(self):
            return QValidator.Acceptable, input, pos
        value = type(self).dateTimeFromText(self, input)
        if value.isValid():
            state = QValidator.Acceptable if self._key(value) == self._key(self._clamp(value)) else QValidator.Intermediate
        else:
            state = QValidator.Intermediate
        return state, input, pos

    def _editor_edited(self, text):
        if type(self).keyboardTracking(self):
            value = type(self).dateTimeFromText(self, text)
            if value.isValid():
                self._set_value(value)
        self._request_update()

    def _interpret_spinbox_text(self):
        if not self._pattern:
            return
        self._finish_digits()
        if self._draft is not None:
            self._set_value(self._draft)
        elif type(self).text(self) != self._render(self._value)[0] and type(self).text(self) != type(self).specialValueText(self):
            value = type(self).dateTimeFromText(self, type(self).text(self))
            if value.isValid():
                self._set_value(value)
        self._sync_editor()

    def _number_limits(self, token, section):
        if section == self.YearSection:
            return (0, 99, 2) if token == "yy" else (1, 9999, 4)
        if section == self.MonthSection:
            return 1, 12, 2
        if section == self.DaySection:
            return 1, 31, 2
        if section == self.HourSection:
            return (1, 12, 2) if self._has_meridiem and token[0] == "h" else (0, 23, 2)
        if section == self.MSecSection:
            return 0, 999, 3
        return 0, 59, 2

    def _replace_section(self, value, token, section, number):
        date, time = value.date(), value.time()
        year, month, day = date.getDate()
        hour, minute, second, msec = time.hour(), time.minute(), time.second(), time.msec()
        if section == self.YearSection:
            year = year // 100 * 100 + number if token == "yy" else number
        elif section == self.MonthSection:
            month = number
        elif section == self.DaySection:
            day = number
        elif section == self.AmPmSection:
            hour = hour % 12 + number * 12
        elif section == self.HourSection:
            hour = number % 12 + (hour // 12) * 12 if self._has_meridiem and token[0] == "h" else number
        elif section == self.MinuteSection:
            minute = number
        elif section == self.SecondSection:
            second = number
        elif section == self.MSecSection:
            msec = number
        day = min(day, QDate(year, month, 1).daysInMonth())
        return self._make(QDate(year, month, day), QTime(hour, minute, second, msec))

    def _finish_digits(self):
        if not self._digits:
            return
        number = int(self._digits)
        self._digits = ""
        _, token, section = self._sections[self._section]
        low, high, _ = self._number_limits(token, section)
        if low <= number <= high:
            self._accept_entry(self._replace_section(self._draft or self._value, token, section, number))
        else:
            self._sync_editor()

    def _accept_entry(self, value):
        self._preferred_day = None
        if value.isValid() and type(self).keyboardTracking(self):
            self._set_value(value, editing=True)
        elif value.isValid():
            self._draft = value
            self._sync_editor()
        else:
            self._sync_editor()

    def _type_digit(self, digit):
        _, token, section = self._sections[self._section]
        if section == self.AmPmSection:
            return
        low, high, width = self._number_limits(token, section)
        candidate = self._digits + digit
        if int(candidate) > high and len(candidate) > 1:
            candidate = digit
        self._digits = candidate
        number = int(candidate)
        if len(candidate) >= width or (number >= low and number * 10 > high):
            self._finish_digits()
            self._section = (self._section + 1) % type(self).sectionCount(self)
        self._sync_editor()

    def _handle_key(self, event, override=False):
        if not self._sections:
            return super()._handle_key(event, override)
        key, text = event.key(), event.text()
        editable = not type(self).isReadOnly(self) and not event.modifiers() & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)
        if key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End) and editable:
            if not override:
                if key in (Qt.Key_Home, Qt.Key_End):
                    target = type(self).sectionCount(self) - 1 if key == Qt.Key_End else 0
                else:
                    forward = (key == Qt.Key_Right) != (type(self).layoutDirection(self) == Qt.RightToLeft)
                    target = max(0, min(type(self).sectionCount(self) - 1, self._section + (1 if forward else -1)))
                type(self).setCurrentSectionIndex(self, target)
            event.accept()
            return True
        if editable and len(text) == 1 and text.isdecimal():
            if not override:
                self._type_digit(str(int(text)))
            event.accept()
            return True
        if editable and type(self).currentSection(self) == self.AmPmSection and text:
            locale = type(self).locale(self)
            starts = (locale.amText().casefold()[:1], locale.pmText().casefold()[:1])
            lower = text.casefold()
            if lower in starts or lower in ("a", "p"):
                if not override:
                    pm = lower == starts[1] or lower == "p"
                    self._accept_entry(self._replace_section(self._draft or self._value, "AP", self.AmPmSection, int(pm)))
                event.accept()
                return True
        if self._popup_available() and (key == Qt.Key_F4 or (key == Qt.Key_Down and event.modifiers() & Qt.AltModifier)):
            if not override:
                self._show_calendar()
            event.accept()
            return True
        if key == Qt.Key_Escape and (self._digits or self._draft is not None):
            if not override:
                self._digits, self._draft = "", None
                self._sync_editor()
            event.accept()
            return True
        return super()._handle_key(event, override)

    def eventFilter(self, watched, event):
        """Keep section selection synchronized with pointer and focus input."""
        if watched is type(self).lineEdit(self) and self._spans:
            if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
                position = _class_method(type(self).lineEdit(self), "cursorPosition")()
                target = next((i for i, (_, end) in enumerate(self._spans) if position <= end), len(self._spans) - 1)
                type(self).setCurrentSectionIndex(self, target)
            elif event.type() == QEvent.FocusIn:
                self._select_section()
        return super().eventFilter(watched, event)

    def _stepped(self, steps):
        section = type(self).currentSection(self)
        date, time = type(self).date(self), type(self).time(self)
        if section in (self.YearSection, self.MonthSection):
            wanted = self._preferred_day or date.day()
            base = QDate(date.year(), date.month(), 1)
            base = base.addYears(steps) if section == self.YearSection else base.addMonths(steps)
            date = base.addDays(min(wanted, base.daysInMonth()) - 1)
        elif section == self.DaySection:
            date = date.addDays(steps)
        else:
            units = {self.AmPmSection: 43200000, self.HourSection: 3600000, self.MinuteSection: 60000,
                     self.SecondSection: 1000, self.MSecSection: 1}
            delta = units.get(section, 0) * steps
            day, millis = divmod(time.msecsSinceStartOfDay() + delta, 86400000)
            if self._kind != "time":
                date = date.addDays(day)
            elif day and not type(self).wrapping(self):
                return QDateTime(self._max_datetime if steps > 0 else self._min_datetime)
            time = QTime.fromMSecsSinceStartOfDay(millis)
        if date < type(self).minimumDate(self):
            return QDateTime(self._min_datetime)
        if date > type(self).maximumDate(self):
            return QDateTime(self._max_datetime)
        return self._make(date, time)

    def stepEnabled(self):
        """Return the allowed directions for stepping the selected section."""
        if type(self).isReadOnly(self) or not self._sections:
            return self.StepNone
        flags = self.StepNone
        for step, flag in ((1, self.StepUpEnabled), (-1, self.StepDownEnabled)):
            value = self._stepped(step)
            if value.isValid() and self._clamp(value) != self._value:
                flags |= flag
            elif type(self).wrapping(self) and self._min_datetime != self._max_datetime:
                flags |= flag
        return flags

    def stepBy(self, steps):
        """Step the currently selected date or time section."""
        if type(self).isReadOnly(self) or not self._sections or not steps:
            return
        self._interpret_spinbox_text()
        if type(self).currentSection(self) in (self.MonthSection, self.YearSection) and self._preferred_day is None:
            self._preferred_day = type(self).date(self).day()
        value = self._stepped(int(steps))
        if type(self).wrapping(self) and value.isValid() and self._clamp(value) == self._value:
            value = self._min_datetime if steps > 0 else self._max_datetime
        self._set_value(value, stepping=True)
        self._select_section()

    def calendarPopup(self):
        """Return whether a drop-down calendar is requested."""
        return self._use_popup

    def setCalendarPopup(self, enable):
        """Enable the drop-down calendar for formats containing a date."""
        self._use_popup = bool(enable)
        if not self._use_popup and self._calendar_popup_window is not None:
            self._calendar_popup_window.hide()
        self._position_editor()
        type(self).updateGeometry(self)
        self._request_update()

    def _popup_available(self):
        return self._use_popup and bool(type(self).displayedSections(self) & (self.DaySection | self.MonthSection | self.YearSection))

    def calendarWidget(self):
        """Return the calendar used by the popup, creating it when necessary."""
        if not self._popup_available():
            return None
        if self._calendar is None:
            type(self).setCalendarWidget(self, QCalendarWidget())
        return self._calendar

    def setCalendarWidget(self, calendarWidget):
        """Replace the calendar used by the date popup."""
        if not self._popup_available() or calendarWidget is self._calendar or calendarWidget is None:
            return
        if self._calendar_popup_window is None:
            self._calendar_popup_window = _CalendarPopup(self)
        if self._calendar is not None:
            self._calendar.clicked.disconnect(self._calendar_picked)
            self._calendar.activated.disconnect(self._calendar_picked)
            self._calendar.hide()
            self._calendar.deleteLater()
        self._calendar = calendarWidget
        calendarWidget.setParent(self._calendar_popup_window)
        calendarWidget.clicked.connect(self._calendar_picked)
        calendarWidget.activated.connect(self._calendar_picked)
        self._sync_calendar()

    def _sync_calendar(self):
        self._calendar.setLocale(type(self).locale(self))
        self._calendar.setLayoutDirection(type(self).layoutDirection(self))
        self._calendar.setDateRange(type(self).minimumDate(self), type(self).maximumDate(self))
        self._calendar.setSelectedDate(type(self).date(self))

    def _show_calendar(self):
        if not self._popup_available() or type(self).isReadOnly(self) or not type(self).isEnabled(self):
            return
        self._interpret_spinbox_text()
        calendar = type(self).calendarWidget(self)
        self._sync_calendar()
        popup = self._calendar_popup_window
        screen = type(self).screen(self).availableGeometry()
        calendar_size = calendar.sizeHint()
        size = calendar_size + QSize(2, 2)
        origin = type(self).mapToGlobal(self, QPoint(0, 0))
        x = origin.x() if type(self).layoutDirection(self) == Qt.LeftToRight else origin.x() + type(self).width(self) - size.width()
        x = min(max(screen.left(), x), max(screen.left(), screen.right() + 1 - size.width()))
        y = origin.y() + type(self).height(self)
        if y + size.height() > screen.bottom() + 1:
            y = max(screen.top(), origin.y() - size.height())
        popup.setGeometry(x, y, size.width(), size.height())
        calendar.setGeometry(1, 1, calendar_size.width(), calendar_size.height())
        calendar.show()
        popup.show()
        calendar.setFocus(Qt.PopupFocusReason)

    def _calendar_picked(self, date):
        type(self).setDate(self, date)
        self._calendar_popup_window.hide()

    def initStyleOption(self, option):
        """Populate the spin-box style option, replacing arrows in popup mode."""
        super().initStyleOption(option)
        option.calendarPopup = self._popup_available()
        if option.calendarPopup:
            option.buttonSymbols = self.NoButtons

    def _position_editor(self):
        super()._position_editor()
        if self._calendar_button is None:
            return
        popup = self._popup_available()
        _virtual(self._calendar_button, "setVisible")(popup)
        type(self._calendar_button).setEnabled(self._calendar_button, not type(self).isReadOnly(self))
        if popup:
            rtl = type(self).layoutDirection(self) == Qt.RightToLeft
            from .style.kestrel._qss_chrome import date_popup_rect
            from .style.kestrel._qss_parts import trim_trailing

            _, button = date_popup_rect(self._style_option(), self)
            self._calendar_button.setGeometry(button)
            type(self).lineEdit(self).setGeometry(trim_trailing(type(self).lineEdit(self).geometry(), button,
                                                       Qt.RightToLeft if rtl else Qt.LeftToRight))
            self._calendar_button.raise_()

    def setReadOnly(self, readOnly):
        """Update editing and popup availability."""
        super().setReadOnly(readOnly)
        self._position_editor()

    def changeEvent(self, event):
        """Refresh localized values when the widget inherits a new locale."""
        super().changeEvent(event)
        if event.type() == QEvent.LocaleChange:
            if self._explicit_format:
                self._sync_editor()
            else:
                self._install_format(self._locale_format())
            if self._calendar is not None:
                self._sync_calendar()

    def sizeHint(self):
        """Allow enough space for the formatted value and its controls."""
        base = super().sizeHint()
        width = max(type(self).fontMetrics(self).horizontalAdvance(type(self).text(self)) + 48, base.width())
        return QSize(width, base.height())


class QDateEdit(QDateTimeEdit):
    """Edit a calendar date using the locale's short date format."""

    _kind = "date"
    _user_property_name = "date"
    userDateChanged = Signal(QDate)

    def __init__(self, date=None, parent=None):
        super().__init__(date, parent)
        _signal(self, "dateChanged").connect(_signal(self, "userDateChanged"))


class QTimeEdit(QDateTimeEdit):
    """Edit a wall time using the locale's short time format."""

    _kind = "time"
    _user_property_name = "time"
    userTimeChanged = Signal(QTime)

    def __init__(self, time=None, parent=None):
        super().__init__(time, parent)
        _signal(self, "timeChanged").connect(_signal(self, "userTimeChanged"))
