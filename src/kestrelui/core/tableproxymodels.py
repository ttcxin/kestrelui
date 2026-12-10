"""Transpose a model or concatenate the rows of several flat models."""

from functools import partial

from kestrelui.core._dispatch import _class_method, _signal, _virtual

from .abstractitemmodel import QAbstractTableModel, QModelIndex, QPersistentModelIndex, _ROOT
from .geometry import QSize
from .identityproxymodel import _CoordinateProxyModel, _ProxyModel
from .qt import Qt


def _opposite(orientation):
    return Qt.Vertical if orientation == Qt.Horizontal else Qt.Horizontal


class QTransposeProxyModel(_CoordinateProxyModel):
    """Exchange the row and column axes of a source model, including subtrees."""

    @staticmethod
    def _proxy_axis(axis):
        return "Rows" if axis == "Columns" else "Columns"

    @staticmethod
    def _coordinates(row, column):
        return column, row

    def rowCount(self, parent=_ROOT):
        """Return the count of source columns."""
        return super().columnCount(parent)

    def columnCount(self, parent=_ROOT):
        """Return the count of source rows."""
        return super().rowCount(parent)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """Read the header from the opposite source orientation."""
        if self._header_section(section, orientation) >= 0:
            return _virtual(self._source, "headerData")(section, _opposite(orientation), role)
        return None

    def setHeaderData(self, section, orientation, value, role=Qt.EditRole):
        """Write the header to the opposite source orientation."""
        return self._header_section(section, orientation) >= 0 and _virtual(self._source, "setHeaderData")(
            section, _opposite(orientation), value, role)

    def _source_header_changed(self, orientation, first, last):
        _signal(self, "headerDataChanged").emit(_opposite(orientation), first, last)

    @staticmethod
    def _transpose_hint(hint):
        return {QTransposeProxyModel.VerticalSortHint: QTransposeProxyModel.HorizontalSortHint,
                QTransposeProxyModel.HorizontalSortHint: QTransposeProxyModel.VerticalSortHint}.get(hint, hint)

    def _layout_start(self, parents=None, hint=_CoordinateProxyModel.NoLayoutChangeHint):
        super()._layout_start(parents, self._transpose_hint(hint))

    def _layout_end(self, parents=None, hint=_CoordinateProxyModel.NoLayoutChangeHint):
        super()._layout_end(parents, self._transpose_hint(hint))

    def span(self, index):
        """Exchange the width and height of the source cell's span."""
        source = super().span(index)
        return QSize(source.height(), source.width())

    def insertRows(self, row, count, parent=_ROOT):
        """Insert columns into the source."""
        return super().insertColumns(row, count, parent)

    def insertColumns(self, column, count, parent=_ROOT):
        """Insert rows into the source."""
        return super().insertRows(column, count, parent)

    def removeRows(self, row, count, parent=_ROOT):
        """Remove columns from the source."""
        return super().removeColumns(row, count, parent)

    def removeColumns(self, column, count, parent=_ROOT):
        """Remove rows from the source."""
        return super().removeRows(column, count, parent)

    def moveRows(self, sourceParent, sourceRow, count, destinationParent, destinationChild):
        """Move columns in the source."""
        return super().moveColumns(sourceParent, sourceRow, count, destinationParent, destinationChild)

    def moveColumns(self, sourceParent, sourceColumn, count, destinationParent, destinationChild):
        """Move rows in the source."""
        return super().moveRows(sourceParent, sourceColumn, count, destinationParent, destinationChild)


