"""A lazy hierarchical mapping that can filter and reorder source cells."""

import fnmatch
import re
from functools import cmp_to_key, partial

from kestrelui.core._dispatch import _class_method, _signal, _virtual

from ._model_values import sort_key
from .abstractitemmodel import QModelIndex, QPersistentModelIndex, _ROOT
from .identityproxymodel import _ProxyModel
from .qt import Qt
from .regexp import QRegExp
from .regularexpression import QRegularExpression


class _Row:
    __slots__ = ("source", "owner", "position", "children")

    def __init__(self, source, owner):
        self.source = QPersistentModelIndex(source)
        self.owner = owner
        self.position = -1
        self.children = None


class _Grid:
    __slots__ = ("parent", "rows", "columns", "lookup")

    def __init__(self, parent):
        self.parent = parent
        self.rows = []
        self.columns = []
        self.lookup = {}

    def number_rows(self):
        self.lookup = {}
        for position, row in enumerate(self.rows):
            row.owner, row.position = self, position
            if row.source.isValid():
                self.lookup[row.source.row()] = row


def _runs(positions):
    """Yield inclusive runs from ordered integer positions."""
    iterator = iter(positions)
    first = last = next(iterator, None)
    if first is None:
        return
    for position in iterator:
        if position != last + 1:
            yield first, last
            first = position
        last = position
    yield first, last


