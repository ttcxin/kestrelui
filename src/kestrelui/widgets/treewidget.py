"""An item-based tree supporting per-column data and branch ownership."""

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QModelIndex, QPoint, QSize, Qt, Signal
from kestrelui.gui import QBrush, QFont, QIcon, QStandardItemModel

from ._views_items import _Cell, _WidgetItem
from .treeview import QTreeView


class QTreeWidgetItem(_WidgetItem):
    """A tree row with role values in each of its columns."""

    Type, UserType = 0, 1000
    _default_flags = (Qt.ItemIsSelectable | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled
                      | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)

    def __init__(self, *args, type=Type):
        values = list(args)
        if values and isinstance(values[-1], int):
            type = values.pop()
        self._type = type
        self._is_root = False
        self._cell = self._new_cell()
        self._cells = [self._cell]
        parent = None
        if values and isinstance(values[0], (QTreeWidget, QTreeWidgetItem)) and not (
                len(values) == 1 and type == self.Type and isinstance(values[0], QTreeWidgetItem)):
            parent = values.pop(0)
        elif values and isinstance(values[0], QTreeWidgetItem):
            parent = values.pop(0)
        preceding = values.pop(0) if values and isinstance(values[0], QTreeWidgetItem) else None
        labels = values[0] if values else ()
        for column, label in enumerate(labels):
            self.__class__.setText(self, column, label)
        if isinstance(parent, QTreeWidget):
            parent.insertTopLevelItem(parent.indexOfTopLevelItem(preceding) + 1 if preceding else parent.topLevelItemCount(), self)
        elif parent is not None:
            parent.insertChild(parent.indexOfChild(preceding) + 1 if preceding else parent.childCount(), self)

    def _column_cell(self, column, create=False):
        if column < 0:
            return None
        if create and column >= len(self._cells):
            self._cells.extend(_Cell(self, self._cell.flags()) for _ in range(column + 1 - len(self._cells)))
        if column >= len(self._cells):
            return None
        cell = self._cells[column]
        owner = self._cell._parent_item
        if create and owner is not None and cell._parent_item is None:
            owner.setChild(self._cell.row(), column, cell)
        return cell

    def text(self, column):
        """Return the text in a logical column."""
        cell = self._column_cell(column)
        return cell.text() if cell is not None else ""

    def setText(self, column, text):
        """Set the text in a logical column."""
        cell = self._column_cell(column, True)
        if cell is not None:
            type(cell).setText(cell, text)

    def icon(self, column):
        """Return the icon from a column."""
        cell = self._column_cell(column)
        return cell.icon() if cell is not None else QIcon()

    def setIcon(self, column, icon):
        """Set the icon in a column."""
        cell = self._column_cell(column, True)
        if cell is not None:
            cell.setIcon(icon)

    def background(self, column):
        """Return the brush assigned to a column's background."""
        return QBrush(_virtual(self, "data")(column, Qt.BackgroundRole))

    def setBackground(self, column, brush):
        """Set the background brush of the column's cell."""
        _virtual(self, "setData")(column, Qt.BackgroundRole, QBrush(brush))

    def foreground(self, column):
        """Return the brush assigned to a column's foreground."""
        return QBrush(_virtual(self, "data")(column, Qt.ForegroundRole))

    def setForeground(self, column, brush):
        """Set the foreground brush of the column's cell."""
        _virtual(self, "setData")(column, Qt.ForegroundRole, QBrush(brush))

    def toolTip(self, column):
        """Return the tooltip of a cell in the row."""
        return _virtual(self, "data")(column, Qt.ToolTipRole) or ""

    def setToolTip(self, column, tip):
        """Set the tooltip of a cell in the row."""
        _virtual(self, "setData")(column, Qt.ToolTipRole, str(tip))

    def font(self, column):
        """Return a copy of the font assigned to this column."""
        return QFont(_virtual(self, "data")(column, Qt.FontRole) or QFont())

    def setFont(self, column, font):
        """Set the font used to render this column."""
        _virtual(self, "setData")(column, Qt.FontRole, QFont(font))

    def sizeHint(self, column):
        """Return the explicit size hint for this column."""
        return QSize(_virtual(self, "data")(column, Qt.SizeHintRole) or QSize())

    def setSizeHint(self, column, size):
        """Set the preferred dimensions of this column's cell."""
        _virtual(self, "setData")(column, Qt.SizeHintRole, QSize(size))

    def isFirstColumnSpanned(self):
        """Return whether the row's first column spans the whole row."""
        widget = type(self).treeWidget(self)
        return widget is not None and widget.isFirstColumnSpanned(self._cell.row(), self._cell.index().parent())

    def setFirstColumnSpanned(self, span):
        """Set whether the first column covers the row in the attached view."""
        widget = type(self).treeWidget(self)
        if widget is not None:
            widget.setFirstColumnSpanned(self._cell.row(), self._cell.index().parent(), span)

    def checkState(self, column):
        """Return the check state of a cell in the row."""
        cell = self._column_cell(column)
        return cell.checkState() if cell is not None else Qt.Unchecked

    def setCheckState(self, column, state):
        """Set a column's check state."""
        _virtual(self, "setData")(column, Qt.CheckStateRole, Qt.CheckState(state))

    def data(self, column, role):
        """Return the stored role data for a column."""
        cell = self._column_cell(column)
        return cell.data(role) if cell is not None else None

    def setData(self, column, role, value):
        """Set role data for a column."""
        cell = self._column_cell(column, True)
        if cell is not None:
            cell.setData(value, role)

    def setFlags(self, flags):
        """Apply interaction flags across this row's columns."""
        for cell in self._cells:
            cell._flags = Qt.ItemFlag(flags)
        model = self._cell.model()
        index = self._cell.index()
        if index.isValid():
            _signal(model, "dataChanged").emit(index, index.siblingAtColumn(len(self._cells) - 1), [])

    def setDisabled(self, disabled):
        """Set the row's enabled flag."""
        flags = type(self).flags(self)
        type(self).setFlags(self, flags & ~Qt.ItemIsEnabled if disabled else flags | Qt.ItemIsEnabled)

    def isDisabled(self):
        """Return whether this row is disabled."""
        return not bool(type(self).flags(self) & Qt.ItemIsEnabled)

    def columnCount(self):
        """Return the number of populated column slots on the item."""
        return len(self._cells)

    def childCount(self):
        """Return the number of immediate child rows."""
        return self._cell.rowCount()

    def child(self, index):
        """Return the child item at a row."""
        return getattr(self._cell.child(index, 0), "entry", None)

    def indexOfChild(self, child):
        """Return a child's row under this item."""
        return child._cell.row() if child is not None and child._cell._parent_item is self._cell else -1

    def parent(self):
        """Return the parent item of a nested row."""
        parent = self._cell.parent()
        return getattr(parent, "entry", None)

    def treeWidget(self):
        """Return the owning tree widget."""
        return self._view()

    def addChild(self, child):
        """Append a child row."""
        type(self).insertChild(self, type(self).childCount(self), child)

    def addChildren(self, children):
        """Append each child row in order."""
        type(self).insertChildren(self, type(self).childCount(self), children)

    def insertChild(self, index, child):
        """Insert a detached child item at a row."""
        type(self).insertChildren(self, index, [child])

    def insertChildren(self, index, children):
        """Insert multiple detached child items."""
        widget = type(self).treeWidget(self)
        children = [child for child in children if child is not None and child._cell._parent_item is None]
        if widget is not None:
            pending = list(children)
            while pending:
                child = pending.pop()
                child._column_cell(widget.columnCount() - 1, True)
                if child.childCount():
                    child._cell.setColumnCount(max(child._cell.columnCount(), widget.columnCount()))
                    pending.extend(child.child(i) for i in range(child.childCount()))
        inserted = self._cell._insert(index, [list(child._cells) for child in children])
        if inserted and widget is not None and widget.isSortingEnabled():
            widget.sortByColumn(widget.sortColumn(), widget.header().sortIndicatorOrder())

    def takeChild(self, index):
        """Detach a child row and return it."""
        cells = self._cell.takeRow(index)
        return cells[0].entry if cells and cells[0] is not None else None

    def takeChildren(self):
        """Detach and return every child."""
        rows = self._cell._take(0, type(self).childCount(self))
        return [row[0].entry for row in rows if row and row[0] is not None]

    def removeChild(self, child):
        """Detach a child by reference."""
        type(self).takeChild(self, type(self).indexOfChild(self, child))

    def clone(self):
        """Copy the row, including its descendants."""
        clone = QTreeWidgetItem(type=self._type)
        clone._cells = [_Cell(clone, c.flags()) for c in self._cells]
        for source, cell in zip(self._cells, clone._cells):
            cell._roles = dict(source._roles)
        clone._cell = clone._cells[0]
        clone.addChildren(type(self).child(self, i).clone() for i in range(type(self).childCount(self)))
        return clone

    def sortChildren(self, column, order):
        """Sort the child rows by a column."""
        self._cell.sortChildren(column, order)

    def isExpanded(self):
        """Return whether the owning view has expanded this item."""
        widget = type(self).treeWidget(self)
        return widget is not None and widget.isExpanded(self._cell.index())

    def setExpanded(self, expanded):
        """Set expansion in the owning view."""
        widget = type(self).treeWidget(self)
        if widget is not None:
            widget.setExpanded(self._cell.index(), expanded)

    def isHidden(self):
        """Return whether the owning view has hidden this item."""
        widget = type(self).treeWidget(self)
        return widget is not None and widget.isRowHidden(self._cell.row(), self._cell.index().parent())

    def setHidden(self, hidden):
        """Set visibility in the owning view."""
        widget = type(self).treeWidget(self)
        if widget is not None:
            widget.setRowHidden(self._cell.row(), self._cell.index().parent(), hidden)


