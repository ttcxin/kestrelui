"""Zoom a survey map around the mouse location and reset the view."""

from PyQt5.QtCore import QPoint, QPointF, Qt
from PyQt5.QtGui import QColor, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QGraphicsScene, QGraphicsView, QLabel, QPushButton, QVBoxLayout, QWidget,
)


class SurveyView(QGraphicsView):
    """Anchor wheel-driven transforms at the point being inspected."""

    def __init__(self, scene, status):
        super().__init__(scene)
        self.status = status
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setMouseTracking(True)

    def wheelEvent(self, event):
        increment = event.angleDelta().y()
        if not increment:
            super().wheelEvent(event)
            return
        multiplier = 1.25 if increment > 0 else 0.8
        self.scale(multiplier, multiplier)
        self.status.setText(f"{self.transform().m11():.2f}×")
        event.accept()


class Window(QWidget):
    """Display survey lines with a reset button for returning to survey scale."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Survey zoom")
        self.scene = QGraphicsScene(-500, -500, 1000, 1000, self)
        for step in range(-400, 401, 40):
            self.scene.addLine(step, -400, step, 400)
            self.scene.addLine(-400, step, 400, step)
        point = self.scene.addEllipse(-6, -6, 12, 12)
        point.setBrush(QColor("firebrick"))
        self.status = QLabel("1.00×")
        self.view = SurveyView(self.scene, self.status)
        self.reset = QPushButton("Reset view")
        self.reset.clicked.connect(self.reset_view)
        layout = QVBoxLayout(self)
        for widget in (self.view, self.status, self.reset):
            layout.addWidget(widget)

    def reset_view(self):
        self.view.resetTransform()
        self.view.centerOn(0, 0)
        self.status.setText("1.00×")


def exercise(window):
    """Deliver a wheel event on a survey line and inspect its scene coordinate."""
    view = window.view
    viewport = view.viewport()
    point = viewport.rect().center() + QPoint(51, 33)
    QTest.mouseMove(viewport, point)
    before = view.mapToScene(point)
    event = QWheelEvent(QPointF(point), QPointF(viewport.mapToGlobal(point)),
                        QPoint(), QPoint(0, 120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(viewport, event)
    assert window.status.text() == "1.25×"
    after = view.mapToScene(point)
    assert abs(after.x() - before.x()) < 2
    assert abs(after.y() - before.y()) < 2
    QTest.mouseClick(window.reset, Qt.LeftButton)
    assert view.transform().isIdentity()
    assert window.status.text() == "1.00×"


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
