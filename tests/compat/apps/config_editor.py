"""Edit a key/value configuration file with syntax and line feedback."""

import argparse
import re
import sys

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel, QPlainTextEdit, QVBoxLayout, QWidget


class ConfigHighlighter(QSyntaxHighlighter):
    key = re.compile(r"^\s*([\w.-]+)\s*=")
    section = re.compile(r"^\s*\[[^\]]+\]")

    def __init__(self, document):
        super().__init__(document)
        self.key_style = QTextCharFormat()
        self.key_style.setFontWeight(QFont.Bold)
        self.section_style = QTextCharFormat()
        self.section_style.setForeground(QColor("#466fa6"))
        self.comment_style = QTextCharFormat()
        self.comment_style.setForeground(QColor("#4a8059"))
        self.comment_style.setFontItalic(True)

    def highlightBlock(self, text):
        if section := self.section.match(text):
            self.setFormat(section.start(), len(section.group()), self.section_style)
        elif key := self.key.match(text):
            self.setFormat(key.start(1), len(key.group(1)), self.key_style)
        comment = text.find("#")
        if comment >= 0:
            self.setFormat(comment, len(text) - comment, self.comment_style)


class ConfigEditor(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Configuration scratchpad")
        self.resize(515, 355)
        layout = QVBoxLayout(self)
        self.editor = QPlainTextEdit()
        self.editor.setFont(QFont("monospace", 11))
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.highlighter = ConfigHighlighter(self.editor.document())
        self.editor.setPlainText("[capture]\nrate = 12\n# Frames per second\npath = /output")
        self.info = QLabel()
        self.editor.cursorPositionChanged.connect(self.update_info)
        self.editor.blockCountChanged.connect(self.update_info)
        layout.addWidget(self.editor)
        layout.addWidget(self.info)
        self.update_info()

    def update_info(self):
        cursor = self.editor.textCursor()
        self.info.setText(f"Line {cursor.blockNumber() + 1} of {self.editor.blockCount()}"
                          f" · Column {cursor.positionInBlock() + 1}")


def build_window():
    return ConfigEditor()


def exercise(window):
    window.editor.setFocus()
    QTest.keyClick(window.editor, Qt.Key_End, Qt.ControlModifier)
    QTest.keyClick(window.editor, Qt.Key_Return)
    QTest.keyClicks(window.editor, "buffer = 256")
    window.highlighter.rehighlight()
    assert window.editor.blockCount() == 5
    assert window.info.text() == "Line 5 of 5 · Column 13"
    formats = window.editor.document().lastBlock().layout().formats()
    assert formats[0].start == 0 and formats[0].length == 6
    assert formats[0].format.fontWeight() == QFont.Bold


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
