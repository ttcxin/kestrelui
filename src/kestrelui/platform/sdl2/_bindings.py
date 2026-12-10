"""The SDL2 constants, C layouts, and function signatures used by KestrelUI."""

import ctypes as C
import sys


_Uint8 = C.c_uint8
_Uint16 = C.c_uint16
_Uint32 = C.c_uint32
_Sint32 = C.c_int32
_Pointer = C.c_void_p
_String = C.c_char_p
_Int = C.c_int
_IntPtr = C.POINTER(_Int)

SDL_INIT_VIDEO = 0x20

SDL_QUIT = 0x100
SDL_DISPLAYEVENT = 0x150
SDL_WINDOWEVENT = 0x200
SDL_KEYDOWN = 0x300
SDL_KEYUP = 0x301
SDL_TEXTEDITING = 0x302
SDL_TEXTINPUT = 0x303
SDL_TEXTEDITING_EXT = 0x305
SDL_MOUSEMOTION = 0x400
SDL_MOUSEBUTTONDOWN = 0x401
SDL_MOUSEBUTTONUP = 0x402
SDL_MOUSEWHEEL = 0x403
SDL_FINGERDOWN = 0x700
SDL_FINGERUP = 0x701
SDL_FINGERMOTION = 0x702
SDL_MULTIGESTURE = 0x802
SDL_TOUCH_MOUSEID = 0xFFFFFFFF
SDL_MOUSE_TOUCHID = -1
SDL_CLIPBOARDUPDATE = 0x900
SDL_DROPFILE = 0x1000
SDL_DROPTEXT = 0x1001
SDL_RENDER_DEVICE_RESET = 0x2001

SDL_WINDOWEVENT_SHOWN = 1
SDL_WINDOWEVENT_HIDDEN = 2
SDL_WINDOWEVENT_EXPOSED = 3
SDL_WINDOWEVENT_MOVED = 4
SDL_WINDOWEVENT_RESIZED = 5
SDL_WINDOWEVENT_SIZE_CHANGED = 6
SDL_WINDOWEVENT_MINIMIZED = 7
SDL_WINDOWEVENT_MAXIMIZED = 8
SDL_WINDOWEVENT_RESTORED = 9
SDL_WINDOWEVENT_ENTER = 10
SDL_WINDOWEVENT_LEAVE = 11
SDL_WINDOWEVENT_FOCUS_GAINED = 12
SDL_WINDOWEVENT_FOCUS_LOST = 13
SDL_WINDOWEVENT_CLOSE = 14
SDL_WINDOWEVENT_DISPLAY_CHANGED = 18

SDL_WINDOWPOS_CENTERED = 0x2FFF0000
SDL_WINDOW_FULLSCREEN = 0x00000001
SDL_WINDOW_SHOWN = 0x00000004
SDL_WINDOW_HIDDEN = 0x00000008
SDL_WINDOW_BORDERLESS = 0x00000010
SDL_WINDOW_RESIZABLE = 0x00000020
SDL_WINDOW_MINIMIZED = 0x00000040
SDL_WINDOW_MAXIMIZED = 0x00000080
SDL_WINDOW_FULLSCREEN_DESKTOP = SDL_WINDOW_FULLSCREEN | 0x00001000
SDL_WINDOW_ALLOW_HIGHDPI = 0x00002000
SDL_WINDOW_ALWAYS_ON_TOP = 0x00008000
SDL_WINDOW_SKIP_TASKBAR = 0x00010000
SDL_WINDOW_TOOLTIP = 0x00040000
SDL_WINDOW_POPUP_MENU = 0x00080000

SDL_RENDERER_SOFTWARE = 1
SDL_RENDERER_ACCELERATED = 2
SDL_TEXTUREACCESS_STREAMING = 1
SDL_PIXELFORMAT_ARGB8888 = 0x16362004
SDL_PIXELFORMAT_BGRA8888 = 0x16862004
SDL_PIXELFORMAT_BGRA32 = (
    SDL_PIXELFORMAT_ARGB8888 if sys.byteorder == "little" else SDL_PIXELFORMAT_BGRA8888
)

SDL_BUTTON_LEFT = 1
SDL_BUTTON_MIDDLE = 2
SDL_BUTTON_RIGHT = 3
SDL_BUTTON_X1 = 4
SDL_BUTTON_X2 = 5
SDL_MOUSEWHEEL_FLIPPED = 1

