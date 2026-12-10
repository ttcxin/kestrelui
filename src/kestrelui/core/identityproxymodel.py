"""Source-model forwarding and a coordinate-preserving proxy."""

from functools import partial

from kestrelui.core._dispatch import _class_method, _signal, _virtual

from .variant import _unwrap_variant
from .abstractitemmodel import QAbstractItemModel, QModelIndex, QPersistentModelIndex, _ROOT
from .qt import Qt
from .signals import Signal


class _ProxyModel(QAbstractItemModel):
    sourceModelChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source = None
        self._source_links = []

    def sourceModel(self):
        """Return the model providing the data."""
        return self._source

    def setSourceModel(self, sourceModel):
        """Replace the source model and start listening to it."""
        if sourceModel is self._source:
            return
        probe = sourceModel
        while isinstance(probe, _ProxyModel):
            if probe is self:
                raise ValueError("a proxy model cannot be its own source")
            probe = probe.sourceModel()
        type(self).beginResetModel(self)
        for signal, connection in self._source_links:
            signal.disconnect(connection)
        self._source_links.clear()
        self._source = sourceModel
        self._reset_mapping()
        if sourceModel is not None:
            self._connect("modelAboutToBeReset", _class_method(self, "beginResetModel"))
            self._connect("modelReset", self._source_reset)
            self._connect("destroyed", self._source_destroyed)
            self._connect("dataChanged", self._source_data_changed)
            self._connect("headerDataChanged", self._source_header_changed)
            self._connect_source()
        type(self).endResetModel(self)
        _signal(self, "sourceModelChanged").emit()

    def submit(self):
        """Submit pending edits on the source model."""
        source = self._source
        return source is None or type(source).submit(source)

    def revert(self):
        """Revert pending edits on the source model."""
        source = self._source
        if source is not None:
            type(source).revert(source)

    def _source_destroyed(self, *args):
        type(self).setSourceModel(self, None)

    def _connect(self, name, slot):
        signal = _signal(self._source, name)
        self._source_links.append((signal, signal.connect(slot)))

    def _reset_mapping(self):
        pass

    def _source_reset(self):
        self._reset_mapping()
        type(self).endResetModel(self)

    def parent(self, index=None):
        """Return the proxy parent corresponding to the source parent."""
        if index is None:
            return super().parent()
        return self.mapFromSource(self.mapToSource(index).parent())

    def data(self, index, role=Qt.DisplayRole):
        """Read a role from the corresponding source cell."""
        return self.mapToSource(index).data(role)

    def setData(self, index, value, role=Qt.EditRole):
        """Write a role to the corresponding source cell."""
        source = self.mapToSource(index)
        return source.isValid() and _virtual(self._source, "setData")(source, _unwrap_variant(value), role)

    def itemData(self, index):
        """Return the source cell's role data."""
        source = self.mapToSource(index)
        return _virtual(self._source, "itemData")(source) if source.isValid() else {}

    def setItemData(self, index, roles):
        """Write a group of roles to the corresponding source cell."""
        source = self.mapToSource(index)
        return source.isValid() and _virtual(self._source, "setItemData")(source, roles)

    def flags(self, index):
        """Return the corresponding source flags."""
        if self._source is None:
            return Qt.NoItemFlags
        return _virtual(self._source, "flags")(self.mapToSource(index))

    def roleNames(self):
        """Return the source model's role names."""
        return _virtual(self._source, "roleNames")() if self._source is not None else super().roleNames()

    def mimeTypes(self):
        """Return formats supported by the source model."""
        return _virtual(self._source, "mimeTypes")() if self._source is not None else super().mimeTypes()

    def supportedDropActions(self):
        """Return actions supported by the source model."""
        return _virtual(self._source, "supportedDropActions")() if self._source is not None else super().supportedDropActions()

    def buddy(self, index):
        """Return the source editor buddy in proxy coordinates."""
        source = self.mapToSource(index)
        return self.mapFromSource(_virtual(self._source, "buddy")(source)) if source.isValid() else _ROOT

    def span(self, index):
        """Return the span advertised by the source cell."""
        source = self.mapToSource(index)
        return _virtual(self._source, "span")(source) if source.isValid() else super().span(index)

    def canFetchMore(self, parent):
        """Return whether the source has more rows for a parent."""
        return self._source is not None and _virtual(self._source, "canFetchMore")(self.mapToSource(parent))

    def fetchMore(self, parent):
        """Fetch rows from the corresponding source parent."""
        if self._source is not None:
            _virtual(self._source, "fetchMore")(self.mapToSource(parent))

    def mapSelectionToSource(self, selection):
        """Map selected proxy cells into source coordinates."""
        return self._map_selection(selection, self.mapToSource)

    def mapSelectionFromSource(self, selection):
        """Map visible source cells into proxy coordinates."""
        return self._map_selection(selection, self.mapFromSource)

    @staticmethod
    def _map_selection(selection, mapper):
        from .itemselectionmodel import _selection_from_indexes

        return _selection_from_indexes(map(mapper, selection.indexes()))

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """Read a role from the corresponding source section."""
        mapped = self._header_section(section, orientation)
        if mapped >= 0:
            return _virtual(self._source, "headerData")(mapped, orientation, role)
        return None

    def setHeaderData(self, section, orientation, value, role=Qt.EditRole):
        """Set a role in the corresponding source section."""
        mapped = self._header_section(section, orientation)
        return mapped >= 0 and _virtual(self._source, "setHeaderData")(mapped, orientation, value, role)

    def _header_section(self, section, orientation):
        count = _virtual(self, "columnCount")() if orientation == Qt.Horizontal else _virtual(self, "rowCount")()
        return section if self._source is not None and 0 <= section < count else -1

    def _source_header_changed(self, orientation, first, last):
        _signal(self, "headerDataChanged").emit(orientation, first, last)

    def _source_data_changed(self, first, last, roles=None):
        top, bottom = self.mapFromSource(first), self.mapFromSource(last)
        if top.isValid() and bottom.isValid():
            _signal(self, "dataChanged").emit(top, bottom, roles or [])

    def _source_range(self, position, count, parent, columns):
        source_parent = self.mapToSource(parent)
        if self._source is None or (parent.isValid() and not source_parent.isValid()):
            return -1, source_parent
        return position, source_parent

    def insertRows(self, row, count, parent=_ROOT):
        """Insert rows into the corresponding source grid."""
        row, parent = self._source_range(row, 0, parent, False)
        return row >= 0 and _virtual(self._source, "insertRows")(row, count, parent)

    def removeRows(self, row, count, parent=_ROOT):
        """Remove rows from the corresponding source grid."""
        row, parent = self._source_range(row, count, parent, False)
        return row >= 0 and _virtual(self._source, "removeRows")(row, count, parent)

    def insertColumns(self, column, count, parent=_ROOT):
        """Insert columns into the corresponding source grid."""
        column, parent = self._source_range(column, 0, parent, True)
        return column >= 0 and _virtual(self._source, "insertColumns")(column, count, parent)

    def removeColumns(self, column, count, parent=_ROOT):
        """Remove columns from the corresponding source grid."""
        column, parent = self._source_range(column, count, parent, True)
        return column >= 0 and _virtual(self._source, "removeColumns")(column, count, parent)

    def moveRows(self, sourceParent, sourceRow, count, destinationParent, destinationChild):
        """Move consecutive proxy rows within the source model."""
        row, parent = self._source_range(sourceRow, count, sourceParent, False)
        child, dest = self._source_range(destinationChild, 0, destinationParent, False)
        return row >= 0 and child >= 0 and _virtual(self._source, "moveRows")(parent, row, count, dest, child)

    def moveColumns(self, sourceParent, sourceColumn, count, destinationParent, destinationChild):
        """Move consecutive proxy columns within the source model."""
        column, parent = self._source_range(sourceColumn, count, sourceParent, True)
        child, dest = self._source_range(destinationChild, 0, destinationParent, True)
        return column >= 0 and child >= 0 and _virtual(self._source, "moveColumns")(parent, column, count, dest, child)


