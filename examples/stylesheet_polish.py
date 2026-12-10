"""Show frameless embedded editors, a styled slider and dock title buttons."""

import argparse

from kestrelui.QtCore import Qt
from kestrelui.QtWidgets import QApplication, QFormLayout, QLabel, QMainWindow, QWidget

if __package__:
    from .theme_switcher import apply_theme, inspector, sample
else:
    from theme_switcher import apply_theme, inspector, sample


def build_window():
    """Return the demo window and the controls exercised by the gallery."""
    window = QMainWindow()
    window.setWindowTitle("Stylesheet controls")
    panel = QWidget()
    window.setCentralWidget(panel)
    form = QFormLayout(panel)
    controls = {}
    for title, name in (
        ("Line edit", "QLineEdit"), ("Spin box", "QSpinBox"), ("Date editor", "QDateEdit"),
        ("Editable combo", "QComboBox editable"), ("Slider", "QSlider horizontal"),
    ):
        widget = sample(name)
        form.addRow(QLabel(title), widget)
        controls[title] = widget
    dock = inspector()
    window.addDockWidget(Qt.RightDockWidgetArea, dock)
    controls["Dock title"] = dock
    window.resize(620, 254)
    return window, controls


def main(argv=None):
    """Run the example, with an optional offscreen frame budget."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int)
    parser.add_argument("--theme", choices=("Kestrel Midnight", "Paper"), default="Kestrel Midnight")
    options = parser.parse_args(argv)
    app = QApplication([])
    apply_theme(app, options.theme)
    window, _ = build_window()
    window.show()
    if options.frames is None:
        return app.exec()
    for _ in range(options.frames):
        app.processEvents()
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
