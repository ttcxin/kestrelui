"""An item-based table backed by an in-memory cell model."""

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QItemSelection, QItemSelectionModel, QModelIndex, QPoint, Qt, Signal
from kestrelui.gui import QIcon, QStandardItem, QStandardItemModel

from ._views_items import _WidgetItem, _items_from_mime
from .itemhelpers import QTableWidgetSelectionRange
from .tableview import QTableView


class QTableWidgetItem(_WidgetItem):
    """A role-based cell owned by a QTableWidget."""

    Type, UserType = 0, 1000

    def __init__(self, *args, type=Type):
        values = list(args)
        if values and isinstance(values[-1], int):
            type = values.pop()
        self._type = type
        other = values[0] if values and isinstance(values[0], QTableWidgetItem) else None
        self._cell = self._new_cell(other)
        if values and other is None:
            if isinstance(values[0], QIcon):
                self.__class__.setIcon(self, values.pop(0))
            if values:
                self.__class__.setText(self, values[0])

    def clone(self):
        """Copy the cell data and flags into a detached item."""
        return QTableWidgetItem(self)

    def tableWidget(self):
        """Return the table that owns the item."""
        return self._view()

    def row(self):
        """Return this item's logical row."""
        return self._cell.row()

    def column(self):
        """Return this item's logical column."""
        return self._cell.column()


