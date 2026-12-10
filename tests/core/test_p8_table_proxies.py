"""Model/view tests for transpose and multi-source concatenation."""

from itertools import product

import pytest

from kestrelui.QtCore import (
    QAbstractTableModel, QConcatenateTablesProxyModel, QModelIndex, QPersistentModelIndex,
    QTransposeProxyModel, Qt,
)
from kestrelui.QtGui import QStandardItem, QStandardItemModel
from kestrelui.core import delete
from kestrelui.test.signalspy import QSignalSpy


def table(rows, columns, name):
    source = QStandardItemModel(rows, columns)
    for row, column in product(range(rows), range(columns)):
        source.setItem(row, column, QStandardItem(f"{name}:{row},{column}"))
    for column in range(columns):
        source.setHorizontalHeaderItem(column, QStandardItem(f"{name}-col{column}"))
    for row in range(rows):
        source.setVerticalHeaderItem(row, QStandardItem(f"{name}-row{row}"))
    return source


@pytest.mark.parametrize(("rows", "columns"), list(product((0, 1, 3, 6), (0, 1, 2, 5))))
@pytest.mark.parametrize("label", ["alpha", "β"])
@pytest.mark.parametrize("round_trip", [False, True])
def test_transpose_mapping_headers_and_dimensions(rows, columns, label, round_trip):
    source = table(rows, columns, label)
    proxy = QTransposeProxyModel()
    proxy.setSourceModel(source)
    if round_trip:
        other = QTransposeProxyModel()
        other.setSourceModel(proxy)
        assert other.rowCount() == rows and other.columnCount() == columns
    assert proxy.rowCount() == columns and proxy.columnCount() == rows
    assert not proxy.index(columns, rows).isValid()
    for row, column in product(range(rows), range(columns)):
        left, right = source.index(row, column), proxy.index(column, row)
        assert proxy.mapFromSource(left) == right
        assert proxy.mapToSource(right) == left
        assert right.data() == f"{label}:{row},{column}"
        assert not proxy.parent(right).isValid()
        if round_trip:
            assert other.index(row, column).data() == left.data()
    assert [proxy.headerData(i, Qt.Horizontal) for i in range(rows)] == [f"{label}-row{i}" for i in range(rows)]
    assert [proxy.headerData(i, Qt.Vertical) for i in range(columns)] == [f"{label}-col{i}" for i in range(columns)]


@pytest.mark.parametrize("axis", ["rows", "columns"])
@pytest.mark.parametrize("operation", ["insert", "remove"])
@pytest.mark.parametrize("position", [0, 1, 3])
@pytest.mark.parametrize("count", [1, 2])
@pytest.mark.parametrize("via_proxy", [False, True])
def test_transpose_structural_change(axis, operation, position, count, via_proxy):
    source = table(6, 6, "S")
    proxy = QTransposeProxyModel()
    proxy.setSourceModel(source)
    proxy_axis = "columns" if axis == "rows" else "rows"
    proxy_count = proxy.columnCount if axis == "rows" else proxy.rowCount
    done_suffix = {"insert": "Inserted", "remove": "Removed"}[operation]
    before = QSignalSpy(getattr(proxy, proxy_axis + "AboutToBe" + done_suffix))
    after = QSignalSpy(getattr(proxy, proxy_axis + done_suffix))
    old = QPersistentModelIndex(proxy.index(5, 5))
    removed = QPersistentModelIndex(proxy.index(position, position))
    subject = proxy if via_proxy else source
    method = getattr(subject, operation + (proxy_axis if via_proxy else axis).title())
    assert method(position, count)
    assert before == after == [[QModelIndex(), position, position + count - 1]]
    expected = 6 + count if operation == "insert" else 6 - count
    assert proxy_count() == expected
    assert old.data() == "S:5,5"
    if operation == "remove":
        assert not removed.isValid()
    else:
        assert removed.isValid() and removed.data() == f"S:{position},{position}"


class Grid(QAbstractTableModel):
    def __init__(self, rows, columns):
        super().__init__()
        self.nr, self.nc = rows, columns

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self.nr

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self.nc

    def moveRows(self, source, column, count, destination, child):
        if not self.beginMoveRows(source, column, column + count - 1, destination, child):
            return False
        self.endMoveRows()
        return True

    def moveColumns(self, source, column, count, destination, child):
        if not self.beginMoveColumns(source, column, column + count - 1, destination, child):
            return False
        self.endMoveColumns()
        return True


