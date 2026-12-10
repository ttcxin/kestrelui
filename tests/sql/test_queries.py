"""SQLite connection, query, value and error contracts."""

from datetime import date, datetime, time
from threading import Thread

import pytest

from kestrelui.QtCore import QByteArray, QDate, QDateTime, QTime, Qt, QVariant
from kestrelui.QtSql import QSql, QSqlDatabase, QSqlDriver, QSqlError, QSqlField, QSqlIndex, QSqlQuery, QSqlRecord
from tests.sql.conftest import command


@pytest.mark.parametrize("driver", ["QSQLITE", "QSQLITE3"])
@pytest.mark.parametrize("disk", [False, True], ids=["memory", "file"])
def test_open_clone_and_reopen(db_factory, tmp_path, driver, disk):
    db = db_factory(tmp_path / "database.sqlite" if disk else ":memory:", driver, open=False)
    name = db.connectionName()
    assert QSqlDatabase.isDriverAvailable(driver) and driver in db.drivers()
    assert db.isValid() and not db.isOpen() and db.contains(name)
    assert name in db.connectionNames()
    db.setConnectOptions("QSQLITE_BUSY_TIMEOUT=100")
    db.setUserName("demouser")
    db.setHostName("host")
    db.setPort(12)
    db.setPassword("pass")
    db.setNumericalPrecisionPolicy(QSql.LowPrecisionInt64)
    opening_handle = QSqlDatabase.database(name)
    assert opening_handle.isOpen()
    command(db, "CREATE TABLE t(n INTEGER)")
    clone_name = name + "-clone"
    clone = db.cloneDatabase(name, clone_name)
    try:
        assert clone.isValid() and not clone.isOpen() and clone.driverName() == driver
        assert (clone.databaseName(), clone.connectOptions()) == (db.databaseName(), db.connectOptions())
        assert (clone.userName(), clone.hostName(), clone.port(), clone.password()) == ("demouser", "host", 12, "pass")
        assert clone.numericalPrecisionPolicy() == QSql.LowPrecisionInt64
        assert clone.open() and ("t" in clone.tables()) is disk
        db.close()
        assert not opening_handle.isOpen() and clone.isOpen()
        assert db.open() and ("t" in db.tables()) is disk
    finally:
        db.removeDatabase(clone_name)
    db.removeDatabase(name)
    assert not db.isValid() and not opening_handle.isValid() and not db.contains(name)


@pytest.mark.parametrize("driver", ["QPSQL", "QMYSQL", "QODBC", "QOCI", "QIBASE", "qsqlite"])
def test_missing_driver(db_factory, driver):
    db = db_factory(driver=driver, open=False)
    assert not db.isDriverAvailable(driver) and driver not in db.drivers()
    assert not db.isValid() and not db.open()
    assert db.lastError().type() == QSqlError.ConnectionError
    assert db.lastError().text() == "Driver not loaded Driver not loaded"


@pytest.mark.parametrize("use_uri", [True, False])
def test_readonly_database(db_factory, tmp_path, use_uri):
    file = tmp_path / "with spaces #.db"
    db = db_factory(file)
    command(db, "CREATE TABLE t(id)")
    command(db, "INSERT INTO t VALUES (8)")
    db.close()
    reader = db_factory(file.as_uri() + "?mode=ro" if use_uri else file, open=False)
    if not use_uri:
        reader.setConnectOptions("QSQLITE_OPEN_READONLY;QSQLITE_BUSY_TIMEOUT=100")
    assert reader.open()
    q = command(reader, "SELECT * FROM t")
    assert q.next() and q.value(0) == 8
    error = reader.exec("INSERT INTO t VALUES (9)").lastError()
    assert error.nativeErrorCode() == "8" and "readonly" in error.text()


