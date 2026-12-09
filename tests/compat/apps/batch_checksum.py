"""Calculate checksums on a worker thread and track batch progress."""

import argparse
import hashlib
import sys

from PyQt5.QtCore import QObject, QThread, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QLabel, QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)


class ChecksumWorker(QObject):
    """Compute one digest per line away from the GUI thread."""

    progress = pyqtSignal(int, str)
    finished = pyqtSignal()

    def __init__(self, entries):
        super().__init__()
        self.entries = entries

    @pyqtSlot()
    def run(self):
        for number, entry in enumerate(self.entries, 1):
            if QThread.currentThread().isInterruptionRequested():
                break
            digest = hashlib.sha256(entry.encode("utf-8")).hexdigest()
            self.progress.emit(number, f"{digest}  {entry}")
        self.finished.emit()


class BatchWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Batch checksum")
        self.resize(570, 380)
        self.thread = self.worker = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Enter one record per line"))
        self.records = QPlainTextEdit("north\nsouth\nwest")
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.progress = QProgressBar()
        self.start = QPushButton("&Calculate")
        self.stop = QPushButton("Cancel batch")
        self.stop.setEnabled(False)
        for widget in (self.records, self.start, self.stop, self.progress, self.output):
            layout.addWidget(widget)
        self.start.clicked.connect(self.calculate)
        self.stop.clicked.connect(self.cancel)

    def calculate(self):
        entries = [line for line in self.records.toPlainText().splitlines() if line.strip()]
        if not entries or self.thread is not None:
            return
        self.output.clear()
        self.progress.setRange(0, len(entries))
        self.progress.setValue(0)
        self.start.setEnabled(False)
        self.stop.setEnabled(True)
        self.thread = QThread(self)
        self.worker = ChecksumWorker(entries)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.report)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.ready)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    @pyqtSlot(int, str)
    def report(self, number, digest):
        self.output.appendPlainText(digest)
        self.progress.setValue(number)

    @pyqtSlot()
    def ready(self):
        self.thread = self.worker = None
        self.stop.setEnabled(False)
        self.start.setEnabled(True)

    def cancel(self):
        if self.thread is not None:
            self.thread.requestInterruption()

    def closeEvent(self, event):
        if self.thread is not None:
            self.cancel()
            event.ignore()
        else:
            super().closeEvent(event)


def build_window():
    return BatchWindow()


def exercise(window):
    QTest.mouseClick(window.start, Qt.LeftButton)
    for _ in range(100):
        if window.start.isEnabled():
            break
        QTest.qWait(10)
    assert window.start.isEnabled() and window.progress.value() == 3
    assert hashlib.sha256(b"south").hexdigest() in window.output.toPlainText()
    assert window.output.toPlainText().splitlines()[-1].endswith("  west")


def main():
    """Launch the application or run its scripted smoke test."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    app = QApplication(sys.argv[:1])
    window = build_window()
    window.show()
    if options.frames:
        QTest.qWait(1)
        exercise(window)
        remaining = options.frames
        timer = QTimer(window)

        def frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                timer.stop()
                window.close()
                app.quit()

        timer.timeout.connect(frame)
        timer.start(1)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
