"""Shared command-line helpers for the standalone Qt 6 examples."""

import argparse


def show(app, window, timer, title, width=460, height=270):
    """Show a window and optionally exit after a bounded number of frames."""
    parser = argparse.ArgumentParser(description=title)
    parser.add_argument("--frames", type=int)
    args = parser.parse_args()
    window.setWindowTitle(title)
    window.resize(width, height)
    window.show()
    if args.frames is not None:
        timer.singleShot(max(args.frames, 1) * 16, app.quit)
    return app.exec()
