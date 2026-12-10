"""Track the next greenhouse watering interval."""

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from _demo import show


def main():
    app = QApplication([])
    window = QWidget()
    layout = QVBoxLayout(window)
    layout.addWidget(QLabel("East bench · basil and thyme"))
    progress = QProgressBar()
    progress.setRange(0, 60)
    progress.setValue(42)
    layout.addWidget(progress)
    reset = QPushButton("Restart interval")
    reset.clicked.connect(lambda: progress.setValue(0))
    layout.addWidget(reset)
    timer = QTimer(window)
    timer.timeout.connect(lambda: progress.setValue((progress.value() + 1) % 61))
    timer.start(1000)
    return show(app, window, QTimer, "Greenhouse timer", height=180)


if __name__ == "__main__":
    raise SystemExit(main())
