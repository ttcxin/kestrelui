"""Choose a readable sample swatch using Qt 6 style hints."""

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from _demo import show


def create_window(app):
    window = QWidget()
    layout = QVBoxLayout(window)
    hints = app.styleHints()
    sample = QLabel()
    sample.setAlignment(Qt.AlignmentFlag.AlignCenter)
    sample.setMinimumHeight(64)
    layout.addWidget(sample)
    toggle = QPushButton("Switch color scheme")
    layout.addWidget(toggle)

    def update(scheme):
        dark = scheme == Qt.ColorScheme.Dark
        sample.setText("Dark scheme" if dark else "Light scheme")
        background, foreground = ("#183944", "#b5f4ee") if dark else ("#e1f5f1", "#123f45")
        sample.setStyleSheet(f"background-color: {background}; color: {foreground};")

    def switch():
        hints.setColorScheme(Qt.ColorScheme.Light if hints.colorScheme() == Qt.ColorScheme.Dark
                             else Qt.ColorScheme.Dark)

    update(hints.colorScheme())
    hints.colorSchemeChanged.connect(update)
    toggle.clicked.connect(switch)
    return window


if __name__ == "__main__":
    app = QApplication([])
    raise SystemExit(show(app, create_window(app), QTimer, "Color scheme", width=300, height=140))
