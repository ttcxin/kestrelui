"""Choose a color from a custom combo delegate and copy its swatch."""

import argparse

from kestrelui.QtCore import QRect, Qt, QTimer
from kestrelui.QtGui import QColor, QImage, QPainter, QPixmap
from kestrelui.QtWidgets import QApplication, QComboBox, QLabel, QPushButton, QStyledItemDelegate, QVBoxLayout, QWidget


SWATCHES = (("Ink blue", "#2468b5"), ("Terracotta", "#bf4c26"), ("Spruce", "#23815c"))


class SwatchDelegate(QStyledItemDelegate):
    """Draw each swatch next to its name using the active palette."""

    def paint(self, painter, option, index):
        rect = option.rect
        palette = option.palette
        color = QColor(index.data(Qt.UserRole))
        painter.fillRect(QRect(rect.x() + 8, rect.y() + 6, 16, 16), color)
        if option.state & option.widget.style().State_Selected:
            painter.fillRect(QRect(rect.x() + 2, rect.y() + 5, 2, rect.height() - 10),
                             palette.highlight())
        painter.setPen(palette.text().color())
        painter.drawText(rect.adjusted(32, 0, -8, 0), Qt.AlignLeft | Qt.AlignVCenter,
                         index.data(Qt.DisplayRole))


def build_demo():
    """Build the swatch picker, its preview, and the clipboard action."""
    window = QWidget()
    window.setWindowTitle("Swatch picker")
    layout = QVBoxLayout(window)
    combo = QComboBox()
    combo.setAccessibleName("Color")
    for name, color in SWATCHES:
        combo.addItem(name, color)
    combo.setItemDelegate(SwatchDelegate(combo))
    preview = QLabel()
    copy = QPushButton("Copy swatch")
    for widget in (combo, preview, copy):
        layout.addWidget(widget)

    def swatch():
        image = QImage(224, 84, QImage.Format_RGBX8888)
        image.fill(QColor(combo.currentData()))
        return image

    def refresh(_index):
        preview.setPixmap(QPixmap.fromImage(swatch()))

    combo.currentIndexChanged[int].connect(refresh)
    copy.clicked.connect(lambda: QApplication.clipboard().setImage(swatch()))
    refresh(combo.currentIndex())
    return window, combo


def main():
    """Run the swatch picker or close it after a requested number of frames."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    window, _ = build_demo()
    window.show()
    remaining = options.frames
    if remaining:
        timer = QTimer(window)

        def frame():
            nonlocal remaining
            window.repaint()
            remaining -= 1
            if not remaining:
                app.quit()

        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
