"""Reserve a shift using a marked calendar and section-oriented time editor."""

from PyQt5.QtCore import QDate, QDateTime, QTime, Qt
from PyQt5.QtGui import QColor, QTextCharFormat
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QCalendarWidget, QDateTimeEdit, QLabel, QPushButton, QVBoxLayout, QWidget,
)


class Window(QWidget):
    """Display a scheduled day and allow independent time adjustment."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Shift reservation")
        self.calendar = QCalendarWidget()
        self.day = QDate(2028, 6, 12)
        self.calendar.setSelectedDate(self.day)
        self.calendar.setDateRange(self.day, self.day.addDays(14))
        self.calendar.setGridVisible(True)
        deadline = QTextCharFormat()
        deadline.setForeground(QColor("darkmagenta"))
        self.calendar.setDateTextFormat(self.day, deadline)
        self.start = QDateTimeEdit(QDateTime(self.day, QTime(8, 15)))
        self.start.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.start.setCalendarPopup(True)
        self.calendar.selectionChanged.connect(self.update_date)
        self.reserve = QPushButton("Reserve")
        self.summary = QLabel("No reservation")
        self.reserve.clicked.connect(self.confirm)
        self.duration = QDateTimeEdit(QDateTime(self.day, QTime(12, 0)))
        self.duration.setDisplayFormat("HH:mm")
        self.duration.setReadOnly(True)
        self.start.dateTimeChanged.connect(self.update_end)
        self.update_end(self.start.dateTime())
        layout = QVBoxLayout(self)
        for widget in (self.calendar, self.start, QLabel("Shift end"), self.duration,
                       self.reserve, self.summary):
            layout.addWidget(widget)

    def update_date(self):
        self.start.setDate(self.calendar.selectedDate())

    def update_end(self, start):
        self.duration.setDateTime(start.addSecs(4 * 3600))

    def confirm(self):
        self.summary.setText(self.start.dateTime().toString("yyyy-MM-dd HH:mm"))


def exercise(window):
    """Step the hour section after changing the calendar date."""
    assert window.calendar.dateTextFormat(window.day).foreground().color() == QColor("darkmagenta")
    window.calendar.setSelectedDate(window.day.addDays(1))
    window.start.setFocus()
    window.start.setCurrentSection(QDateTimeEdit.HourSection)
    assert window.start.currentSection() == QDateTimeEdit.HourSection
    QTest.keyClick(window.start, Qt.Key_Up)
    QTest.mouseClick(window.reserve, Qt.LeftButton)
    assert window.summary.text() == "2028-06-13 09:15"
    assert window.duration.time() == QTime(13, 15)
    assert window.calendar.selectedDate() == QDate(2028, 6, 13)
    assert window.calendar.maximumDate() == window.day.addDays(14)


def main():
    """Launch the tool and optionally run its headless interaction script."""
    import argparse
    import sys

    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options, qt_options = parser.parse_known_args()
    app = QApplication([sys.argv[0], *qt_options])
    window = Window()
    window.resize(520, 360)
    window.show()
    if options.frames:
        QTest.qWait(10)
        exercise(window)
        remaining = options.frames
        clock = QTimer(window)

        def finish_frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                clock.stop()
                window.close()
                app.quit()

        clock.timeout.connect(finish_frame)
        clock.start(1)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
