"""Build integration and platform defaults for PyInstaller and its spec files."""

from pathlib import Path
import sys

from kestrelui.compat import BINDINGS

QT_BINDINGS = ("PyQt5", "PyQt6", "PySide2", "PySide6", "sip", "shiboken2", "shiboken6")
DEFAULT_ALIASES = ("PyQt5", "qtpy")


def get_hook_dirs():
    """Return the wheel's PyInstaller hook directory."""
    return [str(Path(__file__).resolve().parent)]


def parse_config(hooksconfig):
    """Validate hooksconfig and resolve SDL2 mode.

    Windows and macOS default to bundled SDL2. Other platforms default
    to system SDL2 to keep distro-specific dependencies on the host.
    """
    config = hooksconfig.get("kestrelui", {})
    if not isinstance(config, dict):
        raise ValueError("hooksconfig['kestrelui'] must be a dictionary")
    default_sdl2 = "bundle" if sys.platform in ("win32", "darwin") else "system"
    sdl2 = config.get("sdl2", default_sdl2)
    if sdl2 not in ("bundle", "system"):
        raise ValueError("KestrelUI sdl2 must be 'bundle' or 'system'")
    aliases = config.get("aliases")
    if "aliases" in config:
        if not isinstance(aliases, (tuple, list)) or any(
            name not in (*BINDINGS, "qtpy") for name in aliases
        ):
            raise ValueError("KestrelUI aliases must be a list of PyQt5, PyQt6, PySide2, PySide6, or qtpy names")
        aliases = tuple(dict.fromkeys(aliases))
    return sdl2, aliases


def alias_hook(directory, aliases):
    """Write a runtime hook with build-time alias choices and return its path."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    names = tuple(name for name in aliases if name != "qtpy")
    filename = "kestrelui_alias_" + "_".join(sorted(aliases)) + ".py"
    path = directory.resolve() / filename
    path.write_text(
        "from kestrelui.compat import install as _install\n"
        f"_install(names={names!r}, qtpy={'qtpy' in aliases})\n"
        "del _install\n",
        encoding="utf-8",
    )
    return str(path)


def analysis_options(hooksconfig, *, hook_dir, hiddenimports=(), excludes=(), runtime_hooks=()):
    """Return Analysis keyword arguments with alias mode configured before import scanning.

    Pass these options to Analysis with **analysis_options(...). The hook directory
    is a writable build directory. Keep it for the duration of the build.
    """
    _, aliases = parse_config(hooksconfig)
    if aliases is not None:
        hiddenimports = [*hiddenimports, "kestrelui"]
        runtime_hooks = [alias_hook(hook_dir, aliases), *runtime_hooks]
        aliases_excludes = ("qtpy",) if "qtpy" in aliases else ()
        excludes = dict.fromkeys((*excludes, *QT_BINDINGS, *aliases_excludes))
    return {
        "hooksconfig": hooksconfig,
        "hiddenimports": list(hiddenimports),
        "excludes": list(excludes),
        "runtime_hooks": list(runtime_hooks),
    }
