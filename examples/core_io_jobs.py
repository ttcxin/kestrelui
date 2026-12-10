"""Run a background job, save its output, and display changes to the saved file."""

import argparse
from pathlib import Path
import sys

from kestrelui.QtCore import (
    QFile, QFileSystemWatcher, QProcess, QSaveFile, QTemporaryDir, QTextStream,
    QThreadPool, QTimer, QTranslator, endl,
)
from kestrelui.QtWidgets import QApplication, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget


class JobWindow(QWidget):
    """Show a small report produced by a Python subprocess."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Job report")
        self.resize(460, 280)
        self._directory = QTemporaryDir()
        self._report = self._directory.filePath("report.txt")
        self._process = QProcess(self)
        self._process.finished.connect(self._save_result)
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(self._read_report)
        self._watcher.addPath(self._directory.path())
        self._pool = QThreadPool(self)

        self._status = QLabel(self.tr("Ready"))
        self._output = QPlainTextEdit()
        self._output.setReadOnly(True)
        self._run = QPushButton(self.tr("Run job"))
        self._run.clicked.connect(self.run_job)
        layout = QVBoxLayout(self)
        layout.addWidget(self._status)
        layout.addWidget(self._output)
        layout.addWidget(self._run)

    def run_job(self):
        """Start a child and capture its standard output."""
        self._run.setEnabled(False)
        self._status.setText(self.tr("Running"))
        self._process.start(sys.executable, ["-c", "print(sum(i * i for i in range(1, 101)))"])

    def _save_result(self, code, status):
        self._run.setEnabled(True)
        if code or status != QProcess.NormalExit:
            self._status.setText(self.tr("Job failed"))
            return
        output = bytes(self._process.readAllStandardOutput()).decode().strip()
        report = self._report
        heading = self.tr("Sum of squares")

        def save():
            file = QSaveFile(report)
            if file.open(QSaveFile.WriteOnly):
                QTextStream(file) << heading << endl << output << endl
                file.commit()

        self._pool.start(save)

    def _read_report(self, _path):
        file = QFile(self._report)
        if file.open(QFile.ReadOnly):
            self._output.setPlainText(QTextStream(file).readAll())
            self._status.setText(self.tr("Report saved"))
            file.close()


def main():
    """Show the report window, with an optional bounded smoke run."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", default=0, type=int)
    parser.add_argument("--catalog", type=Path)
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    translator = QTranslator()
    if options.catalog and translator.load(options.catalog):
        app.installTranslator(translator)
    window = JobWindow()
    window.show()
    window.run_job()
    if options.frames:
        timer = QTimer(window)
        remaining = options.frames

        def frame():
            nonlocal remaining
            window.repaint()
            remaining -= 1
            if remaining == 0:
                app.quit()

        timer.timeout.connect(frame)
        timer.start(20)
    try:
        return app.exec()
    finally:
        if window._process.state() != QProcess.NotRunning:
            window._process.close()
        window._pool.waitForDone()


if __name__ == "__main__":
    sys.exit(main())
