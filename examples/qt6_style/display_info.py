"""Read display information through QScreen and QStyleHints."""

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QFormLayout, QLabel, QWidget

from _demo import show


if __name__ == "__main__":
    app = QApplication([])
    screen = QGuiApplication.primaryScreen()
    hints = QGuiApplication.styleHints()
    size = screen.availableGeometry().size()
    window = QWidget()
    form = QFormLayout(window)
    form.addRow("Display", QLabel(screen.name()))
    form.addRow("Work area", QLabel(f"{size.width()} × {size.height()}"))
    form.addRow("Double-click", QLabel(f"{hints.mouseDoubleClickInterval()} ms"))
    raise SystemExit(show(app, window, QTimer, "Display information", height=160))
