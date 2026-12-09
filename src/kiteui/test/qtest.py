"""Test helpers that exercise the offscreen platform's event queue."""

from enum import IntEnum
from time import monotonic
from warnings import warn

from kiteui.core import QEventLoop, QPoint, Qt, QTimer
from kiteui.gui import QKeySequence
from kiteui.platform.base import (
    ExternalDropEvent, KeyEvent, MouseButtonEvent, MouseMoveEvent, TextEditingEvent, TextInputEvent,
)
from kiteui.platform.offscreen import OffscreenPlatform
from kiteui.widgets import QApplication


def _inject(widget, make_events, delay=-1):
    app = widget._app
    if not isinstance(app._platform, OffscreenPlatform):
        raise RuntimeError(
            "QTest input requires the offscreen platform. "
            "Set KITEUI_PLATFORM=offscreen before creating QApplication "
            "or use kiteui.test.offscreen_fixture in pytest."
        )
    if delay > 0:
        QTest.qWait(delay)
    for event in make_events(widget.winId()):
        app._platform.inject(event)
    app.processEvents()


def _mouse(widget, button, modifier, pos, delay, sequence):
    modifier |= getattr(widget._app, "_test_held_modifiers", Qt.NoModifier)
    local = widget.rect().center() if pos is None else QPoint(pos)
    point = widget.mapTo(widget.window(), local)

    def make_events(window_id):
        held = widget._app.mouseButtons()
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
        _mouse(widget, Qt.NoButton, widget._app.keyboardModifiers() if modifier is None else modifier,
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
            window = widget.windowHandle()
            return widget.isVisible() and window is not None and window.isExposed()

        return _wait_for(is_exposed, timeout)

    @staticmethod
    def qWaitForWindowActive(widget, timeout=5000):
        """Wait for the containing window to become active."""
        return _wait_for(widget.isActiveWindow, timeout)


    class KeyAction(IntEnum):
        """Describe the action injected for a key."""

        Press = 0
        Release = 1
        Click = 2
        Shortcut = 3

    Press, Release, Click, Shortcut = KeyAction

    @staticmethod
    def keyEvent(action, widget, key, modifier=Qt.NoModifier, delay=-1):
        """Inject a key press, release, or press-and-release pair."""
        action = QTest.KeyAction(action)
        key, modifier, text = _test_key(key, modifier)
        held = getattr(widget._app, "_test_held_modifiers", Qt.NoModifier)
        bit = _MODIFIER_KEYS.get(key, Qt.NoModifier)
        if action == QTest.Press:
            held |= bit
        elif action == QTest.Release:
            held &= ~bit
        widget._app._test_held_modifiers = held
        _inject(widget, lambda wid: _key_events(wid, action, key, modifier | held, text), delay)

    @staticmethod
    def keyPress(widget, key, modifier=Qt.NoModifier, delay=-1):
        """Inject a key press."""
        QTest.keyEvent(QTest.Press, widget, key, modifier, delay)

    @staticmethod
    def keyRelease(widget, key, modifier=Qt.NoModifier, delay=-1):
        """Inject a key release."""
        QTest.keyEvent(QTest.Release, widget, key, modifier, delay)

    @staticmethod
    def keyClick(widget, key, modifier=Qt.NoModifier, delay=-1):
        """Inject a key press and release."""
        QTest.keyEvent(QTest.Click, widget, key, modifier, delay)

    @staticmethod
    def keyClicks(widget, text, modifier=Qt.NoModifier, delay=-1):
        """Type text with paired ASCII events and standalone Unicode commits."""
        def make_events(window_id):
            for char in text:
                key, mods, committed = _test_key(char, modifier)
                yield from _key_events(window_id, QTest.Click, key, mods, committed)

        if delay > 0:
            for char in text:
                QTest.keyClick(widget, char, modifier, delay)
        else:
            _inject(widget, make_events, delay)

    @staticmethod
    def keySequence(widget, sequence, delay=-1):
        """Type each chord of a key sequence."""
        sequence = QKeySequence(sequence)
        for index in range(sequence.count()):
            chord = int(sequence[index])
            mods = chord & int(Qt.KeyboardModifierMask)
            QTest.keyClick(widget, chord & ~int(Qt.KeyboardModifierMask), mods, delay)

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
    from kiteui.widgets._input import _key_text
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
