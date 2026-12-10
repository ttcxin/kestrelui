"""GUI input and window events built on the core event type."""

from copy import copy, deepcopy
from dataclasses import dataclass
from enum import IntEnum

from kestrelui import gui
from kestrelui.core import QEvent, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, Qt

from .cursor import QCursor
from .keysequence import QKeySequence


_MouseEventSource = Qt.MouseEventSource
_MouseEventFlag = Qt.MouseEventFlag
_ScrollPhase = Qt.ScrollPhase


class QInputEvent(QEvent):
    """Base class for events with keyboard modifiers and an input timestamp."""

    __slots__ = ("_modifiers", "_timestamp")

    def __init__(self, type, modifiers=Qt.NoModifier):
        super().__init__(type)
        self._modifiers = Qt.KeyboardModifier(modifiers)
        self._timestamp = 0

    def modifiers(self):
        """Return the keyboard modifiers carried by this event."""
        return self._modifiers

    def setModifiers(self, modifiers):
        """Replace the modifier state carried by this event."""
        self._modifiers = Qt.KeyboardModifier(modifiers)

    def timestamp(self):
        """Return the input timestamp in milliseconds."""
        return self._timestamp

    def setTimestamp(self, timestamp):
        """Set the input timestamp in milliseconds."""
        self._timestamp = int(timestamp)


class QPointerEvent(QInputEvent):
    """Base for input events that describe one or more pointer positions."""

    __slots__ = ()


class QSinglePointEvent(QPointerEvent):
    """Expose the receiver, window and screen coordinates of one pointer."""

    __slots__ = ()

    def position(self):
        """Return the fractional position relative to the receiver."""
        return QPointF(self._local)

    def scenePosition(self):
        """Return the fractional position relative to the window."""
        return QPointF(self._window)

    def globalPosition(self):
        """Return the fractional screen position."""
        return QPointF(self._screen)


class QMouseEvent(QSinglePointEvent):
    """A mouse button, double-click, or movement event."""

    __slots__ = ("_local", "_screen", "_window", "_button", "_buttons", "_source", "_flags")

    def __init__(self, type, localPos, *args, windowPos=None, screenPos=None,
                 globalPos=None, button=Qt.NoButton, buttons=Qt.NoButton,
                 modifiers=Qt.NoModifier, source=_MouseEventSource.MouseEventNotSynthesized,
                 flags=0):
        # The positional overloads differ by the number of points before the button.
        if args and isinstance(args[0], (QPointF, QPoint)):
            screenPos, *args = args
            if args and isinstance(args[0], (QPointF, QPoint)):
                windowPos = screenPos
                screenPos, *args = args
        if args:
            if len(args) > 4:
                raise TypeError("expected button, buttons, modifiers and optional source")
            values = (button, buttons, modifiers, source)
            button, buttons, modifiers, source = (*args, *values[len(args):])

        super().__init__(type, modifiers)
        if screenPos is None:
            screenPos = QCursor.pos() if globalPos is None else globalPos
        self._local = QPointF(localPos)
        self._screen = QPointF(screenPos)
        self._window = QPointF(localPos if windowPos is None else windowPos)
        self._button = Qt.MouseButton(button)
        self._buttons = Qt.MouseButton(buttons)
        self._source = _MouseEventSource(source)
        self._flags = _MouseEventFlag(flags)

    def pos(self):
        """Return the local position rounded to an integer point."""
        return self._local.toPoint()

    def x(self):
        """Return the rounded local horizontal coordinate."""
        return self.pos().x()

    def y(self):
        """Return the rounded local vertical coordinate."""
        return self.pos().y()

    def localPos(self):
        """Return the position relative to the event receiver."""
        return QPointF(self._local)

    def windowPos(self):
        """Return the position relative to the window."""
        return QPointF(self._window)

    def screenPos(self):
        """Return the position in global screen coordinates."""
        return QPointF(self._screen)

    def globalPos(self):
        """Return the rounded screen position."""
        return self._screen.toPoint()

    def globalX(self):
        """Return the rounded global horizontal coordinate."""
        return self.globalPos().x()

    def globalY(self):
        """Return the rounded global vertical coordinate."""
        return self.globalPos().y()

    def button(self):
        """Return the button that triggered the event."""
        return self._button

    def buttons(self):
        """Return the buttons held at the time of the event."""
        return self._buttons

    def source(self):
        """Return the event's synthesis source."""
        return self._source

    def flags(self):
        """Return additional metadata flags for the mouse event."""
        return self._flags


