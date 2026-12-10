# KiteUI

KiteUI is an MIT-licensed Python desktop GUI toolkit with a PyQt5-style API.
It draws its own widgets with Skia, uses SDL2 for windows and input, and
shapes text with HarfBuzz.

## Why this project exists

PyQt5 is licensed under the GPL (or a paid commercial licence), so an
application that ships with it has to be GPL as well. For many projects that
is simply inconvenient.

Switching to PySide avoids the GPL, but it brought a different headache. I
write a lot of code with AI coding agents, and every so often an agent slips
a `from PyQt5 import ...` into a PySide codebase, because most of the Qt
examples it has seen use PyQt5. One stray import quietly pulls GPL code back
into the project, and catching it by hand again and again was genuinely
painful.

So I built KiteUI: the PyQt5-style API, implemented from scratch under the MIT
licence, with no Qt underneath. Code written against PyQt5, by you or by an
agent, can run unchanged through `python -m kiteui.run`, where `PyQt5` imports
resolve to KiteUI itself, or be rewritten once with `python -m kiteui.port`.
There is no GPL or LGPL code in the toolkit for a stray import to drag in.

## Status: 0.1.0 release candidate

The candidate is version `0.1.0rc2`. See the [changelog and known
limitations](CHANGELOG.md#known-limitations). The licence audit has an open
release decision. The audited NumPy wheel, a transitive Skia dependency,
bundles libgfortran under `GPL-3.0-or-later WITH GCC-exception-3.1`. The
release is blocked on the project owner's decision. [Third-party notices](THIRD_PARTY_NOTICES.md)
· [Options for the owner's pending decision](docs/LICENSE_OPTIONS.md)

## Install

Use Python 3.11 or newer. From a checkout, build and install the candidate
with `python -m pip install .`. To install a built candidate wheel, pass its
filename to pip.

Desktop use requires SDL2 2.24 or newer in the 2.x series. Install it for
your operating system and Python architecture.

| OS | SDL2 installation |
| --- | --- |
| Linux | Install your distribution's SDL2 runtime. For example, use `sudo apt install libsdl2-2.0-0` on Debian/Ubuntu, or `sudo dnf install SDL2` on Fedora. |
| macOS | Use `brew install sdl2-compat`. For a custom prefix, set `KITEUI_SDL2_LIBRARY` to `$(brew --prefix sdl2-compat)/lib/libSDL2.dylib`. |
| Windows | Extract the SDL2 runtime for your Python architecture and set `KITEUI_SDL2_LIBRARY` to the absolute path to `SDL2.dll`. |

`KITEUI_PLATFORM=offscreen` selects the in-process test backend. Set
`KITEUI_SDL2_LIBRARY` to override desktop library discovery. Install the Linux
accessibility extra from a checkout with `python -m pip install '.[a11y]'`.
See the [platform guide](docs/PLATFORMS.md) for the full search order and platform behavior.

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

## Moving from PyQt5

**Rewrite imports.** Preview changes, apply them to your checkout, then check
for remaining compatibility imports and unsupported names.

```sh
python -m kiteui.port --diff path/to/project
python -m kiteui.port --write path/to/project
python -m kiteui.port --check path/to/project
```

**Use the runtime alias.** Launch a script with its existing imports. The
launcher passes through the remaining arguments.

```sh
python -m kiteui.run path/to/app.py --profile studio
```

The [migration guide](docs/MIGRATING_FROM_PYQT5.md),
[API coverage](docs/API_COVERAGE.md) and
[compatibility report](docs/COMPAT_REPORT.md) describe the supported subset.

## Features

| Area | Included | Documentation |
| --- | --- | --- |
| Desktop UI | Widgets, layouts, menus, dialogs, docking, MDI, undo, themes and style sheets with improved embedded-editor, slider and dock controls | [Widget kernel](docs/WIDGETS.md), [style sheets](docs/tutorials/09-style-sheets.md) |
| Data and text | Model/view, editable tables, rich documents, bidirectional text, font fallback, IME and syntax highlighting | [Model/view](docs/tutorials/03-model-view.md), [text APIs](docs/MIGRATING_FROM_PYQT5.md#text-painting-and-modelview) |
| Graphics and output | Skia painting, Graphics View, SVG, animated images, print preview and vector PDF | [Custom painting](docs/tutorials/04-custom-painting.md), [printing](docs/MIGRATING_FROM_PYQT5.md#printing) |
| Input and windows | HiDPI, keyboard focus, clipboard, drag and drop, QWindow, touch, gestures and kinetic scrolling | [Platform support](docs/PLATFORMS.md) |
| Application services | Signals, timers, threads, I/O, settings, processes, resources and state machines | [Core APIs](docs/API_COVERAGE.md#qtcore), [signals and slots](docs/tutorials/02-signals-and-slots.md) |
| Designer forms | Load or compile .ui forms and compile .qrc resources | [Designer tutorial](docs/tutorials/08-designer-files.md) |
| Accessibility | In-process accessibility tree, custom widget interfaces and a Linux AT-SPI2 bridge | [Accessibility guide](docs/ACCESSIBILITY.md) |
| Ecosystem | Tested workflows in Matplotlib QtAgg, pyqtgraph, QtPy, QtAwesome, superqt, magicgui and qtconsole, plus QDarkStyle and PyQtDarkTheme | [Ecosystem](docs/ECOSYSTEM.md) |
| OpenGL | QOpenGLWidget, QOpenGLWindow, contexts and helpers with offscreen framebuffer readback into the raster UI | [OpenGL guide](docs/OPENGL.md) |

In the [PyQt5 comparison](docs/PERFORMANCE.md#compared-with-pyqt5),
direct and queued signals are within 2× and virtual-list scrolling is faster.
First-frame startup, widget construction, resize, and table, rich-text and
graphics workloads remain slower than PyQt5.

## Screenshots

Rendered offscreen at device pixel ratio 2. See the [examples index](examples/README.md)
for runnable source and the full gallery.

| Example | Light | Dark |
| --- | --- | --- |
| [Widgets tour](examples/widgets_tour.py) | ![Widgets tour in Kite Light](docs/screenshots/widgets_tour_light_2x.png) | ![Widgets tour in Kite Dark](docs/screenshots/widgets_tour_dark_2x.png) |
| [Theme switcher](examples/theme_switcher.py) | ![Theme switcher in Paper](docs/screenshots/theme_switcher_light_2x.png) | ![Theme switcher in Kite Midnight](docs/screenshots/theme_switcher_dark_2x.png) |
| [Designer app](examples/designer_app/app.py) | ![Designer app in Kite Light](docs/screenshots/designer_app_light_2x.png) | ![Designer app in Kite Dark](docs/screenshots/designer_app_dark_2x.png) |
| [Rich text editor](examples/rich_text_editor.py) | ![Rich text editor in Kite Light](docs/screenshots/rich_text_editor_light_2x.png) | ![Rich text editor in Kite Dark](docs/screenshots/rich_text_editor_dark_2x.png) |
| [Diagram editor](examples/diagram_editor.py) | ![Diagram editor in Kite Light](docs/screenshots/diagram_editor_light_2x.png) | ![Diagram editor in Kite Dark](docs/screenshots/diagram_editor_dark_2x.png) |

| [OpenGL cube](examples/opengl_cube.py) | [pyqtgraph GraphicsLayout](docs/ECOSYSTEM.md#graphics-layout-and-high-dpi-captures) |
| --- | --- |
| ![Lit cube composited into a KiteUI window](docs/screenshots/examples/opengl_cube.png) | ![pyqtgraph plots rendered by KiteUI](docs/screenshots/pyqtgraph_graphics_layout_2x.png) |

## Tutorials

1. [First window and layouts](docs/tutorials/01-first-window.md)
2. [Signals and slots](docs/tutorials/02-signals-and-slots.md)
3. [Build a model/view table](docs/tutorials/03-model-view.md)
4. [Custom painting](docs/tutorials/04-custom-painting.md)
5. [Dialogs and settings](docs/tutorials/05-dialogs-and-settings.md)
6. [Styling with palettes and fonts](docs/tutorials/06-styling.md)
7. [Port a PyQt5 app](docs/tutorials/07-porting-pyqt5.md)
8. [Qt Designer files](docs/tutorials/08-designer-files.md)
9. [Style sheets](docs/tutorials/09-style-sheets.md)
10. [Accessibility for custom widgets](docs/tutorials/10-accessibility.md)

## Platforms and development

KiteUI targets Linux, macOS, and Windows. For a bug report, paste the output
of `python -m kiteui` or call `kiteui.about()` from an existing app to
include its selected backend, primary screen DPR and active bridge status.

Build and serve the documentation site from an installed checkout.
Serving over HTTP enables its search index.

```sh
python tools/docs/build.py --out tmp/site
python -m http.server --bind 127.0.0.1 --directory tmp/site
```

See the [contributor guide](CONTRIBUTING.md) for tests, benchmarks, and galleries.

## License

KiteUI is licensed under the [MIT License](LICENSE). See the
[third-party notices](THIRD_PARTY_NOTICES.md) for bundled data and dependencies.

KiteUI is independent of The Qt Company and Riverbank Computing. “Qt” is a
trademark of The Qt Company.
