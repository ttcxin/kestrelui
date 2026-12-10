"""SQL types and detached schema records."""

from copy import copy
from enum import IntEnum, IntFlag

from kestrelui.core import QByteArray, QVariant


def _enum_aliases(cls):
    for enum in vars(cls).copy().values():
        if isinstance(enum, type) and issubclass(enum, (IntEnum, IntFlag)):
            for name, value in enum.__members__.items():
                setattr(cls, name, value)
    return cls


@_enum_aliases
class QSql:
    """Enums shared by SQL drivers, queries and models."""

    class Location(IntEnum):
        """Cursor positions outside the result rows."""

        BeforeFirstRow = -1
        AfterLastRow = -2

    class ParamTypeFlag(IntFlag):
        """Direction and binary flag for a bound parameter."""

        In = 1
        Out = 2
        InOut = 3
        Binary = 4

    ParamType = ParamTypeFlag

    class TableType(IntFlag):
        """Kinds of objects returned by QSqlDatabase.tables."""

        Tables = 1
        SystemTables = 2
        Views = 4
        AllTables = 255

    class NumericalPrecisionPolicy(IntFlag):
        """Requested treatment of numeric values."""

        HighPrecision = 0
        LowPrecisionInt32 = 1
        LowPrecisionInt64 = 2
        LowPrecisionDouble = 4


