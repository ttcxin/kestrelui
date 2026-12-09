"""Inspect paired density assets for a dispatch board."""

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget


class BadgePreview(QWidget):
    """Draw a physical-density pixmap in a stable logical footprint."""

    def __init__(self):
        super().__init__()
        self.badge = QPixmap()
        self.paint_ratio = 0
        self.setMinimumHeight(90)

    def set_badge(self, badge):
        self.badge = badge
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        self.paint_ratio = self.devicePixelRatioF()
        painter.drawPixmap(8, 8, self.badge)
        painter.end()


class Window(QWidget):
    """Swap between one- and two-density artwork of equal logical size."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Raster badges")
        self.preview = BadgePreview()
        self.toggle = QPushButton("Use dense artwork")
        self.toggle.setCheckable(True)
        self.readout = QLabel()
        self.icon = QIcon()
        self.badges = []
        for density, color in ((1, "#245a9c"), (2, "#ad4722")):
            badge = QPixmap(24 * density, 24 * density)
            badge.setDevicePixelRatio(density)
            badge.fill(QColor(color))
            self.badges.append(badge)
            self.icon.addPixmap(badge)
        self.toggle.setIcon(self.icon)
        self.toggle.setIconSize(QSize(24, 24))
        self.toggle.toggled.connect(self.choose)
        layout = QVBoxLayout(self)
        for widget in (self.preview, self.toggle, self.readout):
            layout.addWidget(widget)
        self.choose(False)

    def choose(self, dense):
        badge = self.badges[int(dense)]
        self.preview.set_badge(badge)
        self.readout.setText(f"{badge.width()} px / {badge.width() / badge.devicePixelRatio():g} logical")


def exercise(window):
    """Switch density and inspect the painted footprint and available icon sizes."""
    assert window.readout.text() == "24 px / 24 logical"
    QTest.mouseClick(window.toggle, Qt.LeftButton)
    assert window.readout.text() == "48 px / 24 logical"
    image = window.preview.grab().toImage()
    ratio = window.preview.paint_ratio
    assert ratio > 0
    assert image.pixelColor(round(18 * ratio), round(18 * ratio)) == QColor("#ad4722")
    assert {QSize(24, 24).width(), QSize(48, 48).width()} <= {
        size.width() for size in window.icon.availableSizes()
    }


def main():
    """Launch the tool and optionally run its headless interaction script."""
    import argparse
    import sys

    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options, qt_options = parser.parse_known_args()
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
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
