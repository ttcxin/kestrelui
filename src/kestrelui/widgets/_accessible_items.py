"""Lazy accessibility for painted item views."""

from weakref import WeakValueDictionary

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QModelIndex, QPoint, QPersistentModelIndex, QRect, Qt
from kestrelui.gui.accessible import QAccessible as A, QAccessibleTableCellInterface, QAccessibleTableInterface

from ._accessible import QAccessibleWidget, _Virtual, _screen_rect


class _ItemView(QAccessibleWidget):
    def __init__(self, widget, role):
        super().__init__(widget, role)
        widget._a11y_item_adapter = self
        self._items = WeakValueDictionary()
        self._visible_items = {}
        self._visible_signature = None
        self._visible_coordinates = ()
        self._revision = 0

    def _invalidate(self, reset=False):
        self._visible_signature = None
        if reset:
            self._revision += 1
            self._items.clear()
        else:
            self._items = WeakValueDictionary({QModelIndex(cell.index): cell for cell in self._items.values()
                                               if cell.index.isValid()})
        self._visible_items.clear()

    def _cell(self, index):
        if not index.isValid():
            return None
        cell = self._items.get(index)
        if cell is None:
            cls = _TableCell if self.role() == A.Table else _Item
            cell = cls(self, index)
            self._items[QModelIndex(index)] = cell
        return cell

    def _headers(self):
        return []

    def _visible(self):
        w = self.widget()
        if w is None or w.model() is None:
            return ()
        viewport = w.viewport()
        width = type(viewport).width(viewport)
        x, y = w._offsets(width)
        signature = QRect(type(viewport).rect(viewport)), x, y, tuple(w._layout_columns(width))
        if signature == self._visible_signature:
            return self._visible_coordinates
        self._visible_signature = signature
        self._visible_items.clear()
        result = []
        for slot in w._paint_slots(type(viewport).rect(viewport), x, y, width):
            row, parent, _ = w._row_info(slot)
            columns = w._column_rects(slot, width)
            for column, left, size in columns:
                if left + size > x and left < x + width:
                    result.append((row, column, parent))
                    if self.role() != A.Table:
                        break
        self._visible_coordinates = result
        return result

    def childCount(self):
        return len(self._headers()) + len(self._visible())

    def child(self, i):
        headers = self._headers()
        if 0 <= i < len(headers):
            return headers[i]
        visible = self._visible()
        j = i - len(headers)
        if not 0 <= j < len(visible):
            return None
        w = self.widget()
        index = _virtual(type(w).model(w), "index")(*visible[j])
        cell = self._cell(index)
        if cell is not None:
            self._visible_items[index] = cell
        return cell

    def indexOfChild(self, child):
        headers = self._headers()
        if child in headers:
            return headers.index(child)
        if not isinstance(child, _Item) or child.owner is not self or not child.isValid():
            return -1
        index = child.index
        key = index.row(), index.column(), index.parent()
        return next((len(headers) + i for i, visible in enumerate(self._visible()) if visible == key), -1)

    def childAt(self, x, y):
        w = self.widget()
        if w is None:
            return None
        point = QPoint(x, y)
        for header in self._headers():
            if header.rect().contains(point):
                return header
        index = w.indexAt(_class_method(w.viewport(), "mapFromGlobal")(point))
        return self._cell(index)

    def focusChild(self):
        w = self.widget()
        return self._cell(w.currentIndex()) if w is not None and type(w).hasFocus(w) else None

    def state(self):
        state = super().state()
        w = self.widget()
        if w is not None:
            state.selectable = w.selectionMode() != w.NoSelection
            state.multiSelectable = w.selectionMode() in (w.MultiSelection, w.ExtendedSelection, w.ContiguousSelection)
            state.extSelectable = w.selectionMode() in (w.ExtendedSelection, w.ContiguousSelection)
        return state

    def _select_child(self, child, select):
        w = self.widget()
        model = w.selectionModel()
        if model is None or w.selectionMode() == w.NoSelection or not isinstance(child, _Item):
            return False
        if child.state().disabled or not child.state().selectable:
            return False
        if select and w.selectionMode() == w.SingleSelection:
            flag = model.ClearAndSelect
        else:
            flag = model.Select if select else model.Deselect
        model.select(QModelIndex(child.index), w._scope(flag))
        return True

    def _selected_visible(self):
        w = self.widget()
        selection = w.selectionModel() if w is not None else None
        if selection is not None:
            for row, col, parent in self._visible():
                index = _virtual(type(w).model(w), "index")(row, col, parent)
                if selection.isSelected(index):
                    yield self._cell(index)


