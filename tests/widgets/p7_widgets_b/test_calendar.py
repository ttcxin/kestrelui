"""Calendar page, date selection, formatting and ISO week behavior."""

from datetime import date
from itertools import product

import pytest

from kestrelui.QtCore import QDate, QLocale, Qt
from kestrelui.QtGui import QColor, QTextCharFormat
from kestrelui.QtWidgets import QCalendarWidget
from kestrelui.gui.palette import kestrelDarkPalette, kestrelLightPalette
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QSignalSpy, QTest, offscreen


@pytest.mark.parametrize("day,rtl", list(product(range(1, 8), (False, True))))
def test_every_first_weekday_and_hit_testing(day, rtl):
    with offscreen() as app:
        calendar = QCalendarWidget()
        calendar.setFirstDayOfWeek(day)
        calendar.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        calendar.setSelectedDate(date(2021, 1, 8))
        calendar.resize(calendar.sizeHint())
        calendar.show()
        app.processEvents()
        assert calendar.firstDayOfWeek() == day
        first = calendar._first_visible()
        assert first.dayOfWeek() == day
        assert first <= QDate(2021, 1, 1) <= first.addDays(6)
        spy = QSignalSpy(calendar.clicked)
        target = QDate(2021, 1, 21)
        point = calendar._day_rect(target).center()
        QTest.mouseClick(calendar, Qt.LeftButton, pos=point)
        assert calendar.selectedDate() == target and spy == [[target]]


@pytest.mark.parametrize("locale,day", [
    ("C", Qt.Monday), ("de_DE", Qt.Monday), ("en_GB", Qt.Monday),
    ("en_US", Qt.Sunday), ("ja_JP", Qt.Sunday), ("ar_EG", Qt.Saturday),
])
def test_locale_week_start_and_nav_label(locale, day):
    with offscreen():
        calendar = QCalendarWidget()
        calendar.setLocale(QLocale(locale))
        calendar.setSelectedDate(QDate(2025, 3, 15))
        assert calendar.firstDayOfWeek() == day
        assert calendar._month.text() == QLocale(locale).standaloneMonthName(3)
        calendar.setFirstDayOfWeek(Qt.Thursday)
        calendar.setLocale(QLocale("C"))
        assert calendar.firstDayOfWeek() == Qt.Thursday


@pytest.mark.parametrize("key,expected", [
    (Qt.Key_Left, QDate(2021, 1, 13)), (Qt.Key_Right, QDate(2021, 1, 15)),
    (Qt.Key_Up, QDate(2021, 1, 7)), (Qt.Key_Down, QDate(2021, 1, 21)),
    (Qt.Key_PageUp, QDate(2020, 12, 14)), (Qt.Key_PageDown, QDate(2021, 2, 14)),
    (Qt.Key_Home, QDate(2021, 1, 1)), (Qt.Key_End, QDate(2021, 1, 31)),
])
def test_calendar_keyboard_page_and_selection(key, expected):
    with offscreen() as app:
        calendar = QCalendarWidget()
        calendar.setSelectedDate(date(2021, 1, 14))
        calendar.show()
        app.processEvents()
        selection = QSignalSpy(calendar.selectionChanged)
        pages = QSignalSpy(calendar.currentPageChanged)
        QTest.keyClick(calendar, key)
        assert calendar.selectedDate() == expected
        assert selection == [[]]
        assert pages == ([[expected.year(), expected.month()]] if expected.month() != 1 else [])
        activation = QSignalSpy(calendar.activated)
        QTest.keyClick(calendar, Qt.Key_Return)
        assert activation == [[expected]]


@pytest.mark.parametrize("first,expected", [(Qt.Monday, "53"), (Qt.Sunday, "53"), (Qt.Saturday, "53")])
def test_visible_week_number_for_january_2021(first, expected):
    class Weeks(QCalendarWidget):
        def _draw_cell(self, painter, rect, text, format, **kwargs):
            if kwargs.get("header") and text.isdigit():
                self.weeks.append(text)
            super()._draw_cell(painter, rect, text, format, **kwargs)

    with offscreen() as app:
        calendar = Weeks()
        calendar.weeks = []
        calendar.setFirstDayOfWeek(first)
        calendar.setSelectedDate(QDate(2021, 1, 1))
        calendar.show()
        app.processEvents()
        calendar.weeks.clear()
        calendar.grab()
        assert calendar.weeks[:3] == [expected, "1", "2"]
        calendar.setVerticalHeaderFormat(calendar.NoVerticalHeader)
        calendar.weeks.clear()
        calendar.grab()
        assert calendar.weeks == []


