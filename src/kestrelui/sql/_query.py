"""Prepared SQLite statements and scrollable query results."""

from copy import copy
from datetime import date, datetime, time
from enum import IntEnum
import re
import sqlite3

from kestrelui.core import QByteArray, QDate, QDateTime, QTime, Qt, QVariant, qWarning

from ._database import QSqlDatabase, _IDENTIFIER, _declared_type, _quote, _sqlite_error, _table_parts, _unquote
from ._values import QSql, QSqlError, QSqlField, QSqlRecord, _enum_aliases


_TOKENS = re.compile(
    r"""--[^\n]*|/\*[\s\S]*?(?:\*/|$)|'(?:[^']|'')*'|"(?:[^"]|"")*"|`(?:[^`]|``)*`|\[[^\]]*\]"""
    r"|[:@$][\w]+|\?\d*"
)
_SOURCE = re.compile(rf"\b(?:FROM|JOIN|UPDATE|INTO)\s+({_IDENTIFIER}(?:\s*\.\s*{_IDENTIFIER})?)", re.I)
_SELECT = re.compile(r"^\s*SELECT\s+(.*?)\s+FROM\b", re.I | re.S)
_ALIAS = re.compile(rf"\s*(?:{_IDENTIFIER}\.)?({_IDENTIFIER})\s+(?:AS\s+)?({_IDENTIFIER})\s*$", re.I)


def _detach(value):
    if isinstance(value, QByteArray):
        return QByteArray(value)
    if isinstance(value, memoryview):
        return bytes(value)
    if isinstance(value, (tuple, list)):
        return type(value)(_detach(item) for item in value)
    return copy(value)


def _parameter(value):
    if isinstance(value, QVariant):
        return None if value.isNull() else _parameter(value.value())
    if isinstance(value, (QByteArray, bytearray, memoryview)):
        return bytes(value)
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (QDateTime, QTime)):
        return value.toString(Qt.ISODateWithMs) if value.isValid() else None
    if isinstance(value, QDate):
        return value.toString(Qt.ISODate) if value.isValid() else None
    if isinstance(value, (datetime, time)):
        return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    return value


def _value(value, policy=QSql.LowPrecisionDouble):
    if isinstance(value, bytes):
        return QByteArray(value)
    if isinstance(value, float) and policy in {QSql.LowPrecisionInt32, QSql.LowPrecisionInt64}:
        # SQLite's integer accessor clamps the real to int64 before an
        # int32 read narrows it. Stored INTEGER values keep their width.
        if value >= 2**63:
            integer = 2**63 - 1
        elif value < -(2**63):
            integer = -(2**63)
        else:
            integer = int(value)
        if policy == QSql.LowPrecisionInt32:
            return (integer + 2**31) % 2**32 - 2**31
        return integer
    return value


def _positional_name(index):
    digits = []
    while index:
        digits.append(chr(ord("a") + (index & 15)))
        index >>= 4
    return ":" + chr(ord("a") + len(digits)) + "".join(reversed(digits))


class _Parameters:
    """Keep SQLite slot numbers distinct from the query's public bind names."""

    def __init__(self, sql):
        self.count = 0
        self.names = {}
        self.labels = {}
        self._anonymous = 0
        display, execution = [], []
        end = 0
        for match in _TOKENS.finditer(sql):
            gap = sql[end:match.start()]
            token, statement_token = self._token(match.group())
            display.extend((gap, token))
            execution.extend((gap, statement_token))
            end = match.end()
        self.display_sql = "".join((*display, sql[end:]))
        self.execution_sql = "".join((*execution, sql[end:]))

    def _token(self, token):
        if token[0] == "?":
            slot = int(token[1:]) - 1 if len(token) > 1 else self.count
            name = _positional_name(self._anonymous)
            self._anonymous += 1
            self.labels[slot] = name
            self.count = max(self.count, slot + 1)
            return name + token[1:], f"?{slot + 1}"
        if token[0] in ":@$":
            if token not in self.names:
                self.names[token] = self.count
                self.labels[self.count] = token if token.startswith(":") else _positional_name(self.count)
                self.count += 1
            return token, f"?{self.names[token] + 1}"
        return token, token


