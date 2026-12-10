"""A convenience list whose entries own their data."""

from kestrelui.core._dispatch import _signal, _virtual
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
                self.__class__.setIcon(self, values.pop(0))
            if values:
                self.__class__.setText(self, values[0])
        if parent is not None:
            parent.__class__.addItem(parent, self)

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
        type(self._item_model).setItemPrototype(self._item_model, QListWidgetItem()._cell)
        self._item_sorting = False
        self._item_sort_order = Qt.AscendingOrder
        super().setModel(self._item_model)
        _signal(self._item_model, "itemChanged").connect(self._item_changed)
        for origin, target in ((_signal(self, "pressed"), _signal(self, "itemPressed")), (_signal(self, "clicked"), _signal(self, "itemClicked")),
                               (_signal(self, "doubleClicked"), _signal(self, "itemDoubleClicked")), (_signal(self, "activated"), _signal(self, "itemActivated")),
                               (_signal(self, "entered"), _signal(self, "itemEntered"))):
            origin.connect(lambda index, sig=target: sig.emit(type(self).itemFromIndex(self, index)))

    def count(self):
        """Return the total number of list items."""
        return _virtual(self._item_model, "rowCount")()

    def addItem(self, item):
        """Append a text item or a QListWidgetItem."""
        type(self).insertItem(self, type(self).count(self), item)

    def addItems(self, labels):
        """Append a collection of text labels."""
        type(self).insertItems(self, type(self).count(self), labels)

    def insertItem(self, row, item):
        """Insert an item at a bounded row position."""
        if isinstance(item, str):
            item = QListWidgetItem(item)
        if item is None or type(item).listWidget(item) is not None:
            return
        type(self._item_model).insertRow(self._item_model, max(0, min(row, type(self).count(self))), item._cell)
        if self._item_sorting:
            type(self).sortItems(self, self._item_sort_order)

    def insertItems(self, row, labels):
        """Insert consecutive rows populated from strings."""
        row = max(0, min(row, type(self).count(self)))
        root = type(self._item_model).invisibleRootItem(self._item_model)
        root._insert(row, [[QListWidgetItem(label)._cell] for label in labels])
        if self._item_sorting:
            type(self).sortItems(self, self._item_sort_order)

    def item(self, row):
        """Return the item at a row, or None."""
        cell = type(self._item_model).item(self._item_model, row)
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
        _virtual(self._item_model, "removeRows")(0, type(self).count(self))

    def currentItem(self):
        """Return the item at the current index."""
        return type(self).item(self, type(self).currentRow(self))

    def currentRow(self):
        """Return the row of the current item."""
        return type(self).currentIndex(self).row()

    def setCurrentRow(self, row, command=None):
        """Set current item by row with an optional selection command."""
        index = _virtual(self._item_model, "index")(row, 0)
        if command is None:
            type(self).setCurrentIndex(self, index)
        else:
            type(self).selectionModel(self).setCurrentIndex(index, command)

    def setCurrentItem(self, item, command=None):
        """Set the current item and optional selection command."""
        type(self).setCurrentRow(self, type(self).row(self, item), command)

    def findItems(self, text, flags):
        """Return list items whose display text matches the requested flags."""
        model = self._item_model
        matches = _virtual(model, "match")(_virtual(model, "index")(0, 0), Qt.DisplayRole, str(text), -1, flags)
        return [type(self).itemFromIndex(self, index) for index in matches]

    def indexFromItem(self, item):
        """Return the model index of an owned item."""
        return _virtual(self._item_model, "index")(type(self).row(self, item), 0)

    def items(self, data):
        """Return the live list items attached to an in-process drop payload."""
        return _items_from_mime(self, data, QListWidgetItem)

    def itemFromIndex(self, index):
        """Recover the list item corresponding to an index."""
        return type(self).item(self, index.row()) if index.model() is self._item_model else None

    def itemAt(self, *position):
        """Return the item beneath a viewport-local point."""
        return type(self).itemFromIndex(self, _virtual(self, "indexAt")(position[0] if len(position) == 1 else QPoint(*position)))

    def visualItemRect(self, item):
        """Return the rectangle of the item in the viewport."""
        return _virtual(self, "visualRect")(type(self).indexFromItem(self, item))

    def scrollToItem(self, item, hint=QListView.EnsureVisible):
        """Scroll the specified item into view."""
        _virtual(self, "scrollTo")(type(self).indexFromItem(self, item), hint)

    def selectedItems(self):
        """Return all selected list items."""
        return [type(self).itemFromIndex(self, index) for index in type(self).selectionModel(self).selectedIndexes()]

    def setItemWidget(self, item, widget):
        """Attach a viewport widget to an item."""
        type(self).setIndexWidget(self, type(self).indexFromItem(self, item), widget)

    def itemWidget(self, item):
        """Return the widget placed on an item."""
        return type(self).indexWidget(self, type(self).indexFromItem(self, item))

    def removeItemWidget(self, item):
        """Remove the widget placed on an item."""
        type(self).setItemWidget(self, item, None)

    def sortItems(self, order=Qt.AscendingOrder):
        """Sort the items in the specified order."""
        self._item_sort_order = Qt.SortOrder(order)
        _virtual(self._item_model, "sort")(0, order)

    def setSortingEnabled(self, enabled):
        """Keep items sorted as their values or membership change."""
        self._item_sorting = bool(enabled)
        if enabled:
            type(self).sortItems(self, self._item_sort_order)

    def isSortingEnabled(self):
        """Return whether list items stay sorted automatically."""
        return self._item_sorting

    def _item_changed(self, cell):
        _signal(self, "itemChanged").emit(cell.entry)
        if self._item_sorting:
            type(self).sortItems(self, self._item_sort_order)

    def currentChanged(self, current, previous):
        """Emit item, text and row changes for the current index."""
        super().currentChanged(current, previous)
        item, old = type(self).itemFromIndex(self, current), type(self).itemFromIndex(self, previous)
        _signal(self, "currentItemChanged").emit(item, old)
        text = type(item).text(item) if item is not None else ""
        if old is None or old.text() != text:
            _signal(self, "currentTextChanged").emit(text)
        if current.row() != previous.row():
            _signal(self, "currentRowChanged").emit(current.row())

    def selectionChanged(self, selected, deselected):
        """Forward the selection notification as an item-widget signal."""
        super().selectionChanged(selected, deselected)
        _signal(self, "itemSelectionChanged").emit()
