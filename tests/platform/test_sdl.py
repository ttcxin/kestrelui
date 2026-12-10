"""SDL ABI, native event translation, and texture upload checks."""

import ctypes as C
import sys

import pytest
import skia

from kestrelui.platform import createPlatform, qtvalues as qt
from kestrelui.platform.base import (
    ClipboardChangedEvent,
    KeyEvent,
    MouseButtonEvent,
    MouseMoveEvent,
    QuitRequestedEvent,
    ScreensChangedEvent,
    TextEditingEvent,
    TextInputEvent,
    WheelEvent,
    WindowEvent,
    WindowEventKind as Kind,
    WindowFlags,
    WindowKind,
)
from kestrelui.platform.sdl2 import _bindings as sdl


@pytest.fixture
def platform():
    instance = createPlatform("sdl2")
    try:
        yield instance
    finally:
        instance.shutdown()


@pytest.fixture
def window(platform):
    return platform.createWindow(WindowKind.NORMAL, "Native", 5, 6, 24, 30, WindowFlags.RESIZABLE)


# Sizes from the SDL 2.32.10 public headers on x86_64.
@pytest.mark.parametrize(
    "structure,size",
    [
        (sdl.SDL_Event, 56), (sdl.SDL_CommonEvent, 8), (sdl.SDL_QuitEvent, 8),
        (sdl.SDL_DisplayEvent, 20), (sdl.SDL_WindowEvent, 24),
        (sdl.SDL_Keysym, 16), (sdl.SDL_KeyboardEvent, 32),
        (sdl.SDL_TextInputEvent, 44), (sdl.SDL_TextEditingEvent, 52),
        (sdl.SDL_TextEditingExtEvent, 32), (sdl.SDL_MouseMotionEvent, 36),
        (sdl.SDL_MouseButtonEvent, 28), (sdl.SDL_MouseWheelEvent, 44),
        (sdl.SDL_UserEvent, 32), (sdl.SDL_Rect, 16), (sdl.SDL_DisplayMode, 24),
        (sdl.SDL_version, 3),
    ],
)
def test_abi_sizes(structure, size):
    assert C.sizeof(structure) == size


def test_abi_offsets_and_alignment():
    assert C.alignment(sdl.SDL_Event) == 8
    assert sdl.SDL_KeyboardEvent.keysym.offset == 16
    assert sdl.SDL_TextEditingExtEvent.text.offset == 16
    assert sdl.SDL_TextEditingExtEvent.start.offset == 24
    assert sdl.SDL_MouseWheelEvent.preciseX.offset == 28
    assert sdl.SDL_MouseWheelEvent.mouseX.offset == 36
    assert sdl.SDL_UserEvent.data1.offset == 16


def _native_function(platform, name, result, *args):
    function = getattr(platform._sdl, name)
    function.argtypes = list(args)
    function.restype = result
    return function


def _push(platform, *events):
    platform.waitEvents(0)
    for event in events:
        assert platform._sdl.SDL_PushEvent(C.byref(event)) == 1
    return platform.waitEvents(0)


def _window_event(window, kind, data1=0, data2=0):
    return sdl.SDL_Event(window=sdl.SDL_WindowEvent(
        type=sdl.SDL_WINDOWEVENT, windowID=window.id, event=kind, data1=data1, data2=data2,
    ))


def test_key_down_repeat_and_key_up(platform, window):
    down = sdl.SDL_Event(key=sdl.SDL_KeyboardEvent(
        type=sdl.SDL_KEYDOWN, windowID=window.id, state=1, repeat=1,
        keysym=sdl.SDL_Keysym(scancode=4, sym=ord("a"), mod=0x0041),
    ))
    up = sdl.SDL_Event(key=sdl.SDL_KeyboardEvent(
        type=sdl.SDL_KEYUP, windowID=window.id,
        keysym=sdl.SDL_Keysym(scancode=4, sym=ord("a"), mod=0x0041),
    ))
    modifiers = (qt.META_MODIFIER if sys.platform == "darwin" else qt.CONTROL_MODIFIER) | qt.SHIFT_MODIFIER
    assert _push(platform, down, up) == [
        KeyEvent(window.id, qt.KEY_A, 4, True, True, modifiers),
        KeyEvent(window.id, qt.KEY_A, 4, False, False, modifiers),
    ]


