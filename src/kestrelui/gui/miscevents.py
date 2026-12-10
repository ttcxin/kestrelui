"""Constructible input and drag events for optional platform capabilities."""

from enum import IntEnum

from kestrelui.core import QEvent, QPointF, Qt

from .events import QInputEvent, QSinglePointEvent


class QIconDragEvent(QEvent):
    """An accepted window-icon drag event for application-supplied delivery."""

    def __init__(self):
        super().__init__(QEvent.IconDrag)
        self.accept()


class QNativeGestureEvent(QInputEvent):
    """A native gesture carrying positions and a scalar gesture value."""

    def __init__(self, type, *args):
        super().__init__(QEvent.NativeGesture)
        if len(args) == 7:
            device, *args = args
        else:
            device = None
        local, window, screen, value, sequence, integer = args
        self._gesture = Qt.NativeGestureType(type)
        self._device = device
        self._local, self._window, self._screen = map(QPointF, (local, window, screen))
        self._value, self._sequence, self._integer = float(value), int(sequence), int(integer)

    def device(self):
        """Return the touch device that supplied the gesture, if known."""
        return self._device

    def gestureType(self):
        """Return the interpreted gesture kind."""
        return self._gesture

    def value(self):
        """Return the gesture-specific scalar, such as a rotation delta."""
        return self._value

    def localPos(self):
        """Return the fractional position relative to the receiver."""
        return QPointF(self._local)

    def windowPos(self):
        """Return the fractional position relative to the window."""
        return QPointF(self._window)

    def screenPos(self):
        """Return the fractional screen position."""
        return QPointF(self._screen)

    def pos(self):
        """Return the rounded local position."""
        return self._local.toPoint()

    def globalPos(self):
        """Return the rounded screen position."""
        return self._screen.toPoint()


class QTabletEvent(QSinglePointEvent):
    """A pen or tablet event with pressure, position, and device metadata."""

    class TabletDevice(IntEnum):
        """Kinds of tablet devices."""

        NoDevice, Puck, Stylus, Airbrush, FourDMouse, XFreeEraser, RotationStylus = range(7)

    class PointerType(IntEnum):
        """Kinds of tip or pointing end."""

        UnknownPointer, Pen, Cursor, Eraser = range(4)

    locals().update(TabletDevice.__members__)
    locals().update(PointerType.__members__)

    def __init__(self, type, pos, globalPos, device, pointerType, pressure, xTilt, yTilt,
                 tangentialPressure, rotation, z, keyState, uniqueID,
                 button=Qt.NoButton, buttons=Qt.NoButton):
        super().__init__(type, keyState)
        self._pos, self._global = QPointF(pos), QPointF(globalPos)
        self._device, self._pointer = self.TabletDevice(device), self.PointerType(pointerType)
        self._pressure, self._tangential = float(pressure), float(tangentialPressure)
        self._xtilt, self._ytilt, self._z = int(xTilt), int(yTilt), int(z)
        self._rotation, self._identity = float(rotation), int(uniqueID)
        self._button, self._buttons = Qt.MouseButton(button), Qt.MouseButtons(buttons)

    def pos(self):
        """Return the rounded local position."""
        return self._pos.toPoint()

    def globalPos(self):
        """Return the rounded screen position."""
        return self._global.toPoint()

    def posF(self):
        """Return the fractional local position."""
        return QPointF(self._pos)

    def scenePosition(self):
        """Return the fractional local position carried by the tablet event."""
        return QPointF(self._pos)

    position = posF

    def globalPosF(self):
        """Return the fractional screen position."""
        return QPointF(self._global)

    globalPosition = globalPosF

    def x(self):
        """Return the rounded local horizontal coordinate."""
        return self.pos().x()

    def y(self):
        """Return the rounded local vertical coordinate."""
        return self.pos().y()

    def globalX(self):
        """Return the rounded screen horizontal coordinate."""
        return self.globalPos().x()

    def globalY(self):
        """Return the rounded screen vertical coordinate."""
        return self.globalPos().y()

    def hiResGlobalX(self):
        """Return the screen horizontal coordinate with fractional precision."""
        return self._global.x()

    def hiResGlobalY(self):
        """Return the screen vertical coordinate with fractional precision."""
        return self._global.y()

    def deviceType(self):
        """Return the tablet device kind."""
        return self._device

    device = deviceType

    def pointerType(self):
        """Return the pointing end that generated the event."""
        return self._pointer

    def pressure(self):
        """Return the normalized tip pressure."""
        return self._pressure

    def tangentialPressure(self):
        """Return the tangential pressure reported by the device."""
        return self._tangential

    def rotation(self):
        """Return the rotation angle in degrees."""
        return self._rotation

    def xTilt(self):
        """Return the horizontal tilt in degrees."""
        return self._xtilt

    def yTilt(self):
        """Return the vertical tilt in degrees."""
        return self._ytilt

    def z(self):
        """Return the device's third coordinate."""
        return self._z

    def uniqueId(self):
        """Return the device identifier carried by this event."""
        return self._identity

    def button(self):
        """Return the button that changed, if applicable."""
        return self._button if self.type() in (QEvent.TabletPress, QEvent.TabletRelease) else Qt.NoButton

    def buttons(self):
        """Return all buttons held at the time of the event."""
        return self._buttons
