"""Tie integer signals to level readouts."""

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QFormLayout, QLabel, QSlider, QWidget

from _demo import show


if __name__ == "__main__":
    app = QApplication([])
    window = QWidget()
    form = QFormLayout(window)
    for name, initial in [("Monitor", 68), ("Recording", 42), ("Playback", 84)]:
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(initial)
        readout = QLabel(f"{initial}%")
        slider.valueChanged.connect(lambda value, label=readout: label.setText(f"{value}%"))
        form.addRow(name, slider)
        form.addRow("", readout)
    raise SystemExit(show(app, window, QTimer, "Volume mixer"))
