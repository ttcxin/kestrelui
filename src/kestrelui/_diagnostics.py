"""Collect environment information without opening a window."""

import ctypes
from importlib import metadata, util
import os
from pathlib import Path
import platform
import sys

from . import __version__


def _library_path(library):
    """Resolve SDL's loader name to a path when the OS exposes it."""
    if sys.platform == "win32":
        filename = ctypes.create_unicode_buffer(32768)
        get_filename = ctypes.windll.kernel32.GetModuleFileNameW
        get_filename.argtypes = (ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint)
        if get_filename(library._handle, filename, len(filename)):
            return filename.value
    else:
        class DlInfo(ctypes.Structure):
            _fields_ = [("filename", ctypes.c_char_p), ("base", ctypes.c_void_p),
                        ("symbol", ctypes.c_char_p), ("address", ctypes.c_void_p)]

        dladdr = getattr(ctypes.CDLL(None), "dladdr", None)
        if dladdr is not None:
            dladdr.argtypes = (ctypes.c_void_p, ctypes.POINTER(DlInfo))
            dladdr.restype = ctypes.c_int
            info = DlInfo()
            if dladdr(library.SDL_GetVersion, ctypes.byref(info)) and info.filename:
                return str(Path(os.fsdecode(info.filename)).resolve())
    return os.fsdecode(library._name)


def _sdl_info(backend):
    from .platform.sdl2._lib import load_sdl

    try:
        library, version = (
            (backend._sdl, backend._version)
            if backend is not None and backend.name == "sdl2" else load_sdl()
        )
    except (OSError, RuntimeError, AttributeError) as error:
        return f"unavailable ({error})", "unavailable"
    return _library_path(library), ".".join(map(str, version))


def _screen_dpr(backend, selected):
    if selected == "offscreen":
        return "offscreen"
    if backend is not None:
        screens = backend.screens()
    else:
        from .platform import createPlatform

        try:
            probe = createPlatform(selected)
        except (ImportError, OSError, RuntimeError, ValueError) as error:
            return f"unavailable ({error})"
        try:
            screens = probe.screens()
        finally:
            probe.shutdown()
    return f"{screens[0].dpr:g}" if screens else "unavailable (no screens)"


def _accessibility_status(app):
    if getattr(app, "_accessibility_bridge", None) is not None:
        return "active (AT-SPI2)"
    if os.environ.get("KESTRELUI_ACCESSIBILITY") == "0":
        return "disabled (KESTRELUI_ACCESSIBILITY=0)"
    if sys.platform != "linux":
        return "unavailable on this platform"
    if util.find_spec("jeepney") is None:
        return "unavailable (install kestrelui[a11y] for AT-SPI2)"
    if app is None:
        return "inactive (AT-SPI2 available, no GUI application)"
    return "inactive (AT-SPI2 did not connect)"


def _version(package):
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return "unavailable"


def _harfbuzz_version():
    try:
        from uharfbuzz import version_string
    except ImportError:
        return "unavailable"
    return f"{version_string()} (uharfbuzz {_version('uharfbuzz')})"


def report():
    """Build the diagnostics block used by the Python API and CLI."""
    gui = sys.modules.get("kestrelui.gui.guiapplication")
    instance = gui.QGuiApplication.instance() if gui is not None else None
    app = instance if gui is not None and isinstance(instance, gui.QGuiApplication) else None
    backend = app._platform if app is not None else None
    selected = backend.name if backend is not None else os.environ.get("KESTRELUI_PLATFORM", "sdl2")
    sdl_path, sdl_version = _sdl_info(backend)
    fields = {
        "KestrelUI": __version__,
        "Python": f"{platform.python_version()} ({platform.python_implementation()})",
        "Platform": platform.platform(),
        "SDL2 library path": sdl_path,
        "SDL2 version": sdl_version,
        "Skia": _version("skia-python"),
        "HarfBuzz": _harfbuzz_version(),
        "NumPy": _version("numpy"),
        "Platform backend": selected,
        "Primary screen DPR": _screen_dpr(backend, selected),
        "Accessibility bridge": _accessibility_status(app),
        "Licence audit": "NumPy-bundled libgfortran accepted (owner decision 2026-12-09, Option A)",
    }
    return "\n".join(f"{label}: {value}" for label, value in fields.items())
