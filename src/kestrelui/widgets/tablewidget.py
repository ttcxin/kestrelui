"""An item-based table backed by an in-memory cell model."""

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
                self.setIcon(values.pop(0))
            if values:
                self.setText(values[0])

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
        self._item_model.setItemPrototype(QTableWidgetItem()._cell)
        super().setModel(self._item_model)
        self._item_model.dataChanged.connect(self._cells_changed)
        self._selection_mode = self.ExtendedSelection
        for origin, item_signal, cell_signal in (
            (self.pressed, self.itemPressed, self.cellPressed), (self.clicked, self.itemClicked, self.cellClicked),
            (self.doubleClicked, self.itemDoubleClicked, self.cellDoubleClicked),
            (self.activated, self.itemActivated, self.cellActivated), (self.entered, self.itemEntered, self.cellEntered),
        ):
            origin.connect(lambda index, isig=item_signal, csig=cell_signal: self._item_signal(index, isig, csig))

    def _item_signal(self, index, item_signal, cell_signal):
        item = self.itemFromIndex(index)
        if item is not None:
            item_signal.emit(item)
        cell_signal.emit(index.row(), index.column())

    def _cells_changed(self, first, last, roles):
        for row in range(first.row(), last.row() + 1):
            for column in range(first.column(), last.column() + 1):
                item = self.item(row, column)
                if item is not None:
                    self.itemChanged.emit(item)
                self.cellChanged.emit(row, column)
        header = self.horizontalHeader()
        if self.isSortingEnabled() and first.column() <= header.sortIndicatorSection() <= last.column():
            self._item_model.sort(header.sortIndicatorSection(), header.sortIndicatorOrder())

    def rowCount(self):
        """Return the number of logical rows."""
        return self._item_model.rowCount()

    def setRowCount(self, rows):
        """Resize the item grid vertically."""
        self._item_model.setRowCount(rows)

    def columnCount(self):
        """Return the number of logical columns."""
        return self._item_model.columnCount()

    def setColumnCount(self, columns):
        """Resize the item grid horizontally."""
        self._item_model.setColumnCount(columns)

    def setItem(self, row, column, item):
        """Give the table ownership of a cell item."""
        if not (0 <= row < self.rowCount() and 0 <= column < self.columnCount()):
            return
        if item is None:
            self.takeItem(row, column)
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
        return self.item(index.row(), index.column()) if index.model() is self._item_model else None

    def items(self, data):
        """Return the live table items attached to an in-process drop payload."""
        return _items_from_mime(self, data, QTableWidgetItem)

    def itemAt(self, *position):
        """Return the item beneath a viewport-local point."""
        return self.itemFromIndex(self.indexAt(position[0] if len(position) == 1 else QPoint(*position)))

    def visualItemRect(self, item):
        """Return the viewport rectangle occupied by an item."""
        return self.visualRect(self.indexFromItem(item))

    def currentItem(self):
        """Return the item at the current cell, if populated."""
        return self.itemFromIndex(self.currentIndex())

    def currentRow(self):
        """Return the logical row of the current cell."""
        return self.currentIndex().row()

    def currentColumn(self):
        """Return the logical column of the current cell."""
        return self.currentIndex().column()

    def setCurrentCell(self, row, column, command=None):
        """Make a cell current with an optional selection command."""
        index = self._item_model.index(row, column)
        if command is None:
            self.setCurrentIndex(index)
        else:
            self.selectionModel().setCurrentIndex(index, command)

    def setCurrentItem(self, item, command=None):
        """Set the current item and optional selection command."""
        index = self.indexFromItem(item)
        self.setCurrentCell(index.row(), index.column(), command)

    def currentChanged(self, current, previous):
        """Forward current-index notifications using items and coordinates."""
        super().currentChanged(current, previous)
        current_item, previous_item = self.itemFromIndex(current), self.itemFromIndex(previous)
        if current_item is not previous_item:
            self.currentItemChanged.emit(current_item, previous_item)
        self.currentCellChanged.emit(current.row(), current.column(), previous.row(), previous.column())

    def selectionChanged(self, selected, deselected):
        """Notify when selected table items change."""
        super().selectionChanged(selected, deselected)
        self.itemSelectionChanged.emit()

    def selectedItems(self):
        """Return populated selected items."""
        return [item for index in self.selectionModel().selectedIndexes()
                if (item := self.itemFromIndex(index)) is not None]

    def setHorizontalHeaderLabels(self, labels):
        """Set the column titles."""
        for column, text in enumerate(labels):
            if column >= self.columnCount():
                break
            self.setHorizontalHeaderItem(column, QTableWidgetItem(text))

    def setVerticalHeaderLabels(self, labels):
        """Set the row titles."""
        for row, text in enumerate(labels):
            if row >= self.rowCount():
                break
            self.setVerticalHeaderItem(row, QTableWidgetItem(text))

    def setHorizontalHeaderItem(self, column, item):
        """Give the table ownership of a column's header item."""
        if 0 <= column < self.columnCount() and item.tableWidget() is None:
            self._item_model.setHorizontalHeaderItem(column, item._cell)

    def horizontalHeaderItem(self, column):
        """Return the item serving as the column header."""
        return getattr(self._item_model.horizontalHeaderItem(column), "entry", None)

    def setVerticalHeaderItem(self, row, item):
        """Give the table ownership of a row's header item."""
        if 0 <= row < self.rowCount() and item.tableWidget() is None:
            self._item_model.setVerticalHeaderItem(row, item._cell)

    def verticalHeaderItem(self, row):
        """Return the item serving as the row header."""
        return getattr(self._item_model.verticalHeaderItem(row), "entry", None)

    def setCellWidget(self, row, column, widget):
        """Place a widget in a cell."""
        self.setIndexWidget(self._item_model.index(row, column), widget)

    def cellWidget(self, row, column):
        """Return the widget placed in a cell."""
        return self.indexWidget(self._item_model.index(row, column))

    def removeCellWidget(self, row, column):
        """Remove the widget placed in a cell."""
        self.setCellWidget(row, column, None)

    def sortItems(self, column, order=Qt.AscendingOrder):
        """Sort whole rows by the values in a column."""
        self.sortByColumn(column, order)

    def insertRow(self, row):
        """Insert an empty row."""
        self._item_model.insertRows(row, 1)

    def insertColumn(self, column):
        """Insert an empty column."""
        self._item_model.insertColumns(column, 1)

    def removeRow(self, row):
        """Remove a row and its items."""
        self._item_model.removeRows(row, 1)

    def removeColumn(self, column):
        """Remove a column and its items."""
        self._item_model.removeColumns(column, 1)

    def clearContents(self):
        """Discard cell items and selections while keeping header labels."""
        self._clear_items(False)

    def selectedRanges(self):
        """Return the rectangular ranges in the current selection."""
        return [QTableWidgetSelectionRange(r.top(), r.left(), r.bottom(), r.right())
                for r in self.selectionModel().selection()]

    def setRangeSelected(self, range, select):
        """Select or deselect the cells inside a table range."""
        top, left = max(0, range.topRow()), max(0, range.leftColumn())
        bottom = min(self.rowCount() - 1, range.bottomRow())
        right = min(self.columnCount() - 1, range.rightColumn())
        if top <= bottom and left <= right:
            model = self.model()
            selection = QItemSelection(model.index(top, left), model.index(bottom, right))
            decision = QItemSelectionModel.Select if select else QItemSelectionModel.Deselect
            self.selectionModel().select(selection, decision)

    def clear(self):
        """Discard cell items, headers and selection while keeping dimensions."""
        self._clear_items(True)

    def _clear_items(self, headers):
        model = self._item_model
        rows, columns = self.rowCount(), self.columnCount()
        model.beginResetModel()
        model._root._attach(None)
        model._root = QStandardItem(rows, columns)
        model._root._attach(model)
        if headers:
            for items in model._headers.values():
                for cell in items.values():
                    cell._attach(None)
                items.clear()
        model.endResetModel()
