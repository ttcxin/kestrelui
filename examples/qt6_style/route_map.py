"""Show a route and stations on a graphics scene."""

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QBrush, QColor, QPen
from PyQt6.QtWidgets import QApplication, QGraphicsScene, QGraphicsView

from _demo import show


if __name__ == "__main__":
    app = QApplication([])
    scene = QGraphicsScene(0, 0, 380, 170)
    scene.setBackgroundBrush(QBrush(QColor("#1e293b")))
    path = QPen(QColor("#e2c75f"), 6)
    scene.addLine(30, 130, 180, 60, path)
    scene.addLine(180, 60, 325, 110, path)
    for x, y, name in [(30, 130, "Port"), (180, 60, "Junction"), (325, 110, "Hill")]:
        scene.addEllipse(x - 7, y - 7, 14, 14, QPen(QColor("#ffffff")), QBrush(QColor("#e2c75f")))
        label = scene.addSimpleText(name)
        label.setBrush(QBrush(QColor("#ffffff")))
        label.setPos(x - 12, y + 12)
    raise SystemExit(show(app, QGraphicsView(scene), QTimer, "Coastal route"))
