"""Toolkit accessibility model, independent of any desktop transport."""

from weakref import WeakKeyDictionary, ref

from kestrelui.core import QPoint, QRect

from ._accessible_enums import Event, InterfaceType, RelationFlag, Role, Text, TextBoundaryType


_STATE_FIELDS = """
disabled selected focusable focused pressed checkable checked checkStateMixed readOnly hotTracked
defaultButton expanded collapsed busy expandable marqueed animated invisible offscreen sizeable
movable selfVoicing selectable linked traversed multiSelectable extSelectable passwordEdit hasPopup
modal active invalid editable multiLine selectableText supportsAutoCompletion searchEdit
""".split()


class _StateField:
    def __init__(self, bit):
        self.mask = 1 << bit

    def __get__(self, state, owner):
        return self if state is None else bool(state._bits & self.mask)

    def __set__(self, state, enabled):
        if enabled:
            state._bits |= self.mask
        else:
            state._bits &= ~self.mask


class State:
    """Boolean accessibility flags available through attributes and mapping keys."""

    __slots__ = ("_bits",)
    locals().update({name: _StateField(i) for i, name in enumerate(_STATE_FIELDS)})

    def __init__(self, other=None, **flags):
        if isinstance(other, State):
            self._bits = other._bits
        else:
            self._bits = 0
            if other is not None:
                flags = dict(other, **flags)
        for name, value in flags.items():
            self[name] = value

    def __getitem__(self, name):
        if name not in _STATE_FIELDS:
            raise KeyError(name)
        return getattr(self, name)

    def __setitem__(self, name, enabled):
        if name not in _STATE_FIELDS:
            raise KeyError(name)
        setattr(self, name, enabled)

    def __iter__(self):
        return iter(_STATE_FIELDS)

    def __len__(self):
        return len(_STATE_FIELDS)

    def keys(self):
        """Return the supported flag names."""
        return tuple(_STATE_FIELDS)

    def get(self, name, default=None):
        """Return a flag or the default for an unknown name."""
        return self[name] if name in _STATE_FIELDS else default

    def items(self):
        """Iterate through flag names and their boolean values."""
        return ((name, self[name]) for name in self)

    def __eq__(self, other):
        return isinstance(other, State) and self._bits == other._bits


class QAccessible:
    """Look up interfaces and deliver accessibility events to active bridges."""

    Role = Role
    State = State
    Event = Event
    Text = Text
    InterfaceType = InterfaceType
    TextBoundaryType = TextBoundaryType
    RelationFlag = RelationFlag
    Relation = RelationFlag
    for _enum in (Role, Event, Text, InterfaceType, TextBoundaryType, RelationFlag):
        locals().update(_enum.__members__)
    del _enum

    _factories = []
    _interfaces = WeakKeyDictionary()
    _sinks = []
    _active = False
    _root = None

    @staticmethod
    def installFactory(factory):
        """Install a factory taking a class name and QObject."""
        if factory not in QAccessible._factories:
            QAccessible._factories.append(factory)

    @staticmethod
    def removeFactory(factory):
        """Remove a previously installed factory."""
        if factory in QAccessible._factories:
            QAccessible._factories.remove(factory)

    @staticmethod
    def queryAccessibleInterface(obj):
        """Return the cached or newly created interface for a live object."""
        if obj is None or getattr(obj, "_deleted", False):
            return None
        iface = QAccessible._interfaces.get(obj)
        if iface is not None and iface.isValid():
            return iface
        for cls in type(obj).__mro__:
            for factory in reversed(QAccessible._factories):
                iface = factory(cls.__name__, obj)
                if iface is not None:
                    break
            if iface is not None:
                break
        if iface is None:
            from kestrelui.widgets._accessible import create_interface

            iface = create_interface(obj)
        if iface is not None:
            QAccessible._interfaces[obj] = iface
        return iface

    @staticmethod
    def updateAccessibility(event):
        """Deliver an event synchronously on the application thread."""
        if QAccessible._active:
            for sink in tuple(QAccessible._sinks):
                sink.notify(event)

    @staticmethod
    def isActive():
        """Return whether a bridge or test observer is receiving events."""
        return QAccessible._active

    @staticmethod
    def setRootObject(obj):
        """Use a QObject as the root of the exported accessibility tree."""
        QAccessible._root = ref(obj) if obj is not None else None
        for sink in tuple(QAccessible._sinks):
            sink.root_changed()

    @staticmethod
    def _root_object():
        from kestrelui.core import QCoreApplication

        return QAccessible._root() if QAccessible._root is not None else QCoreApplication.instance()

    @staticmethod
    def _attach(sink):
        if sink not in QAccessible._sinks:
            QAccessible._sinks.append(sink)
        QAccessible._active = True

    @staticmethod
    def _detach(sink):
        if sink in QAccessible._sinks:
            QAccessible._sinks.remove(sink)
        QAccessible._active = bool(QAccessible._sinks)


