"""Independent database fixtures for the SQL tests."""

from itertools import count

import pytest

from kestrelui.QtSql import QSqlDatabase


_NAMES = count()


@pytest.fixture
def db_factory():
    names = []

    def create(path=":memory:", driver="QSQLITE", *, open=True):
        name = f"test-sql-{next(_NAMES)}"
        names.append(name)
        db = QSqlDatabase.addDatabase(driver, name)
        db.setDatabaseName(path)
        if open:
            assert db.open(), db.lastError().text()
        return db

    yield create
    for name in reversed(names):
        QSqlDatabase.removeDatabase(name)


@pytest.fixture
def db(db_factory):
    return db_factory()


def command(db, sql):
    q = db.exec(sql)
    assert q.isActive(), (sql, q.lastError().text())
    return q


@pytest.fixture
def project(db):
    command(db, "CREATE TABLE team (id INTEGER PRIMARY KEY, label TEXT NOT NULL)")
    command(db, "INSERT INTO team VALUES (1, 'Operations'), (2, 'Design'), (3, 'Design')")
    command(db, """CREATE TABLE project (
        id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, team INTEGER,
        hours REAL DEFAULT 2.5, payload BLOB
    )""")
    command(db, "INSERT INTO project (name, team) VALUES ('Atlas', 1), ('Boreal', 2), ('Cedar', 3)")
    return db
