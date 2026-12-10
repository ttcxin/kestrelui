"""Exercise indices, transactions and proxy mappings against small reference grids."""

from random import Random

import pytest

from kestrelui.core import (
    QAbstractTableModel, QIdentityProxyModel, QItemSelection, QItemSelectionModel, QModelIndex,
    QPersistentModelIndex, QSortFilterProxyModel, QStringListModel, Qt,
)
from kestrelui.gui import QStandardItem, QStandardItemModel
from kestrelui.test import QSignalSpy


ROOT = QModelIndex()


def _values(model, parent=ROOT, role=Qt.DisplayRole):
    return [model.index(row, 0, parent).data(role) for row in range(model.rowCount(parent))]


def _wrap(kind, source):
    if kind == "direct":
        return source
    model = QIdentityProxyModel() if kind == "identity" else QSortFilterProxyModel()
    model.setSourceModel(source)
    return model


MOVES = [(first, count, dest) for first in range(5) for count in range(1, 6 - first)
         for dest in range(6) if not first <= dest <= first + count]


@pytest.mark.parametrize("kind", ["direct", "identity", "sorting"])
@pytest.mark.parametrize("first,count,dest", MOVES)
def test_move_keeps_all_indexes_and_selection(kind, first, count, dest):
    source = QStringListModel(list("abcde"))
    view = _wrap(kind, source)
    tracked = [QPersistentModelIndex(view.index(row, 0)) for row in range(5)]
    selection = QItemSelectionModel(view)
    selection.select(QItemSelection(view.index(1, 0), view.index(3, 0)), selection.Select)
    selection.setCurrentIndex(view.index(2, 0), selection.NoUpdate)
    assert source.moveRows(ROOT, first, count, ROOT, dest)
    expected = list("abcde")
    stream = expected[first:first + count]
    del expected[first:first + count]
    position = dest - count if dest > first else dest
    expected[position:position] = stream
    assert _values(view) == expected
    assert [index.data() for index in tracked] == list("abcde")
    assert [index.row() for index in tracked] == [expected.index(value) for value in "abcde"]
    assert {index.data() for index in selection.selectedIndexes()} == set("bcd")
    assert selection.currentIndex().data() == "c"


@pytest.mark.parametrize("kind", ["direct", "identity"])
@pytest.mark.parametrize("first,count,dest", MOVES)
def test_column_moves_validate_and_preserve_tracks(kind, first, count, dest):
    class ColumnModel(QAbstractTableModel):
        def __init__(self):
            super().__init__()
            self.values = list("abcde")

        def rowCount(self, parent=ROOT):
            return 0 if parent.isValid() else 1

        def columnCount(self, parent=ROOT):
            return 0 if parent.isValid() else len(self.values)

        def data(self, index, role=Qt.DisplayRole):
            return self.values[index.column()] if index.isValid() else None

        def moveColumns(self, sourceParent, sourceColumn, count, destinationParent, destinationChild):
            if not self.beginMoveColumns(sourceParent, sourceColumn, sourceColumn + count - 1,
                                         destinationParent, destinationChild):
                return False
            moving = self.values[sourceColumn:sourceColumn + count]
            del self.values[sourceColumn:sourceColumn + count]
            destination = destinationChild - count if destinationChild > sourceColumn else destinationChild
            self.values[destination:destination] = moving
            self.endMoveColumns()
            return True

    source = ColumnModel()
    proxy = _wrap(kind, source)
    persistent = [QPersistentModelIndex(proxy.index(0, column)) for column in range(5)]
    begins, ends = QSignalSpy(proxy.columnsAboutToBeMoved), QSignalSpy(proxy.columnsMoved)
    assert not source.moveColumns(ROOT, first, count, ROOT, first + 1)
    assert len(begins) == len(ends) == 0
    assert source.moveColumns(ROOT, first, count, ROOT, dest)
    assert begins == ends == [[ROOT, first, first + count - 1, ROOT, dest]]
    assert [index.data() for index in persistent] == list("abcde")
    assert [index.column() for index in persistent] == [source.values.index(value) for value in "abcde"]


