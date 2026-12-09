"""A one-column model backed by a list of strings."""

from .abstractitemmodel import QAbstractListModel, _ROOT
from .object import QObject
from .qt import Qt
from .variant import QVariant


class QStringListModel(QAbstractListModel):
    """Expose editable strings as a flat list."""

    def __init__(self, strings=None, parent=None):
        if isinstance(strings, QObject):
            parent, strings = strings, None
        super().__init__(parent)
        self.setSupportedDropActions(Qt.CopyAction | Qt.MoveAction)
        self._strings = [str(value) for value in strings] if strings is not None else []

    def stringList(self):
        """Return the strings in model order."""
        return list(self._strings)

    def setStringList(self, strings):
        """Replace the entire string list."""
        values = [str(value) for value in strings]
        self.beginResetModel()
        self._strings = values
        self.endResetModel()

    def rowCount(self, parent=_ROOT):
        """Return the number of top-level strings."""
        return 0 if parent.isValid() else len(self._strings)

    def data(self, index, role=Qt.DisplayRole):
        """Return the string for the display and edit roles."""
        if index.model() is self and 0 <= index.row() < len(self._strings):
            if role in (Qt.DisplayRole, Qt.EditRole):
                return self._strings[index.row()]
        return None

    def setData(self, index, value, role=Qt.EditRole):
        """Update a string with a display or edit role assignment."""
        if self.data(index, role) is None:
            return False
        value = value.toString() if isinstance(value, QVariant) else str(value)
        if self._strings[index.row()] != value:
            self._strings[index.row()] = value
            self.dataChanged.emit(index, index, [Qt.DisplayRole, Qt.EditRole])
        return True

    def flags(self, index):
        """Enable selection and editing for strings."""
        if not index.isValid():
            return Qt.ItemIsDropEnabled
        return super().flags(index) | Qt.ItemIsEditable | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled

    def insertRows(self, row, count, parent=_ROOT):
        """Insert a contiguous range of empty strings."""
        if parent.isValid() or count <= 0 or not 0 <= row <= len(self._strings):
            return False
        self.beginInsertRows(parent, row, row + count - 1)
        self._strings[row:row] = [""] * count
        self.endInsertRows()
        return True

    def removeRows(self, row, count, parent=_ROOT):
        """Remove a contiguous range of strings."""
        if parent.isValid() or count <= 0 or not 0 <= row <= len(self._strings) - count:
            return False
        self.beginRemoveRows(parent, row, row + count - 1)
        del self._strings[row:row + count]
        self.endRemoveRows()
        return True

    def moveRows(self, sourceParent, sourceRow, count, destinationParent, destinationChild):
        """Move a contiguous range of strings."""
        if sourceParent.isValid() or destinationParent.isValid():
            return False
        if not self.beginMoveRows(sourceParent, sourceRow, sourceRow + count - 1,
                                  destinationParent, destinationChild):
            return False
        picked = self._strings[sourceRow:sourceRow + count]
        del self._strings[sourceRow:sourceRow + count]
        pos = destinationChild - count if destinationChild > sourceRow else destinationChild
        self._strings[pos:pos] = picked
        self.endMoveRows()
        return True

    def sort(self, column, order=Qt.AscendingOrder):
        """Sort strings stably and keep persistent indexes attached."""
        if column != 0:
            return
        permutation = sorted(range(len(self._strings)), key=self._strings.__getitem__,
                             reverse=order == Qt.DescendingOrder)
        self.layoutAboutToBeChanged.emit([], self.VerticalSortHint)
        old = self.persistentIndexList()
        positions = {row: pos for pos, row in enumerate(permutation)}
        self._strings = [self._strings[row] for row in permutation]
        self.changePersistentIndexList(old, [self.index(positions[index.row()], 0) for index in old])
        self.layoutChanged.emit([], self.VerticalSortHint)
