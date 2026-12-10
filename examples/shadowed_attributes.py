"""Store application attributes with Qt names and keep normal widget behavior."""

import argparse

from kestrelui.QtCore import QSize
from kestrelui.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget


def build_window():
    """Build a counter with a shadowed signal and a callable sizing hook."""
    window = QWidget()
    window.setWindowTitle("Shadowed attributes")
    layout = QVBoxLayout(window)
    window.layout = layout
    window.metric = QLabel("Clicks: 0")
    layout.addWidget(window.metric)
    button = QPushButton("Count")
    layout.addWidget(button)

    count = 0

    def increment():
        nonlocal count
        count += 1
        window.metric.setText(f"Clicks: {count}")

    button.clicked.connect(increment)
    button.clicked = "This is application data"
    window.sizeHint = lambda: QSize(270, 135)
    return window


def main():
    """Run interactively or render a bounded number of frames."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int)
    args = parser.parse_args()
    app = QApplication([])
    window = build_window()
    QWidget.show(window)
    if args.frames is None:
        return app.exec()
    for _ in range(args.frames):
        app.processEvents()
        QWidget.grab(window)
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
