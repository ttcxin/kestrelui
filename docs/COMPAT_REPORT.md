# PyQt5 compatibility corpus

The corpus in `tests/compat/apps/` contains 21 independently written,
standalone PyQt5 applications. The [test harness](../tests/compat/test_corpus.py)
ran each original via
`python -m kiteui.run APP --frames 3`, copied the corpus, ran
`python -m kiteui.port --write COPY`, and executed each rewritten script
directly with the same arguments. Both routes used KiteUI's offscreen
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

| Finding | KiteUI change and regression coverage |
| --- | --- |
| Path Sketch's `self.palette` field could shadow QWidget's palette method during normal painting. Designer-style names such as `font`, `layout`, `update`, `show`, and `hide` could also intercept internal calls. | Reused the widget dispatch changes from P10-UIC commit `9b34461`, adapted its overlapping application and scroll-area hunks, and extended class-level dispatch to style options, painter backgrounds and fonts, stylesheet appearance resolution, and QDialog completion. Path Sketch retains its original field. [Widget dispatch regressions](../tests/widgets/kernel/test_method_shadowing.py) |
| Project Browser's `children(path)` helper collided with QObject's owned-child traversal at deferred destruction. | Internal ownership operations call the base QObject implementation. [Class and instance shadowing regressions](../tests/core/test_signals.py) |
| Dispatch Desk's Ctrl+Return action never fired while its line edit had focus. | QLineEdit reserves unmodified Return and Enter for submission while leaving modified action chords available. [Return shortcut regressions](../tests/widgets/inputs/test_lineedit.py) |
| Booking Form discarded intermediate integer text above the upper bound, turning a typed `19` into a valid `1`. | QLineEdit keeps the validator's intermediate edit, prevents submission, and allows the user to correct it. [Integer editing regressions](../tests/widgets/inputs/test_lineedit.py) |
| Configuration Editor could see highlighted text on screen, but the block's public layout omitted the highlight ranges. | QTextLayout now includes display ranges assigned by QSyntaxHighlighter. [Block layout regression](../tests/gui/textdocument/test_document.py) |
| Compatibility QTest key input went to the current focus widget even when a different target was supplied. | `kiteui.QtTest.QTest` injects keyboard input for the supplied widget while preserving active popup routing for QCompleter. `kiteui.test.QTest` retains focus-based platform testing semantics. [Targeting regression](../tests/widgets/kernel/test_method_shadowing.py) · [Completion popup regression](../tests/widgets/inputs/test_lineedit.py) |

## Reproduce

```sh
env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEODRIVER=offscreen \
    KITEUI_ANIMATIONS=0 PYTHONPATH=src python -m pytest tests/compat
```

OpenGL, QML, Qt Multimedia, and Qt WebEngine are outside this corpus. The
[coverage table](API_COVERAGE.md) describes the toolkit's available API and
known gaps. Runs verified Linux headless behavior. The corpus contains no
external app code and requires no extra dependencies or PyQt5 installation.
