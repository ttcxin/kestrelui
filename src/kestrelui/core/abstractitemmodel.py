"""Index values and notification transactions for hierarchical models."""

import fnmatch
import re
from enum import IntEnum, IntFlag
from weakref import WeakValueDictionary

from kestrelui.core._dispatch import _signal, _virtual

from ._model_mime import ITEM_DATA, make_mime, read_mime
from .geometry import QSize
from .object import QObject
from .qt import Qt
from .signals import Signal, _BoundSignal
from .variant import _unwrap_variant


class QModelIndex:
    """Identify a cell using coordinates and a model-defined token."""

    __slots__ = ("_row", "_column", "_model", "_token")

    def __init__(self, other=None):
        if isinstance(other, QPersistentModelIndex):
            other = other._index
        if isinstance(other, QModelIndex):
            self._row, self._column, self._model, self._token = other._key()
        else:
            self._row, self._column, self._model, self._token = -1, -1, None, None

    def _key(self):
        return self._row, self._column, self._model, self._token

    def _identity(self):
        return self._row, self._column, id(self._model), self.internalId()

    def row(self):
        """Return the zero-based row."""
        return self._row

    def column(self):
        """Return the zero-based column."""
        return self._column

    def model(self):
        """Return the model that created this index."""
        return self._model

    def internalPointer(self):
        """Return the object token supplied by the model."""
        return None if isinstance(self._token, int) else self._token

    def internalId(self):
        """Return the integer representation of the model token."""
        token = self._token
        return token if isinstance(token, int) else id(token) if token is not None else 0

    def isValid(self):
        """Return whether this index names a cell."""
        return self._model is not None and self._row >= 0 and self._column >= 0

    def parent(self):
        """Return the parent cell, or an invalid index for a top-level cell."""
        return _virtual(self._model, "parent")(self) if self.isValid() else QModelIndex()

    def child(self, row, column):
        """Return a cell directly below this index if it is valid."""
        return _virtual(self._model, "index")(row, column, self) if self.isValid() else QModelIndex()

    def sibling(self, row, column):
        """Return another cell under this cell's parent."""
        return _virtual(self._model, "sibling")(row, column, self) if self.isValid() else QModelIndex()

    def siblingAtRow(self, row):
        """Return a sibling at the same column."""
        return self.sibling(row, self._column)

    def siblingAtColumn(self, column):
        """Return a sibling at the same row."""
        return self.sibling(self._row, column)

    def data(self, role=Qt.DisplayRole):
        """Read a role from this cell."""
        return _unwrap_variant(_virtual(self._model, "data")(self, role)) if self.isValid() else None

    def flags(self):
        """Read the cell's item flags."""
        return _virtual(self._model, "flags")(self) if self.isValid() else Qt.NoItemFlags

    def __eq__(self, other):
        if isinstance(other, QPersistentModelIndex):
            other = other._index
        return self._identity() == other._identity() if isinstance(other, QModelIndex) else NotImplemented

    def __lt__(self, other):
        if isinstance(other, QPersistentModelIndex):
            other = other._index
        return self._identity() < other._identity() if isinstance(other, QModelIndex) else NotImplemented

    def __hash__(self):
        return hash(self._identity())

    def __repr__(self):
        return f"{type(self).__name__}({self.row()}, {self.column()})"


