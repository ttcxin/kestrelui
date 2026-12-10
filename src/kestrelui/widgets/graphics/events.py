"""Events whose positions can be expressed in scene and item coordinates."""

from enum import IntEnum

from kestrelui.core import QEvent, QPoint, QPointF, QSizeF, Qt


def _field(name, convert, default=None):
    def get(self):
        value = getattr(self, "_" + name, default)
        return convert() if value is None else convert(value)

    def set_(self, value):
        setattr(self, "_" + name, convert(value))

    get.__doc__ = f"Return the event's {name}."
    set_.__doc__ = f"Set the event's {name}."
    return get, set_


class QGraphicsSceneEvent(QEvent):
    """Base event carrying the viewport that originated it."""

    def __init__(self, type):
        super().__init__(type)
        self._widget = None
        self._timestamp = 0

    def widget(self):
        """Return the originating viewport, if any."""
        return self._widget

    def setWidget(self, widget):
        """Set the originating viewport."""
        self._widget = widget

    timestamp, setTimestamp = _field("timestamp", int, 0)


class _PositionEvent(QGraphicsSceneEvent):
    pos, setPos = _field("pos", QPointF)
    scenePos, setScenePos = _field("scenePos", QPointF)
    screenPos, setScreenPos = _field("screenPos", QPoint)
    modifiers, setModifiers = _field("modifiers", Qt.KeyboardModifiers, Qt.NoModifier)


class _MotionEvent(_PositionEvent):
    lastPos, setLastPos = _field("lastPos", QPointF)
    lastScenePos, setLastScenePos = _field("lastScenePos", QPointF)
    lastScreenPos, setLastScreenPos = _field("lastScreenPos", QPoint)


class QGraphicsSceneMouseEvent(_MotionEvent):
    """Describe a press, release, motion, or double click over a scene."""

    button, setButton = _field("button", Qt.MouseButton, Qt.NoButton)
    buttons, setButtons = _field("buttons", Qt.MouseButtons, Qt.NoButton)
    source, setSource = _field("source", Qt.MouseEventSource, Qt.MouseEventNotSynthesized)
    flags, setFlags = _field("flags", Qt.MouseEventFlags, 0)

    def __init__(self, type=QEvent.None_):
        super().__init__(type)
        self._downs = [{}, {}, {}]

    def buttonDownPos(self, button):
        """Return where the given button was pressed, in item coordinates."""
        return QPointF(self._downs[0].get(button, QPointF()))

    def setButtonDownPos(self, button, position):
        """Store the button's press location in item coordinates."""
        self._downs[0][button] = QPointF(position)

    def buttonDownScenePos(self, button):
        """Return where the button was pressed in scene coordinates."""
        return QPointF(self._downs[1].get(button, QPointF()))

    def setButtonDownScenePos(self, button, position):
        """Store the button's press location in scene coordinates."""
        self._downs[1][button] = QPointF(position)

    def buttonDownScreenPos(self, button):
        """Return where the button was pressed in screen coordinates."""
        return QPoint(self._downs[2].get(button, QPoint()))

    def setButtonDownScreenPos(self, button, position):
        """Store the button's press location in screen coordinates."""
        self._downs[2][button] = QPoint(position)


class QGraphicsSceneHoverEvent(_MotionEvent):
    """Describe pointer entry, motion, or exit without a mouse grab."""

    def __init__(self, type=QEvent.None_):
        super().__init__(type)


class QGraphicsSceneWheelEvent(_PositionEvent):
    """Describe a wheel motion delivered to a graphics item."""

    buttons, setButtons = _field("buttons", Qt.MouseButtons, Qt.NoButton)
    delta, setDelta = _field("delta", int, 0)
    orientation, setOrientation = _field("orientation", Qt.Orientation, Qt.Vertical)

    def __init__(self, type=QEvent.GraphicsSceneWheel):
        super().__init__(type)


class QGraphicsSceneContextMenuEvent(_PositionEvent):
    """Describe a pointer or keyboard request for a scene context menu."""

    class Reason(IntEnum):
        """Identify the input that requested the menu."""

        Mouse, Keyboard, Other = range(3)

    Mouse, Keyboard, Other = Reason
    reason, setReason = _field("reason", Reason, Other)

    def __init__(self, type=QEvent.GraphicsSceneContextMenu):
        super().__init__(type)


class QGraphicsSceneMoveEvent(QGraphicsSceneEvent):
    """Carry old and new positions for a moved graphics widget."""

    oldPos, setOldPos = _field("oldPos", QPointF)
    newPos, setNewPos = _field("newPos", QPointF)

    def __init__(self):
        super().__init__(QEvent.GraphicsSceneMove)


class QGraphicsSceneResizeEvent(QGraphicsSceneEvent):
    """Carry old and new sizes for a resized graphics widget."""

    oldSize, setOldSize = _field("oldSize", QSizeF)
    newSize, setNewSize = _field("newSize", QSizeF)

    def __init__(self):
        super().__init__(QEvent.GraphicsSceneResize)


class QGraphicsSceneDragDropEvent(_PositionEvent):
    """An item drag phase with locations, data and actions."""

    buttons, setButtons = _field("buttons", Qt.MouseButtons, Qt.NoButton)
    possibleActions, setPossibleActions = _field("possibleActions", Qt.DropActions, Qt.IgnoreAction)
    proposedAction, setProposedAction = _field("proposedAction", Qt.DropAction, Qt.IgnoreAction)
    dropAction, setDropAction = _field("dropAction", Qt.DropAction, Qt.IgnoreAction)

    def __init__(self, type=QEvent.None_):
        super().__init__(type)
        self._mime = self._source = None

    def mimeData(self):
        """Return the dragged MIME data."""
        return self._mime

    def setMimeData(self, data):
        """Set the dragged MIME data."""
        self._mime = data

    def source(self):
        """Return the drag source for an in-process operation."""
        return self._source

    def setSource(self, source):
        """Set the drag source object."""
        self._source = source

    def acceptProposedAction(self):
        """Accept the operation using the offered default action."""
        self.setDropAction(self.proposedAction())
        self.accept()


class QGraphicsSceneHelpEvent(QGraphicsSceneEvent):
    """Request item help at a scene and desktop position."""

    scenePos, setScenePos = _field("scenePos", QPointF)
    screenPos, setScreenPos = _field("screenPos", QPoint)

    def __init__(self, type=QEvent.GraphicsSceneHelp):
        super().__init__(type)
