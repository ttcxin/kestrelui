"""Editable and incremental SQL models, including their widget entry points."""

import pytest

from kestrelui.QtCore import QModelIndex, QSortFilterProxyModel, Qt
from kestrelui.QtSql import QSqlQuery, QSqlQueryModel, QSqlRelation, QSqlRelationalDelegate, QSqlRelationalTableModel, QSqlTableModel
from kestrelui.QtWidgets import QComboBox, QDataWidgetMapper, QLineEdit, QListView, QStyleOptionViewItem, QTableView
from kestrelui.test import QTest, offscreen
from tests.sql.conftest import command


STRATEGIES = [QSqlTableModel.OnFieldChange, QSqlTableModel.OnRowChange, QSqlTableModel.OnManualSubmit]
_RESET = ["modelAboutToBeReset", "modelReset"]
_REFRESH = ["headerDataChanged", "dataChanged"]


def table(db, strategy=QSqlTableModel.OnRowChange):
    model = QSqlTableModel(db=db)
    model.setTable("project")
    model.setEditStrategy(strategy)
    assert model.select(), model.lastError().text()
    return model


def watch(model):
    events = []
    for name in ("dataChanged", "primeInsert", "beforeInsert", "beforeUpdate", "beforeDelete",
                 "rowsAboutToBeInserted", "rowsInserted", "rowsAboutToBeRemoved", "rowsRemoved",
                 "modelAboutToBeReset", "modelReset", "headerDataChanged"):
        signal = getattr(model, name, None)
        if signal is not None:
            signal.connect(lambda *args, name=name: events.append((name, args)))
    return events


def names(events):
    return [name for name, _ in events]


@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("row", [0, 1, 2])
@pytest.mark.parametrize("column,value", [(1, "Delta"), (2, 2), (3, 123.5)])
def test_edit_strategy_signal_order(project, strategy, row, column, value):
    model = table(project, strategy)
    events = watch(model)
    index = model.index(row, column)
    old = index.data()
    if old == value:
        value = 1
    assert model.setData(index, value)
    assert index.data() == value
    field = model.record().fieldName(column)
    before = command(project, f"SELECT {field} FROM project WHERE id={row + 1}")
    assert before.next() and before.value(0) == (value if strategy == model.OnFieldChange else old)
    before.finish()
    if strategy == model.OnFieldChange:
        assert names(events) == ["dataChanged", "beforeUpdate", *_REFRESH]
        assert events[0][1] == (index, index, [])
        assert not model.isDirty()
    else:
        assert names(events) == ["dataChanged"]
        assert model.isDirty() and model.isDirty(index)
        assert not model.isDirty(model.index(row, 0))
        assert bool(model.flags(model.index((row + 1) % 3, column)) & Qt.ItemIsEditable) is (strategy == model.OnManualSubmit)
        assert model.submit()
        if strategy == model.OnManualSubmit:
            assert model.isDirty() and names(events) == ["dataChanged"]
            assert model.submitAll() and names(events) == ["dataChanged", "beforeUpdate", *_RESET]
        else:
            assert names(events) == ["dataChanged", "beforeUpdate", *_REFRESH]
        assert not model.isDirty()
    after = command(project, f"SELECT {field} FROM project WHERE id={row + 1}")
    assert after.next() and after.value(0) == value


@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("position", [0, 1, 3])
def test_insert_signals_and_defaults(project, strategy, position):
    model = table(project, strategy)
    events = watch(model)
    def prime(row, record):
        assert row == position
        record.setValue("name", "Delta")
        record.setGenerated("name", True)
    model.primeInsert.connect(prime)
    assert model.insertRow(position)
    assert names(events) == ["rowsAboutToBeInserted", "primeInsert", "rowsInserted"]
    assert events[0][1][1:] == (position, position)
    assert model.headerData(position, Qt.Vertical) == "*" and model.isDirty(model.index(position, 0))
    assert model.index(position, 1).data() == "Delta"
    assert model.setData(model.index(position, 2), 2)
    assert model.submitAll()
    assert names(events) == ["rowsAboutToBeInserted", "primeInsert", "rowsInserted", "dataChanged", "beforeInsert",
                             *(_RESET if strategy == model.OnManualSubmit else _REFRESH)]
    assert not model.isDirty()
    q = command(project, "SELECT id, hours, team FROM project WHERE name='Delta'")
    assert q.next() and (q.value(0), q.value(1), q.value(2)) == (4, 2.5, 2)


