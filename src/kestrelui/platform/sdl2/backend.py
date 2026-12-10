"""SDL2 native windows, event delivery, and raster texture presentation."""

from __future__ import annotations

import ctypes as C
import math
import os
import sys
from threading import Lock
from time import monotonic

import skia

from .. import qtvalues as qt
from .._raster import _clipped_rects, _make_surface
from ..base import (
    ClipboardChangedEvent,
    FileDropEvent,
    KeyEvent,
    MouseButtonEvent,
    MouseMoveEvent,
    MultiGestureEvent,
    TouchContact,
    TouchEvent,
    PlatformIntegration,
    PlatformWindow,
    QuitRequestedEvent,
    RawEvent,
    ScreenInfo,
    ScreensChangedEvent,
    TextEditingEvent,
    TextInputEvent,
    WakeUpEvent,
    WheelEvent,
    WindowEvent,
    WindowEventKind as EventKind,
    WindowFlags,
    WindowKind,
    _Rect,
)
from . import _bindings as sdl
from ._lib import load_sdl
from .keymap import map_key, map_modifiers


_WINDOW_FLAGS = {
    WindowFlags.FRAMELESS: sdl.SDL_WINDOW_BORDERLESS,
    WindowFlags.RESIZABLE: sdl.SDL_WINDOW_RESIZABLE,
    WindowFlags.STAYS_ON_TOP: sdl.SDL_WINDOW_ALWAYS_ON_TOP,
    WindowFlags.SKIP_TASKBAR: sdl.SDL_WINDOW_SKIP_TASKBAR,
}
_POPUP_FLAGS = {
    WindowKind.POPUP: sdl.SDL_WINDOW_POPUP_MENU,
    WindowKind.TOOLTIP: sdl.SDL_WINDOW_TOOLTIP,
}
_WINDOW_EVENTS = {
    sdl.SDL_WINDOWEVENT_SHOWN: EventKind.SHOWN,
    sdl.SDL_WINDOWEVENT_HIDDEN: EventKind.HIDDEN,
    sdl.SDL_WINDOWEVENT_EXPOSED: EventKind.EXPOSED,
    sdl.SDL_WINDOWEVENT_CLOSE: EventKind.CLOSE_REQUESTED,
    sdl.SDL_WINDOWEVENT_FOCUS_GAINED: EventKind.FOCUS_IN,
    sdl.SDL_WINDOWEVENT_FOCUS_LOST: EventKind.FOCUS_OUT,
    sdl.SDL_WINDOWEVENT_ENTER: EventKind.ENTER,
    sdl.SDL_WINDOWEVENT_LEAVE: EventKind.LEAVE,
    sdl.SDL_WINDOWEVENT_MINIMIZED: EventKind.MINIMIZED,
    sdl.SDL_WINDOWEVENT_MAXIMIZED: EventKind.MAXIMIZED,
    sdl.SDL_WINDOWEVENT_RESTORED: EventKind.RESTORED,
}
_BUTTONS = {
    sdl.SDL_BUTTON_LEFT: qt.LEFT_BUTTON,
    sdl.SDL_BUTTON_RIGHT: qt.RIGHT_BUTTON,
    sdl.SDL_BUTTON_MIDDLE: qt.MIDDLE_BUTTON,
    sdl.SDL_BUTTON_X1: qt.BACK_BUTTON,
    sdl.SDL_BUTTON_X2: qt.FORWARD_BUTTON,
}
_CURSORS = {
    qt.ARROW_CURSOR: sdl.SDL_SYSTEM_CURSOR_ARROW,
    qt.IBEAM_CURSOR: sdl.SDL_SYSTEM_CURSOR_IBEAM,
    qt.WAIT_CURSOR: sdl.SDL_SYSTEM_CURSOR_WAIT,
    qt.CROSS_CURSOR: sdl.SDL_SYSTEM_CURSOR_CROSSHAIR,
    qt.POINTING_HAND_CURSOR: sdl.SDL_SYSTEM_CURSOR_HAND,
    qt.SIZE_HOR_CURSOR: sdl.SDL_SYSTEM_CURSOR_SIZEWE,
    qt.SIZE_VER_CURSOR: sdl.SDL_SYSTEM_CURSOR_SIZENS,
    qt.SIZE_BDIAG_CURSOR: sdl.SDL_SYSTEM_CURSOR_SIZENESW,
    qt.SIZE_FDIAG_CURSOR: sdl.SDL_SYSTEM_CURSOR_SIZENWSE,
    qt.SIZE_ALL_CURSOR: sdl.SDL_SYSTEM_CURSOR_SIZEALL,
    qt.FORBIDDEN_CURSOR: sdl.SDL_SYSTEM_CURSOR_NO,
    qt.BUSY_CURSOR: sdl.SDL_SYSTEM_CURSOR_WAITARROW,
}


