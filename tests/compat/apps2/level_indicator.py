"""Drive a custom QObject property and retire a temporary indicator."""

from PyQt5.QtCore import QObject, QPropertyAnimation, Qt, pyqtProperty, pyqtSignal
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget


class Meter(QObject):
    """Provide an animatable integer field with a change notification."""

    levelChanged = pyqtSignal(int)

    def __init__(self, parent):
        super().__init__(parent)
        self._level = 0

    @pyqtProperty(int, notify=levelChanged)
    def level(self):
        return self._level

    @level.setter
    def level(self, value):
        if value != self._level:
            self._level = value
            self.levelChanged.emit(value)


class Window(QWidget):
    """Update the display from notifications and clean up a transient object."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Level indicator")
        self.meter = Meter(self)
        self.notice = QObject(self)
        self.status = QLabel("Trip pending")
        self.notice.destroyed.connect(self.retired)
        self.progress = QProgressBar()
        self.meter.levelChanged.connect(self.progress.setValue)
        self.meter.level = 10
        self.advance = QPushButton("Finish trip")
        self.animation = QPropertyAnimation(self.meter, b"level", self)
        self.animation.setStartValue(10)
        self.animation.setEndValue(95)
        self.animation.setDuration(80)
        self.advance.clicked.connect(self.animation.start)
        self.animation.finished.connect(self.notice.deleteLater)
        layout = QVBoxLayout(self)
        for widget in (self.progress, self.advance, self.status):
            layout.addWidget(widget)

    def retired(self):
        self.status.setText("Trip recorded")


def exercise(window):
    """Check animation notification, deferred destruction, and ownership."""
    assert window.progress.value() == 10
    QTest.mouseClick(window.advance, Qt.LeftButton)
    for _ in range(50):
        if window.status.text() == "Trip recorded":
            break
        QTest.qWait(10)
    assert window.meter.property("level") == 95
    assert window.progress.value() == 95
    assert window.status.text() == "Trip recorded"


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
