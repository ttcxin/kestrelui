"""Thread-owned SQLite connections and SQL driver metadata."""

from enum import IntEnum
import re
import sqlite3
from threading import RLock, current_thread
from urllib.parse import quote

from kestrelui.core import QObject, Signal, QVariant, qWarning

from ._values import QSql, QSqlError, QSqlField, QSqlIndex, QSqlRecord, _enum_aliases


def _quote(name):
    return '"' + name.replace('"', '""') + '"'


def _unquote(name):
    if name.startswith('"') and name.endswith('"'):
        return name[1:-1].replace('""', '"')
    if name.startswith("`") and name.endswith("`"):
        return name[1:-1].replace("``", "`")
    if name.startswith("[") and name.endswith("]"):
        return name[1:-1]
    return name


_IDENTIFIER = r'(?:"(?:[^"]|"")*"|`(?:[^`]|``)*`|\[[^\]]*\]|[\w$]+)'


def _table_parts(name):
    parts = re.findall(_IDENTIFIER, name)
    # Both the schema and table are independently quoted in a qualified name.
    if re.fullmatch(rf"{_IDENTIFIER}\s*\.\s*{_IDENTIFIER}", name):
        return tuple(map(_unquote, parts))
    return "", _unquote(name)


def _declared_type(declaration, *, table=False):
    name = declaration.strip().lower()
    if name in {"int", "integer"}:
        return QVariant.Int
    if name in {"double", "real", "float"} or name.startswith("numeric"):
        return QVariant.Double
    if name == "blob":
        return QVariant.ByteArray
    if name in {"bool", "boolean"}:
        return QVariant.Bool
    if not name and not table:
        return QVariant.Invalid
    return QVariant.String


def _sqlite_error(error, *, stage="execute"):
    code = getattr(error, "sqlite_errorcode", 1) & 255
    if stage == "open":
        return QSqlError("Error opening database", str(error), QSqlError.ConnectionError, str(code))
    transactions = {"begin": "begin", "commit": "commit", "rollback": "rollback"}
    if stage in transactions:
        return QSqlError(f"Unable to {transactions[stage]} transaction", str(error),
                         QSqlError.TransactionError, str(code))
    if isinstance(error, sqlite3.ProgrammingError) and "one statement" in str(error):
        return QSqlError("Unable to execute multiple statements at a time", "not an error",
                         QSqlError.StatementError, "21")
    if code in {5, 6, 8, 10, 13, 19} or stage == "fetch":
        return QSqlError("Unable to fetch row", str(error), QSqlError.ConnectionError, str(code))
    return QSqlError("Unable to execute statement", str(error), QSqlError.StatementError, str(code))


def _invalid_driver_error():
    return QSqlError("Driver not loaded", "Driver not loaded", QSqlError.ConnectionError)


