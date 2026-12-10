"""Public gesture values and registration for custom recognizers."""

from enum import IntEnum, IntFlag
from itertools import count

from kestrelui.core import QObject, QEvent, QPointF, Qt


class QGesture(QObject):
    """Describe the state and policy of one recognized gesture."""

    class GestureCancelPolicy(IntEnum):
        """How an accepted gesture affects competing gestures."""

        CancelNone = 0
        CancelAllInContext = 1

    locals().update(GestureCancelPolicy.__members__)

    _gesture_type = Qt.CustomGesture

    def __init__(self, parent=None):
        super().__init__(parent)
        self._type = self._gesture_type
        self._state = Qt.NoGesture
        self._hot_spot = None
        self._cancel_policy = self.CancelNone

    def state(self):
        """Return the current recognition state."""
        return self._state

    def gestureType(self):
        """Return the built-in or registered gesture type."""
        return self._type

    def hotSpot(self):
        """Return the gesture's desktop anchor."""
        return QPointF() if self._hot_spot is None else QPointF(self._hot_spot)

    def setHotSpot(self, value):
        """Set the gesture's desktop anchor."""
        self._hot_spot = QPointF(value)

    def unsetHotSpot(self):
        """Clear the gesture's desktop anchor."""
        self._hot_spot = None

    def hasHotSpot(self):
        """Return whether a desktop anchor has been set."""
        return self._hot_spot is not None

    def gestureCancelPolicy(self):
        """Return the configured conflict policy."""
        return self._cancel_policy

    def setGestureCancelPolicy(self, policy):
        """Set the configured conflict policy."""
        self._cancel_policy = self.GestureCancelPolicy(policy)


class QPanGesture(QGesture):
    """A translation measured from the beginning of the gesture."""

    _gesture_type = Qt.PanGesture

    def delta(self):
        """Return the change of offset since the previous event."""
        return type(self).offset(self) - type(self).lastOffset(self)


class QPinchGesture(QGesture):
    """A two-finger scale, rotation, and center change."""

    class ChangeFlag(IntFlag):
        """The pinch measurements that changed."""

        ScaleFactorChanged = 1
        RotationAngleChanged = 2
        CenterPointChanged = 4

    ChangeFlags = ChangeFlag
    locals().update(ChangeFlag.__members__)
    _gesture_type = Qt.PinchGesture


class QSwipeGesture(QGesture):
    """A fast directional translation."""

    class SwipeDirection(IntEnum):
        """Directions reported along the individual axes."""

        NoDirection = 0
        Left = 1
        Right = 2
        Up = 3
        Down = 4

    locals().update(SwipeDirection.__members__)
    _gesture_type = Qt.SwipeGesture

    def horizontalDirection(self):
        """Return the direction of the horizontal component."""
        from math import cos, radians
        value = cos(radians(type(self).swipeAngle(self)))
        return self.NoDirection if abs(value) < 1e-8 else self.Right if value > 0 else self.Left

    def verticalDirection(self):
        """Return the direction of the vertical component."""
        from math import radians, sin
        value = sin(radians(type(self).swipeAngle(self)))
        return self.NoDirection if abs(value) < 1e-8 else self.Up if value > 0 else self.Down


class QTapGesture(QGesture):
    """A short touch at a single location."""

    _gesture_type = Qt.TapGesture


class QTapAndHoldGesture(QGesture):
    """A stationary touch recognized after a dwell."""

    _gesture_type = Qt.TapAndHoldGesture
    _timeout = 700

    @staticmethod
    def timeout():
        """Return the hold recognition delay in milliseconds."""
        return QTapAndHoldGesture._timeout

    @staticmethod
    def setTimeout(msecs):
        """Set the hold recognition delay for subsequent sequences."""
        QTapAndHoldGesture._timeout = max(0, int(msecs))


def _field(cls, name, convert, default):
    def get(self):
        return convert(getattr(self, "_" + name, default))

    def set_value(self, value):
        setattr(self, "_" + name, convert(value))

    setter = "set" + name[0].upper() + name[1:]
    get.__name__, set_value.__name__ = name, setter
    get.__doc__, set_value.__doc__ = f"Return the gesture's {name}.", f"Set the gesture's {name}."
    setattr(cls, name, get)
    setattr(cls, setter, set_value)


for _class in (QTapGesture, QTapAndHoldGesture):
    _field(_class, "position", QPointF, QPointF())
for _name in ("lastOffset", "offset"):
    _field(QPanGesture, _name, QPointF, QPointF())
