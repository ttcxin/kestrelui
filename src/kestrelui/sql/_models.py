"""Incremental SQL query models and editable database table models."""

from dataclasses import dataclass
from enum import IntEnum

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QAbstractTableModel, QModelIndex, Qt, Signal, QVariant

from ._database import QSqlDatabase, QSqlDriver
from ._query import QSqlQuery, _parameter, _value
from ._values import QSql, QSqlError, QSqlField, QSqlIndex, QSqlRecord, _enum_aliases


_ROOT = QModelIndex()
_DELETED = object()
_ROLES = {Qt.DisplayRole, Qt.EditRole}


class QSqlQueryModel(QAbstractTableModel):
    """A read-only flat model that reads SQLite results in bounded batches."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._query = QSqlQuery()
        self._error = QSqlError()
        self._schema = QSqlRecord()
        self._columns = []
        self._rows = []
        self._headers = {}
        self._fetched = 0
        self._more = False

    def rowCount(self, parent=_ROOT):
        """Return the number of fetched rows."""
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=_ROOT):
        """Return the number of model columns."""
        return 0 if parent.isValid() else len(self._columns)

    def _valid(self, index):
        return (index.isValid() and index.model() is self and 0 <= index.row() < len(self._rows)
                and 0 <= index.column() < len(self._columns))

    def data(self, index, role=Qt.DisplayRole):
        """Read a result cell for display or editing."""
        if role not in _ROLES or not self._valid(index):
            return None
        column = self._columns[index.column()]
        if column is None:
            return None
        result = self._query.result()
        result.setAt(index.row())
        return _value(self._rows[index.row()][column], self._query.numericalPrecisionPolicy())

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """Return a custom label, field name or one-based row number."""
        if orientation == Qt.Horizontal and 0 <= section < len(self._columns):
            if (section, role) in self._headers:
                return self._headers[section, role]
            if role == Qt.DisplayRole:
                if (section, Qt.EditRole) in self._headers:
                    return self._headers[section, Qt.EditRole]
                column = self._columns[section]
                return self._schema.fieldName(column) if column is not None else section + 1
        if orientation == Qt.Vertical and role == Qt.DisplayRole and 0 <= section < _virtual(self, "rowCount")():
            return section + 1
        return None

    def setHeaderData(self, section, orientation, value, role=Qt.EditRole):
        """Assign header role data for a result column."""
        if orientation != Qt.Horizontal or not 0 <= section < _virtual(self, "columnCount")():
            return False
        self._headers[section, role] = value
        _signal(self, "headerDataChanged").emit(orientation, section, section)
        return True

    def setQuery(self, query, db=None):
        """Replace the model contents using SQL text or an active query."""
        query = QSqlQuery(query, db) if isinstance(query, str) else QSqlQuery(query)
        type(self).beginResetModel(self)
        self._install_query(query)
        type(self).endResetModel(self)
        type(self).queryChange(self)

    def _install_query(self, query, schema=None):
        self._query = query
        self._rows.clear()
        self._fetched = 0
        self._error = query.lastError()
        self._more = False
        self._schema = query.record() if schema is None else schema
        self._columns = list(range(self._schema.count()))
        if query.isForwardOnly():
            self._error = QSqlError("Forward-only queries cannot be used in a data model",
                                    "", QSqlError.ConnectionError)
            return
        self._more = query.isActive() and query.isSelect()
        self._rows.extend(self._read_batch(256))

    def _read_batch(self, count):
        if not self._more:
            return []
        result = self._query.result()
        if not result.isActive():
            self._more = False
            self._error = result.lastError()
            return []
        end = self._fetched + count
        self._query.seek(end - 1)
        rows = result._rows[self._fetched:end]
        self._fetched += len(rows)
        self._more = len(rows) == count
        if result.lastError().isValid():
            self._error = result.lastError()
        return rows

    def query(self):
        """Return a query handle sharing the model's result."""
        return QSqlQuery(self._query)

    def queryChange(self):
        """Allow subclasses to react when the underlying query changes."""

    def canFetchMore(self, parent=_ROOT):
        """Return whether more result rows can be read."""
        return not parent.isValid() and self._more

    def fetchMore(self, parent=_ROOT):
        """Read the next batch and emit row insertion signals."""
        if parent.isValid():
            return
        rows = self._read_batch(255)
        if rows:
            first = len(self._rows)
            type(self).beginInsertRows(self, _ROOT, first, first + len(rows) - 1)
            self._rows.extend(rows)
            type(self).endInsertRows(self)

    def record(self, row=-1):
        """Return the result schema or the fields of a fetched row."""
        record = QSqlRecord()
        for section, column in enumerate(self._columns):
            field = QSqlField() if column is None else self._schema.field(column)
            if row >= 0:
                field.setValue(_virtual(self, "data")(_virtual(self, "index")(row, section), Qt.EditRole))
            record.append(field)
        return record

    def indexInQuery(self, item):
        """Map a model index to its result column."""
        if not self._valid(item):
            return QModelIndex()
        column = self._columns[item.column()]
        return type(self).createIndex(self, item.row(), column) if column is not None else QModelIndex()

    def insertColumns(self, column, count, parent=_ROOT):
        """Insert synthetic empty columns into the model."""
        if parent.isValid() or count <= 0 or not 0 <= column <= len(self._columns):
            return False
        type(self).beginInsertColumns(self, _ROOT, column, column + count - 1)
        self._columns[column:column] = [None] * count
        self._headers = {(pos + count if pos >= column else pos, role): value
                         for (pos, role), value in self._headers.items()}
        type(self).endInsertColumns(self)
        return True

    def removeColumns(self, column, count, parent=_ROOT):
        """Remove columns from the model's result projection."""
        if parent.isValid() or count <= 0 or column < 0 or column + count > len(self._columns):
            return False
        type(self).beginRemoveColumns(self, _ROOT, column, column + count - 1)
        del self._columns[column:column + count]
        self._headers = {(pos - count if pos >= column + count else pos, role): value
                         for (pos, role), value in self._headers.items()
                         if not column <= pos < column + count}
        type(self).endRemoveColumns(self)
        return True

    def lastError(self):
        """Return the latest error seen by this model."""
        return QSqlError(self._error)

    def setLastError(self, error):
        """Store an error reported by a model subclass."""
        self._error = QSqlError(error)

    def _clear(self):
        self._query = QSqlQuery()
        self._schema = QSqlRecord()
        self._error = QSqlError()
        self._rows.clear()
        self._columns.clear()
        self._headers.clear()
        self._fetched = 0
        self._more = False

    def clear(self):
        """Reset to an empty model and release the query."""
        type(self).beginResetModel(self)
        self._clear()
        type(self).endResetModel(self)

    def _destroy(self):
        self._query = None
        super()._destroy()