@_enum_aliases
class QSqlDriver(QObject):
    """Describe a database driver's SQL and connection capabilities."""

    class DriverFeature(IntEnum):
        """Operations whose support can be queried."""

        (Transactions, QuerySize, BLOB, Unicode, PreparedQueries, NamedPlaceholders,
         PositionalPlaceholders, LastInsertId, BatchOperations, SimpleLocking,
         LowPrecisionNumbers, EventNotifications, FinishQuery, MultipleResultSets) = range(14)

    class StatementType(IntEnum):
        """Statements produced by sqlStatement."""

        WhereStatement, SelectStatement, UpdateStatement, InsertStatement, DeleteStatement = range(5)

    class IdentifierType(IntEnum):
        """Kind of identifier being quoted."""

        FieldName, TableName = range(2)

    class NotificationSource(IntEnum):
        """Origin of a database notification."""

        UnknownSource, SelfSource, OtherSource = range(3)

    class DbmsType(IntEnum):
        """Database engine family."""

        UnknownDbms, MSSqlServer, MySqlServer, PostgreSQL, Oracle, Sybase, SQLite, Interbase, DB2 = range(9)

    notification = Signal([str], [str, NotificationSource, object])

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = None
        self._error = QSqlError()
        self._opened = self._open_error = False
        self._precision = QSql.LowPrecisionDouble

    def isOpen(self):
        """Return whether the driver has an open connection."""
        if self._state is not None:
            return self._state._connection is not None
        return self._opened

    def isOpenError(self):
        """Return whether opening the driver failed."""
        return self._open_error

    def setOpen(self, opened):
        """Set the open state for a custom driver."""
        self._opened = bool(opened)

    def setOpenError(self, error):
        """Set the open-error state for a custom driver."""
        self._open_error = bool(error)
        if error:
            self._opened = False

    def open(self, db, user="", password="", host="", port=-1, options=""):
        """Open the configured driver and return success."""
        if self._state is None:
            return False
        return self._state._open(db, options)

    def close(self):
        """Close the driver connection."""
        if self._state is not None:
            self._state._close()

    def dbmsType(self):
        """Return the driver's database engine family."""
        return self.SQLite if self._state is not None and self._state._sqlite else self.UnknownDbms

    def hasFeature(self, feature):
        """Return whether this driver implements the feature."""
        return type(self).dbmsType(self) == self.SQLite and feature in {
            self.Transactions, self.BLOB, self.Unicode, self.PreparedQueries,
            self.NamedPlaceholders, self.PositionalPlaceholders, self.LastInsertId,
            self.SimpleLocking, self.LowPrecisionNumbers, self.FinishQuery,
        }

    def isIdentifierEscaped(self, identifier, type):
        """Check whether the identifier already has SQL double quotes."""
        return len(identifier) >= 2 and identifier[0] == identifier[-1] == '"'

    def stripDelimiters(self, identifier, type):
        """Remove the outer double quotes of an identifier."""
        return identifier[1:-1] if self.__class__.isIdentifierEscaped(self, identifier, type) else identifier

    def escapeIdentifier(self, identifier, type):
        """Double-quote a field name or each component of a table name."""
        if not identifier:
            return identifier
        if type == self.TableName:
            schema, table = _table_parts(identifier)
            if schema:
                return f"{_quote(schema)}.{_quote(table)}"
        return _quote(_unquote(identifier))

    def formatValue(self, field, trimStrings=False):
        """Return the SQLite literal for a field value."""
        from ._query import _parameter

        if field.isNull():
            return "NULL"
        value = _parameter(field.value())
        if isinstance(value, bytes):
            return "X'" + value.hex() + "'"
        if isinstance(value, str):
            if trimStrings:
                value = value.rstrip()
            return "'" + value.replace("'", "''") + "'"
        return "NULL" if value is None else str(value)

    def sqlStatement(self, type, tableName, rec, preparedStatement):
        """Generate parameterized or literal SQL from generated fields."""
        table = self.__class__.escapeIdentifier(self, tableName, self.TableName)
        if type == self.DeleteStatement:
            return f"DELETE FROM {table}"
        fields = [(self.__class__.escapeIdentifier(self, f.name(), self.FieldName), f)
                  for f in rec._fields if f.isGenerated()]
        if not fields:
            return ""
        names = ", ".join(name for name, _ in fields)
        if type == self.SelectStatement:
            return f"SELECT {names} FROM {table}"
        values = ["?" if preparedStatement else self.__class__.formatValue(self, f) for _, f in fields]
        if type == self.InsertStatement:
            return f"INSERT INTO {table} ({names}) VALUES ({', '.join(values)})"
        if type == self.UpdateStatement:
            pairs = ", ".join(f"{name}={value}" for (name, _), value in zip(fields, values))
            return f"UPDATE {table} SET {pairs}"
        prefix = f"{table}." if table else ""
        conditions = [
            f"{prefix}{name} IS NULL" if field.isNull() else f"{prefix}{name} = {value}"
            for (name, field), value in zip(fields, values)
        ]
        return "WHERE " + " AND ".join(conditions)

    def primaryIndex(self, tableName):
        """Return the ordered primary key fields."""
        return self._state._schema(tableName)[1] if self._state is not None else QSqlIndex()

    def record(self, tableName):
        """Describe the columns of a table or view."""
        return self._state._schema(tableName)[0] if self._state is not None else QSqlRecord()

    def tables(self, tableType):
        """List visible objects matching the table-type flags."""
        return [] if self._state is None else self._state._tables(tableType)

    def beginTransaction(self):
        """Begin a transaction on this driver."""
        return self._state is not None and self._state._transaction("begin")

    def commitTransaction(self):
        """Commit the current transaction."""
        return self._state is not None and self._state._transaction("commit")

    def rollbackTransaction(self):
        """Roll back the current transaction."""
        return self._state is not None and self._state._transaction("rollback")

    def createResult(self):
        """Create an empty query result on this driver."""
        from ._query import QSqlResult

        return QSqlResult(self)

    def lastError(self):
        """Return the last connection-level error."""
        return QSqlError(self._error)

    def setLastError(self, error):
        """Store a connection-level error."""
        self._error = QSqlError(error)

    def numericalPrecisionPolicy(self):
        """Return the default precision policy for new queries."""
        return self._precision

    def setNumericalPrecisionPolicy(self, policy):
        """Set the default precision policy for new queries."""
        self._precision = QSql.NumericalPrecisionPolicy(policy)

    def subscribeToNotification(self, name):
        """Return False because SQLite update hooks are unavailable."""
        return False

    def unsubscribeFromNotification(self, name):
        """Return False because SQLite notifications are unavailable."""
        return False

    def subscribedToNotifications(self):
        """Return an empty list of notification subscriptions."""
        return []

    def handle(self):
        """Return an invalid variant because native handles are private."""
        return QVariant()


