"""Editable paragraphs, range-based undo, resources and document queries."""

from dataclasses import dataclass, replace
from enum import IntEnum, IntFlag
import re
from urllib.parse import urljoin

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QObject, Qt, QUrl, Signal, QSizeF

from .accessible import QAccessible as _Accessible
from ._textdoc_blocks import (
    BlockRecord, Paragraph, Positions, Run, at_format, coalesce, full_runs, plain_paragraphs, slice_runs,
)
from ._textdoc_markup import _MD_GITHUB, _MD_NO_HTML, document_css_rules, parse_html, parse_markdown, to_html, to_markdown
from .font import QFont
from .textblock import QTextBlock
from .textdocumentlayout import QTextDocumentLayout
from .textformat import QTextFormat as _QTextFormat, QTextBlockFormat, QTextCharFormat, QTextFrameFormat, QTextListFormat
from .textobjects import QTextFrame, QTextList, QTextTable, _Cell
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
    retained: tuple = ()


@dataclass(slots=True)
class _Command:
    changes: list
    before_cursor: tuple
    after_cursor: tuple
    before_revision: object
    after_revision: object


class QTextDocument(QObject):
    """Store formatted paragraphs with live cursors and reversible edits."""

    documentLayoutChanged = Signal()
    contentsChange = Signal(int, int, int)
    contentsChanged = Signal()
    blockCountChanged = Signal(int)
    cursorPositionChanged = Signal(object)
    modificationChanged = Signal(bool)
    undoAvailable = Signal(bool)
    redoAvailable = Signal(bool)
    undoCommandAdded = Signal()
    baseUrlChanged = Signal(QUrl)

    class MetaInformation(IntEnum):
        """Document-level title and source URL fields."""

        DocumentTitle, DocumentUrl = range(2)

    DocumentTitle, DocumentUrl = MetaInformation

    class Stacks(IntFlag):
        """Select which history stacks a clear operation discards."""

        UndoStack = 1
        RedoStack = 2
        UndoAndRedoStacks = UndoStack | RedoStack

    locals().update(Stacks.__members__)

    class FindFlag(IntFlag):
        """Options for searching within paragraphs."""

        FindBackward = 1
        FindCaseSensitively = 2
        FindWholeWords = 4

    FindFlags = FindFlag
    FindBackward, FindCaseSensitively, FindWholeWords = FindFlag

    class MarkdownFeature(IntFlag):
        """Options for supported Markdown extensions and raw HTML."""

        MarkdownDialectCommonMark = 0
        MarkdownDialectGitHub = _MD_GITHUB
        MarkdownNoHTML = _MD_NO_HTML

    MarkdownFeatures = MarkdownFeature
    MarkdownDialectCommonMark = MarkdownFeature.MarkdownDialectCommonMark
    MarkdownDialectGitHub = MarkdownFeature.MarkdownDialectGitHub
    MarkdownNoHTML = MarkdownFeature.MarkdownNoHTML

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
        self._font = QFont(type(app).font()) if isinstance(app, QGuiApplication) else QFont()
        self._option = QTextOption()
        self._option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self._margin = 4.
        self._indent = 40.
        self._width = -1.
        self._maximum = 0
        self._resources = {}
        self._base_url = ""
        self._metadata = {}
        self._cursor_move_style = Qt.LogicalMoveStyle
        self._default_style_sheet = ""
        self._default_style_rules = ()
        self._enabled_undo = True
        self._undo = []
        self._redo = []
        self._revision_number = int(bool(text))
        for record in self._records:
            record.revision = self._revision_number
        self._revision = self._clean = object()
        self._depth = 0
        self._command = None
        self._batch = None
        self._page_size = QSizeF(-1, -1)
        self._structure_cache = None
        self._container_count = self._link_count = 0
        self._table_cells = {}
        self._table_grid = {}
        self._list_number = {}
        self._objects = {}
        self._object_ids = {}
        self._formats = []
        self._root_format = QTextFrameFormat()
        self._root_frame = QTextFrame(self)
        self._layout = QTextDocumentLayout(self)

    def _structure(self):
        if self._structure_cache is None:
            entries, tables, numbers = {}, {}, {}
            for i, record in enumerate(self._records):
                data = record.data
                if data.listing is not None:
                    node = data.listing
                    members = entries.setdefault(node.key, (node, []))[1]
                    numbers[node.key, i] = len(members)
                    members.append(i)
                table = None
                for node in data.path:
                    if isinstance(node, _Cell):
                        tables.setdefault(table.key, {}).setdefault(node.key, (node, []))[1].append(i)
                    else:
                        entries.setdefault(node.key, (node, []))[1].append(i)
                        if node.rows:
                            table = node
            self._table_grid = {
                key: {point: cell for cell, _ in cells.values() for point in cell.coordinates()}
                for key, cells in tables.items()
            }
            self._table_cells, self._list_number = tables, numbers
            self._structure_cache = entries
        return self._structure_cache

    def _object_index(self, key):
        if key is None:
            return 0
        return self._object_ids.setdefault(key, len(self._object_ids) + 1)


    def createObject(self, format):
        """Create a text list, table or frame for a supported object format."""
        key = getattr(self, "_creating_text_object", None)
        if format.isListFormat():
            return QTextList(self, key)
        if format.objectType() == _QTextFormat.TableObject:
            return QTextTable(self, key)
        if format.isFrameFormat():
            return QTextFrame(self, key)
        return None

    def revision(self):
        """Return the number of revisions applied to the document."""
        return self._revision_number

    def availableUndoSteps(self):
        """Return the number of reversible edits in the undo history."""
        return sum(len(command.changes) for command in self._undo)

    def availableRedoSteps(self):
        """Return the number of edits currently available to reapply."""
        return sum(len(command.changes) for command in self._redo)

    def _object_for(self, node):
        if node is None:
            return self._root_frame
        index = self._object_index(node.key)
        if index not in self._objects:
            previous = getattr(self, "_creating_text_object", None)
            self._creating_text_object = node.key
            try:
                obj = type(self).createObject(self, node.format)
            finally:
                self._creating_text_object = previous
            if obj is None:
                cls = QTextTable if node.rows else QTextList if isinstance(node.format, QTextListFormat) else QTextFrame
                obj = cls(self, node.key)
            self._objects[index] = obj
        return self._objects[index]

    def object(self, objectIndex):
        """Return a registered list, table or frame by object index."""
        if objectIndex == 0:
            return self._root_frame
        if objectIndex not in self._objects:
            nodes = self._structure()
            return next((self._object_for(nodes[key][0]) for key, i in self._object_ids.items()
                         if i == objectIndex and key in nodes), None)
        result = self._objects[objectIndex]
        return result if result._key in self._structure() else None

    def objectForFormat(self, format):
        """Return the existing document object identified by a format."""
        return type(self).object(self, format.objectIndex()) if format.objectIndex() >= 0 else None

    def _format_index(self, fmt):
        for index, existing in enumerate(self._formats):
            if existing == fmt:
                return index
        self._formats.append(fmt)
        return len(self._formats) - 1

    def allFormats(self):
        """Return copies of the formats assigned document format indices."""
        self._format_index(self._root_format)
        for record in self._records:
            self._format_index(record.data.block_format())
            self._format_index(record.data.initial_format())
            for run in record.data.runs:
                self._format_index(run.format)
        for node, _ in self._structure().values():
            obj = self._object_for(node)
            obj.formatIndex()
            if node.rows:
                for cell, _ in obj._cell_entries().values():
                    obj._cell(cell).tableCellFormatIndex()
        return [type(fmt)(fmt) for fmt in self._formats]

    def rootFrame(self):
        """Return the outermost frame."""
        return self._root_frame

    def _change_structure(self, updates, cursor=None):
        if not updates:
            return
        first, last = min(updates), max(updates) + 1
        before = tuple(record.data for record in self._records[first:last])
        after = tuple(updates.get(i, prior) for i, prior in enumerate(before, first))
        start = self._positions.start(first)
        length = self._positions.start(last) - start
        if after != before:
            self._edit(_Change(first, before, after, start, length, length, False), cursor)

    def _splice_structure(self, first, last, paragraphs):
        before = tuple(record.data for record in self._records[first:last])
        after = tuple(paragraphs)
        start = self._positions.start(first)
        removed = self._positions.start(last) - start
        added = sum(len(block.text) + 1 for block in after)
        # The final document separator cannot be removed.
        if last == type(self).blockCount(self):
            if not after:
                parent = before[0].path[:-2]
                after = (Paragraph(path=parent),)
                added = 1
            removed -= 1
            added -= 1
        def offsets(blocks):
            entries = {}
            counts = {}
            position = 0
            for block in blocks:
                key = tuple(node.key for node in block.path)
                index = counts.get(key, 0)
                entries[key, index] = position, len(block.text)
                counts[key] = index + 1
                position += len(block.text) + 1
            return entries

        new_positions = offsets(after)
        retained = tuple((position, min(length, new_positions[key][1]), new_positions[key][0])
                         for key, (position, length) in offsets(before).items() if key in new_positions)
        self._edit(_Change(first, before, after, start, removed, added, retained=retained))

    @property
    def _has_links(self):
        return self._link_count > 0

    def _snapshot(self):
        return type(self).blockCount(self), type(self).isModified(self), type(self).isUndoAvailable(self), type(self).isRedoAvailable(self)

    def _availability(self, before_undo, before_redo):
        if before_undo != type(self).isUndoAvailable(self):
            _signal(self, "undoAvailable").emit(type(self).isUndoAvailable(self))
        if before_redo != type(self).isRedoAvailable(self):
            _signal(self, "redoAvailable").emit(type(self).isRedoAvailable(self))

    def _notify(self, previous, position, removed, added, moved, new_command, accessible_before=None):
        count, modified, undo, redo = previous
        self._layout.documentChanged(position, removed, added)
        if accessible_before is None:
            _signal(self, "contentsChange").emit(position, removed, added)
        else:
            saved = getattr(self, "_a11y_change", None)
            self._a11y_change = (position, accessible_before[position:position + removed],
                                 type(self).toPlainText(self)[position:position + added])
            try:
                _signal(self, "contentsChange").emit(position, removed, added)
            finally:
                self._a11y_change = saved
        if count != type(self).blockCount(self):
            _signal(self, "blockCountChanged").emit(type(self).blockCount(self))
        for cursor, old in moved.items():
            if cursor.position() != old:
                _signal(self, "cursorPositionChanged").emit(cursor)
        self._availability(undo, redo)
        if new_command:
            _signal(self, "undoCommandAdded").emit()
        if modified != type(self).isModified(self):
            _signal(self, "modificationChanged").emit(type(self).isModified(self))
        _signal(self, "contentsChanged").emit()

    def _install(self, change, reverse=False):
        old, new = (change.after, change.before) if reverse else (change.before, change.after)
        index = change.index
        records = self._records
        self._revision_number += 1
        old_members = [(record, record.data.listing, record.data.block_format())
                       for record in records[index:index + len(old)] if record.data.listing is not None]
        structural = len(old) != len(new) or any(a.path != b.path or a.listing is not b.listing for a, b in zip(old, new))
        if structural:
            self._structure_cache = None
            self._container_count += sum(bool(block.path) for block in new) - sum(bool(block.path) for block in old)
        self._link_count += _links(new) - _links(old)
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
        updated = records[index:index + len(new)]
        for record in updated:
            record.revision = self._revision_number
            record.line_count = None
        if hasattr(self._layout, "_records_changed"):
            self._layout._records_changed(index, len(new), structural)
        if old_members or any(record.data.listing is not None for record in updated):
            self._notify_block_groups(old_members, updated)
        return index, len(new)


    def _notify_block_groups(self, old_members, updated):
        previous = {record: (listing, fmt) for record, listing, fmt in old_members}
        current = {record: record.data.listing for record in updated if record.data.listing is not None}
        for record, (listing, fmt) in previous.items():
            now = current.get(record)
            group = self._object_for(listing)
            block = QTextBlock(self, record)
            if now is None or now.key is not listing.key:
                type(group).blockRemoved(group, block)
            elif fmt != record.data.block_format() or now.format != listing.format:
                type(group).blockFormatChanged(group, block)
        for record, listing in current.items():
            old = previous.get(record)
            if old is None or old[0].key is not listing.key:
                group = self._object_for(listing)
                type(group).blockInserted(group, QTextBlock(self, record))

    def _adjust_cursors(self, position, removed, added, retained=()):
        moved = {}
        end = position + removed
        for cursor in self._cursors:
            changed = []
            for value in (cursor._position, cursor._anchor):
                if value < position or (value == position and not removed and cursor._keep_on_insert):
                    changed.append(value)
                elif value < end:
                    relative = value - position
                    target = next((new + relative - old for old, length, new in retained
                                   if old <= relative <= old + length), added)
                    changed.append(position + target)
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
        retained = tuple((new, length, old) for old, length, new in change.retained) if reverse else change.retained
        moved = self._adjust_cursors(change.position, removed, added, retained) if change.moves_cursors else {}
        if target is not None:
            moved.setdefault(cursor, cursor._position)
            cursor._position, cursor._anchor = target
            cursor._line_hint = cursor._vertical_x = None
        self._run_highlighters(index, count, boundary if count and count != old_count else None)
        return moved

    def _batch_change(self, position, removed, added, moved):
        _, start, suffix, all_moved, *_ = self._batch
        self._batch[1] = min(start, position)
        self._batch[2] = min(suffix, type(self).characterCount(self) - position - added)
        for cursor, old in moved.items():
            all_moved.setdefault(cursor, old)

    def _edit(self, change, cursor=None, target=None):
        accessible_before = type(self).toPlainText(self) if _Accessible._active and not self._depth else None
        previous = self._snapshot()
        old_total = type(self).characterCount(self)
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

        excess = type(self).blockCount(self) - self._maximum if self._maximum else 0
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
                self._notify(previous, 0, old_total, type(self).characterCount(self), moved, new_command, accessible_before)
        elif self._depth:
            self._batch_change(change.position, change.removed, change.added, moved)
        else:
            self._notify(previous, change.position, change.removed, change.added, moved, new_command, accessible_before)

    def _begin(self, join=False):
        if not self._depth:
            previous = self._snapshot()
            self._batch = [previous, type(self).characterCount(self), type(self).characterCount(self), {}, type(self).blockCount(self), 0]
            if join and self._undo:
                self._command = self._undo.pop()
            else:
                self._command = _Command([], (0, 0), (0, 0), self._revision, self._revision)
            self._batch.append(type(self).characterCount(self))
            self._batch.append(len(self._command.changes))
            self._batch.append(type(self).toPlainText(self) if _Accessible._active else None)
        self._depth += 1

    def _end(self):
        if not self._depth:
            return
        self._depth -= 1
        if self._depth:
            return
        previous, start, suffix, moved, first, last, old_total, old_steps, accessible_before = self._batch
        command, self._command = self._command, None
        self._batch = None
        if command.changes and self._enabled_undo:
            self._undo.append(command)
        if first < type(self).blockCount(self):
            self._run_highlighters(first, last - first)
        if start < old_total or moved or len(command.changes) > old_steps:
            self._notify(previous, start, max(0, old_total - start - suffix),
                         max(0, type(self).characterCount(self) - start - suffix), moved,
                         self._enabled_undo and not old_steps and bool(command.changes), accessible_before)

    def _load(self, paragraphs):
        accessible_before = type(self).toPlainText(self) if _Accessible._active else None
        previous = self._snapshot()
        old_total = type(self).characterCount(self)
        old_records = self._records
        if self._maximum:
            paragraphs = paragraphs[-self._maximum:]
        for record in old_records:
            record.number = -1
        self._structure_cache = None
        self._container_count = sum(bool(block.path) for block in paragraphs)
        self._link_count = _links(paragraphs)
        self._records = [BlockRecord(i, block) for i, block in enumerate(paragraphs)]
        self._positions = Positions(self._records)
        if hasattr(self._layout, "_invalidate_measurement"):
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
        self._run_highlighters(0, type(self).blockCount(self))
        self._notify(previous, 0, old_total, type(self).characterCount(self), moved, False, accessible_before)

    def _replace(self, start, end, paragraphs, cursor=None, *, inherit=True, respect_containers=True):
        first, left = self._positions.locate(start)
        last, right = self._positions.locate(end)
        before = tuple(record.data for record in self._records[first:last + 1])
        prefix, suffix = before[0], before[-1]
        if respect_containers and prefix.path != suffix.path:
            self._replace_across_containers(start, end, first, last, paragraphs, cursor)
            return
        added = sum(len(block.text) + 1 for block in paragraphs) - 1
        if start == end and not added:
            return
        path = prefix.path
        listing = prefix.listing
        after = [replace(block, path=block.path or path,
                         listing=block.listing or (listing if inherit else None)) for block in paragraphs]
        initial = after[0]
        block_format = initial.format
        if block_format is None and inherit:
            block_format = suffix.format if not left and not initial.text and first != last and right == 0 else prefix.format
        after[0] = Paragraph(prefix.text[:left] + initial.text,
                             coalesce((*slice_runs(prefix.runs, 0, left),
                                       *slice_runs(initial.runs, 0, len(initial.text), left))),
                             block_format, prefix.char_format if left or initial.char_format is None else initial.char_format,
                             initial.path, initial.listing)
        final = after[-1]
        after[-1] = replace(final, text=final.text + suffix.text[right:],
                            runs=coalesce((*final.runs, *slice_runs(suffix.runs, right, len(suffix.text), len(final.text)))))
        self._edit(_Change(first, before, tuple(after), start, end - start, added), cursor,
                   (start + added, start + added) if cursor else None)

    def _replace_across_containers(self, start, end, first, last, paragraphs, cursor):
        from itertools import groupby

        ranges = []
        for _, group in groupby(range(first, last + 1), key=lambda i: self._records[i].data.path):
            members = tuple(group)
            low = max(start, self._positions.start(members[0]))
            high = min(end, self._positions.start(members[-1] + 1) - 1)
            ranges.append((low, high))
        self._begin()
        try:
            for low, high in reversed(ranges[1:]):
                self._replace(low, high, (Paragraph(),))
            low, high = ranges[0]
            self._replace(low, high, paragraphs, cursor)
        finally:
            self._end()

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

    def _format_block_markers(self, cursor, fmt, *, merge=False):
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        first, _ = self._positions.locate(start)
        last, offset = self._positions.locate(end)
        if first < last and offset == 0:
            last -= 1
        before = tuple(record.data for record in self._records[first:last + 1])
        after = []
        for data in before:
            applied = QTextCharFormat(data.initial_format() if merge else fmt)
            if merge:
                applied.merge(fmt)
            after.append(replace(data, char_format=applied))
        if tuple(after) != before:
            start = self._positions.start(first)
            extent = self._positions.start(last) + len(before[-1].text) + 1 - start
            self._edit(_Change(first, before, tuple(after), start, extent, extent, False), cursor)

    def setPlainText(self, text):
        """Replace the document with plain paragraphs and reset undo history."""
        self._load(plain_paragraphs(text))

    def toPlainText(self):
        """Return plain text with newlines between paragraphs and at soft breaks."""
        return "\n".join(record.data.text for record in self._records).replace("\u2028", "\n").replace("\xa0", " ")

    def toRawText(self):
        """Return paragraph and soft line separators without normalizing them."""
        return "\u2029".join(record.data.text for record in self._records)

    def metaInformation(self, field):
        """Return the stored document metadata for a field."""
        return self._metadata.get(self.MetaInformation(field), "")

    def setMetaInformation(self, field, value):
        """Set the document title or source URL metadata."""
        self._metadata[self.MetaInformation(field)] = str(value)

    def clone(self, parent=None):
        """Copy content, formatting and settings into an independent document."""
        from copy import deepcopy

        clone = QTextDocument(parent=parent)
        clone._font = QFont(self._font)
        clone._option = QTextOption(self._option)
        clone._margin, clone._indent, clone._width = self._margin, self._indent, self._width
        clone._page_size = QSizeF(self._page_size)
        clone._maximum, clone._enabled_undo = self._maximum, self._enabled_undo
        clone._metadata = self._metadata.copy()
        clone._cursor_move_style = self._cursor_move_style
        clone._base_url = self._base_url
        clone._root_format = QTextFrameFormat(self._root_format)
        clone._resources = self._resources.copy()
        clone.setDefaultStyleSheet(self._default_style_sheet)
        clone._load(deepcopy(tuple(record.data for record in self._records)))
        return clone

    def setHtml(self, html):
        """Replace the document with the supported HTML subset."""
        self._load(parse_html(str(html), self._default_style_rules))

    def toHtml(self, encoding=None):
        """Serialize the supported rich formatting as HTML."""
        return to_html(record.data for record in self._records)

    def setMarkdown(self, markdown, features=None):
        """Replace the document with the supported Markdown subset."""
        self._load(parse_markdown(str(markdown), features))

    def toMarkdown(self, features=None):
        """Serialize the document as Markdown."""
        return to_markdown((record.data for record in self._records), features)

    def clear(self):
        """Replace the document with an empty paragraph."""
        type(self).setPlainText(self, "")

    def isEmpty(self):
        """Return whether the document contains only its terminator."""
        return type(self).characterCount(self) == 1

    def characterCount(self):
        """Count code points, paragraph separators and the final terminator."""
        return self._positions.total

    def characterAt(self, pos):
        """Return the character at a document position, or NUL outside it."""
        if not 0 <= pos < type(self).characterCount(self):
            return "\0"
        index, offset = self._positions.locate(pos)
        text = self._records[index].data.text
        return text[offset] if offset < len(text) else "\u2029"

    def blockCount(self):
        """Return the number of paragraphs, including an empty trailing one."""
        return len(self._records)

    def lineCount(self):
        """Return the number of visible visual lines."""
        return self._layout.lineCount()

    def findBlock(self, pos):
        """Return the paragraph containing pos."""
        if 0 <= pos < type(self).characterCount(self):
            return type(self).findBlockByNumber(self, self._positions.locate(pos)[0])
        return QTextBlock()

    def findBlockByNumber(self, number):
        """Locate a paragraph by its zero-based number."""
        return QTextBlock(self, self._records[number]) if 0 <= number < type(self).blockCount(self) else QTextBlock()

    def findBlockByLineNumber(self, number):
        """Locate the paragraph containing the given visual line number."""
        if number >= 0:
            for record in self._records:
                number -= self._layout._line_count(record)
                if number < 0:
                    return type(self).findBlockByNumber(self, record.number)
        return type(self).end(self)

    def begin(self):
        """Return the first paragraph."""
        return type(self).findBlockByNumber(self, 0)

    firstBlock = begin

    def end(self):
        """Return the invalid block after the last paragraph."""
        return QTextBlock()

    def lastBlock(self):
        """Return the last paragraph."""
        return type(self).findBlockByNumber(self, type(self).blockCount(self) - 1)

    def find(self, expression, from_=0, options=FindFlags(0)):
        """Find a string or regular expression and return a cursor selecting it."""
        from .textcursor import QTextCursor

        backward = bool(options & self.FindBackward)
        if isinstance(from_, QTextCursor):
            if from_.document() is not self:
                return QTextCursor()
            from_ = from_.selectionStart() if backward else from_.selectionEnd()
        sensitive = bool(options & self.FindCaseSensitively)
        if isinstance(expression, QRegularExpression):
            pattern_options = expression.patternOptions() & ~expression.CaseInsensitiveOption
            if not sensitive:
                pattern_options |= expression.CaseInsensitiveOption
            if pattern_options != expression.patternOptions():
                expression = QRegularExpression(expression.pattern(), pattern_options)
            regex = expression._compiled
            if regex is None:
                return QTextCursor()
        else:
            if not expression:
                return QTextCursor()
            regex = re.compile(re.escape(expression), 0 if sensitive else re.IGNORECASE)
        start = max(0, min(type(self).characterCount(self) - 1, int(from_)))
        index, offset = self._positions.locate(start)
        blocks = range(index, -1, -1) if backward else range(index, type(self).blockCount(self))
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
        if bool(modified) != type(self).isModified(self):
            self._clean = None if modified else self._revision
            _signal(self, "modificationChanged").emit(bool(modified))

    def defaultFont(self):
        """Return a copy of the document's default font."""
        return QFont(self._font)

    def defaultStyleSheet(self):
        """Return the style sheet used when importing HTML."""
        return self._default_style_sheet

    def setDefaultStyleSheet(self, sheet):
        """Set default tag and class rules for subsequently imported HTML."""
        self._default_style_sheet = str(sheet)
        self._default_style_rules = document_css_rules(self._default_style_sheet)

    def setDefaultFont(self, font):
        """Set the default font and invalidate paragraph geometry."""
        if self._font != font:
            self._font = QFont(font)
            self._layout._invalidate()

    def defaultTextOption(self):
        """Return a copy of the paragraph layout defaults."""
        return QTextOption(self._option)

    def useDesignMetrics(self):
        """Return whether layout uses the device-independent font metrics preference."""
        return self._option.useDesignMetrics()

    def setUseDesignMetrics(self, enabled):
        """Change the document's design-metrics preference and invalidate layout."""
        if bool(enabled) != self._option.useDesignMetrics():
            self._option.setUseDesignMetrics(enabled)
            self._layout._invalidate()

    def defaultCursorMoveStyle(self):
        """Return the default cursor movement style for this document."""
        return self._cursor_move_style

    def setDefaultCursorMoveStyle(self, style):
        """Store the cursor movement style used by editors of this document."""
        self._cursor_move_style = Qt.CursorMoveStyle(style)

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
            self._page_size = QSizeF(self._width, -1)
            self._layout._invalidate()

    def idealWidth(self):
        """Return the widest laid-out line plus the document margins."""
        return self._layout._measure()[0].width()

    def adjustSize(self):
        """Lay out the document at its natural text width."""
        type(self).setTextWidth(self, -1)
        type(self).setTextWidth(self, type(self).idealWidth(self))

    def markContentsDirty(self, position, length):
        """Invalidate layout and notify it about the specified character span."""
        start = max(0, int(position))
        extent = max(0, min(int(length), type(self).characterCount(self) - start))
        if extent:
            self._layout.documentChanged(start, extent, extent)

    def size(self):
        """Return the laid-out document size."""
        return _virtual(self._layout, "documentSize")()

    def documentMargin(self):
        """Return the document margin in logical pixels."""
        return self._margin

    def setDocumentMargin(self, margin):
        """Set the margin around the document."""
        margin = max(0., float(margin))
        if self._margin != margin:
            self._margin = margin
            self._layout._invalidate()

    def pageSize(self):
        """Return the current pagination size in document units."""
        return QSizeF(self._page_size)

    def setPageSize(self, size):
        """Set the page size and use its width for text layout."""
        size = QSizeF(size)
        if size != self._page_size or size.width() != self._width:
            self._page_size = size
            self._width = size.width()
            self._layout._invalidate()

    def pageCount(self):
        """Return the number of laid-out pages."""
        return self._layout.pageCount()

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
            type(self).setUndoRedoEnabled(self, False)
            excess = type(self).blockCount(self) - self._maximum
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
                type(self).clearUndoRedoStacks(self)

    def clearUndoRedoStacks(self, stacks=UndoAndRedoStacks):
        """Discard commands from the chosen history stacks."""
        previous = type(self).isUndoAvailable(self), type(self).isRedoAvailable(self)
        if stacks & self.UndoStack:
            self._undo.clear()
        if stacks & self.RedoStack:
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
        accessible_before = type(self).toPlainText(self) if _Accessible._active else None
        previous = self._snapshot()
        old_total = type(self).characterCount(self)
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
            suffix = min(suffix, type(self).characterCount(self) - change.position - (change.removed if reverse else change.added))
        if cursor is not None and cursor.document() is self:
            moved.setdefault(cursor, cursor._position)
            cursor._position, cursor._anchor = command.before_cursor if reverse else command.after_cursor
            cursor._format = cursor._line_hint = cursor._vertical_x = None
        self._notify(previous, start, old_total - start - suffix, type(self).characterCount(self) - start - suffix,
                     moved, False, accessible_before)

    def undo(self, cursor=None):
        """Undo one command and optionally restore the editing cursor."""
        self._replay(cursor, True)

    def redo(self, cursor=None):
        """Reapply one undone command and optionally restore the editing cursor."""
        self._replay(cursor, False)

    def documentLayout(self):
        """Return the document's paragraph layout object."""
        return self._layout

    def setDocumentLayout(self, layout):
        """Install a layout for this document, replacing the current one."""
        if layout is None or layout is self._layout:
            return
        if type(layout).document(layout) is not self:
            raise ValueError("layout belongs to another document")
        old, self._layout = self._layout, layout
        type(old).deleteLater(old)
        _virtual(layout, "documentChanged")(0, 0, type(self).characterCount(self))
        _signal(self, "documentLayoutChanged").emit()

    def drawContents(self, painter, rect=None):
        """Paint the document into an active painter."""
        from .guiapplication import QGuiApplication
        from .palette import QPalette
        from kestrelui.core import QRectF

        app = QGuiApplication.instance()
        palette = app.palette() if isinstance(app, QGuiApplication) else QPalette()
        context = self._layout.PaintContext(palette=palette, clip=QRectF(rect) if rect is not None else QRectF())
        self._layout.draw(painter, context)

    def print_(self, printer):
        """Lay out and print this document using the device's printable rectangle."""
        from ._documentprint import print_document

        print_document(self, printer)

    print = print_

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
        return _virtual(self, "loadResource")(type, resolved)

    def loadResource(self, type, name):
        """Supply an unregistered resource in a subclass."""
        if type == self.ImageResource:
            from pathlib import Path
            from urllib.parse import unquote, urlsplit
            from .image import QImage

            url = urlsplit(_url_string(name))
            if url.scheme not in ("", "file") or url.netloc not in ("", "localhost"):
                return None
            source = Path(unquote(url.path))
            if source.is_file():
                image = QImage(str(source))
                if not image.isNull():
                    return image
        return None

    def setBaseUrl(self, url):
        """Set the base used to resolve relative resource names."""
        url = _url_string(url)
        if url != self._base_url:
            self._base_url = url
            self._layout._invalidate()
            _signal(self, "baseUrlChanged").emit(QUrl(url))

    def baseUrl(self):
        """Return the base resource URL as a string."""
        return self._base_url


def _links(paragraphs):
    return sum(run.format.isAnchor() for block in paragraphs for run in block.runs)


def _word_char(char):
    return char == "_" or char.isalnum()


def _url_string(url):
    return url.toString() if hasattr(url, "toString") else str(url)
