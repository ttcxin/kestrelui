"""Map editor widgets to the fields of a model record."""

from enum import IntEnum
from weakref import ref

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QModelIndex, QObject, QPersistentModelIndex, Qt, QTimer, Signal

from .itemeditorfactory import _read_property, _user_property, _write_property
from .styleditemdelegate import QStyledItemDelegate


class QDataWidgetMapper(QObject):
    """Present a row or column from a model in a set of editor widgets."""

    class SubmitPolicy(IntEnum):
        """Choose when the mapper writes edits to the model."""

        AutoSubmit, ManualSubmit = range(2)

    AutoSubmit, ManualSubmit = SubmitPolicy
    currentIndexChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model = None
        self._connections = []
        self._root = QPersistentModelIndex()
        self._current = QPersistentModelIndex()
        self._reported_index = -1
        self._orientation = Qt.Horizontal
        self._policy = self.AutoSubmit
        self._default_delegate = QStyledItemDelegate(self)
        self._delegate = self._default_delegate
        self._mappings = {}
        self._submitting = False
        self._edit_receivers = {}

    def model(self):
        """Return the model being edited."""
        return self._model

    def setModel(self, model):
        """Replace the model and clear its mappings and position."""
        if model is self._model:
            return
        for signal, connection in self._connections:
            signal.disconnect(connection)
        self._connections.clear()
        type(self).clearMapping(self)
        self._model = model
        self._root = QPersistentModelIndex()
        self._current = QPersistentModelIndex()
        if model is not None:
            signals = ((_signal(model, "dataChanged"), self._data_changed), (_signal(model, "destroyed"), self._model_destroyed))
            for signal, method in signals:
                self._connections.append((signal, signal.connect(method)))
            for signal in (_signal(model, "modelReset"), _signal(model, "rowsInserted"), _signal(model, "rowsRemoved"), _signal(model, "rowsMoved"),
                           _signal(model, "columnsInserted"), _signal(model, "columnsRemoved"), _signal(model, "columnsMoved"), _signal(model, "layoutChanged")):
                self._connections.append((signal, signal.connect(self._structure_changed)))
        self._announce_index()

    def _model_destroyed(self, *_):
        type(self).setModel(self, None)

    def rootIndex(self):
        """Return the parent of mapped records."""
        return QModelIndex(self._root)

    def setRootIndex(self, index):
        """Change the parent of mapped records and clear the current position."""
        if index.isValid() and index.model() is not self._model:
            return
        self._root = QPersistentModelIndex(index)
        self._current = QPersistentModelIndex()
        self._announce_index()

    def orientation(self):
        """Return whether records are rows or columns."""
        return self._orientation

    def setOrientation(self, orientation):
        """Choose rows or columns as records and clear the mappings."""
        orientation = Qt.Orientation(orientation)
        if orientation != self._orientation:
            type(self).clearMapping(self)
            self._orientation = orientation
            self._current = QPersistentModelIndex()
            self._announce_index()

    def submitPolicy(self):
        """Return the current commit policy."""
        return self._policy

    def setSubmitPolicy(self, policy):
        """Change the commit policy and reload the current record."""
        policy = self.SubmitPolicy(policy)
        if policy != self._policy:
            self._policy = policy
            type(self).revert(self)

    def itemDelegate(self):
        """Return the delegate responsible for implicit mappings."""
        return self._delegate

    def setItemDelegate(self, delegate):
        """Use a custom delegate, or restore the default with None."""
        prior = self._delegate
        if prior is not self._default_delegate:
            prior.commitData.disconnect(self._delegate_commit)
            for widget in self._mappings:
                if not widget._deleted:
                    widget.removeEventFilter(prior)
        self._delegate = delegate if delegate is not None else self._default_delegate
        if self._delegate is not self._default_delegate:
            self._delegate.commitData.connect(self._delegate_commit)
            for widget in self._mappings:
                if not widget._deleted:
                    widget.installEventFilter(self._delegate)
        type(self).revert(self)

    def _delegate_commit(self, widget):
        if self._policy == self.AutoSubmit and widget in self._mappings:
            self._commit(widget)

    def addMapping(self, widget, section, propertyName=b""):
        """Map a widget to a field, optionally naming the edited property."""
        section = int(section)
        type(self).removeMapping(self, type(self).mappedWidgetAt(self, section))
        type(self).removeMapping(self, widget)
        name = propertyName.decode() if isinstance(propertyName, bytes) else str(propertyName)
        self._mappings[widget] = section, name
        receiver = widget.focusProxy() or widget
        self._edit_receivers[receiver] = widget
        receiver.installEventFilter(self)
        if self._delegate is not self._default_delegate:
            widget.installEventFilter(self._delegate)
        self._populate(widget)

    def removeMapping(self, widget):
        """Remove a widget's mapping."""
        if widget in self._mappings:
            del self._mappings[widget]
            receiver = next((receiver for receiver, owner in self._edit_receivers.items() if owner is widget), None)
            if receiver is not None:
                del self._edit_receivers[receiver]
                if not receiver._deleted:
                    receiver.removeEventFilter(self)
            if not widget._deleted and self._delegate is not self._default_delegate:
                widget.removeEventFilter(self._delegate)

    def clearMapping(self):
        """Remove all widget mappings."""
        for widget in list(self._mappings):
            type(self).removeMapping(self, widget)

    def mappedWidgetAt(self, section):
        """Return the widget mapped to a section, if present."""
        return next((widget for widget, (key, _) in self._mappings.items()
                     if key == section and not widget._deleted), None)

    def mappedSection(self, widget):
        """Return the widget's section or -1 when unmapped."""
        return self._mappings.get(widget, (-1, ""))[0]

    def mappedPropertyName(self, widget):
        """Return the mapped user property as bytes."""
        if widget not in self._mappings:
            return b""
        return (self._mappings[widget][1] or _user_property(type(widget))).encode()

    def _index(self, position, section):
        if self._model is None or position < 0:
            return QModelIndex()
        row, column = (position, section) if self._orientation == Qt.Horizontal else (section, position)
        return _virtual(self._model, "index")(row, column, type(self).rootIndex(self))

    def currentIndex(self):
        """Return the number of the current record, or -1."""
        return self._current.row() if self._orientation == Qt.Horizontal else self._current.column()

    def _announce_index(self):
        index = type(self).currentIndex(self)
        if index != self._reported_index:
            self._reported_index = index
            _signal(self, "currentIndexChanged").emit(index)

    def setCurrentIndex(self, index):
        """Display a record, committing the preceding record in AutoSubmit mode."""
        target = self._index(int(index), 0)
        if not target.isValid() or target == self._current:
            return
        if self._policy == self.AutoSubmit and self._current.isValid() and not self._submit_fields():
            return
        self._current = QPersistentModelIndex(target)
        type(self).revert(self)
        self._announce_index()

    def setCurrentModelIndex(self, index):
        """Display the record containing a cell under the mapper root."""
        if index.model() is self._model and index.parent() == type(self).rootIndex(self):
            type(self).setCurrentIndex(self, index.row() if self._orientation == Qt.Horizontal else index.column())

    def toFirst(self):
        """Display the first record."""
        type(self).setCurrentIndex(self, 0)

    def toNext(self):
        """Display the following record."""
        type(self).setCurrentIndex(self, type(self).currentIndex(self) + 1)

    def toPrevious(self):
        """Display the preceding record."""
        type(self).setCurrentIndex(self, type(self).currentIndex(self) - 1)

    def toLast(self):
        """Display the final record."""
        if self._model is not None:
            count = _virtual(self._model, 'rowCount') if self._orientation == Qt.Horizontal else _virtual(self._model, 'columnCount')
            type(self).setCurrentIndex(self, count(type(self).rootIndex(self)) - 1)

    def _populate(self, widget):
        if widget._deleted:
            type(self).removeMapping(self, widget)
            return
        section, name = self._mappings[widget]
        index = self._index(type(self).currentIndex(self), section)
        if not index.isValid():
            return
        if not name and self._delegate is not self._default_delegate:
            self._delegate.setEditorData(widget, index)
            return
        name = name or _user_property(type(widget))
        if name:
            value = index.data(Qt.EditRole)
            if value is None:
                current = _read_property(widget, name)
                if isinstance(current, (str, int, float, bool)):
                    value = type(current)()
                else:
                    return
            _write_property(widget, name, value)

    def _commit(self, widget):
        if widget._deleted:
            type(self).removeMapping(self, widget)
            return True
        section, name = self._mappings[widget]
        index = self._index(type(self).currentIndex(self), section)
        if not index.isValid():
            return False
        prior = self._submitting
        self._submitting = True
        try:
            if not name and self._delegate is not self._default_delegate:
                self._delegate.setModelData(widget, self._model, index)
                return True
            name = name or _user_property(type(widget))
            if not name:
                return False
            interpret = getattr(widget, "interpretText", None)
            if interpret is not None:
                interpret()
            value = _read_property(widget, name)
            return value == index.data(Qt.EditRole) or _virtual(self._model, "setData")(index, value, Qt.EditRole)
        finally:
            self._submitting = prior

    def _submit_fields(self):
        return all(self._commit(widget) for widget in list(self._mappings))

    def submit(self):
        """Write the current record and submit the model if it supports submission."""
        if self._model is None or not self._submit_fields():
            return False
        submit = getattr(self._model, "submit", None)
        return submit() if submit is not None else True

    def revert(self):
        """Reload the mapped widgets from the current record."""
        for widget in list(self._mappings):
            self._populate(widget)

    def _structure_changed(self, *_):
        type(self).revert(self)
        self._announce_index()

    def _data_changed(self, first, last, roles=None):
        if self._submitting or first.parent() != type(self).rootIndex(self):
            return
        if roles and Qt.EditRole not in roles and Qt.DisplayRole not in roles:
            return
        for widget, (section, _) in list(self._mappings.items()):
            index = self._index(type(self).currentIndex(self), section)
            if (index.isValid() and first.row() <= index.row() <= last.row()
                    and first.column() <= index.column() <= last.column()):
                self._populate(widget)

    def eventFilter(self, receiver, event):
        """Commit auto-submit edits when a mapped editor loses focus."""
        widget = self._edit_receivers.get(receiver)
        if (widget in self._mappings and self._policy == self.AutoSubmit and self._current.isValid()
                and (self._delegate is self._default_delegate or self._mappings[widget][1])):
            if event.type() == QEvent.FocusOut and event.reason() != Qt.PopupFocusReason:
                self._commit(widget)
            elif event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Return, Qt.Key_Enter):
                weak = ref(widget)
                QTimer.singleShot(0, lambda: self._commit_pending(weak))
        return False

    def _commit_pending(self, weak):
        widget = weak()
        if widget in self._mappings and not self._deleted:
            self._commit(widget)
