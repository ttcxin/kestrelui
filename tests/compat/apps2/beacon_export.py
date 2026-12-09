"""Animate a rescue beacon and print the finished scene to PDF."""

from pathlib import Path
from tempfile import TemporaryDirectory

from PyQt5.QtCore import QPointF, QPropertyAnimation, QRectF, Qt
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtPrintSupport import QPrinter
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QGraphicsObject, QGraphicsScene, QGraphicsView, QLabel, QPushButton, QVBoxLayout, QWidget,
)


class Beacon(QGraphicsObject):
    """Draw the beacon at its current animated scene position."""

    def boundingRect(self):
        return QRectF(-10, -10, 20, 20)

    def paint(self, painter, option, widget=None):
        painter.setBrush(QColor("#a21e50"))
        painter.drawEllipse(self.boundingRect())


class Window(QWidget):
    """Dispatch a beacon and render the same scene to a printer device."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Beacon dispatch")
        self.scene = QGraphicsScene(0, 0, 240, 100, self)
        self.view = QGraphicsView(self.scene)
        self.beacon = Beacon()
        self.scene.addItem(self.beacon)
        self.beacon.setPos(40, 50)
        self.scene.addSimpleText("East inlet").setPos(156, 12)
        self.animation = QPropertyAnimation(self.beacon, b"pos", self)
        self.animation.setDuration(70)
        self.animation.setStartValue(QPointF(40, 50))
        self.animation.setEndValue(QPointF(190, 50))
        self.status = QLabel("Stationary")
        self.go = QPushButton("Dispatch")
        self.go.clicked.connect(self.dispatch)
        self.animation.finished.connect(lambda: self.status.setText("Arrived"))
        layout = QVBoxLayout(self)
        for widget in (self.view, self.go, self.status):
            layout.addWidget(widget)

    def dispatch(self):
        self.status.setText("In transit")
        self.animation.start()

    def export(self, path):
        printer = QPrinter()
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(str(path))
        painter = QPainter(printer)
        assert painter.isActive()
        self.scene.render(painter)
        painter.end()


def exercise(window):
    """Finish the animation and inspect the resulting print file."""
    QTest.mouseClick(window.go, Qt.LeftButton)
    for _ in range(50):
        if window.status.text() == "Arrived":
            break
        QTest.qWait(10)
    assert window.beacon.pos() == QPointF(190, 50)
    assert window.status.text() == "Arrived"
    with TemporaryDirectory() as directory:
        target = Path(directory) / "beacon.pdf"
        window.export(target)
        assert target.read_bytes().startswith(b"%PDF-")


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
