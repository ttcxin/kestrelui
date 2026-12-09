"""Display a local shift clock and measure elapsed time."""

import argparse
import sys

from PyQt5.QtCore import QElapsedTimer, QTime, QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QLCDNumber, QPushButton, QVBoxLayout, QWidget,
)


class ShiftClock(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Shift clock")
        self.resize(420, 280)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Local time"))
        self.clock = QLCDNumber(8)
        self.clock.setSegmentStyle(QLCDNumber.Flat)
        layout.addWidget(self.clock)
        self.reading = QLabel("00:00.0")
        layout.addWidget(self.reading)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.toggle = QPushButton("&Start")
        self.reset = QPushButton("&Reset")
        self.toggle.clicked.connect(self.toggle_shift)
        self.reset.clicked.connect(self.reset_shift)
        controls.addWidget(self.toggle)
        controls.addWidget(self.reset)
        self.elapsed = QElapsedTimer()
        self.total = 0
        self.running = False
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def toggle_shift(self):
        if self.running:
            self.total += self.elapsed.elapsed()
            self.toggle.setText("&Resume")
        else:
            self.elapsed.start()
            self.toggle.setText("&Pause")
        self.running = not self.running
        self.refresh()

    def reset_shift(self):
        self.running = False
        self.total = 0
        self.toggle.setText("&Start")
        self.refresh()

    def refresh(self):
        self.clock.display(QTime.currentTime().toString("HH:mm:ss"))
        current = self.total + (self.elapsed.elapsed() if self.running else 0)
        seconds, tenths = divmod(current // 100, 10)
        minutes, seconds = divmod(seconds, 60)
        self.reading.setText(f"{minutes:02}:{seconds:02}.{tenths}")


def build_window():
    return ShiftClock()


def exercise(window):
    QTest.mouseClick(window.toggle, Qt.LeftButton)
    for _ in range(50):
        if window.reading.text() != "00:00.0":
            break
        QTest.qWait(10)
    assert window.reading.text() != "00:00.0"
    QTest.mouseClick(window.toggle, Qt.LeftButton)
    paused = window.reading.text()
    QTest.qWait(60)
    assert window.reading.text() == paused
    QTest.mouseClick(window.reset, Qt.LeftButton)
    assert window.reading.text() == "00:00.0"


def main():
    """Launch the application or run its scripted smoke test."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    app = QApplication(sys.argv[:1])
    window = build_window()
    window.show()
    if options.frames:
        QTest.qWait(1)
        exercise(window)
        remaining = options.frames
        timer = QTimer(window)

        def frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                timer.stop()
                window.close()
                app.quit()

        timer.timeout.connect(frame)
        timer.start(1)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
