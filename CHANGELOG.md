# Changelog

## Unreleased

- Run PyQt6 and PySide6 code through Qt6 module views over the shared
  implementations. Add Qt6 pointer positions, scoped key combinations,
  PySide6 Designer loading and object lifetime helpers. Extend the port
  scanner and the freeze alias option. Add a Qt6 migration guide, API audit,
  and examples.

- Expose Qt6 color-scheme hints and theme icon identifiers. Activate
  graphics layouts before painting custom graphics widgets and keep recorded
  one-pixel cosmetic strokes thin when replayed at plot scale.

- Ship PyInstaller hooks for lazy imports, package data, and optional
  bundled SDL2. Default to system SDL2 on Linux and other POSIX systems
  outside macOS, and bundle it by default on Windows and macOS. Warn
  during builds when bundled SDL2 dependencies violate the licence policy.
  Add `kestrelui.freeze` for alias-mode builds and
  `kestrelui.bundlecheck` to catch Qt artifacts and check native-library
  licences. Document PyInstaller and Nuitka recipes in the
  [packaging guide](docs/PACKAGING.md).

- Keep internal Qt calls and signal emission working when application attributes
  or Designer child names shadow Qt methods or signals. Virtual hooks still
  honor callable instance overrides.

## 0.1.0rc2

- Renamed from the pre-release codename KiteUI to KestrelUI.

### Ecosystem and style sheets

- Ran Matplotlib QtAgg and Qt5Agg, pyqtgraph, QDarkStyle, QtAwesome and QtPy
  through the runtime alias. Added Qt 5 resource registration, sized SIP
  buffers, and widget and graphics subclass compatibility fixes.
- Verified superqt, magicgui, qtconsole with an in-process IPython kernel,
  PyQtDarkTheme, and both samples in the Matplotlib Qt gallery. pyqtgraph
  progressed from **85/93** to **90/93** raster and headless examples after
  nested graphics layout, thread shutdown, progress dialog, focus proxy
  and high-DPI icon fixes. Also exercised Guietta, pyqt5-math-widget and
  qtpynodeeditor. The isolated environments and remaining gaps are in the
  [ecosystem report](docs/ECOSYSTEM.md).
- Improved stylesheet fidelity for embedded editors, slider handles and
  dock title buttons. QDarkStyle now parses **480 rules** and reports
  **10 documented drops** per palette, down from 20. PyQtDarkTheme's
  palette, stylesheet and SVG standard icons render in the showcase.

### Platforms and OpenGL

- Audited Windows and macOS readiness with Linux-hosted tests for path and
  file URL semantics, native-format settings (registry and plist, plus INI
  on Linux), process quoting, keyboard shortcuts and high-DPI behavior.
  Documented setup, environment variables and native desktop verification
  gaps in the [platform guide](docs/PLATFORMS.md).
- Added `QOpenGLWidget`, `QOpenGLWindow`, `QOpenGLContext` and helpers for
  shaders, buffers, framebuffers, vertex arrays and textures. SDL or EGL
  renders into a physical-pixel offscreen framebuffer and KestrelUI composites
  the readback into its raster window. **15/15** `pyqtgraph.opengl` examples
  passed visual and paint-diagnostic checks at DPR 1 and 2 on Mesa.
  [OpenGL guide](docs/OPENGL.md)

### Performance

