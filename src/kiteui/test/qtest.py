"""Test helpers that exercise the offscreen platform's event queue."""

from time import monotonic

from kiteui.core import QEventLoop, QPoint, Qt, QTimer
from kiteui.platform.base import MouseButtonEvent, MouseMoveEvent
from kiteui.platform.offscreen import OffscreenPlatform
from kiteui.widgets import QApplication


def _inject(widget, make_events, delay=-1):
    app = widget._app
    if not isinstance(app._platform, OffscreenPlatform):
        raise RuntimeError("QTest input requires the offscreen platform")
    if delay > 0:
        QTest.qWait(delay)
    for event in make_events(widget.winId()):
        app._platform.inject(event)
    app.processEvents()


def _mouse(widget, button, modifier, pos, delay, sequence):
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
    def mouseMove(widget, pos=None, delay=-1):
        """Move the pointer to the given local point."""
        _mouse(widget, Qt.NoButton, Qt.NoModifier, pos, delay, (None,))

    @staticmethod
    def mouseDClick(widget, button=Qt.LeftButton, modifier=Qt.NoModifier, pos=None, delay=-1):
        """Send two clicks in one batch so the kernel recognizes a double click."""
        _mouse(widget, button, modifier, pos, delay, (True, False, True, False))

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
        return _wait_for(lambda: widget.isVisible() and widget.windowHandle() is not None
                         and widget.windowHandle().grab() is not None, timeout)

    @staticmethod
    def qWaitForWindowActive(widget, timeout=5000):
        """Wait for the containing window to become active."""
        return _wait_for(widget.isActiveWindow, timeout)
