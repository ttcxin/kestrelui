"""Headless tools for testing applications through the real GUI event loop."""

from contextlib import contextmanager

from kiteui.core import delete
from kiteui.platform.offscreen import OffscreenPlatform
from kiteui.widgets import QApplication


@contextmanager
def offscreen(dpr=1.0, *, screen_size=(1920, 1080), clock=None):
    """Create an isolated offscreen application and destroy it on exit."""
    from kiteui.core import setAnimationsEnabled
    from kiteui.core.animation import _animations_enabled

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
