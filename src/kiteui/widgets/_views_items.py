"""Cell storage shared by the item-based widget wrappers."""

from kiteui.core import Qt
from kiteui.gui import QStandardItem


class _Cell(QStandardItem):
    def __init__(self, entry, flags):
        super().__init__()
        self.entry = entry
        self._flags = flags

    def clone(self):
        """Produce a cell of the same convenience-item type."""
        return self.entry.clone()._cell


class _WidgetItem:
    _default_flags = (Qt.ItemIsSelectable | Qt.ItemIsEditable | Qt.ItemIsDragEnabled
                      | Qt.ItemIsDropEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)

    def _new_cell(self, other=None):
        cell = _Cell(self, self._default_flags)
        if other is not None:
            cell._roles = dict(other._cell._roles)
            cell._flags = other._cell.flags()
        return cell

    def text(self):
        """Return this item's text."""
        return self._cell.text()

    def setText(self, text):
        """Set the display and edit text."""
        self._cell.setText(text)

    def icon(self):
        """Return the item's icon."""
        return self._cell.icon()

    def setIcon(self, icon):
        """Set the item's icon."""
        self._cell.setIcon(icon)

    def toolTip(self):
        """Return the item's tooltip."""
        return self._cell.toolTip()

    def setToolTip(self, tip):
        """Set the item's tooltip."""
        self._cell.setToolTip(tip)

    def checkState(self):
        """Return the current item check state."""
        return self._cell.checkState()

    def setCheckState(self, state):
        """Set the current item check state."""
        self._cell.setCheckState(state)

    def flags(self):
        """Return the item's interaction flags."""
        return self._cell.flags()

    def setFlags(self, flags):
        """Replace the item's interaction flags."""
        self._cell.setFlags(flags)

    def data(self, role):
        """Return an item's model role."""
        return self._cell.data(role)

    def setData(self, role, value):
        """Set an item's model role."""
        self._cell.setData(value, role)

    def isSelected(self):
        """Return whether the item is selected in its owning widget."""
        view = self._view()
        return view is not None and view.selectionModel().isSelected(self._cell.index())

    def setSelected(self, selected):
        """Select or deselect the item in its owning widget."""
        view = self._view()
        if view is not None:
            selection = view.selectionModel()
            selection.select(self._cell.index(), view._scope(selection.Select if selected else selection.Deselect))

    def _view(self):
        model = self._cell.model()
        return model.parent() if model is not None else None

    def type(self):
        """Return the type supplied when the item was constructed."""
        return self._type

    def __lt__(self, other):
        if isinstance(other, _WidgetItem):
            return self.text() < other.text()
        return NotImplemented
