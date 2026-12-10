"""Load an observatory checklist designed as a .ui form."""

from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from _demo import show


if __name__ == "__main__":
    app = QApplication([])
    window = uic.loadUi(Path(__file__).with_name("observatory.ui"))
    raise SystemExit(show(app, window, QTimer, "Observatory checklist", height=190))
