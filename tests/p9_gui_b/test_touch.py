"""Raw touch snapshots, SDL decoding, and whole-sequence gesture recognition."""

from itertools import product
from math import cos, radians, sin
from types import SimpleNamespace

import pytest

from kestrelui.QtCore import QEvent, QPoint, QPointF, Qt
from kestrelui.QtGui import QPointingDeviceUniqueId, QTouchDevice
from kestrelui.QtWidgets import QGesture, QGestureEvent, QGestureRecognizer, QTapAndHoldGesture, QWidget
from kestrelui.platform.base import MultiGestureEvent, TouchEvent
from kestrelui.platform.sdl2 import _bindings as sdl
from kestrelui.platform.sdl2.backend import SdlPlatform
from kestrelui.test import QTest, offscreen


class InputRecorder(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.contacts = []
        self.mouse = []
        self.gestures = []

    def touchEvent(self, event):
        self.contacts.append(event)

    def mousePressEvent(self, event):
        self.mouse.append(event)

    def mouseMoveEvent(self, event):
        self.mouse.append(event)

    def mouseReleaseEvent(self, event):
        self.mouse.append(event)

    def event(self, event):
        if event.type() == QEvent.Gesture:
            for gesture in event.gestures():
                self.gestures.append((gesture.gestureType(), gesture.state(), {
                    Qt.PanGesture: lambda: gesture.offset(),
                    Qt.PinchGesture: lambda: (gesture.scaleFactor(), gesture.rotationAngle()),
                    Qt.SwipeGesture: lambda: (gesture.horizontalDirection(), gesture.verticalDirection()),
                    Qt.TapGesture: lambda: gesture.position(),
                    Qt.TapAndHoldGesture: lambda: gesture.position(),
                }.get(gesture.gestureType(), lambda: gesture.hotSpot())()))
            return True
        return super().event(event)


def _show(app, widget):
    widget.resize(310, 250)
    widget.move(30, 40)
    widget.show()
    app.processEvents()


@pytest.mark.parametrize("dpr", (1, 2))
@pytest.mark.parametrize("ids", ((1, 2), (7, 0), (1000, 2000), (55, -40)))
@pytest.mark.parametrize("delta", ((11, 0), (0, 8), (-10, 20), (12, -11)))
def test_two_contacts_track_states_local_screen_and_normalized_positions(dpr, ids, delta):
    with offscreen(dpr=dpr) as app:
        host = QWidget()
        child = InputRecorder(host)
        child.setGeometry(7, 21, 200, 180)
        child.setAttribute(Qt.WA_AcceptTouchEvents)
        _show(app, host)
        device = QTest.createTouchDevice()
        a, b = ids
        start, still = QPoint(30, 50), QPoint(62, 69)
        finish = start + QPoint(*delta)
        QTest.touchEvent(child, device).press(a, start, pressure=.4).press(b, still).commit()
        QTest.touchEvent(child, device).move(a, finish, pressure=.6).stationary(b).commit()
        QTest.touchEvent(child, device).release(a, finish).release(b, still).commit()
        assert [event.type() for event in child.contacts] == [QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd]
        begin, update, end = child.contacts
        assert [p.id() for p in begin.touchPoints()] == list(ids)
        assert begin.touchPointStates() == Qt.TouchPointPressed
        assert update.touchPointStates() == Qt.TouchPointMoved | Qt.TouchPointStationary
        assert end.touchPointStates() == Qt.TouchPointReleased
        assert update.device() is device and update.target() is child
        assert update.window() is host.windowHandle()
        point, stationary = update.touchPoints()
        assert point.pos().toPoint() == finish
        assert point.startPos().toPoint() == point.lastPos().toPoint() == start
        assert point.screenPos().toPoint() == child.mapToGlobal(finish)
        assert point.pressure() == pytest.approx(.6)
        assert stationary.pos().toPoint() == still
        assert point.normalizedPos().x() == pytest.approx((finish.x() + 7) / host.width())
        assert point.uniqueId() == QPointingDeviceUniqueId.fromNumericId(a)
        assert device in QTouchDevice.devices() and device.maximumTouchPoints() >= 2


@pytest.mark.parametrize("enabled,accept,device_type", list(product(
    (True, False), (True, False), (QTouchDevice.TouchPad, QTouchDevice.TouchScreen),
)))
def test_only_unaccepted_contacts_can_synthesize_mouse(enabled, accept, device_type):
    with offscreen() as app:
        old = app.testAttribute(Qt.AA_SynthesizeMouseForUnhandledTouchEvents)
        app.setAttribute(Qt.AA_SynthesizeMouseForUnhandledTouchEvents, enabled)
        try:
            target = InputRecorder()
            target.setAttribute(Qt.WA_AcceptTouchEvents, accept)
            _show(app, target)
            device = QTest.createTouchDevice(device_type)
            QTest.touchEvent(target, device).press(11, QPoint(25, 25)).commit()
            QTest.touchEvent(target, device).move(11, QPoint(37, 30)).commit()
            QTest.touchEvent(target, device).release(11, QPoint(42, 32)).commit()
            assert bool(target.contacts) == accept
            if not accept and enabled:
                assert [m.type() for m in target.mouse] == [
                    QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.MouseButtonRelease,
                ]
                assert all(m.source() == Qt.MouseEventSynthesizedByQt for m in target.mouse)
                assert [m.pos() for m in target.mouse] == [QPoint(25, 25), QPoint(37, 30), QPoint(42, 32)]
            else:
                assert not target.mouse
        finally:
            app.setAttribute(Qt.AA_SynthesizeMouseForUnhandledTouchEvents, old)


@pytest.mark.parametrize("event_type,field", [
    (sdl.SDL_MOUSEBUTTONDOWN, "button"), (sdl.SDL_MOUSEBUTTONUP, "button"),
    (sdl.SDL_MOUSEMOTION, "motion"), (sdl.SDL_MOUSEWHEEL, "wheel"),
])
@pytest.mark.parametrize("device", (0, 1, 27, sdl.SDL_TOUCH_MOUSEID))
def test_sdl_mouse_decode_ignores_only_touch_mouse(event_type, field, device):
    platform = object.__new__(SdlPlatform)
    platform._version = 2, 26, 0
    platform._wake_event = 0x8123
    platform._sdl = SimpleNamespace(SDL_GetModState=lambda: 0)
    platform._buttons = 0
    platform._capture_buttons = lambda value: None
    event = sdl.SDL_Event(type=event_type)
    getattr(event, field).which = device
    raw = platform._translate(event, {})
    assert (raw is None) == (device == sdl.SDL_TOUCH_MOUSEID)


@pytest.mark.parametrize("event_type,state", [
    (sdl.SDL_FINGERDOWN, Qt.TouchPointPressed), (sdl.SDL_FINGERMOTION, Qt.TouchPointMoved),
    (sdl.SDL_FINGERUP, Qt.TouchPointReleased),
])
@pytest.mark.parametrize("id", (5, 2**40, -7, -1))
def test_sdl_finger_layout_keeps_64_bit_ids_and_contact_fields(event_type, state, id):
    platform = object.__new__(SdlPlatform)
    platform._sdl = SimpleNamespace(SDL_GetTouchDeviceType=lambda device: 1)
    platform._wake_event = 0x8123
    event = sdl.SDL_Event(type=event_type)
    native = event.tfinger
    native.touchId = id
    native.fingerId = 2**40 + 88
    native.x, native.y, native.pressure = .2, .7, .4
    native.windowID = 19
    raw = platform._translate(event, {})
    if id == sdl.SDL_MOUSE_TOUCHID:
        assert raw is None
    else:
        assert isinstance(raw, TouchEvent)
        assert (raw.window_id, raw.device_id, raw.device_type) == (19, id, QTouchDevice.TouchPad)
        contact = raw.contacts[0]
        assert contact.state == state
        assert contact.id == 2**40 + 88
        assert (contact.x, contact.y, contact.pressure) == pytest.approx((.2, .7, .4))


@pytest.mark.parametrize("scale", (.5, .8, 1.15, 1.7, 2.5, 3.))
@pytest.mark.parametrize("angle", (-115, -45, -10, 10, 45, 115))
def test_pinch_reports_distance_and_rotation_from_point_geometry(scale, angle):
    with offscreen() as app:
        target = InputRecorder()
        target.setAttribute(Qt.WA_AcceptTouchEvents)
        target.grabGesture(Qt.PinchGesture)
        _show(app, target)
        device = QTest.createTouchDevice()
        a, b = QPointF(120, 120), QPointF(160, 120)
        direction = QPointF(cos(radians(angle)), sin(radians(angle))) * (40 * scale)
        QTest.touchEvent(target, device).press(1, a).press(2, b).commit()
        QTest.touchEvent(target, device).move(2, a + direction).commit()
        QTest.touchEvent(target, device).release(1, a).release(2, a + direction).commit()
        assert [entry[1] for entry in target.gestures] == [Qt.GestureStarted, Qt.GestureFinished]
        assert target.gestures[0][2] == pytest.approx((scale, angle), rel=.02)


@pytest.mark.parametrize("delta,direction", [
    ((75, 0), (2, 0)), ((-75, 0), (1, 0)), ((0, 75), (0, 4)), ((0, -75), (0, 3)),
    ((75, -20), (2, 3)), ((-75, 20), (1, 4)),
])
def test_pan_and_swipe_direction_share_the_injected_timebase(delta, direction):
    clock = [0.]
    with offscreen(clock=lambda: clock[0]) as app:
        target = InputRecorder()
        target.grabGesture(Qt.PanGesture)
        target.grabGesture(Qt.SwipeGesture)
        _show(app, target)
        device = QTest.createTouchDevice()
        start = QPoint(100, 100)
        finish = start + QPoint(*delta)
        QTest.touchEvent(target, device).press(9, start).commit()
        clock[0] = .05
        QTest.touchEvent(target, device).move(9, finish).commit()
        clock[0] = .1
        QTest.touchEvent(target, device).release(9, finish).commit()
        pan = [entry for entry in target.gestures if entry[0] == Qt.PanGesture]
        assert [entry[1] for entry in pan] == [Qt.GestureStarted, Qt.GestureFinished]
        assert pan[0][2].toPoint() == QPoint(*delta)
        swipe = next(entry for entry in target.gestures if entry[0] == Qt.SwipeGesture)
        assert swipe[2] == direction


@pytest.mark.parametrize("dwell", (.04, .1, .275, .7, 1.2))
@pytest.mark.parametrize("hold", (True, False))
def test_tap_or_hold_fires_once(dwell, hold):
    clock = [0.]
    old = QTapAndHoldGesture.timeout()
    QTapAndHoldGesture.setTimeout(round(dwell * 1000))
    try:
        with offscreen(clock=lambda: clock[0]) as app:
            target = InputRecorder()
            target.grabGesture(Qt.TapGesture)
            target.grabGesture(Qt.TapAndHoldGesture)
            _show(app, target)
            device = QTest.createTouchDevice()
            point = QPoint(33, 38)
            QTest.touchEvent(target, device).press(8, point).commit()
            clock[0] = dwell - .002
            app.processEvents()
            assert not target.gestures
            if hold:
                clock[0] = dwell + .017
                app.processEvents()
                assert target.gestures == [(Qt.TapAndHoldGesture, Qt.GestureFinished, QPointF(point))]
            QTest.touchEvent(target, device).release(8, point).commit()
            expected = Qt.TapAndHoldGesture if hold else Qt.TapGesture
            assert target.gestures == [(expected, Qt.GestureFinished, QPointF(point))]
    finally:
        QTapAndHoldGesture.setTimeout(old)


@pytest.mark.parametrize("consume", (True, False))
def test_custom_recognizer_lifecycle_and_consumption(consume):
    calls = []

    class Recognizer(QGestureRecognizer):
        def create(self, target):
            calls.append("create")
            return QGesture()

        def recognize(self, state, watched, event):
            calls.append(event.type())
            state.setHotSpot(event.touchPoints()[0].screenPos())
            result = self.FinishGesture if event.type() == QEvent.TouchEnd else self.TriggerGesture
            return result | self.ConsumeEventHint if consume else result

        def reset(self, state):
            calls.append("reset")
            super().reset(state)

    kind = QGestureRecognizer.registerRecognizer(Recognizer())
    try:
        with offscreen() as app:
            target = InputRecorder()
            target.grabGesture(kind)
            _show(app, target)
            device = QTest.createTouchDevice()
            QTest.touchEvent(target, device).press(1, QPoint(50, 40)).commit()
            QTest.touchEvent(target, device).move(1, QPoint(65, 50)).commit()
            QTest.touchEvent(target, device).release(1, QPoint(65, 50)).commit()
            assert calls == ["create", QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd, "reset"]
            assert [g[1] for g in target.gestures] == [Qt.GestureStarted, Qt.GestureUpdated, Qt.GestureFinished]
            assert bool(target.mouse) != consume
    finally:
        QGestureRecognizer.unregisterRecognizer(kind)


@pytest.mark.parametrize("dx,angle", ((.01, 15), (-.03, -25), (.16, -80), (-.12, 90)))
def test_sdl_multigesture_used_when_raw_finger_pair_is_unavailable(dx, angle):
    clock = [0.]
    with offscreen(clock=lambda: clock[0]) as app:
        target = InputRecorder()
        target.grabGesture(Qt.PinchGesture)
        _show(app, target)
        app._platform.inject(MultiGestureEvent(target.winId(), 3, .5, .5, dx, radians(angle), 2))
        app.processEvents()
        assert target.gestures[0][2] == pytest.approx((1. + dx, angle))
        clock[0] = .2
        app.processEvents()
        assert target.gestures[-1][1] == Qt.GestureFinished


def test_gesture_acceptance_is_independent_by_object_and_type():
    first, second = QGesture(), QGesture()
    first._type, second._type = Qt.TapGesture, Qt.PanGesture
    second._state = Qt.GestureCanceled
    event = QGestureEvent([first, second])
    event.ignore(first)
    assert not event.isAccepted(Qt.TapGesture)
    assert event.isAccepted(second)
    assert event.activeGestures() == [first]
    assert event.canceledGestures() == [second]
