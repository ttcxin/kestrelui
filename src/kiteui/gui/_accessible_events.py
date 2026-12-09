"""Payloads for changes to the accessibility model."""

from enum import IntEnum

from ._accessible_enums import Event


class QAccessibleEvent:
    """Describe a change involving a QObject or an accessible interface."""

    def __init__(self, obj, type):
        from .accessible import QAccessibleInterface

        self._interface = obj if isinstance(obj, QAccessibleInterface) else None
        self._object = None if self._interface is not None else obj
        self._type = Event(type)
        self._child = -1

    def accessibleInterface(self):
        """Resolve the affected interface or child interface."""
        from .accessible import QAccessible

        iface = self._interface or QAccessible.queryAccessibleInterface(self._object)
        return iface.child(self._child) if iface is not None and self._child >= 0 else iface

    def object(self):
        """Return the QObject passed to the event constructor."""
        return self._object

    def type(self):
        """Return the kind of change."""
        return self._type

    def child(self):
        """Return the affected child index or -1 for the receiver itself."""
        return self._child

    def setChild(self, child):
        """Set the affected zero-based child index."""
        self._child = int(child)


class QAccessibleStateChangeEvent(QAccessibleEvent):
    """Identify the flags whose values changed."""

    def __init__(self, obj, state):
        from .accessible import State

        super().__init__(obj, Event.StateChanged)
        self._changed = State(state)

    def changedStates(self):
        """Return a copy of the changed-state mask."""
        from .accessible import State

        return State(self._changed)


class QAccessibleTextCursorEvent(QAccessibleEvent):
    """Report the new text insertion point."""

    def __init__(self, obj, cursorPosition):
        super().__init__(obj, Event.TextCaretMoved)
        self._cursor = cursorPosition

    def cursorPosition(self):
        """Return the new insertion point."""
        return self._cursor

    def setCursorPosition(self, position):
        """Set the insertion point reported by this event."""
        self._cursor = position


class QAccessibleTextSelectionEvent(QAccessibleTextCursorEvent):
    """Report the new text selection."""

    def __init__(self, obj, start, end):
        super().__init__(obj, end)
        self._type = Event.TextSelectionChanged
        self.setSelection(start, end)

    def setSelection(self, start, end):
        """Set the start and exclusive end of the selection."""
        self._start, self._end = start, end

    def selectionStart(self):
        """Return the first selected offset, or -1."""
        return self._start

    def selectionEnd(self):
        """Return the exclusive end of the selection, or -1."""
        return self._end


class _TextChange(QAccessibleTextCursorEvent):
    def __init__(self, obj, position, old, new, kind):
        super().__init__(obj, position + len(new))
        self._type, self._position, self._old, self._new = kind, position, old, new

    def changePosition(self):
        """Return the first changed offset."""
        return self._position


class QAccessibleTextInsertEvent(_TextChange):
    """Report text inserted at a code-point offset."""

    def __init__(self, obj, position, text):
        super().__init__(obj, position, "", text, Event.TextInserted)

    def textInserted(self):
        """Return the newly inserted text."""
        return self._new


class QAccessibleTextRemoveEvent(_TextChange):
    """Report text removed at a code-point offset."""

    def __init__(self, obj, position, text):
        super().__init__(obj, position, text, "", Event.TextRemoved)

    def textRemoved(self):
        """Return the removed text."""
        return self._old


class QAccessibleTextUpdateEvent(_TextChange):
    """Report a replacement at a code-point offset."""

    def __init__(self, obj, position, oldText, newText):
        super().__init__(obj, position, oldText, newText, Event.TextUpdated)

    def textRemoved(self):
        """Return the replaced text."""
        return self._old

    def textInserted(self):
        """Return the replacement text."""
        return self._new


class QAccessibleValueChangeEvent(QAccessibleEvent):
    """Report a new accessible value."""

    def __init__(self, obj, value):
        super().__init__(obj, Event.ValueChanged)
        self._value = value

    def value(self):
        """Return the value carried by the event."""
        return self._value

    def setValue(self, value):
        """Set the event's value payload."""
        self._value = value


class QAccessibleTableModelChangeEvent(QAccessibleEvent):
    """Report a structural or data change to an accessible table."""

    class ModelChangeType(IntEnum):
        """Kinds of change to the underlying model."""

        ModelReset = 0
        DataChanged = 1
        RowsInserted = 2
        ColumnsInserted = 3
        RowsRemoved = 4
        ColumnsRemoved = 5

    locals().update(ModelChangeType.__members__)

    def __init__(self, obj, changeType):
        super().__init__(obj, Event.TableModelChanged)
        self._kind = self.ModelChangeType(changeType)
        self._first_row = self._last_row = self._first_column = self._last_column = -1

    def modelChangeType(self):
        """Return the model change kind."""
        return self._kind

    def setModelChangeType(self, kind):
        """Set the model change kind."""
        self._kind = self.ModelChangeType(kind)

    def firstRow(self):
        """Return the first affected row."""
        return self._first_row

    def setFirstRow(self, row):
        """Set the first affected row."""
        self._first_row = row

    def lastRow(self):
        """Return the last affected row."""
        return self._last_row

    def setLastRow(self, row):
        """Set the last affected row."""
        self._last_row = row

    def firstColumn(self):
        """Return the first affected column."""
        return self._first_column

    def setFirstColumn(self, column):
        """Set the first affected column."""
        self._first_column = column

    def lastColumn(self):
        """Return the last affected column."""
        return self._last_column

    def setLastColumn(self, column):
        """Set the last affected column."""
        self._last_column = column
