"""Native offscreen OpenGL drawables. No GUI or painting dependencies."""

import ctypes as C
import os
import sys
from dataclasses import dataclass
from functools import lru_cache
from threading import RLock

from .sdl2._bindings import SDL_INIT_VIDEO
from .sdl2._lib import load_sdl

P = C.c_void_p
I = C.c_int
U = C.c_uint
B = C.c_char_p
_lock = RLock()


@dataclass
class ContextSpec:
    """Platform-neutral context and pixel format request."""

    version: tuple
    profile: int
    options: int
    es: bool
    channels: tuple
    depth: int
    stencil: int
    samples: int
    swap: int


def _bind(library, signatures):
    for name, (result, *args) in signatures.items():
        function = getattr(library, name)
        function.restype, function.argtypes = result, args
    return library


@lru_cache(maxsize=1)
def _sdl():
    return _bind(load_sdl()[0], {
        "SDL_InitSubSystem": (I, U), "SDL_QuitSubSystem": (None, U),
        "SDL_WasInit": (U, U), "SDL_GL_SetAttribute": (I, I, I),
        "SDL_GL_GetAttribute": (I, I, P),
        "SDL_GL_ResetAttributes": (None,), "SDL_GL_CreateContext": (P, P),
        "SDL_GL_DeleteContext": (None, P), "SDL_GL_MakeCurrent": (I, P, P),
        "SDL_GL_GetCurrentWindow": (P,), "SDL_GL_GetCurrentContext": (P,),
        "SDL_GL_GetProcAddress": (P, B), "SDL_GL_SwapWindow": (None, P),
    })


class SDLContext:
    """An SDL GL context with a hidden window independent of the raster window."""

    window = handle = None

    def __init__(self, spec, share):
        self.lib = lib = _sdl()
        self._video = False
        if lib.SDL_InitSubSystem(SDL_INIT_VIDEO) < 0:
            raise self._error()
        self._video = True
        previous = lib.SDL_GL_GetCurrentWindow(), lib.SDL_GL_GetCurrentContext()
        try:
            if share and not share.make_current():
                raise self._error()
            lib.SDL_GL_ResetAttributes()
            flags = ((1 if spec.options & 2 else 0) |
                     (2 if spec.profile == 1 and not spec.options & 4 else 0) |
                     (4 if spec.options & 8 else 0))
            attributes = {
                5: int(spec.swap != 1), 6: spec.depth, 7: spec.stencil,
                12: int(bool(spec.options & 1)), 13: int(spec.samples > 0),
                14: spec.samples, 17: spec.version[0], 18: spec.version[1],
                20: flags, 21: 4 if spec.es else spec.profile, 22: int(bool(share)),
            }
            attributes.update(enumerate(spec.channels))
            for key, value in attributes.items():
                if value >= 0:
                    lib.SDL_GL_SetAttribute(key, value)
            self.window = lib.SDL_CreateWindow(b"KestrelUI OpenGL", 0, 0, 1, 1, 0x0A)
            if self.window:
                self.handle = lib.SDL_GL_CreateContext(self.window)
            if not self.handle:
                raise self._error()
        except BaseException:
            self.close()
            raise
        finally:
            if lib.SDL_WasInit(SDL_INIT_VIDEO):
                lib.SDL_GL_ResetAttributes()
                lib.SDL_GL_MakeCurrent(*previous)

    def _error(self):
        return RuntimeError(self.lib.SDL_GetError().decode(errors="replace") or "SDL GL failed")

    def is_current(self):
        return self.handle is not None and self.lib.SDL_GL_GetCurrentContext() == self.handle

    def make_current(self):
        return bool(self.handle and self.lib.SDL_GL_MakeCurrent(self.window, self.handle) == 0)

    def done_current(self):
        if self.is_current():
            self.lib.SDL_GL_MakeCurrent(self.window, None)

    def address(self, name):
        return self.lib.SDL_GL_GetProcAddress(name)

    def drawable_format(self):
        ids = {"red": 0, "green": 1, "blue": 2, "alpha": 3, "depth": 6,
               "stencil": 7, "samples": 14, "stereo": 12, "double_buffer": 5}
        values = {}
        for name, id in ids.items():
            value = I()
            if self.lib.SDL_GL_GetAttribute(id, C.byref(value)) == 0:
                values[name] = value.value
        return values

    def swap(self):
        self.lib.SDL_GL_SwapWindow(self.window)

    def close(self):
        with _lock:
            lib = self.lib
            if lib.SDL_WasInit(SDL_INIT_VIDEO):
                self.done_current()
                if self.handle:
                    lib.SDL_GL_DeleteContext(self.handle)
                if self.window:
                    lib.SDL_DestroyWindow(self.window)
                if self._video:
                    lib.SDL_QuitSubSystem(SDL_INIT_VIDEO)
            self.handle = self.window = None
            self._video = False


@lru_cache(maxsize=1)
def _egl():
    return _bind(C.CDLL("libEGL.so.1"), {
        "eglGetProcAddress": (P, B), "eglGetError": (I,), "eglInitialize": (U, P, P, P),
        "eglTerminate": (U, P), "eglBindAPI": (U, U), "eglQueryAPI": (U,),
        "eglChooseConfig": (U, P, P, P, I, P), "eglCreatePbufferSurface": (P, P, P, P),
        "eglGetConfigAttrib": (U, P, P, I, P),
        "eglDestroySurface": (U, P, P), "eglCreateContext": (P, P, P, P, P),
        "eglDestroyContext": (U, P, P), "eglMakeCurrent": (U, P, P, P, P),
        "eglGetCurrentContext": (P,), "eglSwapBuffers": (U, P, P),
    })


