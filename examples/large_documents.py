"""Browse a large log beside a virtual list of its source lines."""

from argparse import ArgumentParser

from kestrelui.QtCore import QStringListModel, QTimer, Qt
from kestrelui.QtWidgets import QApplication, QListView, QPlainTextEdit, QSplitter


def main():
    """Run the log browser, optionally closing after a fixed frame count."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")

    app = QApplication([])
    window = QSplitter(Qt.Horizontal)
    window.setWindowTitle("Workshop log")
    lines = [f"Record {i:06d} | Inspection complete" for i in range(1, 100_001)]
    log = QPlainTextEdit("\n".join(lines))
    index = QListView()
    index.setModel(QStringListModel(lines[:10_000], index))

    def jump(item):
        cursor = log.textCursor()
        cursor.setPosition(log.document().findBlockByNumber(item.row()).position())
        log.setTextCursor(cursor)

    index.clicked.connect(jump)
    window.addWidget(index)
    window.addWidget(log)
    window.resize(800, 480)
    window.setSizes([300, 500])
    window.show()

    if args.frames:
        remaining = args.frames
        timer = QTimer(window)

        def frame():
            nonlocal remaining
            log.viewport().repaint()
            remaining -= 1
            if remaining == 0:
                timer.stop()
                window.close()

        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
