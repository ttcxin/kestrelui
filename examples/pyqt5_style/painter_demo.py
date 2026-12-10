"""Draw freehand lines over a gradient illustration."""

import argparse

from kestrelui.QtCore import QPointF, QTimer, Qt
from kestrelui.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from kestrelui.QtWidgets import QApplication, QWidget


class SketchPad(QWidget):
    """Show a landscape path and record freehand mouse strokes."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sketch pad")
        self.resize(540, 340)
        self.strokes = []
        self.active_stroke = None

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            sky = QLinearGradient(0, 0, self.width(), self.height())
            sky.setColorAt(0, QColor("#172D54"))
            sky.setColorAt(1, QColor("#577CA0"))
            painter.fillRect(self.rect(), QBrush(sky))
            painter.setPen(QPen(QColor("#F4F1DE")))
            painter.drawText(20, 28, "Drag to draw. Right-click to clear.")

            painter.save()
            painter.scale(self.width() / 540, self.height() / 340)
            horizon = QPainterPath(QPointF(0, 235))
            horizon.cubicTo(90, 240, 165, 103, 241, 172)
            horizon.cubicTo(306, 233, 363, 98, 433, 166)
            horizon.cubicTo(482, 210, 511, 223, 540, 201)
            horizon.lineTo(540, 340)
            horizon.lineTo(0, 340)
            horizon.closeSubpath()

            hills = QLinearGradient(0, 130, 0, 340)
            hills.setColorAt(0, QColor("#A7C9C1"))
            hills.setColorAt(1, QColor("#25666E"))
            painter.fillPath(horizon, QBrush(hills))
            painter.restore()

            pen = QPen(QColor("#FFE1A8"))
            pen.setWidth(3)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            for stroke in self.strokes:
                painter.drawPath(stroke)
        finally:
            painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.active_stroke = QPainterPath(QPointF(event.pos()))
            self.strokes.append(self.active_stroke)
        elif event.button() == Qt.RightButton:
            self.strokes.clear()
            self.active_stroke = None
            self.update()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.active_stroke is not None:
            self.active_stroke.lineTo(QPointF(event.pos()))
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.active_stroke is not None:
            self.active_stroke.lineTo(QPointF(event.pos()))
            self.active_stroke = None
            self.update()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")

    app = QApplication([])
    window = SketchPad()
    window.show()
    timer = QTimer(window)
    remaining = options.frames

    def frame():
        nonlocal remaining
        window.repaint()
        remaining -= 1
        if remaining == 0:
            app.quit()

    if remaining:
        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
