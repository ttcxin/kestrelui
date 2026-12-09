"""Platform interfaces and backend-independent native input events."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum, IntFlag, auto
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import skia


_Rect = tuple[int, int, int, int]


class WindowKind(Enum):
    """Role of a top-level native window."""

    NORMAL = auto()
    DIALOG = auto()
    POPUP = auto()
    TOOLTIP = auto()


class WindowFlags(IntFlag):
    """Optional native window attributes."""

    FRAMELESS = auto()
    RESIZABLE = auto()
    STAYS_ON_TOP = auto()
    SKIP_TASKBAR = auto()
    TRANSPARENT = auto()


class WindowEventKind(Enum):
    """Window lifecycle, focus, and geometry notifications."""

    SHOWN = auto()
    HIDDEN = auto()
    EXPOSED = auto()
    MOVED = auto()
    RESIZED = auto()
    CLOSE_REQUESTED = auto()
    FOCUS_IN = auto()
    FOCUS_OUT = auto()
    ENTER = auto()
    LEAVE = auto()
    DPR_CHANGED = auto()
    MINIMIZED = auto()
    MAXIMIZED = auto()
    RESTORED = auto()


@dataclass(frozen=True, slots=True)
class ScreenInfo:
    """Display geometry and usable geometry in logical desktop coordinates."""

    geometry: _Rect
    available_geometry: _Rect
    dpr: float
    refresh_rate: float
    name: str


@dataclass(frozen=True, slots=True)
class WindowEvent:
    """A window change, with position, size, or DPR data when applicable."""

    window_id: int
    kind: WindowEventKind
    data: tuple[int, int] | tuple[float] | None = None


@dataclass(frozen=True, slots=True)
class MouseButtonEvent:
    """A press or release with the button mask after the change."""

    window_id: int
    x: float
    y: float
    button: int
    pressed: bool
    clicks: int
    buttons: int
    modifiers: int
    source: int = 0


@dataclass(frozen=True, slots=True)
class MouseMoveEvent:
    """A mouse position and button mask in window-relative logical units."""

    window_id: int
    x: float
    y: float
    buttons: int
    modifiers: int
    source: int = 0


@dataclass(frozen=True, slots=True)
class WheelEvent:
    """Wheel deltas in notches with a window-relative mouse position."""

    window_id: int
    x: float
    y: float
    dx: float
    dy: float
    precise: bool
    inverted: bool
    modifiers: int


@dataclass(frozen=True, slots=True)
class KeyEvent:
    """A key press or release with its platform scancode and Qt key value."""

    window_id: int
    key: int
    scancode: int
    pressed: bool
    repeat: bool
    modifiers: int


@dataclass(frozen=True, slots=True)
class TextInputEvent:
    """Committed text from the platform text input service."""

    window_id: int
    text: str


@dataclass(frozen=True, slots=True)
class TextEditingEvent:
    """Current IME composition text and selection."""

    window_id: int
    preedit: str
    cursor: int
    selection_length: int


@dataclass(frozen=True, slots=True)
class QuitRequestedEvent:
    """The platform requested application termination."""


@dataclass(frozen=True, slots=True)
class ScreensChangedEvent:
    """Display configuration changed."""


@dataclass(frozen=True, slots=True)
class ClipboardChangedEvent:
    """Clipboard contents changed."""


@dataclass(frozen=True, slots=True)
class WakeUpEvent:
    """An explicit wake request for the native event loop."""


@dataclass(frozen=True, slots=True)
class FileDropEvent:
    """One SDL drop phase and its optional file or text payload."""

    window_id: int
    phase: str
    text: str = ""


@dataclass(frozen=True, slots=True)
class ExternalDropEvent:
    """An offscreen drop with an explicit position and MIME payload."""

    window_id: int
    x: float
    y: float
    mime: object


@dataclass(frozen=True, slots=True)
class TouchContact:
    """A changed finger in normalized window coordinates."""

    id: int
    state: int
    x: float
    y: float
    pressure: float


@dataclass(frozen=True, slots=True)
class TouchEvent:
    """One set of changed fingers or a cancellation on a touch device."""

    window_id: int
    device_id: int
    contacts: tuple[TouchContact, ...]
    device_type: int = 0
    cancel: bool = False


@dataclass(frozen=True, slots=True)
class MultiGestureEvent:
    """An SDL multi-finger gesture delta in normalized coordinates."""

    window_id: int
    device_id: int
    x: float
    y: float
    distance: float
    angle: float
    fingers: int


RawEvent = (
    WindowEvent | MouseButtonEvent | MouseMoveEvent | WheelEvent | KeyEvent
    | TextInputEvent | TextEditingEvent | QuitRequestedEvent | ScreensChangedEvent
    | ClipboardChangedEvent | WakeUpEvent | FileDropEvent | ExternalDropEvent | TouchEvent | MultiGestureEvent
)


class PlatformIntegration(ABC):
    """Window system, input queue, and desktop services."""

    name: str

    @abstractmethod
    def waitEvents(self, timeout: float | None) -> list[RawEvent]:
        """Wait in seconds for events and drain the queue. Zero polls, None blocks."""

    @abstractmethod
    def wakeUp(self) -> None:
        """Wake the event loop from any thread."""

    @abstractmethod
    def createWindow(
        self, kind: WindowKind, title: str, x: int | None, y: int | None,
        w: int, h: int, flags: WindowFlags,
    ) -> PlatformWindow:
        """Create a hidden window using logical geometry."""

    @abstractmethod
    def screens(self) -> list[ScreenInfo]:
        """Return the current display configuration."""

    @abstractmethod
    def clipboardText(self) -> str:
        """Read the clipboard's text."""

    @abstractmethod
    def setClipboardText(self, text: str) -> None:
        """Write text to the clipboard."""

    @abstractmethod
    def setCursor(self, shape: int) -> None:
        """Set the mouse pointer using a Qt cursor shape value."""

    @abstractmethod
    def startTextInput(self) -> None:
        """Enable text input and IME composition."""

    @abstractmethod
    def stopTextInput(self) -> None:
        """Disable text input and IME composition."""

    @abstractmethod
    def setTextInputRect(self, window_id: int, x: int, y: int, w: int, h: int) -> None:
        """Set the IME anchor rectangle in window-relative logical units."""

    @abstractmethod
    def mouseButtonsAndPosition(self) -> tuple[int, float, float]:
        """Return the button mask and global logical mouse position."""

    @abstractmethod
    def shutdown(self) -> None:
        """Release platform resources. Repeated calls are safe."""


