"""Transpose a model or concatenate the rows of several flat models."""

from functools import partial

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
            return self._source.headerData(section, _opposite(orientation), role)
        return None

    def setHeaderData(self, section, orientation, value, role=Qt.EditRole):
        """Write the header to the opposite source orientation."""
        return self._header_section(section, orientation) >= 0 and self._source.setHeaderData(
            section, _opposite(orientation), value, role)

    def _source_header_changed(self, orientation, first, last):
        self.headerDataChanged.emit(_opposite(orientation), first, last)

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
        count, old_width = sourceModel.rowCount(), self.columnCount()
        new_width = min(old_width, sourceModel.columnCount()) if self._sources else sourceModel.columnCount()
        done = self._source_membership_change(self.rowCount(), count, old_width, new_width, inserting=True)
        self._sources[sourceModel] = []
        self._connect_model(sourceModel)
        done()

    def removeSourceModel(self, sourceModel):
        """Remove the source table and disconnect its model notifications."""
        if sourceModel not in self._sources:
            return
        count, old_width = sourceModel.rowCount(), self.columnCount()
        new_width = min((model.columnCount() for model in self._sources if model is not sourceModel), default=0)
        done = self._source_membership_change(self._offset(sourceModel), count, old_width, new_width, inserting=False)
        for signal, connection in self._sources.pop(sourceModel):
            if connection._active:
                signal.disconnect(connection)
        self._source_changes.pop(sourceModel, None)
        self._layouts.pop(sourceModel, None)
        done()
        if self.columnCount():
            self.headerDataChanged.emit(Qt.Horizontal, 0, self.columnCount() - 1)

    def _source_membership_change(self, offset, count, old_width, width, *, inserting):
        if count and width != old_width:
            self.beginResetModel()
            return self.endResetModel
        if count:
            begin = self.beginInsertRows if inserting else self.beginRemoveRows
            begin(_ROOT, offset, offset + count - 1)
            return self.endInsertRows if inserting else self.endRemoveRows
        return self._resize_width(old_width, width)

    def _resize_width(self, old, new):
        if new > old:
            self.beginInsertColumns(_ROOT, old, new - 1)
            return self.endInsertColumns
        if new < old:
            self.beginRemoveColumns(_ROOT, new, old - 1)
            return self.endRemoveColumns
        return lambda: None

    def _offset(self, model):
        offset = 0
        for source in self._sources:
            if source is model:
                return offset
            offset += source.rowCount()
        return offset

    def _locate(self, row):
        if row >= 0:
            for model in self._sources:
                count = model.rowCount()
                if row < count:
                    return model, row
                row -= count
        return None, -1

    def rowCount(self, parent=_ROOT):
        """Return the total number of rows across all sources."""
        return 0 if parent.isValid() else sum(model.rowCount() for model in self._sources)

    def columnCount(self, parent=_ROOT):
        """Return the smallest column count across source tables."""
        return 0 if parent.isValid() else min((source.columnCount() for source in self._sources), default=0)

    def index(self, row, column, parent=_ROOT):
        """Return a cell in the flat concatenated table."""
        if not parent.isValid() and 0 <= column < self.columnCount():
            model, _ = self._locate(row)
            if model is not None:
                return self.createIndex(row, column)
        return QModelIndex()

    def mapToSource(self, proxyIndex):
        """Return the index in the source associated with this proxy cell."""
        if proxyIndex.isValid() and proxyIndex.model() is self and proxyIndex.column() < self.columnCount():
            model, row = self._locate(proxyIndex.row())
            if model is not None:
                return model.index(row, proxyIndex.column())
        return QModelIndex()

    def mapFromSource(self, sourceIndex):
        """Return the combined index of a visible top-level source cell."""
        if (sourceIndex.isValid() and sourceIndex.model() in self._sources and not sourceIndex.parent().isValid()
                and sourceIndex.column() < self.columnCount()):
            row = self._offset(sourceIndex.model()) + sourceIndex.row()
            return self.createIndex(row, sourceIndex.column())
        return QModelIndex()

    def data(self, index, role=Qt.DisplayRole):
        """Read the role from the corresponding source cell."""
        return self.mapToSource(index).data(role)

    def setData(self, index, value, role=Qt.EditRole):
        """Write the role in the corresponding source cell."""
        source = self.mapToSource(index)
        return source.isValid() and source.model().setData(source, value, role)

    def itemData(self, index):
        """Return the role map of the source cell."""
        source = self.mapToSource(index)
        return source.model().itemData(source) if source.isValid() else {}

    def setItemData(self, index, roles):
        """Write the role map to the source cell."""
        source = self.mapToSource(index)
        return source.isValid() and source.model().setItemData(source, roles)

    def flags(self, index):
        """Return source-cell flags, or the first source's root flags."""
        source = self.mapToSource(index)
        if source.isValid():
            return source.flags()
        model = next(iter(self._sources), None)
        return model.flags(_ROOT) if model is not None and not index.isValid() else Qt.NoItemFlags

    def span(self, index):
        """Return the size of the corresponding source cell's span."""
        source = self.mapToSource(index)
        return source.model().span(source) if source.isValid() else super().span(index)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """Read horizontal headers from the first source and vertical ones by row."""
        if orientation == Qt.Horizontal:
            model = next(iter(self._sources), None) if 0 <= section < self.columnCount() else None
        else:
            model, section = self._locate(section)
        return model.headerData(section, orientation, role) if model is not None else None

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
            index = self.mapToSource(parent)
            return index.model(), row, index
        model, local = self._locate(row)
        if model is None and self._sources and row in (-1, self.rowCount()):
            model = next(reversed(self._sources))
            local = model.rowCount() if row >= 0 else -1
        return model, local, _ROOT

    def _connect_model(self, model):
        def connect(name, slot):
            signal = getattr(model, name)
            self._sources[model].append((signal, signal.connect(slot)))

        connect("destroyed", self.removeSourceModel)
        connect("modelAboutToBeReset", self.beginResetModel)
        connect("modelReset", self.endResetModel)
        connect("dataChanged", self._data_changed)
        connect("headerDataChanged", partial(self._header_changed, model))
        connect("layoutAboutToBeChanged", partial(self._layout_start, model))
        connect("layoutChanged", partial(self._layout_end, model))
        for axis in ("rows", "columns"):
            for change in ("Inserted", "Removed", "Moved"):
                connect(axis + "AboutToBe" + change, partial(self._structure_start, model, axis, change))
                connect(axis + change, partial(self._structure_end, model))

    def _data_changed(self, first, last, roles):
        if self.columnCount() and first.column() < self.columnCount() and not last.parent().isValid():
            if last.column() >= self.columnCount():
                last = last.sibling(last.row(), self.columnCount() - 1)
            left, right = self.mapFromSource(first), self.mapFromSource(last)
            if left.isValid() and right.isValid():
                self.dataChanged.emit(left, right, roles)

    def _header_changed(self, model, orientation, first, last):
        if orientation == Qt.Horizontal:
            if model is not next(iter(self._sources)) or first >= self.columnCount():
                return
            last = min(last, self.columnCount() - 1)
        else:
            offset = self._offset(model)
            first, last = first + offset, last + offset
        self.headerDataChanged.emit(orientation, first, last)

    def _layout_start(self, model, parents=None, hint=QAbstractTableModel.NoLayoutChangeHint):
        if parents and all(parent.isValid() for parent in parents):
            return
        self.layoutAboutToBeChanged.emit([], hint)
        self._layouts[model] = self._snapshot()

    def _layout_end(self, model, parents=None, hint=QAbstractTableModel.NoLayoutChangeHint):
        if model in self._layouts:
            self._remap(self._layouts.pop(model))
            self.layoutChanged.emit([], hint)

    def _snapshot(self):
        return [(index, QPersistentModelIndex(self.mapToSource(index)))
                for index in self.persistentIndexList()]

    def _remap(self, snapshot):
        self.changePersistentIndexList([index for index, _ in snapshot],
                                       [self.mapFromSource(index) for _, index in snapshot])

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
            self.beginMoveRows(_ROOT, first + offset, last + offset, _ROOT, destination[1] + offset)
            return self.endMoveRows
        if destination and not destination[0].isValid():
            first, last, parent = destination[1], destination[1] + last - first, _ROOT
            change = "Inserted"
        if parent.isValid():
            return None
        if change == "Inserted":
            self.beginInsertRows(_ROOT, first + offset, last + offset)
            return self.endInsertRows
        self.beginRemoveRows(_ROOT, first + offset, last + offset)
        return self.endRemoveRows

    def _column_change(self, model, change, parent, first, last, destination):
        width = self.columnCount()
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
        new_width = min(source.columnCount() + (delta if source is model else 0) for source in self._sources)
        end = self._resize_width(width, new_width)

        def finish():
            end()
            if first < new_width:
                offset, rows = self._offset(model), model.rowCount()
                self._header_changed(model, Qt.Horizontal, first, new_width - 1)
                if rows:
                    self.dataChanged.emit(self.index(offset, first), self.index(offset + rows - 1, new_width - 1), [])

        return finish
