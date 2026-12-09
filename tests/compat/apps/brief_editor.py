"""Edit a short brief with inline formatting and a word counter."""

import argparse
import sys

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QColor, QFont, QKeySequence, QTextCharFormat, QTextCursor
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QAction, QApplication, QMainWindow, QTextEdit


class BriefEditor(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Brief editor")
        self.resize(590, 385)
        self.editor = QTextEdit()
        self.editor.setHtml("<h2>Site visit</h2><p>Bring maps and spare batteries.</p>")
        self.setCentralWidget(self.editor)
        tools = self.addToolBar("Formatting")
        self.bold = QAction("&Bold", self)
        self.italic = QAction("&Italic", self)
        self.emphasis = QAction("Accent", self)
        self.bold.setCheckable(True)
        self.italic.setCheckable(True)
        self.bold.setShortcut(QKeySequence.Bold)
        self.italic.setShortcut(QKeySequence.Italic)
        self.bold.triggered.connect(self.set_bold)
        self.italic.triggered.connect(self.set_italic)
        self.emphasis.triggered.connect(self.set_accent)
        for action in (self.bold, self.italic, self.emphasis):
            tools.addAction(action)
        self.editor.currentCharFormatChanged.connect(self.sync_actions)
        self.editor.textChanged.connect(self.refresh_status)
        self.refresh_status()

    def apply_format(self, formatting):
        cursor = self.editor.textCursor()
        if not cursor.hasSelection():
            cursor.select(QTextCursor.WordUnderCursor)
        cursor.mergeCharFormat(formatting)
        self.editor.mergeCurrentCharFormat(formatting)

    def set_bold(self, enabled):
        formatting = QTextCharFormat()
        formatting.setFontWeight(QFont.Bold if enabled else QFont.Normal)
        self.apply_format(formatting)

    def set_italic(self, enabled):
        formatting = QTextCharFormat()
        formatting.setFontItalic(enabled)
        self.apply_format(formatting)

    def set_accent(self):
        formatting = QTextCharFormat()
        formatting.setForeground(QColor("#23648d"))
        self.apply_format(formatting)

    def sync_actions(self, formatting):
        self.bold.setChecked(formatting.fontWeight() >= QFont.Bold)
        self.italic.setChecked(formatting.fontItalic())

    def refresh_status(self):
        count = len(self.editor.toPlainText().split())
        self.statusBar().showMessage(f"{count} words")


def build_window():
    return BriefEditor()


def exercise(window):
    window.editor.setFocus()
    window.editor.clear()
    QTest.keyClicks(window.editor, "Field notes")
    QTest.keyClick(window.editor, Qt.Key_A, Qt.ControlModifier)
    window.bold.trigger()
    window.italic.trigger()
    assert window.editor.textCursor().charFormat().fontWeight() == QFont.Bold
    assert window.editor.textCursor().charFormat().fontItalic()
    window.emphasis.trigger()
    assert window.editor.textCursor().charFormat().foreground().color().name() == "#23648d"
    assert window.statusBar().currentMessage() == "2 words"
    assert window.editor.toPlainText() == "Field notes"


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
