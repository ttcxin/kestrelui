# KiteUI

KiteUI is an MIT-licensed Python GUI toolkit with a PyQt5-style API. KiteUI
draws its own widgets with Skia, uses SDL2 for windows and input, and has
its own text engine for bidirectional layout, font fallback, editing and
IME composition. HarfBuzz shapes glyphs.

| Inventory editor · light | Preferences dialog · dark |
| --- | --- |
| ![Inventory editor with a filter and an editable table](docs/screenshots/table_editor_light_2x.png) | ![Preferences dialog with tabs and a profile form](docs/screenshots/settings_dialog_dark_2x.png) |

The screenshots were rendered offscreen at 2× device pixel ratio. The
[example directory](examples/pyqt5_style) contains both applications and
four more standalone programs. View the [dark inventory
editor](docs/screenshots/table_editor_dark_2x.png) and the [light
preferences dialog](docs/screenshots/settings_dialog_light_2x.png).

## Install

Install with Python 3.11 or later.

```sh
python -m pip install kiteui
```

For a checkout, use `python -m pip install .` in the repository. The
pure-Python KiteUI wheel uses native dependency wheels for graphics and
shaping. The dependency audit has an open release decision. See the
[third-party notices](THIRD_PARTY_NOTICES.md).

For desktop use, install **SDL2 2.24 or newer in the 2.x series** through
your operating system or supply a shared library. The wheel ships without
SDL2. KiteUI first tries the path in `KITEUI_SDL2_LIBRARY`, then a
platform-named library in its optional local `platform/sdl2/lib/`
directory. It next uses `ctypes.util.find_library` and finally asks the OS
loader for its standard name (`libSDL2-2.0.so.0`, `SDL2.dll`, or
`libSDL2-2.0.0.dylib`). The OS loader uses its usual system search paths.

## Quick start

```python
from kiteui.QtWidgets import QApplication, QLabel

app = QApplication([])
label = QLabel("Hello, KiteUI!")
label.setWindowTitle("Hello")
label.resize(240, 80)
label.show()
raise SystemExit(app.exec_())
```

A form connects a button signal to a Python function.

```python
from kiteui.QtWidgets import (
    QApplication, QFormLayout, QLabel, QLineEdit, QPushButton, QWidget,
)

app = QApplication([])
window = QWidget()
window.setWindowTitle("Greeting")
form = QFormLayout(window)
name = QLineEdit()
message = QLabel("Enter a name to get started.")
greet = QPushButton("&Greet")

def say_hello():
    message.setText(f"Hello, {name.text().strip() or 'friend'}!")

form.addRow("&Name", name)
form.addRow(greet)
form.addRow(message)
greet.clicked.connect(say_hello)
name.returnPressed.connect(say_hello)
window.show()
raise SystemExit(app.exec_())
```

## Moving from PyQt5

Preview and apply an import migration from the command line.

```sh
python -m kiteui.port --diff path/to/project
python -m kiteui.port --write path/to/project
python -m kiteui.port --check path/to/project
```

To start a script with its existing imports, enable the runtime alias through
the launcher. It passes the remaining arguments to the script.

```sh
python -m kiteui.run path/to/app.py --profile studio
```

KiteUI's MIT-licensed alias supplies KiteUI modules under compatibility import
names and contains no PyQt5 code. For API limits and tested workflows, see the
[coverage table](docs/API_COVERAGE.md), [migration guide](docs/MIGRATING_FROM_PYQT5.md)
and [compatibility report](docs/COMPAT_REPORT.md).

## Features

- **Desktop UI** — Widgets, layouts, menus, dialogs, tool boxes, wizards,
  docked and MDI windows, date and time editors, calendars, undo stacks,
  splash and progress dialogs, font and key-sequence controls, and context help.
- **Models and editing** — Lists, trees, tables, column views, item models,
  data-widget mapping, sorting, filtering, and table concatenation and
  transposition. Rich text supports frames, lists, tables, inline images,
  document layout and export, and syntax highlighting.
- **Graphics and output** — Skia painting, Graphics View scenes, items,
  layouts and effects, SVG rendering and generation, image I/O and
  animated images, pixmap caching, vector, matrix and quaternion math,
  vector PDF output, print dialogs and previews.
- **Data and text** — Byte and bit arrays, byte-pattern search, URLs, JSON,
  UUIDs, dates and time zones, locales and calendars, collation, text
  boundaries, legacy regular expressions and codecs, hashing and HMAC,
  MIME detection, streaming XML, and binary data streams.
- **Application services** — Signals, timers and state machines, thread
  pools and locks, settings, I/O devices, processes, file watching and
  resources, translations, meta-object inspection, command-line parsing,
  logging, system and version information, random generation, native event
  filters, socket notifications, native libraries and Python plugins.
- **Input and presentation** — Light and dark Kite palettes, HiDPI, keyboard
  focus, bidirectional text, IME, MIME clipboard data, drag and drop, and
  headless testing. The tray API records state on SDL2.

Stylesheets, the public window and gesture APIs, and the remaining
non-OpenGL compatibility classes are in progress. [OpenGL](docs/OPENGL.md),
QML, WebEngine, Qt Multimedia, and Qt Network are outside the supported subset.

## Tutorials

1. [First window and layouts](docs/tutorials/01-first-window.md)
2. [Signals and slots](docs/tutorials/02-signals-and-slots.md)
3. [Build a model/view table](docs/tutorials/03-model-view.md)
4. [Custom painting](docs/tutorials/04-custom-painting.md)
5. [Dialogs and settings](docs/tutorials/05-dialogs-and-settings.md)
6. [Styling with palettes, fonts and style sheets](docs/tutorials/06-styling.md)
7. [Port a PyQt5 app](docs/tutorials/07-porting-pyqt5.md)

## Platforms and development

KiteUI targets Linux, Windows, and macOS. This release was exercised on Linux
using both the in-process offscreen backend and SDL2's offscreen video driver.
Desktop IME, window-manager behavior and font availability depend on the OS
and the SDL2 video driver. Set `KITEUI_SDL_RENDERER=software` to force SDL2
software presentation. Use `KITEUI_PLATFORM=offscreen` for headless runs
without SDL2.

```sh
uv venv -p 3.12 .venv
uv pip install -p .venv/bin/python -e '.[dev]'
env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEODRIVER=offscreen \
    KITEUI_ANIMATIONS=0 .venv/bin/python -m pytest
env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEODRIVER=offscreen \
    KITEUI_PLATFORM=offscreen .venv/bin/python examples/pyqt5_style/calculator.py --frames 30
```

Build and serve the documentation from an installed checkout. The build
renders the examples offscreen and writes the site to `tmp/site`. Serving
it over HTTP enables the search index.

```sh
python tools/docs/build.py --out tmp/site
python -m http.server --bind 127.0.0.1 --directory tmp/site
```

## License

KiteUI is licensed under the [MIT License](LICENSE). See the
[third-party notices](THIRD_PARTY_NOTICES.md) for bundled data and runtime
dependencies.

KiteUI is not affiliated with The Qt Company or Riverbank Computing. "Qt" is a trademark of The Qt Company.
