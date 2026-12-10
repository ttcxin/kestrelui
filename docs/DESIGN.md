# KestrelUI design

KestrelUI is a GUI toolkit for Python, written from scratch and released under the MIT license. Its public API follows PyQt5 (class names, method names, signals and slots, enum names and values), so existing PyQt5 code can move over with little more than changed imports. It shares no code with Qt or PyQt.

This document is the source of truth for architecture and conventions. Every task brief refers to it.

---

## 1. Goals and non-goals

**Goals**
- Use PyQt5-style APIs for the parts people actually use: `QObject`, signals and slots, `QTimer`, the event loop, geometry types, `QPainter`, `QWidget`, the layouts, the common widgets, `QMainWindow`, menus, dialogs and the `Qt.*` enums.
- Keep shipped dependencies permissively licensed (MIT, BSD, zlib, Apache-2.0 or similar). The sole exception is for GCC runtime libraries supplied by upstream binary wheels under `GPL-3.0-or-later WITH GCC-exception-3.1`, including the libgfortran routines in NumPy's OpenBLAS and libgcc_s, libstdc++ and libquadmath where bundled under those terms. The owner approved [Option A on 2026-12-09](LICENSE_OPTIONS.md#decision). Plain GPL, LGPL and AGPL are forbidden in the shipped dependency tree. Any other licence exception requires a new owner decision. Use the permissive option for dual-licensed components (FTL for FreeType). OS-provided libraries are outside the shipped dependency tree.
- Draw the UI ourselves, so it looks and behaves the same on Windows, macOS and Linux.
- Do the things people expect of a real toolkit: HiDPI, Chinese/Japanese/Korean input through IME preedit, complex text (CJK, RTL, emoji fallback), keyboard focus and Tab navigation, the clipboard, and repaints limited to the dirty region.
- Expose widgets and application events to Linux assistive technology through AT-SPI2.
- Test the whole toolkit headless and deterministically.

**Non-goals for now:** QML, the WebEngine module, the multimedia module, and binary or ABI compatibility with Qt.

## 2. License and clean-room rules (mandatory for every contributor and every agent)

1. **Never copy** source code, comments, docs text, examples, icons or other assets from Qt, PyQt5, PySide or any GPL/LGPL project. Do not open their source files to "check how they did it".
2. Allowed reference material: public API **names, signatures, enum numeric values and documented behaviour**. These are API facts that make migration possible. Write all implementation code and docstrings in your own words.
3. The project name and package names must not contain "Qt" or "PyQt". Class names keep the `Q` prefix (`QWidget`), and the enum namespace is `Qt`, because these are API identifiers needed for compatibility.
4. Before adding a new runtime dependency, check its license and the licenses of every native library inside its wheels against the shipped-dependency rule in §1. Record it in §4.

## 3. Package layout and layering

```
src/kestrelui/
  core/        object model, signals, events, event loop, timers, threads, geometry, Qt enums   (no deps)
  platform/    OS windows, input, clipboard, cursors, IME, DPI                                  (ctypes → SDL2)
    base.py      abstract PlatformIntegration / PlatformWindow + raw event dataclasses
    offscreen.py in-process platform used by tests (no OS window)
    sdl2/        our own ctypes binding to SDL2 + the SDL backend
  gui/         QColor, QFont, QPen, QBrush, QPainter, QPainterPath, QTransform, QImage/QPixmap,
               QFontMetrics, text layout, QPalette, QKeySequence, QCursor, input events        (skia-python)
  network/    IP and local sockets, TLS and HTTP over Python’s standard library
  widgets/     QApplication, QWidget, layouts, controls, QMainWindow, menus, dialogs, style
```

Dependency direction: `widgets → gui → core` and `widgets → platform`. `platform` must not import `gui` or `widgets`. The optional AT-SPI transport uses core socket notifiers and receives the accessibility model from the application. The network layer depends on
core for socket readiness, device buffering, timers and event delivery.

Users import from `kestrelui.core`, `kestrelui.gui` and `kestrelui.widgets`. Whether to add `QtCore`/`QtGui`/`QtWidgets`-named alias modules for drop-in migration is still open; we will decide once the widgets phase is stable.

## 4. Dependencies (all permissive)

