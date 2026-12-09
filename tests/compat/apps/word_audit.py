"""Audit a collection of draft snippets in a shared task pool."""

import argparse
import sys

from PyQt5.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, pyqtSignal, pyqtSlot
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QLabel, QListWidget, QPlainTextEdit, QProgressDialog,
    QPushButton, QVBoxLayout, QWidget,
)


class Results(QObject):
    counted = pyqtSignal(int, int, int)


class CountWords(QRunnable):
    def __init__(self, row, draft, results):
        super().__init__()
        self.row = row
        self.draft = draft
        self.results = results

    def run(self):
        words = self.draft.casefold().split()
        self.results.counted.emit(self.row, len(words), len(set(words)))


class Audit(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Draft word audit")
        self.resize(490, 360)
        self.pool = QThreadPool(self)
        self.results = Results(self)
        self.results.counted.connect(self.show_count)
        self.progress = QProgressDialog("Counting draft words", "Cancel", 0, 1, self)
        self.progress.setAutoClose(False)
        self.progress.setAutoReset(False)
        self.progress.setMinimumDuration(0)
        self.progress.canceled.connect(self.cancel)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Put one draft snippet on each line."))
        self.draft = QPlainTextEdit("tall grass tall trees\nquiet river banks\n")
        self.run_button = QPushButton("&Audit drafts")
        self.run_button.clicked.connect(self.start)
        self.counts = QListWidget()
        self.status = QLabel("No audit run")
        for widget in (self.draft, self.run_button, self.counts, self.status):
            layout.addWidget(widget)
        self.pending = 0
        self.canceled = False

    def start(self):
        lines = [line for line in self.draft.toPlainText().splitlines() if line.strip()]
        if not lines:
            self.status.setText("Add at least one draft.")
            return
        self.counts.clear()
        self.pending = len(lines)
        self.canceled = False
        self.run_button.setEnabled(False)
        self.progress.setRange(0, len(lines))
        self.progress.setValue(0)
        self.progress.show()
        for index, line in enumerate(lines):
            self.counts.addItem(f"Draft {index + 1}: waiting")
            self.pool.start(CountWords(index, line, self.results))

    @pyqtSlot(int, int, int)
    def show_count(self, row, total, unique):
        if not self.canceled:
            self.counts.item(row).setText(f"Draft {row + 1}: {total} words, {unique} distinct")
            self.progress.setValue(self.progress.value() + 1)
        self.pending -= 1
        if self.pending == 0:
            self.progress.hide()
            self.status.setText("Audit canceled" if self.canceled else "Audit complete")
            self.run_button.setEnabled(True)

    def cancel(self):
        self.canceled = True


def build_window():
    return Audit()


def exercise(window):
    QTest.mouseClick(window.run_button, Qt.LeftButton)
    for _ in range(100):
        if window.pending == 0:
            break
        QTest.qWait(10)
    assert window.status.text() == "Audit complete"
    assert window.counts.count() == 2
    assert window.counts.item(0).text() == "Draft 1: 4 words, 3 distinct"
    assert window.progress.value() == 2 and not window.progress.isVisible()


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
