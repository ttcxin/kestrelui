#!/usr/bin/env python3
"""Edit lists and tables, add images and export a rich text document."""

from argparse import ArgumentParser
from functools import partial
from pathlib import Path
from sys import argv

from kestrelui.core import QSize, QTimer, Qt
from kestrelui.gui import QFont, QIcon, QImage, QPalette, QPdfWriter, QTextDocumentWriter, QTextListFormat, QTextTableFormat
from kestrelui.widgets import QApplication, QFileDialog, QFrame, QMainWindow, QMessageBox, QTextEdit


ICONS = Path(__file__).resolve().with_name("rich_text_icons")
SAMPLE = """<h1 style="font-size:34px; margin-bottom:10px">Project notes</h1>
<p style="margin-bottom:12px"><strong>Release checklist.</strong> The first draft is ready for an
<em>internal review</em>. Use the <a href="https://example.org/style-guide">editorial guide</a>
to check headings, captions, and links before sending the proof.</p>
<h2 style="font-size:21px; margin-top:10px; margin-bottom:6px">In this draft</h2>
<ul><li>Survey highlights and field observations</li><li>Photo captions and location index</li>
<li>Source notes and acknowledgements</li></ul>
<h2 style="font-size:21px; margin-top:10px; margin-bottom:6px">Review sequence</h2>
<ol><li>Confirm figures against the measurement log.</li><li>Check names, dates, and links.</li>
<li>Export the approved proof for distribution.</li></ol>
<h2 style="font-size:21px; margin-top:10px; margin-bottom:8px">Milestones</h2>
<table cellspacing="0" cellpadding="6" width="100%"
       style="border-collapse:collapse; border:1px solid {border}">
<thead><tr><th style="background-color:{header}"><strong>Milestone</strong></th>
<th style="background-color:{header}"><strong>Owner</strong></th>
<th style="background-color:{header}"><strong>Status</strong></th></tr></thead>
<tbody><tr><td>First draft</td><td>Sam</td><td>Ready</td></tr>
<tr><td>Internal review</td><td>Jo</td><td>In progress</td></tr>
<tr><td>Final proof</td><td>Rae</td><td>Scheduled</td></tr></tbody></table>"""


class RichTextEditor(QMainWindow):
    """A document editor with formatting, insertion and export actions."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Rich Text Editor")
        self.editor = QTextEdit(self)
        self.editor.setFrameShape(QFrame.NoFrame)
        document = self.editor.document()
        document.setDocumentMargin(24)
        font = document.defaultFont()
        font.setPixelSize(16)
        document.setDefaultFont(font)
        palette = self.editor.palette()
        self.editor.setHtml(SAMPLE.format(border=palette.color(QPalette.Mid).name(),
                                          header=palette.color(QPalette.AlternateBase).name()))
        self.setCentralWidget(self.editor)
        self.resize(1100, 708)

        toolbar = self.addToolBar("Formatting")
        toolbar.setIconSize(QSize(16, 16))
        toolbar.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self._bold = self._tool(toolbar, "bold", "Bold", self._set_bold, checkable=True)
        self._italic = self._tool(toolbar, "italic", "Italic", self.editor.setFontItalic, checkable=True)
        self._underline = self._tool(toolbar, "underline", "Underline", self.editor.setFontUnderline, checkable=True)
        toolbar.addSeparator()
        self._alignment_actions = {}
        for icon, label, flag in (
            ("left", "Align left", Qt.AlignLeft),
            ("center", "Align center", Qt.AlignHCenter),
            ("right", "Align right", Qt.AlignRight),
        ):
            self._alignment_actions[flag] = self._tool(
                toolbar, icon, label, partial(self._align, flag), checkable=True,
            )
        toolbar.addSeparator()
        self._tool(toolbar, "bullets", "Bulleted list", lambda: self._list(QTextListFormat.ListDisc))
        self._tool(toolbar, "numbering", "Numbered list", lambda: self._list(QTextListFormat.ListDecimal))
        toolbar.addSeparator()
        self._tool(toolbar, "table", "Insert table", self._table)
        self._tool(toolbar, "image", "Insert image", self._image)
        self.editor.currentCharFormatChanged.connect(self._sync_toolbar)
        self.editor.cursorPositionChanged.connect(self._sync_toolbar)
        self.editor.textChanged.connect(self._sync_toolbar)
        self._sync_toolbar()

        export = self.menuBar().addMenu("&Export")
        export.addAction("&HTML…", lambda: self._export("html", "HTML (*.html)"))
        export.addAction("&Markdown…", lambda: self._export("md", "Markdown (*.md)"))
        export.addAction("&PDF…", lambda: self._export("pdf", "PDF (*.pdf)"))

    @staticmethod
    def _tool(toolbar, icon, label, slot, *, checkable=False):
        action = toolbar.addAction(QIcon(str(ICONS / f"{icon}.svg")), label)
        action.setToolTip(label)
        action.setCheckable(checkable)
        action.triggered.connect(slot)
        return action

    def _set_bold(self, checked):
        self.editor.setFontWeight(QFont.Bold if checked else QFont.Normal)

    def _align(self, alignment):
        self.editor.setAlignment(alignment)
        self._sync_toolbar()

    def _sync_toolbar(self):
        self._bold.setChecked(self.editor.fontWeight() >= QFont.Bold)
        self._italic.setChecked(self.editor.fontItalic())
        self._underline.setChecked(self.editor.fontUnderline())
        alignment = self.editor.alignment() & Qt.AlignHorizontal_Mask
        for flag, action in self._alignment_actions.items():
            action.setChecked(alignment == flag)

    def _list(self, style):
        cursor = self.editor.textCursor()
        cursor.createList(style)
        self.editor.setTextCursor(cursor)

    def _table(self):
        fmt = QTextTableFormat()
        fmt.setBorder(1)
        fmt.setBorderCollapse(True)
        fmt.setCellPadding(6)
        fmt.setCellSpacing(0)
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
