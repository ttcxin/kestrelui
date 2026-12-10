"""A small inspector with an optional emphasized stylesheet background."""

import argparse

from kestrelui.core import QTimer, Qt
from kestrelui.gui import kestrelDarkPalette, kestrelLightPalette
from kestrelui.widgets import (
    QApplication, QCheckBox, QFrame, QGridLayout, QLabel, QSlider, QVBoxLayout, QWidget,
)


class Inspector(QFrame):
    """Group the adjustable parameters on a single surface."""


def build_window(app, dark=False):
    """Return the inspector window and the control that toggles emphasis."""
    palette = (kestrelDarkPalette if dark else kestrelLightPalette)()
    app.setPalette(palette)
    window = QWidget()
    window.setWindowTitle("Adjustments")
    window.setProperty("emphasized", False)
    outer = QVBoxLayout(window)
    panel = Inspector(window)
    panel.setObjectName("adjustments")
    grid = QGridLayout(panel)
    grid.setContentsMargins(16, 12, 16, 12)
    grid.setColumnStretch(1, 1)
    for row, (name, value) in enumerate((("Exposure", 64), ("Contrast", 38), ("Saturation", 53))):
        label = QLabel(name)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(value)
        label.setBuddy(slider)
        grid.addWidget(label, row, 0)
        grid.addWidget(slider, row, 1)
    emphasize = QCheckBox("Emphasize panel")
    emphasize.toggled.connect(lambda checked: window.setProperty("emphasized", checked))
    outer.addWidget(panel)
    outer.addWidget(emphasize)
    window.resize(380, 184)
    window.setStyleSheet(f"""
        QWidget {{ background-color:{palette.window().color().name()} }}
        QWidget[emphasized=true] > Inspector#adjustments {{
            background-color:{palette.base().color().name()};
            border-radius:6px;
        }}
        Inspector#adjustments > QLabel, Inspector#adjustments > QSlider {{
            background-color:none;
        }}
    """)
    return window, emphasize


def main():
    """Open the example, optionally closing it after a finite frame count."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dark", action="store_true")
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    window, _ = build_window(app, args.dark)
    window.show()
    if args.frames:
        timer = QTimer(window)
        remaining = args.frames

        def frame():
            nonlocal remaining
            remaining -= 1
            if remaining == 0:
                timer.stop()
                app.quit()
            else:
                window.update()

        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
