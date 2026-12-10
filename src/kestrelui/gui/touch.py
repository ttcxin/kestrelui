"""Touch devices, contact snapshots, and delivery for GUI windows."""

from enum import IntEnum, IntFlag

from kestrelui.core import QEvent, QPointF, Qt
from kestrelui.platform.base import MouseButtonEvent, MouseMoveEvent, TouchEvent

from .events import QInputEvent


class QPointingDeviceUniqueId:
    """A numeric pointing-device identifier, invalid by default."""

    def __init__(self, other=None):
        self._id = other._id if isinstance(other, QPointingDeviceUniqueId) else -1

    @staticmethod
    def fromNumericId(id):
        """Construct an identifier from a platform number."""
        result = QPointingDeviceUniqueId()
        result._id = int(id)
        return result

    def numericId(self):
        """Return the platform number, or -1 when invalid."""
        return self._id

    def isValid(self):
        """Return whether this identifier has a platform number."""
        return self._id != -1

    def __eq__(self, other):
        return isinstance(other, QPointingDeviceUniqueId) and self._id == other._id

    def __hash__(self):
        return hash(self._id)


class QTouchDevice:
    """Describe the touch hardware associated with a touch sequence."""

    class DeviceType(IntEnum):
        """Direct touchscreen or indirect touchpad."""

        TouchScreen = 0
        TouchPad = 1

    class CapabilityFlag(IntFlag):
        """Data supplied by a touch device."""

        Position = 1
        Area = 2
        Pressure = 4
        Velocity = 8
        RawPositions = 16
        NormalizedPosition = 32
        MouseEmulation = 64

    Capabilities = CapabilityFlag
    locals().update(DeviceType.__members__)
    locals().update(CapabilityFlag.__members__)

    def __init__(self):
        self._name = ""
        self._type = self.TouchScreen
        self._caps = self.Position
        self._maximum = 1

    def name(self):
        """Return the hardware name."""
        return self._name

    def setName(self, name):
        """Set the hardware name."""
        self._name = str(name)

    def type(self):
        """Return the device's direct or indirect type."""
        return self._type

    def setType(self, type):
        """Set the device type."""
        self._type = self.DeviceType(type)

    def capabilities(self):
        """Return the set of supported contact fields."""
        return self._caps

    def setCapabilities(self, capabilities):
        """Set the supported contact fields."""
        self._caps = self.Capabilities(capabilities)

    def maximumTouchPoints(self):
        """Return the number of supported simultaneous contacts."""
        return self._maximum

    def setMaximumTouchPoints(self, maximum):
        """Set the number of supported simultaneous contacts."""
        self._maximum = max(0, int(maximum))

    @staticmethod
    def devices():
        """List the touch devices discovered or registered in this application."""
        from .guiapplication import QGuiApplication
        app = QGuiApplication.instance()
        return list(app._touch_devices.values()) if app is not None else []


