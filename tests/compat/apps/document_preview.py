"""Open a text document with a non-native chooser and inspect it in a splitter."""

import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFileDialog, QLabel, QMainWindow,
    QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget,
)


class DocumentPreview(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Document preview")
        self.resize(650, 365)
        self.splitter = QSplitter(Qt.Horizontal)
        details = QWidget()
        stack = QVBoxLayout(details)
        self.filename = QLabel("No file open")
        self.filename.setWordWrap(True)
        self.summary = QLabel()
        self.open_button = QPushButton("&Open document")
        self.open_button.clicked.connect(self.choose_file)
        for widget in (self.filename, self.summary, self.open_button):
            stack.addWidget(widget)
        stack.addStretch()
        self.body = QPlainTextEdit()
        self.body.setReadOnly(True)
        self.splitter.addWidget(details)
        self.splitter.addWidget(self.body)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([210, 440])
        self.setCentralWidget(self.splitter)
        self.folder = Path.cwd()
        self.dialog = None

    def choose_file(self):
        self.dialog = QFileDialog(self, "Open plain text", str(self.folder))
        self.dialog.setOption(QFileDialog.DontUseNativeDialog, True)
        self.dialog.setFileMode(QFileDialog.ExistingFile)
        self.dialog.setNameFilters(["Text (*.txt)", "All files (*)"])
        self.dialog.fileSelected.connect(self.show_document)
        self.dialog.open()

    def show_document(self, filename):
        path = Path(filename)
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            self.summary.setText(str(error))
            return
        self.folder = path.parent
        self.filename.setText(path.name)
        self.summary.setText(f"{len(content.splitlines())} lines")
        self.body.setPlainText(content)


def build_window():
    return DocumentPreview()


def exercise(window):
    with TemporaryDirectory(prefix="document-preview-") as directory:
        path = Path(directory) / "inspection.txt"
        path.write_text("Clear access\nCheck north stairs\n", encoding="utf-8")
        window.folder = path.parent
        QTest.mouseClick(window.open_button, Qt.LeftButton)
        assert window.dialog.testOption(QFileDialog.DontUseNativeDialog)
        window.dialog.selectFile(str(path))
        box = window.dialog.findChild(QDialogButtonBox)
        QTest.mouseClick(box.button(QDialogButtonBox.Open), Qt.LeftButton)
        assert window.dialog.result() == QDialog.Accepted
        assert window.filename.text() == "inspection.txt"
        assert window.summary.text() == "2 lines"
        assert "Check north stairs" in window.body.toPlainText()
    assert window.splitter.count() == 2 and all(window.splitter.sizes())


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