class _Item(_Virtual):
    def __init__(self, owner, index):
        super().__init__(owner, None)
        self.index = QPersistentModelIndex(index)
        self._revision = owner._revision

    def isValid(self):
        return self._revision == self.owner._revision and self.index.isValid() and self.object() is not None

    def role(self):
        return A.TreeItem if self.owner.role() == A.Tree else A.ListItem

    def text(self, kind):
        if not self.isValid():
            return ""
        if kind == A.Name:
            value = self.index.data(Qt.AccessibleTextRole)
            if value is None:
                value = self.index.data(Qt.DisplayRole)
        elif kind == A.Description:
            value = self.index.data(Qt.AccessibleDescriptionRole)
        else:
            value = None
        return str(value) if value is not None else ""

    def rect(self):
        if not self.isValid():
            return QRect()
        w = self.object()
        return _screen_rect(w.viewport(), w.visualRect(QModelIndex(self.index)))

    def state(self):
        if not self.isValid():
            return A.State(invalid=True)
        state = self.owner.state()
        w = self.object()
        index = QModelIndex(self.index)
        flags = index.flags()
        state.disabled |= not bool(flags & Qt.ItemIsEnabled)
        state.selectable = bool(flags & Qt.ItemIsSelectable) and w.selectionMode() != w.NoSelection
        state.focusable = state.selectable
        state.editable = bool(flags & Qt.ItemIsEditable) and not state.disabled
        selection = w.selectionModel()
        state.selected = selection is not None and selection.isSelected(index)
        state.focused = type(w).hasFocus(w) and w.currentIndex() == index
        check = index.data(Qt.CheckStateRole)
        state.checkable = check is not None and bool(flags & Qt.ItemIsUserCheckable)
        state.checked = check == Qt.Checked
        state.checkStateMixed = check == Qt.PartiallyChecked
        state.offscreen = not _class_method(w.viewport(), "rect")().intersects(w.visualRect(index))
        if self.role() == A.TreeItem:
            branch = w._branch_index(index)
            state.expandable = _virtual(w.model(), "hasChildren")(branch) or _virtual(w.model(), "canFetchMore")(branch)
            state.expanded = state.expandable and w.isExpanded(branch)
            state.collapsed = state.expandable and not state.expanded
        return state

    def _attributes(self):
        if self.role() != A.TreeItem:
            return {}
        level, parent = 1, self.index.parent()
        while parent.isValid():
            level += 1
            parent = parent.parent()
        return {"level": str(level)}

    def actionNames(self):
        names = super().actionNames()
        if names:
            state = self.state()
            if state.expandable or state.checkable:
                names.append(self.toggleAction())
            if state.focusable:
                names.append(self.setFocusAction())
        return names

    def doAction(self, name):
        if name not in self.actionNames():
            return
        w = self.object()
        index = QModelIndex(self.index)
        if name == self.toggleAction():
            state = self.state()
            if state.expandable:
                w.setExpanded(index, not state.expanded)
            elif state.checkable:
                _virtual(w.model(), "setData")(index, Qt.Unchecked if state.checked else Qt.Checked, Qt.CheckStateRole)
        elif name == self.setFocusAction():
            w.setCurrentIndex(index)
            type(w).setFocus(w)
        else:
            w.setCurrentIndex(index)
            _signal(w, "activated").emit(index)


class _TableCell(_Item, QAccessibleTableCellInterface):
    def role(self):
        return A.Cell

    def table(self):
        return self.owner

    def rowIndex(self):
        return self.index.row()

    def columnIndex(self):
        return self.index.column()

    def rowExtent(self):
        return self.object().rowSpan(self.rowIndex(), self.columnIndex())

    def columnExtent(self):
        return self.object().columnSpan(self.rowIndex(), self.columnIndex())

    def isSelected(self):
        return self.state().selected

    def rowHeaderCells(self):
        header = self.owner._header(Qt.Vertical, self.rowIndex())
        return [header] if header is not None else []

    def columnHeaderCells(self):
        header = self.owner._header(Qt.Horizontal, self.columnIndex())
        return [header] if header is not None else []


class _Header(_Virtual):
    def _host(self):
        w = self.object()
        if w is not None:
            return w.horizontalHeader() if self.key[0] == Qt.Horizontal else w.verticalHeader()
        return None

    def isValid(self):
        host = self._host()
        return host is not None and self.key[1] < host.count() and self._revision == self.owner._revision

    def role(self):
        return A.ColumnHeader if self.key[0] == Qt.Horizontal else A.RowHeader

    def text(self, kind):
        if kind == A.Name and self.isValid():
            model = self.object().model()
            value = _virtual(model, "headerData")(self.key[1], self.key[0], Qt.DisplayRole)
            return "" if value is None else str(value)
        return ""

    def rect(self):
        if not self.isValid():
            return QRect()
        host = self._host()
        index = self.key[1]
        pos, size = host.sectionViewportPosition(index), host.sectionSize(index)
        rect = QRect(pos, 0, size, host.height()) if self.key[0] == Qt.Horizontal else QRect(0, pos, host.width(), size)
        return _screen_rect(host, rect)

    def actionNames(self):
        return []


