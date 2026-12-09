"""Capture freehand paths with a small set of drawing tools."""

import argparse
import sys

from PyQt5.QtCore import QPoint, QTimer, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)


class DrawingSurface(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(340, 220)
        self.paths = []
        self.current_path = None
        self.ink = QColor("#306b92")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#f6f7ef"))
        painter.setRenderHint(QPainter.Antialiasing)
        for path, ink in self.paths:
            pen = QPen(ink, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.drawPath(path)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.current_path = QPainterPath()
            self.current_path.moveTo(event.localPos())
            self.paths.append((self.current_path, self.ink))
            self.update()

    def mouseMoveEvent(self, event):
        if self.current_path is not None and event.buttons() & Qt.LeftButton:
            self.current_path.lineTo(event.localPos())
            self.update()

    def mouseReleaseEvent(self, event):
        if self.current_path is not None and event.button() == Qt.LeftButton:
            self.current_path.lineTo(event.localPos())
            self.current_path = None
            self.update()

    def clear(self):
        self.paths.clear()
        self.update()


class Sketch(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Path sketch")
        self.resize(500, 340)
        box = QVBoxLayout(self)
        tools = QHBoxLayout()
        box.addLayout(tools)
        tools.addWidget(QLabel("Ink"))
        self.palette = QComboBox()
        for name, color in (("Ocean", "#306b92"), ("Brick", "#b34947"), ("Fern", "#488458")):
            self.palette.addItem(name, color)
        tools.addWidget(self.palette)
        tools.addStretch()
        self.clear_button = QPushButton("&Clear sheet")
        tools.addWidget(self.clear_button)
        self.surface = DrawingSurface()
        box.addWidget(self.surface, 1)
        self.palette.currentIndexChanged.connect(self.set_color)
        self.clear_button.clicked.connect(self.surface.clear)

    def set_color(self, index):
        self.surface.ink = QColor(self.palette.itemData(index))


def build_window():
    return Sketch()


def exercise(window):
    window.palette.setCurrentIndex(1)
    surface = window.surface
    QTest.mousePress(surface, Qt.LeftButton, pos=QPoint(14, 14))
    QTest.mouseMove(surface, QPoint(68, 38))
    QTest.mouseRelease(surface, Qt.LeftButton, pos=QPoint(84, 64))
    path, color = surface.paths[0]
    assert color.name() == "#b34947"
    assert path.currentPosition().toPoint() == QPoint(84, 64)
    assert not surface.grab().isNull()
    QTest.mouseClick(window.clear_button, Qt.LeftButton)
    assert not surface.paths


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
