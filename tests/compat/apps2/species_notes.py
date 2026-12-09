"""Complete species names at the cursor without replacing surrounding notes."""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QTextCursor
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QCompleter, QLabel, QPushButton, QTextEdit, QVBoxLayout, QWidget


class SpeciesEdit(QTextEdit):
    """Connect a completer to the word under a rich-text editor's cursor."""

    def __init__(self):
        super().__init__()
        self.completer = QCompleter(["kingfisher", "kittiwake", "lapwing", "oystercatcher"], self)
        self.completer.setWidget(self)
        self.completer.activated[str].connect(self.insert_completion)

    def word_cursor(self):
        cursor = self.textCursor()
        cursor.select(QTextCursor.WordUnderCursor)
        return cursor

    def open_completion(self):
        prefix = self.word_cursor().selectedText()
        self.completer.setCompletionPrefix(prefix)
        popup = self.completer.popup()
        popup.setCurrentIndex(self.completer.completionModel().index(0, 0))
        rectangle = self.cursorRect()
        rectangle.setWidth(180)
        self.completer.complete(rectangle)

    def insert_completion(self, completion):
        cursor = self.word_cursor()
        cursor.insertText(completion)
        self.setTextCursor(cursor)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_F3:
            self.open_completion()
            event.accept()
            return
        super().keyPressEvent(event)


class Window(QWidget):
    """Record the supplied species and summarize the finished note."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Species notes")
        self.editor = SpeciesEdit()
        self.save = QPushButton("Record observation")
        self.saved = QLabel()
        self.save.clicked.connect(lambda: self.saved.setText(self.editor.toPlainText()))
        layout = QVBoxLayout(self)
        for widget in (self.editor, self.save, self.saved):
            layout.addWidget(widget)


def exercise(window):
    """Confirm the sole suggestion and record the observation."""
    QTest.keyClicks(window.editor, "Observed king")
    QTest.keyClick(window.editor, Qt.Key_F3)
    assert window.editor.completer.popup().isVisible()
    QTest.keyClick(window.editor, Qt.Key_Return)
    assert window.editor.toPlainText() == "Observed kingfisher"
    QTest.mouseClick(window.save, Qt.LeftButton)
    assert window.saved.text() == "Observed kingfisher"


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
