"""Draw a raster clock, navigate an image with touch, and flick a list of waypoints."""

from argparse import ArgumentParser
from datetime import datetime
from math import cos, pi, sin
from sys import argv

from kestrelui.QtCore import QEvent, QPointF, QRectF, QStringListModel, QTimer, Qt, delete
from kestrelui.QtGui import QImage, QPainter, QPainterPath, QPalette, QPen, QRasterWindow
from kestrelui.QtWidgets import QApplication, QHBoxLayout, QLabel, QListView, QScroller, QVBoxLayout, QWidget


class ClockWindow(QRasterWindow):
    """Draw an analog clock directly on a window paint device."""

    def __init__(self, palette):
        super().__init__()
        self.palette = palette
        self.time = datetime.now()
        self.setTitle("Raster Clock")
        self.resize(232, 232)

    def paintEvent(self, event):
        """Draw the clock face and three hands."""
        p = self.palette
        with QPainter(self) as painter:
            painter.fillRect(QRectF(0, 0, self.width(), self.height()), p.color(QPalette.Window))
            painter.setRenderHint(QPainter.Antialiasing)
            painter.translate(self.width() / 2, self.height() / 2)
            radius = min(self.width(), self.height()) * .41
            painter.setBrush(p.color(QPalette.Base))
            painter.setPen(QPen(p.color(QPalette.Mid), 1.5))
            painter.drawEllipse(QRectF(-radius, -radius, 2 * radius, 2 * radius))
            painter.setPen(QPen(p.color(QPalette.Text), 2.))
            for index in range(12):
                angle = index * pi / 6
                painter.drawLine(_radial(angle, radius * .8), _radial(angle, radius * .89))
            now = self.time
            for amount, period, length, weight, role in (
                (now.hour + now.minute / 60, 12, .44, 4., QPalette.Text),
                (now.minute + now.second / 60, 60, .65, 3., QPalette.Text),
                (now.second + now.microsecond / 1_000_000, 60, .77, 2., QPalette.Highlight),
            ):
                painter.setPen(QPen(p.color(role), weight, Qt.SolidLine, Qt.RoundCap))
                painter.drawLine(QPointF(), _radial(amount * 2 * pi / period, radius * length))


def _radial(angle, radius):
    return QPointF(sin(angle) * radius, -cos(angle) * radius)


def _route_image(palette):
    image = QImage(600, 390, QImage.Format_ARGB32_Premultiplied)
    image.fill(palette.color(QPalette.Base))
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        for x in range(0, image.width(), 40):
            painter.setPen(QPen(palette.color(QPalette.AlternateBase), 1.))
            painter.drawLine(x, 0, x, image.height())
        for y in range(0, image.height(), 40):
            painter.drawLine(0, y, image.width(), y)
        painter.setPen(QPen(palette.color(QPalette.Mid), 1.))
        for level in range(14):
            path = QPainterPath(QPointF(-60, 145 + level * 15))
            path.cubicTo(120, 230 + level * 17, 195, -80 + level * 17, 355, 85 + level * 16)
            path.cubicTo(474, 200 + level * 11, 543, 95 + level * 14, 672, 158 + level * 14)
            painter.drawPath(path)
        route = QPainterPath(QPointF(116, 292))
        route.cubicTo(210, 272, 203, 151, 303, 141)
        route.cubicTo(384, 139, 435, 233, 499, 208)
        color = palette.color(QPalette.Highlight)
        painter.setPen(QPen(color, 4., Qt.SolidLine, Qt.RoundCap))
        painter.drawPath(route)
        painter.setBrush(color)
        for x, y in ((116, 292), (303, 141), (499, 208)):
            painter.drawEllipse(QPointF(x, y), 7, 7)
    return image


class RouteImage(QWidget):
    """Pan and pinch-zoom the route image around the gesture's center."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(280, 210)
        self.setAttribute(Qt.WA_AcceptTouchEvents)
        self.grabGesture(Qt.PanGesture)
        self.grabGesture(Qt.PinchGesture)
        self.image = _route_image(self.palette())
        self.scale = .82
        self.offset = QPointF()

    def touchEvent(self, event):
        """Accept touch input for the gesture recognizers."""
        event.accept()

    def event(self, event):
        """Apply pinch scaling or a single-finger pan."""
        if event.type() == QEvent.Gesture:
            pinch, pan = event.gesture(Qt.PinchGesture), event.gesture(Qt.PanGesture)
            if pinch and pinch.state() in (Qt.GestureStarted, Qt.GestureUpdated):
                center = pinch.centerPoint() - QPointF(self.width() / 2, self.height() / 2)
                scale = max(.35, min(4., self.scale * pinch.scaleFactor()))
                self.offset = center - (center - self.offset) * (scale / self.scale)
                self.scale = scale
            elif pan and pan.state() in (Qt.GestureStarted, Qt.GestureUpdated):
                self.offset += pan.delta()
            self.update()
            return True
        return super().event(event)

    def paintEvent(self, event):
        """Fit the image into a clipped, palette-colored viewport."""
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), self.palette().color(QPalette.Base))
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            if not self.isEnabled():
                painter.setOpacity(.5)
            painter.translate(QPointF(self.width() / 2, self.height() / 2) + self.offset)
            painter.scale(self.scale, self.scale)
            target = QRectF(-self.image.width() / 2, -self.image.height() / 2,
                            self.image.width(), self.image.height())
            painter.drawImage(target, self.image)


def build_widgets(app):
    """Create the route and waypoint view with kinetic scrolling enabled."""
    window = QWidget()
    window.setWindowTitle("Touch and Windows")
    window.resize(770, 438)
    layout = QHBoxLayout(window)
    map_column = QVBoxLayout()
    map_column.addWidget(QLabel("Route map"))
    image = RouteImage()
    image.setToolTip("Drag with one finger to pan. Pinch with two fingers to zoom.")
    map_column.addWidget(image, 1)
    layout.addLayout(map_column, 3)
    list_column = QVBoxLayout()
    list_column.addWidget(QLabel("Waypoints"))
    waypoints = QListView()
    waypoints.setUniformItemSizes(True)
    waypoints.setAlternatingRowColors(True)
    waypoints.setModel(QStringListModel([f"Waypoint {row + 1:04}" for row in range(1000)], waypoints))
    list_column.addWidget(waypoints, 1)
    layout.addLayout(list_column, 1)
    QScroller.grabGesture(waypoints.viewport(), QScroller.TouchGesture)
    return window, image, waypoints


def main():
    """Run the demo or exit after the requested number of timed frames."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    app = QApplication(argv[:1])
    try:
        window, _, waypoints = build_widgets(app)
        window.move(285, 125)
        window.show()
        clock = ClockWindow(app.palette())
        clock.setPosition(32, 125)
        clock.show()
        frames = 0
        timer = QTimer(window)

        def frame():
            nonlocal frames
            frames += 1
            clock.time = datetime.now()
            clock.update()
            if frames == 1 and options.frames:
                QScroller.scroller(waypoints.viewport()).scrollTo(QPointF(0, 320), 250)
            if options.frames and frames >= options.frames:
                clock.close()
                window.close()

        timer.timeout.connect(frame)
        timer.start(16 if options.frames else 50)
        return app.exec()
    finally:
        delete(app)


if __name__ == "__main__":
    raise SystemExit(main())