| Dependency | License | Role |
|---|---|---|
| skia-python (Skia, FreeType, fontconfig, libpng bundled) | BSD-3 / FTL / MIT-style / libpng | 2D rendering, text shaping and paragraph layout (`skia.textlayout`) |
| jeepney (optional Linux extra) | MIT | Pure-Python D-Bus transport for AT-SPI2 |
| SDL2 shared library (loaded with ctypes; **not** pysdl2 or pysdl2-dll) | zlib | windows, input, IME, clipboard, cursors |

Notes:
- `pysdl2-dll` is not used. Its wheels also bundle SDL2_mixer and its codecs (libxmp, libgme and others), some of which are LGPL. Release wheels will ship a libSDL2 built by us that contains SDL core only. During development the system `libSDL2-2.0.so.0` (2.32 here) is used. The minimum supported SDL version is 2.24.
- SDL library lookup order: `$KESTRELUI_SDL2_LIBRARY`, then `kestrelui/platform/sdl2/lib/` (future bundled), then the platform default names (`libSDL2-2.0.so.0`, `SDL2.dll`, `libSDL2-2.0.0.dylib`) via `ctypes.util.find_library`.

The network layer uses Python’s standard-library `ssl` module. OpenSSL 3.x is
provided by the system Python environment under Apache-2.0. KestrelUI does not
bundle the library. See [Networking](NETWORK.md).

## 5. Core semantics (`kestrelui.core`)

### 5.1 API style
- Public methods are camelCase, as in Qt (`setObjectName`, `objectName`). Getters take no `get` prefix. Internal helpers are `_snake_case`.
- `exec()` and `exec_()` both exist. `pyqtSignal`/`pyqtSlot`/`pyqtProperty` are aliases of `Signal`/`Slot`/`Property`.
- Enums are `enum.IntEnum`/`enum.IntFlag` with **PyQt5 numeric values**. The scoped form (`Qt.AlignmentFlag.AlignLeft`) and the flat form (`Qt.AlignLeft`) both work. Flags combine with `|` and compare with ints.
- Hot objects (value types, events, connections) use `__slots__`.

### 5.2 Value types
`QPoint`, `QPointF`, `QSize`, `QSizeF`, `QRect`, `QRectF`, `QMargins`, `QMarginsF`, `QLine`, `QLineF`. They are mutable and compare by value. Getters such as `widget.geometry()` always return a **copy**. `QRect` follows Qt's integer convention: `right() == left() + width() - 1`. `QRectF` does not.