@pytest.mark.parametrize("parent_row", [0, 1, 2])
@pytest.mark.parametrize("count", [1, 2, 3, 4])
@pytest.mark.parametrize("kind", ["direct", "identity", "sorting"])
def test_tree_persistence_when_moving_into_sibling_parent(parent_row, count, kind):
    source = QStandardItemModel()
    rows = [QStandardItem(f"parent {row}") for row in range(4)]
    for item in rows:
        item.appendRows(QStandardItem(f"{item.text()} child {n}") for n in range(2))
    source.appendRows(rows)
    dest = rows[parent_row + 1]
    count = min(count, parent_row + 1)
    begin = parent_row + 1 - count
    proxy = _wrap(kind, source)
    mapping = lambda index: index if kind == "direct" else proxy.mapFromSource(index)
    moving = rows[begin]
    model_index = mapping(moving.index())
    child_index = mapping(moving.child(0).index())
    tracked = QPersistentModelIndex(model_index)
    child = QPersistentModelIndex(child_index)
    dest_track = QPersistentModelIndex(mapping(dest.index()))
    dest_child = QPersistentModelIndex(mapping(dest.child(1).index()))
    assert not source.moveRows(ROOT, begin, count, moving.index(), 0)
    assert source.moveRows(ROOT, begin, count, dest.index(), 1)
    assert tracked.isValid() and child.isValid() and dest_track.isValid() and dest_child.isValid()
    assert tracked.data() == moving.text() and child.data() == moving.child(0).text()
    assert child.parent() == tracked
    assert tracked.parent() == dest_track and tracked.row() == 1
    assert dest_child.parent() == dest_track and dest_child.row() == count + 1


@pytest.mark.parametrize("kind", ["direct", "identity", "sorting"])
@pytest.mark.parametrize("at", range(5))
@pytest.mark.parametrize("count", [1, 2, 4])
def test_insert_remove_signals_preserve_cell_identity(kind, at, count):
    source = QStringListModel(list("abcde"))
    proxy = _wrap(kind, source)
    old = QPersistentModelIndex(proxy.index(at, 0))
    begins = QSignalSpy(proxy.rowsAboutToBeInserted)
    ends = QSignalSpy(proxy.rowsInserted)
    totals = []
    proxy.rowsAboutToBeInserted.connect(lambda *args: totals.append(proxy.rowCount()))
    proxy.rowsInserted.connect(lambda *args: totals.append(proxy.rowCount()))
    assert source.insertRows(at, count)
    assert old.data() == "abcde"[at] and old.row() == at + count
    assert begins == ends == [[ROOT, at, at + count - 1]]
    assert totals == [5, 5 + count]
    assert source.removeRows(at, count)
    assert old.data() == "abcde"[at] and old.row() == at
    assert source.removeRow(at)
    assert not old.isValid()


@pytest.mark.parametrize("flags,query,result", [
    (Qt.MatchExactly, "apple", [0]),
    (Qt.MatchExactly, "Apple", []),
    (Qt.MatchFixedString, "APPLE", [0]),
    (Qt.MatchFixedString | Qt.MatchCaseSensitive, "APPLE", []),
    (Qt.MatchStartsWith, "ap", [0, 3]),
    (Qt.MatchStartsWith | Qt.MatchCaseSensitive, "Ap", [3]),
    (Qt.MatchContains, "ap", [0, 1, 3]),
    (Qt.MatchEndsWith, "e", [0, 1]),
    (Qt.MatchWildcard, "*a*e", [0, 1]),
    (Qt.MatchRegExp, "[Pp]e$", [1]),
    (Qt.MatchRegularExpression, r"^a.*t$", [3]),
    (Qt.MatchRegularExpression, "(", []),
])
@pytest.mark.parametrize("kind", ["direct", "identity", "sorting"])
@pytest.mark.parametrize("hits", [1, -1, 4])
def test_match_methods_and_hit_limit(flags, query, result, kind, hits):
    source = QStringListModel(["apple", "grape", "banana", "Apricot"])
    proxy = _wrap(kind, source)
    expected = result if hits == -1 else result[:hits]
    assert [index.row() for index in proxy.match(proxy.index(0, 0), Qt.DisplayRole, query, hits, flags)] == expected


