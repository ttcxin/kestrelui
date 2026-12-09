# Migrating from PyQt5

Change `PyQt5` to `kiteui` in imports from `QtCore`, `QtGui`, and
`QtWidgets`. For example, `from PyQt5 import QtCore, QtWidgets` becomes
`from kiteui import QtCore, QtWidgets`. The
[coverage table](API_COVERAGE.md) shows where each class belongs and which
classes have material limitations. The [six standalone examples](../examples/pyqt5_style)
use the shared API.

`pyqtSignal`, `pyqtSlot`, and `pyqtProperty` are aliases for KiteUI's
descriptors and decorator. `pyqtBoundSignal` is the type of an instance's
bound signal. Implemented enum members are available as both
`Qt.AlignLeft` and `Qt.AlignmentFlag.AlignLeft`. Event-loop entry
points still accept `exec_()`. `QT_VERSION_STR`, `PYQT_VERSION_STR`,
and `qVersion()` all return the KiteUI release number. Use those values
as KiteUI version information.

## Core behavior

- QObject garbage collection clears weak links without running user code.
  `destroyed` and ownership cascades happen through explicit deletion,
  `deleteLater()`, or destruction of an owning parent. A referenced child
  of a collected parent remains usable with `parent() == None`. Posted
  events and queued signal calls retain receivers until delivery or removal.
  Shown top-level widgets are retained by the application.
- `from kiteui import sip` gives `isdeleted` and an immediate `delete`
  helper. Deletion must happen on the object's affinity thread.
  `wrapinstance` and `unwrapinstance` raise `NotImplementedError`.
- Signal connections inspect slot arity up front. Slot exceptions go to
  `sys.excepthook` and remaining slots still run. Same-thread blocking
  queued calls raise `RuntimeError`, and duplicate unique connections
  return `None`. An exit or quit posted before entering an event loop
  can be consumed by the next `exec_()`.
- Timer types share a monotonic scheduler. Moving a running animation to
  another thread stops it. Disabled or zero-duration animations apply
  the final value immediately and deliver completion on an event-loop turn.
- `QRectF` uses half-open point bounds. Weighted box and grid stretches
  share the stretched allocation in proportion to weight with each size
  hint as its lower bound.

## Windows, focus, and widgets

- SDL2 provides ordinary window opacity where the video driver supports
  it. Per-pixel transparent top-level windows are unavailable, so popups
  have opaque chrome and a border. Native desktop modality, pointer
  capture, IME, mixed-DPI transitions, and live resizing depend on the
  platform. On macOS and Windows SDL2 can pause repaint dispatch during
  live resizing. Physical keyboard text synthesis outside IME-enabled
  controls is US-layout-approximate.
- Kite draws its own menus, dialogs, labels and controls. The focus ring
  follows keyboard traversal and mnemonic navigation. A newly shown window
  inherits keyboard mode from the active window when applicable and starts
  in pointer mode otherwise. Pointer focus omits
  the ring on most controls, and text inputs keep their ring for any focus
  reason. Menu mnemonics show their underlines under Alt on Windows and
  Linux. Frame shadows are visually flat. Scrollbars have no arrow buttons.
- Button clicks emit pressed, released, toggled when applicable, and
  clicked in that order. Label mouse selection and keyboard link navigation
  are supported. Keyboard selection in labels is unavailable. Long plain
  labels may clip or elide, depending on use.
- Standalone tabs draw a north-facing strip. Tabified dock areas default
  to South and support all four positions. Toolbars and docks support docked
  arrangements and visibility, with floating and pointer-driven relocation
  unavailable. Toolbar action buttons are skipped on Tab. Embedded
  widgets keep their own focus policies. Menus are drawn by Kite and do
  not implement tear-off.
  `QMainWindow`, `QSplitter`, and `QHeaderView` use Kite state formats.
  Give named dock and toolbar widgets stable object names before restoring.
- `QMessageBox.aboutQt` displays About KiteUI. File, color and font choosers
  use Kite widgets. The file dialog displays absolute paths and preserves
  lexical symlink paths. The colour dialog previews its HSV and alpha
  edits with Kite sliders and swatches. The
  font chooser maps installed style names to weight and slant.

## Text, painting, and model/view