class QTableWidget(QTableView):
    """Display an owned table of QTableWidgetItem objects."""

    itemPressed = Signal(QTableWidgetItem)
    itemClicked = Signal(QTableWidgetItem)
    itemDoubleClicked = Signal(QTableWidgetItem)
    itemActivated = Signal(QTableWidgetItem)
    itemEntered = Signal(QTableWidgetItem)
    itemChanged = Signal(QTableWidgetItem)
    currentItemChanged = Signal(QTableWidgetItem, QTableWidgetItem)
    itemSelectionChanged = Signal()
    cellPressed = Signal(int, int)
    cellClicked = Signal(int, int)
    cellDoubleClicked = Signal(int, int)
    cellActivated = Signal(int, int)
    cellEntered = Signal(int, int)
    cellChanged = Signal(int, int)
    currentCellChanged = Signal(int, int, int, int)

    def __init__(self, rows=0, columns=0, parent=None):
        if not isinstance(rows, int):
            parent, rows = rows, 0
        super().__init__(parent)
        self._item_model = QStandardItemModel(rows, columns, self)
        type(self._item_model).setItemPrototype(self._item_model, QTableWidgetItem()._cell)
        super().setModel(self._item_model)
        _signal(self._item_model, "dataChanged").connect(self._cells_changed)
        self._selection_mode = self.ExtendedSelection
        for origin, item_signal, cell_signal in (
            (_signal(self, "pressed"), _signal(self, "itemPressed"), _signal(self, "cellPressed")), (_signal(self, "clicked"), _signal(self, "itemClicked"), _signal(self, "cellClicked")),
            (_signal(self, "doubleClicked"), _signal(self, "itemDoubleClicked"), _signal(self, "cellDoubleClicked")),
            (_signal(self, "activated"), _signal(self, "itemActivated"), _signal(self, "cellActivated")), (_signal(self, "entered"), _signal(self, "itemEntered"), _signal(self, "cellEntered")),
        ):
            origin.connect(lambda index, isig=item_signal, csig=cell_signal: self._item_signal(index, isig, csig))

    def _item_signal(self, index, item_signal, cell_signal):
        item = type(self).itemFromIndex(self, index)
        if item is not None:
            item_signal.emit(item)
        cell_signal.emit(index.row(), index.column())

    def _cells_changed(self, first, last, roles):
        for row in range(first.row(), last.row() + 1):
            for column in range(first.column(), last.column() + 1):
                item = type(self).item(self, row, column)
                if item is not None:
                    _signal(self, "itemChanged").emit(item)
                _signal(self, "cellChanged").emit(row, column)
        header = type(self).horizontalHeader(self)
        if type(self).isSortingEnabled(self) and first.column() <= header.sortIndicatorSection() <= last.column():
            _virtual(self._item_model, "sort")(header.sortIndicatorSection(), header.sortIndicatorOrder())

    def rowCount(self):
        """Return the number of logical rows."""
        return _virtual(self._item_model, "rowCount")()

    def setRowCount(self, rows):
        """Resize the item grid vertically."""
        self._item_model.setRowCount(rows)

    def columnCount(self):
        """Return the number of logical columns."""
        return _virtual(self._item_model, "columnCount")()

    def setColumnCount(self, columns):
        """Resize the item grid horizontally."""
        self._item_model.setColumnCount(columns)

    def setItem(self, row, column, item):
        """Give the table ownership of a cell item."""
        if not (0 <= row < type(self).rowCount(self) and 0 <= column < type(self).columnCount(self)):
            return
        if item is None:
            type(self).takeItem(self, row, column)
        elif item.tableWidget() is None:
            self._item_model.setItem(row, column, item._cell)

    def item(self, row, column):
        """Return the populated item in a cell."""
        return getattr(self._item_model.item(row, column), "entry", None)

    def takeItem(self, row, column):
        """Detach the item from a cell without removing the cell."""
        return getattr(self._item_model.takeItem(row, column), "entry", None)

    def indexFromItem(self, item):
        """Return the model index of an owned item."""
        if item is not None and item.tableWidget() is self:
            return item._cell.index()
        return QModelIndex()

    def itemFromIndex(self, index):
        """Return the populated item represented by an index."""
        return type(self).item(self, index.row(), index.column()) if index.model() is self._item_model else None

    def items(self, data):
        """Return the live table items attached to an in-process drop payload."""
        return _items_from_mime(self, data, QTableWidgetItem)

    def itemAt(self, *position):
        """Return the item beneath a viewport-local point."""
        return type(self).itemFromIndex(self, _virtual(self, "indexAt")(position[0] if len(position) == 1 else QPoint(*position)))

    def visualItemRect(self, item):
        """Return the viewport rectangle occupied by an item."""
        return _virtual(self, "visualRect")(type(self).indexFromItem(self, item))

    def currentItem(self):
        """Return the item at the current cell, if populated."""
        return type(self).itemFromIndex(self, type(self).currentIndex(self))

    def currentRow(self):
        """Return the logical row of the current cell."""
        return type(self).currentIndex(self).row()

    def currentColumn(self):
        """Return the logical column of the current cell."""
        return type(self).currentIndex(self).column()

    def setCurrentCell(self, row, column, command=None):
        """Make a cell current with an optional selection command."""
        index = _virtual(self._item_model, "index")(row, column)
        if command is None:
            type(self).setCurrentIndex(self, index)
        else:
            type(self).selectionModel(self).setCurrentIndex(index, command)

    def setCurrentItem(self, item, command=None):
        """Set the current item and optional selection command."""
        index = type(self).indexFromItem(self, item)
        type(self).setCurrentCell(self, index.row(), index.column(), command)

    def currentChanged(self, current, previous):
        """Forward current-index notifications using items and coordinates."""
        super().currentChanged(current, previous)
        current_item, previous_item = type(self).itemFromIndex(self, current), type(self).itemFromIndex(self, previous)
        if current_item is not previous_item:
            _signal(self, "currentItemChanged").emit(current_item, previous_item)
        _signal(self, "currentCellChanged").emit(current.row(), current.column(), previous.row(), previous.column())

    def selectionChanged(self, selected, deselected):
        """Notify when selected table items change."""
        super().selectionChanged(selected, deselected)
        _signal(self, "itemSelectionChanged").emit()

    def selectedItems(self):
        """Return populated selected items."""
        return [item for index in type(self).selectionModel(self).selectedIndexes()
                if (item := type(self).itemFromIndex(self, index)) is not None]

    def setHorizontalHeaderLabels(self, labels):
        """Set the column titles."""
        for column, text in enumerate(labels):
            if column >= type(self).columnCount(self):
                break
            type(self).setHorizontalHeaderItem(self, column, QTableWidgetItem(text))

    def setVerticalHeaderLabels(self, labels):
        """Set the row titles."""
        for row, text in enumerate(labels):
            if row >= type(self).rowCount(self):
                break
            type(self).setVerticalHeaderItem(self, row, QTableWidgetItem(text))

    def setHorizontalHeaderItem(self, column, item):
        """Give the table ownership of a column's header item."""
        if 0 <= column < type(self).columnCount(self) and item.tableWidget() is None:
            self._item_model.setHorizontalHeaderItem(column, item._cell)

    def horizontalHeaderItem(self, column):
        """Return the item serving as the column header."""
        return getattr(self._item_model.horizontalHeaderItem(column), "entry", None)

    def setVerticalHeaderItem(self, row, item):
        """Give the table ownership of a row's header item."""
        if 0 <= row < type(self).rowCount(self) and item.tableWidget() is None:
            self._item_model.setVerticalHeaderItem(row, item._cell)

    def verticalHeaderItem(self, row):
        """Return the item serving as the row header."""
        return getattr(self._item_model.verticalHeaderItem(row), "entry", None)

    def setCellWidget(self, row, column, widget):
        """Place a widget in a cell."""
        type(self).setIndexWidget(self, _virtual(self._item_model, "index")(row, column), widget)

    def cellWidget(self, row, column):
        """Return the widget placed in a cell."""
        return type(self).indexWidget(self, _virtual(self._item_model, "index")(row, column))

    def removeCellWidget(self, row, column):
        """Remove the widget placed in a cell."""
        type(self).setCellWidget(self, row, column, None)

    def sortItems(self, column, order=Qt.AscendingOrder):
        """Sort whole rows by the values in a column."""
        type(self).sortByColumn(self, column, order)

    def insertRow(self, row):
        """Insert an empty row."""
        _virtual(self._item_model, "insertRows")(row, 1)

    def insertColumn(self, column):
        """Insert an empty column."""
        _virtual(self._item_model, "insertColumns")(column, 1)

    def removeRow(self, row):
        """Remove a row and its items."""
        _virtual(self._item_model, "removeRows")(row, 1)

    def removeColumn(self, column):
        """Remove a column and its items."""
        _virtual(self._item_model, "removeColumns")(column, 1)

    def clearContents(self):
        """Discard cell items and selections while keeping header labels."""
        self._clear_items(False)

    def selectedRanges(self):
        """Return the rectangular ranges in the current selection."""
        return [QTableWidgetSelectionRange(r.top(), r.left(), r.bottom(), r.right())
                for r in type(self).selectionModel(self).selection()]

    def setRangeSelected(self, range, select):
        """Select or deselect the cells inside a table range."""
        top, left = max(0, range.topRow()), max(0, range.leftColumn())
        bottom = min(type(self).rowCount(self) - 1, range.bottomRow())
        right = min(type(self).columnCount(self) - 1, range.rightColumn())
        if top <= bottom and left <= right:
            model = type(self).model(self)
            selection = QItemSelection(_virtual(model, "index")(top, left), _virtual(model, "index")(bottom, right))
            decision = QItemSelectionModel.Select if select else QItemSelectionModel.Deselect
            type(self).selectionModel(self).select(selection, decision)

    def clear(self):
        """Discard cell items, headers and selection while keeping dimensions."""
        self._clear_items(True)

    def _clear_items(self, headers):
        model = self._item_model
        rows, columns = type(self).rowCount(self), type(self).columnCount(self)
        type(model).beginResetModel(model)
        model._root._attach(None)
        model._root = QStandardItem(rows, columns)
        model._root._attach(model)
        if headers:
            for items in model._headers.values():
                for cell in items.values():
                    cell._attach(None)
                items.clear()
        type(model).endResetModel(model)