class _Connection:
    def __init__(self, driver, name="", driver_name=""):
        self._driver = driver
        self._name = name
        self._driver_name = driver_name
        self._sqlite = driver_name in {"QSQLITE", "QSQLITE3"}
        if self._sqlite or not driver_name:
            driver._state = self
        self._valid = self._sqlite or type(driver) is not QSqlDriver
        self._owner = current_thread()
        self._connection = None
        self._generation = 0
        self._db = self._user = self._password = self._host = self._options = ""
        self._port = -1
        if not self._valid:
            driver.setLastError(_invalid_driver_error())

    def _check_thread(self):
        if current_thread() is self._owner:
            return True
        message = "requested database does not belong to the calling thread."
        qWarning(f"QSqlDatabase: {message}")
        self._driver.setLastError(QSqlError(message, "", QSqlError.ConnectionError))
        return False

    def _open(self, database, options):
        if not self._check_thread() or not self._valid:
            return False
        self._close()
        flags = dict(option.strip().partition("=")[::2] for option in options.split(";") if option.strip())
        timeout = 5000
        if "QSQLITE_BUSY_TIMEOUT" in flags:
            try:
                timeout = max(0, int(flags["QSQLITE_BUSY_TIMEOUT"]))
            except ValueError:
                pass
        uri = database.startswith("file:") or "QSQLITE_OPEN_URI" in flags
        if "QSQLITE_OPEN_READONLY" in flags and database and database != ":memory:":
            if not database.startswith("file:"):
                database = "file:" + quote(database, safe="/:")
            path, _, params = database.partition("?")
            other = [p for p in params.split("&") if p and not p.startswith("mode=")]
            database = f"{path}?{'&'.join(['mode=ro', *other])}"
            uri = True
        try:
            # Public calls enforce ownership. SQLite permits cleanup from the
            # registry when a connection is replaced or explicitly removed.
            self._connection = sqlite3.connect(database, timeout=timeout / 1000, uri=uri,
                                               isolation_level=None, check_same_thread=False)
        except (sqlite3.Error, ValueError) as error:
            self._driver.setOpenError(True)
            self._driver.setLastError(_sqlite_error(error, stage="open"))
            return False
        self._driver.setOpenError(False)
        self._driver.setLastError(QSqlError())
        return True

    def _close(self):
        if self._connection is not None:
            self._connection.close()
            self._connection = None
            self._generation += 1
        self._driver.setOpenError(False)

    def _schema(self, name):
        record, primary = QSqlRecord(), QSqlIndex()
        if not self._check_thread() or self._connection is None:
            return record, primary
        schema, table = _table_parts(name)
        prefix = f"{_quote(schema)}." if schema else ""
        try:
            columns = self._connection.execute(f"PRAGMA {prefix}table_info({_quote(table)})").fetchall()
        except sqlite3.Error:
            return record, primary
        key = {}
        for _, column, declaration, required, default, order in columns:
            field = QSqlField(column, _declared_type(declaration, table=True), f"{schema}.{table}" if schema else table)
            field.setRequired(required)
            if default is None:
                default = ""
            elif len(default) >= 2 and default[0] == default[-1] == "'":
                default = default[1:-1]
            field.setDefaultValue(default)
            if order:
                field.setAutoValue(declaration.upper() == "INTEGER")
                key[order] = field
            record.append(field)
        for order in sorted(key):
            primary.append(key[order])
        return record, primary

    def _tables(self, flags):
        if not self._check_thread() or self._connection is None:
            return []
        accepted = set()
        if flags & QSql.Tables:
            accepted.add("table")
        if flags & QSql.Views:
            accepted.add("view")
        rows = self._connection.execute(
            "SELECT name, type FROM sqlite_master UNION ALL SELECT name, type FROM sqlite_temp_master"
        )
        names = [name for name, kind in rows if kind in accepted and name != "sqlite_master"]
        if flags & QSql.SystemTables:
            names.append("sqlite_master")
        return names

    def _transaction(self, command):
        if not self._check_thread() or self._connection is None:
            return False
        try:
            self._connection.execute(command)
        except sqlite3.Error as error:
            self._driver.setLastError(_sqlite_error(error, stage=command))
            return False
        return True