class QHoverEvent(QSinglePointEvent):
    """A cursor transition into, out of, or within a hover-sensitive object."""

    __slots__ = ("_local", "_window", "_screen", "_old_pos")

    def __init__(self, type, pos, oldPos, modifiers=Qt.NoModifier, *args,
                 globalPos=None, scenePos=None):
        # Qt 6 inserts the global position between the current and old points.
        if isinstance(modifiers, (QPoint, QPointF)):
            if len(args) > 1:
                raise TypeError("expected at most one keyboard modifier argument")
            globalPos, oldPos, modifiers = oldPos, modifiers, args[0] if args else Qt.NoModifier
        elif args:
            raise TypeError("unexpected hover event arguments")
        super().__init__(type, modifiers)
        self._local = QPointF(pos)
        self._window = self._local if scenePos is None else QPointF(scenePos)
        self._screen = self._local if globalPos is None else QPointF(globalPos)
        self._old_pos = QPointF(oldPos)

    def pos(self):
        """Return the rounded current hover position."""
        return self._local.toPoint()

    def oldPos(self):
        """Return the rounded previous hover position."""
        return self._old_pos.toPoint()

    def posF(self):
        """Return the current hover position with subpixel precision."""
        return QPointF(self._local)

    def oldPosF(self):
        """Return the previous hover position with subpixel precision."""
        return QPointF(self._old_pos)


class QWheelEvent(QSinglePointEvent):
    """A wheel or touchpad scroll event with angular and pixel deltas."""

    __slots__ = ("_local", "_window", "_screen", "_pixel_delta", "_angle_delta",
                 "_buttons", "_phase", "_inverted", "_source")

    DefaultDeltasPerStep = 120

    def __init__(self, pos, globalPos, pixelDelta, angleDelta, buttons, modifiers,
                 phase, inverted, source=_MouseEventSource.MouseEventNotSynthesized, *, scenePos=None):
        super().__init__(QEvent.Wheel, modifiers)
        self._local = QPointF(pos)
        self._window = self._local if scenePos is None else QPointF(scenePos)
        self._screen = QPointF(globalPos)
        self._pixel_delta = QPoint(pixelDelta)
        self._angle_delta = QPoint(angleDelta)
        self._buttons = Qt.MouseButton(buttons)
        self._phase = _ScrollPhase(phase)
        self._inverted = bool(inverted)
        self._source = _MouseEventSource(source)

    def pos(self):
        """Return the rounded local cursor position."""
        return self._local.toPoint()

    def posF(self):
        """Return the subpixel position relative to the receiver."""
        return QPointF(self._local)

    def globalPosF(self):
        """Return the subpixel position in screen coordinates."""
        return QPointF(self._screen)

    def x(self):
        """Return the integer local x coordinate."""
        return int(self._local.x())

    def y(self):
        """Return the integer local y coordinate."""
        return int(self._local.y())

    def globalX(self):
        """Return the integer screen x coordinate."""
        return int(self._screen.x())

    def globalY(self):
        """Return the integer screen y coordinate."""
        return int(self._screen.y())

    def globalPos(self):
        """Return the rounded global cursor position."""
        return self._screen.toPoint()

    def pixelDelta(self):
        """Return the scroll distance in pixels, if supplied."""
        return QPoint(self._pixel_delta)

    def angleDelta(self):
        """Return angular scroll increments in eighths of a degree, 120 per notch."""
        return QPoint(self._angle_delta)

    def buttons(self):
        """Return the mouse buttons held when the scrolling occurred."""
        return self._buttons

    def phase(self):
        """Return the phase of the scrolling gesture."""
        return self._phase

    def inverted(self):
        """Return whether the platform inverted the scroll deltas."""
        return self._inverted

    def source(self):
        """Return the event's synthesis source."""
        return self._source