SDL_SYSTEM_CURSOR_ARROW = 0
SDL_SYSTEM_CURSOR_IBEAM = 1
SDL_SYSTEM_CURSOR_WAIT = 2
SDL_SYSTEM_CURSOR_CROSSHAIR = 3
SDL_SYSTEM_CURSOR_WAITARROW = 4
SDL_SYSTEM_CURSOR_SIZENWSE = 5
SDL_SYSTEM_CURSOR_SIZENESW = 6
SDL_SYSTEM_CURSOR_SIZEWE = 7
SDL_SYSTEM_CURSOR_SIZENS = 8
SDL_SYSTEM_CURSOR_SIZEALL = 9
SDL_SYSTEM_CURSOR_NO = 10
SDL_SYSTEM_CURSOR_HAND = 11

SDL_DISABLE = 0
SDL_ENABLE = 1
SDL_GETEVENT = 2
SDL_HINT_OVERRIDE = 2
SDLK_SCANCODE_MASK = 1 << 30
KMOD_SHIFT = 0x0003
KMOD_CTRL = 0x00C0
KMOD_ALT = 0x0300
KMOD_GUI = 0x0C00
KMOD_MODE = 0x4000

SDL_HINT_WINDOWS_DPI_AWARENESS = b"SDL_WINDOWS_DPI_AWARENESS"
SDL_HINT_WINDOWS_DPI_SCALING = b"SDL_WINDOWS_DPI_SCALING"
SDL_HINT_MOUSE_FOCUS_CLICKTHROUGH = b"SDL_MOUSE_FOCUS_CLICKTHROUGH"
SDL_HINT_IME_SUPPORT_EXTENDED_TEXT = b"SDL_IME_SUPPORT_EXTENDED_TEXT"
SDL_HINT_IME_SHOW_UI = b"SDL_IME_SHOW_UI"
SDL_HINT_RENDER_VSYNC = b"SDL_RENDER_VSYNC"


class SDL_version(C.Structure):
    """Library version returned by SDL_GetVersion."""

    _fields_ = [("major", _Uint8), ("minor", _Uint8), ("patch", _Uint8)]


class SDL_Rect(C.Structure):
    """Integer SDL rectangle."""

    _fields_ = [("x", _Int), ("y", _Int), ("w", _Int), ("h", _Int)]


class SDL_DisplayMode(C.Structure):
    """Display mode returned by SDL_GetCurrentDisplayMode."""

    _fields_ = [
        ("format", _Uint32), ("w", _Int), ("h", _Int),
        ("refresh_rate", _Int), ("driverdata", _Pointer),
    ]


class SDL_Keysym(C.Structure):
    """Physical scancode, logical keycode, and keyboard modifiers."""

    _fields_ = [
        ("scancode", _Int), ("sym", _Sint32), ("mod", _Uint16), ("unused", _Uint32),
    ]


_COMMON = [("type", _Uint32), ("timestamp", _Uint32)]
_WINDOW = [*_COMMON, ("windowID", _Uint32)]
_EVENT_ID = [("event", _Uint8), ("padding1", _Uint8), ("padding2", _Uint8), ("padding3", _Uint8)]
_MOUSE = [*_WINDOW, ("which", _Uint32)]


class SDL_CommonEvent(C.Structure):
    """Event type and SDL timestamp shared by all event structures."""

    _fields_ = _COMMON


class SDL_QuitEvent(C.Structure):
    """SDL application quit notification."""

    _fields_ = _COMMON


class SDL_DisplayEvent(C.Structure):
    """Display configuration notification."""

    _fields_ = [*_COMMON, ("display", _Uint32), *_EVENT_ID, ("data1", _Sint32)]


class SDL_WindowEvent(C.Structure):
    """Window lifecycle notification with two integer data fields."""

    _fields_ = [*_WINDOW, *_EVENT_ID, ("data1", _Sint32), ("data2", _Sint32)]


class SDL_KeyboardEvent(C.Structure):
    """Native key press or release."""

    _fields_ = [
        *_WINDOW, ("state", _Uint8), ("repeat", _Uint8),
        ("padding2", _Uint8), ("padding3", _Uint8), ("keysym", SDL_Keysym),
    ]


class SDL_TextInputEvent(C.Structure):
    """Committed UTF-8 text with an inline buffer."""

    _fields_ = [*_WINDOW, ("text", C.c_char * 32)]


class SDL_TextEditingEvent(C.Structure):
    """IME composition text with an inline UTF-8 buffer."""

    _fields_ = [*_WINDOW, ("text", C.c_char * 32), ("start", _Sint32), ("length", _Sint32)]


