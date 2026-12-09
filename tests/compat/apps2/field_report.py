"""Build a field report from a table, a framed block, and a checklist."""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import (
    QColor, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument,
    QTextDocumentFragment, QTextFrameFormat, QTextListFormat,
)
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QLabel, QPushButton, QTextEdit, QVBoxLayout, QWidget


class Window(QWidget):
    """Assemble a report and preview it through an HTML round-trip."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Field report")
        self.editor = QTextEdit()
        self.make = QPushButton("Build report")
        self.summary = QLabel()
        self.make.clicked.connect(self.generate)
        layout = QVBoxLayout(self)
        for widget in (self.editor, self.make, self.summary):
            layout.addWidget(widget)

    def generate(self):
        """Create each part of the report as an editable document structure."""
        self.editor.clear()
        cursor = self.editor.textCursor()
        accent = QTextCharFormat()
        accent.setForeground(QColor("#245987"))
        heading = QTextBlockFormat()
        heading.setAlignment(Qt.AlignHCenter)
        cursor.setBlockFormat(heading)
        cursor.insertText("Sampling report", accent)
        cursor.insertBlock(QTextBlockFormat())
        table = cursor.insertTable(2, 2)
        for row, column, text in ((0, 0, "Soil"), (0, 1, "pH"),
                                  (1, 0, "Silt"), (1, 1, "6.7")):
            table.cellAt(row, column).firstCursorPosition().insertText(text)
        cursor.movePosition(QTextCursor.End)
        frame_format = QTextFrameFormat()
        frame_format.setBorder(1)
        frame = cursor.insertFrame(frame_format)
        checklist = frame.firstCursorPosition()
        checklist.createList(QTextListFormat.ListDisc)
        checklist.insertText("Seal sample")
        checklist.insertBlock()
        checklist.insertText("Record depth")
        self.summary.setText(f"{table.rows()} samples and headings")


def exercise(window):
    """Verify the rich structures and the exported HTML's visible text."""
    QTest.mouseClick(window.make, Qt.LeftButton)
    document = window.editor.document()
    assert document.firstBlock().blockFormat().alignment() == Qt.AlignHCenter
    frames = document.rootFrame().childFrames()
    assert len(frames) == 2
    assert frames[0].cellAt(1, 1).firstCursorPosition().block().text() == "6.7"
    assert frames[1].firstCursorPosition().currentList().count() == 2
    assert window.summary.text() == "2 samples and headings"
    fragment = QTextDocumentFragment(document)
    restored = QTextDocument()
    restored.setHtml(fragment.toHtml())
    for phrase in ("Sampling report", "Silt", "6.7", "Seal sample", "Record depth"):
        assert phrase in restored.toPlainText()
    assert "<table" in restored.toHtml()
    assert "<ul" in restored.toHtml()


def main():
    """Launch the tool and optionally run its headless interaction script."""
    import argparse
    import sys

    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options, qt_options = parser.parse_known_args()
    app = QApplication([sys.argv[0], *qt_options])
    window = Window()
    window.resize(520, 360)
    window.show()
    if options.frames:
        QTest.qWait(10)
        exercise(window)
        remaining = options.frames
        clock = QTimer(window)

        def finish_frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                clock.stop()
                window.close()
                app.quit()

        clock.timeout.connect(finish_frame)
        clock.start(1)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
