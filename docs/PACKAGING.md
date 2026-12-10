# Freezing a KestrelUI application

Port your project's Python imports first, then freeze the ported script. Use
alias mode for an unchanged entry point or for dependencies that still import
`PyQt5`, `PySide2`, or `qtpy`. Both paths include KestrelUI's lazy imports and
package data.

## PyInstaller with ported imports

In a build environment containing the KestrelUI wheel and your app's
dependencies, install PyInstaller and run the porter before building.

```sh
python -m pip install kestrelui pyinstaller
python -m kestrelui.port --write app.py
python -m PyInstaller --onedir app.py
python -m kestrelui.bundlecheck dist/app
```

The wheel registers its hooks through PyInstaller's `pyinstaller40` entry
point. Use `--onefile` for one executable, then check `dist/app` on Linux or
`dist/app.exe` on Windows. Add your application's assets through the usual
PyInstaller options such as `--add-data`.

## PyInstaller with aliases

```sh
python -m kestrelui.freeze app.py --onedir
python -m kestrelui.freeze app.py --onefile --name my-app --distpath release
```

`freeze` installs the same aliases as `kestrelui.run` (`PyQt5`, its `sip`
alias, and `qtpy`) before application imports, including imports from a
user-supplied runtime hook. Select a different set with a comma-separated
argument such as `--aliases PySide2,qtpy`. The wrapper forwards PyInstaller
options, excludes the real Qt bindings and their helper packages during
analysis, and checks the generated output. An unsuccessful build or bundle
check produces a nonzero exit status. Direct PyInstaller builds that do
not opt in to this alias setup keep their normal Qt behavior.

### Spec files

For a custom spec, pass `hooksconfig` with the alias names through
`analysis_options()`. This prepares the exclusions and runtime hook
before PyInstaller follows imports. Use a writable directory in the
build tree for the generated hook. Keep the rest of the spec, including
its `PYZ`, `EXE`, and optional `COLLECT` steps.

```python
from pathlib import Path
from kestrelui._pyinstaller import analysis_options

hooksconfig = {"kestrelui": {"aliases": ["PyQt5", "qtpy"], "sdl2": "system"}}
a = Analysis(
    ["app.py"],
    **analysis_options(hooksconfig, hook_dir=Path(workpath) / "kestrelui-hooks"),
)
```

Pass existing `hiddenimports`, `excludes`, and `runtime_hooks` to
`analysis_options()` when using those settings. Build with
`python -m PyInstaller app.spec`, then check the output in CI. For a ported
app, pass `hooksconfig={"kestrelui": {"sdl2": "system"}}` directly to
`Analysis`.

## SDL2

PyInstaller defaults to `{"kestrelui": {"sdl2": "bundle"}}`. The hook
takes the same SDL2 that this build environment loads, including a
`KESTRELUI_SDL2_LIBRARY` override or the package's own copy, and ships
it beside the SDL2 zlib licence notice. A frozen app tries this bundled
library first. SDL2 must be version 2.24 or newer in the 2.x series.
For an app that uses only `KESTRELUI_PLATFORM=offscreen`, choose
`"sdl2": "system"` to skip collection. If SDL2 cannot be loaded at build
time, the hook warns and the in-process offscreen backend remains available.

- **Linux**. With `"sdl2": "system"`, install SDL2 on the target distro
  or point `KESTRELUI_SDL2_LIBRARY` to a compatible shared library. With
  `"bundle"`, PyInstaller can also copy SDL2's native dependencies. Some
  distro builds link to LGPL audio or desktop libraries which the bundle
  check rejects if shipped. Select an SDL2 build with a compatible
  dependency set or keep SDL2 system-provided.
- **macOS**. With system mode, install SDL2 through Homebrew or provide
  the SDL2 framework on the target host. For bundle mode, use SDL2
  matching the app's architecture and include it when signing the
  distribution. A known path can be given through
  `KESTRELUI_SDL2_LIBRARY`.
- **Windows**. Use an architecture-matched `SDL2.dll`. Point
  `KESTRELUI_SDL2_LIBRARY` at it during a bundled build. For a system
  build, provide the DLL through the target's DLL search path or set
  that variable at launch.

PyInstaller and Nuitka were exercised on Linux x86-64. Windows and macOS
freezer builds have not been exercised.

## Nuitka standalone

Install Nuitka, a C compiler, and the standalone tooling your target
requires (including `patchelf` on Linux). The wheel's PyInstaller hook
does not participate in Nuitka builds. Explicitly include KestrelUI's
package and data so the compiler retains lazily imported modules.

```sh
python -m nuitka --standalone --include-package=kestrelui \
  --include-package-data=kestrelui \
  --nofollow-import-to=PyQt5,PyQt6,PySide2,PySide6,sip,shiboken2,shiboken6 \
  app.py
python -m kestrelui.bundlecheck app.dist
```

For alias mode, compile a launcher next to the unchanged
application module. Here `app.py` exposes `main()`.

```python
from kestrelui.compat import install

install()

from app import main

if __name__ == "__main__":
    raise SystemExit(main())
```

```sh
python -m nuitka --standalone --include-package=kestrelui \
  --include-package-data=kestrelui \
  --nofollow-import-to=PyQt5,PyQt6,PySide2,PySide6,sip,shiboken2,shiboken6,qtpy \
  launcher.py
python -m kestrelui.bundlecheck launcher.dist
```

These recipes use system SDL2 for desktop applications and need no SDL2
for the in-process offscreen backend. If you distribute SDL2 with Nuitka
standalone, install the target library and its licence alongside the
compiled distribution at `kestrelui/platform/sdl2/lib/`. Use
`libSDL2-2.0.so.0` on Linux, `libSDL2-2.0.0.dylib` on macOS, or
`SDL2.dll` on Windows. Check the completed distribution in CI.

## Bundle check in CI

```sh
python -m kestrelui.bundlecheck --fail-unknown dist/my-app
```

The command accepts a PyInstaller onedir directory or onefile executable,
or a Nuitka standalone directory. It checks filenames and PyInstaller
archive module names for Qt bindings and Qt libraries. It prints a
native-library licence inventory using the release audit's catalogue and
included distribution metadata. The catalogue covers the audited NumPy
OpenBLAS build, including the approved GCC runtime exception. Libraries
provided entirely by the operating system are outside the bundle inventory.
Review entries marked `unknown — check` and unfamiliar binary builds
against their upstream notices. `--fail-unknown` treats such entries as
errors for CI. Run the check on trusted build outputs. Nuitka onefile and
opaque embedded native code are outside the scanner's coverage.

From Python, `kestrelui.bundlecheck.check_bundle(path, fail_unknown=True)`
returns the native libraries, unknown paths, and violations. Check
`report.ok` for the result.

To run the opt-in PyInstaller integration tests from a checkout, set
`KESTRELUI_FREEZE_TEST_PYTHON` to the Python executable in a separate
environment containing the built wheel, PyInstaller, and qtpy. Run
`python -m pytest -m freeze tests/packaging` in the test environment.
