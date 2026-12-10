"""Test helpers that exercise the offscreen platform's event queue."""

from enum import IntEnum
from time import monotonic
from warnings import warn

from kestrelui.core import QEventLoop, QPoint, QPointF, Qt, QTimer
from kestrelui.gui import QKeySequence
from kestrelui.gui.touch import QTouchDevice
from kestrelui.platform.base import (
    ExternalDropEvent, KeyEvent, MouseButtonEvent, MouseMoveEvent, TextEditingEvent, TextInputEvent, TouchContact, TouchEvent,
)
from kestrelui.platform.offscreen import OffscreenPlatform
from kestrelui.widgets import QApplication


def _inject(widget, make_events, delay=-1, *, key_target=None):
    app = widget._kestrel_app
    if not isinstance(app._platform, OffscreenPlatform):
        raise RuntimeError(
            "QTest input requires the offscreen platform. "
            "Set KESTRELUI_PLATFORM=offscreen before creating QApplication "
            "or use kestrelui.test.offscreen_fixture in pytest."
        )
    if delay > 0:
        QTest.qWait(delay)
    previous = getattr(app, "_test_keyboard_target", None)
    if key_target is not None:
        app._test_keyboard_target = key_target
    try:
        for event in make_events(type(widget).winId(widget)):
            app._platform.inject(event)
        type(app).processEvents()
    finally:
        if key_target is not None:
            app._test_keyboard_target = previous