def _result_record(cursor, first_row, connection, sql):
    sources = {}
    for match in _SOURCE.finditer(sql):
        schema, table = _table_parts(match[1])
        source = f"{_quote(schema)}." if schema else ""
        try:
            for _, name, declaration, *_ in connection.execute(f"PRAGMA {source}table_info({_quote(table)})"):
                sources.setdefault(name.casefold(), (table, declaration))
        except sqlite3.Error:
            continue
    aliases = {}
    selection = _SELECT.match(sql)
    if selection is not None:
        for expression in selection[1].split(","):
            alias = _ALIAS.fullmatch(expression)
            if alias:
                aliases[_unquote(alias[2]).casefold()] = _unquote(alias[1]).casefold()
    record = QSqlRecord()
    for index, (name, *_) in enumerate(cursor.description):
        table, declaration = sources.get(aliases.get(name.casefold(), name.casefold()), ("", ""))
        raw = first_row[index] if first_row is not None else None
        if table:
            variant = _declared_type(declaration)
        elif isinstance(raw, int):
            variant = QVariant.Int
        else:
            variant = QVariant(_value(raw)).type()
        field = QSqlField(name, variant, table)
        if first_row is not None:
            field.setSqlType({int: 1, float: 2, str: 3, bytes: 4}.get(type(raw), 5))
        record.append(field)
    return record


