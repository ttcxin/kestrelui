"""Tile independent dial readouts in a monitor wall."""

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QDial, QLabel, QLCDNumber, QMdiArea, QPushButton, QVBoxLayout, QWidget,
)


class Monitor(QWidget):
    """Bind a numbered dial to an LCD in a subwindow."""

    def __init__(self, name, value):
        super().__init__()
        self.setWindowTitle(name)
        self.dial = QDial()
        self.dial.setRange(0, 99)
        self.dial.setNotchesVisible(True)
        self.lcd = QLCDNumber(2)
        layout = QVBoxLayout(self)
        for widget in (QLabel(name), self.dial, self.lcd):
            layout.addWidget(widget)
        self.dial.valueChanged.connect(self.lcd.display)
        self.dial.setValue(value)


class Window(QWidget):
    """Tile the workspace and report which monitor has input focus."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Monitor wall")
        self.mdi = QMdiArea()
        self.tile = QPushButton("Tile monitors")
        self.tile.clicked.connect(self.mdi.tileSubWindows)
        self.status = QLabel("No active monitor")
        self.monitors = [Monitor("Intake", 24), Monitor("Outflow", 71)]
        self.subwindows = []
        self.mdi.subWindowActivated.connect(self.show_active)
        for monitor in self.monitors:
            subwindow = self.mdi.addSubWindow(monitor)
            self.subwindows.append(subwindow)
            subwindow.show()
        layout = QVBoxLayout(self)
        for widget in (self.mdi, self.tile, self.status):
            layout.addWidget(widget)

    def show_active(self, subwindow):
        self.status.setText(subwindow.widget().windowTitle() if subwindow else "No active monitor")


def exercise(window):
    """Tile both windows, focus one dial, and change its LCD reading."""
    QTest.mouseClick(window.tile, Qt.LeftButton)
    first, second = window.subwindows
    assert not first.geometry().intersects(second.geometry())
    window.mdi.setActiveSubWindow(first)
    dial = window.monitors[0].dial
    dial.setFocus()
    QTest.keyClick(dial, Qt.Key_Up)
    assert window.monitors[0].lcd.intValue() == 25
    assert window.monitors[1].lcd.intValue() == 71
    assert window.status.text() == "Intake"
    assert window.mdi.activeSubWindow() is first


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
