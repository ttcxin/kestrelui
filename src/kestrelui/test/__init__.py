"""Headless tools for testing applications through the real GUI event loop."""

from contextlib import contextmanager

from kestrelui.core import delete
from kestrelui.platform.offscreen import OffscreenPlatform, OffscreenWindow
from kestrelui.widgets import QApplication


@contextmanager
def offscreen(dpr=1.0, *, screen_size=(1920, 1080), clock=None):
    """Create an isolated offscreen application and destroy it on exit."""
    from kestrelui.core import setAnimationsEnabled
    from kestrelui.core.animation import _animations_enabled

    setAnimationsEnabled(False)
    try:
        app = QApplication([], platform=OffscreenPlatform(dpr, screen_size), clock=clock)
        try:
            yield app
        finally:
            if not app._deleted:
                delete(app)
    finally:
        setAnimationsEnabled(_animations_enabled)


def _fixture(request):
    with offscreen(getattr(request, "param", 1.0)) as app:
        yield app


# Pytest is optional outside test environments. Load this fixture through pytest_plugins.
try:
    from pytest import fixture
except ImportError:
    pass
else:
    offscreen_fixture = fixture(name="offscreen")(_fixture)


def grabWindow(widget):
    """Return the last presented offscreen frame as a QImage."""
    from kestrelui.gui import QImage
    from kestrelui.widgets._paint import _snapshot_image

    handle = widget.windowHandle() if hasattr(widget, "windowHandle") else widget
    window = handle._handle if handle is not None else None
    frame = window.grab() if isinstance(window, OffscreenWindow) else None
    return _snapshot_image(frame, window.devicePixelRatio()) if frame is not None else QImage()


from .qtest import QTest, simulateExternalDrop
from .signalspy import QSignalSpy

__all__ = ["QSignalSpy", "QTest", "grabWindow", "offscreen", "simulateExternalDrop"]