class _TableView(_ItemView, QAccessibleTableInterface):
    def _invalidate(self, reset=False):
        super()._invalidate(reset)
        if reset:
            self._virtual.clear()

    def _header(self, orientation, section):
        w = self.widget()
        if w is None or w.model() is None:
            return None
        header = w.horizontalHeader() if orientation == Qt.Horizontal else w.verticalHeader()
        if not 0 <= section < header.count() or header.isSectionHidden(section) or header.isHidden():
            return None
        key = orientation, section
        if key not in self._virtual:
            self._virtual[key] = item = _Header(self, key)
            item._revision = self._revision
        return self._virtual[key]

    def _headers(self):
        visible = self._visible()
        return [item for orient, axis in ((Qt.Horizontal, 1), (Qt.Vertical, 0))
                for section in dict.fromkeys(cell[axis] for cell in visible)
                if (item := self._header(orient, section)) is not None]

    def childCount(self):
        visible = self._visible()
        return len(visible) + len(self._headers())

    def rowCount(self):
        w = self.widget()
        return _virtual(w.model(), "rowCount")(w.rootIndex()) if w is not None and w.model() else 0

    def columnCount(self):
        w = self.widget()
        return _virtual(w.model(), "columnCount")(w.rootIndex()) if w is not None and w.model() else 0

    def cellAt(self, row, column):
        w = self.widget()
        if w is not None and w.model() is not None and 0 <= row < self.rowCount() and 0 <= column < self.columnCount():
            return self._cell(_virtual(type(w).model(w), "index")(row, column, w.rootIndex()))
        return None

    def rowDescription(self, row):
        """Return the row heading text."""
        return self._description(row, Qt.Vertical)

    def columnDescription(self, column):
        """Return the column heading text."""
        return self._description(column, Qt.Horizontal)

    def _description(self, section, orientation):
        w = self.widget()
        count = self.rowCount() if orientation == Qt.Vertical else self.columnCount()
        if w is None or not 0 <= section < count:
            return ""
        value = _virtual(w.model(), "headerData")(section, orientation, Qt.DisplayRole)
        return "" if value is None else str(value)

    def selectedCells(self):
        """Return accessible interfaces for selected cells."""
        w = self.widget()
        return [self._cell(index) for index in w.selectionModel().selectedIndexes()] if w.selectionModel() else []

    def selectedCellCount(self):
        """Count selected cells without creating interfaces."""
        w = self.widget()
        return len(w.selectionModel().selectedIndexes()) if w.selectionModel() else 0

    def selectedRows(self):
        """Return selected row numbers."""
        w = self.widget()
        return [index.row() for index in w.selectionModel().selectedRows()] if w.selectionModel() else []

    def selectedColumns(self):
        """Return selected column numbers."""
        w = self.widget()
        return [index.column() for index in w.selectionModel().selectedColumns()] if w.selectionModel() else []

    def selectedRowCount(self):
        """Count fully selected rows."""
        return len(self.selectedRows())

    def selectedColumnCount(self):
        """Count fully selected columns."""
        return len(self.selectedColumns())

    def isRowSelected(self, row):
        """Return whether the row is fully selected."""
        w = self.widget()
        return w.selectionModel() is not None and w.selectionModel().isRowSelected(row, w.rootIndex())

    def isColumnSelected(self, column):
        """Return whether the column is fully selected."""
        w = self.widget()
        return w.selectionModel() is not None and w.selectionModel().isColumnSelected(column, w.rootIndex())

    def _select_axis(self, row, column, axis, select):
        w = self.widget()
        cell = self.cellAt(row, column)
        selection = w.selectionModel()
        if cell is None or selection is None or w.selectionMode() == w.NoSelection:
            return False
        flag = selection.Select if select else selection.Deselect
        selection.select(QModelIndex(cell.index), flag | getattr(selection, axis))
        return True

    def selectRow(self, row):
        """Select all cells in a row."""
        return self._select_axis(row, 0, "Rows", True)

    def unselectRow(self, row):
        """Deselect all cells in a row."""
        return self._select_axis(row, 0, "Rows", False)

    def selectColumn(self, column):
        """Select all cells in a column."""
        return self._select_axis(0, column, "Columns", True)

    def unselectColumn(self, column):
        """Deselect all cells in a column."""
        return self._select_axis(0, column, "Columns", False)

    def modelChange(self, event):
        self._invalidate(event.modelChangeType() == event.ModelReset)