@pytest.mark.parametrize("header,weeks,nav", list(product(range(4), range(2), (False, True))))
def test_calendar_geometry_switches(header, weeks, nav):
    with offscreen() as app:
        calendar = QCalendarWidget()
        calendar.setHorizontalHeaderFormat(header)
        calendar.setVerticalHeaderFormat(weeks)
        calendar.setNavigationBarVisible(nav)
        calendar.resize(calendar.sizeHint())
        calendar.show()
        app.processEvents()
        assert calendar.minimumSizeHint() == calendar.sizeHint()
        assert calendar.width() == (7 + bool(weeks)) * 32
        assert calendar.height() == (6 + bool(header)) * 32 + (36 if nav else 0)
        selected = calendar._day_rect(calendar.selectedDate())
        assert selected.size().width() == selected.size().height() == 32
        assert calendar._previous.isVisible() == nav


def test_calendar_range_and_disabled_click():
    with offscreen() as app:
        calendar = QCalendarWidget()
        calendar.setDateRange(date(2021, 1, 12), date(2021, 1, 18))
        calendar.setSelectedDate(date(2020, 2, 22))
        assert calendar.selectedDate() == QDate(2021, 1, 12)
        calendar.showNextYear()
        assert (calendar.yearShown(), calendar.monthShown()) == (2021, 1)
        assert not calendar._next.isEnabled() and not calendar._previous.isEnabled()
        calendar.show()
        app.processEvents()
        clicked = QSignalSpy(calendar.clicked)
        QTest.mouseClick(calendar, Qt.LeftButton, pos=calendar._day_rect(QDate(2021, 1, 19)).center())
        assert clicked == []
        calendar.setSelectionMode(calendar.NoSelection)
        enabled_day = QDate(2021, 1, 15)
        QTest.mouseClick(calendar, Qt.LeftButton, pos=calendar._day_rect(enabled_day).center())
        assert clicked == [[enabled_day]]
        assert calendar.selectedDate() == QDate(2021, 1, 12)


@pytest.mark.parametrize("dpr,dark", list(product((1, 2), (False, True))))
def test_calendar_palette_and_custom_date_format(dpr, dark):
    with offscreen(dpr) as app:
        app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
        calendar = QCalendarWidget()
        selected = QDate.currentDate()
        custom = selected.addDays(1 if selected.day() < selected.daysInMonth() else -1)
        calendar.setSelectedDate(selected)
        format = QTextCharFormat()
        format.setBackground(QColor("red"))
        calendar.setDateTextFormat(custom, format)
        calendar.setWeekdayTextFormat(Qt.Friday, format)
        calendar.setHeaderTextFormat(format)
        assert calendar.dateTextFormat(custom).background().color() == QColor("red")
        assert calendar.weekdayTextFormat(Qt.Friday).background().color() == QColor("red")
        assert calendar.headerTextFormat().background().color() == QColor("red")
        calendar.resize(calendar.sizeHint())
        calendar.show()
        app.processEvents()
        capture = calendar.grab().toImage()
        custom_rect = calendar._day_rect(custom)
        selected_rect = calendar._day_rect(selected)
        assert capture.pixelColor((custom_rect.x() + 5) * dpr, (custom_rect.y() + 5) * dpr) == QColor("red")
        assert capture.pixelColor((selected_rect.x() + 8) * dpr, (selected_rect.y() + 8) * dpr) == tokenColor("accent", dark)
        calendar.setDateTextFormat(QDate(), QTextCharFormat())
        assert calendar.dateTextFormat() == {}


def test_month_and_year_menu_and_arrow_controls():
    with offscreen() as app:
        calendar = QCalendarWidget()
        calendar.setSelectedDate(date(2025, 3, 15))
        calendar.show()
        app.processEvents()
        QTest.mouseClick(calendar._next, Qt.LeftButton)
        assert calendar.monthShown() == 4
        QTest.mouseClick(calendar._month, Qt.LeftButton)
        assert app.activePopupWidget() is calendar._month_menu
        action = calendar._month_menu.actions()[0]
        assert action.text() == calendar.locale().standaloneMonthName(1)
        QTest.mouseClick(calendar._month_menu, Qt.LeftButton,
                         pos=calendar._month_menu.actionGeometry(action).center())
        assert calendar.monthShown() == 1
        QTest.mouseClick(calendar._year, Qt.LeftButton)
        assert app.activePopupWidget() is calendar._year_menu
        action = next(action for action in calendar._year_menu.actions() if action.text() == "2027")
        QTest.mouseClick(calendar._year_menu, Qt.LeftButton,
                         pos=calendar._year_menu.actionGeometry(action).center())
        assert calendar.yearShown() == 2027
        assert calendar.selectedDate() == QDate(2025, 3, 15)