### 5.3 QObject
- **Parent/child tree.** A parent holds strong references to its children; a child holds a weak reference to its parent. Children are destroyed with the parent. `ChildAdded`/`ChildRemoved` events are sent to the parent.
- `objectName`, `findChild`/`findChildren` (by type, name or regex; recursive by default), `setProperty`/`property` (dynamic properties, which send `DynamicPropertyChange`), `blockSignals`, `signalsBlocked`, `installEventFilter`/`removeEventFilter`, `event()`, `eventFilter()`, `timerEvent()`, `childEvent()`, `customEvent()`, `startTimer`/`killTimer`, `sender()`, `thread()`, `moveToThread()`, `deleteLater()`, `destroyed` signal and `objectNameChanged` signal.
- **Deletion.** `deleteLater()` posts a `DeferredDelete` event. When it is processed, the object runs the same steps as an explicit destroy: emit `destroyed`, destroy children, disconnect every connection to and from the object, detach from its parent, and mark the object deleted. `kestrelui.core.isDeleted(obj)` reports that state. Calling methods on a deleted object raises `RuntimeError("wrapped object has been deleted")`, at least for the commonly used methods.
- **Garbage collection.** QObject has no `__del__`. GC-triggered cleanup never takes locks, posts events, emits signals or runs slots: weakref callbacks only mark connections dead, and `emit()` prunes them later under its lock. `destroyed` is emitted only on explicit destruction (`deleteLater`, a parent's destruction cascade, `kestrelui.core.delete(obj)`, which is the analogue of `sip.delete`), never on garbage collection. This is a deliberate deviation from PyQt: finalizers running at arbitrary points caused deadlocks with the event queue lock. Consequently, a parent that is merely garbage-collected does not destroy its children: a child the program still references stays alive with `parent()` returning None. Ownership cascades only through explicit destruction. Top-level widgets are kept alive by the application while shown, so this matters only for non-widget QObject trees.

### 5.4 Signals and slots
- `Signal(*types, name=None, arguments=None)` is a class-attribute descriptor. Overloads are declared as `Signal([int], [str])`, and `sig[str]` selects one; the first overload is the default.
- `connect(slot, type=Qt.AutoConnection)` accepts a callable or another bound signal and returns a `Connection` handle. `disconnect()` takes no argument, a slot, or a handle. Disconnecting something that was never connected raises `TypeError`, as in PyQt5.
- **Argument count.** At connect time, `inspect.signature` decides how many positional arguments the slot accepts, and emit passes only that many. PyQt5 retries a call after a `TypeError`; we do not, because that would hide real errors. If the signature cannot be inspected (a builtin), all arguments are passed.
- **Receiver lifetime.** A bound method of a QObject is stored as a weak method, and its connection is removed automatically when that object is destroyed. Plain functions and lambdas are held strongly.
- **Connection types:** `AutoConnection`, `DirectConnection`, `QueuedConnection`, `BlockingQueuedConnection`, and the `UniqueConnection` flag.
  - "Auto" means direct when the receiver lives in the current thread, and queued otherwise.
  - A queued call posts a `MetaCall` event to the receiver's thread. Arguments are passed as they are, without copying.
  - For a plain function with no receiver, the target thread is the thread that called `connect`.
- **Exceptions in slots.** Emit always goes on to the remaining slots. The exception goes to `sys.excepthook`, the same thing PyQt5 does by default.
- `emit` must be cheap. Budget: 100 000 emits to one direct Python slot take ≤ 0.5 s on the dev machine.

### 5.5 Events and the event loop
- `QEvent(type)` has `type()`, `accept()`, `ignore()`, `isAccepted()`, `spontaneous()` and `registerEventType()`. `QEvent.Type` uses Qt's numeric values.
- `QCoreApplication.sendEvent` delivers synchronously: application-level event filters first, then the receiver's filters in reverse order of installation, then `receiver.event()`. `postEvent(receiver, event, priority)` queues the event on the receiver's thread.
- Each thread has `ThreadData`: a posted-event queue, a timer list, a loop-level counter, and an **event dispatcher**:
  ```python
  class AbstractEventDispatcher:
      def processNative(self, timeout: float | None) -> bool  # wait ≤ timeout s (None = forever, 0 = poll) for native events, deliver them, return True if any
      def wakeUp(self) -> None                                 # thread-safe; makes a blocked processNative return promptly
  ```
  `core` provides `SimpleEventDispatcher`, with no native events, using `threading.Condition`. In the widgets phase, `QApplication` installs an SDL-backed dispatcher for the main thread.
- **One loop iteration:**
  1. Deliver the posted events snapshot by priority, then FIFO. Events posted while this runs go to the next iteration.
  2. Fire due timers.
  3. Compute the timeout: 0 if any posted events are pending; otherwise the time until the next timer deadline; `None` if there are no timers.
  4. Call `dispatcher.processNative(timeout)`.
- `QEventLoop.exec()`/`exit(code)`/`processEvents(flags)` can nest (modal dialogs use this). `QCoreApplication.exec()`, `exit()`, `quit()` and `aboutToQuit`.
- Timers use `time.monotonic()`. `QTimer` provides `start([ms])`, `stop`, `setInterval`, `interval`, `setSingleShot`, `isSingleShot`, `isActive`, `remainingTime`, `timeout`, and the static `singleShot(ms, callable_or_signal)`. There is also `QElapsedTimer`. `QObject.startTimer` delivers `QTimerEvent`.
- Threads: `QThread` (`run`, `start`, `wait`, `quit`, `exit`, `isRunning`, `isFinished`, `started`/`finished`, `currentThread`, and its own event loop in `exec()`). Thin `QMutex`/`QMutexLocker`/`QWaitCondition` wrappers sit over `threading`.

## 6. Platform layer (`kestrelui.platform`)

### 6.1 Interfaces (exact contract between platform and widgets)
```python
class PlatformIntegration(ABC):
    name: str
    def waitEvents(self, timeout: float | None) -> list[RawEvent]   # None = block, 0 = poll; returns all pending events
    def wakeUp(self) -> None                                        # thread-safe
    def createWindow(self, kind: WindowKind, title: str, x: int | None, y: int | None, w: int, h: int, flags: WindowFlags) -> PlatformWindow   # logical units, created hidden
    def screens(self) -> list[ScreenInfo]                           # geometry + available geometry (logical), dpr, refresh rate, name
    def clipboardText(self) -> str
    def setClipboardText(self, text: str) -> None
    def setCursor(self, shape: int) -> None                         # Qt.CursorShape value
    def startTextInput(self) -> None
    def stopTextInput(self) -> None
    def setTextInputRect(self, window_id: int, x: int, y: int, w: int, h: int) -> None   # logical, where IME candidate list should appear
    def mouseButtonsAndPosition(self) -> tuple[int, float, float]   # global logical
    def shutdown(self) -> None

class PlatformWindow(ABC):
    id: int
    def setTitle(...); def setGeometry(x, y, w, h); def geometry() -> (x, y, w, h)   # logical
    def setVisible(bool); def raise_(); def activate(); def setMinimumSize(w, h); def setMaximumSize(w, h)
    def setOpacity(float); def setModalFor(parent: PlatformWindow | None); def setWindowState(int)  # Qt.WindowState
    def devicePixelRatio(self) -> float                            # physical px / logical unit
    def backingStore(self) -> skia.Surface                         # physical-pixel BGRA8888 premul raster surface, recreated on size/dpr change
    def flush(self, dirty: list[tuple[int, int, int, int]] | None)  # physical px; None = whole window
    def destroy(self)
```
`WindowKind`: `NORMAL`, `DIALOG`, `POPUP` (menus, combo drop-downs: borderless, no taskbar entry, on top), `TOOLTIP`. `WindowFlags` (an IntFlag): `FRAMELESS`, `RESIZABLE`, `STAYS_ON_TOP`, `SKIP_TASKBAR`, `TRANSPARENT`.

### 6.2 Raw events
Raw events are frozen, slotted dataclasses carrying ints and floats only:
- `WindowEvent(window_id, kind, data)`. The kinds are `SHOWN`, `HIDDEN`, `EXPOSED`, `MOVED`, `RESIZED`, `CLOSE_REQUESTED`, `FOCUS_IN`, `FOCUS_OUT`, `ENTER`, `LEAVE`, `DPR_CHANGED`, `MINIMIZED`, `MAXIMIZED` and `RESTORED`.
- `MouseButtonEvent(window_id, x, y, button, pressed, clicks, buttons, modifiers)`
- `MouseMoveEvent(window_id, x, y, buttons, modifiers)`
- `WheelEvent(window_id, x, y, dx, dy, precise, inverted, modifiers)`. Steps are notches, with fractions allowed.
- `KeyEvent(window_id, key, scancode, pressed, repeat, modifiers)`. `key` holds a `Qt.Key` value.
- `TextInputEvent(window_id, text)`: committed text.
- `TextEditingEvent(window_id, preedit, cursor, selection_length)`: IME preedit.
- `QuitRequestedEvent()`, `ScreensChangedEvent()`, `ClipboardChangedEvent()` and `WakeUpEvent()`.

Coordinates are window-relative and in logical units (floats). `button` and `buttons` use `Qt.MouseButton` values (Left=1, Right=2, Middle=4, Back=8, Forward=16), and `modifiers` uses `Qt.KeyboardModifier` values. On macOS, Command maps to `ControlModifier` and Control maps to `MetaModifier`, which is Qt's default.

### 6.3 SDL2 backend rules
- The ctypes binding is our own and binds only what we use. The `SDL_Event` union must be exactly 56 bytes, and struct layouts must be verified against `ctypes.sizeof`.
- Hints: High-DPI awareness is set on Windows (`SDL_HINT_WINDOWS_DPI_AWARENESS=permonitorv2`) and windows are created with `SDL_WINDOW_ALLOW_HIGHDPI`. Click-through on focus is enabled. Extended IME text is turned on (`SDL_HINT_IME_SUPPORT_EXTENDED_TEXT`) and the OS draws the candidate window (`SDL_HINT_IME_SHOW_UI`). Text input is **stopped** at startup.
- Presenting a frame: each window has an `SDL_Renderer` (accelerated by default, software when `KESTRELUI_SDL_RENDERER=software`) and a streaming `ARGB8888` texture at physical size. That texture matches Skia's `BGRA_8888` premultiplied layout on little-endian machines. On flush, only the dirty rects are copied, and vsync is off. OpenGL content is first read back and painted into this same raster store.
- `wakeUp` uses `SDL_PushEvent` with an event type registered by `SDL_RegisterEvents`.
- Mouse capture (`SDL_CaptureMouse`) is on while any button is held, so drags keep working outside the window.
- Known limitation: on Windows and macOS, SDL2 blocks inside the OS live-resize loop. An event watch for repainting during live resize is planned later.

### 6.4 Offscreen backend
An in-process platform with no OS involvement. Tests use it for everything above the platform layer. It provides:
- a configurable DPR and screen size
- `inject(raw_event)` to queue input
- `window.grab()`, which returns the `skia.Image` from the last flush
- `flushCount` for checking how often a window was repainted
- deterministic behaviour, with no wall-clock dependence beyond timers

## 7. Text engine (`kestrelui.gui.text`) — our own
skia-python's `textlayout.Paragraph` binding has no hit-testing / range-rect / line-metrics API, and skia-python has no SkShaper,
so it cannot back text editing. KestrelUI therefore owns the text engine (verified by spike 2026-12-09):
1. **Itemize**: split text into runs by (a) bidi level — our own UAX #9 implementation using `unicodedata.bidirectional`
   (paragraph level from first strong char or explicit direction), (b) font: primary family list from `QFont`, then per-character
   fallback via `skia.FontMgr.matchFamilyStyleCharacter(family, style, [locale, "und-Zsye"], codepoint)` (locale from
   `QLocale`/app setting so CJK picks SC/TC/JP/KR correctly; emoji resolve to the colour emoji font). Keep combining marks,
   variation selectors and ZWJ sequences in the run of their base character.
2. **Shape** each run with HarfBuzz: `hb.Face.create_for_tables(cb)` whose callback returns `bytes(typeface.copyTableData(tag))`.
   **The returned table bytes MUST be cached and kept alive as long as the hb.Face** (otherwise HarfBuzz reads freed memory → segfault).
   One `hb.Font` per (typeface, size) with `hb.Font.scale` set; cache faces per `typeface.uniqueID()`.
3. **Line break**: break opportunities = simplified UAX #14 (spaces/hyphens, between ideographs/kana, around emoji, never before
   closing punctuation like `，。」）`); hard breaks on `\n`/`\u2029`; wrap modes NoWrap / WordWrap / WrapAnywhere / WrapAtWordBoundaryOrAnywhere.
