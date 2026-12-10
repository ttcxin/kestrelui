"""Move a crosshair using fractional pointer coordinates."""

from PyQt6.QtCore import QPointF, QTimer, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget

from _demo import show


class MarkerCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.marker = QPointF(170, 115)
        self.setMouseTracking(True)

    def mouseMoveEvent(self, event):
        self.marker = event.position()
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), QColor("#162434"))
            painter.setPen(QColor("#ffffff"))
            painter.drawText(18, 30, "Move the pointer to place the marker")
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#21d4b3"), 3, Qt.PenStyle.SolidLine))
            painter.drawEllipse(self.marker, 25, 25)
            painter.drawLine(self.marker - QPointF(34, 0), self.marker + QPointF(34, 0))
            painter.drawLine(self.marker - QPointF(0, 34), self.marker + QPointF(0, 34))


if __name__ == "__main__":
    app = QApplication([])
    raise SystemExit(show(app, MarkerCanvas(), QTimer, "Marker canvas"))
