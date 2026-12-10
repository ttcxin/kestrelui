"""Tree traversal and table selection value types."""

from enum import IntFlag

from kestrelui.core import Qt

from .treewidget import QTreeWidget


class QTreeWidgetItemIterator:
    """Traverse a tree widget in pre-order, filtering on item state."""

    class IteratorFlag(IntFlag):
        """Item predicates that can be combined to narrow traversal."""

        All = 0
        Hidden = 0x1
        NotHidden = 0x2
        Selected = 0x4
        Unselected = 0x8
        Selectable = 0x10
        NotSelectable = 0x20
        DragEnabled = 0x40
        DragDisabled = 0x80
        DropEnabled = 0x100
        DropDisabled = 0x200
        HasChildren = 0x400
        NoChildren = 0x800
        Checked = 0x1000
        NotChecked = 0x2000
        Enabled = 0x4000
        Disabled = 0x8000
        Editable = 0x10000
        NotEditable = 0x20000
        UserFlag = 0x01000000

    IteratorFlags = IteratorFlag
    All = IteratorFlag.All
    locals().update(IteratorFlag.__members__)

    def __init__(self, source, flags=All):
        if isinstance(source, QTreeWidgetItemIterator):
            self._root, self._flags, self._item = source._root, source._flags, source._item
            self._synthetic_root = source._synthetic_root
            return
        if isinstance(source, QTreeWidget):
            self._root = source.invisibleRootItem()
            self._synthetic_root = True
            self._item = self._root.child(0)
        else:
            self._item = self._root = source
            while self._root.parent() is not None:
                self._root = self._root.parent()
            tree = source.treeWidget()
            self._synthetic_root = tree is not None
            if tree is not None:
                self._root = tree.invisibleRootItem()
        self._flags = self.IteratorFlag(flags)
        if self._item is not None and not self._matches(self._item):
            self += 1

    def _matches(self, item):
        flags = self._flags
        if not flags:
            return True
        item_flags = item.flags()
        states = (item.isHidden(), item.isSelected(), item_flags & Qt.ItemIsSelectable,
                  item_flags & Qt.ItemIsDragEnabled, item_flags & Qt.ItemIsDropEnabled,
                  item.childCount(), item.checkState(0) != Qt.Unchecked, not item.isDisabled(),
                  item_flags & Qt.ItemIsEditable)
        return all(not flags & (1 << (2 * bit + (1 if state else 0)))
                   for bit, state in enumerate(states))

    def _parent(self, item):
        if item is self._root:
            return None
        return item.parent() or self._root

    def _advance(self, item, forward):
        if forward and item.childCount():
            return item.child(0)
        parent = self._parent(item)
        if not forward:
            if parent is None:
                return None
            row = parent.indexOfChild(item)
            if row == 0:
                return None if self._synthetic_root and parent is self._root else parent
            previous = parent.child(row - 1)
            while previous is not None and previous.childCount():
                previous = previous.child(previous.childCount() - 1)
            return previous
        while parent is not None:
            sibling = parent.child(parent.indexOfChild(item) + 1)
            if sibling is not None:
                return sibling
            item, parent = parent, self._parent(parent)
        return None

    def value(self):
        """Return the current item, or None after traversal."""
        return self._item

    def __iadd__(self, count):
        """Move by a signed number of matching items."""
        forward = count >= 0
        for _ in range(abs(count)):
            if self._item is None:
                break
            self._item = self._advance(self._item, forward)
            while self._item is not None and not self._matches(self._item):
                self._item = self._advance(self._item, forward)
        return self

    def __isub__(self, count):
        """Move backward by a signed number of matching items."""
        return self.__iadd__(-count)

    def __iter__(self):
        return self

    def __next__(self):
        item = self.value()
        if item is None:
            raise StopIteration
        self += 1
        return item


class QTableWidgetSelectionRange:
    """An inclusive rectangular range of table cells."""

    def __init__(self, top=-1, left=-1, bottom=-2, right=-2):
        if isinstance(top, QTableWidgetSelectionRange):
            top, left, bottom, right = top._coordinates
        self._coordinates = tuple(map(int, (top, left, bottom, right)))

    def topRow(self):
        """Return the first row."""
        return self._coordinates[0]

    def leftColumn(self):
        """Return the first column."""
        return self._coordinates[1]

    def bottomRow(self):
        """Return the last row."""
        return self._coordinates[2]

    def rightColumn(self):
        """Return the last column."""
        return self._coordinates[3]

    def rowCount(self):
        """Return the number of rows."""
        return self.bottomRow() - self.topRow() + 1

    def columnCount(self):
        """Return the number of columns."""
        return self.rightColumn() - self.leftColumn() + 1
