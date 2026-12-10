"""Check section editing, date-time limits, calendar popups and mapping."""

from datetime import date, datetime, time, timezone
from itertools import product

import pytest

from kestrelui.QtCore import QDate, QDateTime, QLocale, QTime, Qt
from kestrelui.QtGui import QStandardItemModel
from kestrelui.QtWidgets import QCalendarWidget, QDataWidgetMapper, QDateEdit, QDateTimeEdit, QTimeEdit
from kestrelui.test import QSignalSpy, QTest, offscreen


@pytest.mark.parametrize("year,expected", [(1900, 28), (1996, 29), (2000, 29), (2024, 29), (2100, 28)])
@pytest.mark.parametrize("reverse", [False, True])
def test_month_step_clamps_day_and_recovers_preferred_day(year, expected, reverse):
    with offscreen() as app:
        widget = QDateEdit(date(year, 3 if reverse else 1, 31))
        widget.setDisplayFormat("yyyy-MM-dd")
        widget.show()
        app.processEvents()
        widget.setCurrentSection(widget.MonthSection)
        key = Qt.Key_Down if reverse else Qt.Key_Up
        QTest.keyClick(widget, key)
        assert widget.date() == QDate(year, 2, expected)
        assert widget.sectionText(widget.MonthSection) == "02"
        QTest.keyClick(widget, key)
        assert widget.date() == QDate(year, 1 if reverse else 3, 31)


@pytest.mark.parametrize("tracking", [False, True])
@pytest.mark.parametrize("pattern,text", [("yyyy-MM-dd", "20250315"), ("MM/dd/yyyy", "03152025"),
                                           ("dd.MM.yyyy", "15032025"), ("yyMMdd", "250315")])
def test_digit_entry_and_tracking(tracking, pattern, text):
    with offscreen() as app:
        widget = QDateEdit(date(2024, 1, 31))
        widget.setDisplayFormat(pattern)
        widget.setKeyboardTracking(tracking)
        widget.show()
        app.processEvents()
        spy = QSignalSpy(widget.dateChanged)
        QTest.keyClicks(widget, text)
        if tracking:
            assert widget.date() == QDate(2025, 3, 15)
        else:
            assert widget.date() == QDate(2024, 1, 31) and spy == []
            QTest.keyClick(widget, Qt.Key_Return)
        assert widget.date() == QDate(2025, 3, 15)
        assert spy[-1] == [QDate(2025, 3, 15)]
        assert widget.currentSectionIndex() == 0


@pytest.mark.parametrize("locale", ["C", "en_US", "en_GB", "de_DE", "fr_FR", "ja_JP", "ar_EG"])
@pytest.mark.parametrize("type,source,api", [
    (QDateEdit, QDate(2025, 3, 15), "dateFormat"),
    (QTimeEdit, QTime(20, 14), "timeFormat"),
    (QDateTimeEdit, QDateTime(QDate(2025, 3, 15), QTime(20, 14)), "dateTimeFormat"),
])
def test_short_patterns_follow_widget_locale(locale, type, source, api):
    with offscreen():
        widget = type(source)
        local = QLocale(locale)
        widget.setLocale(local)
        assert widget.displayFormat() == getattr(local, api)(QLocale.ShortFormat)
        assert widget.text() == local.toString(source, QLocale.ShortFormat)
        widget.setDisplayFormat("yyyy-MM-dd HH:mm")
        widget.setLocale(QLocale("ru_RU"))
        assert widget.displayFormat() == "yyyy-MM-dd HH:mm"


@pytest.mark.parametrize("text,expected", [
    ("000000000", QTime(0, 0)), ("235959999", QTime(23, 59, 59, 999)),
    ("101731056", QTime(10, 17, 31, 56)),
])
def test_time_sections_and_millisecond_input(text, expected):
    with offscreen() as app:
        widget = QTimeEdit(time(6, 45, 1))
        widget.setDisplayFormat("HH:mm:ss.zzz")
        widget.show()
        app.processEvents()
        assert widget.sectionCount() == 4
        QTest.keyClicks(widget, text)
        assert widget.time() == expected
        assert widget.sectionText(widget.MSecSection) == f"{expected.msec():03}"
        assert widget.displayedSections() == (widget.HourSection | widget.MinuteSection |
                                               widget.SecondSection | widget.MSecSection)


@pytest.mark.parametrize("rtl", [False, True])
def test_navigation_and_selected_section(rtl):
    with offscreen() as app:
        widget = QDateTimeEdit(datetime(2025, 3, 15, 20, 21, 2))
        widget.setDisplayFormat("yyyy-MM-dd 'at' HH:mm")
        widget.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        widget.show()
        app.processEvents()
        widget.setSelectedSection(widget.MonthSection)
        forward, backward = (Qt.Key_Left, Qt.Key_Right) if rtl else (Qt.Key_Right, Qt.Key_Left)
        QTest.keyClick(widget, forward)
        assert widget.currentSection() == widget.DaySection
        assert widget.lineEdit().selectedText() == "15"
        QTest.keyClick(widget, backward)
        assert widget.currentSection() == widget.MonthSection
        assert widget.lineEdit().selectedText() == "03"
        assert widget.sectionAt(4) == widget.MinuteSection
        assert widget.sectionAt(5) == widget.NoSection