@_enum_aliases
class QSqlResult:
    """Cursor storage exposed by QSqlQuery, with SQLite result operations."""

    class BindingSyntax(IntEnum):
        """Whether the latest binding used a position or a name."""

        PositionalBinding, NamedBinding = range(2)

    def __init__(self, driver):
        """Create an empty result associated with a driver."""
        self._driver = driver
        self._precision = driver.numericalPrecisionPolicy()
        self._forward = False
        self.clear()

    def clear(self):
        """Reset the result and bindings."""
        self._release()
        self._last_sql = self._executed = ""
        self._prepared = False
        self._parameters = _Parameters("")
        self._bindings = {}
        self._binding_types = {}
        self._bind_position = 0
        self._binding_syntax = self.PositionalBinding
        self._error = QSqlError()

    def _release(self):
        cursor = getattr(self, "_cursor", None)
        if cursor is not None:
            try:
                cursor.close()
            except sqlite3.Error:
                pass
        self._cursor = None
        self._generation = -1
        self._record = QSqlRecord()
        self._active = self._select = False
        self._at = QSql.BeforeFirstRow
        self._rows = []
        self._current = None
        self._seen = 0
        self._done = True

    def _finish(self):
        select = self._select
        self._release()
        self._select = select

    def driver(self):
        """Return the driver owning this result."""
        return self._driver

    def _connection(self):
        state = self._driver._state
        if state is not None and not state._check_thread():
            self._error = self._driver.lastError()
            return None
        if state is None or not state._valid or state._connection is None:
            qWarning("QSqlQuery::exec: database not open")
            self._error = self._driver.lastError()
            if not self._error.isValid() or self._error.driverText() == "Driver not loaded":
                self._error = QSqlError("Driver not loaded", "Driver not loaded", QSqlError.StatementError)
            return None
        return state._connection

    def prepare(self, query):
        """Set a statement and check its syntax without executing it."""
        self.clear()
        self._last_sql = query
        self._parameters = _Parameters(query)
        self._executed = self._parameters.display_sql
        connection = self._connection()
        if connection is None:
            return False
        if not query.strip():
            return False
        sql = self._parameters.execution_sql
        first_token = re.match(r"(?:\s|--[^\n]*|/\*[\s\S]*?\*/)*([a-z]+)", sql, re.I)
        keyword = first_token[1].upper() if first_token else ""
        # SQLite applies several PRAGMA settings while compiling, even under
        # EXPLAIN. Defer their validation so prepare() cannot change settings.
        if keyword == "PRAGMA":
            self._prepared = True
            return True
        statement = sql if re.match(r"\s*EXPLAIN\b", sql, re.I) else "EXPLAIN " + sql
        try:
            # Check SQLite's real parsing and name resolution using dummy binds.
            if self._parameters.count > connection.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER):
                raise sqlite3.OperationalError("variable number out of range")
            connection.execute(statement, (None,) * self._parameters.count).close()
        except (sqlite3.Error, ValueError) as error:
            self._error = _sqlite_error(error)
            return False
        self._prepared = True
        return True

    savePrepare = prepare

    def reset(self, query):
        """Execute a statement directly with no parameter bindings."""
        executed = self._executed
        self.clear()
        query = query.strip()
        self._last_sql = query
        self._executed = executed
        return self._execute(query, (), query)

    def _execute(self, sql, parameters, display_sql):
        connection = self._connection()
        if connection is None:
            return False
        if not sql.strip():
            qWarning("QSqlQuery::exec: empty query")
            return False
        cursor = connection.cursor()
        try:
            cursor.execute(sql, parameters)
            first = cursor.fetchone() if cursor.description is not None else None
        except (sqlite3.Error, TypeError, OverflowError, ValueError) as error:
            cursor.close()
            if isinstance(error, sqlite3.ProgrammingError) and "bindings" in str(error):
                self._error = QSqlError("Parameter count mismatch", "", QSqlError.StatementError)
            else:
                self._error = _sqlite_error(error)
            if self._error.type() == QSqlError.ConnectionError:
                self._at = QSql.AfterLastRow
            return False
        self._cursor = cursor
        self._generation = self._driver._state._generation
        self._active = True
        self._select = cursor.description is not None
        self._done = first is None
        self._at = QSql.AfterLastRow if self._done else QSql.BeforeFirstRow
        if self._select:
            self._record = _result_record(cursor, first, connection, sql)
            if first is not None:
                self._store(first)
        self._executed = display_sql
        return True

    def _prepared_values(self):
        return tuple(_parameter(self._bindings.get(i)) for i in range(self._parameters.count))

    def exec(self):
        """Execute the prepared statement with the current bindings."""
        self._release()
        self._bind_position = 0
        if not self._prepared and not self._bindings:
            return False
        self._error = QSqlError()
        count = max(self._bindings, default=-1) + 1
        named = self._parameters.count and len(self._parameters.names) == self._parameters.count
        if count > self._parameters.count or count < self._parameters.count and not named:
            self._error = QSqlError("Parameter count mismatch", "", QSqlError.StatementError)
            return False
        return self._execute(self._parameters.execution_sql, self._prepared_values(), self._last_sql)

    exec_ = exec

    def _bind_index(self, placeholder):
        if isinstance(placeholder, str):
            return self._parameters.names.get(placeholder, -1)
        return placeholder

    def bindValue(self, placeholder, value, paramType=QSql.In):
        """Bind a value by zero-based position or placeholder name."""
        self._binding_syntax = self.NamedBinding if isinstance(placeholder, str) else self.PositionalBinding
        index = self._bind_index(placeholder)
        if index >= 0:
            self._bindings[index] = _detach(value)
            self._binding_types[index] = QSql.ParamType(paramType)

    def addBindValue(self, value, paramType=QSql.In):
        """Bind the next positional value."""
        self.bindValue(self._bind_position, value, paramType)
        self._bind_position += 1

    def boundValue(self, placeholder):
        """Return the bound value for the name or position."""
        value = self._bindings.get(self._bind_index(placeholder))
        return _detach(value.value() if isinstance(value, QVariant) else value)

    def boundValues(self):
        """Return the result's bound values in positional order."""
        return [self.boundValue(i) for i in range(self.boundValueCount())]

    def boundValueName(self, index):
        """Return the public name of a bound slot."""
        return self._parameters.labels.get(index, _positional_name(index)) if index >= 0 else ""

    def boundValueCount(self):
        """Return the number of bound slots."""
        return max(self._bindings, default=-1) + 1

    def bindValueType(self, index):
        """Return the parameter flags for a bound slot."""
        return self._binding_types.get(self._bind_index(index), QSql.In)

    def bindingSyntax(self):
        """Return the most recently used binding syntax."""
        return self._binding_syntax

    def hasOutValues(self):
        """Return whether a binding requests an output value."""
        return any(flags & QSql.Out for flags in self._binding_types.values())

    def _store(self, row):
        if not self._forward:
            self._rows.append(row)
        self._current = row
        self._seen += 1

    def _take(self, size):
        if size <= 0 or self._done:
            return []
        try:
            rows = self._cursor.fetchmany(size)
        except sqlite3.Error as error:
            self._error = _sqlite_error(error, stage="fetch")
            rows = []
        if len(rows) < size:
            self._done = True
        if rows:
            if not self._forward:
                self._rows.extend(rows)
            self._seen += len(rows)
            self._current = rows[-1]
        return rows

    def fetch(self, index):
        """Position at a row, reading additional SQLite results as necessary."""
        if not self.isActive() or not self._select:
            return False
        if self._forward and (index < self._at or index < self._seen - 1):
            qWarning("QSqlQuery::seek: cannot seek backwards in a forward only query")
            return False
        if index < 0:
            self._at = QSql.BeforeFirstRow
            return False
        while index >= self._seen and not self._done:
            self._take(min(index - self._seen + 1, 256))
        self._at = index if index < self._seen else QSql.AfterLastRow
        return self._at >= 0

    def fetchNext(self):
        """Advance to the next row."""
        return self._at != QSql.AfterLastRow and self.fetch(self._at + 1)

    def fetchPrevious(self):
        """Move to the previous cached row."""
        if self._at == QSql.BeforeFirstRow or self._forward and self._at == QSql.AfterLastRow:
            return False
        return self.fetch(self._seen - 1 if self._at == QSql.AfterLastRow else self._at - 1)

    def fetchFirst(self):
        """Move to the first row."""
        return not (self._forward and self._at >= 0) and self.fetch(0)

    def fetchLast(self):
        """Drain the cursor and move to the last row."""
        if not self.isActive() or not self._select or self._forward and self._at == QSql.AfterLastRow:
            return False
        while not self._done:
            self._take(256)
        return self.fetch(self._seen - 1) if self._seen else False

    def _raw(self):
        return self._current if self._forward else self._rows[self._at]

    def data(self, i):
        """Return a column value at the current position."""
        if not self.isValid() or not 0 <= i < self._record.count():
            return None
        return _value(self._raw()[i], self._precision)

    def isNull(self, i):
        """Return whether the column value is absent or NULL."""
        return self.data(i) is None

    def record(self):
        """Return a detached record for the current row or result schema."""
        if not self.isActive() or not self._select:
            return QSqlRecord()
        record = QSqlRecord(self._record)
        if self.isValid():
            for i, value in enumerate(self._raw()):
                record.setValue(i, _value(value, self._precision))
        return record

    def at(self):
        """Return the current row position or an out-of-range marker."""
        return self._at

    def setAt(self, index):
        """Set the position stored by a custom result."""
        self._at = index

    def isValid(self):
        """Return whether the result is positioned on a row."""
        return self.isActive() and 0 <= self._at < self._seen

    def isActive(self):
        """Return whether this result belongs to the open connection."""
        state = self._driver._state
        if state is not None:
            if not state._check_thread():
                self._error = self._driver.lastError()
                return False
            return self._active and state._generation == self._generation
        return self._active

    def setActive(self, active):
        """Set the activity flag for a custom result."""
        self._active = bool(active)

    def isSelect(self):
        """Return whether execution produced columns."""
        return self._select

    def setSelect(self, select):
        """Set the select flag for a custom result."""
        self._select = bool(select)

    def isForwardOnly(self):
        """Return whether backwards navigation is disabled."""
        return self._forward

    def setForwardOnly(self, forward):
        """Choose streaming navigation before executing a statement."""
        if not self._active:
            self._forward = bool(forward)

    def lastQuery(self):
        """Return the last submitted SQL text."""
        return self._last_sql

    def setQuery(self, query):
        """Set the last query text for a custom result."""
        self._last_sql = query

    def executedQuery(self):
        """Return the executed or prepared statement."""
        return self._executed

    def lastError(self):
        """Return the last query failure."""
        return QSqlError(self._error)

    def setLastError(self, error):
        """Set the result error for a custom driver."""
        self._error = QSqlError(error)

    def size(self):
        """Return -1 because SQLite has no advance row count."""
        return -1

    def lastInsertId(self):
        """Return the connection's most recently inserted SQLite rowid."""
        if not self.isActive():
            return None
        connection = self._driver._state._connection
        return connection.execute("SELECT last_insert_rowid()").fetchone()[0] or None

    def numRowsAffected(self):
        """Return SQLite's most recent change count or -1 for an inactive result."""
        if not self.isActive():
            return -1
        connection = self._driver._state._connection
        return connection.execute("SELECT changes()").fetchone()[0]

    def handle(self):
        """Return an invalid variant because native statement handles are private."""
        return QVariant()