@pytest.mark.parametrize("selected_mark", [False, True])
@pytest.mark.parametrize("operation", [
    QItemSelectionModel.Select, QItemSelectionModel.Deselect, QItemSelectionModel.Toggle,
    QItemSelectionModel.ClearAndSelect,
])
@pytest.mark.parametrize("scope", [
    QItemSelectionModel.NoUpdate, QItemSelectionModel.Rows, QItemSelectionModel.Columns,
    QItemSelectionModel.Rows | QItemSelectionModel.Columns,
])
@pytest.mark.parametrize("kind", ["direct", "identity", "sorting"])
def test_selection_set_algebra_and_exact_deltas(selected_mark, operation, scope, kind):
    model = _wrap(kind, QStandardItemModel(3, 4))
    selection = QItemSelectionModel(model)
    start = model.index(1, 1)
    initial = {(1, 1), (1, 2), (2, 1), (2, 2)} if selected_mark else set()
    if selected_mark:
        selection.select(QItemSelection(start, model.index(2, 2)), selection.Select)
    signal = QSignalSpy(selection.selectionChanged)
    selection.select(start, operation | scope)
    rows = range(3) if scope & selection.Columns else (1,)
    columns = range(4) if scope & selection.Rows else (1,)
    incoming = {(row, col) for row in rows for col in columns}
    if operation == selection.Toggle:
        expected = initial ^ incoming
    elif operation == selection.Deselect:
        expected = initial - incoming
    elif operation == selection.ClearAndSelect:
        expected = incoming
    else:
        expected = initial | incoming
    coordinates = lambda indexes: {(index.row(), index.column()) for index in indexes}
    assert coordinates(selection.selectedIndexes()) == expected
    if initial == expected:
        assert not signal
    else:
        assert len(signal) == 1
        assert coordinates(signal[0][0].indexes()) == expected - initial
        assert coordinates(signal[0][1].indexes()) == initial - expected


def test_dynamic_filter_and_sort_examples():
    source = QStringListModel(["apple", "grape", "banana", "Apricot"])
    proxy = QSortFilterProxyModel()
    proxy.setSourceModel(source)
    proxy.setFilterFixedString("ap")
    proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
    assert _values(proxy) == ["apple", "grape", "Apricot"]
    proxy.setSortCaseSensitivity(Qt.CaseInsensitive)
    proxy.sort(0, Qt.DescendingOrder)
    assert _values(proxy) == ["grape", "Apricot", "apple"]
    keep = QPersistentModelIndex(proxy.index(2, 0))
    inserted = QSignalSpy(proxy.rowsInserted)
    assert source.insertRow(2)
    assert source.setData(source.index(2, 0), "apex")
    assert inserted == [[ROOT, 3, 3]]
    assert _values(proxy) == ["grape", "Apricot", "apple", "apex"]
    assert proxy.mapToSource(keep).data() == "apple"
    proxy.setDynamicSortFilter(False)
    source.setData(source.index(0, 0), "a")
    assert _values(proxy) == ["grape", "Apricot", "a", "apex"]
    proxy.invalidateFilter()
    assert _values(proxy) == ["grape", "Apricot", "apex"] and not keep.isValid()


def _walk(model, parent=ROOT):
    for row in range(model.rowCount(parent)):
        for column in range(model.columnCount(parent)):
            index = model.index(row, column, parent)
            assert index.isValid()
            assert (index.row(), index.column(), index.parent()) == (row, column, parent)
            yield index
            yield from _walk(model, index)