class QTreeWidget(QTreeView):
    """Own hierarchical item objects and translate view signals to items."""

    itemPressed = Signal(QTreeWidgetItem, int)
    itemClicked = Signal(QTreeWidgetItem, int)
    itemDoubleClicked = Signal(QTreeWidgetItem, int)
    itemActivated = Signal(QTreeWidgetItem, int)
    itemEntered = Signal(QTreeWidgetItem, int)
    itemChanged = Signal(QTreeWidgetItem, int)
    itemExpanded = Signal(QTreeWidgetItem)
    itemCollapsed = Signal(QTreeWidgetItem)
    currentItemChanged = Signal(QTreeWidgetItem, QTreeWidgetItem)
    itemSelectionChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._item_model = QStandardItemModel(0, 1, self)
        type(self._item_model).setItemPrototype(self._item_model, QTreeWidgetItem()._cell)
        self._root_item = QTreeWidgetItem()
        self._root_item._is_root = True
        self._root_item._cell = type(self._item_model).invisibleRootItem(self._item_model)
        super().setModel(self._item_model)
        _signal(self._item_model, "itemChanged").connect(self._item_changed)
        for origin, target in ((_signal(self, "pressed"), _signal(self, "itemPressed")), (_signal(self, "clicked"), _signal(self, "itemClicked")),
                               (_signal(self, "doubleClicked"), _signal(self, "itemDoubleClicked")), (_signal(self, "activated"), _signal(self, "itemActivated")),
                               (_signal(self, "entered"), _signal(self, "itemEntered"))):
            origin.connect(lambda index, sig=target: self._forward_item(index, sig))
        _signal(self, "expanded").connect(lambda index: _signal(self, "itemExpanded").emit(type(self).itemFromIndex(self, index)))
        _signal(self, "collapsed").connect(lambda index: _signal(self, "itemCollapsed").emit(type(self).itemFromIndex(self, index)))
        self._header_item = QTreeWidgetItem(["1"])
        type(self).setHeaderItem(self, self._header_item)

    def _forward_item(self, index, signal):
        item = type(self).itemFromIndex(self, index)
        if item is not None:
            signal.emit(item, index.column())

    def _item_changed(self, cell):
        item = getattr(cell, "entry", None)
        if item is not None:
            column = cell.column()
            if column < 0 and item is self._header_item:
                column = item._cells.index(cell)
            _signal(self, "itemChanged").emit(item, column)
            if type(self).isSortingEnabled(self) and column == type(self).sortColumn(self) and item is not self._header_item:
                _virtual(self._item_model, "sort")(column, type(self).header(self).sortIndicatorOrder())

    def columnCount(self):
        """Return the tree's number of columns."""
        return _virtual(self._item_model, "columnCount")()

    def setColumnCount(self, count):
        """Set the width of the tree's child grids."""
        count = max(0, count)
        if count == 0 and type(self).topLevelItemCount(self):
            type(self).clear(self)
        self._item_model.setColumnCount(count)
        pending = [self._root_item]
        while pending:
            owner = pending.pop()
            for row in range(owner.childCount()):
                item = owner.child(row)
                if item is None:
                    continue
                if count > 0:
                    for column in range(count):
                        item._column_cell(column, True)
                if item.childCount():
                    item._cell.setColumnCount(count)
                    pending.append(item)

    def headerItem(self):
        """Return the item providing header labels."""
        return self._header_item

    def setHeaderItem(self, item):
        """Install an item supplying the header's role data."""
        self._header_item = item
        if type(item).columnCount(item) > type(self).columnCount(self):
            type(self).setColumnCount(self, item.columnCount())
        for column, cell in enumerate(item._cells[:type(self).columnCount(self)]):
            type(self._item_model).setHorizontalHeaderItem(self._item_model, column, cell)

    def setHeaderLabels(self, labels):
        """Set one header text per supplied column."""
        type(self).setHeaderItem(self, QTreeWidgetItem(list(labels)))

    def setHeaderLabel(self, label):
        """Set the first header label."""
        type(self).setHeaderLabels(self, [label])

    def invisibleRootItem(self):
        """Return the item whose children are the top-level rows."""
        return self._root_item

    def topLevelItemCount(self):
        """Return the number of top-level items."""
        return self._root_item.childCount()

    def topLevelItem(self, index):
        """Return a top-level item by row."""
        return self._root_item.child(index)

    def indexOfTopLevelItem(self, item):
        """Return the item's current top-level row."""
        return self._root_item.indexOfChild(item)

    def addTopLevelItem(self, item):
        """Append an item at the top level."""
        self._root_item.addChild(item)

    def addTopLevelItems(self, items):
        """Append multiple top-level items."""
        self._root_item.addChildren(items)

    def insertTopLevelItem(self, index, item):
        """Insert a top-level item at a row."""
        self._root_item.insertChild(index, item)

    def insertTopLevelItems(self, index, items):
        """Insert multiple top-level items at a row."""
        self._root_item.insertChildren(index, items)

    def takeTopLevelItem(self, index):
        """Detach the item at a top-level row."""
        return self._root_item.takeChild(index)

    def clear(self):
        """Remove all items while keeping the column headers."""
        self._root_item._cell.removeRows(0, type(self).topLevelItemCount(self))

    def indexFromItem(self, item, column=0):
        """Return the index corresponding to a column of an owned item."""
        if item is not None and item.treeWidget() is self:
            return item._cell.index().siblingAtColumn(column)
        return QModelIndex()

    def itemFromIndex(self, index):
        """Return the row item for a model index."""
        if index.model() is not self._item_model:
            return None
        return getattr(self._item_model._item(index.siblingAtColumn(0)), "entry", None)

    def currentItem(self):
        """Return the current tree item."""
        return type(self).itemFromIndex(self, type(self).currentIndex(self))

    def currentColumn(self):
        """Return the tree's current column."""
        return type(self).currentIndex(self).column()

    def setCurrentItem(self, item, column=0, command=None):
        """Make the given item and column current."""
        index = type(self).indexFromItem(self, item, column)
        if command is None:
            type(self).setCurrentIndex(self, index)
        else:
            type(self).selectionModel(self).setCurrentIndex(index, command)

    def currentChanged(self, current, previous):
        """Notify when the current tree item changes."""
        super().currentChanged(current, previous)
        new, old = type(self).itemFromIndex(self, current), type(self).itemFromIndex(self, previous)
        if new is not old:
            _signal(self, "currentItemChanged").emit(new, old)

    def selectionChanged(self, selected, deselected):
        """Notify when selected tree items change."""
        super().selectionChanged(selected, deselected)
        _signal(self, "itemSelectionChanged").emit()

    def selectedItems(self):
        """Return the selected tree items without duplicate columns."""
        return list(dict.fromkeys(item for index in type(self).selectionModel(self).selectedIndexes()
                                  if (item := type(self).itemFromIndex(self, index)) is not None))

    def itemAt(self, *position):
        """Return the item beneath a viewport-local point."""
        return type(self).itemFromIndex(self, _virtual(self, "indexAt")(position[0] if len(position) == 1 else QPoint(*position)))

    def visualItemRect(self, item):
        """Return the viewport rectangle occupied by the item row."""
        rect = _virtual(self, "visualRect")(type(self).indexFromItem(self, item))
        if not rect.isEmpty():
            if type(self).layoutDirection(self) == Qt.RightToLeft:
                rect.setLeft(0)
            else:
                rect.setRight(_class_method(type(self).viewport(self), "width")() - 1)
        return rect

    def scrollToItem(self, item, hint=QTreeView.EnsureVisible):
        """Scroll a tree item into view."""
        _virtual(self, "scrollTo")(type(self).indexFromItem(self, item), hint)

    def expandItem(self, item):
        """Expand the supplied tree item."""
        type(self).expand(self, type(self).indexFromItem(self, item))

    def collapseItem(self, item):
        """Collapse the supplied tree item."""
        type(self).collapse(self, type(self).indexFromItem(self, item))

    def sortItems(self, column, order):
        """Sort the tree by the requested column."""
        type(self).sortByColumn(self, column, order)

    def sortColumn(self):
        """Return the column currently used to sort items."""
        return type(self).header(self).sortIndicatorSection()

    def setItemWidget(self, item, column, widget):
        """Install a widget in a column of an item."""
        type(self).setIndexWidget(self, type(self).indexFromItem(self, item, column), widget)

    def itemWidget(self, item, column):
        """Return the widget in a column of an item."""
        return type(self).indexWidget(self, type(self).indexFromItem(self, item, column))

    def removeItemWidget(self, item, column):
        """Remove a widget assigned to an item column."""
        type(self).setItemWidget(self, item, column, None)