4. **Reorder** runs per line by resolved levels (UAX #9 L2).
5. **Draw** with `skia.TextBlobBuilder.allocRunPos(font, glyph_ids, positions)` and `canvas.drawTextBlob`.
6. **Queries** (all indices are Python `str` code-point indices, NOT UTF-16): `cursorToX`, `xToCursor` (hit test), `lineForCursor`,
   `selectionRects(start, end)`, `nextCursorPosition`/`previousCursorPosition` (stop only at grapheme boundaries = HarfBuzz cluster
   starts merged with a stdlib-based extended-grapheme approximation), `nextWordBoundary`/`previousWordBoundary`, visual left/right
   movement in bidi text, `lineMetrics()` (ascent, descent, leading, baseline y, width, start/end index).
7. **Caches**: shaped-run LRU keyed by (text, font key, direction); `QFontMetrics.horizontalAdvance` for short single-line
   strings must hit the cache (budget: 10 000 cached `horizontalAdvance("Hello, 世界")` ≤ 50 ms; uncached first shape of a 20-char
   string ≤ 1 ms after warm-up).

## 8. Rendering pipeline (planned for the widgets phase)
Each top-level `QWidget` owns a `PlatformWindow` and draws into its backing store.

1. `update(rect)` merges the rect into the window's dirty region and posts a single `UpdateRequest`.
2. Painting walks the widget tree in z-order (children above parents, later siblings on top). For each visible widget that intersects the dirty region, it sets the canvas to translate to the widget, clip to the intersection, and scale by DPR. It then fills the background when `autoFillBackground` is set and calls `paintEvent` with a `QPainter` on the Skia canvas.
3. `flush(dirty_rects)` sends the result to the screen.

Widgets do not get native child windows. Raster painting uses logical
coordinates and applies DPR in the painter setup. GL widgets and windows
render into a separate physical-pixel framebuffer, read it into a QImage,
and composite that image through the raster painter. The GL context uses
a hidden SDL drawable or Linux EGL pbuffer. See [OPENGL.md](OPENGL.md).

## 9. Look and feel
Full visual spec: [STYLE.md](STYLE.md) (tokens, metrics, per-control anatomy). It overrides anything below if they differ.
KestrelUI ships one built-in style of its own design, called **Kestrel**, with a light and a dark palette. It has clear focus rings, an 8-px spacing grid, 6-px corner radii, a subtle elevation for popups, and a system UI font with CJK fallback. Drawing goes through `QStyle`-like primitives, so a QSS subset can be added later. The style must **not** imitate the visuals of Qt's Fusion style or of any OS.

## 10. Testing
- `pytest`, run headless. **Tests must never open a window on the developer's desktop.** `tests/conftest.py` forces `SDL_VIDEODRIVER=offscreen` and unsets `DISPLAY`/`WAYLAND_DISPLAY` for SDL tests. Higher layers use the offscreen platform.
- Pixel tests compare against reference PNGs with a per-channel tolerance and save a diff image to `tests/_output/` on failure. Update a reference image only deliberately.
- Every public behaviour gets a test. Timing tests use generous bounds so they are not flaky.
- `examples/` holds interactive demos that only a human runs.

## 11. Roadmap
| Phase | Content |
|---|---|
| P1-core | §5 complete with tests |
| P1-platform | §6 complete: SDL2 ctypes binding and backend, offscreen backend, platform demo |
| P2-gui | colours, fonts, `QPainter` over Skia, paths, transforms, regions, images, palette (P2-paint); text engine §7 + `QFont`/`QFontMetrics(F)`/`QTextLayout`-lite + `drawText` (P2-text); input event classes, key sequences (P2-events) |
| P3-widgets-base | `QApplication` (platform dispatcher, raw→Q event translation, focus, mouse grab, enter/leave, popups, double-click, shortcuts), `QWidget` (geometry, visibility, painting pipeline §7, size policies, cursors, IME), layouts (box, grid, form, stacked) |
| P4-controls | Kestrel style; `QLabel`, `QPushButton`, `QToolButton`, `QCheckBox`, `QRadioButton`/`QButtonGroup`, `QLineEdit` (selection, undo, clipboard, IME, validators), `QSlider`, `QProgressBar`, `QSpinBox`/`QDoubleSpinBox`, `QComboBox`, `QScrollBar`/`QScrollArea`, `QFrame`, `QGroupBox`, `QTabWidget`, `QStackedWidget`, `QToolTip` |
| P5-app | `QMainWindow` (menu bar, tool bar, status bar, central widget), `QMenu`/`QAction`, `QDialog`/`QMessageBox`/`QInputDialog`, `QTextEdit`/`QPlainTextEdit`, `QListWidget`/`QTreeWidget`/`QTableWidget` (item-based first; model/view after), file dialog (our own) |
| P6-release | bundled SDL-only wheels for Win, mac and Linux, docs site, migration guide, QSS subset, GPU path |

## 12. Accessibility

`QAccessible` maps a live QObject to an interface through installed factories or
the built-in widget adapters. Interfaces describe semantic roles, current state,
logical screen geometry, names, relations, children, and optional text, action,
value and table operations. The application owns the default root. An explicit
root can replace it. Widget interfaces hold weak references to their owners.

Painted controls provide semantic children for tabs, links, menu entries, combo
rows and calendar days. Item views reuse their viewport layout to enumerate
visible cells and headers. They construct interfaces on request, use persistent
model indexes for identity across structural edits, and invalidate them on reset.
Table interfaces also expose full logical dimensions and permit direct cell
lookup. Graphics views expose the view as a graphic.

Mutation paths emit accessibility events only while a bridge or in-process test
observer is attached. With accessibility inactive, normal editing, selection,
focus and paint paths allocate no accessibility events or interfaces. Text uses
the editor's code-point offsets and existing Unicode segmentation and layout.

The optional Linux bridge registers the application on the AT-SPI bus, translates
roles and states, and relays calls and events over D-Bus. Socket readiness is
delivered to the GUI event loop through `QSocketNotifier`. Only the GUI thread
queries or mutates widgets. See [Accessibility](ACCESSIBILITY.md) for activation,
platform status and documented limits.
