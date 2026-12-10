"""A locale-aware, keyboard-accessible calendar for choosing one date."""

from enum import IntEnum

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QDate, QEvent, QLocale, QRect, QSize, Qt, Signal
from kestrelui.gui import QPainter, QTextCharFormat

from .menu import QMenu
from .style import QStyleOption
from .style.kestrel._p7_widgets_b import CALENDAR_CELL, CALENDAR_PANEL
from .toolbutton import QToolButton
from .spinbox import QSpinBox
from .widget import QWidget


_CELL = 32
_NAV = 36
_FIRST_DATE = QDate(-4713, 11, 25)
_LAST_DATE = QDate(9999, 12, 31)


def _first_of_month(date):
    return QDate(date.year(), date.month(), 1)


class _CalendarView(QWidget):
    _qss_class_name = "QCalendarView"
    _qss_type_aliases = ("QTableView", "QAbstractItemView")


class QCalendarWidget(QWidget):
    """Display a Gregorian month grid with range-limited date selection."""

    _qss_background_mode = "auto"

    class HorizontalHeaderFormat(IntEnum):
        """Choose how weekday names appear along the top."""

        NoHorizontalHeader, SingleLetterDayNames, ShortDayNames, LongDayNames = range(4)

    class VerticalHeaderFormat(IntEnum):
        """Choose whether the grid shows ISO week numbers."""

        NoVerticalHeader, ISOWeekNumbers = range(2)

    class SelectionMode(IntEnum):
        """Enable or disable interactive date selection."""

        NoSelection, SingleSelection = range(2)

    locals().update(HorizontalHeaderFormat.__members__)
    locals().update(VerticalHeaderFormat.__members__)
    locals().update(SelectionMode.__members__)

    selectionChanged = Signal()
    clicked = Signal(QDate)
    activated = Signal(QDate)
    currentPageChanged = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._selected = QDate.currentDate()
        self._page = _first_of_month(self._selected)
        self._min_date = QDate(_FIRST_DATE)
        self._max_date = QDate(_LAST_DATE)
        self._first_day = None
        self._selection_mode = self.SingleSelection
        self._horizontal_header = self.ShortDayNames
        self._vertical_header = self.ISOWeekNumbers
        self._navigation = True
        self._grid = False
        self._header_format = QTextCharFormat()
        self._week_formats = {}
        self._date_formats = {}
        self._pressed_date = QDate()

        self._navigation_bar = QWidget(self)
        self._navigation_bar._qss_background_mode = "auto"
        type(self._navigation_bar).setObjectName(self._navigation_bar, "qt_calendar_navigationbar")
        self._calendar_view = _CalendarView(self)
        type(self._calendar_view).setObjectName(self._calendar_view, "qt_calendar_calendarview")
        type(self._calendar_view).hide(self._calendar_view)
        self._previous = QToolButton(self._navigation_bar)
        type(self._previous).setObjectName(self._previous, "qt_calendar_prevmonth")
        type(self._previous).setArrowType(self._previous, Qt.LeftArrow)
        type(self._previous).setToolTip(self._previous, "Previous month")
        _signal(self._previous, "clicked").connect(_class_method(self, "showPreviousMonth"))
        self._next = QToolButton(self._navigation_bar)
        type(self._next).setObjectName(self._next, "qt_calendar_nextmonth")
        type(self._next).setArrowType(self._next, Qt.RightArrow)
        type(self._next).setToolTip(self._next, "Next month")
        _signal(self._next, "clicked").connect(_class_method(self, "showNextMonth"))
        self._month = QToolButton(self._navigation_bar)
        type(self._month).setObjectName(self._month, "qt_calendar_monthbutton")
        self._year = QToolButton(self._navigation_bar)
        type(self._year).setObjectName(self._year, "qt_calendar_yearbutton")
        self._year_edit = QSpinBox(self._navigation_bar)
        type(self._year_edit).setObjectName(self._year_edit, "qt_calendar_yearedit")
        type(self._year_edit).setToolTip(self._year_edit, "Year")
        type(self._year_edit).hide(self._year_edit)
        _signal(self._year_edit, "editingFinished").connect(self._commit_year_edit)
        self._month_menu = QMenu(self._month)
        type(self._month_menu).setObjectName(self._month_menu, "qt_calendar_monthmenu")
        self._year_menu = QMenu(self._year)
        for button, menu in ((self._month, self._month_menu), (self._year, self._year_menu)):
            type(button).setToolButtonStyle(button, Qt.ToolButtonTextOnly)
            type(button).setPopupMode(button, QToolButton.InstantPopup)
            type(button).setMenu(button, menu)
        _signal(self._month_menu, "aboutToShow").connect(self._populate_month_menu)
        _signal(self._year_menu, "aboutToShow").connect(self._populate_year_menu)
        for button in self._nav_buttons():
            type(button).setFocusPolicy(button, Qt.NoFocus)
        type(self).setFocusPolicy(self, Qt.StrongFocus)
        self._sync_navigation()

    def _nav_buttons(self):
        return self._previous, self._month, self._year, self._next

    def selectedDate(self):
        """Return the currently selected date."""
        return QDate(self._selected)

    def setSelectedDate(self, date):
        """Select a date, bounded by the current minimum and maximum."""
        value = QDate(date)
        if value.isValid():
            self._select(self._bounded(value))

    def _bounded(self, date):
        return min(self._max_date, max(self._min_date, date))

    def _select(self, date):
        old, self._selected = self._selected, date
        type(self).setCurrentPage(self, date.year(), date.month())
        if old != date:
            self._request_update()
            _signal(self, "selectionChanged").emit()

    def minimumDate(self):
        """Return the earliest selectable date."""
        return QDate(self._min_date)

    def setMinimumDate(self, date):
        """Set the lower bound and expand the upper bound if needed."""
        date = QDate(date)
        if date.isValid():
            type(self).setDateRange(self, date, max(date, self._max_date))

    def maximumDate(self):
        """Return the latest selectable date."""
        return QDate(self._max_date)

    def setMaximumDate(self, date):
        """Set the upper bound and expand the lower bound if needed."""
        date = QDate(date)
        if date.isValid():
            type(self).setDateRange(self, min(date, self._min_date), date)

    def setDateRange(self, minimum, maximum):
        """Restrict selection and page navigation to a date interval."""
        minimum, maximum = QDate(minimum), QDate(maximum)
        if minimum.isValid() and maximum.isValid():
            self._min_date, self._max_date = minimum, max(minimum, maximum)
            selected = self._bounded(self._selected)
            if selected != self._selected:
                self._select(selected)
            else:
                type(self).setCurrentPage(self, self._page.year(), self._page.month())
            self._sync_navigation()
            self._request_update()

    def firstDayOfWeek(self):
        """Return the first weekday, using the locale until explicitly set."""
        if self._first_day is not None:
            return self._first_day
        country = type(self).locale(self).country()
        if country == QLocale.Egypt:
            return Qt.Saturday
        if country in (QLocale.Brazil, QLocale.India, QLocale.Israel, QLocale.Japan,
                       QLocale.SouthKorea, QLocale.Taiwan, QLocale.UnitedStates):
            return Qt.Sunday
        return Qt.Monday

    def setFirstDayOfWeek(self, dayOfWeek):
        """Set the weekday that starts each displayed week."""
        self._first_day = Qt.DayOfWeek(dayOfWeek)
        self._request_update()

    def horizontalHeaderFormat(self):
        """Return the weekday header format."""
        return self._horizontal_header

    def setHorizontalHeaderFormat(self, format):
        """Choose the weekday header format and visibility."""
        self._horizontal_header = self.HorizontalHeaderFormat(format)
        type(self).updateGeometry(self)
        self._request_update()

    def verticalHeaderFormat(self):
        """Return the week number header format."""
        return self._vertical_header

    def setVerticalHeaderFormat(self, format):
        """Show or hide the ISO week number column."""
        self._vertical_header = self.VerticalHeaderFormat(format)
        type(self).updateGeometry(self)
        self._request_update()

    def isGridVisible(self):
        """Return whether dividers are drawn between the days."""
        return self._grid

    def setGridVisible(self, show):
        """Show or hide dividers between the days."""
        self._grid = bool(show)
        self._request_update()

    def selectionMode(self):
        """Return the interactive selection mode."""
        return self._selection_mode

    def setSelectionMode(self, mode):
        """Enable or disable interactive date selection."""
        self._selection_mode = self.SelectionMode(mode)
        self._request_update()

    def isNavigationBarVisible(self):
        """Return whether the month and year controls are shown."""
        return self._navigation

    def setNavigationBarVisible(self, visible):
        """Show or hide the month and year controls."""
        self._navigation = bool(visible)
        self._sync_navigation()
        type(self).updateGeometry(self)
        self._request_update()

    def headerTextFormat(self):
        """Return the character format used in the calendar headers."""
        return QTextCharFormat(self._header_format)

    def setHeaderTextFormat(self, format):
        """Set the character format used in the calendar headers."""
        self._header_format = QTextCharFormat(format)
        self._request_update()

    def weekdayTextFormat(self, dayOfWeek):
        """Return any custom formatting for the given weekday."""
        return QTextCharFormat(self._week_formats.get(Qt.DayOfWeek(dayOfWeek)))

    def setWeekdayTextFormat(self, dayOfWeek, format):
        """Set the character format shared by dates of a weekday."""
        self._week_formats[Qt.DayOfWeek(dayOfWeek)] = QTextCharFormat(format)
        self._request_update()

    def dateTextFormat(self, date=None):
        """Return a date's format, or all explicitly configured formats."""
        if date is None:
            return {QDate(day): QTextCharFormat(fmt) for day, fmt in self._date_formats.items()}
        return QTextCharFormat(self._date_formats.get(QDate(date)))

    def setDateTextFormat(self, date, format):
        """Format one date, or clear all date formats with an invalid date."""
        date = QDate(date)
        if not date.isValid():
            self._date_formats.clear()
        elif format.propertyCount():
            self._date_formats[date] = QTextCharFormat(format)
        else:
            self._date_formats.pop(date, None)
        self._request_update()

    def yearShown(self):
        """Return the year of the month on screen."""
        return self._page.year()

    def monthShown(self):
        """Return the displayed month number."""
        return self._page.month()

    def setCurrentPage(self, year, month):
        """Show a month within the range without changing the selected date."""
        date = QDate(year, month, 1)
        if not date.isValid():
            return
        page = max(_first_of_month(self._min_date), min(_first_of_month(self._max_date), date))
        if page != self._page:
            self._page = page
            self._sync_navigation()
            self._request_update()
            _signal(self, "currentPageChanged").emit(page.year(), page.month())

    def showNextMonth(self):
        """Display the next month."""
        self._show(self._page.addMonths(1))

    def showPreviousMonth(self):
        """Display the preceding month."""
        self._show(self._page.addMonths(-1))

    def showNextYear(self):
        """Display the same month in the next year."""
        self._show(self._page.addYears(1))

    def showPreviousYear(self):
        """Display the same month in the preceding year."""
        self._show(self._page.addYears(-1))

    def showToday(self):
        """Display the month containing today's date."""
        self._show(QDate.currentDate())

    def showSelectedDate(self):
        """Display the month of the selected date."""
        self._show(self._selected)

    def _show(self, date):
        type(self).setCurrentPage(self, date.year(), date.month())

    def _sync_navigation(self):
        locale = type(self).locale(self)
        type(self._month).setText(self._month, locale.standaloneMonthName(type(self).monthShown(self)))
        type(self._year).setText(self._year, str(type(self).yearShown(self)))
        type(self._previous).setEnabled(self._previous, self._page > _first_of_month(self._min_date))
        type(self._next).setEnabled(self._next, self._page < _first_of_month(self._max_date))
        rtl = type(self).layoutDirection(self) == Qt.RightToLeft
        type(self._previous).setArrowType(self._previous, Qt.RightArrow if rtl else Qt.LeftArrow)
        type(self._next).setArrowType(self._next, Qt.LeftArrow if rtl else Qt.RightArrow)
        _virtual(self._navigation_bar, "setVisible")(self._navigation)
        for button in self._nav_buttons():
            _virtual(button, "setVisible")(self._navigation)
        self._layout_navigation()
        if type(self._year_edit).isVisible(self._year_edit):
            self._year.hide()

    def _layout_navigation(self):
        width = type(self).width(self)
        type(self._navigation_bar).setGeometry(self._navigation_bar, 0, 0, width, _NAV)
        type(self._previous).setGeometry(self._previous, QRect(2, 2, _CELL, _CELL))
        type(self._next).setGeometry(self._next, QRect(width - _CELL - 2, 2, _CELL, _CELL))
        middle = max(0, width - 2 * (_CELL + 4))
        year_width = min(68, middle // 2)
        month_width = max(0, middle - year_width)
        type(self._month).setGeometry(self._month, _CELL + 4, 2, month_width, _CELL)
        type(self._year).setGeometry(self._year, _CELL + 4 + month_width, 2, year_width, _CELL)
        if type(self).layoutDirection(self) == Qt.RightToLeft:
            for button in self._nav_buttons():
                rect = button.geometry()
                button.move(width - rect.right() - 1, rect.y())
        type(self._year_edit).setGeometry(self._year_edit, type(self._year).geometry(self._year))

    def _populate_month_menu(self):
        self._month_menu.clear()
        locale, year = type(self).locale(self), type(self).yearShown(self)
        for month in range(1, 13):
            action = self._month_menu.addAction(locale.standaloneMonthName(month))
            action.setEnabled(_first_of_month(self._min_date) <= QDate(year, month, 1)
                              <= _first_of_month(self._max_date))
            action.setCheckable(True)
            action.setChecked(month == type(self).monthShown(self))
            action.triggered.connect(lambda _checked=False, value=month: type(self).setCurrentPage(self, year, value))

    def _open_year_edit(self):
        self._year_edit.setRange(self._min_date.year(), self._max_date.year())
        self._year_edit.setValue(type(self).yearShown(self))
        self._year.hide()
        self._year_edit.show()
        self._year_edit.setFocus()
        self._year_edit.selectAll()

    def _commit_year_edit(self):
        if self._year_edit.isHidden():
            return
        year = self._year_edit.value()
        self._year_edit.hide()
        self._year.setVisible(self._navigation)
        if year:
            type(self).setCurrentPage(self, year, type(self).monthShown(self))

    def _populate_year_menu(self):
        self._year_menu.clear()
        year = type(self).yearShown(self)
        for value in range(max(self._min_date.year(), year - 6), min(self._max_date.year(), year + 6) + 1):
            if value == 0:
                continue
            action = self._year_menu.addAction(str(value))
            action.setCheckable(True)
            action.setChecked(value == year)
            action.triggered.connect(lambda _checked=False, target=value: type(self).setCurrentPage(self, target, type(self).monthShown(self)))

    def _grid_rect(self):
        return type(self).rect(self).adjusted(0, _NAV if self._navigation else 0, 0, 0)

    def _cell_rect(self, column, row):
        grid = self._grid_rect()
        columns = 7 + bool(self._vertical_header)
        rows = 6 + bool(self._horizontal_header)
        if type(self).layoutDirection(self) == Qt.RightToLeft:
            column = columns - 1 - column
        left = grid.x() + column * grid.width() // columns
        right = grid.x() + (column + 1) * grid.width() // columns
        top = grid.y() + row * grid.height() // rows
        bottom = grid.y() + (row + 1) * grid.height() // rows
        return QRect(left, top, right - left, bottom - top)

    def _first_visible(self):
        return self._page.addDays(-((self._page.dayOfWeek() - type(self).firstDayOfWeek(self)) % 7))

    def _day_rect(self, date):
        offset = self._first_visible().daysTo(date)
        if not 0 <= offset < 42:
            return QRect()
        row, column = divmod(offset, 7)
        return self._cell_rect(column + bool(self._vertical_header), row + bool(self._horizontal_header))

    def _date_at(self, point):
        start = self._first_visible()
        # Reuse the exact painted cell rectangles for fractional grid divisions.
        for index in range(42):
            date = start.addDays(index)
            if self._day_rect(date).contains(point):
                return date
        return QDate()

    def sizeHint(self):
        """Return the preferred size of a grid with 32 px cells."""
        return QSize((7 + bool(self._vertical_header)) * _CELL,
                     (6 + bool(self._horizontal_header)) * _CELL + (_NAV if self._navigation else 0))

    def minimumSizeHint(self):
        """Keep the displayed month at its preferred cell size."""
        return _virtual(self, "sizeHint")()

    def resizeEvent(self, event):
        """Reposition the navigation bar above the grid."""
        self._layout_navigation()

    def changeEvent(self, event):
        """Refresh localized labels and direction-dependent geometry."""
        super().changeEvent(event)
        if event.type() in (QEvent.LocaleChange, QEvent.LayoutDirectionChange):
            self._sync_navigation()
            self._request_update()

    def _draw_cell(self, painter, rect, text, format, *, header=False, date=None):
        option = QStyleOption()
        option.initFrom(self)
        option.rect, option.text, option.text_format = rect, text, format
        option.header, option.cell_font = header, type(self).font(self)
        option.disabled = not type(self).isEnabled(self) or (date is not None and not self._selectable(date))
        option.other_month = date is not None and date.month() != type(self).monthShown(self)
        option.selected = (date is not None and not option.disabled and date == self._selected
                           and self._selection_mode == self.SingleSelection)
        option.today = date is not None and date == self._paint_today
        option.grid = self._grid
        _virtual(type(self).style(self), "drawPrimitive")(CALENDAR_CELL, option, painter, self)

    def paintCell(self, painter, rect, date):
        """Paint a day cell using weekday formatting and date-specific overrides."""
        format = type(self).weekdayTextFormat(self, date.dayOfWeek())
        special = self._date_formats.get(date)
        if special is not None:
            format.merge(special)
        self._draw_cell(painter, rect, str(date.day()), format, date=date)

    def updateCell(self, date):
        """Schedule a repaint of the given date if it is on screen."""
        self._request_update(self._day_rect(QDate(date)))

    def updateCells(self):
        """Schedule a repaint of the entire date grid."""
        self._request_update(self._grid_rect())

    def paintEvent(self, event):
        """Draw weekday names, ISO week numbers and all visible days."""
        option = QStyleOption()
        option.initFrom(self)
        option.navigation = QRect(0, 0, type(self).width(self), _NAV) if self._navigation else QRect()
        self._paint_today = QDate.currentDate()
        first = self._first_visible()
        horizontal, vertical = bool(self._horizontal_header), bool(self._vertical_header)
        with QPainter(self) as painter:
            _virtual(type(self).style(self), "drawPrimitive")(CALENDAR_PANEL, option, painter, self)
            if horizontal:
                locale = type(self).locale(self)
                form = {self.SingleLetterDayNames: QLocale.NarrowFormat, self.ShortDayNames: QLocale.ShortFormat,
                        self.LongDayNames: QLocale.LongFormat}[self._horizontal_header]
                for column in range(7):
                    name = locale.dayName((type(self).firstDayOfWeek(self) + column - 1) % 7 + 1, form)
                    self._draw_cell(painter, self._cell_rect(column + vertical, 0), name, self._header_format, header=True)
            for row in range(6):
                start = first.addDays(row * 7)
                if vertical:
                    monday = start.addDays((Qt.Monday - start.dayOfWeek()) % 7)
                    week, _ = monday.weekNumber()
                    self._draw_cell(painter, self._cell_rect(0, row + horizontal), str(week),
                                    self._header_format, header=True)
                for column in range(7):
                    rect = self._cell_rect(column + vertical, row + horizontal)
                    if rect.intersects(event.rect()):
                        type(self).paintCell(self, painter, rect, start.addDays(column))

    def _selectable(self, date):
        return date.isValid() and self._min_date <= date <= self._max_date

    def mousePressEvent(self, event):
        """Begin a date click within the selectable range."""
        date = self._date_at(event.pos())
        if event.button() == Qt.LeftButton and self._selectable(date):
            self._pressed_date = date
            event.accept()
        else:
            event.ignore()

    def mouseReleaseEvent(self, event):
        """Select and emit the clicked date when the click completes."""
        date = self._date_at(event.pos())
        pressed, self._pressed_date = self._pressed_date, QDate()
        if event.button() == Qt.LeftButton and self._selectable(date) and date == pressed:
            if self._selection_mode == self.SingleSelection:
                self._select(date)
            _signal(self, "clicked").emit(QDate(date))
            event.accept()
        else:
            event.ignore()

    def mouseDoubleClickEvent(self, event):
        """Activate a date on a double click."""
        date = self._date_at(event.pos())
        if event.button() == Qt.LeftButton and self._selectable(date):
            if self._selection_mode == self.SingleSelection:
                self._select(date)
            _signal(self, "activated").emit(QDate(date))
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        """Move the selected day or activate it with Return."""
        if event.key() == Qt.Key_F2 and self._navigation:
            self._open_year_edit()
            event.accept()
            return
        key = event.key()
        if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            if self._selection_mode == self.SingleSelection:
                _signal(self, "activated").emit(type(self).selectedDate(self))
            event.accept()
            return
        rtl = type(self).layoutDirection(self) == Qt.RightToLeft
        offsets = {Qt.Key_Left: 1 if rtl else -1, Qt.Key_Right: -1 if rtl else 1,
                   Qt.Key_Up: -7, Qt.Key_Down: 7}
        date = self._selected if _first_of_month(self._selected) == self._page else self._bounded(self._page)
        if key in offsets:
            target = date.addDays(offsets[key])
        elif key in (Qt.Key_PageUp, Qt.Key_PageDown):
            target = date.addMonths(1 if key == Qt.Key_PageDown else -1)
        elif key in (Qt.Key_Home, Qt.Key_End):
            target = self._page.addDays(self._page.daysInMonth() - 1 if key == Qt.Key_End else 0)
        else:
            event.ignore()
            return
        if self._selection_mode == self.SingleSelection:
            self._select(self._bounded(target))
        else:
            self._show(target)
        event.accept()
