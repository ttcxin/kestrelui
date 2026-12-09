"""Prepare an independent document layout for a paged paint device."""

from bisect import bisect_right
from contextlib import contextmanager
from math import ceil

from kiteui.core import QRectF, QSizeF, delete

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
    if selection is None:
        clone._load([record.data for record in document._records])
        for record, original in zip(clone._records, document._records):
            record.visible, record.highlight = original.visible, original.highlight
    else:
        clone._load(QTextDocumentFragment(selection)._blocks)
    return clone


def _continuous_pages(document, height):
    """Find page breaks between lines in the continuous paragraph layout."""
    layout = document.documentLayout()
    margin = document.documentMargin()
    span = height - 2 * margin
    if span <= 0 or not hasattr(layout, "_geometry"):
        return [i * height for i in range(max(1, ceil(document.size().height() / height)))]
    width = layout._width()
    starts = [0.]
    y = margin
    for record in document._records:
        if not record.visible:
            continue
        geometry = layout._geometry(record, width)
        for top, bottom in zip(geometry.tops, geometry.tops[1:]):
            start = y + geometry.top + top
            end = y + geometry.top + bottom
            origin = starts[-1]
            if end > origin + height - margin and start > origin + margin:
                starts.append(start - margin)
            # A replacement object can exceed a sheet. Advance by a sheet
            # at a time so its remaining content is still printed.
            while end > starts[-1] + height - margin and end - start > span:
                starts.append(starts[-1] + span)
        y += geometry.height
    return starts


@contextmanager
def _print_layout(document, selection, size):
    layout = document.documentLayout()
    uses_pages = (hasattr(document, "pageSize") and hasattr(document, "setPageSize")
                  and (hasattr(document, "pageCount") or hasattr(layout, "pageCount")))
    if uses_pages and selection is None:
        # Use the actual layout so structured pages retain their registered
        # object handlers, resources, and repeated headers.
        previous = document.pageSize()
        blocked_doc, blocked_layout = document.blockSignals(True), layout.blockSignals(True)
        try:
            document.setPageSize(size)
            count = document.pageCount() if hasattr(document, "pageCount") else layout.pageCount()
            yield document, [index * size.height() for index in range(max(1, count))], True
        finally:
            try:
                document.setPageSize(previous)
            finally:
                layout.blockSignals(blocked_layout)
                document.blockSignals(blocked_doc)
        return

    clone = _copy_for_print(document, selection)
    try:
        clone.setTextWidth(size.width())
        yield clone, _continuous_pages(clone, size.height()), False
    finally:
        delete(clone)


def print_document(document, printer, cursor=None):
    """Paint document pages and restore the source layout after the job."""
    from .printer import QPrinter

    if printer.paintingActive() or printer.width() <= 0 or printer.height() <= 0:
        return
    printer_range = printer.printRange() if isinstance(printer, QPrinter) else QPrinter.AllPages
    if cursor is not None and printer_range == QPrinter.Selection and not cursor.hasSelection():
        return
    selection = cursor if cursor is not None and printer_range == QPrinter.Selection else None
    scale = printer.resolution() / 96
    width, height = printer.width() / scale, printer.height() / scale
    with _print_layout(document, selection, QSizeF(width, height)) as (printable, starts, paginated):
        first, last = 0, len(starts)
        if printer_range == QPrinter.PageRange:
            first = max(0, printer.fromPage() - 1)
            last = min(last, printer.toPage() or last)
        elif printer_range == QPrinter.CurrentPage:
            if printer._preview_page:
                first = min(last, printer._preview_page) - 1
            elif cursor is not None:
                block = printable.findBlock(cursor.position())
                top = printable.documentLayout().blockBoundingRect(block).top()
                first = max(0, bisect_right(starts, top) - 1)
            last = first + 1
        if first >= last:
            return

        with QPainter(printer) as painter:
            if not painter.isActive():
                return
            for page in range(first, last):
                if page != first and not printer.newPage():
                    break
                y = starts[page]
                margin = 0 if paginated else printable.documentMargin()
                top = y + margin
                bottom = y + height
                if not paginated and page + 1 < len(starts):
                    bottom = min(bottom, starts[page + 1] + margin)
                painter.save()
                try:
                    painter.scale(scale, scale)
                    painter.translate(0, -y)
                    painter.setClipRect(QRectF(0, top, width, bottom - top))
                    printable.drawContents(painter, QRectF(0, top, width, bottom - top))
                finally:
                    painter.restore()
