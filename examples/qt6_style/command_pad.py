"""Bind a keyboard command using a Qt 6 key combination."""

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QApplication, QLabel, QLineEdit, QVBoxLayout, QWidget

from _demo import show


if __name__ == "__main__":
    app = QApplication([])
    window = QWidget()
    layout = QVBoxLayout(window)
    command = QLineEdit("CALIBRATE")
    status = QLabel("Ctrl+Return runs the command")
    layout.addWidget(command)
    layout.addWidget(status)
    sequence = QKeySequence(Qt.Modifier.CTRL | Qt.Key.Key_Return)
    shortcut = QShortcut(sequence, window, lambda: status.setText(f"Ran {command.text()}"))
    raise SystemExit(show(app, window, QTimer, "Command pad", height=160))