@pytest.mark.parametrize("kind,bound", list(product(("date", "time", "datetime"), ("minimum", "maximum"))))
def test_all_range_types_clamp(kind, bound):
    with offscreen():
        widget = QDateTimeEdit(datetime(2024, 1, 12, 9, 30))
        minimum = datetime(2024, 2, 1, 11, 0)
        maximum = datetime(2024, 2, 28, 18, 0)
        if kind == "date":
            widget.setDateRange(minimum.date(), maximum.date())
            widget.setDate(date(2023, 1, 1) if bound == "minimum" else date(2025, 1, 1))
            assert widget.date() == QDate((minimum if bound == "minimum" else maximum).date())
        elif kind == "time":
            widget = QTimeEdit(time(4, 30))
            widget.setTimeRange(minimum.time(), maximum.time())
            widget.setTime(time(0, 10) if bound == "minimum" else time(23, 0))
            assert widget.time() == QTime((minimum if bound == "minimum" else maximum).time())
        else:
            widget.setDateTimeRange(minimum, maximum)
            widget.setDateTime(datetime(2023, 1, 1) if bound == "minimum" else datetime(2025, 1, 1))
            assert widget.dateTime() == QDateTime(minimum if bound == "minimum" else maximum)


def test_date_time_changes_and_utc():
    with offscreen():
        widget = QDateTimeEdit(datetime(2025, 3, 15, 20, 21, tzinfo=timezone.utc))
        assert widget.timeSpec() == Qt.UTC
        dates = QSignalSpy(widget.dateChanged)
        times = QSignalSpy(widget.timeChanged)
        timestamps = QSignalSpy(widget.dateTimeChanged)
        widget.setDate(date(2025, 4, 1))
        widget.setTime(time(1, 59))
        widget.setTime(time(1, 59))
        assert dates == [[QDate(2025, 4, 1)]]
        assert times == [[QTime(1, 59)]]
        assert len(timestamps) == 2 and timestamps[-1][0].timeSpec() == Qt.UTC
        instant = widget.dateTime().toMSecsSinceEpoch()
        widget.setTimeSpec(Qt.LocalTime)
        assert widget.timeSpec() == Qt.LocalTime
        assert widget.dateTime().toMSecsSinceEpoch() == instant


@pytest.mark.parametrize("type", [QDateEdit, QDateTimeEdit])
@pytest.mark.parametrize("open_style", ["button", "keyboard", "alt"])
def test_calendar_popup_selects_date(type, open_style):
    with offscreen() as app:
        box = type(date(2025, 3, 15))
        box.setDisplayFormat("yyyy-MM-dd")
        box.setCalendarPopup(True)
        box.setDateRange(date(2025, 3, 10), date(2025, 3, 26))
        box.resize(200, 32)
        box.show()
        app.processEvents()
        if open_style == "keyboard":
            QTest.keyClick(box, Qt.Key_F4)
        elif open_style == "alt":
            QTest.keyClick(box, Qt.Key_Down, Qt.AltModifier)
        else:
            QTest.mouseClick(box, Qt.LeftButton, pos=box._calendar_button.geometry().center())
        popup = app.activePopupWidget()
        assert popup is not None
        calendar = popup.findChild(QCalendarWidget)
        assert calendar is box.calendarWidget()
        assert calendar.minimumDate() == QDate(2025, 3, 10)
        assert calendar.maximumDate() == QDate(2025, 3, 26)
        clicked = QDate(2025, 3, 22)
        QTest.mouseClick(calendar, Qt.LeftButton, pos=calendar._day_rect(clicked).center())
        assert box.date() == clicked and app.activePopupWidget() is None


def test_popup_inactive_for_time_or_readonly_and_escape_cancels():
    with offscreen() as app:
        clock = QTimeEdit(time(19, 30))
        clock.setCalendarPopup(True)
        assert clock.calendarWidget() is None
        box = QDateEdit(date(2025, 3, 15))
        box.setCalendarPopup(True)
        box.setReadOnly(True)
        box.show()
        app.processEvents()
        QTest.keyClick(box, Qt.Key_F4)
        assert app.activePopupWidget() is None and not box._calendar_button.isEnabled()
        box.setReadOnly(False)
        QTest.keyClick(box, Qt.Key_F4)
        QTest.keyClick(box.calendarWidget(), Qt.Key_Right)
        QTest.keyClick(box.calendarWidget(), Qt.Key_Escape)
        assert app.activePopupWidget() is None and box.date() == QDate(2025, 3, 15)


def test_mapper_uses_date_property_and_navigates():
    with offscreen() as app:
        model = QStandardItemModel(2, 1)
        first, other = model.index(0, 0), model.index(1, 0)
        model.setData(first, QDate(2024, 1, 31))
        model.setData(other, date(2025, 3, 22))
        box = QDateEdit()
        box.setDisplayFormat("yyyy-MM-dd")
        mapper = QDataWidgetMapper()
        mapper.setModel(model)
        mapper.addMapping(box, 0)
        assert mapper.mappedPropertyName(box) == b"date"
        mapper.toFirst()
        assert box.date() == QDate(2024, 1, 31)
        box.show()
        app.processEvents()
        box.setCurrentSection(box.MonthSection)
        QTest.keyClick(box, Qt.Key_Up)
        mapper.toNext()
        assert first.data(Qt.EditRole) == QDate(2024, 2, 29)
        assert box.date() == QDate(2025, 3, 22)