def test_failed_open(db_factory, tmp_path):
    db = db_factory(tmp_path / "missing" / "file.db", open=False)
    assert not db.open() and db.isOpenError()
    assert db.lastError().type() == QSqlError.ConnectionError
    assert db.lastError().nativeErrorCode() == "14"
    db.setDatabaseName(":memory:")
    assert db.open() and not db.isOpenError() and not db.lastError().isValid()


@pytest.mark.parametrize("operation", ["registry", "open", "exec", "transaction", "record", "query", "close", "clone"])
def test_thread_affinity(db, operation):
    command(db, "CREATE TABLE t(a)")
    q = command(db, "SELECT 1")
    result = []
    def worker():
        if operation == "registry":
            result.append(db.database(db.connectionName()).isValid())
        elif operation == "open":
            result.append(db.open())
        elif operation == "exec":
            result.append(db.exec("SELECT 1").isActive())
        elif operation == "transaction":
            result.append(db.transaction())
        elif operation == "record":
            result.append(not db.record("t").isEmpty())
        elif operation == "query":
            result.append(q.next())
        elif operation == "close":
            db.close()
            result.append(db.isOpen())
        else:
            copy = db.cloneDatabase(db, db.connectionName() + "-thread")
            try:
                result.append(copy.open() and copy.isOpen())
            finally:
                db.removeDatabase(copy.connectionName())
    thread = Thread(target=worker)
    thread.start()
    thread.join(timeout=5)
    assert result == [operation == "clone"]
    assert db.isOpen() and db.record("t").count() == 1


@pytest.mark.parametrize("finish", ["commit", "rollback"])
@pytest.mark.parametrize("disk", [False, True])
def test_transactions(db_factory, tmp_path, finish, disk):
    db = db_factory(tmp_path / "db" if disk else ":memory:")
    command(db, "CREATE TABLE test(a)")
    assert db.transaction()
    assert not db.transaction()
    assert db.lastError().type() == QSqlError.TransactionError
    command(db, "INSERT INTO test VALUES(123)")
    assert getattr(db, finish)()
    q = command(db, "SELECT count(*) FROM test")
    assert q.next() and q.value(0) == (finish == "commit")


_VALUES = [
    (None, None, "null"), (QVariant(QVariant.Int), None, "null"),
    (False, 0, "integer"), (True, 1, "integer"), (0, 0, "integer"),
    (-2147483649, -2147483649, "integer"), (2**63 - 1, 2**63 - 1, "integer"),
    (-2**63, -2**63, "integer"), (7.125, 7.125, "real"), (-0.25, -0.25, "real"),
    ("", "", "text"), ("'quoted\x00🌿班'", "'quoted\x00🌿班'", "text"),
    (QVariant("text"), "text", "text"), (QByteArray(b"\x00\xff"), QByteArray(b"\x00\xff"), "blob"),
    (b"\xfe\x00", QByteArray(b"\xfe\x00"), "blob"), (bytearray(b"A"), QByteArray(b"A"), "blob"),
    (memoryview(b"Z"), QByteArray(b"Z"), "blob"),
    (QDate(2024, 2, 29), "2024-02-29", "text"),
    (QTime(12, 1, 2, 9), "12:01:02.009", "text"),
    (QDateTime(QDate(2024, 1, 1), QTime(12, 1, 2, 9), Qt.UTC), "2024-01-01T12:01:02.009Z", "text"),
    (date(2024, 2, 29), "2024-02-29", "text"), (time(1, 2, 3, 4000), "01:02:03.004", "text"),
    (datetime(2024, 2, 29, 1, 2, 3, 4000), "2024-02-29T01:02:03.004", "text"),
    (QDate(), None, "null"), (QTime(), None, "null"), (QDateTime(), None, "null"),
]


