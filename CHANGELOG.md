# Changelog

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
  Included Kite Midnight and Paper in the theme switcher.

### Porting, accessibility, and release tools

- Added the PyQt5-style import modules and SIP-style lifetime helpers,
  `kiteui.port` for scanning and rewriting imports, and `kiteui.run` for
  opt-in PyQt5, qtpy and PySide2 aliases. Exercised 21 initial and 28
  advanced sample apps, including layouts, models, delegates, threads and
  proxy styles.
- Added Designer UI loading and compilation with `kiteui.uic`, resource
  compilation with `kiteui.rcc`, and regression coverage for generated
  forms and widget methods shadowed by instance attributes.
- Added the accessibility model, widget adapters, accessibility events,
  optional Linux AT-SPI2 bridge, and offscreen observer and tree walker.
- Deferred cold imports and streamlined ASCII shaping, document block
  lookup, signal dispatch, raster damage, hover and scroll painting. Added
  repeatable benchmarks, profiles and worker-aware timing tests.
- Added the searchable docs site with generated API reference, ten executable
  tutorials and the captured examples gallery. Added a pure-Python wheel and
  source distribution and a bug-report diagnostic block via
  `python -m kiteui` and `kiteui.about()`.

### Known limitations

- [OpenGL](docs/OPENGL.md), WebEngine, Qt Multimedia, QML and Qt Network
  are outside the supported subset.
- The Linux AT-SPI2 bridge is optional. Windows and macOS have the
  in-process accessibility model, with desktop bridges still pending.
- Dialogs are drawn by KiteUI. Native OS dialogs and native tray integration
  are outside this release.
- Desktop use requires system-provided SDL2 2.24+ in the 2.x series. The
  in-process offscreen backend can run without SDL2.
- The licence audit has an open release decision. The audited NumPy wheel
  bundles libgfortran under `GPL-3.0-or-later WITH GCC-exception-3.1`.
  The release is blocked on the project owner's decision.
  [Third-party notices](THIRD_PARTY_NOTICES.md)
