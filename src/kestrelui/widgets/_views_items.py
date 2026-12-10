"""Cell storage shared by the item-based widget wrappers."""

from kestrelui.core._dispatch import _virtual
from kestrelui.core import Qt
from kestrelui.core._model_mime import ITEM_DATA
from kestrelui.gui import QStandardItem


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
        return type(self._cell).text(self._cell)

    def setText(self, text):
        """Set the display and edit text."""
        type(self._cell).setText(self._cell, text)

    def icon(self):
        """Return the item's icon."""
        return self._cell.icon()

    def setIcon(self, icon):
        """Set the item's icon."""
        type(self._cell).setIcon(self._cell, icon)

    def toolTip(self):
        """Return the item's tooltip."""
        return self._cell.toolTip()

    def setToolTip(self, tip):
        """Set the item's tooltip."""
        self._cell.setToolTip(tip)

    def font(self):
        """Return the item's font."""
        return self._cell.font()

    def setFont(self, value):
        """Set the item's font."""
        self._cell.setFont(value)

    def background(self):
        """Return the item's background brush."""
        return self._cell.background()

    def setBackground(self, value):
        """Set the item's background brush."""
        self._cell.setBackground(value)

    def foreground(self):
        """Return the item's foreground brush."""
        return self._cell.foreground()

    def setForeground(self, value):
        """Set the item's foreground brush."""
        self._cell.setForeground(value)

    def sizeHint(self):
        """Return the item's size hint."""
        return self._cell.sizeHint()

    def setSizeHint(self, value):
        """Set the item's size hint."""
        self._cell.setSizeHint(value)

    def textAlignment(self):
        """Return the item's text alignment."""
        return self._cell.textAlignment()

    def setTextAlignment(self, value):
        """Set the item's text alignment."""
        self._cell.setTextAlignment(value)

    def statusTip(self):
        """Return the item's status message."""
        return self._cell.statusTip()

    def setStatusTip(self, value):
        """Set the item's status message."""
        self._cell.setStatusTip(value)

    def whatsThis(self):
        """Return the item's context help."""
        return self._cell.whatsThis()

    def setWhatsThis(self, value):
        """Set the item's context help."""
        self._cell.setWhatsThis(value)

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
        return _virtual(self._cell, "data")(role)

    def setData(self, role, value):
        """Set an item's model role."""
        _virtual(self._cell, "setData")(value, role)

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
        model = type(self._cell).model(self._cell)
        return _virtual(model, "parent")() if model is not None else None

    def type(self):
        """Return the type supplied when the item was constructed."""
        return self._type

    def __lt__(self, other):
        if isinstance(other, _WidgetItem):
            return self.text() < other.text()
        return NotImplemented


def _items_from_mime(view, data, item_type):
    session = view._kestrel_app._drag_session
    if session is None or session.drag.mimeData() is not data:
        return []
    payload = getattr(data, "_kestrel_standard_cells", None)
    if payload is None or bytes(data.data(ITEM_DATA)) != payload[0]:
        return []
    return [item for row in payload[1] for cell in row.values()
            if isinstance(item := getattr(cell, "entry", None), item_type)
            and item._view() is not None]
