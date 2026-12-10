"""Preview a preset gradient and edit the caption shown with it."""

import argparse

from kestrelui.QtCore import QMargins, QTimer
from kestrelui.QtGui import QBrush, QGradient, QImage, QPainter, QPixmap, QTransform
from kestrelui.QtWidgets import QApplication, QLabel, QLineEdit, QSpinBox, QVBoxLayout, QWidget


def build_demo():
    """Build the editable caption and gradient preview."""
    window = QWidget()
    window.setWindowFilePath("gradient-sample")
    window.setWindowTitle("Gradient sample[*]")
    layout = QVBoxLayout(window)
    editor = QLineEdit("Gradient sample")
    editor.setTextMargins(QMargins(7, 0, 7, 0))
    editor.setAccessibleName("Caption")
    editor.setPlaceholderText("Caption")
    angle = QSpinBox()
    angle.setRange(0, 270)
    angle.setSingleStep(90)
    angle.setSuffix("°")
    angle.setAccessibleName("Rotation")
    preview = QLabel()
    for widget in (editor, angle, preview):
        layout.addWidget(widget)

    def refresh():
        image = QImage(160, 100, QImage.Format_RGB32)
        with QPainter(image) as painter:
            painter.fillRect(image.rect(), QBrush(QGradient(QGradient.WarmFlame)))
        image.setText("Caption", editor.text())
        preview.setToolTip(image.text("Caption"))
        result = image.transformed(QTransform().rotate(angle.value()))
        preview.setPixmap(QPixmap.fromImage(result))
        window.setWindowModified(editor.isModified())

    editor.textChanged.connect(refresh)
    angle.valueChanged.connect(refresh)
    refresh()
    window.resize(280, 228)
    return window, editor, angle, preview


def main():
    """Run the demonstration, optionally stopping after a number of frames."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    window, _, _, _ = build_demo()
    window.show()
    remaining = options.frames
    if remaining:
        timer = QTimer(window)

        def frame():
            nonlocal remaining
            window.repaint()
            remaining -= 1
            if remaining == 0:
                app.quit()

        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