class QAccessibleInterface:
    """Base interface for objects in the accessibility tree."""

    Text = Text
    Name, Description, Value, Help, Accelerator = (Text.Name, Text.Description, Text.Value, Text.Help, Text.Accelerator)

    def isValid(self):
        """Return whether the interface can still answer queries."""
        return True

    def object(self):
        """Return the backing QObject, if any."""
        return None

    def window(self):
        """Return the containing QWindow, if any."""
        return None

    def relations(self, match=RelationFlag.AllRelations):
        """Return related interfaces and their matching relationship flags."""
        return []

    def focusChild(self):
        """Return the focused descendant, if any."""
        for i in range(self.childCount()):
            child = self.child(i)
            if child is not None and child.state().focused:
                return child
            focused = child.focusChild() if child is not None else None
            if focused is not None:
                return focused
        return None

    def childAt(self, x, y):
        """Return the topmost child at a logical screen position."""
        point = QPoint(x, y)
        for i in reversed(range(self.childCount())):
            child = self.child(i)
            if child is not None and not child.state().invisible and child.rect().contains(point):
                return child
        return None

    def parent(self):
        """Return the containing interface, if any."""
        return None

    def child(self, index):
        """Return the child at a zero-based index, if present."""
        return None

    def childCount(self):
        """Return the number of children."""
        return 0

    def indexOfChild(self, child):
        """Return the child's index or -1."""
        return next((i for i in range(self.childCount()) if self.child(i) is child), -1)

    def text(self, kind):
        """Return a string for the requested accessibility property."""
        return ""

    def setText(self, kind, text):
        """Set the requested property if the object supports editing it."""

    def rect(self):
        """Return the bounds in logical screen coordinates."""
        return QRect()

    def role(self):
        """Return the object's semantic role."""
        return Role.NoRole

    def state(self):
        """Return the object's current state flags."""
        return State(invalid=not self.isValid())

    def interface_cast(self, kind):
        """Return the requested optional interface, or None."""
        base = _INTERFACES.get(kind)
        return self if base is not None and isinstance(self, base) else None

    def textInterface(self):
        """Return the text navigation interface."""
        return self.interface_cast(InterfaceType.TextInterface)

    def editableTextInterface(self):
        """Return the text editing interface."""
        return self.interface_cast(InterfaceType.EditableTextInterface)

    def valueInterface(self):
        """Return the numeric value interface."""
        return self.interface_cast(InterfaceType.ValueInterface)

    def actionInterface(self):
        """Return the available actions interface."""
        return self.interface_cast(InterfaceType.ActionInterface)

    def tableInterface(self):
        """Return the tabular model interface."""
        return self.interface_cast(InterfaceType.TableInterface)

    def tableCellInterface(self):
        """Return the table cell interface."""
        return self.interface_cast(InterfaceType.TableCellInterface)


class QAccessibleObject(QAccessibleInterface):
    """An accessible interface holding a weak reference to a QObject."""

    def __init__(self, obj):
        self._object = ref(obj)

    def isValid(self):
        """Return whether the QObject is still live."""
        return self.object() is not None

    def object(self):
        """Return the live QObject, or None after deletion."""
        obj = self._object()
        return obj if obj is not None and not obj._deleted else None