class QPersistentModelIndex:
    """Track a cell while its model inserts, removes, moves or reorders items."""

    __slots__ = ("_index", "__weakref__")

    def __init__(self, index=None):
        self._index = QModelIndex(index)
        if self._index.isValid():
            self._index.model()._persistent[id(self)] = self

    def row(self):
        """Return the current row."""
        return self._index.row()

    def column(self):
        """Return the current column."""
        return self._index.column()

    def model(self):
        """Return the current model."""
        return self._index.model()

    def parent(self):
        """Return the current parent."""
        return self._index.parent()

    def child(self, row, column):
        """Return a child of the cell's current position."""
        return self._index.child(row, column)

    def sibling(self, row, column):
        """Return a sibling of the current cell."""
        return self._index.sibling(row, column)

    def siblingAtRow(self, row):
        """Return a sibling at the current column."""
        return self._index.siblingAtRow(row)

    def siblingAtColumn(self, column):
        """Return a sibling at the current row."""
        return self._index.siblingAtColumn(column)

    def internalPointer(self):
        """Return the current object token."""
        return self._index.internalPointer()

    def internalId(self):
        """Return the current integer token."""
        return self._index.internalId()

    def isValid(self):
        """Return whether the tracked cell is still present."""
        return self._index.isValid()

    def data(self, role=Qt.DisplayRole):
        """Read a role from the tracked cell."""
        return self._index.data(role)

    def flags(self):
        """Read the tracked cell's flags."""
        return self._index.flags()

    def __eq__(self, other):
        return self._index == other

    def __lt__(self, other):
        return self._index < other

    def __hash__(self):
        return hash(self._index)

    def __repr__(self):
        return f"{type(self).__name__}({self.row()}, {self.column()})"


_ROOT = QModelIndex()


def _path(index):
    parts = []
    while index.isValid():
        parts.append((index.row(), index.column()))
        index = index.parent()
    return tuple(reversed(parts))


def _change_path(path, axis, kind, source, first, last, destination, child):
    depth = len(source)
    count = last - first + 1
    def shift(parts, parent, start, delta):
        length = len(parent)
        if len(parts) > length and parts[:length] == parent and parts[length][axis] >= start:
            cell = list(parts[length])
            cell[axis] += delta
            return parts[:length] + (tuple(cell),) + parts[length + 1:]
        return parts

    if kind == "Insert":
        return shift(path, source, first, count)
    if kind == "Remove":
        if len(path) > depth and path[:depth] == source and first <= path[depth][axis] <= last:
            return None
        return shift(path, source, last + 1, -count)
    target = shift(destination, source, last + 1, -count)
    start = child - count if source == destination and child > last else child
    if len(path) > depth and path[:depth] == source and first <= path[depth][axis] <= last:
        cell = list(path[depth])
        cell[axis] += start - first
        return target + (tuple(cell),) + path[depth + 1:]
    return shift(shift(path, source, last + 1, -count), target, start, count)


class _ModelBoundSignal(_BoundSignal):
    def emit(self, *args):
        supplied = len(args) - self._signal.required
        defaults = self._signal.defaults[max(0, supplied):]
        super().emit(*args, *(value() if callable(value) else value for value in defaults))


class _ModelSignal(Signal):
    def __init__(self, *types, defaults):
        super().__init__(*types)
        self.defaults = defaults
        self.required = len(types) - len(defaults)

    def __get__(self, instance, owner=None):
        return self if instance is None else _ModelBoundSignal(instance, self, 0)


