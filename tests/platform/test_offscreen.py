"""Offscreen-only observability and display simulation."""

import pytest
import skia

from kestrelui.platform import createPlatform, qtvalues as qt
from kestrelui.platform.base import (
    ClipboardChangedEvent,
    MouseButtonEvent,
    ScreenInfo,
    TextInputEvent,
    WindowEvent,
    WindowEventKind,
    WindowFlags,
    WindowKind,
)
from kestrelui.platform.offscreen import OffscreenPlatform


@pytest.fixture
def platform(request):
    instance = OffscreenPlatform(dpr=getattr(request, "param", 1))
    try:
        yield instance
    finally:
        instance.shutdown()


def _window(platform):
    return platform.createWindow(WindowKind.NORMAL, "Test", 12, 25, 12, 8, WindowFlags(0))


def test_factory_explicit_over_environment(monkeypatch):
    monkeypatch.setenv("KESTRELUI_PLATFORM", "invalid")
    platform = createPlatform("offscreen")
    try:
        assert platform.name == "offscreen"
    finally:
        platform.shutdown()


def test_factory_environment(monkeypatch):
    monkeypatch.setenv("KESTRELUI_PLATFORM", "offscreen")
    platform = createPlatform()
    try:
        assert platform.name == "offscreen"
    finally:
        platform.shutdown()


def test_factory_default(monkeypatch):
    monkeypatch.delenv("KESTRELUI_PLATFORM", raising=False)
    platform = createPlatform()
    try:
        assert platform.name == "sdl2"
    finally:
        platform.shutdown()


@pytest.mark.parametrize("name", ["", "other"])
def test_unknown_platform(name):
    with pytest.raises(ValueError, match="Unknown KestrelUI platform"):
        createPlatform(name)


def test_configured_screen_and_dpr():
    platform = OffscreenPlatform(screen_size=(800, 600), dpr=1.5)
    try:
        assert platform.screens()[0].geometry == (0, 0, 800, 600)
        window = _window(platform)
        assert window.devicePixelRatio() == 1.5
        surface = window.backingStore()
        assert (surface.width(), surface.height()) == (18, 12)
    finally:
        platform.shutdown()


def test_dpr_change_between_screens():
    screens = [
        ScreenInfo((0, 0, 800, 600), (0, 0, 800, 590), 1.0, 60, "First"),
        ScreenInfo((800, 0, 600, 400), (800, 0, 600, 380), 2.0, 90, "Second"),
    ]
    platform = OffscreenPlatform(screens=screens)
    try:
        assert platform.screens() == screens
        platform.screens().clear()
        assert platform.screens() == screens
        window = _window(platform)
        original = window.backingStore()
        window.setGeometry(820, 10, 12, 8)
        assert window.devicePixelRatio() == 2.0
        assert window.backingStore() is not original
        assert (window.backingStore().width(), window.backingStore().height()) == (24, 16)
        assert platform.waitEvents(0) == [
            WindowEvent(window.id, WindowEventKind.MOVED, (820, 10)),
            WindowEvent(window.id, WindowEventKind.DPR_CHANGED, (2.0,)),
        ]
    finally:
        platform.shutdown()


def test_ime_controls(platform):
    window = _window(platform)
    assert platform.textInputActive is False
    assert platform.textInputRect is None
    platform.setTextInputRect(window.id, 2, 3, 4, 5)
    assert platform.textInputRect == (window.id, 2, 3, 4, 5)
    platform.startTextInput()
    assert platform.textInputActive is True
    platform.stopTextInput()
    assert platform.textInputActive is False


def test_explicit_input_and_global_mouse(platform):
    window = _window(platform)
    button = MouseButtonEvent(window.id, 3.5, 7.25, qt.RIGHT_BUTTON, True, 2, qt.RIGHT_BUTTON, 0)
    text = TextInputEvent(window.id, "输入")
    platform.inject(button)
    platform.inject(text)
    assert platform.waitEvents(0) == [button, text]
    assert platform.mouseButtonsAndPosition() == (qt.RIGHT_BUTTON, 15.5, 32.25)


def test_clipboard_change_event(platform):
    platform.setClipboardText("KestrelUI")
    platform.setClipboardText("KestrelUI")
    assert platform.waitEvents(0) == [ClipboardChangedEvent()]


def test_grab_and_partial_flush(platform):
    window = _window(platform)
    assert window.grab() is None
    assert window.flushCount == 0
    canvas = window.backingStore().getCanvas()
    canvas.clear(skia.ColorRED)
    window.flush(None)
    first = window.grab()
    assert first.toarray()[0, 0].tolist() == [0, 0, 255, 255]
    canvas.clear(skia.ColorBLUE)
    window.flush([(1, 1, 4, 4)])
    canvas.clear(skia.ColorGREEN)
    window.flush([(3, 3, 5, 5)])
    frame = window.grab().toarray()
    assert frame[0, 0].tolist() == [0, 0, 255, 255]
    assert frame[1, 1].tolist() == [255, 0, 0, 255]
    assert frame[3, 3].tolist() == [0, 255, 0, 255]
    assert first.toarray()[1, 1].tolist() == [0, 0, 255, 255]
    assert window.flushCount == 3


def test_resize_invalidates_preceding_frame_as_partial_flush_source(platform):
    window = _window(platform)
    window.backingStore().getCanvas().clear(skia.ColorRED)
    window.flush(None)
    previous = window.grab()
    window.setGeometry(12, 25, 28, 24)
    window.setGeometry(12, 25, 12, 8)
    assert window.grab() is previous
    window.backingStore().getCanvas().clear(skia.ColorBLUE)
    window.flush([(1, 1, 4, 4)])
    frame = window.grab().toarray()
    assert frame[0, 0].tolist() == [0, 0, 0, 0]
    assert frame[1, 1].tolist() == [255, 0, 0, 255]


@pytest.mark.parametrize("dirty", [None, [(1, 1, 4, 4)]])
@pytest.mark.parametrize("platform", [1, 2], indirect=True, ids=["1x", "2x"])
def test_flush_after_full_resize_preserves_presented_pixels(platform, dirty):
    window = _window(platform)
    window.backingStore().getCanvas().clear(skia.ColorRED)
    window.flush(None)
    first = window.grab()

    window.setGeometry(12, 25, 28, 24)
    canvas = window.backingStore().getCanvas()
    canvas.clear(skia.ColorSetARGB(128, 0, 255, 0))
    window.flush([(-1, -1, 100, 100)])
    resized = window.grab()
    previous_pixel = resized.toarray()[0, 0].tolist()
    assert previous_pixel == [0, 255, 0, 128]

    canvas.clear(skia.ColorBLUE)
    window.flush(dirty)
    frame = window.grab().toarray()
    assert frame[0, 0].tolist() == ([255, 0, 0, 255] if dirty is None else previous_pixel)
    assert frame[1, 1].tolist() == [255, 0, 0, 255]
    assert resized.toarray()[1, 1].tolist() == previous_pixel
    assert first.toarray()[1, 1].tolist() == [0, 0, 255, 255]
