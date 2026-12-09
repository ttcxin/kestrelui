#!/usr/bin/env python3
"""Edit lists and tables, add images and export a rich text document."""

from argparse import ArgumentParser
from functools import partial
from pathlib import Path
from sys import argv

from kiteui.core import QTimer, Qt
from kiteui.gui import QFont, QImage, QPdfWriter, QTextDocumentWriter, QTextListFormat, QTextTableFormat
from kiteui.widgets import QApplication, QFileDialog, QMainWindow, QMessageBox, QTextEdit


SAMPLE = """<h2>Project notes</h2>
<p>Format this document, add a table or insert a picture from disk.</p>
<ul><li>Gather material</li><li>Review the draft</li></ul>
<table border="1" cellpadding="7" width="90%">
<thead><tr><th>Milestone</th><th>Owner</th><th>Status</th></tr></thead>
<tbody><tr><td>Draft</td><td>Sam</td><td>In progress</td></tr>
<tr><td>Review</td><td>Jo</td><td>Scheduled</td></tr></tbody></table>"""


class RichTextEditor(QMainWindow):
    """A document editor with formatting, insertion and export actions."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Rich Text Editor")
        self.editor = QTextEdit(SAMPLE, self)
        self.setCentralWidget(self.editor)
        self.resize(820, 540)

        toolbar = self.addToolBar("Formatting")
        toolbar.addAction("Bold", self._bold)
        toolbar.addAction("Italic", self._italic)
        toolbar.addAction("Underline", self._underline)
        toolbar.addSeparator()
        toolbar.addAction("Bullets", lambda: self._list(QTextListFormat.ListDisc))
        toolbar.addAction("Numbering", lambda: self._list(QTextListFormat.ListDecimal))
        toolbar.addAction("Table", self._table)
        toolbar.addAction("Image", self._image)
        toolbar.addSeparator()
        for label, flag in (("Left", Qt.AlignLeft), ("Center", Qt.AlignHCenter), ("Right", Qt.AlignRight)):
            toolbar.addAction(label, partial(self.editor.setAlignment, flag))

        export = self.menuBar().addMenu("&Export")
        export.addAction("&HTML…", lambda: self._export("html", "HTML (*.html)"))
        export.addAction("&Markdown…", lambda: self._export("md", "Markdown (*.md)"))
        export.addAction("&PDF…", lambda: self._export("pdf", "PDF (*.pdf)"))

    def _bold(self):
        current = self.editor.fontWeight()
        self.editor.setFontWeight(QFont.Normal if current >= QFont.Bold else QFont.Bold)

    def _italic(self):
        self.editor.setFontItalic(not self.editor.fontItalic())

    def _underline(self):
        self.editor.setFontUnderline(not self.editor.fontUnderline())

    def _list(self, style):
        cursor = self.editor.textCursor()
        cursor.createList(style)
        self.editor.setTextCursor(cursor)

    def _table(self):
        fmt = QTextTableFormat()
        fmt.setCellPadding(6)
        cursor = self.editor.textCursor()
        cursor.insertTable(3, 3, fmt)
        self.editor.setTextCursor(cursor)

    def _image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Insert Image", "", "Images (*.png *.jpg *.jpeg *.webp)")
        if path:
            image = QImage(path)
            if image.isNull():
                QMessageBox.warning(self, "Insert Image", "The selected file could not be decoded.")
                return
            cursor = self.editor.textCursor()
            cursor.insertImage(image, Path(path).resolve().as_uri())
            self.editor.setTextCursor(cursor)

    def _export(self, suffix, file_filter):
        path, _ = QFileDialog.getSaveFileName(self, "Export Document", f"document.{suffix}", file_filter)
        if path:
            self.exportDocument(path, suffix)

    def exportDocument(self, path, format):
        """Write the current document in the selected export format."""
        if format == "pdf":
            self.editor.document().print_(QPdfWriter(str(path)))
        elif not QTextDocumentWriter(str(path), format).write(self.editor.document()):
            QMessageBox.warning(self, "Export Document", "The document could not be written.")


def main(args=None):
    """Show the editor and optionally exit after a bounded event-loop run."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int)
    options = parser.parse_args(args)
    app = QApplication(argv[:1])
    window = RichTextEditor()
    window.show()
    if options.frames is not None:
        remaining = max(1, options.frames)
        timer = QTimer(window)

        def tick():
            nonlocal remaining
            remaining -= 1
            window.update()
            if not remaining:
                timer.stop()
                app.quit()

        timer.timeout.connect(tick)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