def test_utf8_input_and_inline_preedit(platform, window):
    platform.startTextInput()
    text = sdl.SDL_Event(text=sdl.SDL_TextInputEvent(
        type=sdl.SDL_TEXTINPUT, windowID=window.id, text="KestrelUI 你好".encode(),
    ))
    edit = sdl.SDL_Event(edit=sdl.SDL_TextEditingEvent(
        type=sdl.SDL_TEXTEDITING, windowID=window.id, text="中文拼音".encode(), start=1, length=2,
    ))
    assert _push(platform, text, edit) == [
        TextInputEvent(window.id, "KestrelUI 你好"), TextEditingEvent(window.id, "中文拼音", 1, 2),
    ]


@pytest.mark.parametrize("delivery", ["translate", "shutdown"])
def test_extended_preedit_frees_sdl_heap(platform, window, monkeypatch, delivery):
    platform.startTextInput()
    allocate = _native_function(platform, "SDL_malloc", C.c_void_p, C.c_size_t)
    expected = "输入法候选文本太长需要使用扩展事件"
    encoded = expected.encode() + b"\0"
    pointer = allocate(len(encoded))
    assert pointer
    C.memmove(pointer, encoded, len(encoded))
    free = platform._sdl.SDL_free
    freed = []

    def record_and_free(p):
        freed.append(p)
        free(p)

    monkeypatch.setattr(platform._sdl, "SDL_free", record_and_free)
    event = sdl.SDL_Event(editExt=sdl.SDL_TextEditingExtEvent(
        type=sdl.SDL_TEXTEDITING_EXT, windowID=window.id, text=pointer, start=4, length=2,
    ))
    if platform._sdl.SDL_PushEvent(C.byref(event)) != 1:
        free(pointer)
        pytest.fail("SDL rejected the extended text event")
    if delivery == "translate":
        assert platform.waitEvents(0) == [TextEditingEvent(window.id, expected, 4, 2)]
    else:
        platform.shutdown()
    assert freed == [pointer]


def test_mouse_button_masks_and_capture(platform, window, monkeypatch):
    captures = []
    monkeypatch.setattr(platform._sdl, "SDL_CaptureMouse", lambda enabled: captures.append(enabled))
    set_mod_state = _native_function(platform, "SDL_SetModState", None, C.c_int)

    def button(kind, index, clicks):
        return sdl.SDL_Event(button=sdl.SDL_MouseButtonEvent(
            type=kind, windowID=window.id, button=index, clicks=clicks, x=20, y=11,
        ))

    down, up = sdl.SDL_MOUSEBUTTONDOWN, sdl.SDL_MOUSEBUTTONUP
    left, right = qt.LEFT_BUTTON, qt.RIGHT_BUTTON
    saved_modifiers = platform._sdl.SDL_GetModState()
    set_mod_state(1)
    try:
        events = _push(
            platform, button(down, 1, 2), button(down, 3, 1), button(up, 1, 2), button(up, 3, 1),
        )
    finally:
        set_mod_state(saved_modifiers)
    modifiers = qt.SHIFT_MODIFIER
    assert events == [
        MouseButtonEvent(window.id, 20.0, 11.0, left, True, 2, left, modifiers),
        MouseButtonEvent(window.id, 20.0, 11.0, right, True, 1, left | right, modifiers),
        MouseButtonEvent(window.id, 20.0, 11.0, left, False, 2, right, modifiers),
        MouseButtonEvent(window.id, 20.0, 11.0, right, False, 1, 0, modifiers),
    ]
    assert captures == [1, 0]


def test_mouse_motion(platform, window):
    motion = sdl.SDL_Event(motion=sdl.SDL_MouseMotionEvent(
        type=sdl.SDL_MOUSEMOTION, windowID=window.id, state=0b11010, x=6, y=7,
    ))
    buttons = qt.MIDDLE_BUTTON | qt.BACK_BUTTON | qt.FORWARD_BUTTON
    assert _push(platform, motion) == [MouseMoveEvent(window.id, 6.0, 7.0, buttons, 0)]


@pytest.mark.parametrize("direction", [0, 1])
def test_precise_wheel(platform, window, direction):
    wheel = sdl.SDL_Event(wheel=sdl.SDL_MouseWheelEvent(
        type=sdl.SDL_MOUSEWHEEL, windowID=window.id, x=-1, y=2,
        preciseX=-1.5, preciseY=2.75, mouseX=3, mouseY=4, direction=direction,
    ))
    if platform._version >= (2, 26, 0):
        x, y = 3.0, 4.0
    else:
        x, y = C.c_int(), C.c_int()
        platform._sdl.SDL_GetMouseState(C.byref(x), C.byref(y))
        x, y = float(x.value), float(y.value)
    assert _push(platform, wheel) == [
        WheelEvent(window.id, x, y, -1.5, 2.75, True, bool(direction), 0),
    ]


