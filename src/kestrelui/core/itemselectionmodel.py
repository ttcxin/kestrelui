"""Rectangular cell selections, interaction flags and selection deltas."""

from collections import defaultdict
from enum import IntFlag

from kestrelui.core._dispatch import _signal, _virtual

from .abstractitemmodel import QModelIndex, QPersistentModelIndex, _ROOT
from .object import QObject
from .qt import Qt
from .signals import Signal


class QItemSelectionRange:
    """Track a rectangular range in a single parent grid."""

    __slots__ = ("_top", "_bottom")

    def __init__(self, topLeft=None, bottomRight=None):
        if isinstance(topLeft, QItemSelectionRange):
            topLeft, bottomRight = topLeft.topLeft(), topLeft.bottomRight()
        elif bottomRight is None:
            bottomRight = topLeft
        self._top = QPersistentModelIndex(topLeft)
        self._bottom = QPersistentModelIndex(bottomRight)

    def topLeft(self):
        """Return the first corner as a persistent index."""
        return QPersistentModelIndex(self._top)

    def bottomRight(self):
        """Return the last corner as a persistent index."""
        return QPersistentModelIndex(self._bottom)

    def top(self):
        """Return the first row of the range."""
        return self._top.row()

    def bottom(self):
        """Return the last row of the range."""
        return self._bottom.row()

    def left(self):
        """Return the first column of the range."""
        return self._top.column()

    def right(self):
        """Return the last column of the range."""
        return self._bottom.column()

    def width(self):
        """Return the number of columns in the range."""
        return self.right() - self.left() + 1 if self.isValid() else 0

    def height(self):
        """Return the number of rows in the range."""
        return self.bottom() - self.top() + 1 if self.isValid() else 0

    def model(self):
        """Return the range's model."""
        return self._top.model()

    def parent(self):
        """Return the parent shared by the cells in this range."""
        return self._top.parent()

    def isValid(self):
        """Return whether both corners describe one ordered rectangle."""
        return (self._top.isValid() and self._bottom.isValid() and self.model() is self._bottom.model()
                and self.parent() == self._bottom.parent()
                and self.top() <= self.bottom() and self.left() <= self.right())

    def isEmpty(self):
        """Return whether the range contains any selectable and enabled cell."""
        return next(self._indexes(), None) is None

    def _rect(self):
        return self.model(), self.parent(), self.top(), self.left(), self.bottom(), self.right()

    def contains(self, index, column=None, parent=_ROOT):
        """Test whether a cell or row, column and parent lies in the range."""
        if column is not None:
            index = _virtual(self.model(), "index")(index, column, parent) if self.isValid() else _ROOT
        return (self.isValid() and index.model() is self.model() and index.parent() == self.parent()
                and self.top() <= index.row() <= self.bottom() and self.left() <= index.column() <= self.right())

    def intersects(self, other):
        """Return whether the two ranges overlap."""
        return self.isValid() and other.isValid() and _intersection(self._rect(), other._rect()) is not None

    def intersected(self, other):
        """Return the shared rectangle."""
        rect = _intersection(self._rect(), other._rect()) if self.isValid() and other.isValid() else None
        return _range_from_rect(rect) if rect is not None else QItemSelectionRange()

    def _indexes(self):
        if self.isValid():
            model, parent, top, left, bottom, right = self._rect()
            for row in range(top, bottom + 1):
                for column in range(left, right + 1):
                    index = _virtual(model, "index")(row, column, parent)
                    if _selectable(index):
                        yield index

    def indexes(self):
        """Return enabled, selectable indexes in row-major order."""
        return list(self._indexes())

    def __eq__(self, other):
        if isinstance(other, QItemSelectionRange):
            return self._top == other._top and self._bottom == other._bottom
        return NotImplemented

    def __lt__(self, other):
        if isinstance(other, QItemSelectionRange):
            return (self._top, self._bottom) < (other._top, other._bottom)
        return NotImplemented


def _selectable(index):
    flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
    return index.isValid() and index.flags() & flags == flags


def _intersection(first, second):
    if first[:2] == second[:2]:
        top, left = max(first[2], second[2]), max(first[3], second[3])
        bottom, right = min(first[4], second[4]), min(first[5], second[5])
        if top <= bottom and left <= right:
            return (*first[:2], top, left, bottom, right)
    return None


