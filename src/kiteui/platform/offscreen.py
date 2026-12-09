"""In-process platform for applications and tests without a native display."""

from __future__ import annotations

import math
from collections import deque
from itertools import count
from threading import Condition
from typing import Iterable

import skia

from . import qtvalues as qt
from ._raster import _clipped_rects, _make_surface
from .base import (
    ClipboardChangedEvent,
    KeyEvent,
    MouseButtonEvent,
    MouseMoveEvent,
    PlatformIntegration,
    PlatformWindow,
    RawEvent,
    ScreenInfo,
    WakeUpEvent,
    WheelEvent,
    WindowEvent,
    WindowEventKind,
    WindowFlags,
    WindowKind,
    _Rect,
)


class OffscreenPlatform(PlatformIntegration):
    """Window system with configurable displays and an injectable event queue."""

    name = "offscreen"

    def __init__(
        self, dpr: float = 1.0, screen_size: tuple[int, int] = (1920, 1080),
        *, screens: Iterable[ScreenInfo] | None = None,
    ) -> None:
        if screens is None:
            geometry = (0, 0, *screen_size)
            screens = [ScreenInfo(geometry, geometry, dpr, 60.0, "Offscreen")]
        self._screens = list(screens)
        if not self._screens or any(
            not math.isfinite(screen.dpr) or screen.dpr <= 0
            or min(screen.geometry[2:]) <= 0
            for screen in self._screens
        ):
            raise ValueError("Offscreen requires screens with positive geometry and DPR")
        self._condition = Condition()
        self._events: deque[RawEvent] = deque()
        self._windows: dict[int, OffscreenWindow] = {}
        self._ids = count(1)
        self._closed = False
        self._active_window: OffscreenWindow | None = None
        self._clipboard = ""
        self._mouse = (qt.NO_BUTTON, 0.0, 0.0)
        self._modifiers = qt.NO_MODIFIER
        self.cursorShape = qt.ARROW_CURSOR
        self.textInputActive = False
        self.textInputRect: tuple[int, int, int, int, int] | None = None

    def waitEvents(self, timeout: float | None) -> list[RawEvent]:
        """Wait for injected events, then drain them in FIFO order."""
        with self._condition:
            self._condition.wait_for(lambda: self._events or self._closed, timeout)
            events = list(self._events)
            self._events.clear()
            return events

    def inject(self, raw_event: RawEvent) -> None:
        """Append a raw event and unblock the waiting event loop."""
        with self._condition:
            if self._closed:
                return
            if isinstance(raw_event, WindowEvent) and raw_event.data:
                window = self._windows.get(raw_event.window_id)
                if window is not None and raw_event.kind in (WindowEventKind.MOVED, WindowEventKind.RESIZED):
                    x, y, w, h = window.geometry()
                    if raw_event.kind is WindowEventKind.MOVED:
                        x, y = raw_event.data
                    else:
                        w, h = raw_event.data
                    window.setGeometry(x, y, w, h)
                    return
            if isinstance(raw_event, (MouseButtonEvent, MouseMoveEvent, WheelEvent)):
                window = self._windows.get(raw_event.window_id)
                x, y = window._geometry[:2] if window is not None else (0, 0)
                buttons = self._mouse[0] if isinstance(raw_event, WheelEvent) else raw_event.buttons
                self._mouse = (buttons, x + raw_event.x, y + raw_event.y)
            if isinstance(raw_event, (KeyEvent, MouseButtonEvent, MouseMoveEvent, WheelEvent)):
                self._modifiers = raw_event.modifiers
            self._enqueue(raw_event)

    def _enqueue(self, event):
        with self._condition:
            if not self._closed:
                self._events.append(event)
                self._condition.notify()

    def wakeUp(self) -> None:
        """Append a wake event from any thread."""
        self.inject(WakeUpEvent())

    def createWindow(
        self, kind: WindowKind, title: str, x: int | None, y: int | None,
        w: int, h: int, flags: WindowFlags,
    ) -> OffscreenWindow:
        """Create a hidden in-process window centered on unspecified axes."""
        if self._closed:
            raise RuntimeError("Offscreen platform has shut down")
        if min(w, h) <= 0:
            raise ValueError("Window dimensions must be positive")
        sx, sy, sw, sh = self._screens[0].geometry
        x = sx + (sw - w) // 2 if x is None else x
        y = sy + (sh - h) // 2 if y is None else y
        if kind in (WindowKind.POPUP, WindowKind.TOOLTIP):
            flags |= WindowFlags.FRAMELESS | WindowFlags.STAYS_ON_TOP | WindowFlags.SKIP_TASKBAR
        window = OffscreenWindow(self, next(self._ids), kind, title, (x, y, w, h), flags)
        self._windows[window.id] = window
        return window

    def screens(self) -> list[ScreenInfo]:
        """Return a copy of the simulated display list."""
        return self._screens.copy()

    def clipboardText(self) -> str:
        """Read the in-memory clipboard."""
        return self._clipboard

    def setClipboardText(self, text: str) -> None:
        """Write the in-memory clipboard and notify the event loop of changes."""
        if text != self._clipboard:
            self._clipboard = text
            self.inject(ClipboardChangedEvent())

    def setCursor(self, shape: int) -> None:
        """Store the simulated cursor shape."""
        self.cursorShape = shape

    def startTextInput(self) -> None:
        """Mark text input active."""
        self.textInputActive = True

    def stopTextInput(self) -> None:
        """Mark text input inactive."""
        self.textInputActive = False

    def setTextInputRect(self, window_id: int, x: int, y: int, w: int, h: int) -> None:
        """Record the target window and logical IME anchor in textInputRect."""
        self.textInputRect = (window_id, x, y, w, h)

    def mouseButtonsAndPosition(self) -> tuple[int, float, float]:
        """Return the global mouse state from the most recent injected mouse event."""
        return self._mouse

    def keyboardModifiers(self) -> int:
        """Return modifiers from the latest injected input event."""
        return self._modifiers

    def setCursorPosition(self, x: int, y: int) -> None:
        """Set the simulated global pointer position."""
        with self._condition:
            self._mouse = (self._mouse[0], float(x), float(y))

    def shutdown(self) -> None:
        """Destroy simulated windows and release any event waiters."""
        with self._condition:
            if self._closed:
                return
            self._closed = True
            for window in list(self._windows.values()):
                window.destroy()
            self.stopTextInput()
            self._events.clear()
            self._condition.notify_all()

    def _set_active_window(self, window: OffscreenWindow | None) -> None:
        previous = self._active_window
        if window is previous:
            return
        self._active_window = window
        if previous is not None:
            previous._emit(WindowEventKind.FOCUS_OUT)
        if window is not None:
            window._emit(WindowEventKind.FOCUS_IN)