@dataclass
class _Edit:
    operation: str
    record: QSqlRecord


@_enum_aliases
class QSqlTableModel(QSqlQueryModel):
    """Read and edit one SQLite table using a configurable submission strategy."""

    class EditStrategy(IntEnum):
        """Choose when staged edits are written to the database."""

        OnFieldChange, OnRowChange, OnManualSubmit = range(3)

    primeInsert = Signal(int, QSqlRecord)
    beforeInsert = Signal(QSqlRecord)
    beforeUpdate = Signal(int, QSqlRecord)
    beforeDelete = Signal(int)

    def __init__(self, parent=None, db=None):
        super().__init__(parent)
        self._db = QSqlDatabase.database(open=False) if db is None or not db.isValid() else QSqlDatabase(db)
        self._table = self._filter = ""
        self._sort_column, self._sort_order = -1, Qt.AscendingOrder
        self._strategy = self.OnRowChange
        self._primary = QSqlIndex()
        self._table_schema = QSqlRecord()
        self._edits = {}
        self._selected = False
        self._projection = None
        self._writing = False

    def database(self):
        """Return the database handle used by the model."""
        return QSqlDatabase(self._db)

    def tableName(self):
        """Return the selected table name."""
        return self._table

    def _clear_table(self):
        self._clear()
        self._edits.clear()
        self._table = self._filter = ""
        self._sort_column, self._sort_order = -1, Qt.AscendingOrder
        self._selected = False
        self._primary = QSqlIndex()
        self._table_schema = QSqlRecord()
        self._projection = None

    def clear(self):
        """Discard edits, configuration and query results."""
        type(self).beginResetModel(self)
        self._clear_table()
        type(self).endResetModel(self)

    def setTable(self, tableName):
        """Read schema metadata without selecting table rows."""
        type(self).beginResetModel(self)
        self._clear_table()
        self._table = tableName
        self._table_schema = self._db.record(tableName)
        self._schema = QSqlRecord(self._table_schema)
        self._columns = list(range(self._schema.count()))
        self._primary = self._db.primaryIndex(tableName)
        if self._schema.isEmpty() and tableName:
            self._error = QSqlError(f"Unable to find table {tableName}", "", QSqlError.StatementError)
        type(self).endResetModel(self)

    def fieldIndex(self, fieldName):
        """Return the model column corresponding to a table field."""
        field = self._table_schema.indexOf(fieldName)
        return self._columns.index(field) if field in self._columns else -1

    def primaryKey(self):
        """Return a copy of the table's primary index."""
        return QSqlIndex(self._primary)

    def setPrimaryKey(self, key):
        """Override the key used to locate rows for updates."""
        self._primary = QSqlIndex(key)

    def filter(self):
        """Return the WHERE expression."""
        return self._filter

    def setFilter(self, filter):
        """Set a WHERE expression and reselect if already populated."""
        self._filter = filter
        if self._selected:
            type(self).select(self)

    def setSort(self, column, order):
        """Set the SQL sort column and direction for the next select."""
        self._sort_column, self._sort_order = column, order

    def sort(self, column, order=Qt.AscendingOrder):
        """Set the sort order and reselect table rows."""
        type(self).setSort(self, column, order)
        type(self).select(self)

    def _table_sql(self):
        return self._db.driver().escapeIdentifier(self._table, QSqlDriver.TableName)

    def _field_sql(self, column):
        return self._db.driver().escapeIdentifier(self._table_schema.fieldName(column), QSqlDriver.FieldName)

    def orderByClause(self):
        """Return the ORDER BY clause for the configured column."""
        if not 0 <= self._sort_column < len(self._columns):
            return ""
        column = self._columns[self._sort_column]
        if column is None:
            return ""
        direction = "DESC" if self._sort_order == Qt.DescendingOrder else "ASC"
        return f"ORDER BY {self._table_sql()}.{self._field_sql(column)} {direction}"

    def _select_sql(self, condition="", *, only_row=False):
        fields = ", ".join(self._field_sql(i) for i in range(self._table_schema.count()))
        query = f"SELECT {fields} FROM {self._table_sql()}"
        where = condition if only_row else self._filter
        if where:
            query += f" WHERE {where}"
        if not only_row and (order := type(self).orderByClause(self)):
            query += f" {order}"
        return query

    def selectStatement(self):
        """Return the current SELECT statement."""
        return self._select_sql() if self._table and not self._table_schema.isEmpty() else ""

    def select(self):
        """Select database rows, discarding all staged edits."""
        statement = type(self).selectStatement(self)
        if not statement:
            return False
        type(self).beginResetModel(self)
        self._edits.clear()
        query = QSqlQuery(statement, self._db)
        self._install_query(query)
        if self._projection is not None:
            self._columns = self._projection.copy()
        self._selected = query.isActive()
        type(self).endResetModel(self)
        return self._selected

    def editStrategy(self):
        """Return the model's submission strategy."""
        return self._strategy

    def setEditStrategy(self, strategy):
        """Discard staged edits and switch submission strategy."""
        strategy = self.EditStrategy(strategy)
        type(self).revertAll(self)
        self._strategy = strategy

    def _display(self, row, column, edit, role):
        raw = self._rows[row]
        if edit is not None and edit.operation != "delete":
            return edit.record.value(column)
        return None if raw is _DELETED or raw is None else _value(raw[column])

    def data(self, index, role=Qt.DisplayRole):
        """Return the staged value or the original table value."""
        if role not in _ROLES or not self._valid(index):
            return None
        row, column = index.row(), self._columns[index.column()]
        if column is None:
            return None
        return self._display(row, column, self._edits.get(row), role)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """Show an insertion or deletion marker beside affected rows."""
        if orientation == Qt.Vertical and role == Qt.DisplayRole and 0 <= section < _virtual(self, "rowCount")():
            edit = self._edits.get(section)
            if edit is not None and edit.operation == "insert":
                return "*"
            if self._rows[section] is _DELETED or edit is not None and edit.operation == "delete":
                return "!"
        return super().headerData(section, orientation, role)

    def flags(self, index):
        """Expose editability for available table cells."""
        flags = super().flags(index)
        if not self._valid(index) or self._columns[index.column()] is None:
            return flags
        row = index.row()
        edit = self._edits.get(row)
        if self._rows[row] is _DELETED or edit is not None and edit.operation == "delete":
            return flags
        if not self._row_editable(row, self._columns[index.column()]):
            return flags
        return flags | Qt.ItemIsEditable

    def _row_editable(self, row, column=None):
        if self._strategy == self.OnManualSubmit or not self._edits:
            return True
        edit = self._edits.get(row)
        if edit is None:
            return False
        return (self._strategy == self.OnRowChange or edit.operation == "insert"
                or column is None or edit.record.isGenerated(column))

    def _editable_record(self, row):
        record = QSqlRecord(self._table_schema)
        raw = self._rows[row]
        for column in range(record.count()):
            record.setGenerated(column, False)
            if raw is not None:
                record.setValue(column, _value(raw[column]))
        return record

    def setData(self, index, value, role=Qt.EditRole):
        """Stage a cell value and submit it immediately in field-change mode."""
        return self._set_data(index, value, role, submit=True)

    def _set_data(self, index, value, role, *, submit):
        if role != Qt.EditRole or self._writing or not self._valid(index):
            return False
        row, column = index.row(), self._columns[index.column()]
        if column is None or self._rows[row] is _DELETED or not self._row_editable(row, column if submit else None):
            return False
        edit = self._edits.get(row)
        if edit is not None and edit.operation == "delete":
            return False
        if edit is None:
            edit = _Edit("update", self._editable_record(row))
        old = edit.record.value(column)
        if isinstance(value, QVariant):
            value = None if value.isNull() else value.value()
        if edit.operation != "insert" and old == value:
            return True
        edit.record.setValue(column, value)
        edit.record.setGenerated(column, True)
        self._edits[row] = edit
        _signal(self, "dataChanged").emit(index, index)
        if submit and self._strategy == self.OnFieldChange and edit.operation != "insert":
            return self._submit_row(row)
        return True

    def insertRows(self, row, count, parent=_ROOT):
        """Insert staged rows and emit primeInsert for each record."""
        if (parent.isValid() or self._writing or self._table_schema.isEmpty()
                or not 0 <= row <= len(self._rows) or count <= 0):
            return False
        if self._strategy != self.OnManualSubmit and (self._edits or count != 1):
            return False
        self._writing = True
        try:
            type(self).beginInsertRows(self, _ROOT, row, row + count - 1)
            self._edits = {pos + count if pos >= row else pos: edit for pos, edit in self._edits.items()}
            self._rows[row:row] = [None] * count
            for pos in range(row, row + count):
                record = QSqlRecord(self._table_schema)
                for i in range(record.count()):
                    record.setGenerated(i, False)
                _signal(self, "primeInsert").emit(pos, record)
                self._edits[pos] = _Edit("insert", record)
            type(self).endInsertRows(self)
        finally:
            self._writing = False
        return True

    def insertRecord(self, row, record):
        """Insert a record at an offset, or append if the offset is negative."""
        if row < 0:
            row = _virtual(self, "rowCount")()
        if not _virtual(self, "insertRows")(row, 1):
            return False
        if type(self).setRecord(self, row, record):
            return True
        type(self).revertRow(self, row)
        return False

    def setRecord(self, row, record):
        """Apply named fields from a record and submit in non-manual modes."""
        if self._writing or not 0 <= row < len(self._rows) or not self._row_editable(row):
            return False
        columns = [type(self).fieldIndex(self, field.name()) for field in record._fields]
        if -1 in columns:
            return False
        for i, column in enumerate(columns):
            if not self._set_data(_virtual(self, "index")(row, column), record.value(i), Qt.EditRole, submit=False):
                return False
            if row in self._edits:
                self._edits[row].record.setGenerated(self._columns[column], record.isGenerated(i))
        return self._strategy == self.OnManualSubmit or self._submit_row(row)

    def _remove_insert(self, row):
        type(self).beginRemoveRows(self, _ROOT, row, row)
        del self._rows[row]
        del self._edits[row]
        self._edits = {pos - (pos > row): edit for pos, edit in self._edits.items()}
        type(self).endRemoveRows(self)

    def removeRows(self, row, count, parent=_ROOT):
        """Stage row deletions or write them immediately in non-manual modes."""
        if parent.isValid() or self._writing or count <= 0 or row < 0 or row + count > len(self._rows):
            return False
        if self._strategy != self.OnManualSubmit and (count != 1 or not self._row_editable(row)):
            return False
        complete = True
        for pos in range(row + count - 1, row - 1, -1):
            if self._rows[pos] is _DELETED:
                complete = False
                continue
            edit = self._edits.get(pos)
            if edit is not None and edit.operation == "insert":
                self._remove_insert(pos)
                continue
            self._edits[pos] = _Edit("delete", self._editable_record(pos))
            if self._strategy == self.OnManualSubmit:
                _signal(self, "headerDataChanged").emit(Qt.Vertical, pos, pos)
            else:
                complete = self._submit_row(pos) and complete
        return complete

    def removeColumns(self, column, count, parent=_ROOT):
        """Remove columns from the visible table projection."""
        if parent.isValid() or count <= 0 or column < 0 or column + count > len(self._columns):
            return False
        self._projection = self._columns[:column] + self._columns[column + count:]
        if self._selected:
            return type(self).select(self)
        return super().removeColumns(column, count, parent)

    def isDirty(self, index=None):
        """Check for staged edits globally or at an index."""
        if index is None:
            return bool(self._edits)
        if not self._valid(index):
            return False
        edit = self._edits.get(index.row())
        column = self._columns[index.column()]
        return edit is not None and (edit.operation != "update" or column is not None
                                     and edit.record.isGenerated(column))

    def _changed_row(self, row):
        if _virtual(self, "columnCount")():
            _signal(self, "dataChanged").emit(_virtual(self, "index")(row, 0), _virtual(self, "index")(row, _virtual(self, "columnCount")() - 1))

    def revertRow(self, row):
        """Discard staged changes for a single row."""
        if self._writing:
            return
        edit = self._edits.get(row)
        if edit is not None:
            if edit.operation == "insert":
                self._remove_insert(row)
            else:
                del self._edits[row]
                self._changed_row(row)

    def revertAll(self):
        """Discard all staged insertions, updates and deletions."""
        for row in sorted(self._edits, reverse=True):
            type(self).revertRow(self, row)

    def revert(self):
        """Revert staged edits unless manual submission is enabled."""
        if self._strategy != self.OnManualSubmit:
            type(self).revertAll(self)

    def submit(self):
        """Submit the active edit unless manual submission is enabled."""
        return self._strategy == self.OnManualSubmit or type(self).submitAll(self)

    def submitAll(self):
        """Write staged edits in row order, leaving failed edits available."""
        if self._writing:
            return False
        for row in sorted(self._edits):
            if not self._submit_row(row):
                return False
        return self._strategy != self.OnManualSubmit or type(self).select(self)

    def primaryValues(self, row):
        """Return the original values used to identify a database row."""
        schema = self._primary if not self._primary.isEmpty() else self._table_schema
        record = QSqlRecord(schema)
        raw = self._rows[row] if 0 <= row < len(self._rows) else None
        for i, field in enumerate(record._fields):
            if raw is not None and raw is not _DELETED:
                column = self._table_schema.indexOf(field.name())
                if column >= 0:
                    record.setValue(i, _value(raw[column]))
            record.setGenerated(i, True)
        return record

    def _where(self, record):
        driver = self._db.driver()
        clause = driver.sqlStatement(driver.WhereStatement, self._table, record, True)
        return clause.removeprefix("WHERE "), [f.value() for f in record._fields if f.isGenerated() and not f.isNull()]

    def _write(self, sql, values):
        query = QSqlQuery(self._db)
        if query.prepare(sql):
            for value in values:
                query.addBindValue(value)
            query.exec()
        self._error = query.lastError()
        return query

    @staticmethod
    def _values(record):
        return [field.value() for field in record._fields if field.isGenerated()]

    def insertRowIntoTable(self, values):
        """Emit beforeInsert and write the staged record."""
        _signal(self, "beforeInsert").emit(values)
        driver = self._db.driver()
        sql = driver.sqlStatement(driver.InsertStatement, self._table, values, True)
        if not sql:
            self._error = QSqlError("No Fields to update", "", QSqlError.StatementError)
            return False
        query = self._write(sql, self._values(values))
        self._last_write_id = query.lastInsertId()
        return query.isActive()

    def updateRowInTable(self, row, values):
        """Emit beforeUpdate and write generated fields to the original row."""
        _signal(self, "beforeUpdate").emit(row, values)
        driver = self._db.driver()
        sql = driver.sqlStatement(driver.UpdateStatement, self._table, values, True)
        if not sql:
            return True
        where, bindings = self._where(type(self).primaryValues(self, row))
        return self._write(f"{sql} WHERE {where}", self._values(values) + bindings).isActive()

    def deleteRowFromTable(self, row):
        """Emit beforeDelete and delete the original database row."""
        _signal(self, "beforeDelete").emit(row)
        where, bindings = self._where(type(self).primaryValues(self, row))
        return self._write(f"DELETE FROM {self._table_sql()} WHERE {where}", bindings).isActive()

    def _submit_row(self, row):
        edit = self._edits.get(row)
        if edit is None:
            return True
        self._writing = True
        try:
            values = QSqlRecord(edit.record)
            if edit.operation == "insert":
                ok = type(self).insertRowIntoTable(self, values)
            elif edit.operation == "update":
                ok = type(self).updateRowInTable(self, row, values)
            else:
                ok = type(self).deleteRowFromTable(self, row)
            if not ok:
                return False
            del self._edits[row]
            if edit.operation == "delete":
                self._rows[row] = _DELETED
            else:
                identity = type(self).primaryValues(self, row)
                for field in identity._fields:
                    name = field.name()
                    if values.isGenerated(name):
                        field.setValue(values.value(name))
                    elif edit.operation == "insert" and field.isAutoValue():
                        field.setValue(getattr(self, "_last_write_id", None))
                rowid = getattr(self, "_last_write_id", None)
                if edit.operation == "insert" and identity.count() == self._table_schema.count() and self._primary.isEmpty() and rowid is not None:
                    self._reload_row(row, f"{self._table_sql()}.rowid = ?", [rowid])
                else:
                    self._reload_row(row, *self._where(identity))
            if self._strategy != self.OnManualSubmit:
                _signal(self, "headerDataChanged").emit(Qt.Vertical, row, row)
                self._changed_row(row)
            return True
        finally:
            self._writing = False

    def _reload_row(self, row, where, values):
        query = self._write(self._select_sql(where, only_row=True), values)
        if query.next():
            self._rows[row] = query.result()._raw()
            return True
        self._rows[row] = _DELETED
        return query.isActive()

    def selectRow(self, row):
        """Reload one row by key without discarding other rows' changes."""
        if not 0 <= row < len(self._rows) or self._rows[row] in (None, _DELETED):
            return False
        if not self._reload_row(row, *self._where(type(self).primaryValues(self, row))):
            return False
        self._edits.pop(row, None)
        _signal(self, "headerDataChanged").emit(Qt.Vertical, row, row)
        self._changed_row(row)
        return True