def _subtract(rect, cut):
    intersection = _intersection(rect, cut)
    if intersection is None:
        return [rect]
    model, parent, top, left, bottom, right = rect
    _, _, x, y, z, w = intersection
    return [(model, parent, a, b, c, d) for a, b, c, d in (
        (top, left, x - 1, right), (z + 1, left, bottom, right),
        (x, left, z, y - 1), (x, w + 1, z, right),
    ) if a <= c and b <= d]


def _difference(rectangles, cuts):
    for cut in cuts:
        rectangles = [remainder for rect in rectangles for remainder in _subtract(rect, cut)]
    return rectangles


def _merge(rects, incoming, flags):
    if flags & QItemSelectionModel.Toggle:
        return _difference(rects, incoming) + _difference(incoming, rects)
    if flags & QItemSelectionModel.Deselect:
        return _difference(rects, incoming)
    if flags & QItemSelectionModel.Select:
        return rects + _difference(incoming, rects)
    return rects


def _range_from_rect(rect):
    model, parent, top, left, bottom, right = rect
    return QItemSelectionRange(_virtual(model, "index")(top, left, parent), _virtual(model, "index")(bottom, right, parent))


def _rects(selection):
    return [entry._rect() for entry in selection if entry.isValid()]


def _selection_from_rects(rects):
    return QItemSelection(_range_from_rect(rect) for rect in rects)


def _selection_from_indexes(indexes):
    by_row = defaultdict(set)
    for index in indexes:
        if index.isValid():
            by_row[index.model(), index.parent(), index.row()].add(index.column())
    result = QItemSelection()
    # Coalesce horizontal runs, then adjacent rows with the same horizontal extent.
    by_columns = defaultdict(list)
    for (model, parent, row), columns in by_row.items():
        for first, last in _integer_runs(sorted(columns)):
            by_columns[model, parent, first, last].append(row)
    for (model, parent, left, right), rows in by_columns.items():
        for first, last in _integer_runs(sorted(rows)):
            result.append(_range_from_rect((model, parent, first, left, last, right)))
    return result


def _integer_runs(values):
    values = iter(values)
    first = last = next(values, None)
    if first is not None:
        for value in values:
            if value != last + 1:
                yield first, last
                first = value
            last = value
        yield first, last


class QItemSelection(list):
    """A list of rectangular ranges that supports set operations."""

    def __init__(self, topLeft=None, bottomRight=None):
        if isinstance(topLeft, (QModelIndex, QPersistentModelIndex)):
            super().__init__()
            self.select(topLeft, bottomRight)
        else:
            super().__init__(topLeft if topLeft is not None else ())

    def select(self, topLeft, bottomRight):
        """Append the rectangle spanning two cells of a parent grid."""
        if (topLeft.isValid() and bottomRight is not None and bottomRight.isValid()
                and topLeft.model() is bottomRight.model() and topLeft.parent() == bottomRight.parent()):
            model, parent = topLeft.model(), topLeft.parent()
            top, bottom = sorted((topLeft.row(), bottomRight.row()))
            left, right = sorted((topLeft.column(), bottomRight.column()))
            self.append(_range_from_rect((model, parent, top, left, bottom, right)))

    def contains(self, index):
        """Return whether a selectable cell is in any range."""
        return _selectable(index) and any(entry.contains(index) for entry in self)

    def indexes(self):
        """Return the distinct enabled, selectable indexes."""
        return list(dict.fromkeys(index for entry in self for index in entry._indexes()))

    def first(self):
        """Return the first stored selection range."""
        return self[0]

    def last(self):
        """Return the last stored selection range."""
        return self[-1]

    def isEmpty(self):
        """Return whether the list contains any ranges."""
        return not self

    def indexOf(self, value, from_=0):
        """Find the first matching range beginning at the requested index."""
        start = max(0, len(self) + from_) if from_ < 0 else from_
        return next((i for i in range(start, len(self)) if self[i] == value), -1)

    def lastIndexOf(self, value, from_=-1):
        """Find the last matching range at or before the requested index."""
        start = len(self) + from_ if from_ < 0 else min(from_, len(self) - 1)
        return next((i for i in range(start, -1, -1) if self[i] == value), -1)

    def move(self, from_, to):
        """Move a stored range from one index to another."""
        self.insert(to, self.pop(from_))

    def prepend(self, value):
        """Insert a stored range before the first range."""
        self.insert(0, value)

    def removeAll(self, value):
        """Remove each matching range and return the number removed."""
        previous = len(self)
        self[:] = [entry for entry in self if entry != value]
        return previous - len(self)

    def removeAt(self, index):
        """Remove the range at an index."""
        del self[index]

    def replace(self, index, value):
        """Store a different range at an existing index."""
        self[index] = value

    def swap(self, other):
        """Exchange the stored ranges with another selection."""
        self[:], other[:] = other[:], self[:]

    def takeAt(self, index):
        """Remove and return the indexed range."""
        return self.pop(index)

    def takeFirst(self):
        """Remove and return the first stored range."""
        return self.pop(0)

    def takeLast(self):
        """Remove and return the last stored range."""
        return self.pop()

    def merge(self, other, command):
        """Apply Select, Deselect or Toggle to another selection."""
        self[:] = _selection_from_rects(_merge(_rects(self), _rects(other), command))

    @staticmethod
    def split(range, other, result):
        """Append the portions of a range outside the other range."""
        if range.isValid():
            cuts = [other._rect()] if other.isValid() else []
            result.extend(_selection_from_rects(_difference([range._rect()], cuts)))


