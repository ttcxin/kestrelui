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

For APIs in the shared subset, change the import prefix on each line.

```diff
-from PyQt5.QtWidgets import QApplication, QWidget
+from kiteui.QtWidgets import QApplication, QWidget
```

The [coverage table](docs/API_COVERAGE.md) lists classes by module.
KiteUI covers everyday widgets and layouts, raster painting, signals
and slots, timers, dialogs, text editors, and common model/view
workflows. Graphics View, OpenGL, QML, WebEngine, multimedia, and Qt
networking are outside the supported subset. The
[migration guide](docs/MIGRATING_FROM_PYQT5.md) explains behavior differences
and the `python -m kiteui.port` scanner.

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

## License

KiteUI is licensed under the [MIT License](LICENSE). See the
[third-party notices](THIRD_PARTY_NOTICES.md) for bundled data and runtime
dependencies.

KiteUI is not affiliated with The Qt Company or Riverbank Computing. "Qt" is a trademark of The Qt Company.
