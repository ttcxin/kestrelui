"""Locate and validate the SDL2 shared library without initializing video."""

from __future__ import annotations

import ctypes as C
import os
import sys
from ctypes.util import find_library
from pathlib import Path

from ._bindings import SDL_version, bind


MIN_VERSION = (2, 24, 0)


def _mac_libraries():
    yield find_library("SDL2")
    yield "libSDL2-2.0.0.dylib"
    yield "libSDL2.dylib"
    for prefix in ("/opt/homebrew", "/usr/local"):
        for formula in ("sdl2-compat", "sdl2"):
            yield f"{prefix}/opt/{formula}/lib/libSDL2.dylib"
        yield f"{prefix}/lib/libSDL2.dylib"
    executable = Path(sys.executable)
    if executable.parent.name == "MacOS" and executable.parent.parent.name == "Contents":
        yield str(executable.parent.parent / "Frameworks" / "SDL2.framework" / "SDL2")
    for folder in (Path.home() / "Library/Frameworks", Path("/Library/Frameworks")):
        yield str(folder / "SDL2.framework" / "SDL2")


def _library_names():
    if sys.platform == "win32":
        return "SDL2.dll", "SDL2"
    if sys.platform == "darwin":
        return "libSDL2-2.0.0.dylib", "SDL2"
    return "libSDL2-2.0.so.0", "SDL2-2.0"


def _bundled_path():
    return Path(__file__).with_name("lib") / _library_names()[0]


def load_sdl() -> tuple[C.CDLL, tuple[int, int, int]]:
    """Load SDL and return its bound library and version tuple."""
    default, lookup = _library_names()
    bundled = _bundled_path()
    errors = []
    tried = set()

    def _try_library(path: str | None) -> C.CDLL | None:
        if not path or path in tried:
            return None
        tried.add(path)
        try:
            return C.CDLL(path)
        except OSError as error:
            errors.append(f"{path}: {error}")
            return None

    bundled_name = str(bundled) if bundled.is_file() else None
    override = os.environ.get("KESTRELUI_SDL2_LIBRARY")
    # Freeze into the unique package-relative location ahead of host paths.
    frozen = getattr(sys, "frozen", False) or "__compiled__" in globals()
    first, second = (bundled_name, override) if frozen else (override, bundled_name)
    library = _try_library(first) or _try_library(second)
    if library is None:
        candidates = _mac_libraries() if sys.platform == "darwin" else (find_library(lookup), default)
        for candidate in candidates:
            if (library := _try_library(candidate)) is not None:
                break
    if library is None:
        raise RuntimeError(
            "Could not load SDL2. Install SDL 2.24 or newer or set KESTRELUI_SDL2_LIBRARY "
            f"to its shared library path. Tried {'; '.join(errors)}"
        )
    try:
        get_version = library.SDL_GetVersion
    except AttributeError as error:
        raise RuntimeError(f"{library._name!r} is not an SDL2 shared library") from error
    get_version.argtypes = [C.POINTER(SDL_version)]
    get_version.restype = None
    version = SDL_version()
    get_version(C.byref(version))
    actual = (version.major, version.minor, version.patch)
    if version.major != 2 or actual < MIN_VERSION:
        numbers = ".".join(map(str, actual))
        raise RuntimeError(f"KestrelUI requires SDL 2.24 or newer in the 2.x series, found {numbers}")
    return bind(library), actual