@pytest.mark.parametrize("value,expected,storage", _VALUES)
@pytest.mark.parametrize("binding", ["named", "offset", "append", "batch"])
def test_value_roundtrips(db, value, expected, storage, binding):
    command(db, "CREATE TABLE t (v)")
    q = QSqlQuery(db)
    assert q.prepare("INSERT INTO t VALUES (:v)" if binding == "named" else "INSERT INTO t VALUES (?)")
    if binding == "named":
        q.bindValue(":v", value)
    elif binding == "offset":
        q.bindValue(0, value)
    elif binding == "append":
        q.addBindValue(value)
    else:
        q.addBindValue([value])
    assert (q.execBatch() if binding == "batch" else q.exec_()), q.lastError().text()
    assert q.lastInsertId() == 1 and q.numRowsAffected() == 1
    result = QSqlQuery("SELECT v AS value, typeof(v) AS storage FROM t", db)
    assert result.isSelect() and result.size() == -1 and result.next()
    assert result.value("VALUE") == expected and result.value("storage") == storage
    assert type(result.value(0)) is type(expected)
    assert result.isNull("value") is (expected is None)
    assert not result.next()


@pytest.mark.parametrize("sql,params,expected", [
    ("SELECT :x, :x, :y", {":x": 2, ":y": 4}, (2, 2, 4)),
    ("SELECT ?, ?", {0: 2, 1: 4}, (2, 4)),
    ("SELECT ':x?', /* :skip ? */ :x -- :skip\n", {":x": 4}, (":x?", 4)),
    ('SELECT ? AS "?", :x AS ":ignored"', {0: 1, ":x": 2}, (1, 2)),
    ("SELECT ?, ?, ?", {2: 3}, (None, None, 3)),
    ("SELECT :x, :y", {":y": 5}, (None, 5)),
    ("SELECT @x, $y", {0: 4, 1: 8}, (4, 8)),
    ("SELECT ?2, ?1", {0: 4, 1: 8}, (8, 4)),
])
def test_placeholder_slots_and_lexing(db, sql, params, expected):
    q = QSqlQuery(db)
    assert q.prepare(sql), q.lastError().text()
    for key, value in params.items():
        q.bindValue(key, value)
        assert q.boundValue(key) == value
    assert q.lastQuery() == sql
    assert q.exec() and q.next()
    assert tuple(q.value(i) for i in range(q.record().count())) == expected


@pytest.mark.parametrize("invalid,code,kind,message", [
    ("SELEC 1", "1", QSqlError.StatementError, 'near "SELEC": syntax error'),
    ("SELECT * FROM absent", "1", QSqlError.StatementError, "no such table: absent"),
    ("SELECT 1; SELECT 2", "21", QSqlError.StatementError, "multiple statements"),
    ("INSERT INTO t VALUES (1, 'z')", "19", QSqlError.ConnectionError, "UNIQUE constraint failed"),
    ("INSERT INTO t VALUES (2, NULL)", "19", QSqlError.ConnectionError, "NOT NULL constraint failed"),
    ("INSERT INTO t VALUES (2, '')", "19", QSqlError.ConnectionError, "CHECK constraint failed"),
])
def test_query_error_codes(db, invalid, code, kind, message):
    command(db, "CREATE TABLE t (id INTEGER PRIMARY KEY, s TEXT NOT NULL CHECK(length(s) > 0))")
    command(db, "INSERT INTO t VALUES (1, 'a')")
    q = db.exec(invalid)
    assert not q.isActive() and q.numRowsAffected() == -1 and q.lastInsertId() is None
    assert q.lastError().type() == kind and q.lastError().nativeErrorCode() == code
    assert message in q.lastError().text()
    assert q.exec("SELECT 1") and not q.lastError().isValid()


@pytest.mark.parametrize("policy,value", [
    (QSql.HighPrecision, 7.25), (QSql.LowPrecisionDouble, 7.25),
    (QSql.LowPrecisionInt64, 7), (QSql.LowPrecisionInt32, 7),
])
def test_precision_policy(db, policy, value):
    db.setNumericalPrecisionPolicy(policy)
    q = command(db, "SELECT 7.25")
    assert q.numericalPrecisionPolicy() == policy and q.next()
    assert q.value(0) == value and type(q.value(0)) is type(value)