class QKeyEvent(QInputEvent):
    """A key press, release, or shortcut override with optional native codes."""

    __slots__ = ("_key", "_text", "_autorepeat", "_count",
                 "_scan_code", "_virtual_key", "_native_modifiers")

    def __init__(self, type, key, modifiers, *args, text="", autorep=False, count=1,
                 nativeScanCode=0, nativeVirtualKey=0, nativeModifiers=0):
        super().__init__(type, modifiers)
        if args and isinstance(args[0], int):
            if len(args) < 3:
                raise TypeError("expected all three native key codes")
            nativeScanCode, nativeVirtualKey, nativeModifiers, *args = args
        if len(args) > 3:
            raise TypeError("expected at most text, autorep and count after native codes")
        if args:
            values = (text, autorep, count)
            text, autorep, count = (*args, *values[len(args):])
        self._key = int(key)
        self._text = text
        self._autorepeat = bool(autorep)
        self._count = int(count)
        self._scan_code = int(nativeScanCode)
        self._virtual_key = int(nativeVirtualKey)
        self._native_modifiers = int(nativeModifiers)
        if self.type() == QEvent.ShortcutOverride:
            self.ignore()

    def key(self):
        """Return the toolkit key code."""
        return self._key

    def keyCombination(self):
        """Return the key together with its keyboard modifiers."""
        from kestrelui.core.qt import QKeyCombination

        return QKeyCombination(self._modifiers, self._key)

    def text(self):
        """Return the text generated by the key event."""
        return self._text

    def isAutoRepeat(self):
        """Return whether the event came from key repeat."""
        return self._autorepeat

    def count(self):
        """Return the number of keys represented by the event."""
        return self._count

    def nativeScanCode(self):
        """Return the platform scan code, or zero when unavailable."""
        return self._scan_code

    def nativeVirtualKey(self):
        """Return the platform virtual key code, or zero when unavailable."""
        return self._virtual_key

    def nativeModifiers(self):
        """Return the platform modifier bits, or zero when unavailable."""
        return self._native_modifiers

    def matches(self, key):
        """Return whether this key and its modifiers form a standard shortcut."""
        modifiers = int(self.modifiers()) & ~int(Qt.KeypadModifier)
        chord = QKeySequence(self._key | modifiers)
        return chord in QKeySequence.keyBindings(key)


class QFocusEvent(QEvent):
    """A focus transition and the reason it occurred."""

    __slots__ = ("_reason",)

    def __init__(self, type, reason=Qt.OtherFocusReason):
        super().__init__(type)
        self._reason = Qt.FocusReason(reason)

    def reason(self):
        """Return the origin of the focus change."""
        return self._reason

    def gotFocus(self):
        """Return whether the receiver gained focus."""
        return self.type() == QEvent.FocusIn

    def lostFocus(self):
        """Return whether the receiver lost focus."""
        return self.type() == QEvent.FocusOut


class QEnterEvent(QSinglePointEvent):
    """A pointer entry with widget, window, and screen coordinates."""

    __slots__ = ("_local", "_window", "_screen")

    def __init__(self, localPos, windowPos, screenPos):
        super().__init__(QEvent.Enter)
        self._local = QPointF(localPos)
        self._window = QPointF(windowPos)
        self._screen = QPointF(screenPos)

    def localPos(self):
        """Return the position relative to the receiver."""
        return QPointF(self._local)

    def pos(self):
        """Return the local pointer position rounded to a logical pixel."""
        return self._local.toPoint()

    def x(self):
        """Return the integer local x coordinate."""
        return self._local.toPoint().x()

    def y(self):
        """Return the integer local y coordinate."""
        return self._local.toPoint().y()

    def globalX(self):
        """Return the integer screen x coordinate."""
        return self._screen.toPoint().x()

    def globalY(self):
        """Return the integer screen y coordinate."""
        return self._screen.toPoint().y()

    def globalPos(self):
        """Return the screen position rounded to a logical pixel."""
        return self._screen.toPoint()

    def windowPos(self):
        """Return the position relative to the window."""
        return QPointF(self._window)

    def screenPos(self):
        """Return the global screen position."""
        return QPointF(self._screen)


