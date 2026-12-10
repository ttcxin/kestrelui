# PyQt5 compatibility corpus

The corpus in `tests/compat/apps/` contains 21 independently written,
standalone PyQt5 applications. The [test harness](../tests/compat/test_corpus.py)
ran each original via
`python -m kestrelui.run APP --frames 3`, copied the corpus, ran
`python -m kestrelui.port --write COPY`, and executed each rewritten script
directly with the same arguments. Both routes used KestrelUI's offscreen
platform with animations disabled. Each script asserts an observable outcome
from a scripted workflow. The rewrite reported zero unsupported names, and
a subsequent `port --check` exited 0.

| App | Exercised workflow | Runtime alias | Rewritten |
| --- | --- | --- | --- |
| Address clipboard | Copy and paste addresses, then check an in-window notification | Pass | Pass |
| Batch checksum | Start a QThread worker, collect queued digests, and verify progress and completion | Pass | Pass |
| Booking form | Open a modal reservation, correct an intermediate integer, and accept through the button box | Pass | Pass |
| Brief editor | Select text and apply bold, italic, and accent color with toolbar actions | Pass | Pass |
| Configuration editor | Type a setting into QPlainTextEdit and inspect its syntax highlight range | Pass | Pass |
| Cue history | Add, undo, and redo cues and check the animated marker's final position | Pass | Pass |
| Dispatch desk | Queue a job with Ctrl+Return, complete it, and hide a notes dock | Pass | Pass |
| Document preview | Select a text file through a non-native QFileDialog and load it into a splitter pane | Pass | Pass |
| Export wizard | Navigate stacked pages, preserve options on backtracking, and finish | Pass | Pass |
| Floor plan | Add a graphics item with a shortcut, select it on the canvas, and delete it | Pass | Pass |
| Inspection counter | Auto-connect a hand-written Designer-style UI and increment independent counters | Pass | Pass |
| Packing board | Drag an item between lists, verify a move, then reset both columns | Pass | Pass |
| Path sketch | Draw with mouse input and QPainter, switch ink, and clear the canvas | Pass | Pass |
| Project browser | Filter real files in a QTreeWidget and show the selected file's path | Pass | Pass |
| Route confirmation | Accept a QCompleter suggestion and exercise both QMessageBox responses | Pass | Pass |
| Shift clock | Measure elapsed time, pause the clock, and reset | Pass | Pass |
| Stock ledger | Filter and sort a table through QSortFilterProxyModel | Pass | Pass |
| Studio theme | Switch a local stylesheet profile and commit an edited workspace label | Pass | Pass |
| SVG catalog | Select and render different SVG documents and check their intrinsic dimensions | Pass | Pass |
| Word audit | Use a shared QRunnable pool and count completed work in QProgressDialog | Pass | Pass |
| Workspace preferences | Change tabs and persist settings, then read them from a fresh QSettings instance | Pass | Pass |

## Incompatibilities found and fixed

| Finding | KestrelUI change and regression coverage |
| --- | --- |
| Path Sketch's `self.palette` field could shadow QWidget's palette method during normal painting. Designer-style names such as `font`, `layout`, `update`, `show`, and `hide` could also intercept internal calls. | Reused the widget dispatch changes from P10-UIC commit `9b34461`, adapted its overlapping application and scroll-area hunks, and extended class-level dispatch to style options, painter backgrounds and fonts, stylesheet appearance resolution, and QDialog completion. Path Sketch retains its original field. [Widget dispatch regressions](../tests/widgets/kernel/test_method_shadowing.py) |
| Project Browser's `children(path)` helper collided with QObject's owned-child traversal at deferred destruction. | Internal ownership operations call the base QObject implementation. [Class and instance shadowing regressions](../tests/core/test_signals.py) |
| Dispatch Desk's Ctrl+Return action never fired while its line edit had focus. | QLineEdit reserves unmodified Return and Enter for submission while leaving modified action chords available. [Return shortcut regressions](../tests/widgets/inputs/test_lineedit.py) |
| Booking Form discarded intermediate integer text above the upper bound, turning a typed `19` into a valid `1`. | QLineEdit keeps the validator's intermediate edit, prevents submission, and allows the user to correct it. [Integer editing regressions](../tests/widgets/inputs/test_lineedit.py) |
| Configuration Editor could see highlighted text on screen, but the block's public layout omitted the highlight ranges. | QTextLayout now includes display ranges assigned by QSyntaxHighlighter. [Block layout regression](../tests/gui/textdocument/test_document.py) |
| Compatibility QTest key input went to the current focus widget even when a different target was supplied. | `kestrelui.QtTest.QTest` injects keyboard input for the supplied widget while preserving active popup routing for QCompleter. `kestrelui.test.QTest` retains focus-based platform testing semantics. [Targeting regression](../tests/widgets/kernel/test_method_shadowing.py) · [Completion popup regression](../tests/widgets/inputs/test_lineedit.py) |

