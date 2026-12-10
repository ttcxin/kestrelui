"""Resize a nested case intake form to see its fields and labels reflow."""

from argparse import ArgumentParser

from kestrelui.QtCore import QTimer
from kestrelui.QtWidgets import QApplication, QCheckBox, QFormLayout, QGroupBox, QHBoxLayout, QLineEdit, QWidget


def build_window():
    """Create the editable form used by the example and its gallery."""
    window = QWidget()
    window.setWindowTitle("Case intake")
    columns = QHBoxLayout(window)
    groups = {
        "Contact": ("Full name", "Email address", "Preferred contact time", "Case number"),
        "Request": ("Summary", "Responsible department", "Reference number", "Target date"),
    }
    for title, labels in groups.items():
        group = QGroupBox(title)
        columns.addWidget(group)
        form = QFormLayout(group)
        form.setRowWrapPolicy(form.WrapLongRows)
        for label in labels:
            form.addRow(label, QLineEdit())
        form.addRow(QCheckBox("Send a confirmation"))
    return window


def main():
    """Show the form or present a fixed number of resize steps."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")

    app = QApplication([])
    window = build_window()
    window.resize(860, 340)
    window.show()
    if args.frames:
        timer = QTimer(window)
        step = 0

        def advance():
            nonlocal step
            step += 1
            window.resize(700 + (step % 9) * 22, 340 + step % 5)
            if step == args.frames:
                timer.stop()
                QTimer.singleShot(16, window.close)

        timer.timeout.connect(advance)
        timer.start(16)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