class QItemSelectionModel(QObject):
    """Maintain committed selection, interactive selection and one current cell."""

    class SelectionFlag(IntFlag):
        """Set operations and scope modifiers for a selection command."""

        NoUpdate = 0
        Clear = 1
        Select = 2
        Deselect = 4
        Toggle = 8
        Current = 16
        Rows = 32
        Columns = 64
        SelectCurrent = Select | Current
        ToggleCurrent = Toggle | Current
        ClearAndSelect = Clear | Select

    SelectionFlags = SelectionFlag
    NoUpdate, Clear, Select, Deselect, Toggle, Current, Rows, Columns = (
        SelectionFlag.NoUpdate, SelectionFlag.Clear, SelectionFlag.Select, SelectionFlag.Deselect,
        SelectionFlag.Toggle, SelectionFlag.Current, SelectionFlag.Rows, SelectionFlag.Columns)
    SelectCurrent = SelectionFlag.SelectCurrent
    ToggleCurrent = SelectionFlag.ToggleCurrent
    ClearAndSelect = SelectionFlag.ClearAndSelect

    selectionChanged = Signal(QItemSelection, QItemSelection)
    currentChanged = Signal(QModelIndex, QModelIndex)
    currentRowChanged = Signal(QModelIndex, QModelIndex)
    currentColumnChanged = Signal(QModelIndex, QModelIndex)
    modelChanged = Signal(object)

    def __init__(self, model=None, parent=None):
        super().__init__(parent)
        self._model = None
        self._current = QPersistentModelIndex()
        self._committed = QItemSelection()
        self._active = QItemSelection()
        self._active_command = self.NoUpdate
        self._links = []
        self._layout_snapshot = None
        type(self).setModel(self, model)

    def model(self):
        """Return the model whose cells are selected."""
        return self._model

    def setModel(self, model):
        """Replace the source model, clearing selection and current index."""
        if self._model is model:
            return
        for signal, connection in self._links:
            signal.disconnect(connection)
        self._links.clear()
        _virtual(self, "reset")()
        self._model = model
        if model is not None:
            for name, slot in (
                ("modelReset", _virtual(self, "reset")), ("destroyed", self._model_destroyed),
                ("layoutAboutToBeChanged", self._layout_begin), ("layoutChanged", self._layout_end),
                ("rowsAboutToBeInserted", self._rows_inserted),
                ("columnsAboutToBeInserted", self._columns_inserted),
                ("rowsAboutToBeRemoved", self._rows_removed),
                ("columnsAboutToBeRemoved", self._columns_removed),
                ("rowsAboutToBeMoved", self._rows_moved),
                ("columnsAboutToBeMoved", self._columns_moved),
            ):
                signal = _signal(model, name)
                self._links.append((signal, signal.connect(slot)))
        _signal(self, "modelChanged").emit(model)

    def _model_destroyed(self, *args):
        if not self._destroying:
            type(self).setModel(self, None)

    def _effective(self):
        return _merge(_rects(self._committed), _rects(self._active), self._active_command)

    def selection(self):
        """Return the current effective selection ranges."""
        return _selection_from_rects(self._effective())

    def select(self, selection, command):
        """Apply selection flags to an index or set of selection ranges."""
        if self._model is None:
            return
        if isinstance(selection, (QModelIndex, QPersistentModelIndex)):
            selection = QItemSelection(selection, selection)
        command = self.SelectionFlag(command)
        before = self._effective()
        if command & self.Clear:
            self._committed, self._active = QItemSelection(), QItemSelection()
            self._active_command = self.NoUpdate
        elif not command & self.Current:
            self._committed = _selection_from_rects(before)
            self._active, self._active_command = QItemSelection(), self.NoUpdate
        if command & (self.Select | self.Deselect | self.Toggle):
            incoming = []
            for model, parent, top, left, bottom, right in _rects(selection):
                if model is not self._model:
                    continue
                if command & self.Rows:
                    left, right = 0, _virtual(model, "columnCount")(parent) - 1
                if command & self.Columns:
                    top, bottom = 0, _virtual(model, "rowCount")(parent) - 1
                if left <= right and top <= bottom:
                    rect = (model, parent, top, left, bottom, right)
                    incoming.extend(_difference([rect], incoming))
            self._active, self._active_command = _selection_from_rects(incoming), command
        self._emit_delta(before, self._effective())

    def _emit_delta(self, before, after):
        selected = _difference(after, before)
        deselected = _difference(before, after)
        if selected or deselected:
            _signal(self, "selectionChanged").emit(_selection_from_rects(selected), _selection_from_rects(deselected))

    def currentIndex(self):
        """Return the current cell independently of selection."""
        return QModelIndex(self._current)

    def setCurrentIndex(self, index, command):
        """Set the current cell and optionally select it."""
        if index.isValid() and index.model() is not self._model:
            return
        index = QModelIndex(index)
        previous = type(self).currentIndex(self)
        self._current = QPersistentModelIndex(index)
        if command:
            _virtual(self, "select")(index, command)
        if index != previous:
            _signal(self, "currentChanged").emit(index, previous)
            if index.row() != previous.row() or index.parent() != previous.parent():
                _signal(self, "currentRowChanged").emit(index, previous)
            if index.column() != previous.column() or index.parent() != previous.parent():
                _signal(self, "currentColumnChanged").emit(index, previous)

    def isSelected(self, index):
        """Check whether a selectable index is selected."""
        if index.model() is not self._model or not index.isValid():
            return False
        parent, row, column = index.parent(), index.row(), index.column()
        return (any(grid == parent and top <= row <= bottom and left <= column <= right
                    for _, grid, top, left, bottom, right in self._effective()) and _selectable(index))

    def isRowSelected(self, row, parent=_ROOT):
        """Check whether every selectable cell in a row is selected."""
        return self._axis_selected(row, parent, False)

    def isColumnSelected(self, column, parent=_ROOT):
        """Check whether every selectable cell in a column is selected."""
        return self._axis_selected(column, parent, True)

    def _axis_selected(self, position, parent, columns):
        model = self._model
        if model is None:
            return False
        size = _virtual(model, "rowCount")(parent) if columns else _virtual(model, "columnCount")(parent)
        found = False
        for other in range(size):
            index = _virtual(model, "index")(other, position, parent) if columns else _virtual(model, "index")(position, other, parent)
            if _selectable(index):
                if not type(self).isSelected(self, index):
                    return False
                found = True
        return found

    def rowIntersectsSelection(self, row, parent=_ROOT):
        """Return whether any selected cell lies in a row."""
        return any(grid == parent and top <= row <= bottom
                   for _, grid, top, _, bottom, _ in self._effective())

    def columnIntersectsSelection(self, column, parent=_ROOT):
        """Return whether any selected cell lies in a column."""
        return any(grid == parent and left <= column <= right
                   for _, grid, _, left, _, right in self._effective())

    def selectedIndexes(self):
        """Return enabled, selectable cells in the selection."""
        return type(self).selection(self).indexes()

    def _selected_axis(self, other, columns):
        result, seen = [], set()
        for model, parent, top, left, bottom, right in self._effective():
            positions = range(left, right + 1) if columns else range(top, bottom + 1)
            for position in positions:
                key = parent, position
                if key not in seen and self._axis_selected(position, parent, columns):
                    index = _virtual(model, "index")(other, position, parent) if columns else _virtual(model, "index")(position, other, parent)
                    if index.isValid():
                        result.append(index)
                seen.add(key)
        return result

    def selectedRows(self, column=0):
        """Return one index from each fully selected row."""
        return self._selected_axis(column, False)

    def selectedColumns(self, row=0):
        """Return one index from each fully selected column."""
        return self._selected_axis(row, True)

    def hasSelection(self):
        """Return whether at least one selectable cell is selected."""
        return any(not entry.isEmpty() for entry in type(self).selection(self))

    def clearSelection(self):
        """Clear the selection and emit its delta."""
        _virtual(self, "select")(QItemSelection(), self.Clear)

    def clearCurrentIndex(self):
        """Clear the current cell without changing selected cells."""
        _virtual(self, "setCurrentIndex")(_ROOT, self.NoUpdate)

    def clear(self):
        """Clear both current cell and selection with notifications."""
        type(self).clearSelection(self)
        _virtual(self, "clearCurrentIndex")()

    def reset(self):
        """Clear current and selected cells without emitting signals."""
        self._current = QPersistentModelIndex()
        self._committed, self._active = QItemSelection(), QItemSelection()
        self._active_command = self.NoUpdate

    def _layout_begin(self, *args):
        # A sort can separate adjacent selected cells or reverse the corners.
        self._layout_snapshot = [[QPersistentModelIndex(i) for i in selection.indexes()]
                                 for selection in (self._committed, self._active)]

    def _layout_end(self, *args):
        if self._layout_snapshot is not None:
            self._committed, self._active = [
                _selection_from_indexes(QModelIndex(index) for index in group)
                for group in self._layout_snapshot]
            self._layout_snapshot = None

    def _partition(self, parent, axis, *cuts):
        for name in ("_committed", "_active"):
            rectangles = _rects(getattr(self, name))
            for cut in cuts:
                parts = []
                for rect in rectangles:
                    if rect[1] == parent and rect[axis] < cut <= rect[axis + 2]:
                        start, end = list(rect), list(rect)
                        start[axis + 2], end[axis] = cut - 1, cut
                        parts.extend((tuple(start), tuple(end)))
                    else:
                        parts.append(rect)
                rectangles = parts
            setattr(self, name, _selection_from_rects(rectangles))

    def _rows_inserted(self, parent, first, last):
        self._partition(parent, 2, first)

    def _columns_inserted(self, parent, first, last):
        self._partition(parent, 3, first)

    def _rows_moved(self, parent, first, last, destination, position):
        self._partition(parent, 2, first, last + 1)
        self._partition(destination, 2, position)

    def _columns_moved(self, parent, first, last, destination, position):
        self._partition(parent, 3, first, last + 1)
        self._partition(destination, 3, position)

    def _remove(self, parent, axis, first, last):
        def removed_ancestor(index):
            while index.isValid():
                if index.parent() == parent:
                    value = index.column() if axis == 3 else index.row()
                    return first <= value <= last
                index = index.parent()
            return False

        before = self._effective()
        self._partition(parent, axis, first, last + 1)
        for name in ("_committed", "_active"):
            selection = getattr(self, name)
            setattr(self, name, QItemSelection(
                entry for entry in selection if not removed_ancestor(entry._top)))
        self._emit_delta(before, self._effective())
        current = type(self).currentIndex(self)
        if removed_ancestor(current):
            model = self._model
            count = _virtual(model, "rowCount")(parent) if axis == 2 else _virtual(model, "columnCount")(parent)
            coordinate = last + 1 if last + 1 < count else first - 1
            index = current
            while index.parent() != parent:
                index = index.parent()
            adjacent = index.siblingAtRow(coordinate) if axis == 2 else index.siblingAtColumn(coordinate)
            _virtual(self, "setCurrentIndex")(adjacent, self.NoUpdate)

    def _rows_removed(self, parent, first, last):
        self._remove(parent, 2, first, last)

    def _columns_removed(self, parent, first, last):
        self._remove(parent, 3, first, last)