_DEFAULT = "qt_sql_default_connection"
_registry = {}
_registry_lock = RLock()


class QSqlDatabase:
    """A value handle for a named, thread-owned SQL connection."""

    def __init__(self, type=None):
        """Create an invalid handle, a standalone driver or a shared handle."""
        if isinstance(type, QSqlDatabase):
            self._state = type._state
        elif isinstance(type, QSqlDriver):
            self._state = _Connection(type, driver_name=type.__class__.__name__)
        else:
            self._state = _Connection(QSqlDriver(), driver_name=type or "")

    @staticmethod
    def drivers():
        """List the available SQLite driver names."""
        return ["QSQLITE", "QSQLITE3"]

    @staticmethod
    def isDriverAvailable(name):
        """Check whether a driver name is installed."""
        return name in QSqlDatabase.drivers()

    @staticmethod
    def addDatabase(type, connectionName=_DEFAULT):
        """Register a connection, replacing a previous entry with the same name."""
        db = QSqlDatabase(type)
        db._state._name = connectionName
        if not db.isValid():
            qWarning(f"QSqlDatabase: {db.driverName()} driver not loaded")
            qWarning("QSqlDatabase: available drivers: " + " ".join(QSqlDatabase.drivers()))
        with _registry_lock:
            if connectionName in _registry:
                QSqlDatabase.removeDatabase(connectionName)
                if connectionName in _registry:
                    db._state._valid = False
                    db._state._name = ""
                    db._state._driver.setLastError(_registry[connectionName]._driver.lastError())
                    return db
                qWarning(f"QSqlDatabasePrivate::addDatabase: duplicate connection name '{connectionName}', old connection removed.")
            _registry[connectionName] = db._state
        return db

    @staticmethod
    def database(connectionName=_DEFAULT, open=True):
        """Retrieve the current thread's connection, optionally opening it."""
        with _registry_lock:
            state = _registry.get(connectionName)
        db = QSqlDatabase()
        if state is not None:
            if not state._check_thread():
                db._state._driver.setLastError(state._driver.lastError())
                return db
            db._state = state
            if open and db.isValid() and not db.isOpen():
                db.open()
        return db

    @staticmethod
    def removeDatabase(connectionName):
        """Close and invalidate every handle to the named connection."""
        with _registry_lock:
            state = _registry.get(connectionName)
            if state is not None and (not state._owner.is_alive() or state._check_thread()):
                state._close()
                state._valid = False
                state._name = ""
                state._driver.setLastError(_invalid_driver_error())
                del _registry[connectionName]

    @staticmethod
    def connectionNames():
        """Return the names in the connection registry."""
        with _registry_lock:
            return list(_registry)

    @staticmethod
    def contains(connectionName=_DEFAULT):
        """Return whether a named connection is registered."""
        with _registry_lock:
            return connectionName in _registry

    @staticmethod
    def cloneDatabase(other, connectionName):
        """Register an unopened connection with another connection's settings."""
        if isinstance(other, str):
            with _registry_lock:
                state = _registry.get(other)
        else:
            state = other._state
        if state is None or not state._valid:
            return QSqlDatabase()
        db = QSqlDatabase.addDatabase(state._driver_name, connectionName)
        for name in ("_db", "_user", "_password", "_host", "_options", "_port"):
            setattr(db._state, name, getattr(state, name))
        db.setNumericalPrecisionPolicy(state._driver.numericalPrecisionPolicy())
        return db

    def connectionName(self):
        """Return the registered name of this connection."""
        return self._state._name

    def driver(self):
        """Return the connection's driver."""
        return self._state._driver

    def driverName(self):
        """Return the name selected when constructing the connection."""
        return self._state._driver_name

    def databaseName(self):
        """Return the database path or URI."""
        return self._state._db

    def setDatabaseName(self, name):
        """Set the database path, URI or :memory: for the next open."""
        self._state._db = str(name)

    def userName(self):
        """Return the configured user name."""
        return self._state._user

    def setUserName(self, name):
        """Set the user name for the next open."""
        self._state._user = name

    def password(self):
        """Return the configured password."""
        return self._state._password

    def setPassword(self, password):
        """Set the password for the next open."""
        self._state._password = password

    def hostName(self):
        """Return the configured host name."""
        return self._state._host

    def setHostName(self, host):
        """Set the host for the next open."""
        self._state._host = host

    def port(self):
        """Return the configured port."""
        return self._state._port

    def setPort(self, port):
        """Set the port for the next open."""
        self._state._port = int(port)

    def connectOptions(self):
        """Return the driver's semicolon-separated option string."""
        return self._state._options

    def setConnectOptions(self, options=""):
        """Set the SQLite options to apply at the next open."""
        self._state._options = options

    def open(self, user=None, password=None):
        """Open the connection on its owning thread."""
        state = self._state
        if not state._check_thread() or not state._valid:
            return False
        if user is not None:
            state._user = user
        return state._driver.open(state._db, state._user, state._password if password is None else password,
                                  state._host, state._port, state._options)

    def close(self):
        """Close the connection without removing its registry name."""
        if self._state._check_thread():
            self._state._driver.close()

    def isOpen(self):
        """Return whether the connection is open on this thread."""
        return self._state._check_thread() and self._state._driver.isOpen()

    def isOpenError(self):
        """Return whether the last open attempt failed."""
        return self._state._driver.isOpenError()

    def isValid(self):
        """Return whether the handle has an installed driver."""
        return self._state._valid

    def lastError(self):
        """Return the most recent connection-level failure."""
        return self._state._driver.lastError()

    def tables(self, type=QSql.Tables):
        """List tables and optionally views or system tables."""
        return self._state._driver.tables(type)

    def record(self, tableName):
        """Return a table's schema record."""
        return self._state._driver.record(tableName)

    def primaryIndex(self, tableName):
        """Return the table's primary key metadata."""
        return self._state._driver.primaryIndex(tableName)

    def transaction(self):
        """Begin a transaction."""
        return self._state._driver.beginTransaction()

    def commit(self):
        """Commit the current transaction."""
        return self._state._driver.commitTransaction()

    def rollback(self):
        """Roll back the current transaction."""
        return self._state._driver.rollbackTransaction()

    def exec(self, query=""):
        """Execute SQL and return the resulting query."""
        from ._query import QSqlQuery

        result = QSqlQuery(self)
        result.exec(query)
        self._state._driver.setLastError(result.lastError())
        return result

    exec_ = exec

    def numericalPrecisionPolicy(self):
        """Return the default precision policy."""
        return self._state._driver.numericalPrecisionPolicy()

    def setNumericalPrecisionPolicy(self, policy):
        """Set the precision policy inherited by new queries."""
        self._state._driver.setNumericalPrecisionPolicy(policy)