@pytest.mark.parametrize("count", [0, 1, 3, 256, 257, 999])
def test_cursor_navigation(db, count):
    q = command(db, f"WITH RECURSIVE n(x) AS (SELECT 0 UNION ALL SELECT x+1 FROM n WHERE x+1<{count}) SELECT x FROM n WHERE x<{count}")
    assert q.isSelect() and not q.isValid() and q.value(0) is None
    assert q.at() == (QSql.BeforeFirstRow if count else QSql.AfterLastRow)
    assert not q.previous()
    assert q.last() is bool(count)
    if count:
        assert q.at() == count - 1
        assert q.value(0) == count - 1
        assert not q.next() and q.at() == QSql.AfterLastRow
        assert q.seek(-1, True) and q.value(0) == count - 1
        assert q.first() and q.value(0) == 0 and not q.previous()
        assert q.at() == QSql.BeforeFirstRow
    assert not q.nextResult() and q.isActive()
    q.finish()
    assert not q.isActive() and q.isSelect() and q.lastQuery().startswith("WITH")
    q.clear()
    assert not q.isActive() and not q.isSelect() and not q.lastQuery()


@pytest.mark.parametrize("count", [1, 2, 256, 257, 1024])
def test_streaming_cursor(db, count):
    q = QSqlQuery(db)
    q.setForwardOnly(True)
    assert q.exec(f"WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n WHERE x<{count}) SELECT x FROM n")
    assert q.next() and not q.previous() and q.last() and q.value(0) == count
    assert q.result()._rows == []
    assert not q.next() and not q.last() and q.isForwardOnly()
    q.clear()
    assert not q.isForwardOnly()


@pytest.mark.parametrize("count", [1, 2, 17, 257])
@pytest.mark.parametrize("mode", [QSqlQuery.ValuesAsRows, QSqlQuery.ValuesAsColumns])
def test_batch_multiple_columns_and_reexecute(db, count, mode):
    command(db, "CREATE TABLE t (i INTEGER PRIMARY KEY, v TEXT)")
    q = QSqlQuery(db)
    assert q.prepare("INSERT INTO t VALUES (:i, :v)")
    q.bindValue(":i", list(range(1, count + 1)))
    q.bindValue(":v", [f"row-{i}" for i in range(1, count + 1)])
    assert q.execBatch(mode) and q.lastInsertId() == count
    assert q.boundValue(":i")[-1] == count
    q.bindValue(":i", count + 1)
    q.bindValue(":v", "new")
    assert q.exec()
    q = command(db, "SELECT i, v FROM t ORDER BY i")
    assert q.last() and q.at() == count and q.value(1) == "new"


@pytest.mark.parametrize("flags,expected", [
    (QSql.Tables, ["test", "sqlite_sequence", "scratch"]),
    (QSql.Views, ["view"]), (QSql.SystemTables, ["sqlite_master"]),
    (QSql.AllTables, ["test", "sqlite_sequence", "view", "scratch", "sqlite_master"]),
    (QSql.Tables | QSql.Views, ["test", "sqlite_sequence", "view", "scratch"]),
])
def test_tables_and_schema(db, flags, expected):
    command(db, "CREATE TABLE test(id INTEGER PRIMARY KEY AUTOINCREMENT, v TEXT NOT NULL DEFAULT 'x', r REAL)")
    command(db, "CREATE VIEW view AS SELECT v FROM test")
    command(db, "CREATE TEMP TABLE scratch (payload BLOB)")
    assert db.tables(flags) == expected
    rec = db.record("test")
    assert rec.count() == 3 and rec.field("test.ID").isAutoValue()
    assert rec.field("V").requiredStatus() == QSqlField.Required
    assert rec.field("v").defaultValue() == "x"
    assert rec.field("r").type() == QVariant.Double and rec.field("r").precision() == -1
    assert db.primaryIndex("test").fieldName(0) == "id"
    assert db.record("scratch").field(0).type() == QVariant.ByteArray