@pytest.mark.parametrize("axis", ["Rows", "Columns"])
@pytest.mark.parametrize("source_first,count,target", [(0, 1, 8), (1, 3, 7), (5, 2, 1), (7, 1, 0)])
@pytest.mark.parametrize("via_proxy", [True, False])
def test_transpose_move_notifications(axis, source_first, count, target, via_proxy):
    source = Grid(8, 8)
    proxy = QTransposeProxyModel()
    proxy.setSourceModel(source)
    opposite = "Columns" if axis == "Rows" else "Rows"
    before = QSignalSpy(getattr(proxy, opposite.lower() + "AboutToBeMoved"))
    after = QSignalSpy(getattr(proxy, opposite.lower() + "Moved"))
    subject, method = (proxy, opposite) if via_proxy else (source, axis)
    assert getattr(subject, "move" + method)(QModelIndex(), source_first, count, QModelIndex(), target)
    assert before == after == [[QModelIndex(), source_first, source_first + count - 1, QModelIndex(), target]]


@pytest.mark.parametrize("top,bottom", [((0, 0), (0, 0)), ((0, 1), (2, 4)), ((2, 2), (3, 3)), ((1, 4), (3, 5))])
@pytest.mark.parametrize("roles", [[], [Qt.DisplayRole], [Qt.EditRole, Qt.UserRole]])
def test_transpose_data_changed_swaps_corners(top, bottom, roles):
    source = table(4, 6, "S")
    proxy = QTransposeProxyModel()
    proxy.setSourceModel(source)
    seen = QSignalSpy(proxy.dataChanged)
    source.dataChanged.emit(source.index(*top), source.index(*bottom), roles)
    assert seen == [[proxy.index(*reversed(top)), proxy.index(*reversed(bottom)), roles]]


@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("section", [0, 1, 3])
def test_transpose_header_changes_and_writes(orientation, section):
    source = table(4, 4, "S")
    proxy = QTransposeProxyModel()
    proxy.setSourceModel(source)
    other = Qt.Horizontal if orientation == Qt.Vertical else Qt.Vertical
    headers = QSignalSpy(proxy.headerDataChanged)
    assert proxy.setHeaderData(section, orientation, "replacement")
    assert headers == [[orientation, section, section]]
    assert source.headerData(section, other) == "replacement"
    assert proxy.headerData(section, orientation) == "replacement"


def test_transpose_tree_layout_and_reset():
    source = table(3, 2, "S")
    item = source.item(1, 0)
    item.setChild(2, 1, QStandardItem("nested"))
    proxy = QTransposeProxyModel()
    proxy.setSourceModel(source)
    parent = proxy.index(0, 1)
    child = proxy.index(1, 2, parent)
    assert child.data() == "nested" and child.parent() == parent
    layout = QSignalSpy(proxy.layoutChanged)
    tracked = QPersistentModelIndex(child)
    source.sort(0, Qt.DescendingOrder)
    assert layout[0][1] == proxy.HorizontalSortHint
    assert tracked.data() == "nested"
    reset = QSignalSpy(proxy.modelReset)
    source.clear()
    assert len(reset) == 1 and not tracked.isValid()
    changes = QSignalSpy(proxy.sourceModelChanged)
    delete(source)
    assert proxy.sourceModel() is None and len(changes) == 1


@pytest.mark.parametrize("dims", [
    ((0, 0), (2, 4)), ((2, 4), (0, 0)), ((0, 2), (5, 4)),
    ((2, 4), (1, 1)), ((1, 1), (2, 4)), ((3, 3), (2, 3)),
    ((5, 2), (0, 4)), ((0, 2), (0, 4)), ((2, 3), (4, 0)),
])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("third_width", [None, 1, 5])
def test_concat_boundaries_and_removal(dims, reverse, third_width):
    sources = [table(rows, columns, str(index)) for index, (rows, columns) in enumerate(dims)]
    if reverse:
        sources.reverse()
    if third_width is not None:
        sources.append(table(2, third_width, "third"))
    proxy = QConcatenateTablesProxyModel()
    for model in sources:
        proxy.addSourceModel(model)
    proxy.addSourceModel(sources[0])
    assert proxy.sourceModels() == sources
    width = min(s.columnCount() for s in sources)
    assert proxy.columnCount() == width
    assert proxy.rowCount() == sum(s.rowCount() for s in sources)
    offset = 0
    for source in sources:
        for row in range(source.rowCount()):
            assert proxy.headerData(offset + row, Qt.Vertical) == source.headerData(row, Qt.Vertical)
            for column in range(width):
                cell = proxy.index(offset + row, column)
                assert proxy.mapToSource(cell) == source.index(row, column)
                assert proxy.mapFromSource(source.index(row, column)) == cell
        offset += source.rowCount()
    for column in range(width):
        assert proxy.headerData(column, Qt.Horizontal) == sources[0].headerData(column, Qt.Horizontal)
    proxy.removeSourceModel(sources[0])
    assert proxy.sourceModels() == sources[1:]
    assert proxy.columnCount() == min(s.columnCount() for s in sources[1:])


