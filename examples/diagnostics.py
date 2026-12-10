"""Collect the active application's environment in a copyable bug report."""

import argparse
from contextlib import redirect_stdout
from io import StringIO

import kestrelui
from kestrelui.QtCore import QTimer
from kestrelui.QtWidgets import QApplication, QPlainTextEdit


def main():
    """Show the report and optionally exit after a bounded number of frames."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    report = StringIO()
    with redirect_stdout(report):
        kestrelui.about()

    view = QPlainTextEdit(report.getvalue())
    view.setReadOnly(True)
    view.setAccessibleName("KestrelUI bug report")
    view.setWindowTitle("KestrelUI diagnostics")
    view.resize(830, 315)
    view.show()

    if args.frames:
        timer = QTimer(view)
        remaining = args.frames

        def frame():
            nonlocal remaining
            view.repaint()
            remaining -= 1
            if remaining == 0:
                app.quit()

        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
