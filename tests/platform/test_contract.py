"""Window system contract exercised through both backend entry points."""

from threading import Thread
from time import perf_counter, sleep

import pytest
import skia

from kestrelui.platform import createPlatform, qtvalues as qt
from kestrelui.platform.base import (
    PlatformIntegration,
    PlatformWindow,
    WakeUpEvent,
    WindowEvent,
    WindowEventKind,
    WindowFlags,
    WindowKind,
)


@pytest.fixture(params=["offscreen", "sdl2"])
def platform(request):
    instance = createPlatform(request.param)
    try:
        yield instance
    finally:
        instance.shutdown()


@pytest.fixture
def window(platform):
    return platform.createWindow(WindowKind.NORMAL, "Contract", 12, 23, 80, 60, WindowFlags.RESIZABLE)


def test_platform_and_window_types(platform, window):
    assert isinstance(platform, PlatformIntegration)
    assert isinstance(window, PlatformWindow)
    assert isinstance(window.id, int) and window.id > 0


def test_hidden_show_hide(platform, window):
    assert WindowEvent(window.id, WindowEventKind.SHOWN) not in platform.waitEvents(0)
    window.setVisible(True)
    assert WindowEvent(window.id, WindowEventKind.SHOWN) in platform.waitEvents(0)
    window.setVisible(False)
    assert WindowEvent(window.id, WindowEventKind.HIDDEN) in platform.waitEvents(0)


def test_geometry(platform, window):
    assert window.geometry() == (12, 23, 80, 60)
    window.setGeometry(30, 40, 90, 70)
    assert window.geometry() == (30, 40, 90, 70)
    assert WindowEvent(window.id, WindowEventKind.RESIZED, (90, 70)) in platform.waitEvents(0)


def test_backing_store_lifetime_and_format(window):
    surface = window.backingStore()
    assert surface is window.backingStore()
    assert (surface.width(), surface.height()) == (80, 60)
    assert surface.imageInfo().colorType() == skia.kBGRA_8888_ColorType
    assert surface.imageInfo().alphaType() == skia.kPremul_AlphaType
    assert window.devicePixelRatio() == 1.0
    window.setGeometry(12, 23, 96, 48)
    resized = window.backingStore()
    assert resized is not surface
    assert (resized.width(), resized.height()) == (96, 48)


def test_flush_full_partial_clipped_and_empty(window):
    window.backingStore().getCanvas().clear(skia.ColorRED)
    window.flush(None)
    window.backingStore().getCanvas().clear(skia.ColorBLUE)
    window.flush([(-2, -3, 6, 8), (78, 59, 12, 12), (300, 400, 5, 5), (0, 0, 0, 0)])
    window.flush([])
    window.setGeometry(12, 23, 41, 31)
    window.backingStore().getCanvas().clear(skia.ColorGREEN)
    window.flush(None)


def test_size_constraints(window):
    window.setMinimumSize(60, 50)
    window.setMaximumSize(100, 90)
    window.setGeometry(12, 23, 50, 100)
    assert window.geometry()[2:] == (60, 90)


def test_window_controls(platform, window):
    window.setTitle("窗口")
    window.setVisible(True)
    window.raise_()
    window.activate()
    window.setOpacity(0.75)
    window.setWindowState(qt.WINDOW_ACTIVE)
    dialog = platform.createWindow(WindowKind.DIALOG, "Modal", 20, 30, 80, 60, WindowFlags(0))
    dialog.setModalFor(window)
    dialog.setModalFor(None)


def test_screens(platform):
    screens = platform.screens()
    assert screens
    for screen in screens:
        assert all(size > 0 for size in screen.geometry[2:])
        assert all(size > 0 for size in screen.available_geometry[2:])
        assert screen.dpr == 1.0
        assert isinstance(screen.name, str)
        assert screen.refresh_rate >= 0


def test_multiple_windows_and_destroy(platform, window):
    second = platform.createWindow(WindowKind.NORMAL, "Second", None, None, 48, 64, WindowFlags(0))
    assert window.id != second.id
    window.destroy()
    window.destroy()
    with pytest.raises(RuntimeError, match="destroyed"):
        window.backingStore()
    assert second.geometry()[2:] == (48, 64)


@pytest.mark.perf
def test_idle_wait(platform, perf_budget):
    platform.waitEvents(0)
    start = perf_counter()
    assert platform.waitEvents(0.1) == []
    assert 0.08 <= perf_counter() - start <= 0.15 * perf_budget


@pytest.mark.perf
def test_wakeup_from_another_thread(platform, perf_budget):
    platform.waitEvents(0)
    posted = []

    def wake():
        sleep(0.025)
        posted.append(perf_counter())
        platform.wakeUp()

    worker = Thread(target=wake)
    worker.start()
    try:
        assert platform.waitEvents(None) == [WakeUpEvent()]
        assert perf_counter() - posted[0] <= 0.05 * perf_budget
    finally:
        worker.join()


def test_wake_events_drained_in_one_call(platform):
    platform.waitEvents(0)
    platform.wakeUp()
    platform.wakeUp()
    assert platform.waitEvents(0) == [WakeUpEvent(), WakeUpEvent()]
    assert not platform.waitEvents(0)


def test_clipboard_roundtrip(platform):
    for text in ("KestrelUI 你好 🪁", ""):
        platform.setClipboardText(text)
        assert platform.clipboardText() == text


def test_mouse_position_types(platform):
    buttons, x, y = platform.mouseButtonsAndPosition()
    assert isinstance(buttons, int)
    assert isinstance(x, float) and isinstance(y, float)


def test_shutdown_is_idempotent_and_allows_reinitialization(platform, window):
    window.flush(None)
    platform.shutdown()
    platform.shutdown()
    with pytest.raises(RuntimeError, match="destroyed"):
        window.geometry()
    assert platform.waitEvents(0) == []
    platform.wakeUp()
    fresh = createPlatform(platform.name)
    try:
        replacement = fresh.createWindow(WindowKind.NORMAL, "Restarted", 0, 0, 10, 10, WindowFlags(0))
        assert replacement.geometry() == (0, 0, 10, 10)
    finally:
        fresh.shutdown()