def _qt_buttons(mask: int) -> int:
    return sum(qt_button for button, qt_button in _BUTTONS.items() if mask & (1 << (button - 1)))


def _utf8(data: bytes | None) -> str:
    return data.decode("utf-8", errors="replace") if data else ""


def _rect_tuple(rect: sdl.SDL_Rect) -> _Rect:
    return rect.x, rect.y, rect.w, rect.h


_FINGER_STATES = {sdl.SDL_FINGERDOWN: 1, sdl.SDL_FINGERMOTION: 2, sdl.SDL_FINGERUP: 8}


class SdlPlatform(PlatformIntegration):
    """SDL2-backed platform. Keep video operations on the initializing thread."""

    name = "sdl2"
    _lifecycle = Lock()
    _running = False

    def __init__(self) -> None:
        self._sdl, self._version = load_sdl()
        self._windows: dict[int, SdlWindow] = {}
        self._cursors: dict[int, int] = {}
        self._text_input_rects: dict[int, sdl.SDL_Rect] = {}
        self._buttons = qt.NO_BUTTON
        self._closed = False

        with self._lifecycle:
            if SdlPlatform._running:
                raise RuntimeError("An SDL2 platform is already running")
            lib = self._sdl
            for hint, value in (
                (sdl.SDL_HINT_WINDOWS_DPI_AWARENESS, b"permonitorv2"),
                (sdl.SDL_HINT_WINDOWS_DPI_SCALING, b"1"),
                (sdl.SDL_HINT_MOUSE_FOCUS_CLICKTHROUGH, b"1"),
                (sdl.SDL_HINT_IME_SUPPORT_EXTENDED_TEXT, b"1"),
                (sdl.SDL_HINT_IME_SHOW_UI, b"1"),
                (sdl.SDL_HINT_RENDER_VSYNC, b"0"),
            ):
                lib.SDL_SetHintWithPriority(hint, value, sdl.SDL_HINT_OVERRIDE)
            if lib.SDL_Init(sdl.SDL_INIT_VIDEO) < 0:
                error = self._error("initialize video")
                lib.SDL_Quit()
                raise error
            try:
                self.stopTextInput()
                # There is no raw drop event yet. Disable SDL's heap-owning drop events.
                lib.SDL_EventState(sdl.SDL_DROPFILE, sdl.SDL_DISABLE)
                lib.SDL_EventState(sdl.SDL_DROPTEXT, sdl.SDL_DISABLE)
                self._wake_event = lib.SDL_RegisterEvents(1)
                if self._wake_event == 0xFFFFFFFF:
                    raise self._error("register a wake event")
            except BaseException:
                lib.SDL_Quit()
                raise
            SdlPlatform._running = True

    def _error(self, operation: str) -> RuntimeError:
        reason = _utf8(self._sdl.SDL_GetError()) or "no error details"
        return RuntimeError(f"SDL2 could not {operation}: {reason}")

    def _require_open(self) -> None:
        if self._closed:
            raise RuntimeError("SDL2 platform has shut down")

    _native_event_filter = None

    def _set_native_event_filter(self, callback):
        self._native_event_filter = callback

    def waitEvents(self, timeout: float | None) -> list[RawEvent]:
        """Wait for native input and return all pending translated events."""
        if self._closed:
            return []
        lib = self._sdl
        event = sdl.SDL_Event()
        events: list[RawEvent] = []
        resize_sizes: dict[int, tuple[int, int]] = {}
        deadline = None if timeout is None else monotonic() + max(0.0, timeout)
        while True:
            if deadline is None:
                milliseconds = -1
            else:
                remaining = min(deadline - monotonic(), 2_147_483.647)
                milliseconds = max(0, math.ceil(1000 * remaining))
            if not lib.SDL_WaitEventTimeout(C.byref(event), milliseconds):
                return events
            while True:
                if (self._native_event_filter is not None and event.type != self._wake_event
                        and self._native_event_filter(b"sdl2", C.addressof(event))):
                    if event.type in _DROP_PHASES:
                        lib.SDL_free(event.drop.file)
                    elif event.type == sdl.SDL_TEXTEDITING_EXT:
                        lib.SDL_free(event.editExt.text)
                    events.append(WakeUpEvent())
                else:
                    raw = self._translate(event, resize_sizes)
                    if raw is not None:
                        events.append(raw)
                if not lib.SDL_PollEvent(C.byref(event)):
                    break
            if events or (deadline is not None and monotonic() >= deadline):
                return events

    def wakeUp(self) -> None:
        """Post a registered native event from any thread."""
        with self._lifecycle:
            if self._closed:
                return
            event = sdl.SDL_Event(type=self._wake_event)
            if self._sdl.SDL_PushEvent(C.byref(event)) < 0:
                raise self._error("post a wake event")

    def _capture_buttons(self, buttons: int) -> None:
        if bool(buttons) != bool(self._buttons):
            self._sdl.SDL_CaptureMouse(sdl.SDL_ENABLE if buttons else sdl.SDL_DISABLE)
        self._buttons = buttons

    def _translate(self, event: sdl.SDL_Event, resize_sizes: dict[int, tuple[int, int]]) -> RawEvent | None:
        event_type = event.type
        lib = self._sdl
        if event_type == self._wake_event:
            return WakeUpEvent()
        if event_type == sdl.SDL_QUIT:
            return QuitRequestedEvent()
        if event_type == sdl.SDL_CLIPBOARDUPDATE:
            return ClipboardChangedEvent()
        if event_type in _DROP_PHASES:
            drop = event.drop
            try:
                text = _utf8(C.string_at(drop.file)) if drop.file else ""
                return FileDropEvent(drop.windowID, _DROP_PHASES[event_type], text)
            finally:
                if drop.file:
                    lib.SDL_free(drop.file)
        if event_type == sdl.SDL_DISPLAYEVENT:
            return ScreensChangedEvent()
        if event_type == sdl.SDL_WINDOWEVENT:
            return self._window_event(event.window, resize_sizes)
        if event_type in (sdl.SDL_KEYDOWN, sdl.SDL_KEYUP):
            e = event.key
            key, modifiers = map_key(e.keysym.sym, e.keysym.scancode, e.keysym.mod)
            return KeyEvent(e.windowID, key, e.keysym.scancode, event_type == sdl.SDL_KEYDOWN,
                            bool(e.repeat), modifiers)
        if event_type == sdl.SDL_TEXTINPUT:
            return TextInputEvent(event.text.windowID, _utf8(event.text.text))
        if event_type == sdl.SDL_TEXTEDITING:
            e = event.edit
            return TextEditingEvent(e.windowID, _utf8(e.text), e.start, e.length)
        if event_type == sdl.SDL_TEXTEDITING_EXT:
            e = event.editExt
            try:
                text = _utf8(C.string_at(e.text)) if e.text else ""
                return TextEditingEvent(e.windowID, text, e.start, e.length)
            finally:
                lib.SDL_free(e.text)
        if event_type in _FINGER_STATES:
            e = event.tfinger
            if e.touchId == sdl.SDL_MOUSE_TOUCHID:
                return None
            device_type = getattr(lib, "SDL_GetTouchDeviceType", None)
            is_indirect = device_type is not None and device_type(e.touchId) > 0
            window_id = e.windowID or self._touch_focus_window()
            if window_id:
                contact = TouchContact(e.fingerId, _FINGER_STATES[event_type], e.x, e.y, e.pressure)
                return TouchEvent(window_id, e.touchId, (contact,), int(is_indirect))
            return None
        if event_type == sdl.SDL_MULTIGESTURE:
            e = event.mgesture
            if e.touchId != sdl.SDL_MOUSE_TOUCHID:
                window_id = self._touch_focus_window()
                if window_id:
                    return MultiGestureEvent(window_id, e.touchId, e.x, e.y, e.dDist,
                                             e.dTheta, e.numFingers)
            return None
        if event_type in (sdl.SDL_MOUSEBUTTONDOWN, sdl.SDL_MOUSEBUTTONUP):
            e = event.button
            if e.which == sdl.SDL_TOUCH_MOUSEID:
                return None
            button = _BUTTONS.get(e.button, qt.NO_BUTTON)
            pressed = event_type == sdl.SDL_MOUSEBUTTONDOWN
            buttons = self._buttons | button if pressed else self._buttons & ~button
            self._capture_buttons(buttons)
            return MouseButtonEvent(e.windowID, float(e.x), float(e.y), button, pressed, e.clicks,
                                    buttons, map_modifiers(lib.SDL_GetModState()))
        if event_type == sdl.SDL_MOUSEMOTION:
            e = event.motion
            if e.which == sdl.SDL_TOUCH_MOUSEID:
                return None
            buttons = _qt_buttons(e.state)
            self._capture_buttons(buttons)
            return MouseMoveEvent(e.windowID, float(e.x), float(e.y), buttons,
                                  map_modifiers(lib.SDL_GetModState()))
        if event_type == sdl.SDL_MOUSEWHEEL:
            e = event.wheel
            if e.which == sdl.SDL_TOUCH_MOUSEID:
                return None
            dx, dy = (e.preciseX, e.preciseY) if e.preciseX or e.preciseY else (float(e.x), float(e.y))
            if self._version >= (2, 26, 0):
                x, y = e.mouseX, e.mouseY
            else:
                mouse_x, mouse_y = C.c_int(), C.c_int()
                lib.SDL_GetMouseState(C.byref(mouse_x), C.byref(mouse_y))
                x, y = mouse_x.value, mouse_y.value
            return WheelEvent(e.windowID, float(x), float(y), dx, dy, (dx, dy) != (e.x, e.y),
                              e.direction == sdl.SDL_MOUSEWHEEL_FLIPPED,
                              map_modifiers(lib.SDL_GetModState()))
        if event_type == sdl.SDL_RENDER_DEVICE_RESET:
            for window in self._windows.values():
                window._discard_texture()
                window._texture_reset = True
        return None

    def _touch_focus_window(self):
        handle = self._sdl.SDL_GetKeyboardFocus()
        return self._sdl.SDL_GetWindowID(handle) if handle else 0

    def _window_event(
        self, event: sdl.SDL_WindowEvent, resize_sizes: dict[int, tuple[int, int]],
    ) -> WindowEvent | None:
        window_id = event.windowID
        window = self._windows.get(window_id)
        kind = event.event
        if kind == sdl.SDL_WINDOWEVENT_DISPLAY_CHANGED:
            if window is not None:
                dpr = window.devicePixelRatio()
                if not math.isclose(dpr, window._reported_dpr):
                    window._reported_dpr = dpr
                    return WindowEvent(window_id, EventKind.DPR_CHANGED, (dpr,))
            return None
        if kind in (sdl.SDL_WINDOWEVENT_RESIZED, sdl.SDL_WINDOWEVENT_SIZE_CHANGED):
            size = (event.data1, event.data2)
            previous = window._reported_size if window is not None else resize_sizes.get(window_id)
            if size == previous:
                return None
            if window is not None:
                window._reported_size = size
            else:
                resize_sizes[window_id] = size
            return WindowEvent(window_id, EventKind.RESIZED, size)
        if kind == sdl.SDL_WINDOWEVENT_MOVED:
            return WindowEvent(window_id, EventKind.MOVED, (event.data1, event.data2))
        if kind == sdl.SDL_WINDOWEVENT_FOCUS_GAINED:
            self._apply_text_input_rect(window_id)
        elif kind == sdl.SDL_WINDOWEVENT_FOCUS_LOST and self._buttons:
            self._capture_buttons(qt.NO_BUTTON)
        if kind in _WINDOW_EVENTS:
            return WindowEvent(window_id, _WINDOW_EVENTS[kind])
        return None

    def createWindow(
        self, kind: WindowKind, title: str, x: int | None, y: int | None,
        w: int, h: int, flags: WindowFlags,
    ) -> SdlWindow:
        """Create a hidden native SDL window and its renderer."""
        self._require_open()
        if min(w, h) <= 0:
            raise ValueError("Window dimensions must be positive")
        native_flags = sdl.SDL_WINDOW_HIDDEN | sdl.SDL_WINDOW_ALLOW_HIGHDPI
        if kind in _POPUP_FLAGS:
            # Homebrew's SDL2 compatibility library uses SDL3 popups with
            # parent-relative positions. Kestrel controls popup geometry itself.
            if sys.platform != "darwin":
                native_flags |= _POPUP_FLAGS[kind]
            flags |= (
                WindowFlags.FRAMELESS | WindowFlags.SKIP_TASKBAR | WindowFlags.STAYS_ON_TOP
            )
        for flag, native in _WINDOW_FLAGS.items():
            if flags & flag:
                native_flags |= native
        window = SdlWindow(
            self, title, sdl.SDL_WINDOWPOS_CENTERED if x is None else x,
            sdl.SDL_WINDOWPOS_CENTERED if y is None else y, w, h, native_flags,
        )
        self._windows[window.id] = window
        return window

    def screens(self) -> list[ScreenInfo]:
        """Return SDL's current logical display configuration."""
        self._require_open()
        lib = self._sdl
        displayed_dpr = {
            lib.SDL_GetWindowDisplayIndex(window._window): window.devicePixelRatio()
            for window in self._windows.values()
        }
        screens = []
        for index in range(lib.SDL_GetNumVideoDisplays()):
            bounds, usable, mode = sdl.SDL_Rect(), sdl.SDL_Rect(), sdl.SDL_DisplayMode()
            if lib.SDL_GetDisplayBounds(index, C.byref(bounds)) < 0:
                continue
            if lib.SDL_GetDisplayUsableBounds(index, C.byref(usable)) < 0:
                usable = bounds
            lib.SDL_GetCurrentDisplayMode(index, C.byref(mode))
            screens.append(ScreenInfo(
                _rect_tuple(bounds), _rect_tuple(usable), displayed_dpr.get(index, 1.0),
                float(mode.refresh_rate), _utf8(lib.SDL_GetDisplayName(index)),
            ))
        return screens

    def supportsPrimarySelection(self):
        """Return whether this SDL library exposes primary-selection text."""
        return sys.platform not in ("win32", "darwin") and all(hasattr(self._sdl, name) for name in
                   ("SDL_GetPrimarySelectionText", "SDL_SetPrimarySelectionText"))

    def primarySelectionText(self):
        """Read the SDL primary selection as UTF-8 text."""
        self._require_open()
        pointer = self._sdl.SDL_GetPrimarySelectionText()
        try:
            return _utf8(C.string_at(pointer)) if pointer else ""
        finally:
            self._sdl.SDL_free(pointer)

    def setPrimarySelectionText(self, text):
        """Publish text to the SDL primary selection."""
        self._require_open()
        if self._sdl.SDL_SetPrimarySelectionText(text.encode()) < 0:
            raise self._error("write the primary selection")

    def clipboardText(self) -> str:
        """Read SDL's UTF-8 clipboard and release the returned buffer."""
        self._require_open()
        lib = self._sdl
        lib.SDL_ClearError()
        pointer = lib.SDL_GetClipboardText()
        try:
            if not pointer or lib.SDL_GetError():
                raise self._error("read the clipboard")
            return _utf8(C.string_at(pointer))
        finally:
            lib.SDL_free(pointer)

    def setClipboardText(self, text: str) -> None:
        """Store UTF-8 text on the SDL clipboard."""
        self._require_open()
        if self._sdl.SDL_SetClipboardText(text.encode()) < 0:
            raise self._error("write the clipboard")

    def setCursor(self, shape: int) -> None:
        """Select a cached SDL system cursor, or hide it for BlankCursor."""
        self._require_open()
        lib = self._sdl
        if shape == qt.BLANK_CURSOR:
            lib.SDL_ShowCursor(sdl.SDL_DISABLE)
            return
        kind = _CURSORS.get(shape, sdl.SDL_SYSTEM_CURSOR_ARROW)
        cursor = self._cursors.get(kind)
        if cursor is None:
            cursor = lib.SDL_CreateSystemCursor(kind)
            if cursor:
                self._cursors[kind] = cursor
        if cursor:
            lib.SDL_SetCursor(cursor)
        lib.SDL_ShowCursor(sdl.SDL_ENABLE)

    def startTextInput(self) -> None:
        """Enable SDL text input and native IME composition."""
        self._require_open()
        focus = self._sdl.SDL_GetKeyboardFocus()
        if focus:
            self._apply_text_input_rect(self._sdl.SDL_GetWindowID(focus))
        self._sdl.SDL_StartTextInput()

    def stopTextInput(self) -> None:
        """Disable SDL text input and native IME composition."""
        self._require_open()
        self._sdl.SDL_StopTextInput()

    def setTextInputRect(self, window_id: int, x: int, y: int, w: int, h: int) -> None:
        """Store the logical IME rectangle and apply it when the window has focus."""
        self._require_open()
        if window_id not in self._windows:
            raise ValueError(f"No SDL2 window with ID {window_id}")
        self._text_input_rects[window_id] = sdl.SDL_Rect(x, y, w, h)
        focus = self._sdl.SDL_GetKeyboardFocus()
        if not focus or self._sdl.SDL_GetWindowID(focus) == window_id:
            self._apply_text_input_rect(window_id)

    def _apply_text_input_rect(self, window_id: int) -> None:
        rect = self._text_input_rects.get(window_id)
        if rect is not None:
            self._sdl.SDL_SetTextInputRect(C.byref(rect))

    def mouseButtonsAndPosition(self) -> tuple[int, float, float]:
        """Read SDL's global mouse position and current Qt button mask."""
        self._require_open()
        x, y = C.c_int(), C.c_int()
        buttons = self._sdl.SDL_GetGlobalMouseState(C.byref(x), C.byref(y))
        return _qt_buttons(buttons), float(x.value), float(y.value)

    def keyboardModifiers(self) -> int:
        """Read the current modifiers from SDL."""
        self._require_open()
        return map_modifiers(self._sdl.SDL_GetModState())

    def setCursorPosition(self, x: int, y: int) -> None:
        """Move the pointer globally on video drivers that support it."""
        self._require_open()
        self._sdl.SDL_WarpMouseGlobal(x, y)

    def shutdown(self) -> None:
        """Destroy windows and cursors and shut down SDL."""
        with self._lifecycle:
            if self._closed:
                return
            lib = self._sdl
            for window in list(self._windows.values()):
                window.destroy()
            if self._cursors:
                lib.SDL_SetCursor(lib.SDL_GetDefaultCursor())
                for cursor in self._cursors.values():
                    lib.SDL_FreeCursor(cursor)
                self._cursors.clear()
            # SDL transfers ownership of queued drop and extended IME strings.
            event = sdl.SDL_Event()
            for first, last in ((sdl.SDL_TEXTEDITING_EXT, sdl.SDL_TEXTEDITING_EXT),
                                (sdl.SDL_DROPFILE, sdl.SDL_DROPCOMPLETE)):
                while lib.SDL_PeepEvents(C.byref(event), 1, sdl.SDL_GETEVENT, first, last) == 1:
                    pointer = event.editExt.text if event.type == sdl.SDL_TEXTEDITING_EXT else event.drop.file
                    lib.SDL_free(pointer)
            lib.SDL_Quit()
            self._closed = True
            SdlPlatform._running = False