@_enum_aliases
class QSqlError:
    """A driver error with separate database and operation descriptions."""

    class ErrorType(IntEnum):
        """The operation that failed."""

        NoError, ConnectionError, StatementError, TransactionError, UnknownError = range(5)

    def __init__(self, driverText="", databaseText="", type=ErrorType.NoError, errorCode=""):
        """Construct an error or copy an existing one."""
        if isinstance(driverText, QSqlError):
            self._driver, self._database, self._type, self._code = (
                driverText.driverText(), driverText.databaseText(), driverText.type(), driverText.nativeErrorCode()
            )
        else:
            self._driver = str(driverText)
            self._database = str(databaseText)
            self._type = self.ErrorType(type)
            self._code = str(errorCode)

    def driverText(self):
        """Return the description of the driver operation."""
        return self._driver

    def databaseText(self):
        """Return the database diagnostic."""
        return self._database

    def nativeErrorCode(self):
        """Return the engine error code as text."""
        return self._code

    def type(self):
        """Return the error category."""
        return self._type

    def isValid(self):
        """Return whether the error denotes a failure."""
        return self._type != self.NoError

    def text(self):
        """Return the database and driver messages together."""
        separator = "" if self._database.endswith("\n") else " "
        return separator.join(filter(None, (self._database, self._driver)))

    def number(self):
        """Return the legacy numeric error code, or -1."""
        try:
            return int(self._code)
        except ValueError:
            return -1

    def setDriverText(self, text):
        """Set the driver diagnostic."""
        self._driver = text

    def setDatabaseText(self, text):
        """Set the engine diagnostic."""
        self._database = text

    def setNumber(self, number):
        """Set the native engine code from an integer."""
        self._code = str(number)

    def setType(self, type):
        """Set the error category."""
        self._type = self.ErrorType(type)

    def swap(self, other):
        """Exchange all error details with another error."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def __eq__(self, other):
        if not isinstance(other, QSqlError):
            return NotImplemented
        return self._type == other._type

    def __repr__(self):
        return f"QSqlError({self._code!r}, {self._driver!r}, {self._database!r})"


@_enum_aliases
class QSqlField:
    """A value and the metadata of one result or table column."""

    class RequiredStatus(IntEnum):
        """Whether a table column requires a non-null value."""

        Unknown = -1
        Optional = 0
        Required = 1

    def __init__(self, fieldName="", type=QVariant.Invalid, tableName=""):
        """Create an empty field or copy a field with its metadata."""
        if isinstance(fieldName, QSqlField):
            self.__dict__.update(fieldName.__dict__)
        else:
            self._name, self._type, self._table = fieldName, QVariant.Type(type), tableName
            self._value = self._default = None
            self._typed_null = True
            self._required = self.Unknown
            self._length = self._precision = self._type_id = -1
            self._auto = self._readonly = False
            self._generated = True

    def name(self):
        """Return the field name."""
        return self._name

    def setName(self, name):
        """Set the field name."""
        self._name = name

    def tableName(self):
        """Return the originating table name."""
        return self._table

    def setTableName(self, table):
        """Set the originating table name."""
        self._table = table

    def type(self):
        """Return the QVariant type of the field."""
        return self._type

    def setType(self, type):
        """Set the QVariant type of the field."""
        self._type = QVariant.Type(type)

    def typeID(self):
        """Return the driver type identifier."""
        return self._type_id

    def setSqlType(self, type):
        """Set the driver type identifier."""
        self._type_id = int(type)

    def value(self):
        """Return a detached copy of the field value."""
        value = QVariant(self._type).value() if self._typed_null else self._value
        return QByteArray(value) if isinstance(value, QByteArray) else copy(value)

    def setValue(self, value):
        """Set the value if the field is writable."""
        if not self._readonly:
            if isinstance(value, QVariant):
                value = None if value.isNull() else value.value()
            self._value = QByteArray(value) if isinstance(value, QByteArray) else copy(value)
            self._typed_null = False

    def clear(self):
        """Set the value to NULL if writable."""
        self.setValue(None)

    def isNull(self):
        """Return whether the field value is NULL."""
        return self._value is None

    def isValid(self):
        """Return whether the field has a variant type."""
        return self._type != QVariant.Invalid

    def defaultValue(self):
        """Return the column's default value or expression."""
        return copy(self._default)

    def setDefaultValue(self, value):
        """Set the column default metadata."""
        self._default = copy(value)

    def requiredStatus(self):
        """Return the column's nullability metadata."""
        return self._required

    def setRequiredStatus(self, status):
        """Set nullability from a status or boolean."""
        self._required = self.RequiredStatus(status)

    def setRequired(self, required):
        """Set whether this field is required."""
        self.setRequiredStatus(bool(required))

    def length(self):
        """Return the declared length, or -1."""
        return self._length

    def setLength(self, length):
        """Set the declared length."""
        self._length = int(length)

    def precision(self):
        """Return the declared precision, or -1."""
        return self._precision

    def setPrecision(self, precision):
        """Set the declared precision."""
        self._precision = int(precision)

    def isAutoValue(self):
        """Return whether the engine generates a value."""
        return self._auto

    def setAutoValue(self, auto):
        """Set whether the engine generates a value."""
        self._auto = bool(auto)

    def isReadOnly(self):
        """Return whether the field value is read-only."""
        return self._readonly

    def setReadOnly(self, readOnly):
        """Set whether value assignment is allowed."""
        self._readonly = bool(readOnly)

    def isGenerated(self):
        """Return whether statement generation includes this field."""
        return self._generated

    def setGenerated(self, generated):
        """Set whether statement generation includes this field."""
        self._generated = bool(generated)

    def __eq__(self, other):
        if not isinstance(other, QSqlField):
            return NotImplemented
        return self.__dict__ == other.__dict__