class QAccessibleTextInterface:
    """Query text, selections, formatting ranges, and caret geometry."""

    def characterCount(self):
        """Return the length of the accessible text in code points."""
        raise NotImplementedError

    def cursorPosition(self):
        """Return the insertion point."""
        raise NotImplementedError

    def setCursorPosition(self, position):
        """Move the insertion point."""
        raise NotImplementedError

    def selectionCount(self):
        """Return the number of selection ranges."""
        raise NotImplementedError

    def selection(self, selectionIndex):
        """Return the selection's start and exclusive end."""
        raise NotImplementedError

    def addSelection(self, startOffset, endOffset):
        """Add an accessible selection range."""
        self.setSelection(0, startOffset, endOffset)

    def setSelection(self, selectionIndex, startOffset, endOffset):
        """Set a selection range."""
        raise NotImplementedError

    def removeSelection(self, selectionIndex):
        """Collapse the indicated selection."""
        raise NotImplementedError

    def text(self, startOffset, endOffset):
        """Return the indicated half-open range of text."""
        raise NotImplementedError

    def attributes(self, offset):
        """Return format attributes and the enclosing run's start and end."""
        raise NotImplementedError

    def characterRect(self, offset):
        """Return the character's logical screen bounds."""
        raise NotImplementedError

    def offsetAtPoint(self, point):
        """Return the code-point offset at a logical screen point."""
        raise NotImplementedError

    def scrollToSubstring(self, startIndex, endIndex):
        """Make the substring visible when the implementation can scroll."""

    def _line_ranges(self, text):
        start = 0
        for line in text.splitlines(keepends=True):
            yield start, start + len(line)
            start += len(line)

    def _boundary(self, offset, boundary, relative):
        from kestrelui.core import QTextBoundaryFinder

        text = self.text(0, self.characterCount())
        offset = self.cursorPosition() if offset == -2 else len(text) if offset == -1 else offset
        if not 0 <= offset <= len(text) or not text:
            return "", -1, -1
        if boundary == TextBoundaryType.NoBoundary:
            ranges = [(0, len(text))]
        elif boundary == TextBoundaryType.LineBoundary:
            ranges = list(self._line_ranges(text))
        elif boundary == TextBoundaryType.ParagraphBoundary:
            ranges = list(QAccessibleTextInterface._line_ranges(self, text))
        else:
            finder = QTextBoundaryFinder(boundary, text)
            points = [0]
            while (pos := finder.toNextBoundary()) != -1:
                points.append(pos)
            ranges = list(zip(points, points[1:]))
        from bisect import bisect_right

        index = bisect_right([end for _, end in ranges], offset) + relative
        if 0 <= index < len(ranges):
            start, end = ranges[index]
            return text[start:end], start, end
        return "", -1, -1

    def textAtOffset(self, offset, boundaryType):
        """Return the enclosing segment and its offsets."""
        return self._boundary(offset, boundaryType, 0)

    def textBeforeOffset(self, offset, boundaryType):
        """Return the previous segment and its offsets."""
        return self._boundary(offset, boundaryType, -1)

    def textAfterOffset(self, offset, boundaryType):
        """Return the next segment and its offsets."""
        return self._boundary(offset, boundaryType, 1)


class QAccessibleEditableTextInterface:
    """Edit text through the backing object's normal edit operations."""

    def replaceText(self, startOffset, endOffset, text):
        """Replace the indicated range with text."""
        raise NotImplementedError

    def insertText(self, offset, text):
        """Insert text at a code-point offset."""
        self.replaceText(offset, offset, text)

    def deleteText(self, startOffset, endOffset):
        """Delete the indicated range."""
        self.replaceText(startOffset, endOffset, "")


class QAccessibleValueInterface:
    """Read and change numeric values and bounds."""

    def currentValue(self):
        """Return the current value."""
        raise NotImplementedError

    def setCurrentValue(self, value):
        """Change the value if writable."""
        raise NotImplementedError

    def maximumValue(self):
        """Return the largest allowed value."""
        raise NotImplementedError

    def minimumValue(self):
        """Return the smallest allowed value."""
        raise NotImplementedError

    def minimumStepSize(self):
        """Return the smallest supported increment."""
        raise NotImplementedError


