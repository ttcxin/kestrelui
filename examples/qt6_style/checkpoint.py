"""Inspect the lifetime of an object with Shiboken's validity helper."""

from shiboken6 import delete, isValid
from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from _demo import show


if __name__ == "__main__":
    app = QApplication([])
    window = QWidget()
    layout = QVBoxLayout(window)
    checkpoint = QObject(window)
    status = QLabel("Checkpoint active" if isValid(checkpoint) else "Checkpoint expired")
    discard = QPushButton("Discard checkpoint")

    def expire():
        delete(checkpoint)
        status.setText("Checkpoint active" if isValid(checkpoint) else "Checkpoint expired")
        discard.setEnabled(False)

    discard.clicked.connect(expire)
    layout.addWidget(QLabel("Sensor calibration"))
    layout.addWidget(status)
    layout.addWidget(discard)
    raise SystemExit(show(app, window, QTimer, "Checkpoint", height=170))