@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("position", [0, 1, 2])
def test_remove_signals_and_revert(project, strategy, position):
    model = table(project, strategy)
    events = watch(model)
    label = model.index(position, 1).data()
    assert model.removeRow(position) and model.headerData(position, Qt.Vertical) == "!"
    if strategy == model.OnManualSubmit:
        assert model.index(position, 1).data() == label
        assert model.isDirty() and names(events) == ["headerDataChanged"]
        model.revertRow(position)
        assert model.index(position, 1).data() == label and not model.isDirty()
        assert names(events) == ["headerDataChanged", "dataChanged"]
        events.clear()
        assert model.removeRow(position) and model.submitAll()
        assert names(events) == ["headerDataChanged", "beforeDelete", *_RESET]
        assert model.rowCount() == 2
    else:
        assert model.index(position, 1).data() is None
        assert names(events) == ["beforeDelete", *_REFRESH]
        assert model.rowCount() == 3 and not model.isDirty()
    q = command(project, f"SELECT id FROM project WHERE id={position + 1}")
    assert not q.next()


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_insert_record_and_set_record(project, strategy):
    model = table(project, strategy)
    record = model.record()
    for i in range(record.count()):
        record.setGenerated(i, False)
    record.setValue("name", "Delta")
    record.setGenerated("name", True)
    record.setValue("hours", 6.25)
    record.setGenerated("hours", True)
    assert model.insertRecord(-1, record)
    assert model.submitAll()
    record = model.record(0)
    record.setValue("id", 11)
    record.setValue("name", "Zinnia")
    assert model.setRecord(0, record)
    assert model.submitAll()
    q = command(project, "SELECT name FROM project WHERE id=11")
    assert q.next() and q.value(0) == "Zinnia"


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_failure_can_be_corrected_and_retried(project, strategy):
    model = table(project, strategy)
    index = model.index(0, 1)
    assert model.setData(index, "Boreal") is (strategy != model.OnFieldChange)
    assert not model.submitAll() and model.lastError().nativeErrorCode() == "19"
    assert model.isDirty(index) and model.setData(index, "Delta")
    assert model.submitAll() and not model.isDirty()
    q = command(project, "SELECT name FROM project WHERE id=1")
    assert q.next() and q.value(0) == "Delta"


def test_partial_manual_submit_does_not_repeat_successful_insert(project):
    model = table(project, QSqlTableModel.OnManualSubmit)
    assert model.insertRows(0, 2)
    assert model.setData(model.index(0, 1), "Delta")
    assert model.setData(model.index(1, 1), "Atlas")
    assert not model.submitAll()
    assert not model.isDirty(model.index(0, 1)) and model.isDirty(model.index(1, 1))
    assert model.setData(model.index(1, 1), "Elms")
    assert model.submitAll() and model.rowCount() == 5


@pytest.mark.parametrize("descending", [False, True])
def test_filter_sort_and_header(project, descending):
    model = table(project)
    events = watch(model)
    model.setFilter("team >= 2")
    assert names(events) == _RESET and model.rowCount() == 2
    model.setSort(1, Qt.DescendingOrder if descending else Qt.AscendingOrder)
    assert model.select()
    assert model.index(0, 1).data() == ("Cedar" if descending else "Boreal")
    assert model.setHeaderData(1, Qt.Horizontal, "Project name")
    assert model.headerData(1, Qt.Horizontal) == "Project name"
    assert model.primaryKey().fieldName(0) == "id"


def test_composite_primary_key_without_rowid_updates_only_one_row(db):
    command(db, "CREATE TABLE project (region TEXT, code INT, label TEXT, PRIMARY KEY (code, region)) WITHOUT ROWID")
    command(db, "INSERT INTO project VALUES ('A',1,'earlier'), ('B',1,'later')")
    model = table(db, QSqlTableModel.OnFieldChange)
    assert [model.primaryKey().fieldName(i) for i in range(2)] == ["code", "region"]
    assert model.setData(model.index(1, 2), "changed")
    q = command(db, "SELECT label FROM project WHERE region='A'")
    assert q.next() and q.value(0) == "earlier"
    assert model.index(1, 2).data() == "changed"


_RECURSIVE = "WITH RECURSIVE series(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM series WHERE i < {count}) SELECT i AS Number FROM series WHERE i <= {count}"


@pytest.mark.parametrize("count", [0, 1, 255, 256, 257, 510, 511, 512, 513, 1000, 10000])
@pytest.mark.parametrize("use_query", [False, True])
def test_query_model_bounded_fetch(db, count, use_query):
    model = QSqlQueryModel()
    events = watch(model)
    sql = _RECURSIVE.format(count=count)
    if use_query:
        model.setQuery(command(db, sql))
    else:
        model.setQuery(sql, db)
    assert model.rowCount() == min(256, count) and names(events) == _RESET
    assert model.headerData(0, Qt.Horizontal) == "Number"
    while model.canFetchMore():
        old = model.rowCount()
        model.fetchMore()
        assert model.rowCount() == min(old + 255, count)
    assert model.rowCount() == count and model.record().fieldName(0) == "Number"
    if count:
        assert model.record(count - 1).value(0) == count
    model.clear()
    assert model.rowCount() == model.columnCount() == 0 and not model.canFetchMore()


@pytest.mark.parametrize("sql", ["SELECT * FROM missing", "SELECT (", "SELECT 2; SELECT 3"])
def test_query_model_errors(db, sql):
    model = QSqlQueryModel()
    model.setQuery(sql, db)
    assert model.lastError().isValid()
    assert not model.canFetchMore() and model.rowCount() == 0
    model.setQuery("SELECT 3", db)
    assert not model.lastError().isValid() and model.rowCount() == 1


