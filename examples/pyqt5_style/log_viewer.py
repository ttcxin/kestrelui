"""Follow a UTF-8 log file as new lines arrive."""

import argparse
import codecs
import os
from pathlib import Path

from kestrelui.QtCore import QTimer
from kestrelui.QtGui import QKeySequence
from kestrelui.QtWidgets import QAction, QApplication, QFileDialog, QMainWindow, QPlainTextEdit


class LogViewer(QMainWindow):
    """Show appended log lines and follow a replaced or truncated file."""

    def __init__(self, path=None):
        super().__init__()
        self.setWindowTitle("Log viewer")
        self.resize(620, 380)
        self.editor = QPlainTextEdit()
        self.editor.setReadOnly(True)
        self.editor.setPlaceholderText("Open a UTF-8 log from the File menu.")
        self.editor.setMaximumBlockCount(5000)
        self.setCentralWidget(self.editor)

        file_menu = self.menuBar().addMenu("&File")
        open_file = QAction("&Open log…", self)
        open_file.setShortcut(QKeySequence(QKeySequence.Open))
        open_file.triggered.connect(self.choose_file)
        file_menu.addAction(open_file)
        close = QAction("&Close", self)
        close.triggered.connect(self.close)
        file_menu.addAction(close)

        self.path = None
        self.offset = 0
        self.identity = None
        self.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.pending = ""
        self.statusBar().showMessage("No log open")
        self.tail = QTimer(self)
        self.tail.setInterval(300)
        self.tail.timeout.connect(self.poll)
        if path is not None:
            self.open_path(path)

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open log", "", "Log files (*.log *.txt);;All files (*)")
        if path:
            self.open_path(path)

    def open_path(self, path):
        self.path = Path(path)
        self.identity = None
        self.poll()
        self.tail.start()

    def poll(self):
        try:
            with self.path.open("rb") as stream:
                stat = os.fstat(stream.fileno())
                identity = (stat.st_dev, stat.st_ino)
                if identity != self.identity or stat.st_size < self.offset:
                    self.offset = 0
                    self.identity = identity
                    self.decoder.reset()
                    self.pending = ""
                    self.editor.clear()
                stream.seek(self.offset)
                data = self.decoder.decode(stream.read())
                self.offset = stream.tell()
        except OSError as error:
            self.statusBar().showMessage(str(error))
            return
        complete, sep, self.pending = (self.pending + data).rpartition("\n")
        if sep:
            self.editor.appendPlainText(complete)
        self.statusBar().showMessage(f"Following {self.path.name} · {self.offset:,} bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?")
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")

    app = QApplication([])
    window = LogViewer(options.path)
    window.show()
    timer = QTimer(window)
    remaining = options.frames

    def frame():
        nonlocal remaining
        window.repaint()
        remaining -= 1
        if remaining == 0:
            app.quit()

    if remaining:
        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