class SDL_TextEditingExtEvent(C.Structure):
    """IME composition text with an SDL-allocated UTF-8 buffer."""

    _fields_ = [*_WINDOW, ("text", _Pointer), ("start", _Sint32), ("length", _Sint32)]


class SDL_MouseMotionEvent(C.Structure):
    """Mouse position, relative motion, and SDL button mask."""

    _fields_ = [
        *_MOUSE, ("state", _Uint32), ("x", _Sint32), ("y", _Sint32),
        ("xrel", _Sint32), ("yrel", _Sint32),
    ]


class SDL_MouseButtonEvent(C.Structure):
    """Mouse button transition, click count, and location."""

    _fields_ = [
        *_MOUSE, ("button", _Uint8), ("state", _Uint8), ("clicks", _Uint8),
        ("padding1", _Uint8), ("x", _Sint32), ("y", _Sint32),
    ]


class SDL_MouseWheelEvent(C.Structure):
    """Integer and fractional wheel deltas, plus mouse position as of SDL 2.26."""

    _fields_ = [
        *_MOUSE, ("x", _Sint32), ("y", _Sint32), ("direction", _Uint32),
        ("preciseX", C.c_float), ("preciseY", C.c_float), ("mouseX", _Sint32), ("mouseY", _Sint32),
    ]



class SDL_TouchFingerEvent(C.Structure):
    """A finger ID and normalized contact coordinates."""

    _fields_ = [*_COMMON, ("touchId", C.c_int64), ("fingerId", C.c_int64),
                *((name, C.c_float) for name in ("x", "y", "dx", "dy", "pressure")),
                ("windowID", _Uint32)]


class SDL_MultiGestureEvent(C.Structure):
    """An angular and radial delta, with a normalized gesture center."""

    _fields_ = [*_COMMON, ("touchId", C.c_int64),
                *((name, C.c_float) for name in ("dTheta", "dDist", "x", "y")),
                ("numFingers", _Uint16), ("padding", _Uint16)]


SDL_DROPFILE = 0x1000
SDL_DROPTEXT = 0x1001
SDL_DROPBEGIN = 0x1002
SDL_DROPCOMPLETE = 0x1003


class SDL_DropEvent(C.Structure):
    """SDL2 drop phase, allocated payload, and window identifier."""

    _fields_ = [*_COMMON, ("file", _Pointer), ("windowID", _Uint32)]


class SDL_UserEvent(C.Structure):
    """Application event, including the registered wake notification."""

    _fields_ = [*_WINDOW, ("code", _Sint32), ("data1", _Pointer), ("data2", _Pointer)]


class SDL_Event(C.Union):
    """SDL2 event storage with its native size and pointer alignment."""

    _fields_ = [
        ("type", _Uint32), ("common", SDL_CommonEvent), ("quit", SDL_QuitEvent),
        ("display", SDL_DisplayEvent), ("window", SDL_WindowEvent), ("key", SDL_KeyboardEvent),
        ("text", SDL_TextInputEvent), ("edit", SDL_TextEditingEvent),
        ("editExt", SDL_TextEditingExtEvent), ("motion", SDL_MouseMotionEvent),
        ("button", SDL_MouseButtonEvent), ("wheel", SDL_MouseWheelEvent),
        ("tfinger", SDL_TouchFingerEvent), ("mgesture", SDL_MultiGestureEvent),
        ("drop", SDL_DropEvent), ("user", SDL_UserEvent), ("padding", _Uint8 * 56),
    ]


_EventPtr = C.POINTER(SDL_Event)
_RectPtr = C.POINTER(SDL_Rect)
_Window = _Pointer
_Renderer = _Pointer
_Texture = _Pointer
_Cursor = _Pointer