@pytest.mark.parametrize("proxy", [False, True])
@pytest.mark.parametrize("view_type", [QListView, QTableView])
def test_item_view_scroll_fetches_rows(db, view_type, proxy):
    with offscreen() as app:
        model = QSqlQueryModel()
        model.setQuery(_RECURSIVE.format(count=700), db)
        view = view_type()
        if proxy:
            filtered = QSortFilterProxyModel()
            filtered.setSourceModel(model)
            view.setModel(filtered)
        else:
            view.setModel(model)
        view.resize(400, 220)
        view.show()
        app.processEvents()
        assert model.rowCount() == 256
        bar = view.verticalScrollBar()
        bar.setValue(bar.maximum())
        assert model.rowCount() == 511
        view.scrollToBottom()
        app.processEvents()
        assert model.rowCount() == 700
        assert bar.value() == bar.maximum()
        view.close()


@pytest.mark.parametrize("mode", [QSqlRelationalTableModel.InnerJoin, QSqlRelationalTableModel.LeftJoin])
@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("through_proxy", [False, True])
def test_relational_lookup_edit(project, mode, strategy, through_proxy):
    with offscreen():
        command(project, "INSERT INTO project (name, team) VALUES ('Missing', 404), ('Blank', NULL)")
        model = QSqlRelationalTableModel(db=project)
        model.setTable("project")
        model.setRelation(2, QSqlRelation("team", "id", "label"))
        model.setJoinMode(mode)
        model.setEditStrategy(strategy)
        assert model.select(), model.lastError().text()
        assert model.rowCount() == (3 if mode == model.InnerJoin else 5)
        assert model.headerData(2, Qt.Horizontal) == "label"
        assert model.index(2, 2).data() == "Design"
        assert not model.setData(model.index(2, 2), 404)
        delegate, view = QSqlRelationalDelegate(), QTableView()
        if through_proxy:
            proxy = QSortFilterProxyModel()
            proxy.setSourceModel(model)
            index = proxy.mapFromSource(model.index(2, 2))
            exposed = proxy
        else:
            index = model.index(2, 2)
            exposed = model
        view.setModel(exposed)
        editor = delegate.createEditor(view, QStyleOptionViewItem(), index)
        assert isinstance(editor, QComboBox)
        delegate.setEditorData(editor, index)
        assert editor.currentIndex() == 2
        assert editor.currentText() == "Design"
        editor.setCurrentIndex(0)
        delegate.setModelData(editor, exposed, index)
        assert model.index(2, 2).data() == "Operations"
        assert model.submitAll()
        q = command(project, "SELECT team FROM project WHERE name='Cedar'")
        assert q.next() and q.value(0) == 1


def test_mapper_edits_sql_model(project):
    with offscreen():
        model = table(project)
        editor = QLineEdit()
        mapper = QDataWidgetMapper()
        mapper.setModel(model)
        mapper.addMapping(editor, 1)
        mapper.setCurrentIndex(0)
        assert editor.text() == "Atlas"
        editor.setText("Delta")
        assert mapper.submit()
        q = command(project, "SELECT name FROM project WHERE id=1")
        assert q.next() and q.value(0) == "Delta"


def test_table_keypress_commits_through_view(project):
    with offscreen() as app:
        model = table(project, QSqlTableModel.OnFieldChange)
        view = QTableView()
        view.setModel(model)
        view.resize(650, 240)
        view.show()
        app.processEvents()
        index = model.index(0, 1)
        QTest.mouseDClick(view.viewport(), pos=view.visualRect(index).center())
        editor = view.viewport().findChild(QLineEdit)
        assert editor is not None and editor.text() == "Atlas"
        editor.setText("Delta")
        QTest.keyClick(editor, Qt.Key_Return)
        app.processEvents()
        q = command(project, "SELECT name FROM project WHERE id=1")
        assert q.next() and q.value(0) == "Delta"
        view.close()


def test_no_fetch_under_child_index(db):
    model = QSqlQueryModel()
    model.setQuery(_RECURSIVE.format(count=1000), db)
    parent = model.index(0, 0)
    assert not model.canFetchMore(parent) and model.rowCount(parent) == 0
    model.fetchMore(parent)
    assert model.rowCount(QModelIndex()) == 256


@pytest.mark.parametrize("proxy", [False, True])
def test_table_view_submits_only_when_current_row_changes(project, proxy):
    with offscreen():
        model = table(project)
        view = QTableView()
        exposed = model
        if proxy:
            exposed = QSortFilterProxyModel()
            exposed.setSourceModel(model)
        view.setModel(exposed)
        view.setCurrentIndex(exposed.index(0, 1))
        assert model.setData(model.index(0, 1), "Delta")
        view.setCurrentIndex(exposed.index(0, 2))
        assert model.isDirty()
        view.setCurrentIndex(exposed.index(1, 2))
        assert not model.isDirty()
        q = command(project, "SELECT name FROM project WHERE id=1")
        assert q.next() and q.value(0) == "Delta"
