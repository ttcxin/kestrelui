"""Window exposure works across backends independently of painting."""

import pytest

from kestrelui.core import Qt, delete
from kestrelui.test import QTest
from kestrelui.widgets import QApplication, QWidget


@pytest.fixture
def sdl_application(monkeypatch):
    monkeypatch.delenv("KESTRELUI_PLATFORM", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("SDL_VIDEODRIVER", "offscreen")
    app = QApplication([])
    try:
        assert app._platform.name == "sdl2"
        yield app
    finally:
        delete(app)


def test_wait_for_exposure_with_sdl2_offscreen_driver(sdl_application):
    window = QWidget()
    window.setUpdatesEnabled(False)

    assert not QTest.qWaitForWindowExposed(window, timeout=0)
    window.show()
    assert QTest.qWaitForWindowExposed(window, timeout=1000)
    window.hide()
    assert not QTest.qWaitForWindowExposed(window, timeout=0)


def test_sdl_input_error_explains_how_to_use_offscreen(sdl_application):
    window = QWidget()

    with pytest.raises(RuntimeError, match=r"KESTRELUI_PLATFORM=offscreen.*kestrelui\.test\.offscreen_fixture"):
        QTest.mouseClick(window)


def test_offscreen_exposure_does_not_require_a_frame(offscreen):
    window = QWidget()
    window.setUpdatesEnabled(False)
    window.show()
    assert QTest.qWaitForWindowExposed(window, timeout=0)
    assert window._platform_window.flushCount == 0

    window.setWindowState(Qt.WindowMinimized)
    assert not QTest.qWaitForWindowExposed(window, timeout=0)
    window.setWindowState(Qt.WindowNoState)
    assert QTest.qWaitForWindowExposed(window, timeout=0)