def _mouse(widget, button, modifier, pos, delay, sequence):
    modifier |= getattr(widget._kestrel_app, "_test_held_modifiers", Qt.NoModifier)
    if hasattr(widget, "window"):
        local = type(widget).rect(widget).center() if pos is None else QPoint(pos)
        point = type(widget).mapTo(widget, type(widget).window(widget), local)
    else:
        point = QPoint(widget.width() // 2, widget.height() // 2) if pos is None else QPoint(pos)

    def make_events(window_id):
        held = type(widget._kestrel_app).mouseButtons()
        for pressed in sequence:
            if pressed is None:
                yield MouseMoveEvent(window_id, point.x(), point.y(), held, modifier)
            else:
                held = held | button if pressed else held & ~button
                yield MouseButtonEvent(window_id, point.x(), point.y(), button, pressed, 1,
                                       held, modifier)

    _inject(widget, make_events, delay)


def simulateExternalDrop(window, pos, mime):
    """Inject one external MIME drop at a window-local logical position."""
    _inject(window, lambda wid: [ExternalDropEvent(wid, pos.x(), pos.y(), mime)])


def _wait_for(predicate, timeout):
    deadline = monotonic() + max(0, timeout) / 1000
    while True:
        QApplication.processEvents()
        if predicate():
            return True
        remaining = (deadline - monotonic()) * 1000
        if remaining <= 0:
            return False
        QTest.qWait(min(10, max(1, int(remaining))))


class QTest:
    """Inject platform input and wait for event-loop conditions."""

    @staticmethod
    def createTouchDevice(type=QTouchDevice.TouchScreen):
        """Create and register an offscreen touch device."""
        device = QTouchDevice()
        device.setType(type)
        device.setName("QTest touch device")
        app = QApplication.instance()
        app._touch_devices[id(device)] = device
        return device

    @staticmethod
    def touchEvent(widget, device, autoCommit=True):
        """Build a batch of offscreen contact changes for a widget or window."""
        return _TouchSequence(widget, device, autoCommit)

    @staticmethod
    def mouseClick(widget, button=Qt.LeftButton, modifier=Qt.NoModifier, pos=None, delay=-1):
        """Send a mouse press and release at the given local point."""
        _mouse(widget, button, modifier, pos, delay, (True, False))

    @staticmethod
    def mousePress(widget, button=Qt.LeftButton, modifier=Qt.NoModifier, pos=None, delay=-1):
        """Press a mouse button at the given local point."""
        _mouse(widget, button, modifier, pos, delay, (True,))

    @staticmethod
    def mouseRelease(widget, button=Qt.LeftButton, modifier=Qt.NoModifier, pos=None, delay=-1):
        """Release a mouse button at the given local point."""
        _mouse(widget, button, modifier, pos, delay, (False,))

    @staticmethod
    def mouseMove(widget, pos=None, delay=-1, *, modifier=None):
        """Move the pointer to the given local point."""
        _mouse(widget, Qt.NoButton, type(widget._kestrel_app).keyboardModifiers() if modifier is None else modifier,
               pos, delay, (None,))

    @staticmethod
    def mouseDClick(widget, button=Qt.LeftButton, modifier=Qt.NoModifier, pos=None, delay=-1):
        """Send two clicks in one batch so the kernel recognizes a double click."""
        _mouse(widget, button, modifier, pos, delay, (True, False, True, False))

    simulateExternalDrop = staticmethod(simulateExternalDrop)

    @staticmethod
    def qWait(ms):
        """Process events while waiting for the given number of milliseconds."""
        if ms <= 0:
            QApplication.processEvents()
        else:
            loop = QEventLoop()
            QTimer.singleShot(ms, loop.quit)
            loop.exec()

    @staticmethod
    def qWaitForWindowExposed(widget, timeout=5000):
        """Wait until the widget's window is visible and exposed."""
        def is_exposed():
            window = widget.windowHandle() if hasattr(widget, "windowHandle") else widget
            return widget.isVisible() and window is not None and window.isExposed()

        return _wait_for(is_exposed, timeout)

    @staticmethod
    def qWaitForWindowActive(widget, timeout=5000):
        """Wait for the containing window to become active."""
        return _wait_for(widget.isActiveWindow if hasattr(widget, "isActiveWindow") else widget.isActive, timeout)


    class KeyAction(IntEnum):
        """Describe the action injected for a key."""

        Press = 0
        Release = 1
        Click = 2
        Shortcut = 3

    Press, Release, Click, Shortcut = KeyAction

    @staticmethod
    def _inject_keys(widget, events, delay):
        _inject(widget, events, delay)

    @classmethod
    def keyEvent(cls, action, widget, key, modifier=Qt.NoModifier, delay=-1):
        """Inject a key press, release, or press-and-release pair."""
        action = QTest.KeyAction(action)
        key, modifier, text = _test_key(key, modifier)
        held = getattr(widget._kestrel_app, "_test_held_modifiers", Qt.NoModifier)
        bit = _MODIFIER_KEYS.get(key, Qt.NoModifier)
        if action == QTest.Press:
            held |= bit
        elif action == QTest.Release:
            held &= ~bit
        widget._kestrel_app._test_held_modifiers = held
        cls._inject_keys(widget, lambda wid: _key_events(wid, action, key, modifier | held, text), delay)

    @classmethod
    def keyPress(cls, widget, key, modifier=Qt.NoModifier, delay=-1):
        """Inject a key press."""
        cls.keyEvent(QTest.Press, widget, key, modifier, delay)

    @classmethod
    def keyRelease(cls, widget, key, modifier=Qt.NoModifier, delay=-1):
        """Inject a key release."""
        cls.keyEvent(QTest.Release, widget, key, modifier, delay)

    @classmethod
    def keyClick(cls, widget, key, modifier=Qt.NoModifier, delay=-1):
        """Inject a key press and release."""
        cls.keyEvent(QTest.Click, widget, key, modifier, delay)

    @classmethod
    def keyClicks(cls, widget, text, modifier=Qt.NoModifier, delay=-1):
        """Type text with paired ASCII events and standalone Unicode commits."""
        def make_events(window_id):
            for char in text:
                key, mods, committed = _test_key(char, modifier)
                yield from _key_events(window_id, QTest.Click, key, mods, committed)

        if delay > 0:
            for char in text:
                cls.keyClick(widget, char, modifier, delay)
        else:
            cls._inject_keys(widget, make_events, delay)

    @classmethod
    def keySequence(cls, widget, sequence, delay=-1):
        """Type each chord of a key sequence."""
        sequence = QKeySequence(sequence)
        for index in range(sequence.count()):
            chord = int(sequence[index])
            mods = chord & int(Qt.KeyboardModifierMask)
            cls.keyClick(widget, chord & ~int(Qt.KeyboardModifierMask), mods, delay)

    @staticmethod
    def inputMethod(widget, preedit="", commit="", *, cursor=None, selection_length=0):
        """Send preedit and commit events through the platform input method."""
        if cursor is None:
            cursor = len(preedit)

        def make_events(window_id):
            yield TextEditingEvent(window_id, preedit, cursor, selection_length)
            if commit:
                yield TextInputEvent(window_id, commit)

        _inject(widget, make_events)

    @staticmethod
    def qWarn(message):
        """Emit a test warning unless it matches an expected message."""
        text = message.decode() if isinstance(message, bytes) else str(message)
        for index, expected in enumerate(_ignored_warnings):
            if (expected.search(text) if hasattr(expected, "search") else expected == text):
                _ignored_warnings.pop(index)
                return
        warn(text, UserWarning, stacklevel=2)

    @staticmethod
    def ignoreMessage(messageType, message):
        """Ignore one matching warning emitted by qWarn."""
        if int(messageType) == 1:
            _ignored_warnings.append(message.decode() if isinstance(message, bytes) else message)


class _TouchSequence:
    """Collect changes made together in a single platform event."""

    def __init__(self, widget, device, auto_commit):
        self._widget, self._device = widget, device
        self._auto_commit = auto_commit
        self._contacts = {}

    def __del__(self):
        if self._auto_commit and self._contacts and not self._widget._deleted:
            self.commit()

    def _change(self, id, state, pos, widget, pressure):
        window = self._widget.window() if hasattr(self._widget, "window") else self._widget
        source = self._widget if widget is None else widget
        point = window.mapFromGlobal(source.mapToGlobal(QPointF(pos)))
        self._contacts[id] = TouchContact(int(id), state, point.x() / max(1, window.width()),
                                          point.y() / max(1, window.height()), float(pressure))
        return self

    def press(self, touchId, pos, widget=None, *, pressure=1.):
        """Add a finger at a local point."""
        return self._change(touchId, Qt.TouchPointPressed, pos, widget, pressure)

    def move(self, touchId, pos, widget=None, *, pressure=1.):
        """Move an existing finger to a local point."""
        return self._change(touchId, Qt.TouchPointMoved, pos, widget, pressure)

    def release(self, touchId, pos, widget=None):
        """Release a finger at a local point."""
        return self._change(touchId, Qt.TouchPointReleased, pos, widget, 0.)

    def stationary(self, touchId):
        """Leave a finger at its most recent position for this batch."""
        return self

    def commit(self, processEvents=True):
        """Inject the batched contacts and optionally process queued events."""
        widget, device = self._widget, self._device
        app = widget._kestrel_app
        if not isinstance(app._platform, OffscreenPlatform):
            raise RuntimeError("QTest touch input requires the offscreen platform")
        app._touch_devices[id(device)] = device
        if self._contacts:
            event = TouchEvent(widget.winId(), id(device), tuple(self._contacts.values()), device.type())
            self._contacts.clear()
            app._platform.inject(event)
        if processEvents:
            app.processEvents()
        return self


_ignored_warnings = []
_MODIFIER_KEYS = {Qt.Key_Shift: Qt.ShiftModifier, Qt.Key_Control: Qt.ControlModifier,
                  Qt.Key_Alt: Qt.AltModifier, Qt.Key_Meta: Qt.MetaModifier}
_SHIFTED = dict(zip("~!@#$%^&*()_+{}|:\"<>?", "`1234567890-=[]\\;',./"))
_SPECIAL_TEXT_KEYS = {"\r": Qt.Key_Return, "\n": Qt.Key_Return, "\t": Qt.Key_Tab,
                      "\x08": Qt.Key_Backspace, "\x1b": Qt.Key_Escape}


def _test_key(key, modifiers):
    if isinstance(key, str):
        if len(key) != 1:
            raise ValueError("a test key must be a single character")
        if key in _SPECIAL_TEXT_KEYS:
            return _SPECIAL_TEXT_KEYS[key], modifiers, ""
        if not key.isascii():
            return None, modifiers, key
        if key in _SHIFTED or key.isupper():
            modifiers |= Qt.ShiftModifier
        code = ord(_SHIFTED.get(key, key.upper()))
    else:
        code = int(key)
    from kestrelui.widgets._input import _key_text
    text = _key_text(code, modifiers, False)
    return code, modifiers, text if text.isprintable() else ""


def _key_events(window_id, action, key, modifiers, text):
    if key is None:
        if action != QTest.Release and text:
            yield TextInputEvent(window_id, text)
        return
    if action != QTest.Release:
        yield KeyEvent(window_id, key, 0, True, False, modifiers)
        if text:
            yield TextInputEvent(window_id, text)
    if action in (QTest.Click, QTest.Release):
        yield KeyEvent(window_id, key, 0, False, False, modifiers)
