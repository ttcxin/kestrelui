"""Editable paragraphs, range-based undo, resources and document queries."""

from dataclasses import dataclass, replace
from enum import IntEnum, IntFlag
import re
from urllib.parse import urljoin

from kiteui.core import QObject, Signal

from ._textdoc_blocks import (
    BlockRecord, Paragraph, Positions, Run, at_format, coalesce, full_runs, plain_paragraphs, slice_runs,
)
from ._textdoc_markup import parse_html, parse_markdown, to_html, to_markdown
from .font import QFont
from .textblock import QTextBlock
from .textdocumentlayout import QTextDocumentLayout
from .textformat import QTextBlockFormat, QTextCharFormat
from .textoption import QTextOption
from .validator import QRegularExpression


@dataclass(slots=True)
class _Change:
    index: int
    before: tuple
    after: tuple
    position: int
    removed: int
    added: int
    moves_cursors: bool = True


@dataclass(slots=True)
class _Command:
    changes: list
    before_cursor: tuple
    after_cursor: tuple
    before_revision: object
    after_revision: object


class QTextDocument(QObject):
    """Store formatted paragraphs with live cursors and reversible edits."""

    contentsChange = Signal(int, int, int)
    contentsChanged = Signal()
    blockCountChanged = Signal(int)
    cursorPositionChanged = Signal(object)
    modificationChanged = Signal(bool)
    undoAvailable = Signal(bool)
    redoAvailable = Signal(bool)
    undoCommandAdded = Signal()

    class FindFlag(IntFlag):
        """Options for searching within paragraphs."""

        FindBackward = 1
        FindCaseSensitively = 2
        FindWholeWords = 4

    FindFlags = FindFlag
    FindBackward, FindCaseSensitively, FindWholeWords = FindFlag

    class ResourceType(IntEnum):
        """Document resource keys used by a viewer and inline images."""

        UnknownResource = 0
        HtmlResource = 1
        ImageResource = 2
        StyleSheetResource = 3
        MarkdownResource = 4
        UserResource = 100

    UnknownResource, HtmlResource, ImageResource, StyleSheetResource, MarkdownResource, UserResource = ResourceType

    def __init__(self, text="", parent=None):
        from weakref import WeakSet

        if text is None or isinstance(text, QObject):
            parent, text = text, ""
        super().__init__(parent)
        self._records = [BlockRecord(i, data) for i, data in enumerate(plain_paragraphs(text))]
        self._positions = Positions(self._records)
        self._cursors = WeakSet()
        self._highlighters = []
        from .guiapplication import QGuiApplication
        app = QGuiApplication.instance()
        self._font = QFont(app.font()) if isinstance(app, QGuiApplication) else QFont()
        self._option = QTextOption()
        self._option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self._margin = 4.
        self._indent = 40.
        self._width = -1.
        self._maximum = 0
        self._resources = {}
        self._base_url = ""
        self._enabled_undo = True
        self._undo = []
        self._redo = []
        self._revision = self._clean = object()
        self._depth = 0
        self._command = None
        self._batch = None
        self._layout = QTextDocumentLayout(self)

    def _snapshot(self):
        return self.blockCount(), self.isModified(), self.isUndoAvailable(), self.isRedoAvailable()

    def _availability(self, before_undo, before_redo):
        if before_undo != self.isUndoAvailable():
            self.undoAvailable.emit(self.isUndoAvailable())
        if before_redo != self.isRedoAvailable():
            self.redoAvailable.emit(self.isRedoAvailable())

    def _notify(self, previous, position, removed, added, moved, new_command):
        count, modified, undo, redo = previous
        self.contentsChange.emit(position, removed, added)
        if count != self.blockCount():
            self.blockCountChanged.emit(self.blockCount())
        for cursor, old in moved.items():
            if cursor.position() != old:
                self.cursorPositionChanged.emit(cursor)
        self._availability(undo, redo)
        if new_command:
            self.undoCommandAdded.emit()
        if modified != self.isModified():
            self.modificationChanged.emit(self.isModified())
        self.contentsChanged.emit()

    def _install(self, change, reverse=False):
        old, new = (change.after, change.before) if reverse else (change.before, change.after)
        index = change.index
        records = self._records
        if len(old) == len(new):
            for offset, data in enumerate(new, index):
                record = records[offset]
                delta = len(data.text) - len(record.data.text)
                if delta:
                    self._positions.shift(offset, delta)
                record.data = data
        else:
            removed = records[index:index + len(old)]
            if new and removed:
                first, *discard = removed
                first.data = new[0]
                replacement = [first]
                replacement.extend(BlockRecord(i, data) for i, data in enumerate(new[1:], index + 1))
            else:
                discard = removed
                replacement = [BlockRecord(i, data) for i, data in enumerate(new, index)]
            for record in discard:
                record.number = -1
            records[index:index + len(old)] = replacement
            for i in range(index + len(new), len(records)):
                records[i].number = i
            self._positions = Positions(records)
        self._layout._invalidate_measurement()
        return index, len(new)

    def _adjust_cursors(self, position, removed, added):
        moved = {}
        end = position + removed
        for cursor in self._cursors:
            changed = []
            for value in (cursor._position, cursor._anchor):
                if value < position:
                    changed.append(value)
                elif value < end:
                    changed.append(position + added)
                else:
                    changed.append(value + added - removed)
            if tuple(changed) != (cursor._position, cursor._anchor):
                moved[cursor] = cursor._position
                cursor._position, cursor._anchor = changed
                cursor._vertical_x = None
                cursor._line_hint = None
        return moved

    def _run_highlighters(self, index, count, old_boundary_state=None):
        if self._depth and self._batch is not None:
            self._batch[4] = min(self._batch[4], index)
            self._batch[5] = max(self._batch[5], index + max(1, count))
        else:
            for reference in tuple(self._highlighters):
                highlighter = reference()
                if highlighter is None or highlighter._deleted:
                    self._highlighters.remove(reference)
                else:
                    highlighter._changed(index, count, old_boundary_state)

    def _apply(self, change, cursor=None, target=None, *, reverse=False):
        old_count = len(change.after if reverse else change.before)
        boundary = self._records[change.index + old_count - 1].state if old_count else None
        index, count = self._install(change, reverse)
        removed, added = (change.added, change.removed) if reverse else (change.removed, change.added)
        moved = self._adjust_cursors(change.position, removed, added) if change.moves_cursors else {}
        if target is not None:
            moved.setdefault(cursor, cursor._position)
            cursor._position, cursor._anchor = target
            cursor._line_hint = cursor._vertical_x = None
        self._run_highlighters(index, count, boundary if count and count != old_count else None)
        return moved

    def _batch_change(self, position, removed, added, moved):
        _, start, suffix, all_moved, *_ = self._batch
        self._batch[1] = min(start, position)
        self._batch[2] = min(suffix, self.characterCount() - position - added)
        for cursor, old in moved.items():
            all_moved.setdefault(cursor, old)

    def _edit(self, change, cursor=None, target=None):
        previous = self._snapshot()
        old_total = self.characterCount()
        before_cursor = (cursor.position(), cursor.anchor()) if cursor else (change.position,) * 2
        moved = self._apply(change, cursor, target)
        new_command = False
        after_cursor = (cursor.position(), cursor.anchor()) if cursor else (change.position + change.added,) * 2
        if self._enabled_undo:
            if self._depth:
                command = self._command
                if not command.changes:
                    command.before_cursor = before_cursor
                command.changes.append(change)
                command.after_cursor = after_cursor
                command.after_revision = object()
            else:
                command = _Command([change], before_cursor, after_cursor, self._revision, object())
                self._undo.append(command)
                new_command = True
            self._redo.clear()
            self._revision = command.after_revision
        else:
            self._revision = object()

        excess = self.blockCount() - self._maximum if self._maximum else 0
        if excess > 0:
            cut = self._positions.start(excess)
            trim = _Change(0, tuple(record.data for record in self._records[:excess]), (), 0, cut, 0)
            if self._depth:
                self._batch_change(change.position, change.removed, change.added, moved)
            trimmed = self._apply(trim)
            for other, old in trimmed.items():
                moved.setdefault(other, old)
            if self._depth:
                self._batch_change(0, cut, 0, trimmed)
            else:
                self._notify(previous, 0, old_total, self.characterCount(), moved, new_command)
        elif self._depth:
            self._batch_change(change.position, change.removed, change.added, moved)
        else:
            self._notify(previous, change.position, change.removed, change.added, moved, new_command)

    def _begin(self, join=False):
        if not self._depth:
            previous = self._snapshot()
            self._batch = [previous, self.characterCount(), self.characterCount(), {}, self.blockCount(), 0]
            if join and self._undo:
                self._command = self._undo.pop()
            else:
                self._command = _Command([], (0, 0), (0, 0), self._revision, self._revision)
            self._batch.append(self.characterCount())
            self._batch.append(len(self._command.changes))
        self._depth += 1

    def _end(self):
        if not self._depth:
            return
        self._depth -= 1
        if self._depth:
            return
        previous, start, suffix, moved, first, last, old_total, old_steps = self._batch
        command, self._command = self._command, None
        self._batch = None
        if command.changes and self._enabled_undo:
            self._undo.append(command)
        if first < self.blockCount():
            self._run_highlighters(first, last - first)
        if start < old_total or moved or len(command.changes) > old_steps:
            self._notify(previous, start, max(0, old_total - start - suffix),
                         max(0, self.characterCount() - start - suffix), moved,
                         self._enabled_undo and not old_steps and bool(command.changes))

    def _load(self, paragraphs):
        previous = self._snapshot()
        old_total = self.characterCount()
        old_records = self._records
        if self._maximum:
            paragraphs = paragraphs[-self._maximum:]
        for record in old_records:
            record.number = -1
        self._records = [BlockRecord(i, block) for i, block in enumerate(paragraphs)]
        self._positions = Positions(self._records)
        self._layout._invalidate_measurement()
        self._undo.clear()
        self._redo.clear()
        self._depth = 0
        self._command = self._batch = None
        self._revision = self._clean = object()
        moved = {}
        for cursor in self._cursors:
            moved[cursor] = cursor._position
            cursor._position = cursor._anchor = 0
            cursor._format = cursor._line_hint = cursor._vertical_x = None
        self._run_highlighters(0, self.blockCount())
        self._notify(previous, 0, old_total, self.characterCount(), moved, False)

    def _replace(self, start, end, paragraphs, cursor=None, *, inherit=True):
        first, left = self._positions.locate(start)
        last, right = self._positions.locate(end)
        before = tuple(record.data for record in self._records[first:last + 1])
        prefix, suffix = before[0], before[-1]
        added = sum(len(block.text) + 1 for block in paragraphs) - 1
        if start == end and not added:
            return
        after = list(paragraphs)
        initial = after[0]
        block_format = initial.format
        if block_format is None and inherit:
            block_format = suffix.format if not left and not initial.text and first != last and right == 0 else prefix.format
        after[0] = Paragraph(prefix.text[:left] + initial.text,
                             coalesce((*slice_runs(prefix.runs, 0, left),
                                       *slice_runs(initial.runs, 0, len(initial.text), left))),
                             block_format, prefix.char_format if left or initial.char_format is None else initial.char_format)
        final = after[-1]
        after[-1] = replace(final, text=final.text + suffix.text[right:],
                            runs=coalesce((*final.runs, *slice_runs(suffix.runs, right, len(suffix.text), len(final.text)))))
        self._edit(_Change(first, before, tuple(after), start, end - start, added), cursor,
                   (start + added, start + added) if cursor else None)

    def _fragment(self, start, end):
        first, left = self._positions.locate(start)
        last, right = self._positions.locate(end)
        result = []
        for index in range(first, last + 1):
            data = self._records[index].data
            lo = left if index == first else 0
            hi = right if index == last else len(data.text)
            result.append(replace(data, text=data.text[lo:hi], runs=tuple(slice_runs(data.runs, lo, hi))))
        return tuple(result)

    def _format_range(self, cursor, fmt, merge=False, blocks=False):
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        first, left = self._positions.locate(start)
        last, right = self._positions.locate(end)
        if start != end and not right and last > first:
            last -= 1
            right = len(self._records[last].data.text)
        before = tuple(record.data for record in self._records[first:last + 1])
        after = []
        for index, data in enumerate(before, first):
            if blocks:
                applied = QTextBlockFormat(data.block_format() if merge else fmt)
                if merge:
                    applied.merge(fmt)
                after.append(replace(data, format=applied))
                continue
            lo = left if index == first else 0
            hi = right if index == last else len(data.text)
            runs = list(slice_runs(data.runs, 0, lo))
            for run in full_runs(data):
                a, b = max(lo, run.start), min(hi, run.end)
                if a < b:
                    applied = QTextCharFormat(run.format if merge else fmt)
                    if merge:
                        applied.merge(fmt)
                    runs.append(Run(a, b, applied))
            runs.extend(slice_runs(data.runs, hi, len(data.text), hi))
            separator = index != last or end > self._positions.start(index) + len(data.text)
            initial = data.char_format
            if separator or not data.text:
                initial = QTextCharFormat(data.initial_format() if merge else fmt)
                if merge:
                    initial.merge(fmt)
            after.append(replace(data, runs=coalesce(runs), char_format=initial))
        if tuple(after) != before:
            if blocks:
                start = self._positions.start(first)
                end = self._positions.start(last) + len(before[-1].text) + 1
            self._edit(_Change(first, before, tuple(after), start, end - start, end - start, False), cursor)

    def setPlainText(self, text):
        """Replace the document with plain paragraphs and reset undo history."""
        self._load(plain_paragraphs(text))

    def toPlainText(self):
        """Return plain text with newlines between paragraphs and at soft breaks."""
        return "\n".join(record.data.text for record in self._records).replace("\u2028", "\n").replace("\xa0", " ")

    def setHtml(self, html):
        """Replace the document with the supported HTML subset."""
        self._load(parse_html(str(html)))

    def toHtml(self, encoding=None):
        """Serialize the supported rich formatting as HTML."""
        return to_html(record.data for record in self._records)

    def setMarkdown(self, markdown, features=None):
        """Replace the document with the supported Markdown subset."""
        self._load(parse_markdown(str(markdown)))

    def toMarkdown(self, features=None):
        """Serialize the document as Markdown."""
        return to_markdown(record.data for record in self._records)

    def clear(self):
        """Replace the document with an empty paragraph."""
        self.setPlainText("")

    def isEmpty(self):
        """Return whether the document contains only its terminator."""
        return self.characterCount() == 1

    def characterCount(self):
        """Count code points, paragraph separators and the final terminator."""
        return self._positions.total

    def blockCount(self):
        """Return the number of paragraphs, including an empty trailing one."""
        return len(self._records)

    def lineCount(self):
        """Return the number of visible visual lines."""
        return self._layout.lineCount()

    def findBlock(self, pos):
        """Return the paragraph containing pos."""
        if 0 <= pos < self.characterCount():
            return self.findBlockByNumber(self._positions.locate(pos)[0])
        return QTextBlock()

    def findBlockByNumber(self, number):
        """Locate a paragraph by its zero-based number."""
        return QTextBlock(self, self._records[number]) if 0 <= number < self.blockCount() else QTextBlock()

    def findBlockByLineNumber(self, number):
        """Locate the paragraph containing the given visual line number."""
        if number >= 0:
            for record in self._records:
                number -= self._layout._line_count(record)
                if number < 0:
                    return self.findBlockByNumber(record.number)
        return self.end()

    def begin(self):
        """Return the first paragraph."""
        return self.findBlockByNumber(0)

    firstBlock = begin

    def end(self):
        """Return the invalid block after the last paragraph."""
        return QTextBlock()

    def lastBlock(self):
        """Return the last paragraph."""
        return self.findBlockByNumber(self.blockCount() - 1)

    def find(self, expression, from_=0, options=FindFlags(0)):
        """Find a string or regular expression and return a cursor selecting it."""
        from .textcursor import QTextCursor

        backward = bool(options & self.FindBackward)
        if isinstance(from_, QTextCursor):
            if from_.document() is not self:
                return QTextCursor()
            from_ = from_.selectionStart() if backward else from_.selectionEnd()
        flags = 0 if options & self.FindCaseSensitively else re.IGNORECASE
        if isinstance(expression, QRegularExpression):
            pattern = expression.pattern()
            if expression.patternOptions() & expression.DotMatchesEverythingOption:
                flags |= re.DOTALL
            if expression.patternOptions() & expression.MultilineOption:
                flags |= re.MULTILINE
        else:
            if not expression:
                return QTextCursor()
            pattern = re.escape(expression)
        try:
            regex = re.compile(pattern, flags)
        except (re.error, OverflowError, RecursionError):
            return QTextCursor()
        start = max(0, min(self.characterCount() - 1, int(from_)))
        index, offset = self._positions.locate(start)
        blocks = range(index, -1, -1) if backward else range(index, self.blockCount())
        for number in blocks:
            text = self._records[number].data.text.replace("\xa0", " ")
            matches = regex.finditer(text, offset if number == index and not backward else 0)
            found = None
            for match in matches:
                a, b = match.span()
                if backward and number == index and (b > offset or a >= offset):
                    break
                if options & self.FindWholeWords and ((a and _word_char(text[a - 1])) or
                                                     (b < len(text) and _word_char(text[b]))):
                    continue
                found = match
                if not backward:
                    break
            if found is not None:
                base = self._positions.start(number)
                cursor = QTextCursor(self)
                cursor._position, cursor._anchor = base + found.end(), base + found.start()
                return cursor
        return QTextCursor()

    def isModified(self):
        """Return whether the current revision differs from the clean one."""
        return self._clean is not self._revision

    def setModified(self, modified=True):
        """Mark the current revision clean or dirty."""
        if bool(modified) != self.isModified():
            self._clean = None if modified else self._revision
            self.modificationChanged.emit(bool(modified))

    def defaultFont(self):
        """Return a copy of the document's default font."""
        return QFont(self._font)

    def setDefaultFont(self, font):
        """Set the default font and invalidate paragraph geometry."""
        if self._font != font:
            self._font = QFont(font)
            self._layout._invalidate()

    def defaultTextOption(self):
        """Return a copy of the paragraph layout defaults."""
        return QTextOption(self._option)

    def setDefaultTextOption(self, option):
        """Set paragraph layout defaults."""
        self._option = QTextOption(option)
        self._layout._invalidate()

    def textWidth(self):
        """Return the requested document width, or -1 for natural width."""
        return self._width

    def setTextWidth(self, width):
        """Set the available width in logical pixels."""
        if self._width != float(width):
            self._width = float(width)
            self._layout._invalidate()

    def idealWidth(self):
        """Return the widest laid-out line plus the document margins."""
        return self._layout._measure()[0].width()

    def size(self):
        """Return the laid-out document size."""
        return self._layout.documentSize()

    def documentMargin(self):
        """Return the document margin in logical pixels."""
        return self._margin

    def setDocumentMargin(self, margin):
        """Set the margin around the document."""
        margin = max(0., float(margin))
        if self._margin != margin:
            self._margin = margin
            self._layout._invalidate()

    def indentWidth(self):
        """Return the width of a single block indent level."""
        return self._indent

    def setIndentWidth(self, width):
        """Set the width of a single block indent level."""
        width = max(0., float(width))
        if self._indent != width:
            self._indent = width
            self._layout._invalidate()

    def maximumBlockCount(self):
        """Return the paragraph limit, with zero meaning unlimited."""
        return self._maximum

    def setMaximumBlockCount(self, maximum):
        """Limit retained paragraphs and discard older paragraphs as necessary."""
        self._maximum = max(0, int(maximum))
        if self._maximum:
            self.setUndoRedoEnabled(False)
            excess = self.blockCount() - self._maximum
            if excess > 0:
                position = self._positions.start(excess)
                old = tuple(record.data for record in self._records[:excess])
                self._edit(_Change(0, old, (), 0, position, 0))

    def isUndoRedoEnabled(self):
        """Return whether edits are recorded in the undo history."""
        return self._enabled_undo

    def setUndoRedoEnabled(self, enabled):
        """Enable undo recording or disable it and clear saved commands."""
        enabled = bool(enabled) and not self._maximum
        if enabled != self._enabled_undo:
            self._enabled_undo = enabled
            if not enabled:
                self.clearUndoRedoStacks()

    def clearUndoRedoStacks(self):
        """Discard recorded undo and redo commands."""
        previous = self.isUndoAvailable(), self.isRedoAvailable()
        self._undo.clear()
        self._redo.clear()
        self._availability(*previous)

    def isUndoAvailable(self):
        """Return whether an edit can be undone."""
        return bool(self._undo)

    def isRedoAvailable(self):
        """Return whether an undone edit can be reapplied."""
        return bool(self._redo)

    def _replay(self, cursor, reverse):
        source, target = (self._undo, self._redo) if reverse else (self._redo, self._undo)
        if not source or self._depth:
            return
        previous = self._snapshot()
        old_total = self.characterCount()
        command = source.pop()
        target.append(command)
        changes = reversed(command.changes) if reverse else iter(command.changes)
        moved = {}
        start, suffix = old_total, old_total
        self._revision = command.before_revision if reverse else command.after_revision
        for change in changes:
            for other, old in self._apply(change, reverse=reverse).items():
                moved.setdefault(other, old)
            start = min(start, change.position)
            suffix = min(suffix, self.characterCount() - change.position - (change.removed if reverse else change.added))
        if cursor is not None and cursor.document() is self:
            moved.setdefault(cursor, cursor._position)
            cursor._position, cursor._anchor = command.before_cursor if reverse else command.after_cursor
            cursor._format = cursor._line_hint = cursor._vertical_x = None
        self._notify(previous, start, old_total - start - suffix, self.characterCount() - start - suffix, moved, False)

    def undo(self, cursor=None):
        """Undo one command and optionally restore the editing cursor."""
        self._replay(cursor, True)

    def redo(self, cursor=None):
        """Reapply one undone command and optionally restore the editing cursor."""
        self._replay(cursor, False)

    def documentLayout(self):
        """Return the document's paragraph layout object."""
        return self._layout

    def drawContents(self, painter, rect=None):
        """Paint the document into an active painter."""
        self._layout.draw(painter, rect)

    def print_(self, printer):
        """Lay out and print this document using the device's printable rectangle."""
        from ._documentprint import print_document

        print_document(self, printer)

    def addResource(self, type, name, resource):
        """Register a resource under a type and URL or string key."""
        self._resources[type, _url_string(name)] = resource
        self._layout._invalidate()

    def resource(self, type, name):
        """Return a registered resource or ask the virtual loader for it."""
        name = _url_string(name)
        if (type, name) in self._resources:
            return self._resources[type, name]
        resolved = urljoin(self._base_url, name)
        if (type, resolved) in self._resources:
            return self._resources[type, resolved]
        return self.loadResource(type, resolved)

    def loadResource(self, type, name):
        """Supply an unregistered resource in a subclass."""
        return None

    def setBaseUrl(self, url):
        """Set the base used to resolve relative resource names."""
        url = _url_string(url)
        if url != self._base_url:
            self._base_url = url
            self._layout._invalidate()

    def baseUrl(self):
        """Return the base resource URL as a string."""
        return self._base_url


def _word_char(char):
    return char == "_" or char.isalnum()


def _url_string(url):
    return url.toString() if hasattr(url, "toString") else str(url)