@_enum_aliases
class QSqlQuery:
    """Execute SQL and navigate or bind a result."""

    class BatchExecutionMode(IntEnum):
        """Interpret each bound sequence as a column in a batch."""

        ValuesAsRows, ValuesAsColumns = range(2)

    def __init__(self, query=None, db=None):
        """Start with a database, a statement, or an existing shared result."""
        if isinstance(query, QSqlQuery):
            self._result = query._result
            return
        if isinstance(query, QSqlResult):
            self._result = query
            return
        if isinstance(query, QSqlDatabase):
            db, query = query, None
        if db is None or not db.isValid() and not db.connectionName():
            db = QSqlDatabase.database(open=False)
        self._result = db.driver().createResult()
        if query:
            self.exec(query)

    def result(self):
        """Return the underlying query result."""
        return self._result

    def driver(self):
        """Return the driver used by this query."""
        return self._result.driver()

    def prepare(self, query):
        """Prepare a statement for repeated execution."""
        return self._result.prepare(query)

    def exec(self, query=None):
        """Execute a direct or previously prepared statement."""
        return self._result.exec() if query is None else self._result.reset(query)

    exec_ = exec

    def bindValue(self, placeholder, val, type=QSql.In):
        """Bind a value by position or name."""
        self._result.bindValue(placeholder, val, type)

    def addBindValue(self, val, type=QSql.In):
        """Append a positional binding."""
        self._result.addBindValue(val, type)

    def boundValue(self, placeholder):
        """Return a bound value by position or name."""
        return self._result.boundValue(placeholder)

    def boundValues(self):
        """Return a dictionary of public placeholder names to values."""
        result = self._result
        indices = set(range(result.boundValueCount()))
        indices.update(slot for name, slot in result._parameters.names.items() if name.startswith(":"))
        return {result.boundValueName(i): result.boundValue(i) for i in sorted(indices)}

    def execBatch(self, mode=BatchExecutionMode.ValuesAsRows):
        """Run one execution per element in the bound parameter sequences."""
        result = self._result
        values = result._bindings.copy()
        result._bind_position = 0
        try:
            if not result._prepared or set(values) != set(range(result._parameters.count)) or not values:
                raise ValueError
            parameters = [values[i] for i in range(len(values))]
            if not all(isinstance(sequence, (list, tuple)) for sequence in parameters):
                raise ValueError
            if len({len(sequence) for sequence in parameters}) != 1:
                raise ValueError
        except ValueError:
            result._error = QSqlError("Parameter count mismatch", "", QSqlError.StatementError)
            return False
        try:
            for row in zip(*parameters):
                result._bindings = dict(enumerate(row))
                if not result.exec():
                    return False
        finally:
            result._bindings = values
        return True

    def at(self):
        """Return the cursor position."""
        return self._result.at()

    def size(self):
        """Return -1 for SQLite results."""
        return self._result.size()

    def numRowsAffected(self):
        """Return the number of rows affected by the statement."""
        return self._result.numRowsAffected()

    def lastInsertId(self):
        """Return the latest inserted SQLite rowid, if any."""
        return self._result.lastInsertId()

    def isActive(self):
        """Return whether the statement executed and is still active."""
        return self._result.isActive()

    def isSelect(self):
        """Return whether the statement returns rows."""
        return self._result.isSelect()

    def isValid(self):
        """Return whether the cursor points to a result row."""
        return self._result.isValid()

    def isForwardOnly(self):
        """Return whether forward-only navigation is enabled."""
        return self._result.isForwardOnly()

    def setForwardOnly(self, forward):
        """Choose streaming navigation before executing SQL."""
        self._result.setForwardOnly(forward)

    def next(self):
        """Advance to the following row."""
        return self._result.fetchNext()

    def previous(self):
        """Move to the preceding row."""
        return self._result.fetchPrevious()

    def first(self):
        """Move to the first result row."""
        return self._result.fetchFirst()

    def last(self):
        """Move to the last result row."""
        return self._result.fetchLast()

    def seek(self, index, relative=False):
        """Position at an absolute row or relative offset."""
        result = self._result
        if relative:
            at = result.at()
            if at == QSql.AfterLastRow:
                if index >= 0:
                    return False
                index += result._seen
            else:
                index += at
        return result.fetch(index)

    def value(self, i):
        """Return a column from the current row by offset or name."""
        if isinstance(i, str):
            i = self._result._record.indexOf(i)
        return self._result.data(i)

    def isNull(self, field):
        """Return whether a named or numbered column has a NULL value."""
        return self.value(field) is None

    def record(self):
        """Return the current row and schema, or just the schema."""
        return self._result.record()

    def lastQuery(self):
        """Return the most recently submitted SQL text."""
        return self._result.lastQuery()

    def executedQuery(self):
        """Return the last executed or prepared statement text."""
        return self._result.executedQuery()

    def lastError(self):
        """Return the most recent query error."""
        return self._result.lastError()

    def finish(self):
        """Release result rows and the active statement, retaining bindings."""
        self._result._finish()

    def clear(self):
        """Replace this query's result with an empty one."""
        self._result = self.driver().createResult()

    def nextResult(self):
        """Return False because SQLite has no further result sets."""
        return False

    def numericalPrecisionPolicy(self):
        """Return the policy for numeric values in this query."""
        return self._result._precision

    def setNumericalPrecisionPolicy(self, policy):
        """Set the policy used when reading SQLite numeric values."""
        self._result._precision = QSql.NumericalPrecisionPolicy(policy)