class QAbstractItemModel(QObject):
    """Base protocol for role-based hierarchical data and structural changes."""

    class LayoutChangeHint(IntEnum):
        """Describe the axis affected by a layout change."""

        NoLayoutChangeHint, VerticalSortHint, HorizontalSortHint = range(3)

    NoLayoutChangeHint, VerticalSortHint, HorizontalSortHint = LayoutChangeHint

    class CheckIndexOption(IntFlag):
        """Control the structural checks applied to an index."""

        NoOption, IndexIsValid, DoNotUseParent, ParentIsInvalid = (0, 1, 2, 4)

    CheckIndexOptions = CheckIndexOption

    dataChanged = _ModelSignal(QModelIndex, QModelIndex, list, defaults=(list,))
    headerDataChanged = Signal(Qt.Orientation, int, int)
    rowsAboutToBeInserted = Signal(QModelIndex, int, int)
    rowsInserted = Signal(QModelIndex, int, int)
    rowsAboutToBeRemoved = Signal(QModelIndex, int, int)
    rowsRemoved = Signal(QModelIndex, int, int)
    rowsAboutToBeMoved = Signal(QModelIndex, int, int, QModelIndex, int)
    rowsMoved = Signal(QModelIndex, int, int, QModelIndex, int)
    columnsAboutToBeInserted = Signal(QModelIndex, int, int)
    columnsInserted = Signal(QModelIndex, int, int)
    columnsAboutToBeRemoved = Signal(QModelIndex, int, int)
    columnsRemoved = Signal(QModelIndex, int, int)
    columnsAboutToBeMoved = Signal(QModelIndex, int, int, QModelIndex, int)
    columnsMoved = Signal(QModelIndex, int, int, QModelIndex, int)
    modelAboutToBeReset = Signal()
    modelReset = Signal()
    layoutAboutToBeChanged = _ModelSignal(list, LayoutChangeHint, defaults=(list, NoLayoutChangeHint))
    layoutChanged = _ModelSignal(list, LayoutChangeHint, defaults=(list, NoLayoutChangeHint))

    def __init__(self, parent=None):
        super().__init__(parent)
        self._persistent = WeakValueDictionary()
        self._transactions = []
        self._mime_types = [ITEM_DATA]
        self._drop_actions = Qt.CopyAction

    def createIndex(self, row, column, object=None):
        """Build an index with an optional Python object or integer token."""
        index = QModelIndex()
        index._row, index._column, index._model, index._token = row, column, self, object
        return index

    def checkIndex(self, index, options=CheckIndexOption.NoOption):
        """Check that an index belongs to this model and lies within its parent."""
        option = self.CheckIndexOption
        if not index.isValid():
            return not bool(options & option.IndexIsValid)
        if index.model() is not self:
            return False
        if options & option.DoNotUseParent:
            return True
        parent = _virtual(self, "parent")(index)
        return (not (options & option.ParentIsInvalid and parent.isValid())
                and index.row() < _virtual(self, "rowCount")(parent)
                and index.column() < _virtual(self, "columnCount")(parent))

    def index(self, row, column, parent=_ROOT):
        """Return the model index for a cell."""
        return QModelIndex()

    def parent(self, index=None):
        """Return the parent index, or the QObject parent with no argument."""
        return super().parent() if index is None else QModelIndex()

    def sibling(self, row, column, index):
        """Return a cell sharing the given index's parent."""
        return _virtual(self, "index")(row, column, index.parent())

    def rowCount(self, parent=_ROOT):
        """Return the row count under a parent."""
        return 0

    def columnCount(self, parent=_ROOT):
        """Return the column count under a parent."""
        return 0

    def hasIndex(self, row, column, parent=_ROOT):
        """Check whether the coordinates are within the parent."""
        return ((not parent.isValid() or parent.model() is self)
                and 0 <= row < _virtual(self, "rowCount")(parent) and 0 <= column < _virtual(self, "columnCount")(parent))

    def hasChildren(self, parent=_ROOT):
        """Return whether this parent contains any cells."""
        return _virtual(self, "rowCount")(parent) > 0 and _virtual(self, "columnCount")(parent) > 0

    def data(self, index, role=Qt.DisplayRole):
        """Return the value of a cell's role."""
        return None

    def setData(self, index, value, role=Qt.EditRole):
        """Set a role and return whether it was accepted."""
        return False

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """Return the default one-based section label."""
        return section + 1 if role == Qt.DisplayRole else None

    def setHeaderData(self, section, orientation, value, role=Qt.EditRole):
        """Set the role of a header section."""
        return False

    def flags(self, index):
        """Return the available interactions for a cell."""
        return Qt.ItemIsSelectable | Qt.ItemIsEnabled if index.isValid() else Qt.NoItemFlags

    def canFetchMore(self, parent):
        """Return whether more rows are available."""
        return False

    def fetchMore(self, parent):
        """Fetch any additional rows for this parent."""

    def insertRows(self, row, count, parent=_ROOT):
        """Insert rows under a parent."""
        return False

    def insertColumns(self, column, count, parent=_ROOT):
        """Insert columns under a parent."""
        return False

    def removeRows(self, row, count, parent=_ROOT):
        """Remove rows under a parent."""
        return False

    def removeColumns(self, column, count, parent=_ROOT):
        """Remove columns under a parent."""
        return False

    def moveRows(self, sourceParent, sourceRow, count, destinationParent, destinationChild):
        """Move consecutive rows to the destination parent."""
        return False

    def moveColumns(self, sourceParent, sourceColumn, count, destinationParent, destinationChild):
        """Move consecutive columns to the destination parent."""
        return False

    def insertRow(self, row, parent=_ROOT):
        """Insert a single row."""
        return _virtual(self, "insertRows")(row, 1, parent)

    def insertColumn(self, column, parent=_ROOT):
        """Insert a single column."""
        return _virtual(self, "insertColumns")(column, 1, parent)

    def removeRow(self, row, parent=_ROOT):
        """Remove a single row."""
        return _virtual(self, "removeRows")(row, 1, parent)

    def removeColumn(self, column, parent=_ROOT):
        """Remove a single column."""
        return _virtual(self, "removeColumns")(column, 1, parent)

    def moveRow(self, sourceParent, sourceRow, destinationParent, destinationChild):
        """Move a single row."""
        return _virtual(self, "moveRows")(sourceParent, sourceRow, 1, destinationParent, destinationChild)

    def moveColumn(self, sourceParent, sourceColumn, destinationParent, destinationChild):
        """Move a single column."""
        return _virtual(self, "moveColumns")(sourceParent, sourceColumn, 1, destinationParent, destinationChild)

    def sort(self, column, order=Qt.AscendingOrder):
        """Sort by a model column, if supported."""

    def match(self, start, role, value, hits=1, flags=Qt.MatchStartsWith | Qt.MatchWrap):
        """Find role values starting at the supplied model index."""
        if start.model() is not self or hits == 0:
            return []
        parent, column = start.parent(), start.column()
        count = _virtual(self, "rowCount")(parent)
        rows = list(range(start.row(), count))
        if flags & Qt.MatchWrap:
            rows.extend(range(start.row()))
        pending = [iter(_virtual(self, "index")(row, column, parent) for row in rows)]
        result = []
        while pending:
            index = next(pending[-1], None)
            if index is None:
                pending.pop()
                continue
            if _matches(index.data(role), value, flags):
                result.append(index)
                if len(result) == hits:
                    break
            if flags & Qt.MatchRecursive:
                child_parent = index.siblingAtColumn(0)
                pending.append(iter([_virtual(self, "index")(row, column, child_parent)
                                     for row in range(_virtual(self, "rowCount")(child_parent))]))
        return result

    def roleNames(self):
        """Return the default role names used by property-based clients."""
        return {Qt.DisplayRole: b"display", Qt.DecorationRole: b"decoration", Qt.EditRole: b"edit",
                Qt.ToolTipRole: b"toolTip", Qt.StatusTipRole: b"statusTip", Qt.WhatsThisRole: b"whatsThis"}

    def buddy(self, index):
        """Return the cell that should be edited for this index."""
        return index

    def span(self, index):
        """Return the number of columns and rows occupied by this index."""
        return QSize(1, 1)

    def itemData(self, index):
        """Read the populated standard roles of an item."""
        values = ((role, _virtual(self, "data")(index, role)) for role in range(Qt.UserRole))
        return {role: value for role, value in values if value is not None}

    def setItemData(self, index, roles):
        """Set each supplied role and report whether all were accepted."""
        return all([_virtual(self, "setData")(index, _unwrap_variant(value), role) for role, value in roles.items()])


    def encodeData(self, indexes, stream):
        """Write ordered index coordinates and role maps to a data stream."""
        for index in sorted(indexes, key=_path):
            if index.isValid() and index.model() is self:
                roles = _virtual(self, "itemData")(index)
                stream.writeInt32(index.row())
                stream.writeInt32(index.column())
                stream.writeUInt32(len(roles))
                for role, value in sorted(roles.items()):
                    stream.writeInt32(role)
                    stream.writeQVariant(value)

    def decodeData(self, row, column, parent, stream):
        """Insert a block of streamed item-role data into the model."""
        records = {}
        while not stream.atEnd():
            source_row = stream.readInt32()
            source_col = stream.readInt32()
            count = stream.readUInt32()
            if min(source_row, source_col) < 0 or count > 65536:
                return False
            roles = {}
            for _ in range(count):
                role = stream.readInt32()
                roles[role] = stream.readQVariant()
                if stream.status() != stream.Ok:
                    return False
            if stream.status() != stream.Ok:
                return False
            records.setdefault(source_row, {})[source_col] = roles
        if not records:
            return False
        row = _virtual(self, "rowCount")(parent) if row < 0 else min(row, _virtual(self, "rowCount")(parent))
        column = max(0, column)
        first_column = min(min(cells) for cells in records.values())
        if not _virtual(self, "insertRows")(row, len(records), parent):
            return False
        for offset, key in enumerate(sorted(records)):
            for source_col, roles in records[key].items():
                index = _virtual(self, "index")(row + offset, column + source_col - first_column, parent)
                if index.isValid():
                    _virtual(self, "setItemData")(index, roles)
        return True

    def submit(self):
        """Accept pending model changes by default for immediately stored data."""
        return not self._deleted

    def revert(self):
        """Discard cached transactions, if implemented by a model subclass."""
        self._check_alive()

    def resetInternalData(self):
        """Handle cache invalidation after the model's structure is reset."""
        self._check_alive()

    def mimeTypes(self):
        """Return the stored MIME formats."""
        return list(self._mime_types)

    def setMimeTypes(self, types):
        """Store the MIME formats supported by the model."""
        self._mime_types = list(types)

    def mimeData(self, indexes):
        """Encode the indexes and their populated roles into a MIME payload."""
        return make_mime(self, indexes)

    def _mime_drop_plan(self, data, action, row, column, parent):
        if (ITEM_DATA not in _virtual(self, "mimeTypes")() or action not in (Qt.CopyAction, Qt.MoveAction, Qt.LinkAction)
                or not action & _virtual(self, "supportedDropActions")()
                or parent.isValid() and parent.model() is not self or row < -1 or column < -1
                or row > _virtual(self, "rowCount")(parent)):
            return None
        records = read_mime(data)
        if not records:
            return None
        overwrite = row == -1 and parent.isValid()
        if overwrite:
            row, column, parent = parent.row(), parent.column(), parent.parent()
            if row + len(records) > _virtual(self, "rowCount")(parent):
                return None
        else:
            row = _virtual(self, "rowCount")(parent) if row < 0 else row
            column = max(0, column)
        first = min(min(cells) for cells in records)
        last = max(max(cells) for cells in records)
        width = column + last - first + 1
        return records, row, column, parent, first, width, overwrite

    def canDropMimeData(self, data, action, row, column, parent):
        """Check the action, destination geometry, and item data format."""
        if action == Qt.IgnoreAction:
            return True
        if (type(self).dropMimeData is not QAbstractItemModel.dropMimeData
                and action & _virtual(self, "supportedDropActions")()
                and any(kind != ITEM_DATA and data.hasFormat(kind) for kind in _virtual(self, "mimeTypes")())):
            return True
        plan = self._mime_drop_plan(data, action, row, column, parent)
        return plan is not None and plan[5] <= _virtual(self, "columnCount")(plan[3])

    def dropMimeData(self, data, action, row, column, parent):
        """Insert incoming rows or write into the cells at an on-item drop."""
        if not _virtual(self, "canDropMimeData")(data, action, row, column, parent):
            return False
        if action == Qt.IgnoreAction:
            return True
        records = read_mime(data)
        first_column = min(min(cells) for cells in records)
        if row == -1 and parent.isValid():
            row, column, parent = parent.row(), parent.column(), parent.parent()
            if row + len(records) > _virtual(self, "rowCount")(parent):
                return False
            inserted = False
        else:
            row = _virtual(self, "rowCount")(parent) if row < 0 else row
            column = max(0, column)
            inserted = _virtual(self, "insertRows")(row, len(records), parent)
            if not inserted:
                return False
        changes = [(_virtual(self, "index")(row + i, column + source - first_column, parent), roles)
                   for i, cells in enumerate(records) for source, roles in cells.items()]
        previous = [(index, _virtual(self, "itemData")(index), roles) for index, roles in changes] if not inserted else []
        for index, roles in changes:
            if not _virtual(self, "setItemData")(index, roles):
                if inserted:
                    _virtual(self, "removeRows")(row, len(records), parent)
                else:
                    for cell, original, incoming in previous:
                        _virtual(self, "setItemData")(cell, {role: original.get(role) for role in incoming})
                return False
        return True

    def supportedDragActions(self):
        """Return the actions this model offers when it is dragged."""
        return _virtual(self, "supportedDropActions")()

    def supportedDropActions(self):
        """Return the stored drop actions."""
        return self._drop_actions

    def setSupportedDropActions(self, actions):
        """Store the drop actions supported by the model."""
        self._drop_actions = Qt.DropAction(actions)

    def persistentIndexList(self):
        """Return the distinct model indexes currently tracked."""
        return list(dict.fromkeys(p._index for p in self._persistent.values() if p.isValid()))

    def changePersistentIndex(self, from_, to):
        """Remap each persistent index matching the old cell."""
        type(self).changePersistentIndexList(self, [from_], [to])

    def changePersistentIndexList(self, from_, to):
        """Remap persistent indexes simultaneously, including swaps."""
        mapping = dict(zip(from_, to, strict=True))
        for persistent in list(self._persistent.values()):
            if persistent._index in mapping:
                persistent._index = QModelIndex(mapping[persistent._index])

    def _at_path(self, path):
        index = _ROOT
        if path is not None:
            for row, column in path:
                index = _virtual(self, "index")(row, column, index)
                if not index.isValid():
                    break
        return index

    def _begin(self, axis, kind, parent, first, last, *move):
        args = (QModelIndex(parent), first, last, *move)
        axis_name = "rows" if axis == 0 else "columns"
        suffix = {"Insert": "Inserted", "Remove": "Removed", "Move": "Moved"}[kind]
        source_path = _path(parent)
        destination_path = _path(move[0]) if move else None
        _signal(self, axis_name + "AboutToBe" + suffix).emit(*args)
        snapshot = [(persistent, _path(persistent)) for persistent in self._persistent.values()
                    if persistent.isValid()]
        self._transactions.append((axis, kind, source_path, destination_path, args, snapshot,
                                   axis_name + suffix))

    def _end(self):
        axis, kind, source, destination, args, snapshot, signal = self._transactions.pop()
        first, last = args[1:3]
        child = args[4] if destination is not None else 0
        for persistent, path in snapshot:
            new_path = _change_path(path, axis, kind, source, first, last, destination, child)
            persistent._index = self._at_path(new_path)
        if destination is not None and source != destination:
            # The source or destination parent can itself shift on the changed axis.
            src = self._at_path(_change_path(source, axis, kind, source, first, last, destination, child))
            dst = self._at_path(_change_path(destination, axis, kind, source, first, last, destination, child))
            args = src, first, last, dst, child
        _signal(self, signal).emit(*args)

    def beginInsertRows(self, parent, first, last):
        """Announce a contiguous row insertion before changing storage."""
        self._begin(0, "Insert", parent, first, last)

    def endInsertRows(self):
        """Finish a row insertion and notify observers."""
        self._end()

    def beginRemoveRows(self, parent, first, last):
        """Announce a contiguous row removal before changing storage."""
        self._begin(0, "Remove", parent, first, last)

    def endRemoveRows(self):
        """Finish a row removal and notify observers."""
        self._end()

    def beginInsertColumns(self, parent, first, last):
        """Announce a contiguous column insertion."""
        self._begin(1, "Insert", parent, first, last)

    def endInsertColumns(self):
        """Finish a column insertion and notify observers."""
        self._end()

    def beginRemoveColumns(self, parent, first, last):
        """Announce a contiguous column removal."""
        self._begin(1, "Remove", parent, first, last)

    def endRemoveColumns(self):
        """Finish a column removal and notify observers."""
        self._end()

    def _begin_move(self, axis, source, first, last, destination, child):
        count = _virtual(self, 'rowCount') if axis == 0 else _virtual(self, 'columnCount')
        if any(index.isValid() and index.model() is not self for index in (source, destination)):
            return False
        if not (0 <= first <= last < count(source) and 0 <= child <= count(destination)):
            return False
        if source == destination and first <= child <= last + 1:
            return False
        src, dst = _path(source), _path(destination)
        if len(dst) > len(src) and dst[:len(src)] == src and first <= dst[len(src)][axis] <= last:
            return False
        self._begin(axis, "Move", source, first, last, QModelIndex(destination), child)
        return True

    def beginMoveRows(self, sourceParent, sourceFirst, sourceLast, destinationParent, destinationChild):
        """Validate and announce a contiguous row move."""
        return self._begin_move(0, sourceParent, sourceFirst, sourceLast, destinationParent, destinationChild)

    def endMoveRows(self):
        """Finish a row move and notify observers."""
        self._end()

    def beginMoveColumns(self, sourceParent, sourceFirst, sourceLast, destinationParent, destinationChild):
        """Validate and announce a contiguous column move."""
        return self._begin_move(1, sourceParent, sourceFirst, sourceLast, destinationParent, destinationChild)

    def endMoveColumns(self):
        """Finish a column move and notify observers."""
        self._end()

    def beginResetModel(self):
        """Announce a replacement of model contents."""
        _signal(self, "modelAboutToBeReset").emit()

    def endResetModel(self):
        """Invalidate old persistent indexes and finish the reset."""
        for persistent in list(self._persistent.values()):
            persistent._index = QModelIndex()
        self._persistent.clear()
        type(self).resetInternalData(self)
        _signal(self, "modelReset").emit()