class QAccessibleActionInterface:
    """Describe and invoke actions available on an accessible object."""

    @staticmethod
    def pressAction():
        """Return the canonical press action name."""
        return "Press"

    @staticmethod
    def toggleAction():
        """Return the canonical toggle action name."""
        return "Toggle"

    @staticmethod
    def increaseAction():
        """Return the canonical increase action name."""
        return "Increase"

    @staticmethod
    def decreaseAction():
        """Return the canonical decrease action name."""
        return "Decrease"

    @staticmethod
    def showMenuAction():
        """Return the canonical menu action name."""
        return "ShowMenu"

    @staticmethod
    def setFocusAction():
        """Return the canonical focus action name."""
        return "SetFocus"

    def actionNames(self):
        """Return the canonical names of available actions."""
        return []

    def localizedActionName(self, name):
        """Translate the user-facing name of an action."""
        from kestrelui.core import QCoreApplication

        label = {"ShowMenu": "Show Menu", "SetFocus": "Set Focus"}.get(name, name)
        return QCoreApplication.translate("QAccessibleActionInterface", label)

    def localizedActionDescription(self, name):
        """Return a translated description of the action."""
        from kestrelui.core import QCoreApplication

        description = _ACTION_DESCRIPTIONS.get(name, name)
        return QCoreApplication.translate("QAccessibleActionInterface", description)

    def doAction(self, actionName):
        """Invoke an action by its canonical name."""
        raise NotImplementedError

    def keyBindingsForAction(self, actionName):
        """Return textual shortcuts associated with an action."""
        return []


_ACTION_DESCRIPTIONS = {
    "Press": "Activate the control", "Toggle": "Change the checked state",
    "Increase": "Increase the value", "Decrease": "Decrease the value",
    "ShowMenu": "Open the menu", "SetFocus": "Move keyboard focus here",
}


class QAccessibleTableInterface:
    """Query the dimensions, cells, headers, and selection of a table."""

    def caption(self):
        """Return the caption interface, if one exists."""
        return None

    def summary(self):
        """Return the summary interface, if one exists."""
        return None

    def cellAt(self, row, column):
        """Return the cell at the logical model coordinates."""
        raise NotImplementedError

    def rowCount(self):
        """Return the logical row count."""
        raise NotImplementedError

    def columnCount(self):
        """Return the logical column count."""
        raise NotImplementedError

    def modelChange(self, event):
        """Invalidate table state after a model change."""


class QAccessibleTableCellInterface:
    """Report a cell's position, span, headers, and selection."""

    def rowIndex(self):
        """Return the logical row number."""
        raise NotImplementedError

    def columnIndex(self):
        """Return the logical column number."""
        raise NotImplementedError

    def rowExtent(self):
        """Return the number of occupied rows."""
        return 1

    def columnExtent(self):
        """Return the number of occupied columns."""
        return 1

    def table(self):
        """Return the containing table interface."""
        raise NotImplementedError

    def isSelected(self):
        """Return whether the cell is selected."""
        raise NotImplementedError

    def rowHeaderCells(self):
        """Return associated row headers."""
        return []

    def columnHeaderCells(self):
        """Return associated column headers."""
        return []


_INTERFACES = {
    InterfaceType.TextInterface: QAccessibleTextInterface,
    InterfaceType.EditableTextInterface: QAccessibleEditableTextInterface,
    InterfaceType.ValueInterface: QAccessibleValueInterface,
    InterfaceType.ActionInterface: QAccessibleActionInterface,
    InterfaceType.TableInterface: QAccessibleTableInterface,
    InterfaceType.TableCellInterface: QAccessibleTableCellInterface,
}


from ._accessible_events import (
    QAccessibleEvent, QAccessibleStateChangeEvent, QAccessibleTableModelChangeEvent,
    QAccessibleTextCursorEvent, QAccessibleTextInsertEvent, QAccessibleTextRemoveEvent,
    QAccessibleTextSelectionEvent, QAccessibleTextUpdateEvent, QAccessibleValueChangeEvent,
)

__all__ = [
    "QAccessible", "QAccessibleInterface", "QAccessibleObject",
    "QAccessibleTextInterface", "QAccessibleEditableTextInterface", "QAccessibleValueInterface",
    "QAccessibleActionInterface", "QAccessibleTableInterface", "QAccessibleTableCellInterface",
    "QAccessibleEvent", "QAccessibleStateChangeEvent", "QAccessibleTableModelChangeEvent",
    "QAccessibleTextCursorEvent", "QAccessibleTextInsertEvent", "QAccessibleTextRemoveEvent",
    "QAccessibleTextSelectionEvent", "QAccessibleTextUpdateEvent", "QAccessibleValueChangeEvent",
]
