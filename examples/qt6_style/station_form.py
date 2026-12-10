"""Edit receiver settings with expanding controls."""

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLineEdit, QSizePolicy, QWidget,
)

from _demo import show


def main():
    app = QApplication([])
    window = QWidget()
    form = QFormLayout(window)
    call_sign = QLineEdit("Harbor station")
    call_sign.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    mode = QComboBox()
    mode.addItems(["Receive", "Monitor", "Record"])
    frequency = QDoubleSpinBox()
    frequency.setRange(80.0, 130.0)
    frequency.setValue(103.5)
    frequency.setSuffix(" MHz")
    form.addRow("Station", call_sign)
    form.addRow("Mode", mode)
    form.addRow("Frequency", frequency)
    form.addRow(QCheckBox("Record signal strength"))
    return show(app, window, QTimer, "Station setup", height=210)


if __name__ == "__main__":
    raise SystemExit(main())