- Text offsets use Python Unicode code points. Caret movement and selection
  follow grapheme and bidi boundaries. Ligature carets divide the shaped
  advance evenly. Font fallback depends on the installed font faces. Soft
  hyphens can break a line without drawing a hyphen.
- `QPainter.drawText` and its `boundingRect` overloads treat markup as
  literal text. Use `drawStaticText` with `QStaticText` for the supported
  rich-text subset. `QTextEdit` and `QTextBrowser` support a subset of HTML
  and Markdown. Nested Markdown lists and reference links are unavailable.
  Syntax highlighting affects display only. Distant layout geometry can
  be estimated until a block is measured.
- Clipboard interchange with other applications is plain text. Rich
  clipboard data stays within the current KiteUI application. The text
  browser handles string URLs, local files and registered resources.
- Font strings preserve the usual Qt 5 fields. Integer font metrics are
  rounded from the text engine and minimum bearings are estimates.
  Raster sampling, hatch patterns, indexed image palette reconstruction,
  and Skia's single-precision path coordinates can produce different pixels.
- Model/view drag-and-drop preferences can be stored. Transfer is
  unavailable. Tree expansion is immediate. Standard list and tree rows
  use Kite's fixed metrics. Complex proxy moves can issue layout changes
  with remapped persistent indexes.
- Regular expression APIs use Python `re`. Partial matches for constructs
  such as lookaround or backreferences have limitations. Spin boxes use
  a period as the decimal separator.

- Graphics View uses a uniform spatial grid for `BspTreeIndex`; the depth
  hint is stored. Floating-point inputs to `mapFromScene` preserve point
  precision. `QGraphicsView` does not zoom on the wheel by default.
- Graphics item drag-and-drop and touch delivery are deferred. Scene event
  filters, selection, and keyboard focus work through the view. Scene
  focus is shared by the views attached to it.
- `QGraphicsTextItem` uses Kite's rich text subset. The editor supports
  cursor movement, selection, clipboard, and committed input-method text.
  Pixmap heuristic masks use alpha coverage, and simple text uses pen
  color when a pen is set.
- Graphics proxy widgets embed a parentless widget and its child controls
  for painting and basic input. Native child windows and popup embedding
  are outside the subset. Anchor layouts support simple edge and center
  relations with fixed gaps.
- Graphics effects use Skia raster layers. Blur radii and shadow offsets
  are measured in the source coordinate system. Selection uses Kite's
  solid accent outline.
- `QPdfWriter` supports vector paths and embedded fonts with Skia. It writes
  to a file path or a writable binary device. `QPageSize` covers common ISO,
  JIS, and North American formats plus user-supplied dimensions.

## Settings and files

`QSettings.NativeFormat` uses JSON on each platform. INI files support
grouping and escaping, with Kite-specific typed values. Review existing
settings before reuse. The full Qt QVariant INI codec and system and
organization fallback chain are unavailable. Updates merge in one process
and use atomic replacement. Independent writers can race.

`QDir`, `QFileInfo`, and `QStandardPaths` cover common local filesystem
operations. File timestamps are Python datetimes. `QFileSystemModel`
loads descendants on demand, caches synchronous listings, and has no
filesystem watcher.

## Unsupported modules

KiteUI does not provide QtNetwork, QtMultimedia, QtWebEngine (including
QtWebEngineWidgets), QtQml, QtQuick, or QtOpenGL. QtPrintSupport,
including QPrinter, QPicture recording, and OpenGL widgets are unavailable. Code written for a Qt binary ABI,
generated UI tooling, or platform-native Qt classes needs separate work.

## Porting scanner

```sh
python -m kiteui.port path/to/program.py
python -m kiteui.port path/to/package/
```

The scanner reads Python syntax and prints one-line import rewrites and
the unavailable explicit imports or qualified names it sees. It handles
module aliases and scans subdirectories. The input code is never
executed. The scan checks top-level public names. Check method-level
differences in the coverage table and test your application. Replace
wildcard imports with explicit names for a complete check. With one
wildcard source, the scanner checks unbound Qt-style identifiers against
that module. Dynamic
imports, aliases assigned at runtime, and dependencies supplied by
other modules are outside the static scan.