class SdlWindow(PlatformWindow):
    """A native SDL window with a physical-pixel Skia surface and texture."""

    def __init__(
        self, platform: SdlPlatform, title: str, x: int, y: int, w: int, h: int, flags: int,
    ) -> None:
        self._platform = platform
        self._lib = lib = platform._sdl
        self._window = lib.SDL_CreateWindow(title.encode(), x, y, w, h, flags)
        if not self._window:
            raise platform._error("create a window")
        self._renderer = self._texture = None
        self._surface: skia.Surface | None = None
        self._surface_geometry: tuple[int, int, int, int] | None = None
        self._reported_size: tuple[int, int] | None = None
        self._texture_reset = False
        self._modal_parent: SdlWindow | None = None
        self.id = lib.SDL_GetWindowID(self._window)
        try:
            if not self.id:
                raise platform._error("get the window ID")
            if os.environ.get("KESTRELUI_SDL_RENDERER") != "software":
                self._renderer = lib.SDL_CreateRenderer(self._window, -1, sdl.SDL_RENDERER_ACCELERATED)
            if not self._renderer:
                self._renderer = lib.SDL_CreateRenderer(self._window, -1, sdl.SDL_RENDERER_SOFTWARE)
            if not self._renderer:
                raise platform._error("create a renderer")
            self._reported_dpr = self.devicePixelRatio()
        except BaseException:
            self.destroy()
            raise

    def _handle(self) -> int:
        if not self._window:
            raise RuntimeError("SDL2 window has been destroyed")
        return self._window

    def _discard_texture(self) -> None:
        if self._texture:
            self._lib.SDL_DestroyTexture(self._texture)
            self._texture = None

    def _backing_geometry(self) -> tuple[int, int, int, int]:
        window = self._handle()
        w, h, pw, ph = C.c_int(), C.c_int(), C.c_int(), C.c_int()
        self._lib.SDL_GetWindowSize(window, C.byref(w), C.byref(h))
        if self._lib.SDL_GetRendererOutputSize(self._renderer, C.byref(pw), C.byref(ph)) < 0:
            raise self._platform._error("get the drawable size")
        return w.value, h.value, pw.value or w.value, ph.value or h.value

    def setTitle(self, title: str) -> None:
        """Set the native caption."""
        self._lib.SDL_SetWindowTitle(self._handle(), title.encode())

    def setIcon(self, width: int, height: int, rgba: bytes) -> None:
        """Copy an RGBA window icon into the native window system."""
        if not rgba:
            return
        pixels = C.create_string_buffer(rgba)
        offsets = (0, 8, 16, 24) if sys.byteorder == "little" else (24, 16, 8, 0)
        masks = tuple(0xFF << offset for offset in offsets)
        lib = self._platform._sdl
        surface = lib.SDL_CreateRGBSurfaceFrom(pixels, width, height, 32, width * 4, *masks)
        if surface:
            try:
                lib.SDL_SetWindowIcon(self._handle(), surface)
            finally:
                lib.SDL_FreeSurface(surface)

    def setGeometry(self, x: int, y: int, w: int, h: int) -> None:
        """Set logical window geometry."""
        window = self._handle()
        if min(w, h) <= 0:
            raise ValueError("Window dimensions must be positive")
        self._lib.SDL_SetWindowPosition(window, x, y)
        self._lib.SDL_SetWindowSize(window, w, h)
        if self._surface_geometry is not None and self._backing_geometry() != self._surface_geometry:
            self._surface = self._surface_geometry = None
            self._discard_texture()

    def geometry(self) -> _Rect:
        """Return SDL's current logical window geometry."""
        window = self._handle()
        x, y, w, h = C.c_int(), C.c_int(), C.c_int(), C.c_int()
        self._lib.SDL_GetWindowPosition(window, C.byref(x), C.byref(y))
        self._lib.SDL_GetWindowSize(window, C.byref(w), C.byref(h))
        return x.value, y.value, w.value, h.value

    def setVisible(self, visible: bool) -> None:
        """Show or hide the SDL window."""
        action = self._lib.SDL_ShowWindow if visible else self._lib.SDL_HideWindow
        action(self._handle())

    def isExposed(self) -> bool:
        """Return whether SDL reports a shown, non-minimized window."""
        if not self._window:
            return False
        flags = self._lib.SDL_GetWindowFlags(self._window)
        return bool(flags & sdl.SDL_WINDOW_SHOWN) and not (
            flags & (sdl.SDL_WINDOW_HIDDEN | sdl.SDL_WINDOW_MINIMIZED)
        )

    def raise_(self) -> None:
        """Ask SDL to raise the window."""
        self._lib.SDL_RaiseWindow(self._handle())

    def activate(self) -> None:
        """Ask SDL to raise the window and give it input focus."""
        self.raise_()

    def setMinimumSize(self, w: int, h: int) -> None:
        """Set SDL's logical minimum window size."""
        self._lib.SDL_SetWindowMinimumSize(self._handle(), max(1, w), max(1, h))

    def setMaximumSize(self, w: int, h: int) -> None:
        """Set SDL's logical maximum window size."""
        self._lib.SDL_SetWindowMaximumSize(self._handle(), max(1, w), max(1, h))

    def setOpacity(self, opacity: float) -> None:
        """Set native window opacity on drivers that support it."""
        self._lib.SDL_SetWindowOpacity(self._handle(), max(0.0, min(1.0, opacity)))

    def setModalFor(self, parent: PlatformWindow | None) -> None:
        """Request native modality on video drivers that support it."""
        window = self._handle()
        if parent is not None:
            if not isinstance(parent, SdlWindow) or parent._platform is not self._platform:
                raise ValueError("Modal parent must belong to the same platform")
            self._lib.SDL_SetWindowModalFor(window, parent._handle())
        elif self._modal_parent is not None:
            self._lib.SDL_SetWindowModalFor(window, None)
        self._modal_parent = parent

    def setWindowState(self, state: int) -> None:
        """Apply the requested fullscreen, minimized, maximized, or active state."""
        window = self._handle()
        lib = self._lib
        state_flags = lib.SDL_GetWindowFlags(window)
        fullscreen = bool(state & qt.WINDOW_FULL_SCREEN)
        if fullscreen != bool(state_flags & sdl.SDL_WINDOW_FULLSCREEN):
            if lib.SDL_SetWindowFullscreen(window, sdl.SDL_WINDOW_FULLSCREEN_DESKTOP if fullscreen else 0) < 0:
                raise self._platform._error("change fullscreen mode")
        if state & qt.WINDOW_MINIMIZED:
            lib.SDL_MinimizeWindow(window)
        elif state & qt.WINDOW_MAXIMIZED:
            lib.SDL_MaximizeWindow(window)
        elif state_flags & (sdl.SDL_WINDOW_MINIMIZED | sdl.SDL_WINDOW_MAXIMIZED):
            lib.SDL_RestoreWindow(window)
        if state & qt.WINDOW_ACTIVE:
            self.activate()

    def devicePixelRatio(self) -> float:
        """Calculate the scale from drawable pixels and logical width."""
        w, h, pw, ph = self._backing_geometry()
        return pw / w if w and pw else ph / h if h and ph else 1.0

    def backingStore(self) -> skia.Surface:
        """Return the current physical-pixel raster surface."""
        geometry = self._backing_geometry()
        if geometry != self._surface_geometry or self._surface is None:
            self._surface = _make_surface(*geometry[2:])
            self._surface_geometry = geometry
            self._discard_texture()
        return self._surface

    def flush(self, dirty: list[_Rect] | None) -> None:
        """Upload only the dirty pixel regions and present the resulting texture."""
        surface = self.backingStore()
        w, h = surface.width(), surface.height()
        lib = self._lib
        if not self._texture:
            self._texture = lib.SDL_CreateTexture(
                self._renderer, sdl.SDL_PIXELFORMAT_BGRA32, sdl.SDL_TEXTUREACCESS_STREAMING, w, h,
            )
            if not self._texture:
                raise self._platform._error("create a texture")

        full = dirty is None or self._texture_reset
        regions = [None] if full else _clipped_rects(dirty, w, h)
        pixels = skia.Pixmap()
        if not surface.peekPixels(pixels):
            raise RuntimeError("Could not access the Skia backing store pixels")
        pitch = pixels.rowBytes()
        view = pixels.writable_addr()
        address = C.addressof(C.c_char.from_buffer(view))
        for region in regions:
            if region is None:
                rect, offset = None, 0
            else:
                x, y, rw, rh = region
                rect, offset = C.byref(sdl.SDL_Rect(x, y, rw, rh)), y * pitch + 4 * x
            if lib.SDL_UpdateTexture(self._texture, rect, address + offset, pitch) < 0:
                raise self._platform._error("update the texture")
        if lib.SDL_RenderCopy(self._renderer, self._texture, None, None) < 0:
            raise self._platform._error("copy the texture to the renderer")
        lib.SDL_RenderPresent(self._renderer)
        self._texture_reset = False

    def destroy(self) -> None:
        """Destroy the texture, renderer, and native window in order."""
        if not self._window:
            return
        self._discard_texture()
        if self._renderer:
            self._lib.SDL_DestroyRenderer(self._renderer)
            self._renderer = None
        self._lib.SDL_DestroyWindow(self._window)
        self._window = self._surface = self._surface_geometry = self._modal_parent = None
        self._platform._windows.pop(self.id, None)
        self._platform._text_input_rects.pop(self.id, None)


_DROP_PHASES = {
    sdl.SDL_DROPBEGIN: "begin",
    sdl.SDL_DROPFILE: "file",
    sdl.SDL_DROPTEXT: "text",
    sdl.SDL_DROPCOMPLETE: "complete",
}