def _copy_region(region):
    if isinstance(region, gui.QRegion):
        return gui.QRegion(region)
    return deepcopy(region)


class QPaintEvent(QEvent):
    """A repaint request for a rectangle or region."""

    __slots__ = ("_rect", "_region")

    def __init__(self, paintRegion):
        super().__init__(QEvent.Paint)
        if isinstance(paintRegion, QRect):
            self._rect = QRect(paintRegion)
            self._region = gui.QRegion(paintRegion)
        else:
            self._region = _copy_region(paintRegion)
            self._rect = QRect(self._region.boundingRect())

    def rect(self):
        """Return the bounding rectangle of the damage."""
        return QRect(self._rect)

    def region(self):
        """Return a copy of the damage region."""
        return _copy_region(self._region)


class QMoveEvent(QEvent):
    """A change in the receiver's position."""

    __slots__ = ("_pos", "_old_pos")

    def __init__(self, pos, oldPos):
        super().__init__(QEvent.Move)
        self._pos = QPointF(pos)
        self._old_pos = QPointF(oldPos)

    def pos(self):
        """Return the new position."""
        return self._pos.toPoint()

    def oldPos(self):
        """Return the position before the move."""
        return self._old_pos.toPoint()


class QResizeEvent(QEvent):
    """A change in the receiver's size."""

    __slots__ = ("_size", "_old_size")

    def __init__(self, size, oldSize):
        super().__init__(QEvent.Resize)
        self._size = QSize(size)
        self._old_size = QSize(oldSize)

    def size(self):
        """Return the new size."""
        return QSize(self._size)

    def oldSize(self):
        """Return the size before the resize."""
        return QSize(self._old_size)


class QCloseEvent(QEvent):
    """A request to close the receiver, which the receiver may ignore."""

    __slots__ = ()

    def __init__(self):
        super().__init__(QEvent.Close)


class QShowEvent(QEvent):
    """Notify the receiver that it is being shown."""

    __slots__ = ()

    def __init__(self):
        super().__init__(QEvent.Show)


class QHideEvent(QEvent):
    """Notify the receiver that it has been hidden."""

    __slots__ = ()

    def __init__(self):
        super().__init__(QEvent.Hide)


class QContextMenuEvent(QInputEvent):
    """A request to open a context menu."""

    __slots__ = ("_reason", "_local", "_screen")

    class Reason(IntEnum):
        """Ways a context menu request can originate."""

        Mouse = 0
        Keyboard = 1
        Other = 2

    Mouse = Reason.Mouse
    Keyboard = Reason.Keyboard
    Other = Reason.Other

    def __init__(self, reason, pos, globalPos=None, modifiers=Qt.NoModifier):
        super().__init__(QEvent.ContextMenu, modifiers)
        self._reason = self.Reason(reason)
        self._local = QPointF(pos)
        self._screen = QPointF(QCursor.pos() if globalPos is None else globalPos)

    def reason(self):
        """Return the origin of the request."""
        return self._reason

    def pos(self):
        """Return the rounded position within the receiver."""
        return self._local.toPoint()

    def globalPos(self):
        """Return the rounded global position of the request."""
        return self._screen.toPoint()

    def x(self):
        """Return the local horizontal coordinate."""
        return self.pos().x()

    def y(self):
        """Return the local vertical coordinate."""
        return self.pos().y()

    def globalX(self):
        """Return the global horizontal coordinate."""
        return self.globalPos().x()

    def globalY(self):
        """Return the global vertical coordinate."""
        return self.globalPos().y()


