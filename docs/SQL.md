# SQLite connections, queries and models

Import SQL classes from `kestrelui.QtSql` or `kestrelui.sql`. Existing
`PyQt5.QtSql` imports work with `python -m kestrelui.run your_app.py`.
The port tool also rewrites these imports. The driver uses the Python
standard library's `sqlite3` module.

## Open and query a database

```python
from kestrelui.QtSql import QSqlDatabase, QSqlQuery

db = QSqlDatabase.addDatabase("QSQLITE")
db.setDatabaseName(":memory:")
if not db.open():
    raise RuntimeError(db.lastError().text())

create = db.exec("CREATE TABLE notes (id INTEGER PRIMARY KEY, title TEXT NOT NULL)")
if not create.isActive():
    raise RuntimeError(create.lastError().text())

insert = QSqlQuery(db)
if not insert.prepare("INSERT INTO notes (title) VALUES (:title)"):
    raise RuntimeError(insert.lastError().text())
insert.bindValue(":title", "Survey notes")
if not insert.exec():
    raise RuntimeError(insert.lastError().text())

rows = db.exec("SELECT id, title FROM notes ORDER BY id")
while rows.next():
    print(rows.value("id"), rows.value("title"))
rows.finish()
```

Omit the connection name to use the default. Distinct connection names
can open different databases or separate SQLite sessions on the same
file. Use `file:/path/to/data.db?mode=ro` for a read-only connection.
The supported connection options are `QSQLITE_OPEN_URI`,
`QSQLITE_OPEN_READONLY` and `QSQLITE_BUSY_TIMEOUT=<milliseconds>`.
Use `db.close()` to close the session and `QSqlDatabase.removeDatabase(name)`
to invalidate registered handles. Finish active queries before changing
the database or closing the connection.

Use one connection per thread. A worker can clone a connection's settings
using `QSqlDatabase.cloneDatabase(source_name, worker_name)`, then open
the clone in the worker thread. Each `:memory:` connection has its own
database unless you explicitly configure a shared SQLite URI.

Use `?` with `addBindValue(value)` or `bindValue(offset, value)`.
For a named placeholder, pass the colon as part of its name. To run a
batch, bind one sequence per parameter and call `execBatch()`. Batch rows
execute in order. Wrap a batch or `submitAll()` in `transaction()`,
`commit()` and `rollback()` when you need an all-or-nothing write. After
rolling back a model submission, call `select()` to refresh the model
from the database.

Returned values follow SQLite storage classes. Integers and real values
become Python `int` and `float`, text becomes `str`, BLOBs become
`QByteArray`, and NULL becomes `None`. Bind `QByteArray` or Python
bytes-like values to write BLOBs. `QDate`, `QTime` and `QDateTime`
bind as ISO text, with milliseconds for time and datetime. SQLite has
no native date/time storage class, so read them back as text and parse
with the corresponding Qt or Python date/time type.

SQLite reports `size() == -1`, including for a query with rows. Use
`setForwardOnly(True)` before execution to consume a result without
retaining all preceding rows. Use `lastError()` on the failing query or
model to obtain its error type, diagnostic and string-valued native code.

## Display and edit database rows

`QSqlQueryModel.setQuery(sql, db)` displays read-only results. It
can also take an executed `QSqlQuery`, including prepared statements.
The model loads up to 256 rows initially and advances through the result
in subsequent batches. Item views request batches as the user scrolls.
Applications can call `canFetchMore()` and `fetchMore()` directly.

A `QSqlTableModel` selects a table and stages changes for submission.
The following setup enables an explicit save action.

```python
from kestrelui.QtSql import QSqlTableModel
from kestrelui.QtWidgets import QTableView

model = QSqlTableModel(db=db)
model.setTable("notes")
model.setEditStrategy(QSqlTableModel.OnManualSubmit)
if not model.select():
    raise RuntimeError(model.lastError().text())

view = QTableView()
view.setModel(model)
view.show()
```

Call `model.submitAll()` from the save action and `model.revertAll()`
to discard pending changes. `OnFieldChange` normally writes an existing
cell immediately. `OnRowChange` keeps one row's edits until submit.
New rows under either strategy need submission after their values are
set. `setFilter()` accepts a SQL WHERE expression without the WHERE
keyword. Use `setSort()` to change the order for the next `select()`.

`QSqlRelationalTableModel` replaces a foreign key's display text with a
column from a related table. Use `setRelation(column, QSqlRelation(
table, key, label))` and attach `QSqlRelationalDelegate(view)` to edit
that column with a combo box. Choose `LeftJoin` to retain base rows with
a missing related row. Supply the related key when editing the model in
code with `setData()`.

## Browser example

Run [the SQLite browser](../examples/sql_browser.py) with no arguments to
explore a seeded database. Pass a file path to open or create another
database. The Tables tab supports filtering and editing. The SQL console
shows query results or the SQLite diagnostic.

See the [migration notes](MIGRATING_FROM_PYQT5.md) for interoperability
limits, including unsupported drivers and differences in result metadata.