class QSortFilterProxyModel(_ProxyModel):
    """Present filtered and sorted mappings without changing the source data."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._root_grid = None
        self._filter_pattern = ""
        self._filter_options = 0
        self._legacy_filter = None
        self._compiled = re.compile("")
        self._filter_key = 0
        self._filter_role = Qt.DisplayRole
        self._sort_role = Qt.DisplayRole
        self._sort_case = Qt.CaseSensitive
        self._sort_column = -1
        self._sort_order = Qt.AscendingOrder
        self._dynamic = True
        self._recursive = False
        self._columns_layout = None
        self._column_change = None
        self._row_move = None

    def _reset_mapping(self):
        self._root_grid = None

    def _connect_source(self):
        self._connect("rowsAboutToBeInserted", self._source_rows_inserting)
        self._connect("rowsAboutToBeRemoved", self._source_rows_removing)
        for signal in ("rowsInserted", "rowsRemoved"):
            self._connect(signal, self._source_rows_changed)
        self._connect("rowsAboutToBeMoved", self._source_rows_moving)
        self._connect("rowsMoved", self._source_rows_moved)
        for suffix in ("Inserted", "Removed", "Moved"):
            self._connect("columnsAboutToBe" + suffix, partial(self._source_columns_begin, suffix))
            self._connect("columns" + suffix, self._source_columns_end)
        self._connect("layoutChanged", self._source_layout_end)

    def filterRegularExpression(self):
        """Return a copy of the current filter expression."""
        if self._legacy_filter is not None:
            compiled = self._compiled
            pattern = compiled.pattern if compiled is not None else "["
            if compiled is not None:
                # The legacy adapter encodes strict end anchors using Python's \Z.
                pattern = re.sub(r"\\([\\Z])", lambda token: (
                    r"\z" if token[1] == "Z" else token[0]
                ), pattern)
            options = self._filter_options
            if compiled is not None and compiled.flags & re.DOTALL:
                options |= int(QRegularExpression.DotMatchesEverythingOption)
            return QRegularExpression(pattern, options)
        return QRegularExpression(self._filter_pattern, self._filter_options)

    def setFilterRegularExpression(self, expression):
        """Set a regex pattern string or a QRegularExpression value."""
        if isinstance(expression, str):
            self._set_pattern(expression, self._filter_options & 1)
        else:
            self._set_pattern(expression.pattern(), int(expression.patternOptions()))

    def filterRegExp(self):
        """Return a copy of the legacy filter expression."""
        if self._legacy_filter is not None:
            return QRegExp(self._legacy_filter)
        return QRegExp(self._filter_pattern, type(self).filterCaseSensitivity(self))

    def setFilterRegExp(self, expression):
        """Filter on a QRegExp or a legacy pattern string."""
        regexp = (QRegExp(expression, type(self).filterCaseSensitivity(self))
                  if isinstance(expression, str) else QRegExp(expression))
        if self._legacy_filter == regexp:
            return
        self._legacy_filter = regexp
        self._filter_pattern = regexp.pattern()
        self._filter_options = int(regexp.caseSensitivity() == Qt.CaseInsensitive)
        self._compiled = regexp._compiled
        type(self).invalidateFilter(self)

    def setFilterFixedString(self, pattern):
        """Match a literal substring of the filter-role value."""
        self._set_pattern(re.escape(pattern), self._filter_options & 1)

    def setFilterWildcard(self, pattern):
        """Filter role values using shell wildcard syntax."""
        translated = fnmatch.translate(pattern)
        if translated.endswith(r"\Z"):
            translated = translated[:-2] + r"\z"
        self._set_pattern(translated, self._filter_options & 1)

    def _set_pattern(self, pattern, options):
        if self._legacy_filter is None and (pattern, options) == (self._filter_pattern, self._filter_options):
            return
        self._legacy_filter = None
        self._filter_pattern, self._filter_options = pattern, options
        self._compiled = QRegularExpression(pattern, options)._compiled
        type(self).invalidateFilter(self)

    def filterKeyColumn(self):
        """Return the tested column, or -1 to test all columns."""
        return self._filter_key

    def setFilterKeyColumn(self, column):
        """Choose the source column used for filtering."""
        if column != self._filter_key:
            self._filter_key = column
            type(self).invalidateFilter(self)

    def filterCaseSensitivity(self):
        """Return the regex filter's case sensitivity."""
        return Qt.CaseInsensitive if self._filter_options & 1 else Qt.CaseSensitive

    def setFilterCaseSensitivity(self, sensitivity):
        """Set whether the filter treats case as significant."""
        if self._legacy_filter is not None:
            regexp = type(self).filterRegExp(self)
            regexp.setCaseSensitivity(sensitivity)
            type(self).setFilterRegExp(self, regexp)
            return
        self._set_pattern(self._filter_pattern, (self._filter_options & ~1) | (sensitivity == Qt.CaseInsensitive))

    def filterRole(self):
        """Return the role used for filtering."""
        return self._filter_role

    def setFilterRole(self, role):
        """Choose the role used for filtering."""
        if self._filter_role != role:
            self._filter_role = role
            type(self).invalidateFilter(self)

    def sortRole(self):
        """Return the role used for sorting."""
        return self._sort_role

    def setSortRole(self, role):
        """Choose the role used for sorting."""
        if self._sort_role != role:
            self._sort_role = role
            type(self).invalidate(self)

    def sortCaseSensitivity(self):
        """Return whether sorting distinguishes case."""
        return self._sort_case

    def setSortCaseSensitivity(self, sensitivity):
        """Set whether sorting distinguishes case."""
        sensitivity = Qt.CaseSensitivity(sensitivity)
        if self._sort_case != sensitivity:
            self._sort_case = sensitivity
            type(self).invalidate(self)

    def dynamicSortFilter(self):
        """Return whether edits trigger updates to sorting and filtering."""
        return self._dynamic

    def setDynamicSortFilter(self, enabled):
        """Enable or disable recomputation on source cell edits."""
        enabled = bool(enabled)
        if enabled != self._dynamic:
            self._dynamic = enabled
            if enabled:
                type(self).invalidate(self)

    def isRecursiveFilteringEnabled(self):
        """Return whether matching descendants keep ancestors visible."""
        return self._recursive

    def recursiveFilteringEnabled(self):
        """Return whether matching descendants keep ancestors visible."""
        return self._recursive

    def setRecursiveFilteringEnabled(self, enabled):
        """Change whether matching descendants keep ancestors visible."""
        enabled = bool(enabled)
        if self._recursive != enabled:
            self._recursive = enabled
            type(self).invalidateFilter(self)

    def filterAcceptsRow(self, source_row, source_parent):
        """Return whether the filter expression matches this source row."""
        if not self._filter_pattern:
            return True
        if self._compiled is None:
            return False
        columns = (range(_virtual(self._source, "columnCount")(source_parent))
                   if self._filter_key == -1 else (self._filter_key,))
        for column in columns:
            cell = _virtual(self._source, "index")(source_row, column, source_parent)
            if not cell.isValid():
                continue
            value = cell.data(self._filter_role)
            if self._compiled.search("" if value is None else str(value)):
                return True
        return False

    def filterAcceptsColumn(self, source_column, source_parent):
        """Return whether a source column should be visible."""
        return True

    def lessThan(self, source_left, source_right):
        """Compare two source cells using the configured sort role."""
        insensitive = self._sort_case == Qt.CaseInsensitive
        return sort_key(source_left.data(self._sort_role), insensitive) < sort_key(
            source_right.data(self._sort_role), insensitive)

    def sortColumn(self):
        """Return the active proxy sort column."""
        return self._sort_column

    def sortOrder(self):
        """Return the direction of the active sort."""
        return self._sort_order

    def sort(self, column, order=Qt.AscendingOrder):
        """Reorder the proxy by a column, with -1 restoring source order."""
        self._sort_column, self._sort_order = column, Qt.SortOrder(order)
        type(self).invalidate(self)

    def _accepts(self, row, parent):
        if _virtual(self, "filterAcceptsRow")(row, parent):
            return True
        if not self._recursive:
            return False
        pending = [_virtual(self._source, "index")(row, 0, parent)]
        while pending:
            branch = pending.pop()
            if not branch.isValid():
                continue
            for child in range(_virtual(self._source, "rowCount")(branch)):
                if _virtual(self, "filterAcceptsRow")(child, branch):
                    return True
                pending.append(_virtual(self._source, "index")(child, 0, branch))
        return False

    def _wanted_columns(self, parent):
        return [column for column in range(_virtual(self._source, "columnCount")(parent))
                if _virtual(self, "filterAcceptsColumn")(column, parent)]

    def _wanted_rows(self, parent, columns):
        if _virtual(self._source, "columnCount")(parent) == 0:
            return []
        rows = [row for row in range(_virtual(self._source, "rowCount")(parent)) if self._accepts(row, parent)]
        if 0 <= self._sort_column < len(columns):
            sort_column = columns[self._sort_column]
            descending = self._sort_order == Qt.DescendingOrder
            indices = {row: _virtual(self._source, "index")(row, sort_column, parent) for row in rows}

            def compare(left, right):
                first, second = indices[left], indices[right]
                if descending:
                    first, second = second, first
                if _virtual(self, "lessThan")(first, second):
                    return -1
                return 1 if _virtual(self, "lessThan")(second, first) else 0

            if type(self).lessThan is QSortFilterProxyModel.lessThan:
                insensitive = self._sort_case == Qt.CaseInsensitive
                rows.sort(key=lambda row: sort_key(indices[row].data(self._sort_role), insensitive),
                          reverse=descending)
            else:
                rows.sort(key=cmp_to_key(compare))
        return rows

    def _grid_source(self, grid):
        return type(self).mapToSource(self, grid.parent)

    def _make_grid(self, parent):
        grid = _Grid(parent)
        source_parent = type(self).mapToSource(self, parent)
        grid.columns = self._wanted_columns(source_parent)
        wanted = self._wanted_rows(source_parent, grid.columns)
        grid.rows = [_Row(_virtual(self._source, "index")(row, 0, source_parent), grid) for row in wanted]
        grid.number_rows()
        return grid

    def _grid(self, parent):
        if self._source is None:
            return None
        if not parent.isValid():
            if self._root_grid is None:
                self._root_grid = self._make_grid(_ROOT)
            return self._root_grid
        if parent.model() is not self:
            return None
        row = parent.internalPointer()
        column = parent.column()
        if row.children is None:
            row.children = {}
        if column not in row.children:
            row.children[column] = self._make_grid(parent)
        return row.children[column]

    def index(self, row, column, parent=_ROOT):
        """Return an index in a filtered parent's grid."""
        grid = self._grid(parent)
        if grid is not None and 0 <= row < len(grid.rows) and 0 <= column < len(grid.columns):
            return type(self).createIndex(self, row, column, grid.rows[row])
        return QModelIndex()

    def parent(self, index=None):
        """Return the grid's parent, or the QObject owner."""
        if index is None:
            return super().parent()
        if index.isValid() and index.model() is self:
            parent = index.internalPointer().owner.parent
            if parent.isValid():
                row = parent.internalPointer()
                return type(self).createIndex(self, row.position, parent.column(), row)
        return QModelIndex()

    def rowCount(self, parent=_ROOT):
        """Return the number of rows passing the filter."""
        grid = self._grid(parent)
        return len(grid.rows) if grid is not None else 0

    def columnCount(self, parent=_ROOT):
        """Return the number of columns passing the filter."""
        grid = self._grid(parent)
        return len(grid.columns) if grid is not None else 0

    def canFetchMore(self, parent=_ROOT):
        """Return whether the source has another batch under this index."""
        source = self._source
        return source is not None and type(source).canFetchMore(source, type(self).mapToSource(self, parent))

    def fetchMore(self, parent=_ROOT):
        """Fetch a source batch and apply this proxy's filter and sort."""
        source = self._source
        if source is not None:
            type(source).fetchMore(source, type(self).mapToSource(self, parent))

    def mapToSource(self, proxyIndex):
        """Return the source index that supplies this cell."""
        if proxyIndex.isValid() and proxyIndex.model() is self and self._source is not None:
            row = proxyIndex.internalPointer()
            if row.source.isValid() and 0 <= proxyIndex.column() < len(row.owner.columns):
                return row.source.siblingAtColumn(row.owner.columns[proxyIndex.column()])
        return QModelIndex()

    def mapFromSource(self, sourceIndex):
        """Return the visible proxy cell for a source index."""
        if not sourceIndex.isValid() or sourceIndex.model() is not self._source:
            return QModelIndex()
        source_parent = sourceIndex.parent()
        parent = type(self).mapFromSource(self, source_parent)
        if source_parent.isValid() and not parent.isValid():
            return QModelIndex()
        grid = self._grid(parent)
        row = grid.lookup.get(sourceIndex.row())
        if row is not None and sourceIndex.column() in grid.columns:
            return type(self).createIndex(self, row.position, grid.columns.index(sourceIndex.column()), row)
        return QModelIndex()

    def _header_section(self, section, orientation):
        if self._source is None or section < 0:
            return -1
        grid = self._grid(_ROOT)
        if orientation == Qt.Horizontal:
            return grid.columns[section] if section < len(grid.columns) else -1
        return grid.rows[section].source.row() if section < len(grid.rows) else -1

    def _source_header_changed(self, orientation, first, last):
        count = _virtual(self, "columnCount")() if orientation == Qt.Horizontal else _virtual(self, "rowCount")()
        sections = (section for section in range(count)
                    if first <= self._header_section(section, orientation) <= last)
        for start, end in _runs(sections):
            _signal(self, "headerDataChanged").emit(orientation, start, end)

    def _source_range(self, position, count, parent, columns):
        grid = self._grid(parent)
        source_parent = type(self).mapToSource(self, parent)
        if grid is None:
            return -1, source_parent
        sequence = grid.columns if columns else [row.source.row() for row in grid.rows]
        if count == 0 and position == len(sequence):
            total = _virtual(self._source, "columnCount")(source_parent) if columns else _virtual(self._source, "rowCount")(source_parent)
            return total, source_parent
        if not 0 <= position < len(sequence) or position + count > len(sequence):
            return -1, source_parent
        first = sequence[position]
        if count and sequence[position:position + count] != list(range(first, first + count)):
            return -1, source_parent
        return first, source_parent

    def _grids(self):
        if self._root_grid is None:
            return
        pending = [self._root_grid]
        while pending:
            grid = pending.pop()
            yield grid
            for row in grid.rows:
                if row.children:
                    pending.extend(row.children.values())

    def _current_parent(self, grid):
        parent = grid.parent
        if parent.isValid():
            row = parent.internalPointer()
            return type(self).createIndex(self, row.position, parent.column(), row)
        return _ROOT

    def invalidate(self):
        """Reevaluate filters and sorting for currently mapped branches."""
        self._refresh()

    def invalidateFilter(self):
        """Reevaluate which rows and columns pass their filters."""
        self._refresh()

    def _refresh(self):
        if self._root_grid is None:
            return
        layouts = []
        for grid in self._grids():
            parent = self._current_parent(grid)
            source_parent = type(self).mapToSource(self, parent)
            columns = self._wanted_columns(source_parent)
            wanted_numbers = self._wanted_rows(source_parent, columns)
            wanted_set = set(wanted_numbers)
            available = {entry.source.row(): entry for entry in grid.rows
                         if entry.source.isValid() and entry.source.parent() == source_parent}
            keep = {available[number] for number in wanted_set if number in available}
            # Row deltas are reported in terms of the current proxy order.
            removals = list(_runs(pos for pos, entry in enumerate(grid.rows) if entry not in keep))
            for first, last in reversed(removals):
                type(self).beginRemoveRows(self, parent, first, last)
                del grid.rows[first:last + 1]
                grid.number_rows()
                type(self).endRemoveRows(self)
            self._refresh_columns(grid, parent, columns)
            wanted = [available[number] if number in available else
                      _Row(_virtual(self._source, "index")(number, 0, source_parent), grid) for number in wanted_numbers]
            insertions = _runs(pos for pos, entry in enumerate(wanted) if entry not in keep)
            for first, last in insertions:
                type(self).beginInsertRows(self, parent, first, last)
                grid.rows[first:first] = wanted[first:last + 1]
                grid.number_rows()
                type(self).endInsertRows(self)
            if grid.rows != wanted:
                layouts.append((grid, wanted))
            else:
                grid.number_rows()
        if layouts:
            _signal(self, "layoutAboutToBeChanged").emit([], self.VerticalSortHint)
            old = type(self).persistentIndexList(self)
            for grid, wanted in layouts:
                grid.rows = wanted
                grid.number_rows()
            type(self).changePersistentIndexList(self, old, [type(self).createIndex(self, index.internalPointer().position,
                                                                   index.column(), index.internalPointer())
                                                 for index in old])
            _signal(self, "layoutChanged").emit([], self.VerticalSortHint)

    def _refresh_columns(self, grid, parent, columns):
        removed = list(_runs(i for i, col in enumerate(grid.columns) if col not in columns))
        for first, last in reversed(removed):
            type(self).beginRemoveColumns(self, parent, first, last)
            for entry in grid.rows:
                if entry.children:
                    entry.children = {(col if col < first else col - (last - first + 1)): child
                                      for col, child in entry.children.items() if not first <= col <= last}
                    self._number_children(entry)
            del grid.columns[first:last + 1]
            type(self).endRemoveColumns(self)
        for first, last in _runs(i for i, col in enumerate(columns) if col not in grid.columns):
            type(self).beginInsertColumns(self, parent, first, last)
            for entry in grid.rows:
                if entry.children:
                    entry.children = {(col if col < first else col + last - first + 1): child
                                      for col, child in entry.children.items()}
                    self._number_children(entry)
            grid.columns[first:first] = columns[first:last + 1]
            type(self).endInsertColumns(self)

    def _number_children(self, entry):
        for column, grid in entry.children.items():
            grid.parent = type(self).createIndex(self, entry.position, column, entry)

    def _source_rows_inserting(self, source_parent, first, last):
        parent = type(self).mapFromSource(self, source_parent)
        if not source_parent.isValid() or parent.isValid():
            self._grid(parent)

    def _source_rows_removing(self, source_parent, first, last):
        parent = type(self).mapFromSource(self, source_parent)
        if source_parent.isValid() and not parent.isValid():
            return
        grid = self._grid(parent)
        if grid is None or self._recursive:
            return
        removals = list(_runs(row.position for row in grid.rows if first <= row.source.row() <= last))
        for start, end in reversed(removals):
            type(self).beginRemoveRows(self, parent, start, end)
            del grid.rows[start:end + 1]
            grid.number_rows()
            type(self).endRemoveRows(self)

    def _source_rows_changed(self, *args):
        self._refresh()

    def _source_rows_moving(self, source, first, last, dest, position):
        if (self._sort_column >= 0 or self._filter_pattern
                or type(self).filterAcceptsRow is not QSortFilterProxyModel.filterAcceptsRow):
            return
        old, new = type(self).mapFromSource(self, source), type(self).mapFromSource(self, dest)
        if (source.isValid() and not old.isValid()) or (dest.isValid() and not new.isValid()):
            return
        origin, target = self._grid(old), self._grid(new)
        if type(self).beginMoveRows(self, old, first, last, new, position):
            self._row_move = origin, target

    def _source_rows_moved(self, source, first, last, dest, position):
        if self._row_move is not None:
            origin, target = self._row_move
            self._row_move = None
            rows = origin.rows[first:last + 1]
            del origin.rows[first:last + 1]
            if origin is target and position > first:
                position -= len(rows)
            target.rows[position:position] = rows
            origin.number_rows()
            if target is not origin:
                target.number_rows()
            type(self).endMoveRows(self)
            self._refresh()
        elif source == dest:
            self._refresh()
        else:
            # A row crossing parents can change filter inclusion in both branches.
            # Source persistent indexes preserve the identity of every surviving cell.
            self._rebuild_layout(self.VerticalSortHint)

    def _source_layout_end(self, parents=None, hint=0):
        self._refresh()

    def _source_columns_begin(self, action, source_parent, first, last, *move):
        parent = type(self).mapFromSource(self, source_parent)
        if not source_parent.isValid() or parent.isValid():
            grid = self._grid(parent)
            if (action != "Moved"
                    and type(self).filterAcceptsColumn is QSortFilterProxyModel.filterAcceptsColumn):
                self._column_change = grid, action, first, last
                if action == "Inserted":
                    type(self).beginInsertColumns(self, parent, first, last)
                else:
                    type(self).beginRemoveColumns(self, parent, first, last)
                    if first == 0 and last + 1 < len(grid.columns):
                        for entry in grid.rows:
                            entry.source = QPersistentModelIndex(entry.source.siblingAtColumn(last + 1))
                return
        if self._root_grid is not None:
            _signal(self, "layoutAboutToBeChanged").emit([], self.HorizontalSortHint)
            self._columns_layout = self._snapshot_source()

    def _source_columns_end(self, *args):
        if self._column_change is not None:
            grid, action, first, last = self._column_change
            self._column_change = None
            delta = last - first + 1
            inserting = action == "Inserted"
            for entry in grid.rows:
                if entry.source.isValid() and entry.source.column() != 0:
                    entry.source = QPersistentModelIndex(entry.source.siblingAtColumn(0))
                if entry.children:
                    entry.children = {
                        col if col < first else col + delta if inserting else col - delta: child
                        for col, child in entry.children.items() if inserting or not first <= col <= last
                    }
                    self._number_children(entry)
            grid.columns = list(range(len(grid.columns) + (delta if inserting else -delta)))
            grid.number_rows()
            (_class_method(self, 'endInsertColumns') if inserting else _class_method(self, "endRemoveColumns"))()
            self._refresh()
        elif self._columns_layout is not None:
            snapshot, self._columns_layout = self._columns_layout, None
            self._restore_layout(snapshot, self.HorizontalSortHint)

    def _snapshot_source(self):
        return [(index, QPersistentModelIndex(type(self).mapToSource(self, index))) for index in type(self).persistentIndexList(self)]

    def _restore_layout(self, snapshot, hint):
        self._root_grid = None
        type(self).changePersistentIndexList(self, [old for old, source in snapshot],
                                       [type(self).mapFromSource(self, source) for old, source in snapshot])
        _signal(self, "layoutChanged").emit([], hint)

    def _rebuild_layout(self, hint):
        if self._root_grid is not None:
            _signal(self, "layoutAboutToBeChanged").emit([], hint)
            self._restore_layout(self._snapshot_source(), hint)

    def _source_data_changed(self, first, last, roles=None):
        if self._dynamic:
            self._refresh()
        source_parent = first.parent()
        parent = type(self).mapFromSource(self, source_parent)
        if source_parent.isValid() and not parent.isValid():
            return
        grid = self._grid(parent)
        if grid is None:
            return
        row_numbers = (entry.position for entry in grid.rows if first.row() <= entry.source.row() <= last.row())
        columns = [i for i, col in enumerate(grid.columns) if first.column() <= col <= last.column()]
        column_runs = list(_runs(columns))
        for top, bottom in _runs(row_numbers):
            for left, right in column_runs:
                _signal(self, "dataChanged").emit(_virtual(self, "index")(top, left, parent), _virtual(self, "index")(bottom, right, parent), roles or [])