class QInputMethodEvent(QEvent):
    """Apply an IME composition update or commit to the focused editor."""

    __slots__ = ("_preedit", "_commit", "_replacement_start", "_replacement_length", "_attributes")

    class AttributeType(IntEnum):
        """Metadata that an input method can attach to an edit."""

        TextFormat = 0
        Cursor = 1
        Language = 2
        Ruby = 3
        Selection = 4

    TextFormat = AttributeType.TextFormat
    Cursor = AttributeType.Cursor
    Language = AttributeType.Language
    Ruby = AttributeType.Ruby
    Selection = AttributeType.Selection

    @dataclass(slots=True)
    class Attribute:
        """A typed range and its optional input method value."""

        type: "QInputMethodEvent.AttributeType"
        start: int
        length: int
        value: object = None

    def __init__(self, preeditText="", attributes=()):
        super().__init__(QEvent.InputMethod)
        self._preedit = preeditText
        self._commit = ""
        self._replacement_start = 0
        self._replacement_length = 0
        self._attributes = tuple(copy(attribute) for attribute in attributes)

    def preeditString(self):
        """Return the text currently under composition."""
        return self._preedit

    def commitString(self):
        """Return the text to insert permanently."""
        return self._commit

    def replacementStart(self):
        """Return the offset of the replacement relative to the preedit start."""
        return self._replacement_start

    def replacementLength(self):
        """Return the number of characters to replace when committing."""
        return self._replacement_length

    def attributes(self):
        """Return the formatting and selection attributes for this edit."""
        return [copy(attribute) for attribute in self._attributes]

    def setCommitString(self, commitString, replaceFrom=0, replaceLength=0):
        """Assign the committed text and the range it should replace."""
        self._commit = commitString
        self._replacement_start = int(replaceFrom)
        self._replacement_length = int(replaceLength)


def _copy_query_value(value):
    if isinstance(value, (QPoint, QPointF, QRect, QRectF, QSize, QSizeF)):
        return copy(value)
    return value


class QInputMethodQueryEvent(QEvent):
    """Request input method properties from the focused editor."""

    __slots__ = ("_queries", "_values")

    def __init__(self, queries):
        super().__init__(QEvent.InputMethodQuery)
        self._queries = Qt.InputMethodQuery(queries)
        self._values = {}

    def queries(self):
        """Return the mask of requested properties."""
        return self._queries

    def value(self, query):
        """Return the response for a property, or None if unanswered."""
        return _copy_query_value(self._values.get(query))

    def setValue(self, query, value):
        """Record the response for a property."""
        self._values[Qt.InputMethodQuery(query)] = _copy_query_value(value)


class QShortcutEvent(QEvent):
    """Notify a shortcut owner that its key sequence was entered."""

    __slots__ = ("_key", "_shortcut_id", "_ambiguous")

    def __init__(self, key, id, ambiguous=False):
        super().__init__(QEvent.Shortcut)
        self._key = QKeySequence(key)
        self._shortcut_id = int(id)
        self._ambiguous = bool(ambiguous)

    def key(self):
        """Return the triggering key sequence."""
        return QKeySequence(self._key)

    def shortcutId(self):
        """Return the identifier registered for the shortcut."""
        return self._shortcut_id

    def isAmbiguous(self):
        """Return whether more than one shortcut matched."""
        return self._ambiguous


class QStatusTipEvent(QEvent):
    """Deliver a status tip to display."""

    __slots__ = ("_tip",)

    def __init__(self, tip):
        super().__init__(QEvent.StatusTip)
        self._tip = tip

    def tip(self):
        """Return the message for the status area."""
        return self._tip


class QWhatsThisClickedEvent(QEvent):
    """Notify the receiver of a click on a help link."""

    __slots__ = ("_href",)

    def __init__(self, href):
        super().__init__(QEvent.WhatsThisClicked)
        self._href = href

    def href(self):
        """Return the activated link target."""
        return self._href


class QWindowStateChangeEvent(QEvent):
    """Notify the receiver of a transition from a previous window state."""

    __slots__ = ("_state", "_override")

    def __init__(self, oldState, isOverride=False):
        super().__init__(QEvent.WindowStateChange)
        self._state = Qt.WindowState(oldState)
        self._override = bool(isOverride)

    def oldState(self):
        """Return the window state flags before the transition."""
        return self._state

    def isOverride(self):
        """Return whether the state change was marked as an override."""
        return self._override


class QActionEvent(QEvent):
    """Carry an action change and an optional insertion point."""

    __slots__ = ("_action", "_before")

    def __init__(self, type, action, before=None):
        super().__init__(type)
        self._action = action
        self._before = before

    def action(self):
        """Return the action being added, changed, or removed."""
        return self._action

    def before(self):
        """Return the action that follows the insertion point, if supplied."""
        return self._before
