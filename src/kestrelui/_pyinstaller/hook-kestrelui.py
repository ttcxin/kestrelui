"""Collect KestrelUI's lazy imports, resources and optional SDL2 binary.

Use system SDL2 by default on Linux and other POSIX platforms outside macOS.
Windows and macOS bundle SDL2 by default. Bundled SDL2 dependencies are
checked against the bundle guard's licence policy.
"""

from pathlib import Path
import warnings

from PyInstaller.depend.bindepend import binary_dependency_analysis
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

from kestrelui._pyinstaller import QT_BINDINGS, parse_config
from kestrelui._diagnostics import _library_path
from kestrelui.bundlecheck import _inspect_native_library
from kestrelui.platform.sdl2._lib import _bundled_path, load_sdl


def _runtime_module(name):
    return name != "kestrelui.freeze" and not name.startswith("kestrelui._pyinstaller")


def _warn_about_sdl_dependencies(binary):
    """Check the SDL2 dependency closure selected by PyInstaller."""
    violations = set()
    for target, _, kind in binary_dependency_analysis([binary]):
        if kind == "BINARY" and target != binary[0]:
            _, violation = _inspect_native_library(target.replace("\\", "/"))
            if violation:
                violations.add(violation)
    if violations:
        details = "\n".join(sorted(violations))
        warnings.warn(
            "Bundled SDL2 has dependencies disallowed by the KestrelUI licence policy. "
            "Use system SDL2 or point KESTRELUI_SDL2_LIBRARY at a reduced-dependency build. "
            f"See docs/PACKAGING.md.\n{details}",
            stacklevel=2,
        )


def hook(hook_api):
    """Collect KestrelUI for Analysis and warn about disallowed SDL2 dependencies."""
    analysis = hook_api.analysis
    sdl2, aliases = parse_config(analysis.hooksconfig)
    if aliases is not None and not set(QT_BINDINGS).issubset(analysis.excludes):
        raise ValueError("Use kestrelui._pyinstaller.analysis_options() to enable spec-file aliases")

    hook_api.add_imports(*collect_submodules("kestrelui", filter=_runtime_module))
    hook_api.add_datas(collect_data_files("kestrelui", excludes=[
        "_pyinstaller/**", "platform/sdl2/lib/**", "platform/sdl2/LICENSE-SDL2.txt",
    ]))
    for distribution in ("skia-python", "uharfbuzz", "numpy"):
        hook_api.add_datas(copy_metadata(distribution))
    if sdl2 == "system":
        return

    try:
        library, _ = load_sdl()
        source = Path(_library_path(library)).resolve(strict=True)
    except (OSError, RuntimeError) as error:
        warnings.warn(f"SDL2 was not bundled ({error}). The in-process offscreen backend "
                      "remains available.", stacklevel=1)
        return

    # A PyInstaller (source, directory) tuple would preserve an override's
    # basename. The hook API also accepts an explicit destination.
    target = "kestrelui/platform/sdl2/lib/" + _bundled_path().name
    binary = (target, str(source), "BINARY")
    _warn_about_sdl_dependencies(binary)
    hook_api.add_binaries([binary])
    hook_api.add_datas([(str(_bundled_path().parent.parent / "LICENSE-SDL2.txt"),
                        "kestrelui/platform/sdl2/lib")])