class QTouchEvent(QInputEvent):
    """A snapshot of changed and stationary fingers for one target."""

    class TouchPoint:
        """Time-relative positions and state of one finger."""

        def __init__(self, id=-1):
            source = id if isinstance(id, QTouchEvent.TouchPoint) else None
            self._id = source.id() if source else int(id)
            self._state = source.state() if source else Qt.TouchPointStationary
            self._pressure = source.pressure() if source else -1.
            self._points = source._points.copy() if source else {}
            self._unique = source.uniqueId() if source else QPointingDeviceUniqueId()

        def id(self):
            """Return the stable ID of this contact."""
            return self._id

        def setId(self, id):
            """Set the stable contact ID."""
            self._id = int(id)

        def state(self):
            """Return the contact state in this event."""
            return self._state

        def setState(self, state):
            """Set the contact state."""
            self._state = Qt.TouchPointState(state)

        def pressure(self):
            """Return normalized pressure, or -1 if unavailable."""
            return self._pressure

        def setPressure(self, pressure):
            """Set normalized pressure."""
            self._pressure = float(pressure)

        def uniqueId(self):
            """Return the hardware contact identifier when available."""
            return QPointingDeviceUniqueId(self._unique)

        def setUniqueId(self, id):
            """Set a hardware identifier or numeric ID."""
            self._unique = (QPointingDeviceUniqueId(id) if isinstance(id, QPointingDeviceUniqueId)
                            else QPointingDeviceUniqueId.fromNumericId(id))

    def __init__(self, eventType, device=None, modifiers=Qt.NoModifier,
                 touchPointStates=Qt.TouchPointStates(0), touchPoints=()):
        super().__init__(eventType, modifiers)
        self._device = device
        self._points = [self.TouchPoint(point) for point in touchPoints]
        self._states = Qt.TouchPointStates(touchPointStates)
        self._window = self._target = None

    def device(self):
        """Return the input device."""
        return self._device

    def setDevice(self, device):
        """Replace the device associated with this event."""
        if device is not None and not isinstance(device, QTouchDevice):
            raise TypeError("expected a QTouchDevice or None")
        self._device = device

    def touchPoints(self):
        """Return copies of all contact snapshots."""
        return [self.TouchPoint(point) for point in self._points]

    def touchPointStates(self):
        """Return the union of the contact states."""
        return self._states

    def window(self):
        """Return the QWindow receiving this sequence."""
        return self._window

    def target(self):
        """Return the object receiving this event."""
        return self._target


def _point_accessors(name):
    def get(self):
        return QPointF(self._points.get(name, QPointF()))

    def set_point(self, pos):
        self._points[name] = QPointF(pos)

    setter = "set" + name[0].upper() + name[1:]
    get.__name__, set_point.__name__ = name, setter
    get.__doc__ = f"Return the contact's {name} coordinates."
    set_point.__doc__ = f"Set the contact's {name} coordinates."
    setattr(QTouchEvent.TouchPoint, name, get)
    setattr(QTouchEvent.TouchPoint, setter, set_point)


_COORDINATES = {
    "pos": "Pos", "scenePos": "ScenePos", "screenPos": "ScreenPos", "normalizedPos": "NormalizedPos",
}
for _name, _capitalized in _COORDINATES.items():
    for _prefix in ("", "start", "last"):
        _point_accessors(_prefix + _capitalized if _prefix else _name)


class _TouchSequence:
    def __init__(self, window, widget, device):
        self.window, self.target, self.device = window, widget, device
        self.points = {}
        self.receiver = None
        self.primary = None
        self.mouse = False

    def _snapshot(self, target, contact, old):
        window = self.window
        point = QTouchEvent.TouchPoint(contact.id)
        point.setState(contact.state)
        point.setPressure(contact.pressure)
        point.setUniqueId(contact.id)
        pos = QPointF(contact.x * window.width(), contact.y * window.height())
        screen = window.mapToGlobal(pos)
        for name, value in zip(_COORDINATES.values(),
                               (target.mapFromGlobal(screen), pos, screen, QPointF(contact.x, contact.y))):
            getattr(point, "set" + name)(value)
            # Preserve historical screen positions when the target moves.
            if old is not None and name == "Pos":
                start = target.mapFromGlobal(old.startScreenPos())
                last = target.mapFromGlobal(old.screenPos())
            else:
                start = value if old is None else getattr(old, "start" + name)()
                last = value if old is None else getattr(old, name[0].lower() + name[1:])()
            getattr(point, "setStart" + name)(start)
            getattr(point, "setLast" + name)(last)
        return point

    def event(self, app, raw, target, kind):
        modifiers = app.keyboardModifiers()
        points = []
        states = Qt.TouchPointStates(0)
        for id, (contact, old) in self.points.items():
            point = self._snapshot(target, contact, old)
            states |= point.state()
            points.append(point)
        event = QTouchEvent(kind, self.device, modifiers, states, () if raw.cancel else points)
        event._window = self.window
        event._target = target
        event._spontaneous = True
        event.setTimestamp(round(app._clock() * 1000))
        return event


