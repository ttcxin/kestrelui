"""An in-memory tree of role-based cells."""

from enum import IntEnum

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core.variant import _unwrap_variant
from kestrelui.core import QAbstractItemModel, QModelIndex, QSize, Qt, Signal
from kestrelui.core._model_mime import ITEM_DATA
from kestrelui.core._model_values import sort_key
from kestrelui.core.abstractitemmodel import _ROOT, _path

from .brush import QBrush
from .font import QFont
from .icon import QIcon


_ITEM_FLAGS = (Qt.ItemIsSelectable | Qt.ItemIsEditable | Qt.ItemIsDragEnabled
               | Qt.ItemIsDropEnabled | Qt.ItemIsEnabled)
_FLAGS_ROLE = Qt.UserRole - 1


class QStandardItem:
    """Store cell data and a rectangular grid of child items."""

    class ItemType(IntEnum):
        """Distinguish standard items from application-defined item subclasses."""

        Type = 0
        UserType = 1000

    Type, UserType = ItemType

    def __init__(self, *args):
        self._roles = {}
        self._flags = _ITEM_FLAGS
        self._parent_item = None
        self._row = self._column = -1
        self._root_model = None
        self._rows = []
        self._columns = 0
        if len(args) == 1 and isinstance(args[0], QStandardItem):
            self._roles = dict(args[0]._roles)
            self._flags = args[0]._flags
        elif args and isinstance(args[0], int):
            self._columns = max(0, args[1] if len(args) > 1 else 1)
            self._rows = [[None] * self._columns for _ in range(max(0, args[0]))]
        elif args:
            if len(args) == 2:
                type(self).setIcon(self, args[0])
            type(self).setText(self, args[-1])

    def text(self):
        """Return the display text."""
        value = _virtual(self, "data")(Qt.DisplayRole)
        return "" if value is None else str(value)

    def setText(self, text):
        """Set the cell's display and edit text."""
        _virtual(self, "setData")(str(text), Qt.DisplayRole)

    def icon(self):
        """Return the cell's decoration icon."""
        return _virtual(self, "data")(Qt.DecorationRole) or QIcon()

    def setIcon(self, icon):
        """Set the cell's decoration icon."""
        _virtual(self, "setData")(icon, Qt.DecorationRole)

    def toolTip(self):
        """Return the tooltip text."""
        return _virtual(self, "data")(Qt.ToolTipRole) or ""

    def setToolTip(self, tip):
        """Set the tooltip text."""
        _virtual(self, "setData")(str(tip), Qt.ToolTipRole)

    def font(self):
        """Return the item's font."""
        value = _virtual(self, "data")(Qt.FontRole)
        return QFont() if value is None else QFont(value)

    def setFont(self, value):
        """Set the item's font through its model role."""
        _virtual(self, "setData")(QFont(value), Qt.FontRole)

    def background(self):
        """Return the item's background brush."""
        value = _virtual(self, "data")(Qt.BackgroundRole)
        return QBrush() if value is None else QBrush(value)

    def setBackground(self, value):
        """Set the item's background brush through its model role."""
        _virtual(self, "setData")(QBrush(value), Qt.BackgroundRole)

    def foreground(self):
        """Return the item's foreground brush."""
        value = _virtual(self, "data")(Qt.ForegroundRole)
        return QBrush() if value is None else QBrush(value)

    def setForeground(self, value):
        """Set the item's foreground brush through its model role."""
        _virtual(self, "setData")(QBrush(value), Qt.ForegroundRole)

    def sizeHint(self):
        """Return the item's size hint."""
        value = _virtual(self, "data")(Qt.SizeHintRole)
        return QSize() if value is None else QSize(value)

    def setSizeHint(self, value):
        """Set the item's size hint through its model role."""
        _virtual(self, "setData")(QSize(value), Qt.SizeHintRole)

    def textAlignment(self):
        """Return the item's text alignment."""
        value = _virtual(self, "data")(Qt.TextAlignmentRole)
        return Qt.Alignment(0) if value is None else Qt.Alignment(value)

    def setTextAlignment(self, value):
        """Set the item's text alignment through its model role."""
        _virtual(self, "setData")(Qt.Alignment(value), Qt.TextAlignmentRole)

    def statusTip(self):
        """Return the item's status message."""
        value = _virtual(self, "data")(Qt.StatusTipRole)
        return "" if value is None else str(value)

    def setStatusTip(self, value):
        """Set the item's status message through its model role."""
        _virtual(self, "setData")(str(value), Qt.StatusTipRole)

    def whatsThis(self):
        """Return the item's context help."""
        value = _virtual(self, "data")(Qt.WhatsThisRole)
        return "" if value is None else str(value)

    def setWhatsThis(self, value):
        """Set the item's context help through its model role."""
        _virtual(self, "setData")(str(value), Qt.WhatsThisRole)

    def accessibleText(self):
        """Return the accessible label stored on the item."""
        return _virtual(self, "data")(Qt.AccessibleTextRole) or ""

    def setAccessibleText(self, text):
        """Provide a label for assistive technology."""
        _virtual(self, "setData")(str(text), Qt.AccessibleTextRole)

    def accessibleDescription(self):
        """Return the accessible description stored on the item."""
        return _virtual(self, "data")(Qt.AccessibleDescriptionRole) or ""

    def setAccessibleDescription(self, description):
        """Provide an extended description for assistive technology."""
        _virtual(self, "setData")(str(description), Qt.AccessibleDescriptionRole)

    def clearData(self):
        """Remove all stored roles and notify the attached model."""
        if self._roles:
            self._roles.clear()
            self._flags = _ITEM_FLAGS
            self._changed([])

    def emitDataChanged(self):
        """Notify the model that subclass-provided role data has changed."""
        self._changed([])

    def read(self, stream):
        """Replace the item's roles and flags from a data stream."""
        roles = {}
        for _ in range(stream.readUInt32()):
            role = stream.readInt32()
            roles[role] = stream.readQVariant()
            if stream.status() != stream.Ok:
                return
        flags = stream.readUInt32()
        if stream.status() == stream.Ok:
            self._roles = roles
            self._flags = Qt.ItemFlag(flags)
            self._changed([])

    def write(self, stream):
        """Write the item's roles and flags, excluding its children."""
        stream.writeUInt32(len(self._roles))
        for role, value in self._roles.items():
            stream.writeInt32(role)
            stream.writeQVariant(value)
        stream.writeUInt32(int(self._flags))

    def data(self, role=Qt.UserRole + 1):
        """Return the stored value of a role."""
        return self._roles.get(Qt.DisplayRole if role == Qt.EditRole else role)

    def setData(self, value, role=Qt.UserRole + 1):
        """Store a value and notify the attached model."""
        value = _unwrap_variant(value)
        key = Qt.DisplayRole if role == Qt.EditRole else role
        if key == _FLAGS_ROLE:
            type(self).setFlags(self, _ITEM_FLAGS if value is None else value)
            return
        if self._roles.get(key) == value:
            return
        if value is None:
            self._roles.pop(key, None)
        else:
            self._roles[key] = value
        self._changed([Qt.DisplayRole, Qt.EditRole] if key == Qt.DisplayRole else [role])

    def _changed(self, roles):
        model = type(self).model(self)
        if model is not None:
            index = type(self).index(self)
            if index.isValid():
                _signal(model, "dataChanged").emit(index, index, roles)
            else:
                model._header_item_changed(self, roles)

    def flags(self):
        """Return the item's interaction flags."""
        return self._flags

    def setFlags(self, flags):
        """Replace the item's interaction flags."""
        flags = Qt.ItemFlag(flags)
        if self._roles.get(_FLAGS_ROLE) != flags:
            self._flags = flags
            self._roles[_FLAGS_ROLE] = int(flags)
            self._changed([_FLAGS_ROLE])

    def _set_flag(self, flag, enabled):
        type(self).setFlags(self, self._flags | flag if enabled else self._flags & ~flag)

    def isDragEnabled(self):
        """Return whether the item can start a drag."""
        return bool(self._flags & Qt.ItemIsDragEnabled)

    def setDragEnabled(self, enabled):
        """Enable or disable starting a drag from the item."""
        self._set_flag(Qt.ItemIsDragEnabled, enabled)

    def isDropEnabled(self):
        """Return whether the item accepts drops."""
        return bool(self._flags & Qt.ItemIsDropEnabled)

    def setDropEnabled(self, enabled):
        """Enable or disable drops on the item."""
        self._set_flag(Qt.ItemIsDropEnabled, enabled)

    def isAutoTristate(self):
        """Return whether the item's flags request automatic tristate handling."""
        return bool(self._flags & Qt.ItemIsAutoTristate)

    def setAutoTristate(self, enabled):
        """Set the flag requesting automatic tristate handling."""
        self._set_flag(Qt.ItemIsAutoTristate, enabled)

    isTristate = isAutoTristate
    setTristate = setAutoTristate

    def isUserTristate(self):
        """Return whether users can select any of the three check states."""
        return bool(self._flags & Qt.ItemIsUserTristate)

    def setUserTristate(self, enabled):
        """Allow or prevent users from selecting the intermediate check state."""
        self._set_flag(Qt.ItemIsUserTristate, enabled)

    def isCheckable(self):
        """Return whether a check control can be operated."""
        return bool(self._flags & Qt.ItemIsUserCheckable)

    def setCheckable(self, enabled):
        """Enable or disable check interaction."""
        if enabled and _virtual(self, "data")(Qt.CheckStateRole) is None:
            type(self).setCheckState(self, Qt.Unchecked)
        self._set_flag(Qt.ItemIsUserCheckable, enabled)

    def checkState(self):
        """Return the current check state."""
        return Qt.CheckState(_virtual(self, "data")(Qt.CheckStateRole) or Qt.Unchecked)

    def setCheckState(self, state):
        """Set the current check state."""
        _virtual(self, "setData")(Qt.CheckState(state), Qt.CheckStateRole)

    def isEditable(self):
        """Return whether editing is enabled."""
        return bool(self._flags & Qt.ItemIsEditable)

    def setEditable(self, enabled):
        """Set the item's editability."""
        self._set_flag(Qt.ItemIsEditable, enabled)

    def isEnabled(self):
        """Return whether the item is enabled."""
        return bool(self._flags & Qt.ItemIsEnabled)

    def setEnabled(self, enabled):
        """Enable or disable the item."""
        self._set_flag(Qt.ItemIsEnabled, enabled)

    def isSelectable(self):
        """Return whether selection is enabled."""
        return bool(self._flags & Qt.ItemIsSelectable)

    def setSelectable(self, enabled):
        """Set whether this cell can be selected."""
        self._set_flag(Qt.ItemIsSelectable, enabled)

    def rowCount(self):
        """Return the number of child rows."""
        return len(self._rows)

    def columnCount(self):
        """Return the width of the child grid."""
        return self._columns

    def hasChildren(self):
        """Return whether the child grid has both rows and columns."""
        return bool(self._rows and self._columns)

    def appendColumn(self, items):
        """Append a column, extending the child grid vertically as needed."""
        type(self).insertColumn(self, self._columns, items)

    def insertColumn(self, column, items):
        """Insert a column of supplied child items."""
        items = list(items)
        if not 0 <= column <= self._columns:
            return
        if not self._accepts(item for item in items if item is not None):
            return
        if len(items) > len(self._rows):
            type(self).setRowCount(self, len(items))
        self._columns_changed(column, 1, items)

    def insertColumns(self, column, count):
        """Insert empty columns at the given child column."""
        if count > 0 and 0 <= column <= self._columns:
            self._columns_changed(column, count)

    def takeColumn(self, column):
        """Detach and return a column of children, removing it from the grid."""
        if not 0 <= column < self._columns:
            return []
        items = [row[column] for row in self._rows]
        self._columns_changed(column, -1)
        return items

    def removeColumn(self, column):
        """Remove a single child column."""
        type(self).removeColumns(self, column, 1)

    def removeColumns(self, column, count):
        """Remove the specified range of child columns."""
        if count > 0 and 0 <= column <= self._columns - count:
            self._columns_changed(column, -count)

    def setRowCount(self, count):
        """Resize the child grid vertically."""
        delta = max(0, count) - len(self._rows)
        if delta > 0:
            self._insert(len(self._rows), [[None] * self._columns for _ in range(delta)])
        elif delta < 0:
            self._take(max(0, count), -delta)

    def setColumnCount(self, count):
        """Resize the child grid horizontally."""
        delta = max(0, count) - self._columns
        if delta > 0:
            self._columns_changed(self._columns, delta)
        elif delta < 0:
            self._columns_changed(max(0, count), delta)

    def _columns_changed(self, position, delta, items=()):
        model, parent = type(self).model(self), type(self).index(self)
        if delta > 0:
            if model is not None:
                type(model).beginInsertColumns(model, parent, position, position + delta - 1)
            for row, cells in enumerate(self._rows):
                cells[position:position] = [items[row]] if row < len(items) else [None] * delta
        else:
            if model is not None:
                type(model).beginRemoveColumns(model, parent, position, position - delta - 1)
            for cells in self._rows:
                for cell in cells[position:position - delta]:
                    if cell is not None:
                        cell._detach()
                del cells[position:position - delta]
        self._columns += delta
        self._number_rows(0, position)
        if model is not None:
            if self is model._root:
                model._shift_headers(Qt.Horizontal, position, delta)
            (_class_method(model, 'endInsertColumns') if delta > 0 else _class_method(model, "endRemoveColumns"))()

    def child(self, row, column=0):
        """Return a child cell, or None for an empty slot."""
        if 0 <= row < len(self._rows) and 0 <= column < self._columns:
            return self._rows[row][column]
        return None

    def setChild(self, row, column, item=None):
        """Install a child, growing the grid if needed."""
        if isinstance(column, QStandardItem) or column is None:
            column, item = 0, column
        if row < 0 or column < 0 or (item is not None and not self._accepts([item])):
            return
        if column >= self._columns:
            type(self).setColumnCount(self, column + 1)
        if row >= len(self._rows):
            type(self).setRowCount(self, row + 1)
        old = self._rows[row][column]
        if old is item:
            return
        model = type(self).model(self)
        if old is not None:
            old.setRowCount(0)
            old._detach()
        self._rows[row][column] = item
        if item is not None:
            item._adopt(self, row, column)
        if model is not None:
            index = _virtual(model, "index")(row, column, type(self).index(self))
            _signal(model, "dataChanged").emit(index, index, [])

    def takeChild(self, row, column=0):
        """Detach and return a child while retaining its slot."""
        item = type(self).child(self, row, column)
        if item is not None:
            model = type(self).model(self)
            if model is not None and type(item).rowCount(item):
                type(model).beginRemoveRows(model, type(item).index(item), 0, type(item).rowCount(item) - 1)
                self._rows[row][column] = None
                type(model).endRemoveRows(model)
            else:
                self._rows[row][column] = None
            item._detach()
            if model is not None:
                index = _virtual(model, "index")(row, column, type(self).index(self))
                _signal(model, "dataChanged").emit(index, index, [])
        return item

    def appendRow(self, items):
        """Append a child row from one item or a sequence of items."""
        type(self).insertRow(self, type(self).rowCount(self), items)

    def appendRows(self, items):
        """Append one child row for each given item."""
        self._insert(type(self).rowCount(self), [[item] for item in items])

    def insertRow(self, row, items):
        """Insert a child row at the supplied position."""
        self._insert(row, [[items] if isinstance(items, QStandardItem) else list(items)])

    def insertRows(self, row, items):
        """Insert empty rows or rows of individual items."""
        if isinstance(items, int):
            self._insert(row, [[None] * self._columns for _ in range(items)])
        else:
            self._insert(row, [[item] for item in items])

    def _accepts(self, cells):
        seen = set()
        for item in cells:
            if type(item).model(item) is not None or item._parent_item is not None or item in seen:
                return False
            seen.add(item)
            ancestor = self
            while ancestor is not None:
                if item is ancestor:
                    return False
                ancestor = ancestor._parent_item
        return True

    def _insert(self, row, rows):
        if not rows or not 0 <= row <= len(self._rows):
            return False
        if not self._accepts(item for cells in rows for item in cells if item is not None):
            return False
        columns = max(map(len, rows))
        if self._columns < columns:
            type(self).setColumnCount(self, columns)
        model = type(self).model(self)
        if model is not None:
            type(model).beginInsertRows(model, type(self).index(self), row, row + len(rows) - 1)
        self._rows[row:row] = [cells + [None] * (self._columns - len(cells)) for cells in rows]
        self._number_rows(row)
        if model is not None:
            if self is model._root:
                model._shift_headers(Qt.Vertical, row, len(rows))
            type(model).endInsertRows(model)
        return True

    def _number_rows(self, start, column_start=0):
        for row in range(start, len(self._rows)):
            cells = self._rows[row]
            for column in range(column_start, len(cells)):
                item = cells[column]
                if item is not None:
                    item._adopt(self, row, column)

    def _attach(self, model):
        self._root_model = model

    def _adopt(self, parent, row, column):
        self._parent_item, self._row, self._column = parent, row, column

    def _detach(self):
        self._parent_item, self._row, self._column = None, -1, -1

    def takeRow(self, row):
        """Detach all cells in a row and remove the row."""
        rows = self._take(row, 1)
        return rows[0] if rows else []

    def removeRow(self, row):
        """Remove a child row."""
        self._take(row, 1)

    def removeRows(self, row, count):
        """Remove a contiguous set of child rows."""
        self._take(row, count)

    def _take(self, row, count):
        if count <= 0 or not 0 <= row <= len(self._rows) - count:
            return []
        model = type(self).model(self)
        if model is not None:
            type(model).beginRemoveRows(model, type(self).index(self), row, row + count - 1)
        rows = self._rows[row:row + count]
        del self._rows[row:row + count]
        for cells in rows:
            for item in cells:
                if item is not None:
                    item._detach()
        self._number_rows(row)
        if model is not None:
            if self is model._root:
                model._shift_headers(Qt.Vertical, row, -count)
            type(model).endRemoveRows(model)
        return rows

    def parent(self):
        """Return the parent item, with top-level items returning None."""
        parent = self._parent_item
        if parent is not None and parent._root_model is None:
            return parent
        return None

    def row(self):
        """Return the row occupied by this item."""
        return self._row

    def column(self):
        """Return the column occupied by this item."""
        return self._column

    def model(self):
        """Return the model that owns this item."""
        root = self
        while root._parent_item is not None:
            root = root._parent_item
        return root._root_model

    def index(self):
        """Return the cell's model index."""
        model = type(self).model(self)
        if model is not None and self._parent_item is not None:
            return type(model).createIndex(model, self._row, self._column, self._parent_item)
        return QModelIndex()

    def clone(self):
        """Copy this item's data and flags."""
        return QStandardItem(self)

    def type(self):
        """Return the type identifier of a standard item."""
        return self.Type

    def sortChildren(self, column, order=Qt.AscendingOrder):
        """Sort the child grids in this subtree by a role."""
        model = type(self).model(self)
        role = model.sortRole() if model is not None else Qt.DisplayRole
        parents = [type(self).index(self)] if type(self).index(self).isValid() else []
        if model is not None:
            _signal(model, "layoutAboutToBeChanged").emit(parents, model.VerticalSortHint)
            old = type(model).persistentIndexList(model)
            locations = [(index.internalPointer(), index.internalPointer()._rows[index.row()], index.column())
                         for index in old]
        pending = [self]
        while pending:
            owner = pending.pop()
            if 0 <= column < owner._columns:
                occupied = [cells for cells in owner._rows if cells[column] is not None]
                empty = [cells for cells in owner._rows if cells[column] is None]
                occupied.sort(key=lambda cells: sort_key(cells[column].data(role)),
                              reverse=order == Qt.DescendingOrder)
                owner._rows[:] = occupied + empty
                owner._number_rows(0)
            pending.extend(item for cells in owner._rows for item in cells if item is not None and item._rows)
        if model is not None:
            positions = {owner: {id(cells): row for row, cells in enumerate(owner._rows)}
                         for owner in {location[0] for location in locations}}
            type(model).changePersistentIndexList(model, old, [type(model).createIndex(model, positions[owner][id(cells)], col, owner)
                                                  for owner, cells, col in locations])
            _signal(model, "layoutChanged").emit(parents, model.VerticalSortHint)