class PlatformWindow(ABC):
    """Native top-level window with a raster backing store."""

    id: int

    @abstractmethod
    def setTitle(self, title: str) -> None:
        """Set the native caption."""

    def setIcon(self, width: int, height: int, rgba: bytes) -> None:
        """Set a straight RGBA8888 window icon on backends that support it."""

    @abstractmethod
    def setGeometry(self, x: int, y: int, w: int, h: int) -> None:
        """Set the client geometry in logical units."""

    @abstractmethod
    def geometry(self) -> _Rect:
        """Return the client geometry in logical units."""

    @abstractmethod
    def setVisible(self, visible: bool) -> None:
        """Show or hide the window."""

    @abstractmethod
    def isExposed(self) -> bool:
        """Return whether the window is shown and available for presentation."""

    @abstractmethod
    def raise_(self) -> None:
        """Raise the window in the stacking order."""

    @abstractmethod
    def activate(self) -> None:
        """Request keyboard focus."""

    @abstractmethod
    def setMinimumSize(self, w: int, h: int) -> None:
        """Set the smallest allowed logical client size."""

    @abstractmethod
    def setMaximumSize(self, w: int, h: int) -> None:
        """Set the largest allowed logical client size."""

    @abstractmethod
    def setOpacity(self, opacity: float) -> None:
        """Set the opacity, with zero transparent and one opaque."""

    @abstractmethod
    def setModalFor(self, parent: PlatformWindow | None) -> None:
        """Set or clear the parent window for native modality."""

    @abstractmethod
    def setWindowState(self, state: int) -> None:
        """Apply a Qt window state value."""

    @abstractmethod
    def devicePixelRatio(self) -> float:
        """Return physical pixels per logical unit."""

    @abstractmethod
    def backingStore(self) -> skia.Surface:
        """Return the physical-pixel BGRA8888 premultiplied raster surface."""

    @abstractmethod
    def flush(self, dirty: list[_Rect] | None) -> None:
        """Present the dirty physical-pixel rectangles, or the whole surface for None."""

    @abstractmethod
    def destroy(self) -> None:
        """Release the window and its rendering resources."""