_field(QPanGesture, "acceleration", float, 0.)
_field(QSwipeGesture, "swipeAngle", float, 0.)
for _name in ("startCenterPoint", "lastCenterPoint", "centerPoint"):
    _field(QPinchGesture, _name, QPointF, QPointF())
for _name in ("totalScaleFactor", "lastScaleFactor", "scaleFactor"):
    _field(QPinchGesture, _name, float, 1.)
for _name in ("totalRotationAngle", "lastRotationAngle", "rotationAngle"):
    _field(QPinchGesture, _name, float, 0.)
for _name in ("changeFlags", "totalChangeFlags"):
    _field(QPinchGesture, _name, QPinchGesture.ChangeFlags, 0)


class QGestureEvent(QEvent):
    """Deliver recognized gestures with independent acceptance for each."""

    def __init__(self, gestures):
        super().__init__(QEvent.Gesture)
        self._gestures = list(gestures)
        self._accepted_gestures = {}
        self._widget = None

    def gestures(self):
        """Return all gestures in this delivery."""
        return list(self._gestures)

    def gesture(self, type):
        """Return the gesture of the specified type, if present."""
        return next((g for g in self._gestures if g.gestureType() == type), None)

    def activeGestures(self):
        """Return gestures that were not canceled."""
        return [g for g in self._gestures if g.state() != Qt.GestureCanceled]

    def canceledGestures(self):
        """Return gestures canceled by the recognizer."""
        return [g for g in self._gestures if g.state() == Qt.GestureCanceled]

    def accept(self, gesture=None):
        """Accept the whole event or a gesture object or type."""
        self.setAccepted(gesture, True) if gesture is not None else super().accept()

    def ignore(self, gesture=None):
        """Ignore the whole event or a gesture object or type."""
        self.setAccepted(gesture, False) if gesture is not None else super().ignore()

    def setAccepted(self, *args):
        """Set acceptance of the event or a specific gesture."""
        if len(args) == 1:
            super().setAccepted(args[0])
        else:
            gesture, accepted = args
            type = gesture.gestureType() if isinstance(gesture, QGesture) else gesture
            self._accepted_gestures[type] = bool(accepted)

    def isAccepted(self, gesture=None):
        """Return the acceptance of this event or a specific gesture."""
        if gesture is None:
            return super().isAccepted()
        type = gesture.gestureType() if isinstance(gesture, QGesture) else gesture
        return self._accepted_gestures.get(type, super().isAccepted())

    def widget(self):
        """Return the widget receiving the gesture."""
        return self._widget

    def setWidget(self, widget):
        """Set the widget associated with this gesture event."""
        self._widget = widget

    def mapToGraphicsScene(self, gesturePoint):
        """Map a desktop point through the receiving graphics viewport."""
        widget = self._widget
        view = widget.parentWidget() if widget is not None else None
        for candidate in (widget, view):
            if candidate is not None and hasattr(candidate, "mapToScene"):
                viewport = candidate.viewport()
                return candidate.viewportTransform().inverted()[0].map(viewport.mapFromGlobal(QPointF(gesturePoint)))
        return QPointF()


class QGestureRecognizer:
    """Create and update gesture objects from events for a grab target."""

    class ResultFlag(IntFlag):
        """Recognition state transitions and event consumption hints."""

        Ignore = 1
        MayBeGesture = 2
        TriggerGesture = 4
        FinishGesture = 8
        CancelGesture = 16
        ResultState_Mask = 0xFF
        ConsumeEventHint = 0x100
        ResultHint_Mask = 0xFF00

    Result = ResultFlag
    locals().update(ResultFlag.__members__)
    _registered = {}
    _types = count(int(Qt.CustomGesture) + 1)

    def create(self, target):
        """Create a gesture to be used for one recognition sequence."""
        return QGesture()

    def recognize(self, state, watched, event):
        """Inspect an input event and report the next recognition state."""
        raise NotImplementedError

    def reset(self, state):
        """Reset the state and hot spot of a gesture."""
        state._state = Qt.NoGesture
        state.unsetHotSpot()

    @staticmethod
    def registerRecognizer(recognizer):
        """Register a recognizer and return the type callers can grab."""
        if not isinstance(recognizer, QGestureRecognizer):
            raise TypeError("expected a QGestureRecognizer")
        existing = next((t for t, r in QGestureRecognizer._registered.items() if r is recognizer), None)
        if existing is not None:
            return existing
        type = Qt.GestureType(next(QGestureRecognizer._types))
        QGestureRecognizer._registered[type] = recognizer
        return type

    @staticmethod
    def unregisterRecognizer(type):
        """Remove a previously registered recognizer."""
        QGestureRecognizer._registered.pop(type, None)
