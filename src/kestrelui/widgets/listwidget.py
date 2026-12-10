"""A convenience list whose entries own their data."""

from kestrelui.core import QPoint, Qt, Signal
from kestrelui.gui import QIcon, QStandardItemModel

from ._views_items import _WidgetItem, _items_from_mime
from .listview import QListView


class QListWidgetItem(_WidgetItem):
    """A data item for use in a QListWidget."""

    Type, UserType = 0, 1000
    _default_flags = (Qt.ItemIsSelectable | Qt.ItemIsDragEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)

    def __init__(self, *args, parent=None, type=Type):
        values = list(args)
        if values and isinstance(values[-1], int):
            type = values.pop()
        if values and (isinstance(values[-1], QListWidget) or values[-1] is None):
            parent = values.pop()
        self._type = type
        other = values[0] if values and isinstance(values[0], QListWidgetItem) else None
        self._cell = self._new_cell(other)
        if values and other is None:
            if isinstance(values[0], QIcon):
                self.setIcon(values.pop(0))
            if values:
                self.setText(values[0])
        if parent is not None:
            parent.addItem(self)

    def listWidget(self):
        """Return the list that owns this item."""
        return self._view()

    def clone(self):
        """Copy the item without attaching it to a widget."""
        return QListWidgetItem(self)


class QListWidget(QListView):
    """Manage owned list items and expose item-based signals."""

    itemPressed = Signal(QListWidgetItem)
    itemClicked = Signal(QListWidgetItem)
    itemDoubleClicked = Signal(QListWidgetItem)
    itemActivated = Signal(QListWidgetItem)
    itemEntered = Signal(QListWidgetItem)
    itemChanged = Signal(QListWidgetItem)
    currentItemChanged = Signal(QListWidgetItem, QListWidgetItem)
    currentTextChanged = Signal(str)
    currentRowChanged = Signal(int)
    itemSelectionChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._item_model = QStandardItemModel(0, 1, self)
        self._item_model.setItemPrototype(QListWidgetItem()._cell)
        self._item_sorting = False
        self._item_sort_order = Qt.AscendingOrder
        super().setModel(self._item_model)
        self._item_model.itemChanged.connect(self._item_changed)
        for origin, target in ((self.pressed, self.itemPressed), (self.clicked, self.itemClicked),
                               (self.doubleClicked, self.itemDoubleClicked), (self.activated, self.itemActivated),
                               (self.entered, self.itemEntered)):
            origin.connect(lambda index, sig=target: sig.emit(self.itemFromIndex(index)))

    def count(self):
        """Return the total number of list items."""
        return self._item_model.rowCount()

    def addItem(self, item):
        """Append a text item or a QListWidgetItem."""
        self.insertItem(self.count(), item)

    def addItems(self, labels):
        """Append a collection of text labels."""
        self.insertItems(self.count(), labels)

    def insertItem(self, row, item):
        """Insert an item at a bounded row position."""
        if isinstance(item, str):
            item = QListWidgetItem(item)
        if item is None or item.listWidget() is not None:
            return
        self._item_model.insertRow(max(0, min(row, self.count())), item._cell)
        if self._item_sorting:
            self.sortItems(self._item_sort_order)

    def insertItems(self, row, labels):
        """Insert consecutive rows populated from strings."""
        row = max(0, min(row, self.count()))
        root = self._item_model.invisibleRootItem()
        root._insert(row, [[QListWidgetItem(label)._cell] for label in labels])
        if self._item_sorting:
            self.sortItems(self._item_sort_order)

    def item(self, row):
        """Return the item at a row, or None."""
        cell = self._item_model.item(row)
        return cell.entry if cell is not None else None

    def row(self, item):
        """Return the current row of an owned item."""
        return item._cell.row() if item is not None and item.listWidget() is self else -1

    def takeItem(self, row):
        """Remove an item and return it to the caller."""
        cells = self._item_model.takeRow(row)
        return cells[0].entry if cells and cells[0] is not None else None

    def clear(self):
        """Remove all list items and clear the current selection."""
        self._item_model.removeRows(0, self.count())

    def currentItem(self):
        """Return the item at the current index."""
        return self.item(self.currentRow())

    def currentRow(self):
        """Return the row of the current item."""
        return self.currentIndex().row()

    def setCurrentRow(self, row, command=None):
        """Set current item by row with an optional selection command."""
        index = self._item_model.index(row, 0)
        if command is None:
            self.setCurrentIndex(index)
        else:
            self.selectionModel().setCurrentIndex(index, command)

    def setCurrentItem(self, item, command=None):
        """Set the current item and optional selection command."""
        self.setCurrentRow(self.row(item), command)

    def findItems(self, text, flags):
        """Return list items whose display text matches the requested flags."""
        model = self._item_model
        matches = model.match(model.index(0, 0), Qt.DisplayRole, str(text), -1, flags)
        return [self.itemFromIndex(index) for index in matches]

    def indexFromItem(self, item):
        """Return the model index of an owned item."""
        return self._item_model.index(self.row(item), 0)

    def items(self, data):
        """Return the live list items attached to an in-process drop payload."""
        return _items_from_mime(self, data, QListWidgetItem)

    def itemFromIndex(self, index):
        """Recover the list item corresponding to an index."""
        return self.item(index.row()) if index.model() is self._item_model else None

    def itemAt(self, *position):
        """Return the item beneath a viewport-local point."""
        return self.itemFromIndex(self.indexAt(position[0] if len(position) == 1 else QPoint(*position)))

    def visualItemRect(self, item):
        """Return the rectangle of the item in the viewport."""
        return self.visualRect(self.indexFromItem(item))

    def scrollToItem(self, item, hint=QListView.EnsureVisible):
        """Scroll the specified item into view."""
        self.scrollTo(self.indexFromItem(item), hint)

    def selectedItems(self):
        """Return all selected list items."""
        return [self.itemFromIndex(index) for index in self.selectionModel().selectedIndexes()]

    def setItemWidget(self, item, widget):
        """Attach a viewport widget to an item."""
        self.setIndexWidget(self.indexFromItem(item), widget)

    def itemWidget(self, item):
        """Return the widget placed on an item."""
        return self.indexWidget(self.indexFromItem(item))

    def removeItemWidget(self, item):
        """Remove the widget placed on an item."""
        self.setItemWidget(item, None)

    def sortItems(self, order=Qt.AscendingOrder):
        """Sort the items in the specified order."""
        self._item_sort_order = Qt.SortOrder(order)
        self._item_model.sort(0, order)

    def setSortingEnabled(self, enabled):
        """Keep items sorted as their values or membership change."""
        self._item_sorting = bool(enabled)
        if enabled:
            self.sortItems(self._item_sort_order)

    def isSortingEnabled(self):
        """Return whether list items stay sorted automatically."""
        return self._item_sorting

    def _item_changed(self, cell):
        self.itemChanged.emit(cell.entry)
        if self._item_sorting:
            self.sortItems(self._item_sort_order)

    def currentChanged(self, current, previous):
        """Emit item, text and row changes for the current index."""
        super().currentChanged(current, previous)
        item, old = self.itemFromIndex(current), self.itemFromIndex(previous)
        self.currentItemChanged.emit(item, old)
        text = item.text() if item is not None else ""
        if old is None or old.text() != text:
            self.currentTextChanged.emit(text)
        if current.row() != previous.row():
            self.currentRowChanged.emit(current.row())

    def selectionChanged(self, selected, deselected):
        """Forward the selection notification as an item-widget signal."""
        super().selectionChanged(selected, deselected)
        self.itemSelectionChanged.emit()
