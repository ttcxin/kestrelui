# Migrating from PyQt6 and PySide6

Run an existing script through the alias launcher. It enables PyQt5,
PyQt6, PySide2, PySide6 and QtPy compatibility imports in the same process.

```sh
python -m kestrelui.run app.py
python -m kestrelui.run --aliases PySide6,qtpy app.py --profile studio
```

To opt in from Python, call `kestrelui.compat.install(("PyQt6", "PySide6"))`
before importing either binding. With `QT_API=pyqt6` or `QT_API=pyside6`,
the bundled QtPy alias reports the selected binding and Qt version. To use
an installed QtPy distribution, pass `qtpy=False` to `install()` or leave
`qtpy` out of the launcher's explicit alias list.

## Module layout and versions

| API | PyQt6 alias | PySide6 alias |
| --- | --- | --- |
| Qt runtime identity (`QT_VERSION_STR`, `qVersion()`, `QtCore.__version__`) | 6.8.2 | 6.8.3 |
| Binding identity | `QtCore.PYQT_VERSION_STR` is 6.8.1 | `PySide6.__version__` is 6.8.3 |
| Actions, shortcuts and undo stacks | `QtGui` | `QtGui` |
| `QFileSystemModel` | `QtGui` | `QtWidgets` |
| OpenGL widget | `QtOpenGLWidgets` | `QtOpenGLWidgets` |
| SVG widgets | `QtSvgWidgets` | `QtSvgWidgets` |
| State machine | `QtStateMachine` | `QtStateMachine` |

The module views share KestrelUI classes, so a Qt6 `QAction` can be passed
directly to a KestrelUI menu, toolbar or widget. Imports of retired names
such as `QRegExp` and `QDesktopWidget` fail in the Qt6 views. Use
`QRegularExpression` and `QGuiApplication.primaryScreen()`
or `widget.screen()`, respectively. The Qt5 runtime identity remains
5.15.2. The [Qt6 API audit](API_COVERAGE_QT6.md) lists coverage by module.

## Shared APIs

- `QGuiApplication.styleHints().colorScheme()` reports the scheme of the
  effective Kestrel palette. The hint emits `colorSchemeChanged` after
  installing a palette that changes the scheme. `setColorScheme(Light)`
  and `setColorScheme(Dark)` select the matching Kestrel palette.
  `setColorScheme(Unknown)` and `unsetColorScheme()` restore the default
  palette of the active style. KestrelUI uses its own palette selection
  and notification timing.
- `QIcon.fromTheme(QIcon.ThemeIcon.DocumentProperties)` resolves the
  freedesktop icon name through the existing theme and fallback lookup.
- `QtSvg.QtSvg.Option` exposes scoped SVG option flags. KestrelUI's
  renderer uses its static SVG subset and existing resource policy.
- Use scoped enums such as `Qt.MouseButton.MiddleButton`,
  `QEvent.Type.MouseMove` and `QSizePolicy.Policy.Expanding`.
  Enums expose `.value` and `.name`. Flags combine with `|`.
  Shared classes still accept legacy flat names and Qt5 numeric values.
- Pointer events expose fractional coordinates as `QPointF`.
  Independently constructed wheel, hover and drop events use the local point
  when a scene or screen coordinate is unavailable. Tablet events retain the
  Qt5 device metadata constructor. Native pointing-device and event-point
  APIs are outside the supported subset.
- `Qt.Modifier.CTRL | Qt.Key.Key_S` produces a `QKeyCombination`. It carries
  the same packed integer used by `QKeySequence`. Indexing shared
  `QKeySequence` objects still returns the packed integer. Use
  `QKeyCombination.fromCombined(sequence[0])` to access the key and modifier
  separately. `QShortcut(QKeySequence("Ctrl+S"), widget, callback)` connects
  a Python callable to the widget-owned shortcut.
- PySide6 spellings include `Signal`, `Slot`, `Property`, `SignalInstance`,
  `QEnum`, `QFlag` and `@ClassInfo(key="value")`. The compatibility importer
  raises `ImportError` for `from __feature__ import snake_case, true_property`.
  Use camelCase methods and the normal property APIs.
- `PySide6.QtUiTools.QUiLoader.load()` accepts a path or readable `QIODevice`,
  with an optional parent. `loadUiType()` and PyQt6's `uic` use the same
  Designer form builder. Use Python modules for promoted widgets.
  Native Designer plugins and QUiLoader factory overrides are unavailable.
- `shiboken6.isValid(obj)` and `shiboken6.delete(obj)` operate on KestrelUI
  object lifetimes. `wrapInstance()` and `getCppPointer()` raise
  `NotImplementedError` because the shared objects have no Qt addresses.
  The shim also raises `NotImplementedError` for unsupported operations.

See the [Qt5 migration guide](MIGRATING_FROM_PYQT5.md) for shared drawing,
event-loop, model, and platform differences. Qt Quick, WebEngine, multimedia
and native Qt binary plugins are outside the supported scope.

## Port and freeze

```sh
python -m kestrelui.port --write app.py
python -m kestrelui.port --check app.py
python -m kestrelui.freeze --aliases PyQt6,PySide6,qtpy app.py --onedir
```

The port tool rewrites imports to `kestrelui.qt6` for PyQt6 or
`kestrelui.qt6.pyside` for PySide6. It preserves the rest of the source.
It also recognizes `shiboken6` and literal `importlib.import_module()` calls.
Use alias mode for dependencies that still import a binding. Run
`--check` in CI to detect remaining imports of any of the four bindings.
See the [packaging guide](PACKAGING.md) for freezer options.

Run the [original Qt6 examples](../examples/README.md) with
the alias launcher. For bounded offscreen runs, pass `--frames 30`.

## Reproduce the API audit

Install the reference bindings in their own environment from the checkout.
The audit reads public names, enum values and signature shapes in isolated
subprocesses.

```sh
uv venv --python 3.12 tmp/qt6-reference
uv pip install --python tmp/qt6-reference/bin/python \
  PyQt6==6.8.1 PyQt6-Qt6==6.8.2 PySide6==6.8.3 pyqtgraph==0.14.0
PYTHONPATH=src python tools/api_surface.py --qt6
```

Run `python -m tools.gallery.p22_qt6 --output tmp/gallery/p22_qt6` in a
KestrelUI environment with PyQtGraph 0.14.0 to capture the original programs
and fetch the upstream examples into `tmp/qt6-corpus`. The audit uses those
scripts in its corpus frequency counts.