_SIGNATURES = {
    "SDL_Init": (_Int, _Uint32),
    "SDL_Quit": (None,),
    "SDL_GetError": (_String,),
    "SDL_ClearError": (None,),
    "SDL_SetHintWithPriority": (_Int, _String, _String, _Int),
    "SDL_EventState": (_Uint8, _Uint32, _Int),
    "SDL_RegisterEvents": (_Uint32, _Int),
    "SDL_PushEvent": (_Int, _EventPtr),
    "SDL_PeepEvents": (_Int, _EventPtr, _Int, _Int, _Uint32, _Uint32),
    "SDL_PollEvent": (_Int, _EventPtr),
    "SDL_WaitEventTimeout": (_Int, _EventPtr, _Int),
    "SDL_GetNumVideoDisplays": (_Int,),
    "SDL_GetDisplayBounds": (_Int, _Int, _RectPtr),
    "SDL_GetDisplayUsableBounds": (_Int, _Int, _RectPtr),
    "SDL_GetCurrentDisplayMode": (_Int, _Int, C.POINTER(SDL_DisplayMode)),
    "SDL_GetDisplayName": (_String, _Int),
    "SDL_CreateWindow": (_Window, _String, _Int, _Int, _Int, _Int, _Uint32),
    "SDL_DestroyWindow": (None, _Window),
    "SDL_GetWindowID": (_Uint32, _Window),
    "SDL_GetWindowFlags": (_Uint32, _Window),
    "SDL_GetWindowDisplayIndex": (_Int, _Window),
    "SDL_SetWindowTitle": (None, _Window, _String),
    "SDL_CreateRGBSurfaceFrom": (_Pointer, _Pointer, _Int, _Int, _Int, _Int,
                                 _Uint32, _Uint32, _Uint32, _Uint32),
    "SDL_SetWindowIcon": (None, _Window, _Pointer),
    "SDL_FreeSurface": (None, _Pointer),
    "SDL_SetWindowPosition": (None, _Window, _Int, _Int),
    "SDL_GetWindowPosition": (None, _Window, _IntPtr, _IntPtr),
    "SDL_SetWindowSize": (None, _Window, _Int, _Int),
    "SDL_GetWindowSize": (None, _Window, _IntPtr, _IntPtr),
    "SDL_ShowWindow": (None, _Window),
    "SDL_HideWindow": (None, _Window),
    "SDL_RaiseWindow": (None, _Window),
    "SDL_SetWindowMinimumSize": (None, _Window, _Int, _Int),
    "SDL_SetWindowMaximumSize": (None, _Window, _Int, _Int),
    "SDL_SetWindowOpacity": (_Int, _Window, C.c_float),
    "SDL_SetWindowModalFor": (_Int, _Window, _Window),
    "SDL_SetWindowFullscreen": (_Int, _Window, _Uint32),
    "SDL_MinimizeWindow": (None, _Window),
    "SDL_MaximizeWindow": (None, _Window),
    "SDL_RestoreWindow": (None, _Window),
    "SDL_CreateRenderer": (_Renderer, _Window, _Int, _Uint32),
    "SDL_DestroyRenderer": (None, _Renderer),
    "SDL_GetRendererOutputSize": (_Int, _Renderer, _IntPtr, _IntPtr),
    "SDL_CreateTexture": (_Texture, _Renderer, _Uint32, _Int, _Int, _Int),
    "SDL_DestroyTexture": (None, _Texture),
    "SDL_UpdateTexture": (_Int, _Texture, _RectPtr, _Pointer, _Int),
    "SDL_RenderCopy": (_Int, _Renderer, _Texture, _RectPtr, _RectPtr),
    "SDL_RenderPresent": (None, _Renderer),
    "SDL_GetModState": (_Int,),
    "SDL_GetMouseState": (_Uint32, _IntPtr, _IntPtr),
    "SDL_WarpMouseGlobal": (_Int, _Int, _Int),
    "SDL_GetGlobalMouseState": (_Uint32, _IntPtr, _IntPtr),
    "SDL_CaptureMouse": (_Int, _Int),
    "SDL_StartTextInput": (None,),
    "SDL_StopTextInput": (None,),
    "SDL_GetKeyboardFocus": (_Window,),
    "SDL_SetTextInputRect": (None, _RectPtr),
    "SDL_GetClipboardText": (_Pointer,),
    "SDL_SetClipboardText": (_Int, _String),
    "SDL_free": (None, _Pointer),
    "SDL_CreateSystemCursor": (_Cursor, _Int),
    "SDL_GetDefaultCursor": (_Cursor,),
    "SDL_SetCursor": (None, _Cursor),
    "SDL_ShowCursor": (_Int, _Int),
    "SDL_FreeCursor": (None, _Cursor),
}


def bind(library: C.CDLL) -> C.CDLL:
    """Declare the argument and result types of each SDL symbol used by KestrelUI."""
    for name, (restype, *argtypes) in _SIGNATURES.items():
        function = getattr(library, name)
        function.argtypes = argtypes
        function.restype = restype
    for name, restype, argtypes in (
        ("SDL_GetTouchDeviceType", _Int, [C.c_int64]),
        ("SDL_GetPrimarySelectionText", _Pointer, []),
        ("SDL_SetPrimarySelectionText", _Int, [_String]),
    ):
        function = getattr(library, name, None)
        if function is not None:
            function.argtypes = argtypes
            function.restype = restype
    return library