class _CoordinateProxyModel(_ProxyModel):

    def _connect_source(self):
        for axis in ("Rows", "Columns"):
            proxy_axis = self._proxy_axis(axis)
            for action, suffix in (("Insert", "Inserted"), ("Remove", "Removed"), ("Move", "Moved")):
                begin = getattr(self, f"begin{action}{proxy_axis}")
                end = getattr(self, f"end{action}{proxy_axis}")
                self._connect(axis.lower() + "AboutToBe" + suffix, partial(self._map_signal_parents, begin))
                self._connect(axis.lower() + suffix, end)
        self._connect("layoutAboutToBeChanged", self._layout_start)
        self._connect("layoutChanged", self._layout_end)

    @staticmethod
    def _proxy_axis(axis):
        return axis

    def _map_signal_parents(self, begin, *args):
        begin(*(type(self).mapFromSource(self, value) if isinstance(value, QModelIndex) else value for value in args))

    def _layout_start(self, parents=None, hint=QAbstractItemModel.NoLayoutChangeHint):
        _signal(self, "layoutAboutToBeChanged").emit([type(self).mapFromSource(self, p) for p in parents or []], hint)
        self._layout_indexes = [(i, QPersistentModelIndex(type(self).mapToSource(self, i))) for i in type(self).persistentIndexList(self)]

    def _layout_end(self, parents=None, hint=QAbstractItemModel.NoLayoutChangeHint):
        old = [i for i, p in self._layout_indexes]
        new = [type(self).mapFromSource(self, p) for i, p in self._layout_indexes]
        self._layout_indexes.clear()
        type(self).changePersistentIndexList(self, old, new)
        _signal(self, "layoutChanged").emit([type(self).mapFromSource(self, p) for p in parents or []], hint)

    def mapToSource(self, proxyIndex):
        """Translate a proxy index to the source model."""
        if proxyIndex.isValid() and proxyIndex.model() is self and self._source is not None:
            index = QModelIndex(proxyIndex)
            row, column = self._coordinates(index.row(), index.column())
            return type(self._source).createIndex(self._source, row, column, index._token)
        return QModelIndex()

    def mapFromSource(self, sourceIndex):
        """Translate a source index to the proxy model."""
        if sourceIndex.isValid() and sourceIndex.model() is self._source:
            index = QModelIndex(sourceIndex)
            row, column = self._coordinates(index.row(), index.column())
            return type(self).createIndex(self, row, column, index._token)
        return QModelIndex()

    def index(self, row, column, parent=_ROOT):
        """Return the index matching the source cell at these coordinates."""
        if self._source is not None and (not parent.isValid() or parent.model() is self):
            row, column = self._coordinates(row, column)
            return type(self).mapFromSource(self, _virtual(self._source, "index")(row, column, type(self).mapToSource(self, parent)))
        return QModelIndex()

    def rowCount(self, parent=_ROOT):
        """Return the row count of the corresponding source parent."""
        if self._source is not None and (not parent.isValid() or parent.model() is self):
            return _virtual(self._source, "rowCount")(type(self).mapToSource(self, parent))
        return 0

    def columnCount(self, parent=_ROOT):
        """Return the column count of the corresponding source parent."""
        if self._source is not None and (not parent.isValid() or parent.model() is self):
            return _virtual(self._source, "columnCount")(type(self).mapToSource(self, parent))
        return 0

    @staticmethod
    def _coordinates(row, column):
        return row, column


class QIdentityProxyModel(_CoordinateProxyModel):
    """Forward source cells and signals without changing their coordinates."""

    def sort(self, column, order=Qt.AscendingOrder):
        """Ask the source model to sort itself."""
        if self._source is not None:
            _virtual(self._source, "sort")(column, order)