def _attributes(values):
    return (I * (2 * len(values) + 1))(
        *(item for pair in values.items() for item in pair), 0x3038)


class EGLContext:
    """A surfaceless EGL display with a one-pixel pbuffer drawable."""

    _display = None
    _users = 0
    display = surface = handle = None

    def __init__(self, spec, share):
        self.lib = lib = _egl()
        self.api = 0x30A0 if spec.es else 0x30A2
        cls = type(self)
        if cls._display is None:
            address = lib.eglGetProcAddress(b"eglGetPlatformDisplayEXT")
            if not address:
                raise RuntimeError("EGL lacks platform display support")
            get_display = C.CFUNCTYPE(P, U, P, P)(address)
            display = get_display(0x31DD, None, None)  # EGL_PLATFORM_SURFACELESS_MESA
            if not display or not lib.eglInitialize(display, None, None):
                raise self._error("initialize surfaceless display")
            cls._display = display
        self.display = cls._display
        cls._users += 1
        previous_api = lib.eglQueryAPI()
        try:
            if not lib.eglBindAPI(self.api):
                raise self._error("select client API")
            renderable = (0x40 if spec.version[0] >= 3 else 4) if spec.es else 8
            preferences = dict(zip((0x3024, 0x3023, 0x3022, 0x3021), spec.channels))
            config, count = P(), I()
            for relaxed in (False, True):
                values = {0x3033: 1, 0x3040: renderable}
                if not relaxed:
                    values.update(preferences)
                    values.update({0x3025: spec.depth, 0x3026: spec.stencil, 0x3031: spec.samples})
                attrs = _attributes({key: value for key, value in values.items() if value >= 0})
                if lib.eglChooseConfig(self.display, attrs, C.byref(config), 1, C.byref(count)) and count.value:
                    break
            else:
                raise self._error("choose pbuffer config")
            self._config = config
            self.surface = lib.eglCreatePbufferSurface(self.display, config, _attributes({0x3057: 1, 0x3056: 1}))
            if not self.surface:
                raise self._error("create pbuffer")
            attributes = {0x3098: spec.version[0], 0x30FB: spec.version[1]}
            if not spec.es and spec.version >= (3, 2) and spec.profile:
                attributes[0x30FD] = spec.profile
            if spec.options & 2:
                attributes[0x30FC] = 1  # EGL_CONTEXT_FLAGS_KHR, DEBUG_BIT
            if spec.options & 8:
                attributes[0x31BD] = 0x31BF
            self.handle = lib.eglCreateContext(self.display, config, share.handle if share else None,
                                               _attributes(attributes))
            if not self.handle:
                raise self._error("create context")
        except BaseException:
            self.close()
            raise
        finally:
            lib.eglBindAPI(previous_api)

    def _error(self, operation):
        return RuntimeError(f"EGL could not {operation} (0x{self.lib.eglGetError():04x})")

    def is_current(self):
        return self.handle is not None and self.lib.eglGetCurrentContext() == self.handle

    def make_current(self):
        return bool(self.handle and self.lib.eglBindAPI(self.api) and
                    self.lib.eglMakeCurrent(self.display, self.surface, self.surface, self.handle))

    def done_current(self):
        if self.is_current():
            self.lib.eglMakeCurrent(self.display, None, None, None)

    def address(self, name):
        return self.lib.eglGetProcAddress(name)

    def drawable_format(self):
        ids = {"red": 0x3024, "green": 0x3023, "blue": 0x3022, "alpha": 0x3021,
               "depth": 0x3025, "stencil": 0x3026, "samples": 0x3031}
        values = {"double_buffer": 0, "stereo": 0}
        for name, id in ids.items():
            value = I()
            if self.lib.eglGetConfigAttrib(self.display, self._config, id, C.byref(value)):
                values[name] = value.value
        return values

    def swap(self):
        self.lib.eglSwapBuffers(self.display, self.surface)

    def close(self):
        with _lock:
            if self.display is None:
                return
            self.done_current()
            if self.handle:
                self.lib.eglDestroyContext(self.display, self.handle)
            if self.surface:
                self.lib.eglDestroySurface(self.display, self.surface)
            cls = type(self)
            cls._users -= 1
            if not cls._users:
                self.lib.eglTerminate(self.display)
                cls._display = None
            self.display = self.handle = self.surface = None


def create_context(spec, share=None):
    """Create an offscreen context or raise with the attempted providers' errors."""
    provider = os.environ.get("KESTRELUI_OPENGL", "auto").lower()
    if provider in ("0", "off", "none", "disabled"):
        raise RuntimeError("disabled by KESTRELUI_OPENGL")
    linux = sys.platform.startswith("linux")
    headless = (os.environ.get("SDL_VIDEODRIVER") in ("offscreen", "dummy") or
                not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")))
    providers = [SDLContext]
    if linux:
        providers = [EGLContext, SDLContext] if headless else [SDLContext, EGLContext]
    if provider != "auto":
        providers = [cls for cls in providers if cls.__name__ == provider.upper() + "Context"]
    if share:
        providers = [cls for cls in providers if cls is type(share)]
    errors = []
    with _lock:
        for cls in providers:
            try:
                return cls(spec, share)
            except (RuntimeError, OSError, AttributeError) as error:
                errors.append(f"{cls.__name__}: {error}")
    raise RuntimeError("; ".join(errors) or f"No OpenGL provider for {provider!r}")