class OffscreenWindow(PlatformWindow):
    """Simulated window whose presented frame can be inspected with grab()."""

    def __init__(
        self, platform: OffscreenPlatform, window_id: int, kind: WindowKind,
        title: str, geometry: _Rect, flags: WindowFlags,
    ) -> None:
        self._platform = platform
        self.id = window_id
        self.kind = kind
        self.flags = flags
        self._title = title
        self._icon_pixels = None
        self._geometry = geometry
        self._visible = False
        self._destroyed = False
        self._minimum_size = (1, 1)
        self._maximum_size = (0, 0)
        self._opacity = 1.0
        self._modal_parent: OffscreenWindow | None = None
        self._state = qt.WINDOW_NO_STATE
        self._surface: skia.Surface | None = None
        self._front: skia.Surface | None = None
        self._last_frame: skia.Image | None = None
        self._full_snapshot = False
        self.flushCount = 0

    def _require_alive(self) -> None:
        if self._destroyed:
            raise RuntimeError("Offscreen window has been destroyed")

    def _emit(self, kind: WindowEventKind, data: tuple[int, int] | tuple[float] | None = None) -> None:
        self._platform._enqueue(WindowEvent(self.id, kind, data))

    def setTitle(self, title: str) -> None:
        """Set the simulated caption."""
        self._require_alive()
        self._title = title

    def setIcon(self, width: int, height: int, rgba: bytes) -> None:
        """Store the simulated window icon."""
        self._require_alive()
        self._icon_pixels = (width, height, rgba) if rgba else None

    def setGeometry(self, x: int, y: int, w: int, h: int) -> None:
        """Change the logical position and size and queue matching notifications."""
        self._require_alive()
        if min(w, h) <= 0:
            raise ValueError("Window dimensions must be positive")
        old_x, old_y, old_w, old_h = self._geometry
        old_dpr = self.devicePixelRatio()
        min_w, min_h = self._minimum_size
        max_w, max_h = self._maximum_size
        w = max(min_w, min(w, max_w) if max_w else w)
        h = max(min_h, min(h, max_h) if max_h else h)
        self._geometry = (x, y, w, h)
        dpr = self.devicePixelRatio()
        if (x, y) != (old_x, old_y):
            self._emit(WindowEventKind.MOVED, (x, y))
        if (w, h) != (old_w, old_h):
            self._emit(WindowEventKind.RESIZED, (w, h))
        if dpr != old_dpr:
            self._emit(WindowEventKind.DPR_CHANGED, (dpr,))
        if (w, h, dpr) != (old_w, old_h, old_dpr):
            if self._front is not None and self._last_frame is None:
                self._last_frame = self._front.makeImageSnapshot()
            self._surface = self._front = None
            self._full_snapshot = False

    def geometry(self) -> _Rect:
        """Return the current logical geometry."""
        self._require_alive()
        return self._geometry

    def setVisible(self, visible: bool) -> None:
        """Show or hide the simulated window."""
        self._require_alive()
        if self._visible == visible:
            return
        self._visible = visible
        self._emit(WindowEventKind.SHOWN if visible else WindowEventKind.HIDDEN)
        if visible:
            self._emit(WindowEventKind.EXPOSED)
        elif self._platform._active_window is self:
            self._platform._set_active_window(None)

    def isExposed(self) -> bool:
        """Return whether the simulated window is shown and not minimized."""
        return self._visible and not self._destroyed and not (self._state & qt.WINDOW_MINIMIZED)

    def raise_(self) -> None:
        """Place the window above its simulated siblings."""
        self._require_alive()
        windows = self._platform._windows
        windows[self.id] = windows.pop(self.id)

    def lower(self) -> None:
        """Place the window below its simulated siblings."""
        self._require_alive()
        windows = self._platform._windows
        windows.pop(self.id)
        siblings = windows.copy()
        windows.clear()
        windows[self.id] = self
        windows.update(siblings)

    def activate(self) -> None:
        """Focus the window if it is visible."""
        self._require_alive()
        if self._visible:
            self.raise_()
            self._platform._set_active_window(self)

    def setMinimumSize(self, w: int, h: int) -> None:
        """Set the minimum logical size."""
        self._require_alive()
        self._minimum_size = (max(1, w), max(1, h))
        self.setGeometry(*self._geometry)

    def setMaximumSize(self, w: int, h: int) -> None:
        """Set logical size limits, with zero indicating no limit."""
        self._require_alive()
        self._maximum_size = (max(0, w), max(0, h))
        self.setGeometry(*self._geometry)

    def setOpacity(self, opacity: float) -> None:
        """Store the simulated window opacity."""
        self._require_alive()
        self._opacity = max(0.0, min(1.0, opacity))

    def setModalFor(self, parent: PlatformWindow | None) -> None:
        """Set or clear the simulated modal parent."""
        self._require_alive()
        if parent is not None:
            if not isinstance(parent, OffscreenWindow) or parent._platform is not self._platform:
                raise ValueError("Modal parent must belong to the same platform")
            parent._require_alive()
        self._modal_parent = parent

    def setWindowState(self, state: int) -> None:
        """Store the state and queue minimize, maximize, or restore notifications."""
        self._require_alive()
        presentations = qt.WINDOW_MINIMIZED | qt.WINDOW_MAXIMIZED | qt.WINDOW_FULL_SCREEN
        if (self._state & presentations) != (state & presentations):
            if state & qt.WINDOW_MINIMIZED:
                self._emit(WindowEventKind.MINIMIZED)
            elif state & qt.WINDOW_MAXIMIZED:
                self._emit(WindowEventKind.MAXIMIZED)
            elif not state & qt.WINDOW_FULL_SCREEN:
                self._emit(WindowEventKind.RESTORED)
        self._state = state
        if state & qt.WINDOW_ACTIVE:
            self.activate()

    def devicePixelRatio(self) -> float:
        """Return the DPR of the screen containing the window center."""
        self._require_alive()
        x, y, w, h = self._geometry
        cx, cy = x + w / 2, y + h / 2
        for screen in self._platform._screens:
            sx, sy, sw, sh = screen.geometry
            if sx <= cx < sx + sw and sy <= cy < sy + sh:
                return screen.dpr
        return self._platform._screens[0].dpr

    def backingStore(self) -> skia.Surface:
        """Return a physical-pixel raster surface for the current geometry."""
        self._require_alive()
        if self._surface is None:
            _, _, w, h = self._geometry
            dpr = self.devicePixelRatio()
            self._surface = _make_surface(max(1, round(w * dpr)), max(1, round(h * dpr)))
        return self._surface

    def flush(self, dirty: list[_Rect] | None) -> None:
        """Present the whole backing store or copy only its dirty regions."""
        surface = self.backingStore()
        w, h = surface.width(), surface.height()
        rects = [] if dirty is None else list(_clipped_rects(dirty, w, h))
        full = dirty is None or rects == [(0, 0, w, h)]
        if full and self._front is None and self._last_frame is not None and not self._full_snapshot:
            # A replacement backing store can present a snapshot without a
            # second large allocation on each resize. The initial frame and
            # subsequent paints at the same size use a separate front buffer.
            self._last_frame = surface.makeImageSnapshot()
            self._full_snapshot = True
            self.flushCount += 1
            return
        pixels = skia.Pixmap()
        if self._front is None:
            self._front = _make_surface(w, h)
            if self._full_snapshot:
                if not full:
                    if not self._last_frame.peekPixels(pixels):
                        raise RuntimeError("Could not access the offscreen snapshot pixels")
                    self._front.writePixels(pixels, 0, 0)
                self._full_snapshot = False
        if not surface.peekPixels(pixels):
            raise RuntimeError("Could not access the offscreen backing store pixels")
        if full:
            self._front.writePixels(pixels, 0, 0)
        else:
            subset = skia.Pixmap()
            for rect in rects:
                if pixels.extractSubset(subset, skia.IRect.MakeXYWH(*rect)):
                    self._front.writePixels(subset, rect[0], rect[1])
        self._last_frame = None
        self.flushCount += 1

    def grab(self) -> skia.Image | None:
        """Return the last presented image, or None before the first flush."""
        self._require_alive()
        if self._last_frame is None and self._front is not None:
            # Copy on capture so later updates never copy the full front buffer.
            pixels = skia.Pixmap()
            if not self._front.peekPixels(pixels):
                raise RuntimeError("Could not access the offscreen front buffer pixels")
            self._last_frame = skia.Image.MakeRasterCopy(pixels)
        return self._last_frame

    def destroy(self) -> None:
        """Release this window and its buffers."""
        if self._destroyed:
            return
        if self._platform._active_window is self:
            self._platform._set_active_window(None)
        self._destroyed = True
        self._surface = self._front = self._last_frame = None
        self._modal_parent = None
        self._platform._windows.pop(self.id, None)