class QConcatenateTablesProxyModel(QAbstractTableModel):
    """Present several flat models end to end at their shared column width."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sources = {}
        self._source_changes = {}
        self._layouts = {}

    def sourceModels(self):
        """Return the sources in display order."""
        return list(self._sources)

    def addSourceModel(self, sourceModel):
        """Append a source table without taking QObject ownership."""
        pending = [sourceModel]
        seen = set()
        while pending:
            model = pending.pop()
            if model is self:
                raise ValueError("a proxy model cannot be its own source")
            if model in seen:
                continue
            seen.add(model)
            if isinstance(model, _ProxyModel):
                pending.append(model.sourceModel())
            elif isinstance(model, QConcatenateTablesProxyModel):
                pending.extend(model.sourceModels())
        if sourceModel is None or sourceModel in self._sources:
            return
        count, old_width = sourceModel.rowCount(), _virtual(self, "columnCount")()
        new_width = min(old_width, sourceModel.columnCount()) if self._sources else sourceModel.columnCount()
        done = self._source_membership_change(_virtual(self, "rowCount")(), count, old_width, new_width, inserting=True)
        self._sources[sourceModel] = []
        self._connect_model(sourceModel)
        done()

    def removeSourceModel(self, sourceModel):
        """Remove the source table and disconnect its model notifications."""
        if sourceModel not in self._sources:
            return
        count, old_width = sourceModel.rowCount(), _virtual(self, "columnCount")()
        new_width = min((_virtual(model, "columnCount")() for model in self._sources if model is not sourceModel), default=0)
        done = self._source_membership_change(self._offset(sourceModel), count, old_width, new_width, inserting=False)
        for signal, connection in self._sources.pop(sourceModel):
            if connection._active:
                signal.disconnect(connection)
        self._source_changes.pop(sourceModel, None)
        self._layouts.pop(sourceModel, None)
        done()
        if _virtual(self, "columnCount")():
            _signal(self, "headerDataChanged").emit(Qt.Horizontal, 0, _virtual(self, "columnCount")() - 1)

    def _source_membership_change(self, offset, count, old_width, width, *, inserting):
        if count and width != old_width:
            type(self).beginResetModel(self)
            return _class_method(self, 'endResetModel')
        if count:
            begin = _class_method(self, 'beginInsertRows') if inserting else _class_method(self, 'beginRemoveRows')
            begin(_ROOT, offset, offset + count - 1)
            return _class_method(self, 'endInsertRows') if inserting else _class_method(self, 'endRemoveRows')
        return self._resize_width(old_width, width)

    def _resize_width(self, old, new):
        if new > old:
            type(self).beginInsertColumns(self, _ROOT, old, new - 1)
            return _class_method(self, 'endInsertColumns')
        if new < old:
            type(self).beginRemoveColumns(self, _ROOT, new, old - 1)
            return _class_method(self, 'endRemoveColumns')
        return lambda: None

    def _offset(self, model):
        offset = 0
        for source in self._sources:
            if source is model:
                return offset
            offset += _virtual(source, "rowCount")()
        return offset

    def _locate(self, row):
        if row >= 0:
            for model in self._sources:
                count = _virtual(model, "rowCount")()
                if row < count:
                    return model, row
                row -= count
        return None, -1

    def rowCount(self, parent=_ROOT):
        """Return the total number of rows across all sources."""
        return 0 if parent.isValid() else sum(_virtual(model, "rowCount")() for model in self._sources)

    def columnCount(self, parent=_ROOT):
        """Return the smallest column count across source tables."""
        return 0 if parent.isValid() else min((_virtual(source, "columnCount")() for source in self._sources), default=0)

    def index(self, row, column, parent=_ROOT):
        """Return a cell in the flat concatenated table."""
        if not parent.isValid() and 0 <= column < _virtual(self, "columnCount")():
            model, _ = self._locate(row)
            if model is not None:
                return type(self).createIndex(self, row, column)
        return QModelIndex()

    def mapToSource(self, proxyIndex):
        """Return the index in the source associated with this proxy cell."""
        if proxyIndex.isValid() and proxyIndex.model() is self and proxyIndex.column() < _virtual(self, "columnCount")():
            model, row = self._locate(proxyIndex.row())
            if model is not None:
                return _virtual(model, "index")(row, proxyIndex.column())
        return QModelIndex()

    def mapFromSource(self, sourceIndex):
        """Return the combined index of a visible top-level source cell."""
        if (sourceIndex.isValid() and sourceIndex.model() in self._sources and not sourceIndex.parent().isValid()
                and sourceIndex.column() < _virtual(self, "columnCount")()):
            row = self._offset(sourceIndex.model()) + sourceIndex.row()
            return type(self).createIndex(self, row, sourceIndex.column())
        return QModelIndex()

    def data(self, index, role=Qt.DisplayRole):
        """Read the role from the corresponding source cell."""
        return type(self).mapToSource(self, index).data(role)

    def setData(self, index, value, role=Qt.EditRole):
        """Write the role in the corresponding source cell."""
        source = type(self).mapToSource(self, index)
        return source.isValid() and _virtual(source.model(), "setData")(source, value, role)

    def itemData(self, index):
        """Return the role map of the source cell."""
        source = type(self).mapToSource(self, index)
        return _virtual(source.model(), "itemData")(source) if source.isValid() else {}

    def setItemData(self, index, roles):
        """Write the role map to the source cell."""
        source = type(self).mapToSource(self, index)
        return source.isValid() and _virtual(source.model(), "setItemData")(source, roles)

    def flags(self, index):
        """Return source-cell flags, or the first source's root flags."""
        source = type(self).mapToSource(self, index)
        if source.isValid():
            return source.flags()
        model = next(iter(self._sources), None)
        return _virtual(model, "flags")(_ROOT) if model is not None and not index.isValid() else Qt.NoItemFlags

    def span(self, index):
        """Return the size of the corresponding source cell's span."""
        source = type(self).mapToSource(self, index)
        return _virtual(source.model(), "span")(source) if source.isValid() else super().span(index)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """Read horizontal headers from the first source and vertical ones by row."""
        if orientation == Qt.Horizontal:
            model = next(iter(self._sources), None) if 0 <= section < _virtual(self, "columnCount")() else None
        else:
            model, section = self._locate(section)
        return _virtual(model, "headerData")(section, orientation, role) if model is not None else None

    def canDropMimeData(self, data, action, row, column, parent):
        """Check the proposed drop with the source at the destination."""
        source, row, parent = self._drop_destination(row, parent)
        return source is not None and source.canDropMimeData(data, action, row, column, parent)

    def dropMimeData(self, data, action, row, column, parent):
        """Forward the drop to the source at the destination."""
        source, row, parent = self._drop_destination(row, parent)
        return source is not None and source.dropMimeData(data, action, row, column, parent)

    def _drop_destination(self, row, parent):
        if parent.isValid():
            index = type(self).mapToSource(self, parent)
            return index.model(), row, index
        model, local = self._locate(row)
        if model is None and self._sources and row in (-1, _virtual(self, "rowCount")()):
            model = next(reversed(self._sources))
            local = _virtual(model, "rowCount")() if row >= 0 else -1
        return model, local, _ROOT

    def _connect_model(self, model):
        def connect(name, slot):
            signal = _signal(model, name)
            self._sources[model].append((signal, signal.connect(slot)))

        connect("destroyed", _class_method(self, "removeSourceModel"))
        connect("modelAboutToBeReset", _class_method(self, "beginResetModel"))
        connect("modelReset", _class_method(self, "endResetModel"))
        connect("dataChanged", self._data_changed)
        connect("headerDataChanged", partial(self._header_changed, model))
        connect("layoutAboutToBeChanged", partial(self._layout_start, model))
        connect("layoutChanged", partial(self._layout_end, model))
        for axis in ("rows", "columns"):
            for change in ("Inserted", "Removed", "Moved"):
                connect(axis + "AboutToBe" + change, partial(self._structure_start, model, axis, change))
                connect(axis + change, partial(self._structure_end, model))

    def _data_changed(self, first, last, roles):
        if _virtual(self, "columnCount")() and first.column() < _virtual(self, "columnCount")() and not last.parent().isValid():
            if last.column() >= _virtual(self, "columnCount")():
                last = last.sibling(last.row(), _virtual(self, "columnCount")() - 1)
            left, right = type(self).mapFromSource(self, first), type(self).mapFromSource(self, last)
            if left.isValid() and right.isValid():
                _signal(self, "dataChanged").emit(left, right, roles)

    def _header_changed(self, model, orientation, first, last):
        if orientation == Qt.Horizontal:
            if model is not next(iter(self._sources)) or first >= _virtual(self, "columnCount")():
                return
            last = min(last, _virtual(self, "columnCount")() - 1)
        else:
            offset = self._offset(model)
            first, last = first + offset, last + offset
        _signal(self, "headerDataChanged").emit(orientation, first, last)

    def _layout_start(self, model, parents=None, hint=QAbstractTableModel.NoLayoutChangeHint):
        if parents and all(parent.isValid() for parent in parents):
            return
        _signal(self, "layoutAboutToBeChanged").emit([], hint)
        self._layouts[model] = self._snapshot()

    def _layout_end(self, model, parents=None, hint=QAbstractTableModel.NoLayoutChangeHint):
        if model in self._layouts:
            self._remap(self._layouts.pop(model))
            _signal(self, "layoutChanged").emit([], hint)

    def _snapshot(self):
        return [(index, QPersistentModelIndex(type(self).mapToSource(self, index)))
                for index in type(self).persistentIndexList(self)]

    def _remap(self, snapshot):
        type(self).changePersistentIndexList(self, [index for index, _ in snapshot],
                                       [type(self).mapFromSource(self, index) for _, index in snapshot])

    def _structure_start(self, model, axis, change, parent, first, last, *destination):
        if axis == "rows":
            end = self._row_change(model, change, parent, first, last, destination)
        else:
            end = self._column_change(model, change, parent, first, last, destination)
        self._source_changes.setdefault(model, []).append(end)

    def _structure_end(self, model, *args):
        stack = self._source_changes.get(model)
        if stack:
            finish = stack.pop()
            if finish is not None:
                finish()

    def _row_change(self, model, change, parent, first, last, destination):
        offset = self._offset(model)
        if destination and not parent.isValid() and not destination[0].isValid():
            type(self).beginMoveRows(self, _ROOT, first + offset, last + offset, _ROOT, destination[1] + offset)
            return _class_method(self, 'endMoveRows')
        if destination and not destination[0].isValid():
            first, last, parent = destination[1], destination[1] + last - first, _ROOT
            change = "Inserted"
        if parent.isValid():
            return None
        if change == "Inserted":
            type(self).beginInsertRows(self, _ROOT, first + offset, last + offset)
            return _class_method(self, 'endInsertRows')
        type(self).beginRemoveRows(self, _ROOT, first + offset, last + offset)
        return _class_method(self, 'endRemoveRows')

    def _column_change(self, model, change, parent, first, last, destination):
        width = _virtual(self, "columnCount")()
        count = last - first + 1
        if destination and parent.isValid() and not destination[0].isValid():
            parent, first, change = _ROOT, destination[1], "Inserted"
        elif destination and not parent.isValid() and destination[0].isValid():
            change = "Removed"
        if parent.isValid():
            return None
        if destination and change == "Moved":
            first = min(first, destination[1])
        delta = {"Inserted": count, "Removed": -count, "Moved": 0}[change]
        new_width = min(_virtual(source, "columnCount")() + (delta if source is model else 0) for source in self._sources)
        end = self._resize_width(width, new_width)

        def finish():
            end()
            if first < new_width:
                offset, rows = self._offset(model), _virtual(model, "rowCount")()
                self._header_changed(model, Qt.Horizontal, first, new_width - 1)
                if rows:
                    _signal(self, "dataChanged").emit(_virtual(self, "index")(offset, first), _virtual(self, "index")(offset + rows - 1, new_width - 1), [])

        return finish