@pytest.mark.parametrize("feature", list(QSqlDriver.DriverFeature))
def test_driver_features(db, feature):
    absent = {QSqlDriver.QuerySize, QSqlDriver.BatchOperations, QSqlDriver.EventNotifications, QSqlDriver.MultipleResultSets}
    assert db.driver().hasFeature(feature) == (feature not in absent)
    assert db.driver().dbmsType() == QSqlDriver.SQLite


@pytest.mark.parametrize("kind", list(QSqlDriver.StatementType))
@pytest.mark.parametrize("prepared", [False, True])
def test_driver_sql_generation(db, kind, prepared):
    driver = db.driver()
    rec = QSqlRecord()
    for name, value in [("literal field", "O'Reilly"), ('a"b', None)]:
        f = QSqlField(name, QVariant.String)
        f.setValue(value)
        rec.append(f)
    stmt = driver.sqlStatement(kind, "main.sample", rec, prepared)
    assert stmt.split()[0] == {0: "WHERE", 1: "SELECT", 2: "UPDATE", 3: "INSERT", 4: "DELETE"}[int(kind)]
    assert '"main"."sample"' in stmt
    if kind in {driver.WhereStatement, driver.UpdateStatement, driver.InsertStatement}:
        assert ("?" if prepared else "'O''Reilly'") in stmt
    if kind == driver.WhereStatement:
        assert '"a""b" IS NULL' in stmt


def test_index_copy_and_field_value_isolation():
    index = QSqlIndex("cursor", "idx")
    field = QSqlField("payload", QVariant.ByteArray)
    field.setValue(QByteArray(b"a"))
    index.append(field, True)
    inserted = QSqlField("id", QVariant.Int)
    index.insert(0, inserted)
    assert not index.isDescending(0) and index.isDescending(1)
    clone = QSqlIndex(index)
    value = clone.value(1)
    value.append(b"x")
    assert index.value(1) == clone.value(1) == b"a"
    clone.remove(0)
    assert clone.isDescending(0) and clone.count() == 1 and index.count() == 2


def test_preparing_pragma_does_not_change_connection_settings(db):
    q = QSqlQuery(db)
    assert q.prepare("/* change on execution */ PRAGMA foreign_keys = ON")
    current = command(db, "PRAGMA foreign_keys")
    assert current.next() and current.value(0) == 0
    current.finish()
    assert q.exec()
    current = command(db, "PRAGMA foreign_keys")
    assert current.next() and current.value(0) == 1


def test_sqlite_statistics_are_connection_local(db, db_factory):
    command(db, "CREATE TABLE t(id INTEGER PRIMARY KEY)")
    insert = command(db, "INSERT INTO t VALUES (1)")
    assert insert.lastInsertId() == 1 and insert.numRowsAffected() == 1
    command(db, "INSERT INTO t VALUES (2), (3)")
    assert insert.lastInsertId() == 3 and insert.numRowsAffected() == 2
    other = db_factory()
    first = command(other, "SELECT 1")
    assert first.lastInsertId() is None and first.numRowsAffected() == 0


@pytest.mark.parametrize("policy,expected", [
    (QSql.LowPrecisionInt32, [-1, 0, 1, 5000000000]),
    (QSql.LowPrecisionInt64, [2**63 - 1, -(2**63), 4294967297, 5000000000]),
])
def test_real_precision_conversion_matches_sqlite_integer_access(db, policy, expected):
    q = QSqlQuery(db)
    q.setNumericalPrecisionPolicy(policy)
    assert q.exec("SELECT 1e30, -1e30, 4294967297.5, 5000000000") and q.next()
    assert [q.value(i) for i in range(4)] == expected