## Reproduce

```sh
env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEODRIVER=offscreen \
    KESTRELUI_ANIMATIONS=0 PYTHONPATH=src python -m pytest tests/compat
```

OpenGL, QML, Qt Multimedia, and Qt WebEngine are outside this corpus. The
[coverage table](API_COVERAGE.md) describes the toolkit's available API and
known gaps. Runs verified Linux headless behavior. The corpus contains no
external app code and requires no extra dependencies or PyQt5 installation.

## Advanced corpus

The 28 standalone applications in `tests/compat/apps2/` exercise
subclass overrides and other PyQt5 extension points. The
[advanced harness](../tests/compat/test_corpus2.py) runs each application
via the runtime alias and via a clean, rewritten copy. Each route runs at
DPR 1, 1.25, 1.5, 1.75, 2, and 3 with animations disabled. The port checker
reports zero unsupported imports and verifies the rewrite is idempotent.

| App | Scripted workflow | Runtime alias | Rewritten |
| --- | --- | --- | --- |
| Accent rules | Install a proxy style, override metrics and hints, and render button, branch and focus primitives | Pass | Pass |
| Accession wizard | Reject an invalid field and read the corrected value on the confirmation page | Pass | Pass |
| Beacon export | Animate a graphics object and render the scene to a PDF printer | Pass | Pass |
| Capacity flow | Reflow custom layout items, remove a spacer, and click a wrapped reservation | Pass | Pass |
| Cargo manifest | Drag a container to a different tree branch through a custom MIME model and preserve its persistent index | Pass | Pass |
| Channel console | Use style-painted combo and button subclasses to route an input | Pass | Pass |
| Delivery signals | Use an overload, mapper, named signal, partial, captured lambda and dynamic property, then disconnect one receiver | Pass | Pass |
| Dock command | Switch exclusive actions, restore tabified docks, and select an overflowed toolbar action | Pass | Pass |
| Editor inspector | Remap a key globally, inspect child hover, and filter wheel, tooltip, polish and layout events | Pass | Pass |
| Field report | Build frames, tables, lists and formatted paragraphs with a cursor and round-trip an HTML fragment | Pass | Pass |
| Forecast header | Click a section and verify its custom style-painted review mark | Pass | Pass |
| Gate notices | Build and install a QM catalog, switch layout direction, format German values and sort gate numbers | Pass | Pass |
| Label workshop | Accept custom ink, typeface, text and integer input through non-native dialogs | Pass | Pass |
| Level indicator | Animate a notified property and observe deferred object destruction | Pass | Pass |
| Loading queue | Submit two jobs to a mutex- and condition-protected consumer | Pass | Pass |
| Message queue | Reserve a shortcut in an event override and verify immediate and posted custom-event ordering | Pass | Pass |
| Monitor wall | Tile MDI subwindows and adjust an LCD readout with a dial | Pass | Pass |
| Patrol signoff | Edit an in-cell button and a checkable cell through row and column delegates | Pass | Pass |
| Rail canvas | Rubber-band select custom shapes, snap positions, detect collision and render an image | Pass | Pass |
| Raster badges | Swap physical-density artwork in a fixed logical footprint and enumerate icon sizes | Pass | Pass |
| Recipe editor | Verify multi-line highlighter states and a current-line extra selection | Pass | Pass |
| Seed bank | Fetch a lazy tree branch, update tri-state checks and retain a persistent index during a reorder | Pass | Pass |
| Shift reservation | Inspect a formatted calendar day and adjust an hour section independently | Pass | Pass |
| Species notes | Complete a word in a text editor while preserving the surrounding note | Pass | Pass |
| Supply budget | Open a custom spin editor, check its geometry and commit a new model value | Pass | Pass |
| Survey zoom | Keep the surveyed scene point under the mouse while zooming and reset the transform | Pass | Pass |
| Telemetry worker | Invoke a timer-equipped worker via a queued call and collect a blocking slot return | Pass | Pass |
| Tuning board | Paint native-style tabs and a slider and resolve the handle where it overlaps the groove | Pass | Pass |

