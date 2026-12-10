"""Edit a document, preview its pages, print it, or save a PDF."""

from argparse import ArgumentParser
from pathlib import Path
from sys import argv

from kestrelui.QtCore import QMarginsF, QTimer, delete
from kestrelui.QtPrintSupport import QPrintDialog, QPrinter, QPrintPreviewDialog
from kestrelui.QtWidgets import QApplication, QFileDialog, QMainWindow, QPlainTextEdit


_SAMPLE = """Field notes

Use File → Print Preview to see how the document fits on paper.
Change the orientation or margins in Page Setup, or compare facing pages.

"""


def _build_window():
    window = QMainWindow()
    window.setWindowTitle("Print Preview Example")
    window.resize(720, 500)
    editor = QPlainTextEdit(window)
    editor.setPlainText(_SAMPLE + "\n".join(f"{number:03d}   Observation and follow-up"
                                            for number in range(1, 151)))
    window.setCentralWidget(editor)
    printer = QPrinter()
    printer.setDocName("Field notes")
    printer.setCreator("KestrelUI Print Preview Example")
    printer.setPageMargins(QMarginsF(15, 15, 15, 15), QPrinter.Millimeter)

    def preview():
        dialog = QPrintPreviewDialog(printer, window)
        dialog.paintRequested.connect(editor.print_)
        try:
            dialog.exec()
        finally:
            delete(dialog)

    def print_document():
        dialog = QPrintDialog(printer, window)
        dialog.setOption(dialog.PrintSelection, editor.textCursor().hasSelection())
        try:
            if dialog.exec() == dialog.Accepted:
                editor.print_(printer)
        finally:
            delete(dialog)

    def export():
        filename, _ = QFileDialog.getSaveFileName(window, "Export PDF", "Field notes.pdf", "PDF (*.pdf)")
        if filename:
            output = QPrinter()
            output.setPageLayout(printer.pageLayout())
            output.setDocName(printer.docName())
            output.setCreator(printer.creator())
            path = Path(filename)
            output.setOutputFileName(path if path.suffix else path.with_suffix(".pdf"))
            output.setOutputFormat(QPrinter.PdfFormat)
            editor.print_(output)

    file_menu = window.menuBar().addMenu("&File")
    file_menu.addAction("Print Pre&view…", preview)
    file_menu.addAction("&Print…", print_document)
    file_menu.addAction("&Export PDF…", export)
    return window, editor


def main():
    """Run the example or close it after a fixed number of smoke-test frames."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    app = QApplication(argv[:1])
    try:
        window, editor = _build_window()
        if options.frames:
            timer = QTimer(window)
            remaining = options.frames

            def render_frame():
                nonlocal remaining
                editor.viewport().repaint()
                remaining -= 1
                if remaining <= 0:
                    timer.stop()
                    window.close()

            timer.timeout.connect(render_frame)
            timer.start(16)
        window.show()
        return app.exec()
    finally:
        delete(app)


if __name__ == "__main__":
    raise SystemExit(main())