class QAbstractTableModel(QAbstractItemModel):
    """Provide an index implementation for a flat rectangular model."""

    def index(self, row, column, parent=_ROOT):
        """Return a cell index at the root of the table."""
        if not parent.isValid() and type(self).hasIndex(self, row, column, parent):
            return type(self).createIndex(self, row, column)
        return QModelIndex()

    def hasChildren(self, parent=_ROOT):
        """Report children only at the table root."""
        return not parent.isValid() and super().hasChildren(parent)


class QAbstractListModel(QAbstractTableModel):
    """Provide indexes for a flat model with one column."""

    def index(self, row, column=0, parent=_ROOT):
        """Return a list index, defaulting to the only column."""
        return super().index(row, column, parent)

    def columnCount(self, parent=_ROOT):
        """Return one column at the root."""
        return 0 if parent.isValid() else 1


def _matches(candidate, pattern, flags):
    method = int(flags) & 15
    if method == Qt.MatchExactly:
        return candidate == pattern
    candidate, pattern = str(candidate), str(pattern)
    case = bool(flags & Qt.MatchCaseSensitive)
    if method in (Qt.MatchRegExp, Qt.MatchRegularExpression, Qt.MatchWildcard):
        try:
            if method == Qt.MatchWildcard:
                pattern = fnmatch.translate(pattern)
            return bool(re.search(pattern, candidate, 0 if case else re.IGNORECASE))
        except re.error:
            return False
    if not case:
        candidate, pattern = candidate.casefold(), pattern.casefold()
    if method == Qt.MatchStartsWith:
        return candidate.startswith(pattern)
    if method == Qt.MatchEndsWith:
        return candidate.endswith(pattern)
    if method == Qt.MatchContains:
        return pattern in candidate
    return candidate == pattern
