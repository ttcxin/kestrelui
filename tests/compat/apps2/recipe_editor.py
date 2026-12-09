"""Highlight multi-line recipe annotations and mark the active line."""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QTextCharFormat, QTextCursor, QTextFormat, QSyntaxHighlighter
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QLabel, QTextEdit, QVBoxLayout, QWidget


class AnnotationHighlighter(QSyntaxHighlighter):
    """Keep comment state until the closing delimiter appears."""

    def __init__(self, document):
        super().__init__(document)
        self.note = QTextCharFormat()
        self.note.setForeground(QColor("#754895"))

    def highlightBlock(self, text):
        inherited = self.previousBlockState() == 1
        start = 0 if inherited else text.find("[[")
        self.setCurrentBlockState(0)
        if start < 0:
            return
        end = text.find("]]", start if inherited else start + 2)
        if end < 0:
            self.setCurrentBlockState(1)
            end = len(text) - 2
        self.setFormat(start, end - start + 2, self.note)


class Window(QWidget):
    """Edit the recipe while highlighting the line containing the cursor."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Recipe annotations")
        self.editor = QTextEdit()
        self.editor.setPlainText("brine\n[[ chill overnight\nthen drain ]]\nroast")
        self.highlight = AnnotationHighlighter(self.editor.document())
        self.highlight.rehighlight()
        self.position = QLabel()
        self.editor.cursorPositionChanged.connect(self.paint_cursor_line)
        layout = QVBoxLayout(self)
        layout.addWidget(self.editor)
        layout.addWidget(self.position)
        self.paint_cursor_line()

    def paint_cursor_line(self):
        selection = QTextEdit.ExtraSelection()
        selection.cursor = self.editor.textCursor()
        selection.cursor.clearSelection()
        selection.format.setBackground(QColor("#ecd9a0"))
        selection.format.setProperty(QTextFormat.FullWidthSelection, True)
        self.editor.setExtraSelections([selection])
        self.position.setText(f"Line {selection.cursor.blockNumber() + 1}")


def exercise(window):
    """Navigate within the comment and inspect propagated highlight state."""
    doc = window.editor.document()
    opening = doc.findBlockByNumber(1)
    closing = doc.findBlockByNumber(2)
    assert opening.userState() == 1
    assert closing.userState() == 0
    assert closing.layout().formats()[0].length == len("then drain ]]")
    cursor = window.editor.textCursor()
    cursor.movePosition(QTextCursor.Start)
    window.editor.setTextCursor(cursor)
    QTest.keyClick(window.editor, Qt.Key_Down)
    assert window.position.text() == "Line 2"
    selection, = window.editor.extraSelections()
    assert selection.cursor.block() == opening
    assert selection.format.property(QTextFormat.FullWidthSelection)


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