def test_wheel_24_fallback(platform, window, monkeypatch):
    def mouse_state(x, y):
        C.cast(x, C.POINTER(C.c_int))[0] = 33
        C.cast(y, C.POINTER(C.c_int))[0] = 42
        return 0

    monkeypatch.setattr(platform, "_version", (2, 24, 0))
    monkeypatch.setattr(platform._sdl, "SDL_GetMouseState", mouse_state)
    wheel = sdl.SDL_Event(wheel=sdl.SDL_MouseWheelEvent(
        type=sdl.SDL_MOUSEWHEEL, windowID=window.id, y=2, mouseX=90, mouseY=90,
    ))
    assert _push(platform, wheel) == [WheelEvent(window.id, 33.0, 42.0, 0.0, 2.0, False, False, 0)]


@pytest.mark.parametrize(
    "sdl_kind,kind",
    [
        (1, Kind.SHOWN), (2, Kind.HIDDEN), (3, Kind.EXPOSED),
        (7, Kind.MINIMIZED), (8, Kind.MAXIMIZED), (9, Kind.RESTORED), (10, Kind.ENTER),
        (11, Kind.LEAVE), (12, Kind.FOCUS_IN), (13, Kind.FOCUS_OUT), (14, Kind.CLOSE_REQUESTED),
    ],
)
def test_window_event_kinds(platform, window, sdl_kind, kind):
    assert _push(platform, _window_event(window, sdl_kind)) == [WindowEvent(window.id, kind)]


def test_move_and_single_resize_event(platform, window):
    assert _push(
        platform, _window_event(window, 4, 29, 30),
        _window_event(window, 6, 80, 45), _window_event(window, 5, 80, 45),
        _window_event(window, 5, 81, 45), _window_event(window, 6, 81, 45),
    ) == [
        WindowEvent(window.id, Kind.MOVED, (29, 30)),
        WindowEvent(window.id, Kind.RESIZED, (80, 45)),
        WindowEvent(window.id, Kind.RESIZED, (81, 45)),
    ]
    assert _push(platform, _window_event(window, 6, 81, 45)) == []


def test_dpr_change_only_when_different(platform, window, monkeypatch):
    event = _window_event(window, 18, 0)
    assert _push(platform, event) == []
    monkeypatch.setattr(window, "devicePixelRatio", lambda: 2.0)
    assert _push(platform, event) == [WindowEvent(window.id, Kind.DPR_CHANGED, (2.0,))]
    assert _push(platform, event) == []


@pytest.mark.parametrize(
    "event_type,expected",
    [
        (sdl.SDL_QUIT, QuitRequestedEvent()),
        (sdl.SDL_CLIPBOARDUPDATE, ClipboardChangedEvent()),
        (sdl.SDL_DISPLAYEVENT, ScreensChangedEvent()),
    ],
)
def test_global_events(platform, event_type, expected):
    assert _push(platform, sdl.SDL_Event(type=event_type)) == [expected]


@pytest.mark.parametrize(
    "kind,native_flag", [(WindowKind.POPUP, 0x80000), (WindowKind.TOOLTIP, 0x40000)],
)
def test_popup_and_tooltip_flags(platform, monkeypatch, kind, native_flag):
    create = platform._sdl.SDL_CreateWindow
    flags = []

    def record(*args):
        flags.append(args[-1])
        return create(*args)

    monkeypatch.setattr(platform._sdl, "SDL_CreateWindow", record)
    platform.createWindow(kind, "Popup", 0, 0, 20, 20, WindowFlags(0))
    if sys.platform == "darwin":
        native_flag = 0
    assert flags == [native_flag | 0x10 | 0x10000 | 0x8000 | 0x2000 | 0x8]


def test_text_input_calls(platform, window, monkeypatch):
    is_active = _native_function(platform, "SDL_IsTextInputActive", C.c_int)
    set_rect = platform._sdl.SDL_SetTextInputRect
    rects = []

    def observe(rect):
        value = C.cast(rect, C.POINTER(sdl.SDL_Rect)).contents
        rects.append((value.x, value.y, value.w, value.h))
        set_rect(rect)

    monkeypatch.setattr(platform._sdl, "SDL_SetTextInputRect", observe)
    assert not is_active()
    platform.setTextInputRect(window.id, 10, 20, 60, 12)
    assert rects == [(10, 20, 60, 12)]
    platform.startTextInput()
    assert is_active()
    platform.stopTextInput()
    assert not is_active()