class QStandardItemModel(QAbstractItemModel):
    """Expose a tree of QStandardItems through the model API."""

    itemChanged = Signal(QStandardItem)

    def __init__(self, rows=0, columns=0, parent=None):
        if not isinstance(rows, int):
            parent, rows = rows, 0
        super().__init__(parent)
        type(self).setSupportedDropActions(self, Qt.CopyAction | Qt.MoveAction)
        self._root = QStandardItem(rows, columns)
        self._root._attach(self)
        self._headers = {Qt.Horizontal: {}, Qt.Vertical: {}}
        self._sort_role = Qt.DisplayRole
        self._prototype = None
        _signal(self, "dataChanged").connect(self._items_changed)

    def _items_changed(self, first, last, roles):
        owner = first.internalPointer()
        if owner is not None:
            for row in range(first.row(), last.row() + 1):
                for column in range(first.column(), last.column() + 1):
                    item = type(owner).child(owner, row, column)
                    if item is not None:
                        _signal(self, "itemChanged").emit(item)

    def _item(self, index):
        if index.model() is self and index.isValid():
            return _class_method(index.internalPointer(), "child")(index.row(), index.column())
        return None

    def _owner(self, parent):
        return self._item(parent) if parent.isValid() else self._root

    def _ensure_item(self, index):
        if index.model() is not self or not index.isValid():
            return None
        owner = index.internalPointer()
        if not (0 <= index.row() < type(owner).rowCount(owner) and 0 <= index.column() < type(owner).columnCount(owner)):
            return None
        item = self._item(index)
        if item is None:
            item = self._prototype.clone() if self._prototype is not None else QStandardItem()
            owner._rows[index.row()][index.column()] = item
            item._adopt(owner, index.row(), index.column())
        return item

    def itemPrototype(self):
        """Return the prototype for lazily created items."""
        return self._prototype

    def setItemPrototype(self, item):
        """Set the prototype for lazily created items."""
        self._prototype = item

    def index(self, row, column, parent=_ROOT):
        """Return an index for a slot in the parent's grid."""
        owner = self._owner(parent)
        if owner is not None and 0 <= row < type(owner).rowCount(owner) and 0 <= column < type(owner).columnCount(owner):
            return type(self).createIndex(self, row, column, owner)
        return QModelIndex()

    def parent(self, index=None):
        """Return the index's owner cell, or the QObject parent without an index."""
        if index is None:
            return super().parent()
        if index.isValid() and index.model() is self:
            return _class_method(index.internalPointer(), "index")()
        return QModelIndex()

    def rowCount(self, parent=_ROOT):
        """Return the number of rows in the parent's grid."""
        owner = self._owner(parent)
        return type(owner).rowCount(owner) if owner is not None else 0

    def columnCount(self, parent=_ROOT):
        """Return the width of the parent's grid."""
        owner = self._owner(parent)
        return type(owner).columnCount(owner) if owner is not None else 0

    def data(self, index, role=Qt.DisplayRole):
        """Read a role from the given cell."""
        item = self._item(index)
        return _virtual(item, "data")(role) if item is not None else None

    def setData(self, index, value, role=Qt.EditRole):
        """Write a role, creating an item when necessary."""
        item = self._ensure_item(index)
        if item is None:
            return False
        _virtual(item, "setData")(value, role)
        return True

    def mimeData(self, indexes):
        """Encode role data and retain standard item subtrees in-process."""
        indexes = tuple(indexes)
        mime = super().mimeData(indexes)
        if mime is not None:
            valid = sorted({i for i in indexes if i.isValid() and i.model() is self}, key=_path)
            rows = {}
            for index in valid:
                rows.setdefault((_path(index.parent()), index.row()), {})[index.column()] = self._item(index)
            mime._kestrel_standard_cells = (bytes(mime.data(ITEM_DATA)), list(rows.values()))
        return mime

    def canDropMimeData(self, data, action, row, column, parent):
        """Check item MIME data, including insertion into a columnless model."""
        if action == Qt.IgnoreAction:
            return True
        plan = self._mime_drop_plan(data, action, row, column, parent)
        if plan is None:
            return False
        records, _, column, owner, _, width, overwrite = plan
        columns = _virtual(self, "columnCount")(owner)
        if columns or overwrite:
            return width <= columns
        # A columnless grid can take the incoming columns. The encoded
        # cells bound the allocation even when MIME byte data is supplied.
        return column == 0 and width <= sum(len(cells) for cells in records)

    def dropMimeData(self, data, action, row, column, parent):
        """Insert new item rows or apply role data to existing cells."""
        if action == Qt.IgnoreAction:
            return True
        plan = self._mime_drop_plan(data, action, row, column, parent)
        if plan is None or not _virtual(self, "canDropMimeData")(data, action, row, column, parent):
            return False
        records, position, offset, parent_index, first, width, overwrite = plan
        if overwrite:
            return super().dropMimeData(data, action, row, column, parent)
        owner = self._owner(parent_index)
        if owner is None:
            owner = self._ensure_item(parent_index)
        if owner is None:
            return False
        local = getattr(data, "_kestrel_standard_cells", None)
        originals = local[1] if local is not None and local[0] == bytes(data.data(ITEM_DATA)) else [{}] * len(records)
        rows = [self._dropped_item_row(roles, originals_row, offset, first, max(width, type(owner).columnCount(owner)))
                for roles, originals_row in zip(records, originals)]
        return owner._insert(position, rows)

    def _dropped_item_row(self, roles, originals, offset, first, width):
        prototype = self._prototype
        prototype_entry = getattr(prototype, "entry", None)
        shared_row = getattr(prototype_entry, "_column_cell", None) is not None
        row_entry = None
        if shared_row:
            leading = originals.get(0) if offset == first == 0 else None
            if leading is not None and type(getattr(leading, "entry", None)) is type(prototype_entry):
                row_entry = _clone_drag_item(leading).entry
            else:
                row_entry = prototype.clone().entry
        new = [None] * width
        for source, values in roles.items():
            column = offset + source - first
            item = originals.get(source)
            if row_entry is not None:
                clone = row_entry._column_cell(column, True)
                if item is not None:
                    clone._flags = type(item).flags(item)
            elif item is not None and type(getattr(item, "entry", None)) is type(prototype_entry):
                new[column] = _clone_drag_item(item)
                continue
            else:
                clone = prototype.clone() if prototype is not None else QStandardItem()
            clone._roles = {Qt.DisplayRole if role == Qt.EditRole else role: value for role, value in values.items()}
            new[column] = clone
        return new

    def itemData(self, index):
        """Return all populated roles, including custom roles."""
        item = self._item(index)
        return dict(item._roles) if item is not None else {}

    def setItemData(self, index, roles):
        """Set a group of roles in one notification."""
        item = self._ensure_item(index)
        if item is None:
            return False
        changed = set()
        for role, value in roles.items():
            value = _unwrap_variant(value)
            role = Qt.DisplayRole if role == Qt.EditRole else role
            if item._roles.get(role) != value:
                if value is None:
                    item._roles.pop(role, None)
                else:
                    item._roles[role] = value
                changed.add(role)
        if Qt.DisplayRole in changed:
            changed.add(Qt.EditRole)
        if changed:
            item._changed(sorted(changed))
        return True

    def flags(self, index):
        """Return item flags, or the defaults for an empty slot."""
        item = self._item(index)
        if item is not None:
            return type(item).flags(item)
        return _ITEM_FLAGS if index.isValid() else Qt.ItemIsDropEnabled

    def invisibleRootItem(self):
        """Return the item used as the root of top-level grids."""
        return self._root

    def item(self, row, column=0):
        """Return an item from the top-level grid."""
        return type(self._root).child(self._root, row, column)

    def setItem(self, row, column, item=None):
        """Place an item in the top-level grid."""
        self._root.setChild(row, column, item)

    def takeItem(self, row, column=0):
        """Detach a top-level item while retaining its slot."""
        return self._root.takeChild(row, column)

    def itemFromIndex(self, index):
        """Return the cell item, populating an empty slot if necessary."""
        return self._ensure_item(index)

    def indexFromItem(self, item):
        """Return the index of an item owned by this model."""
        return type(item).index(item) if item is not None and type(item).model(item) is self else QModelIndex()

    def setRowCount(self, rows):
        """Resize the top-level grid vertically."""
        self._root.setRowCount(rows)

    def setColumnCount(self, columns):
        """Resize the top-level grid horizontally."""
        self._root.setColumnCount(columns)

    def appendRow(self, items):
        """Append a populated top-level row."""
        type(self._root).appendRow(self._root, items)

    def appendColumn(self, items):
        """Append a populated top-level column."""
        self._root.appendColumn(items)

    def takeColumn(self, column):
        """Remove and return a top-level column."""
        return self._root.takeColumn(column)

    def clearItemData(self, index):
        """Clear all roles at an existing model index."""
        item = self._item(index)
        if item is None:
            return False
        type(item).clearData(item)
        return True

    def findItems(self, text, flags=Qt.MatchExactly, column=0):
        """Return items matching the given text, using the model's match flags."""
        matches = _virtual(self, "match")(_virtual(self, "index")(0, column), Qt.DisplayRole, text, -1, flags)
        return [item for index in matches if (item := self._item(index)) is not None]

    def setItemRoleNames(self, roleNames):
        """Replace the names supplied for model roles."""
        from kestrelui.core import QByteArray

        self._role_names = {int(role): QByteArray(name) for role, name in roleNames.items()}

    def roleNames(self):
        """Return role names, using the standard names until explicitly replaced."""
        from kestrelui.core import QByteArray

        names = getattr(self, "_role_names", None)
        return super().roleNames() if names is None else {
            role: QByteArray(name) for role, name in names.items()
        }

    def appendRows(self, items):
        """Append one top-level row per item."""
        self._root.appendRows(items)

    def insertRow(self, row, items=_ROOT):
        """Insert a populated row or an empty row under a parent."""
        if isinstance(items, QModelIndex):
            return super().insertRow(row, items)
        return type(self._root).insertRow(self._root, row, items)

    def takeRow(self, row):
        """Remove and return a top-level row."""
        return self._root.takeRow(row)

    def insertRows(self, row, count, parent=_ROOT):
        """Insert empty rows in a grid."""
        owner = self._owner(parent)
        if owner is None and parent.model() is self:
            owner = self._ensure_item(parent)
        return owner is not None and owner._insert(row, [[None] * owner._columns for _ in range(count)])

    def insertColumns(self, column, count, parent=_ROOT):
        """Insert empty columns in a grid."""
        owner = self._owner(parent)
        if owner is None and parent.model() is self:
            owner = self._ensure_item(parent)
        if owner is None or count <= 0 or not 0 <= column <= owner._columns:
            return False
        owner._columns_changed(column, count)
        return True

    def removeRows(self, row, count, parent=_ROOT):
        """Remove rows from a grid."""
        owner = self._owner(parent)
        return bool(owner is not None and owner._take(row, count))

    def removeColumns(self, column, count, parent=_ROOT):
        """Remove columns from a grid."""
        owner = self._owner(parent)
        if owner is None or count <= 0 or not 0 <= column <= owner._columns - count:
            return False
        owner._columns_changed(column, -count)
        return True

    def moveRows(self, sourceParent, sourceRow, count, destinationParent, destinationChild):
        """Move a group of rows, optionally to another parent."""
        source, dest = self._owner(sourceParent), self._owner(destinationParent)
        if source is None or dest is None or count <= 0:
            return False
        if not (0 <= sourceRow <= source.rowCount() - count and 0 <= destinationChild <= type(dest).rowCount(dest)):
            return False
        if source is not dest:
            src, dst = _path(sourceParent), _path(destinationParent)
            if len(dst) > len(src) and dst[:len(src)] == src and sourceRow <= dst[len(src)][0] < sourceRow + count:
                return False
            if dest._columns < source._columns:
                type(dest).setColumnCount(dest, source._columns)
        if not type(self).beginMoveRows(self, sourceParent, sourceRow, sourceRow + count - 1,
                                  destinationParent, destinationChild):
            return False
        rows = source._rows[sourceRow:sourceRow + count]
        del source._rows[sourceRow:sourceRow + count]
        position = destinationChild
        if source is dest and position > sourceRow:
            position -= count
        else:
            source._number_rows(sourceRow)
        dest._rows[position:position] = rows
        for cells in rows:
            cells.extend([None] * (dest._columns - len(cells)))
        dest._number_rows(min(position, sourceRow) if source is dest else position)
        type(self).endMoveRows(self)
        return True

    def clear(self):
        """Reset the model to an empty grid and discard header items."""
        type(self).beginResetModel(self)
        self._root._attach(None)
        self._root = QStandardItem()
        self._root._attach(self)
        for items in self._headers.values():
            for item in items.values():
                item._attach(None)
            items.clear()
        type(self).endResetModel(self)

    def sortRole(self):
        """Return the role used when sorting."""
        return self._sort_role

    def setSortRole(self, role):
        """Set the role used when sorting."""
        self._sort_role = role

    def sort(self, column, order=Qt.AscendingOrder):
        """Sort the tree by cell values in the given column."""
        if 0 <= column < _virtual(self, "columnCount")():
            self._root.sortChildren(column, order)

    def _shift_headers(self, orientation, start, delta):
        items = self._headers[orientation]
        updated = {}
        for section, item in items.items():
            if delta < 0 and start <= section < start - delta:
                item._attach(None)
            else:
                updated[section + delta if section >= start else section] = item
        self._headers[orientation] = updated

    def _header_item_changed(self, item, roles):
        for orientation, items in self._headers.items():
            for section, cell in items.items():
                if cell is item:
                    _signal(self, "headerDataChanged").emit(orientation, section, section)
                    _signal(self, "itemChanged").emit(item)
                    return

    def _set_header_item(self, section, orientation, item):
        if section < 0 or type(item).model(item) is not None or item._parent_item is not None:
            return
        if orientation == Qt.Horizontal and section >= _virtual(self, "columnCount")():
            type(self).setColumnCount(self, section + 1)
        if orientation == Qt.Vertical and section >= _virtual(self, "rowCount")():
            type(self).setRowCount(self, section + 1)
        old = self._headers[orientation].get(section)
        if old is not None:
            old._attach(None)
        self._headers[orientation][section] = item
        item._attach(self)
        _signal(self, "headerDataChanged").emit(orientation, section, section)

    def setHorizontalHeaderItem(self, column, item):
        """Install the header item for a column."""
        self._set_header_item(column, Qt.Horizontal, item)

    def setVerticalHeaderItem(self, row, item):
        """Install the header item for a row."""
        self._set_header_item(row, Qt.Vertical, item)

    def _take_header_item(self, section, orientation):
        item = self._headers[orientation].pop(section, None)
        if item is not None:
            item._attach(None)
            _signal(self, "headerDataChanged").emit(orientation, section, section)
        return item

    def takeHorizontalHeaderItem(self, column):
        """Detach and return the header item associated with a column."""
        return self._take_header_item(column, Qt.Horizontal)

    def takeVerticalHeaderItem(self, row):
        """Detach and return the header item associated with a row."""
        return self._take_header_item(row, Qt.Vertical)

    def horizontalHeaderItem(self, column):
        """Return the header item for a column."""
        return self._headers[Qt.Horizontal].get(column)

    def verticalHeaderItem(self, row):
        """Return the header item for a row."""
        return self._headers[Qt.Vertical].get(row)

    def setHorizontalHeaderLabels(self, labels):
        """Set top-level column titles, extending the grid if needed."""
        for section, label in enumerate(labels):
            type(self).setHorizontalHeaderItem(self, section, QStandardItem(str(label)))

    def setVerticalHeaderLabels(self, labels):
        """Set top-level row labels, extending the grid if needed."""
        for section, label in enumerate(labels):
            type(self).setVerticalHeaderItem(self, section, QStandardItem(str(label)))

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """Return a header role or the default section number."""
        item = self._headers[orientation].get(section)
        value = _virtual(item, "data")(role) if item is not None else None
        return value if value is not None else super().headerData(section, orientation, role)

    def setHeaderData(self, section, orientation, value, role=Qt.EditRole):
        """Set a role on an existing header section."""
        count = _virtual(self, "columnCount")() if orientation == Qt.Horizontal else _virtual(self, "rowCount")()
        if not 0 <= section < count:
            return False
        item = self._headers[orientation].get(section)
        if item is None:
            item = QStandardItem()
            _virtual(item, "setData")(value, role)
            self._set_header_item(section, orientation, item)
        else:
            _virtual(item, "setData")(value, role)
        return True


def _clone_drag_item(item):
    clone = _virtual(item, "clone")()
    if type(item).rowCount(item) and not type(clone).rowCount(clone):
        clone._columns = type(item).columnCount(item)
        clone._rows = [[_clone_drag_item(child) if child is not None else None for child in row]
                       for row in item._rows]
        clone._number_rows(0)
    return clone
