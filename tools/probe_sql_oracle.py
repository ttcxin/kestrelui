"""Run public QtSql behavior probes with PyQt5 and with the KestrelUI alias.

Install PyQt5 into tmp/pyqt5-venv, then run with the KestrelUI interpreter
and PYTHONPATH=src. The worker treats QtSql as a black box.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


_ROOT = Path(__file__).resolve().parents[1]
_EXPECTED_DIFFERENCES = {"null", "python_bytes", "left_join", "notification_hooks"}


def collect():
    """Return observations from the binding imported by this process."""
    from PyQt5.QtCore import QByteArray, QCoreApplication, QDate, QDateTime, QModelIndex, QTime, Qt
    from PyQt5.QtSql import QSql, QSqlDatabase, QSqlQuery, QSqlQueryModel, QSqlRelation, QSqlRelationalTableModel, QSqlTableModel

    app = QCoreApplication([])
    db = QSqlDatabase.addDatabase("QSQLITE")
    db.setDatabaseName(":memory:")
    assert db.open()

    def value(v):
        return [type(v).__name__, bytes(v).hex() if isinstance(v, QByteArray) else v]

    def error(err):
        return [int(err.type()), err.nativeErrorCode(), err.driverText(), err.databaseText()]

    def record(rec, *, include_values=False):
        fields = []
        for i in range(rec.count()):
            f = rec.field(i)
            metadata = [f.name(), int(f.type()), f.tableName(), f.typeID(), int(f.requiredStatus()),
                        f.defaultValue(), f.isAutoValue(), f.length(), f.precision()]
            fields.append([*metadata, value(f.value())] if include_values else metadata)
        return fields

    def execute(sql):
        q = QSqlQuery()
        assert q.exec_(sql), (sql, q.lastError().text())
        return q

    def read(q):
        rows = []
        while q.next():
            rows.append([value(q.value(i)) for i in range(q.record().count())])
        return rows

    def query_state(q):
        return [q.isActive(), q.isSelect(), int(q.at()), q.lastInsertId(), q.numRowsAffected(), q.size()]

    def bound(sql, bindings):
        q = QSqlQuery()
        assert q.prepare(sql)
        for name, v in bindings.items():
            q.bindValue(name, v)
        return [q.boundValues(), q.exec_(), read(q), error(q.lastError()), q.executedQuery()]

    results = {}
    results["ddl"] = query_state(execute("CREATE TABLE logs (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL DEFAULT 'new', n REAL, b BLOB)"))
    results["select_before_insert"] = query_state(execute("SELECT 2"))
    results["insert_id"] = query_state(execute("INSERT INTO logs VALUES (10, 'alpha', 1.75, X'00ff')"))
    results["next_insert_id"] = query_state(execute("INSERT INTO logs VALUES (NULL, 'beta', 2.5, X'01')"))
    q = execute("SELECT id, name, n, b FROM logs ORDER BY id")
    results["select_metadata"] = record(q.record(), include_values=True)
    results["select_status"] = query_state(q)
    results["select_types"] = read(q)
    results["empty_query"] = query_state(execute("SELECT id FROM logs WHERE 0"))
    results["empty_metadata"] = record(execute("SELECT id, name FROM logs WHERE 0").record(), include_values=True)
    results["table_schema"] = record(db.record("logs"), include_values=True)
    results["primary_key"] = record(db.primaryIndex("logs"), include_values=True)
    results["derived_metadata"] = record(execute("SELECT id AS code, n*2 AS twice FROM logs").record())
    results["positional"] = bound("SELECT ?, ?", {0: 19, 1: "x"})
    results["named"] = bound("SELECT :x, :y", {":x": 2, ":y": 5})
    results["repeat_name"] = bound("SELECT :x, :x, :y", {":x": 2, ":y": 5})
    results["quoted_placeholder"] = bound("SELECT ':x?', ?", {0: 3})
    results["null"] = read(execute("SELECT NULL"))
    for name, v in (
        ("qt_bytes", QByteArray(b"abc")), ("python_bytes", b"abc"), ("date", QDate(2026, 12, 9)),
        ("time", QTime(1, 2, 3, 4)), ("datetime", QDateTime(QDate(2026, 12, 9), QTime(1, 2, 3, 4), Qt.UTC)),
    ):
        q = QSqlQuery()
        assert q.prepare("SELECT ?")
        q.addBindValue(v)
        assert q.exec_()
        results[name] = read(q)

    for name, sql in (
        ("syntax_error", "SELEC 1"), ("missing_table", "SELECT * FROM missing"),
        ("constraint", "INSERT INTO logs VALUES(10, 'duplicate', 1, X'00')"),
        ("multi_statement", "SELECT 1; SELECT 2"),
    ):
        q = QSqlQuery()
        results[name] = [q.exec_(sql), *error(q.lastError())]

    results["update_affected"] = query_state(execute("UPDATE logs SET n=n+1"))
    results["delete_affected"] = query_state(execute("DELETE FROM logs WHERE id=0"))
    q = execute("SELECT id FROM logs ORDER BY id")
    results["navigation"] = [[run(), int(q.at()), q.value(0) if q.isValid() else None]
                             for run in (q.first, q.next, q.next, q.previous, q.last, q.previous)]

    for action in ("commit", "rollback"):
        assert db.transaction()
        execute(f"INSERT INTO logs (name) VALUES ('{action}')")
        assert getattr(db, action)()
        results[action] = read(execute(f"SELECT COUNT(*) FROM logs WHERE name='{action}'"))
    execute("CREATE VIEW labels AS SELECT name FROM logs")
    results["list_tables"] = db.tables(QSql.AllTables)
    results["notification_hooks"] = [db.driver().subscribeToNotification("logs"), db.driver().subscribedToNotifications()]

    model = QSqlQueryModel()
    inserted = []
    model.rowsInserted.connect(lambda _, first, last: inserted.append([first, last]))
    model.setQuery("WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n WHERE x<1000) SELECT x FROM n")
    counts = [model.rowCount()]
    while model.canFetchMore(QModelIndex()):
        model.fetchMore(QModelIndex())
        counts.append(model.rowCount())
    results["query_model_batches"] = [counts, inserted, model.record(999).value(0)]

    def make_table(strategy):
        execute("DROP TABLE IF EXISTS edits")
        execute("CREATE TABLE edits (id INTEGER PRIMARY KEY, label TEXT NOT NULL)")
        execute("INSERT INTO edits VALUES (1, 'A'), (2, 'B')")
        table = QSqlTableModel()
        table.setTable("edits")
        table.setEditStrategy(strategy)
        assert table.select()
        return table

    def trace(table):
        events = []
        for name in ("rowsAboutToBeInserted", "rowsInserted", "dataChanged", "headerDataChanged",
                     "modelAboutToBeReset", "modelReset", "primeInsert", "beforeInsert",
                     "beforeUpdate", "beforeDelete"):
            def receive(*args, name=name):
                details = [item if isinstance(item, (int, list)) else [item.row(), item.column()]
                           if isinstance(item, QModelIndex) else [item.fieldName(i) for i in range(item.count())]
                           for item in args]
                events.append([name, details])
            getattr(table, name).connect(receive)
        return events

    for strategy in (QSqlTableModel.OnFieldChange, QSqlTableModel.OnRowChange, QSqlTableModel.OnManualSubmit):
        table = make_table(strategy)
        events = trace(table)
        index = table.index(0, 1)
        assert table.setData(index, "Changed")
        dirty = table.isDirty(index)
        assert table.submitAll()
        results[f"edit_{int(strategy)}"] = [dirty, events.copy(), table.index(0, 1).data()]
        events.clear()
        assert table.insertRow(1) and table.setData(table.index(1, 1), "Inserted") and table.submitAll()
        results[f"insert_{int(strategy)}"] = [events.copy(), table.rowCount(), read(execute("SELECT label FROM edits ORDER BY id"))]
        events.clear()
        assert table.removeRow(0) and table.submitAll()
        results[f"remove_{int(strategy)}"] = [events.copy(), table.rowCount(), table.headerData(0, Qt.Vertical)]
        del table

    execute("CREATE TABLE options (id INTEGER PRIMARY KEY, label TEXT)")
    execute("INSERT INTO options VALUES (1, 'North'), (2, 'South')")
    execute("CREATE TABLE items (id INTEGER PRIMARY KEY, opt INTEGER)")
    execute("INSERT INTO items VALUES (1, 1), (2, 2), (3, NULL)")
    relational = QSqlRelationalTableModel()
    relational.setTable("items")
    relational.setRelation(1, QSqlRelation("options", "id", "label"))
    assert relational.select()
    results["inner_join"] = [relational.rowCount(), relational.index(0, 1).data(), relational.headerData(1, Qt.Horizontal)]
    index = relational.index(0, 1)
    results["relational_edit"] = [relational.setData(index, 2), index.data(), index.data(Qt.EditRole),
                                  relational.submitAll(), read(execute("SELECT opt FROM items WHERE id=1"))]
    relational.setJoinMode(relational.LeftJoin)
    assert relational.select()
    results["left_join"] = [relational.rowCount(), relational.index(2, 1).data()]
    del relational, model, q
    db.close()
    app.quit()
    return results


def main():
    """Execute the same probe under both bindings and report mismatches."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(collect(), sort_keys=True))
        return 0

    env = os.environ.copy()
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["SDL_VIDEODRIVER"] = "offscreen"
    here = str(Path(__file__).resolve())
    ref = json.loads(subprocess.check_output(
        [_ROOT / "tmp/pyqt5-venv/bin/python", "-I", here, "--worker"], env=env, text=True))
    kestrel = json.loads(subprocess.check_output(
        [sys.executable, "-m", "kestrelui.run", here, "--worker"], env=env, text=True))
    differences = {key for key in ref.keys() | kestrel.keys() if ref.get(key) != kestrel.get(key)}
    for key in sorted(differences):
        print(f"{key}\n  PyQt5: {ref.get(key)!r}\n  KestrelUI: {kestrel.get(key)!r}")
    print(f"{len(ref) - len(differences)}/{len(ref)} matching scenarios")
    return bool(differences - _EXPECTED_DIFFERENCES)


if __name__ == "__main__":
    raise SystemExit(main())