@pytest.mark.parametrize(
    "shape,expected",
    [
        (0, 0), (2, 3), (3, 2), (4, 1), (5, 8), (6, 7), (7, 6),
        (8, 5), (9, 9), (13, 11), (14, 10), (16, 4),
    ],
)
def test_cursor_mapping_caching_and_free(platform, monkeypatch, shape, expected):
    lib = platform._sdl
    created, used, freed, visibility = [], [], [], []

    def create(kind):
        created.append(kind)
        return 100

    monkeypatch.setattr(lib, "SDL_CreateSystemCursor", create)
    monkeypatch.setattr(lib, "SDL_SetCursor", used.append)
    monkeypatch.setattr(lib, "SDL_FreeCursor", freed.append)
    monkeypatch.setattr(lib, "SDL_ShowCursor", visibility.append)
    monkeypatch.setattr(lib, "SDL_GetDefaultCursor", lambda: 200)
    platform.setCursor(shape)
    platform.setCursor(qt.BLANK_CURSOR)
    platform.setCursor(shape)
    platform.shutdown()
    assert created == [expected]
    assert used == [100, 100, 200]
    assert visibility == [1, 0, 1]
    assert freed == [100]


@pytest.mark.parametrize("selection", ["default", "software", "fallback"])
def test_texture_dirty_rects_and_bgra_bytes(platform, monkeypatch, selection):
    lib = platform._sdl
    create_renderer = lib.SDL_CreateRenderer
    renderer_requests = []
    if selection == "software":
        monkeypatch.setenv("KESTRELUI_SDL_RENDERER", "software")
    else:
        monkeypatch.delenv("KESTRELUI_SDL_RENDERER", raising=False)

    def record_renderer(handle, index, flags):
        renderer_requests.append(flags)
        if selection == "fallback" and flags == sdl.SDL_RENDERER_ACCELERATED:
            return None
        return create_renderer(handle, index, flags)

    monkeypatch.setattr(lib, "SDL_CreateRenderer", record_renderer)
    window = platform.createWindow(WindowKind.NORMAL, "Pixels", 1, 1, 24, 30, WindowFlags(0))
    assert renderer_requests[0] == (1 if selection == "software" else 2)
    if selection == "fallback":
        assert renderer_requests == [2, 1]

    update, present = lib.SDL_UpdateTexture, lib.SDL_RenderPresent
    read_pixels = _native_function(
        platform, "SDL_RenderReadPixels", C.c_int, C.c_void_p, C.POINTER(sdl.SDL_Rect),
        C.c_uint32, C.c_void_p, C.c_int,
    )
    uploads, presents, samples = [], [], []

    def record_update(texture, rect, pixels, pitch):
        area = None
        if rect is not None:
            native = C.cast(rect, C.POINTER(sdl.SDL_Rect)).contents
            area = native.x, native.y, native.w, native.h
        uploads.append((area, pitch, C.string_at(pixels, 4)))
        return update(texture, rect, pixels, pitch)

    def record_present(renderer):
        presents.append(renderer)
        sample = (C.c_ubyte * 4)()
        pixels = []
        for x, y in [(0, 0), (2, 3)]:
            point = sdl.SDL_Rect(x, y, 1, 1)
            assert read_pixels(renderer, C.byref(point), sdl.SDL_PIXELFORMAT_BGRA32, sample, 4) == 0
            pixels.append(bytes(sample))
        samples.append(pixels)
        present(renderer)

    monkeypatch.setattr(lib, "SDL_UpdateTexture", record_update)
    monkeypatch.setattr(lib, "SDL_RenderPresent", record_present)
    canvas = window.backingStore().getCanvas()
    canvas.clear(skia.ColorRED)
    window.flush(None)
    canvas.drawRect(skia.Rect.MakeXYWH(2, 3, 2, 2), skia.Paint(Color=skia.ColorBLUE))
    window.flush([(2, 3, 2, 2), (21, 27, 10, 10), (50, 50, 1, 1)])
    window.flush([])
    assert uploads == [
        (None, 96, b"\0\0\xff\xff"),
        ((2, 3, 2, 2), 96, b"\xff\0\0\xff"),
        ((21, 27, 3, 3), 96, b"\0\0\xff\xff"),
    ]
    assert presents == [window._renderer] * 3
    red, blue = b"\0\0\xff\xff", b"\xff\0\0\xff"
    assert samples == [[red, red], [red, blue], [red, blue]]
