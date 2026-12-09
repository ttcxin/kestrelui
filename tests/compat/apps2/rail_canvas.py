"""Place rail markers on a snapped canvas and detect overlapping work zones."""

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QImage
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QGraphicsItem, QGraphicsScene, QGraphicsView, QLabel, QVBoxLayout, QWidget


class Marker(QGraphicsItem):
    """Render and hit-test a diamond whose origin snaps to a 20-unit grid."""

    def __init__(self, color):
        super().__init__()
        self.color = QColor(color)
        for flag in (self.ItemIsMovable, self.ItemIsSelectable, self.ItemSendsGeometryChanges):
            self.setFlag(flag)

    def boundingRect(self):
        return QRectF(-12, -12, 24, 24)

    def shape(self):
        outline = QPainterPath(QPointF(0, -11))
        for point in (QPointF(11, 0), QPointF(0, 11), QPointF(-11, 0)):
            outline.lineTo(point)
        outline.closeSubpath()
        return outline

    def paint(self, painter, option, widget=None):
        painter.fillPath(self.shape(), QColor("#de7928") if self.isSelected() else self.color)

    def itemChange(self, change, value):
        if change == self.ItemPositionChange:
            return QPointF(round(value.x() / 20) * 20, round(value.y() / 20) * 20)
        return super().itemChange(change, value)


class Window(QWidget):
    """Move or select markers and report a collision in the status label."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Rail marker layout")
        self.scene = QGraphicsScene(0, 0, 220, 130, self)
        self.view = QGraphicsView(self.scene)
        self.view.setDragMode(QGraphicsView.RubberBandDrag)
        self.status = QLabel("No marker selected")
        self.service = Marker("#315e8f")
        self.works = Marker("#27836d")
        for item, x in ((self.service, 40), (self.works, 100)):
            self.scene.addItem(item)
            item.setPos(x, 60)
        self.scene.selectionChanged.connect(self.summarize)
        layout = QVBoxLayout(self)
        layout.addWidget(self.view)
        layout.addWidget(self.status)

    def summarize(self):
        self.status.setText(f"{len(self.scene.selectedItems())} selected")


def exercise(window):
    """Select two markers with a rubber band and test snapped collisions."""
    view = window.view
    start = view.mapFromScene(QPointF(15, 35))
    stop = view.mapFromScene(QPointF(125, 85))
    QTest.mousePress(view.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(view.viewport(), stop, 10)
    QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=stop)
    assert window.status.text() == "2 selected"
    window.service.setPos(96, 63)
    assert window.service.pos() == QPointF(100, 60)
    assert window.works in window.scene.collidingItems(window.service)
    image = QImage(220, 130, QImage.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    window.scene.render(painter)
    painter.end()
    assert image.pixelColor(100, 60) == QColor("#de7928")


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
