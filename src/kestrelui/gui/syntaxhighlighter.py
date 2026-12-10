"""Incremental, non-destructive highlighting of document paragraphs."""

from weakref import ref

from kestrelui.core._dispatch import _signal
from kestrelui.core import QObject

from ._textdoc_blocks import Run, coalesce
from .color import QColor
from .font import QFont
from .textblock import QTextBlock
from .textdocument import QTextDocument
from .textformat import QTextCharFormat


class QSyntaxHighlighter(QObject):
    """Apply display-only formatting and carry lexical state across paragraphs."""

    def __init__(self, parent=None):
        document = parent if isinstance(parent, QTextDocument) else (
            parent.document() if parent is not None and hasattr(parent, "document") else None)
        super().__init__(parent)
        self._document = None
        self._record = None
        self.__block_formats = []
        self._previous = -1
        self._attachment = ref(self)
        if document is not None:
            # The constructor may run before subclass attributes are initialized.
            self._attach(document)
            from kestrelui.core import QCoreApplication, QTimer
            if QCoreApplication.instance() is not None:
                QTimer.singleShot(0, lambda: self._initial(document))

    def _initial(self, document):
        if self._document is document and self._pending:
            type(self).rehighlight(self)

    def _attach(self, document):
        self._document = document
        self._pending = document is not None
        if document is not None:
            document._highlighters.append(self._attachment)

    def document(self):
        """Return the document currently being highlighted."""
        return self._document

    def setDocument(self, document):
        """Detach from the previous document and highlight a new one."""
        if document is self._document:
            return
        old = self._document
        if old is not None:
            old._highlighters.remove(self._attachment)
            for record in old._records:
                record.highlight = ()
                record.state = -1
            old.documentLayout()._invalidate()
        self._attach(document)
        if document is not None:
            type(self).rehighlight(self)

    def _destroy(self):
        if self._document is not None and not self._document._destroying:
            type(self).setDocument(self, None)
        super()._destroy()

    def highlightBlock(self, text):
        """Override to color a paragraph and assign its outgoing state."""

    def rehighlight(self):
        """Run highlighting on every paragraph."""
        if self._document is not None:
            self._pending = False
            self._changed(0, self._document.blockCount())
            _signal(self._document.documentLayout(), "update").emit()

    def rehighlightBlock(self, block):
        """Rehighlight a paragraph and propagate any outgoing state change."""
        if block.isValid() and block.document() is self._document:
            self._changed(block.blockNumber(), 1)
            _signal(self._document.documentLayout(), "update").emit()

    def _changed(self, first, count, old_boundary_state=None):
        if self._record is not None or self._document is None:
            return
        records = self._document._records
        if self._pending:
            first, count = 0, len(records)
            old_boundary_state = None
            self._pending = False
        last = min(len(records), first + max(1, count))
        for index in range(first, len(records)):
            record = records[index]
            previous_state = record.state
            previous_highlight = record.highlight
            self._previous = records[index - 1].state if index else -1
            self._record = record
            record.state = -1
            self.__block_formats = [None] * len(record.data.text)
            try:
                type(self).highlightBlock(self, record.data.text)
                ranges = []
                start = 0
                active = None
                for offset, fmt in enumerate(self.__block_formats):
                    if fmt != active:
                        if active is not None:
                            ranges.append(Run(start, offset, active))
                        start, active = offset, fmt
                if active is not None:
                    ranges.append(Run(start, len(self.__block_formats), active))
                record.highlight = coalesce(ranges)
            except BaseException:
                record.state = previous_state
                record.highlight = previous_highlight
                raise
            finally:
                self._record = None
                self.__block_formats = []
            if index + 1 == last and old_boundary_state is not None:
                previous_state = old_boundary_state
            if index + 1 >= last and record.state == previous_state:
                break
        self._document.documentLayout()._invalidate_measurement()

    def setFormat(self, start, count, format):
        """Assign a format, color or font to a range in the active paragraph."""
        if self._record is None:
            return
        fmt = QTextCharFormat(format) if isinstance(format, QTextCharFormat) else QTextCharFormat()
        if isinstance(format, QFont):
            fmt.setFont(format)
        elif not isinstance(format, QTextCharFormat):
            fmt.setForeground(QColor(format))
        lo, hi = max(0, start), min(len(self.__block_formats), start + count)
        if hi > lo:
            self.__block_formats[lo:hi] = [fmt] * (hi - lo)

    def format(self, pos):
        """Return the display format assigned at pos by this highlight pass."""
        return QTextCharFormat(self.__block_formats[pos] if 0 <= pos < len(self.__block_formats) else None)

    def previousBlockState(self):
        """Return the preceding paragraph's last recorded state."""
        return self._previous if self._record is not None else -1

    def currentBlockState(self):
        """Return the state assigned to the active paragraph."""
        return self._record.state if self._record is not None else -1

    def setCurrentBlockState(self, state):
        """Assign the outgoing state of the active paragraph."""
        if self._record is not None:
            self._record.state = int(state)

    def currentBlock(self):
        """Return the paragraph handle for the active highlight pass."""
        return QTextBlock(self._document, self._record)