- Added a [shared-API benchmark against PyQt5](docs/PERFORMANCE.md#compared-with-pyqt5).
  Initial KestrelUI improvements cut the nested resize workload by **77.8%**,
  scene build/pan/zoom by **55.5%**, and table load/scroll/select by **35.2%**.
- Follow-up median resize times fell from **52.83 to 3.58 ms** per step
  with updates disabled and **91.14 to 15.24 ms** with painting.
  Widget construction fell from **42.91 to 23.79 ms**. An independent
  offscreen front buffer keeps partial repaints from copying the entire
  frame. [Resize and construction measurements](docs/PERFORMANCE.md#interactive-resize-and-construction-at-270d914)
- Lazy imports and deferred font discovery cut aliased first-frame startup
  from **204.47 to 141.74 ms** and native startup from **203.17 to 142.64 ms**
  in the pinned follow-up. Application-only startup fell from **160.56 to
  93.22 ms** at DPR 1. The lazy modules preserve the prior public `dir()`
  listings without forcing imports.
- Deferring NumPy array operations and default locale construction until they
  are used brings the pinned first frame to **118.24 ms** native and
  **119.00 ms** through the runtime alias (from 139.34 and 145.32 ms).
  [Cold first frame measurements](docs/PERFORMANCE.md#cold-first-frame-after-p18-finish)
- Graphics windows (`QGraphicsWidget` with a window frame) use Kestrel title-bar
  chrome that follows the palette and style sheets, and the LCD "1" uses the
  right-hand segments.
- Cached item glyphs cut median table load/scroll/select from **506.11 to
  326.08 ms** (**35.6%**) and full 40×12 grid repaint to **8.98 ms** at DPR 1
  and **15.12 ms** at DPR 2. Virtual-list scrolling is faster than PyQt5 in
  the shared workload and both signal workloads are within 2×. PyQt5 remains
  faster in the startup, widget construction, resize, table, rich-text and
  scene workloads. [Startup and item-view measurements](docs/PERFORMANCE.md#cold-startup-and-item-view-painting-at-a6708a3)

### API coverage and release documentation

- Published a [PyQt5 member and enum audit](docs/api_surface/README.md)
  with overload arities and a usage ranking. Added **68 callables** and
  **1,500 scoped enum names**, corrected **33 enum values**,
  and restored three CBOR enum names. A second pass closed **1,007 missing
  names**, including **381 of 855** Tier 1 callable and signal gaps,
  across values, text formats, raster images, models, files and application
  APIs.
- A third pass filled **405** more Tier 1 gaps across Graphics View,
  QObject introspection, file dialog URLs, icon themes, docking options and
  text blocks. It closed **786 of 855 (91.9%)** cumulatively, leaving **69**
  Tier 1 names. The full audit lists **2,829** missing member occurrences
  across shared exports, counting inherited occurrences per class.
  [API coverage](docs/API_COVERAGE.md#method-and-enum-surface)
- Documented the NumPy wheel contents by platform, GCC exception terms,
  and NumPy-free runtime experiments in the neutral
  [licence options memo](docs/LICENSE_OPTIONS.md).
- Accepted upstream wheel GCC runtimes under `GPL-3.0-or-later WITH GCC-exception-3.1` in the [2026-12-09 owner decision (Option A)](docs/LICENSE_OPTIONS.md#decision).
- Updated the [examples gallery](examples/README.md) and documentation site
  with the new examples, ecosystem, platform, OpenGL and audit guides.

## 0.1.0

### Core and application services

- Added the QObject tree, properties and meta-objects, Python signals and
  slots, geometry, posted events, timers, threads, thread pools, locks, and
  event dispatchers. Added easing curves, property animations and animation
  groups, and a state machine with history and event transitions.
- Added date, time, timezone, locale, calendar, version, URL, UUID, JSON and
  CBOR values. Added byte and bit arrays, codecs, regular expressions with
  PCRE2 compatibility, hashing and HMAC, collation, text boundaries, MIME
  detection, streaming XML and binary data streams.
- Added file, buffer, temporary and atomic save I/O, processes, filesystem
  watchers, socket notifiers, resource and plugin loading, translations,
  logging, command-line parsing, settings, paths, and file selectors.

### Platform, rendering, and input

- Added the SDL2 desktop and in-process offscreen backends, HiDPI backing
  stores, clipboard and selections, cursor and input events, IME, native
  event filtering, QWindow, QRasterWindow and QBackingStore.
- Added touch and gesture events and kinetic scrolling with QScroller.
  Drag and drop covers MIME payloads, SDL file and text drops, editors,
  views and graphics items.
- Added Skia painting, paths, regions, colors and color spaces, palettes,
  icons, image I/O, animated images, pixmap caching, picture recording,
  and vector, matrix and quaternion types.
- Added fonts and metrics, HarfBuzz shaping, bidi layout and font fallback,
  Unicode 16 text handling, glyph runs and raw font access.

### Widgets, models and documents

- Added the widget kernel, size policies and layouts, focus routing,
  focus-visible rings, mnemonics, shortcuts, popups and modality. Included
  buttons, inputs, date/time controls, sliders, scrolling, tabs, splitters,
  tool boxes, wizards, utility overlays and the tray state API.
- Added action menus, status bars, movable toolbars, docking and MDI, file,
  color, font and input dialogs, plus refined tab, dock and dialog visuals.
- Added list, tree, table and column views, source and proxy models,
  selection, delegates, editors and completers. Included filesystem models,
  data-widget mapping, undo stacks, and concatenate and transpose proxies.
- Added text editing and browsing, syntax highlighting, rich text documents,
  lists, tables, frames and inline images. Added text and document layout,
  HTML and Markdown structures, and document export.
- Added Graphics View scenes, items, transforms, layouts, effects and proxy
  widgets. Included SVG rendering and generation, PDF output, print dialogs,
  page setup and preview, with shared text pagination.
- Added the style sheet parser, cascade and box model, palette and font
  integration, selectors, pseudo-states and complex widget subcontrols.
  Included Kestrel Midnight and Paper in the theme switcher.

### Porting, accessibility, and release tools

- Added the PyQt5-style import modules and SIP-style lifetime helpers,
  `kestrelui.port` for scanning and rewriting imports, and `kestrelui.run` for
  opt-in PyQt5, qtpy and PySide2 aliases. Exercised 21 initial and 28
  advanced sample apps, including layouts, models, delegates, threads and
  proxy styles.
- Added Designer UI loading and compilation with `kestrelui.uic`, resource
  compilation with `kestrelui.rcc`, and regression coverage for generated
  forms and widget methods shadowed by instance attributes.
- Added the accessibility model, widget adapters, accessibility events,
  optional Linux AT-SPI2 bridge, and offscreen observer and tree walker.
- Deferred cold imports and streamlined ASCII shaping, document block
  lookup, signal dispatch, raster damage, hover and scroll painting. Added
  repeatable benchmarks, profiles and worker-aware timing tests.
- Added the searchable docs site with generated API reference, ten executable
  tutorials and the captured examples gallery. Added a pure-Python wheel and
  source distribution and a bug-report diagnostic block via
  `python -m kestrelui` and `kestrelui.about()`.

### Known limitations

- WebEngine, Qt Multimedia, QML/Qt Quick and Qt Network are outside the
  supported subset.
- OpenGL uses synchronous framebuffer readback into KestrelUI's raster
  compositor. Readback adds GPU synchronization and a pixel copy per frame
  whose cost grows with the physical pixel count. Native QPainter/GL
  interleaving and legacy QtOpenGL are outside this subset.
  [OpenGL guide](docs/OPENGL.md)
- The Linux AT-SPI2 bridge is optional. Windows and macOS have the
  in-process accessibility model, with desktop bridges still pending.
- Dialogs are drawn by KestrelUI. Native OS dialogs and native tray integration
  are outside this release.
- Desktop use requires system-provided SDL2 2.24+ in the 2.x series. The
  in-process offscreen backend can run without SDL2.