def test_seeded_tree_proxy_operations_and_persistent_indexes():
    random = Random(49402)
    model = QStandardItemModel(0, 2)
    proxy = QSortFilterProxyModel()
    proxy.setSourceModel(model)
    proxy.setRecursiveFilteringEnabled(True)
    proxy.setFilterFixedString("visible")
    proxy.setFilterRole(Qt.UserRole)
    proxy.setSortRole(Qt.DisplayRole)
    proxy.sort(0)
    next_id = 0
    trackers = {}
    pairs = []

    def begin(kind, parent, first, last):
        pairs.append((kind, parent, first, last, proxy.rowCount(parent) if kind == "row" else proxy.columnCount(parent)))

    def end(kind, inserting, parent, first, last):
        previous = pairs.pop()
        assert previous[:4] == (kind, parent, first, last)
        current = proxy.rowCount(parent) if kind == "row" else proxy.columnCount(parent)
        assert current == previous[4] + (last - first + 1) * (1 if inserting else -1)

    for kind, axis in (("row", "rows"), ("column", "columns")):
        for inserting, suffix in ((True, "Inserted"), (False, "Removed")):
            getattr(proxy, axis + "AboutToBe" + suffix).connect(
                lambda parent, first, last, kind=kind: begin(kind, parent, first, last))
            getattr(proxy, axis + suffix).connect(
                lambda parent, first, last, kind=kind, inserting=inserting: end(kind, inserting, parent, first, last))

    for step in range(2000):
        grid = list(_walk(model))
        branches = [ROOT, *(index for index in grid if index.column() == 0 and not index.parent().parent().isValid())]
        target = random.choice(branches)
        command = random.randrange(7)
        if not grid or command <= 1 and len(grid) < 80:
            owner = model.invisibleRootItem() if not target.isValid() else model.itemFromIndex(target)
            row = random.randrange(owner.rowCount() + 1)
            item = QStandardItem(str(random.randrange(20)))
            item.setData(next_id, Qt.UserRole + 1)
            item.setData(random.choice(["visible", "hidden"]), Qt.UserRole)
            owner.insertRow(row, [item, QStandardItem(str(next_id))])
            next_id += 1
        elif command == 2 or len(grid) >= 80:
            existing = random.choice([index for index in grid if index.column() == 0])
            model.removeRow(existing.row(), existing.parent())
        elif command == 3:
            existing = random.choice([index for index in grid if index.column() == 0])
            model.moveRow(existing.parent(), existing.row(), target, random.randrange(model.rowCount(target) + 1))
        elif command == 4:
            existing = random.choice([index for index in grid if index.column() == 0])
            model.setData(existing, random.choice(["visible", "hidden"]), Qt.UserRole)
        elif command == 5:
            model.sort(0, random.choice(list(Qt.SortOrder)))
        else:
            existing = random.choice([index for index in grid if index.column() == 0])
            model.setData(existing, str(random.randrange(20)))

        source_indexes = {idx.data(Qt.UserRole + 1): idx for idx in _walk(model) if idx.column() == 0}
        proxy_indexes = {}
        for index in _walk(proxy):
            assert proxy.mapFromSource(proxy.mapToSource(index)) == index
            if index.column() == 0:
                proxy_indexes[index.data(Qt.UserRole + 1)] = index
        for identity, (source_track, proxy_track) in list(trackers.items()):
            expected = source_indexes.get(identity, ROOT)
            assert source_track == expected
            assert proxy_track == proxy_indexes.get(identity, ROOT)
            if not proxy_track.isValid():
                del trackers[identity]
        if proxy_indexes:
            identity = random.choice(list(proxy_indexes))
            trackers[identity] = (QPersistentModelIndex(source_indexes[identity]),
                                  QPersistentModelIndex(proxy_indexes[identity]))
        assert not pairs


def test_optional_roles_and_layout_signal_arguments():
    model = QStandardItemModel(1, 1)
    index = model.index(0, 0)
    changed, layout = QSignalSpy(model.dataChanged), QSignalSpy(model.layoutChanged)
    model.dataChanged.emit(index, index)
    model.layoutChanged.emit()
    assert changed == [[index, index, []]]
    assert layout == [[[], model.NoLayoutChangeHint]]
    assert Qt.ItemFlags is Qt.ItemFlag and Qt.MatchFlags is Qt.MatchFlag
    assert Qt.DropActions is Qt.DropAction
    assert model.supportedDropActions() == Qt.CopyAction | Qt.MoveAction


@pytest.mark.parametrize("axis", ["rows", "columns"])
@pytest.mark.parametrize("kind", ["identity", "sorting"])
def test_proxy_removal_signals_expose_old_cells(axis, kind):
    source = QStandardItemModel(3, 3)
    for row in range(3):
        for col in range(3):
            source.setData(source.index(row, col), f"{row}/{col}")
    proxy = _wrap(kind, source)
    results = []
    about = getattr(proxy, axis + "AboutToBeRemoved")
    about.connect(lambda p, s, e: results.append(proxy.index(0, 0, p).data()))
    end = getattr(proxy, axis + "Removed")
    end.connect(lambda p, s, e: results.append(proxy.index(0, 0, p).data()))
    target = QPersistentModelIndex(proxy.index(1, 1))
    getattr(source, "remove" + axis.title())(0, 1)
    assert results == ["0/0", "1/0" if axis == "rows" else "0/1"]
    assert target.data() == "1/1"
    assert (target.row(), target.column()) == ((0, 1) if axis == "rows" else (1, 0))


def test_proxy_column_insert_is_announced_even_without_a_prior_read():
    source = QStandardItemModel(2, 2)
    proxy = QSortFilterProxyModel()
    proxy.setSourceModel(source)
    about, inserted = QSignalSpy(proxy.columnsAboutToBeInserted), QSignalSpy(proxy.columnsInserted)
    assert source.insertColumn(0)
    assert about == inserted == [[ROOT, 0, 0]]
    assert proxy.columnCount() == 3
