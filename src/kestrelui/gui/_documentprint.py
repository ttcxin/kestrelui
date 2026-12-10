"""Lay out and paint text documents on paged devices."""

from bisect import bisect_right
from contextlib import contextmanager

from kestrelui.core import QRectF, QSizeF, delete

from .painter import QPainter
from .textcursor import QTextDocumentFragment


def _copy_for_print(document, selection):
    from .textdocument import QTextDocument

    class PrintDocument(QTextDocument):
        def loadResource(self, kind, name):
            return document.loadResource(kind, name)

    clone = PrintDocument()
    clone.setDefaultFont(document.defaultFont())
    clone.setDefaultTextOption(document.defaultTextOption())
    clone.setDocumentMargin(document.documentMargin())
    clone.setIndentWidth(document.indentWidth())
    clone.setBaseUrl(document.baseUrl())
    clone._resources = document._resources.copy()
    clone._root_format = document._root_format
    clone.documentLayout()._handlers = document.documentLayout()._handlers.copy()
    clone._load(QTextDocumentFragment(selection)._blocks)
    return clone


@contextmanager
def _print_layout(document, selection, size):
    if selection is not None:
        clone = _copy_for_print(document, selection)
        try:
            clone.setPageSize(size)
            yield clone
        finally:
            delete(clone)
        return

    # Keep the original layout and its object handlers. An attached editor
    # can set the text width independently of the document's page size.
    layout = document.documentLayout()
    old_size, old_width = document._page_size, document._width
    reported = getattr(layout, "_reported_size", None), getattr(layout, "_reported_pages", None)

    def apply_size(page_size, text_width):
        document._page_size, document._width = page_size, text_width
        if hasattr(layout, "_invalidate_measurement"):
            layout._invalidate_measurement()
        else:
            layout.documentChanged(0, 0, document.characterCount())

    blocked_doc, blocked_layout = document.blockSignals(True), layout.blockSignals(True)
    try:
        apply_size(size, size.width())
        yield document
    finally:
        try:
            apply_size(old_size, old_width)
            if hasattr(layout, "_reported_size"):
                layout._reported_size, layout._reported_pages = reported
        finally:
            layout.blockSignals(blocked_layout)
            document.blockSignals(blocked_doc)


def print_document(document, printer, cursor=None):
    """Paint document pages and restore the source layout after the job."""
    from .printer import QPrinter

    if printer.paintingActive() or printer.width() <= 0 or printer.height() <= 0:
        return
    printer_range = printer.printRange() if isinstance(printer, QPrinter) else QPrinter.AllPages
    if cursor is not None and printer_range == QPrinter.Selection and not cursor.hasSelection():
        return
    selection = cursor if cursor is not None and printer_range == QPrinter.Selection else None
    scale = printer.resolution() / 96 if hasattr(printer, "resolution") else 1.
    width, height = printer.width() / scale, printer.height() / scale
    with _print_layout(document, selection, QSizeF(width, height)) as printable:
        first, last = 0, max(1, printable.pageCount())
        if printer_range == QPrinter.PageRange:
            first = max(0, printer.fromPage() - 1)
            last = min(last, printer.toPage() or last)
        elif printer_range == QPrinter.CurrentPage:
            if printer._preview_page:
                first = min(last, printer._preview_page) - 1
            elif cursor is not None:
                block = printable.findBlock(cursor.position())
                top = printable.documentLayout().blockBoundingRect(block).top()
                first = max(0, bisect_right(range(last), top, key=lambda page: page * height) - 1)
            last = first + 1
        if first >= last:
            return

        with QPainter(printer) as painter:
            if not painter.isActive():
                return
            for page in range(first, last):
                if page != first and not printer.newPage():
                    break
                y = page * height
                clip = QRectF(0, y, width, height)
                painter.save()
                try:
                    painter.scale(scale, scale)
                    painter.translate(0, -y)
                    painter.setClipRect(clip)
                    printable.drawContents(painter, clip)
                finally:
                    painter.restore()