### Advanced incompatibilities fixed

| Finding | KestrelUI change and regression coverage |
| --- | --- |
| A model's required `parent(index)` callback intercepted QObject ownership and thread migration. | Internal ownership uses the QObject implementation directly. [Core regressions](../tests/core/test_p11_compat2.py) |
| A custom layout's `addItem`, `itemAt`, and `count` overrides kept its widgets outside host ownership and geometry management. | Base layout operations honor virtual item storage, register late and pre-existing widgets, and use the subclass height for width as its minimum fallback. [Widget regressions](../tests/widgets/test_p11_compat2.py) |
| Lazy tree branches ignored Plus and Minus. Model-defined MIME could be rejected or bypassed during an internal move. | Tree navigation expands and collapses through the normal view path. Internal moves can use the model's MIME handler, with removal suppressed if it already moved the source rows. [Widget regressions](../tests/widgets/test_p11_compat2.py) |
| Header drawing bypassed `paintSection`, and the groove won a slider hit that overlapped the handle. | Header drawing uses the section virtual and exposes `initStyleOption`. The slider handle takes priority over the groove. [Widget regressions](../tests/widgets/test_p11_compat2.py) |
| A completer discarded explicit popup selection and assigned the entire text of a rich editor. | Keyboard acceptance uses the popup's current index, and custom editors control completion insertion through `activated`. [Widget regressions](../tests/widgets/test_p11_compat2.py) |
| The font chooser lacked the non-native option and reusable input dialogs lacked value editors and selection signals. | Added font chooser flags and text, integer and decimal input modes with independent retained values. [Widget regressions](../tests/widgets/test_p11_compat2.py) |
| A valid binary catalog could not be loaded. | `QTranslator` loads QM records retaining their source and context. [Core regressions](../tests/core/test_p11_compat2.py) |
| A process-wide display scale had no effect offscreen, and icon enumeration collapsed physical variants into a single size. | Offscreen startup honors `QT_SCALE_FACTOR`, and icon enumeration reports distinct raster sizes. [GUI regressions](../tests/gui/test_p11_compat2.py) |

The advanced corpus uses Qt-facing imports throughout and depends only on
the Python standard library and the toolkit under test. Linux headless
verification covers both migration routes. Native-window events, platform
styles, system tray integration and native chooser backends retain the
limits in the [migration guide](MIGRATING_FROM_PYQT5.md).

## Third-party ecosystem

Linux CPython 3.12 tests used the installed libraries with the
`kestrelui.compat.install(qtpy=False)` alias. QtPy selected PyQt5 with
`QT_API=pyqt5`. The binary wheels were installed in a dedicated test
environment. [Versions, licenses, and known gaps](ECOSYSTEM.md)

| Library | Alias result | Workflow |
| --- | --- | --- |
| Matplotlib 3.11.2 | Pass | QtAgg and Qt5Agg canvas, toolbar and options, pointer and wheel input, HiDPI rendering, PNG and 30 blitted animation frames |
| pyqtgraph 0.14.0 | Pass | 100,000-point curve, image and multi-plot widgets, pan and zoom, line dragging, parameters and image export |
| QDarkStyle 3.2.3 | Pass with documented stylesheet drops | Both palettes, compiled resources and showcase rendering |
| QtAwesome 1.4.2 | Pass | Icon font, custom icon engine, IconWidget and Spin |
| QtPy 2.4.3 | Pass | Modules, signals and slots, and non-native file selection |
