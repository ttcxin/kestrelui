#!/usr/bin/env python3
"""Edit Python with incremental highlighting and a line-number gutter."""

from argparse import ArgumentParser
import keyword
import re
from sys import argv

from kestrelui.core import QRect, QRegularExpression, Qt, QTimer, delete
from kestrelui.gui import (
    QFont, QPainter, QPalette, QSyntaxHighlighter, QTextFormat,
)
from kestrelui.gui.tokens import tokenColor
from kestrelui.widgets import QApplication, QPlainTextEdit, QTextEdit, QWidget


SAMPLE = '''from pathlib import Path


def show_files(folder: Path):
    """Print the files in a directory.

    Names are sorted so the output is repeatable.
    """
    for item in sorted(folder.iterdir()):
        if item.is_file():
            print(f"File: {item.name}")


if __name__ == "__main__":
    show_files(Path("."))'''


_TOKEN = QRegularExpression(r'''(?<triple>"""|\x27\x27\x27)|(?<quote>"|')|(?<comment>#)|(?<word>\b\w+\b)''')


class PythonHighlighter(QSyntaxHighlighter):
    """Color Python keywords, strings and comments in an editable buffer."""

    def __init__(self, document, palette):
        super().__init__(document)
        dark = palette.color(QPalette.Window).lightness() < 128
        self._keyword = palette.color(QPalette.Link)
        self._string = tokenColor("success", dark)
        self._comment = palette.color(QPalette.PlaceholderText)
        self.rehighlight()

    def highlightBlock(self, text):
        """Highlight tokens while carrying a multiline string state forward."""
        triple_quotes = ('"""', "'''")
        previous = self.previousBlockState()
        start = 0
        if previous in (1, 2):
            end = self._closing_quote(text, triple_quotes[previous - 1], 0)
            if end < 0:
                self.setFormat(0, len(text), self._string)
                self.setCurrentBlockState(previous)
                return
            start = end
            self.setFormat(0, end, self._string)
        self.setCurrentBlockState(0)
        while (token := _TOKEN.match(text, start)).hasMatch():
            start = token.capturedEnd()
            token_start = token.capturedStart()
            if token.captured("comment"):
                self.setFormat(token_start, len(text) - token_start, self._comment)
                break
            triple = token.captured("triple")
            if quote := triple or token.captured("quote"):
                end = self._closing_quote(text, quote, start)
                if end < 0:
                    self.setFormat(token_start, len(text) - token_start, self._string)
                    if triple:
                        self.setCurrentBlockState(triple_quotes.index(quote) + 1)
                    break
                self.setFormat(token_start, end - token_start, self._string)
                start = end
            elif keyword.iskeyword(token.captured()) or keyword.issoftkeyword(token.captured()):
                self.setFormat(token_start, token.capturedLength(), self._keyword)

    @staticmethod
    def _closing_quote(text, quote, start):
        for match in re.finditer(re.escape(quote), text[start:]):
            end = start + match.start()
            escapes = len(text[:end]) - len(text[:end].rstrip("\\"))
            if escapes % 2 == 0:
                return end + len(quote)
        return -1


class _LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self._editor = editor

    def paintEvent(self, event):
        """Paint visible line numbers using the editor's block geometry."""
        editor = self._editor
        block = editor.firstVisibleBlock()
        offset = editor.contentOffset()
        palette = self.palette()
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), palette.brush(QPalette.Window))
            painter.setPen(palette.color(QPalette.PlaceholderText))
            while block.isValid():
                bounds = editor.blockBoundingGeometry(block).translated(offset)
                top = round(bounds.top())
                if top >= self.height():
                    break
                if block.isVisible() and bounds.bottom() > 0:
                    number = str(block.blockNumber() + 1)
                    height = min(round(bounds.height()), editor.fontMetrics().lineSpacing() + 4)
                    painter.drawText(QRect(0, top, self.width() - 8, height), Qt.AlignRight | Qt.AlignVCenter, number)
                block = block.next()


class CodeEditor(QPlainTextEdit):
    """Show a line-number gutter and highlight the caret's current line."""

    def __init__(self, parent=None):
        super().__init__(parent)
        font = QFont(self.font())
        font.setFamily("monospace")
        self.setFont(font)
        self.setLineWrapMode(self.NoWrap)
        self._numbers = _LineNumberArea(self)
        self.blockCountChanged.connect(self._update_gutter_width)
        self.updateRequest.connect(self._update_gutter)
        self.cursorPositionChanged.connect(self._highlight_line)
        self._update_gutter_width()
        self._highlight_line()
        self._highlighter = PythonHighlighter(self.document(), self.palette())

    def _update_gutter_width(self, *_):
        digits = len(str(self.blockCount()))
        width = 16 + self.fontMetrics().horizontalAdvance("9" * digits)
        self.setViewportMargins(width, 0, 0, 0)
        self._position_gutter()

    def _position_gutter(self):
        rect = self.viewport().geometry()
        width = self.viewportMargins().left()
        self._numbers.setGeometry(rect.x() - width, rect.y(), width, rect.height())

    def _update_gutter(self, rect, dy):
        self._position_gutter()
        if dy:
            self._numbers.scroll(0, dy)
        else:
            self._numbers.update()

    def _highlight_line(self):
        selection = QTextEdit.ExtraSelection()
        selection.cursor = self.textCursor()
        selection.cursor.clearSelection()
        palette = self.palette()
        dark = palette.color(QPalette.Window).lightness() < 128
        selection.format.setBackground(tokenColor("accent-soft", dark))
        selection.format.setProperty(QTextFormat.FullWidthSelection, True)
        self.setExtraSelections([selection])


def main(args=None):
    """Run the code editor, with a timed exit for offscreen smoke tests."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args(args)
    if options.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([argv[0]])
    try:
        editor = CodeEditor()
        editor.setWindowTitle("Kestrel Python editor")
        editor.resize(650, 390)
        editor.setPlainText(SAMPLE)
        editor.show()
        if options.frames:
            timer = QTimer(editor)
            remaining = options.frames

            def frame():
                nonlocal remaining
                editor.viewport().repaint()
                remaining -= 1
                if remaining == 0:
                    app.quit()

            timer.timeout.connect(frame)
            timer.start(16)
        return app.exec()
    finally:
        delete(app)


if __name__ == "__main__":
    raise SystemExit(main())