def _route_touch(app, window, raw: TouchEvent):
    key = raw.window_id, raw.device_id
    sequence = app._touch_sequences.get(key)
    if sequence is None:
        first = next((c for c in raw.contacts if c.state == Qt.TouchPointPressed), None)
        if first is None or not window.isVisible():
            return
        target = app._touch_target(window, QPointF(first.x * window.width(), first.y * window.height()))
        if target is None:
            return
        handle = window.windowHandle() if hasattr(window, "windowHandle") else window
        device = app._touch_devices.get(raw.device_id)
        if device is None:
            device = QTouchDevice()
            device.setName("SDL touch device")
            device.setType(raw.device_type)
            device.setCapabilities(device.Position | device.Pressure | device.NormalizedPosition)
            app._touch_devices[raw.device_id] = device
        sequence = app._touch_sequences[key] = _TouchSequence(handle, target, device)
        sequence.primary = first.id
        beginning = True
    else:
        beginning = False

    target = sequence.target
    if target._deleted or (not raw.cancel and not target.isVisible()):
        app._touch_sequences.pop(key, None)
        return
    for contact in raw.contacts:
        previous = sequence.points.get(contact.id)
        if previous is not None or contact.state == Qt.TouchPointPressed:
            sequence.points[contact.id] = contact, previous[1] if previous is not None else None
    if not beginning and not sequence.points and not raw.cancel:
        return
    active = sum(c.state != Qt.TouchPointReleased for c, _ in sequence.points.values())
    sequence.device.setMaximumTouchPoints(max(sequence.device.maximumTouchPoints(), active))
    kind = (QEvent.TouchCancel if raw.cancel else QEvent.TouchBegin if beginning else
            QEvent.TouchUpdate if active else QEvent.TouchEnd)
    gesture_consumed = app._recognize_touch(target, sequence.event(app, raw, target, kind))
    if beginning and not gesture_consumed:
        for receiver in app._touch_receivers(target):
            event = sequence.event(app, raw, receiver, kind)
            handled = app.sendEvent(receiver, event)
            if handled and event.isAccepted():
                sequence.receiver = receiver
                break
    elif not beginning and sequence.receiver is not None and not sequence.receiver._deleted:
        app.sendEvent(sequence.receiver, sequence.event(app, raw, sequence.receiver, kind))

    primary = sequence.points.get(sequence.primary)
    if beginning:
        sequence.mouse = (not gesture_consumed and sequence.receiver is None and
                          app.testAttribute(Qt.AA_SynthesizeMouseForUnhandledTouchEvents))
    if primary is not None and sequence.mouse:
        contact = primary[0]
        state = contact.state
        raw_args = (raw.window_id, contact.x * window.width(), contact.y * window.height())
        source = Qt.MouseEventSynthesizedByQt
        mods = app.keyboardModifiers()
        if raw.cancel or state in (Qt.TouchPointPressed, Qt.TouchPointReleased):
            pressed = not raw.cancel and state == Qt.TouchPointPressed
            app._touch_mouse(window, MouseButtonEvent(*raw_args, Qt.LeftButton, pressed, 1,
                                                       Qt.LeftButton if pressed else Qt.NoButton, mods, source))
            sequence.mouse = pressed
        elif state == Qt.TouchPointMoved:
            app._touch_mouse(window, MouseMoveEvent(*raw_args, Qt.LeftButton, mods, source))

    if raw.cancel or not active:
        app._touch_sequences.pop(key, None)
    else:
        from dataclasses import replace
        sequence.points = {
            id: (replace(contact, state=Qt.TouchPointStationary), sequence._snapshot(target, contact, old))
            for id, (contact, old) in sequence.points.items() if contact.state != Qt.TouchPointReleased
        }