@pytest.mark.parametrize("which", range(3))
@pytest.mark.parametrize("operation", ["insert", "remove", "move"])
@pytest.mark.parametrize("start,count", [(0, 1), (1, 2), (2, 2), (3, 1)])
def test_concat_remaps_source_row_signals(which, operation, start, count):
    sources = [table(5, 3, str(i)) for i in range(3)]
    source = sources[which]
    proxy = QConcatenateTablesProxyModel()
    for model in sources:
        proxy.addSourceModel(model)
    suffix = {"insert": "Inserted", "remove": "Removed", "move": "Moved"}[operation]
    before = QSignalSpy(getattr(proxy, "rowsAboutToBe" + suffix))
    after = QSignalSpy(getattr(proxy, "rows" + suffix))
    delta = which * 5
    expected = [QModelIndex(), delta + start, delta + start + count - 1]
    if operation == "move":
        assert source.moveRows(QModelIndex(), start, count, QModelIndex(), 5)
        expected.extend([QModelIndex(), delta + 5])
    else:
        assert getattr(source, operation + "Rows")(start, count)
    assert before == after == [expected]
    assert proxy.rowCount() == {"insert": 15 + count, "remove": 15 - count, "move": 15}[operation]


@pytest.mark.parametrize("source_widths", [(2, 2), (1, 4), (4, 1), (3, 5)])
@pytest.mark.parametrize("edit_side", [0, 1])
@pytest.mark.parametrize("insert", [False, True])
def test_concat_column_signals_track_minimum(source_widths, edit_side, insert):
    sources = [table(2, width, str(i)) for i, width in enumerate(source_widths)]
    proxy = QConcatenateTablesProxyModel()
    for model in sources:
        proxy.addSourceModel(model)
    before = proxy.columnCount()
    inserted = QSignalSpy(proxy.columnsInserted)
    removed = QSignalSpy(proxy.columnsRemoved)
    edited = sources[edit_side]
    assert (edited.insertColumn if insert else edited.removeColumn)(0)
    after = min(source.columnCount() for source in sources)
    assert proxy.columnCount() == after
    assert inserted == ([[QModelIndex(), before, after - 1]] if after > before else [])
    assert removed == ([[QModelIndex(), after, before - 1]] if after < before else [])


def test_concat_data_clipping_header_layout_and_reset():
    first, second = table(2, 2, "A"), table(3, 4, "B")
    proxy = QConcatenateTablesProxyModel()
    proxy.addSourceModel(first)
    proxy.addSourceModel(second)
    data = QSignalSpy(proxy.dataChanged)
    second.dataChanged.emit(second.index(1, 0), second.index(2, 3), [Qt.DisplayRole])
    assert data == [[proxy.index(3, 0), proxy.index(4, 1), [Qt.DisplayRole]]]
    assert not proxy.mapFromSource(second.index(1, 3)).isValid()
    headers = QSignalSpy(proxy.headerDataChanged)
    second.setHeaderData(1, Qt.Vertical, "vertical")
    second.setHeaderData(1, Qt.Horizontal, "ignored")
    first.setHeaderData(1, Qt.Horizontal, "horizontal")
    assert headers == [[Qt.Vertical, 3, 3], [Qt.Horizontal, 1, 1]]
    edited = proxy.index(2, 1)
    assert proxy.setData(edited, "changed", Qt.ToolTipRole)
    assert second.index(0, 1).data(Qt.ToolTipRole) == "changed"
    tracked = QPersistentModelIndex(proxy.index(2, 1))
    second.sort(0, Qt.DescendingOrder)
    assert tracked.row() == 4 and tracked.data(Qt.ToolTipRole) == "changed"
    reset = QSignalSpy(proxy.modelReset)
    second.clear()
    assert len(reset) == 1 and not tracked.isValid()
    delete(second)
    assert proxy.sourceModels() == [first]