class QSqlRecord:
    """An ordered list of SQL fields addressed by offset or name."""

    def __init__(self, other=None):
        """Create a record, optionally copying another record."""
        self._fields = [] if other is None else [QSqlField(f) for f in other._fields]

    def indexOf(self, name):
        """Return the first matching column offset, or -1."""
        folded = name.casefold()
        for i, field in enumerate(self._fields):
            if field.name().casefold() == folded:
                return i
        if "." in name:
            table, column = folded.rsplit(".", 1)
            for i, field in enumerate(self._fields):
                if field.name().casefold() == column and field.tableName().casefold() == table:
                    return i
        return -1

    def _lookup(self, index):
        if isinstance(index, str):
            index = self.indexOf(index)
        return self._fields[index] if 0 <= index < len(self._fields) else None

    def contains(self, name):
        """Return whether the record has the given field."""
        return self.indexOf(name) >= 0

    def field(self, index):
        """Return a copy of the field."""
        return QSqlField(self._lookup(index) or "")

    def fieldName(self, index):
        """Return the name at the given offset."""
        return self.field(index).name()

    def value(self, index):
        """Return the given field's value or None."""
        field = self._lookup(index)
        return field.value() if field is not None else None

    def setValue(self, index, value):
        """Assign a value to a field by offset or name."""
        field = self._lookup(index)
        if field is not None:
            field.setValue(value)

    def setNull(self, index):
        """Set a field's value to NULL."""
        self.setValue(index, None)

    def isNull(self, index):
        """Return whether the field is absent or NULL."""
        return self.value(index) is None

    def setGenerated(self, index, generated):
        """Set whether the given field participates in generated SQL."""
        field = self._lookup(index)
        if field is not None:
            field.setGenerated(generated)

    def isGenerated(self, index):
        """Return whether the field participates in generated SQL."""
        field = self._lookup(index)
        return field is not None and field.isGenerated()

    def isEmpty(self):
        """Return whether there are any fields."""
        return not self._fields

    def count(self):
        """Return the number of fields."""
        return len(self._fields)

    def append(self, field):
        """Append a copy of a field."""
        self._fields.append(QSqlField(field))

    def insert(self, pos, field):
        """Insert a copy of a field at an offset."""
        if 0 <= pos <= self.count():
            self._fields.insert(pos, QSqlField(field))

    def replace(self, pos, field):
        """Replace the field at an offset."""
        if self._lookup(pos) is not None:
            self._fields[pos] = QSqlField(field)

    def remove(self, pos):
        """Remove the field at an offset."""
        if self._lookup(pos) is not None:
            del self._fields[pos]

    def clear(self):
        """Remove all fields."""
        self._fields.clear()

    def clearValues(self):
        """Clear the field values while retaining the schema."""
        for field in self._fields:
            field.clear()

    def keyValues(self, keyFields):
        """Copy a key schema and fill it with values from this record."""
        key = QSqlRecord(keyFields)
        for field in key._fields:
            field.setValue(self.value(field.name()))
        return key

    def __eq__(self, other):
        if not isinstance(other, QSqlRecord):
            return NotImplemented
        return self._fields == other._fields


class QSqlIndex(QSqlRecord):
    """An ordered key record with its index name and sort directions."""

    def __init__(self, cursorName="", name=""):
        """Construct an empty index or copy an existing one."""
        super().__init__(cursorName if isinstance(cursorName, QSqlIndex) else None)
        if isinstance(cursorName, QSqlIndex):
            self._cursor, self._name = cursorName.cursorName(), cursorName.name()
            self._descending = cursorName._descending.copy()
        else:
            self._cursor, self._name, self._descending = cursorName, name, []

    def cursorName(self):
        """Return the associated cursor or table name."""
        return self._cursor

    def setCursorName(self, name):
        """Set the associated cursor or table name."""
        self._cursor = name

    def name(self):
        """Return the index name."""
        return self._name

    def setName(self, name):
        """Set the index name."""
        self._name = name

    def append(self, field, desc=False):
        """Append a field with its sort direction."""
        super().append(field)
        self._descending.append(bool(desc))

    def insert(self, pos, field):
        """Insert a field with ascending sort direction."""
        if 0 <= pos <= self.count():
            super().insert(pos, field)
            self._descending.insert(pos, False)

    def remove(self, pos):
        """Remove a field and its direction."""
        if 0 <= pos < self.count():
            super().remove(pos)
            del self._descending[pos]

    def clear(self):
        """Remove all fields and directions."""
        super().clear()
        self._descending.clear()

    def isDescending(self, i):
        """Return whether the field sorts descending."""
        return 0 <= i < self.count() and self._descending[i]

    def setDescending(self, i, desc):
        """Set a field's sort direction."""
        if 0 <= i < self.count():
            self._descending[i] = bool(desc)
