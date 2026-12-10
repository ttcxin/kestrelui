# Migrating from PyQt5

Change `PyQt5` to `kestrelui` in imports from `QtCore`, `QtGui`, `QtNetwork`, `QtPrintSupport`,
`QtSvg`, and `QtWidgets`. For example, `from PyQt5 import QtCore, QtWidgets` becomes
`from kestrelui import QtCore, QtWidgets`. The
[coverage table](API_COVERAGE.md) shows where each class belongs and which
classes have material limitations. The [six standalone examples](../examples/pyqt5_style)
use the shared API. See the [packaging guide](PACKAGING.md) to freeze
ported code or an unchanged app using aliases.

`pyqtSignal`, `pyqtSlot`, and `pyqtProperty` are aliases for KestrelUI's
descriptors and decorator. `pyqtBoundSignal` is the type of an instance's
bound signal. Implemented enum members are available as both
`Qt.AlignLeft` and `Qt.AlignmentFlag.AlignLeft`. Event-loop entry
points still accept `exec_()`. `PYQT_VERSION_STR` equals
`kestrelui.__version__`, including the `rc2` suffix in `0.1.0rc2`, even
when the runtime alias is active. The packed `PYQT_VERSION` carries the numeric
components `0.1.0` in the native namespace before installing the runtime alias.
Without the [runtime alias](#runtime-alias),
`QT_VERSION_STR`, `QT_VERSION`, `qVersion()`, and
`QLibraryInfo.version()` also report the KestrelUI version.

For Qt6 imports and version reporting, see
[Migrating from PyQt6 and PySide6](MIGRATING_FROM_PYQT6_PYSIDE6.md).

## What differs

### Core behavior

- Combining a scoped key and modifier now returns an integer-compatible
  `QKeyCombination`. Its packed value can still be used as a Qt5 key code.

- `QCoreApplication.libraryPaths()` manages compatibility search directories. KestrelUI's Python and platform integrations use their own loaders. Qt binary plugins require the Qt runtime.
- `QDate.startOfDay()` and `endOfDay()` use the host time-zone database and Python's supported date-time range. `QUrl.toAce()` and `fromAce()` use Python's IDNA codec.
- On Python 3.12 and later, the runtime alias reports the packed binding feature level 5.15.7 so consumers can select SIP primitive arrays. `sip.array` exposes writable packed doubles for `QPointF`, `QLineF`, `QRectF` and `QPainter.PixmapFragment`. Indexing and slicing return Python value snapshots. Native Qt object pointers remain unavailable.
- `QVariant` is an explicit compatibility wrapper. Settings, standard model roles and data streams return native Python or Kestrel values. Settings persistence supports the existing JSON-compatible value domain. Built-in conversions include tuple results for numeric accessors. `QMetaType.sizeOf` exposes nominal sizes for common types and uses a pointer-sized estimate for other registered values.
- `QRegularExpression` translates PCRE2 named groups and backreferences, literal spans,
  character escapes, Unicode 16 general categories and scripts, POSIX classes, and
  inline or scoped `i`, `m`, `s`, and `x` options to Python's regex engine.
  Atomic groups and possessive quantifiers use Python 3.11 semantics.
- Branch-reset groups, recursion and subroutine calls, conditionals on names or
  assertions, callouts, the `\G` anchor, and other PCRE2 verbs or inline options
  produce invalid expressions. Leading `(*UTF)` and `(*UCP)` are accepted as
  no-ops. Shorthand classes such as `\d` and `\w` use Python's Unicode rules,
  and POSIX classes use ASCII ranges with Python case folding.
- Python's fixed-width lookbehind and backreference restrictions apply, including
  the limit of 99 for numeric references. Compilation diagnostics identify the
  original pattern with UTF-16 offsets. Engine errors that lack a source
  position use the first lookbehind or the end of the pattern.
- `QRegularExpression.globalMatch` and match results use code-point offsets.
  Partial matching approximates the Qt modes for supported regex constructs.
- `QMessageLogger` formats string messages and sends source metadata through the normal handler. It has no C++ stream-style message builder.
- `QCborValue` preserves input bytes on ordinary encoding. Use `toCbor(canonical=True)` for RFC 8949 deterministic encoding. Stream readers buffer device input, may need `reparse()` after more bytes arrive, and accept nested values up to the parser's depth limit. JSON output converts bytes to text and loses non-JSON distinctions such as tags.

- QObject garbage collection clears weak links without running user code.
  `destroyed` and ownership cascades happen through explicit deletion,
  `deleteLater()`, or destruction of an owning parent. A referenced child
  of a collected parent remains usable with `parent() == None`. Posted
  events and queued signal calls retain receivers until delivery or removal.
  Shown top-level widgets are retained by the application.
- `from kestrelui import sip` gives `isdeleted` and immediate `delete`.
  Deletion must happen on the object's affinity thread.
  `voidptr` exposes contiguous byte storage and an address for consumers
  such as `QImage`. `setsize()` validates the size of its bounded backing
  view. Size changes require constructing another view. Keep the source alive when passing a raw integer
  address. `wrapinstance` and `unwrapinstance` raise `NotImplementedError`.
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

- `QMetaObject` reflects Python signal, slot and property declarations, along
  with enums registered in the class body using `Q_ENUM`. Plain callable
  methods can also be invoked. Queued arguments retain Python references,
  and blocking queued invocation can return a value through `Q_RETURN_ARG`.
- `QThread` workers are daemon threads for Python process shutdown. Use
  cooperative interruption or an event-loop exit, followed by `wait()`,
  when the application needs the worker to finish cleanup before exit.
- `QThreadPool` uses Python workers. A runnable is reclaimed according to
  Python reference lifetime once the pool releases it. Pool and process waits
  block the calling thread. A process wait on its owning thread can deliver its
  pending process notifications without pumping other GUI events.
- `QTranslator` loads Qt Linguist TS XML, binary QM catalogs that retain
  source and context, and Kestrel JSON. JSON maps contexts to messages and
  supports a top-level `_language` tag. Integer plurals use KestrelUI's
  locale rules for all three formats. Catalog dependencies, compressed
  records without source or context, and QM plural bytecode are outside
  this subset. Installing or removing a catalog delivers `LanguageChange`.
- `QByteArray` accepts bytes, bytearray and other byte arrays. Encode text
  explicitly before constructing one. Keep a byte array or URL stable while
  it is used as a dictionary key or set member.
- `QDate` supports proleptic Gregorian Julian days, including BCE dates.
  `toPyDate()` returns None outside Python's date range. `QDateTime` uses
  Python's years 1 through 9999. Named zones use the host zoneinfo database.
  Constructing a skipped DST wall time yields an invalid date-time. Repeated
  wall times select the first occurrence unless an epoch or folded Python
  datetime specifies the second.
- `QLocale` ships a fixed table for C and 16 language-region pairs. Locale
  names outside the table fall back to a supported locale for that language
  or to C. Egyptian Arabic formats with ASCII digits and Arabic separators
  and accepts Arabic-Indic digits when parsing. Locale date patterns and
  translated labels can vary from the data in a given Qt release.
- `QUrl` uses Python's IDNA codec and a subset of Qt's component formatting.
  File URLs accept Windows drives and UNC names on every host and return
  forward-slash paths. Desktop URL dispatch uses Python's webbrowser module.
- `QJsonDocument.fromJson(data, error)` populates an optional
  `QJsonParseError` with a UTF-8 byte offset. Classification and the exact
  error position follow Python's decoder and can differ from Qt. Object
  and array accessors wrap values, and `toVariant()` returns plain containers.
- `QRandomGenerator(seed)` reproduces sequences within KestrelUI using Python's
  generator. Seeded streams can differ from Qt's. The shared generator is
  available as `QRandomGenerator.global_()`.
- `QCommandLineParser.process()` reports errors, help and version with
  `SystemExit`. Use `parse()` to inspect errors without terminating.
- Message pattern substitution supports `%{type}`, `%{message}` and
  `%{category}`. Category rules are supplied in process through
  `QLoggingCategory.setFilterRules()`.
- `QCryptographicHash` supports SHA-1, SHA-2, SHA-3, MD5, Keccak and BLAKE2,
  with the same algorithms available for HMAC. MD4 operations raise
  `ValueError`. Keccak uses a streaming Python implementation.
- `QSharedMemory` uses Python's named segments and file locks for same-user
  Kestrel processes on POSIX. Release outstanding views before detaching. A
  segment can survive a crash. External Qt IPC key formats and Windows IPC
  are outside this subset.
- `QSystemSemaphore` uses a persistent, file-backed counter on POSIX.
  `Create` resets the count. Processes using the same key must share the
  temporary directory.

- State machines use the Kestrel event loop. Signal transitions accept bound signals with overload selection, or a sender and a byte signature such as `b"changed(int)"`. Object event transitions match a snapshot of the delivered Python event and leave its regular delivery in place.
- State charts support targetless, internal, and external transitions. A nested transition exits states from the leaves inward, runs its action, and enters states from the common ancestor outward. For example, starting at `outer / inner / a`, going to `outside`, then targeting `outer / inner / b`, produces this trace

  1. Enter outer
  2. Enter inner
  3. Enter a
  4. Exit a
  5. Exit inner
  6. Exit outer
  7. Run the outgoing transition action
  8. Enter outside
  9. Exit outside
  10. Enter outer
  11. Enter inner
  12. Enter b

- Property animations match assignments by target and property name. A transition can use an animation group or the machine's default animations. `propertiesAssigned` waits for the matching animations. Keep animation objects alive while the chart uses them.
- `QSocketNotifier` accepts a Python socket or descriptor number, including a POSIX pipe. It emits the integer descriptor in the notifier's affinity thread. A notifier leaves the descriptor open. Disable the notifier before closing or replacing the descriptor.
- Native event filters are available on the SDL2 backend. They receive `eventType == b"sdl2"` and the integer address of a borrowed `SDL_Event` union for the duration of the callback. Inspect the union's numeric type to identify the SDL event. Returning true, or a tuple whose first item is true, consumes the event. The offscreen platform delivers synthetic events through the regular QObject event path.
- The public event dispatcher exposes event processing, wakeup, interrupt, and socket and native-filter registration. Kestrel's event loop continues to own timer scheduling.

- `QCalendar` converts Gregorian, Julian, Milankovic, arithmetic Jalali, and Islamic Civil dates using `dateFromParts` and `partsFromDate`. `QDate(year, month, day, calendar)` converts to the same Gregorian-backed date value. Month and weekday labels use Kestrel's locale table. Jalali month labels use English transliteration, and Islamic Civil labels support Arabic and English.

- `QObject.connectNotify()` and `disconnectNotify()` report explicit Python
  connection changes. The metadata index belongs to Kestrel's meta-object.
  Garbage collection prunes weak connections without running Python callbacks.
  The default hooks carry no additional policy.

### Instance attributes with Qt names

Application attributes can share names with Qt methods. A Designer child
called `metric`, for example, is available as `form.metric` while the
paint system continues to query the form's paint-device metrics. Internal
calls to non-virtual methods use the class implementation. For virtual
methods such as `paintEvent`, `sizeHint`, or model `data`, KestrelUI
honors callable instance attributes and otherwise uses the class
implementation, including overrides defined on Python subclasses.

Python attribute access still returns the assigned value. Use the class
directly if you need to call a shadowed method, for example
`QWidget.layout(window)`. KestrelUI emits through the signal descriptor
on the class, so existing connections survive a shadowed signal name.
To connect through the descriptor after shadowing, use
`QPushButton.clicked.__get__(button).connect(slot)`. This is explicit
Python descriptor binding on KestrelUI's `Signal`.

### Windows, focus, and widgets

- `QMainWindow.layout().sizeHint()` exposes the content-based window
  size. The built-in dock arrangement owns the window regions.
- `QMainWindow.saveState()` returns a `QByteArray` with KestrelUI's
  versioned state format. Convert it with `bytes(state)` when required
  by a Python API. `restoreState()` accepts both representations.
- `QThread.start(priority)` and `setPriority()` record requested
  priorities. Python's thread scheduler continues to determine execution
  priority.

- `QWidget.find()` looks up IDs in the live Kestrel-managed widget registry and
  returns `None` for other IDs. `effectiveWinId()` returns zero before a native
  surface exists. Window roles and icon captions are stored on the widget,
  and native shell integration varies by platform.
- `QGuiApplication.setDesktopFileName()` records the launcher identifier.
  `setFallbackSessionManagementEnabled()` stores the session preference for the
  corresponding getter. SDL and the in-process offscreen backend expose no
  desktop session protocol.
- `setHighDpiScaleFactorRoundingPolicy()` records the requested policy. KestrelUI retains the scale supplied by the platform backend and defaults to `PassThrough`.
- `QWidget.setFocusProxy()` accepts a proxy in a separate window and
  retains it across reparenting. A popup keeps its own keyboard routing
  while its focus proxy preserves application focus.
- `QProgressDialog.layout()` returns the layout supplied by application
  code. The private default arrangement leaves the label, progress bar, and
  cancel button available as direct children for a custom layout.
- `QTreeView.resizeColumnToContents()` measures the header and up to 1,000 visible tree rows.

- Application platform names identify Kestrel backends. Desktop session
  IDs, window attention and color allocation depend on platform support.

- A top-level widget's `windowHandle()` returns its `QWindow` after native creation. The handle shares geometry, title, and the underlying surface with the widget. Client and frame geometry coincide. Window states and opacity depend on backend support. Native lowering is available offscreen. The resize base and increment are stored sizing hints. SDL receives non-empty window icons.
- `QWidget.nativeEvent` is unavailable. Use ordinary widget events for
  portable interaction or an application native event filter for SDL events.
- The in-process offscreen backend accepts a positive `QT_SCALE_FACTOR`
  at startup. SDL2 obtains the device pixel ratio from its display backend.
- `QSurfaceFormat` requests provider context and framebuffer settings.
  Read the context's `format()` for the negotiated drawable format.
  Visible windows use raster presentation, so the swap interval does
  not control their frame timing.
- `QWidget.createWindowContainer()` composes a `QRasterWindow` into the parent paint pass and forwards ordinary input. The embedded window has no native ID. Native foreign windows, OpenGL containers, and native reparenting are outside this API.
- On macOS an SDL startup `SDL_DROPFILE` without a window becomes a `QFileOpenEvent`. SDL supplies the payload and the application bundle controls file associations. Before SDL 2.0.5 there are no drop phase or window-target fields for distinguishing window drops, so there is no independent Apple open-document event path. Without a startup `SDL_DROPFILE`, older SDL releases never deliver this event.
- Touch devices are discovered when SDL first reports a finger. Their contact limit is the highest observed simultaneous count. SDL touch-mouse emulation is suppressed, and an unhandled touch can produce mouse events with the Qt synthesis source. SDL trackpad pinch falls back to the driver's incremental distance and angle where individual fingers are unavailable.
- Built-in gestures and custom recognizers use touch input. SDL multi-gesture fallback uses a short inactivity timeout to end a pinch. Graphics item grabs route touch gestures through the viewport of the starting contact. Handle item tooltips through scene help or use `QGraphicsItem.setToolTip()`.
- Kinetic scrolling uses the toolkit animation clock. Grabbing an item view switches its scroll bars to pixel units. Scroll receivers receive clamped origins and separate overshoot distances. Standard scroll areas keep their content clipped at the boundary. Advanced click-through and accelerated-flick settings are stored preferences.
- `QIconDragEvent`, `QTabletEvent` and `QNativeGestureEvent` can be constructed explicitly. The SDL backend in this release does not generate window-icon drags, tablet events or native gesture events.
- `QApplication.commitDataRequest` and `saveStateRequest` are available as signals. Native session management and `QSessionManager` instances are unavailable.
- `QMacCocoaViewContainer` raises on every platform because the SDL backend cannot embed an NSView.
- `QWinEventNotifier` polls a Windows waitable handle in its owning event loop and raises on other platforms.
- The toolbox dispatches `CE_ToolBoxTab` with `QStyleOptionToolBox`. Kestrel style hints return a rounded tooltip mask and rectangular rubber-band and window-frame regions.

- SDL2 provides ordinary window opacity where the video driver supports
  it. Per-pixel transparent top-level windows are unavailable, so popups
  have opaque chrome and a border. Native desktop modality, pointer
  capture, IME, mixed-DPI transitions, and live resizing depend on the
  platform. On macOS and Windows SDL2 can pause repaint dispatch during
  live resizing. Physical keyboard text synthesis outside IME-enabled
  controls is US-layout-approximate.
- Kestrel draws its own menus, dialogs, labels and controls. The focus ring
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
  widgets keep their own focus policies. Menus are drawn by Kestrel and do
  not implement tear-off.
  `QMainWindow`, `QSplitter`, and `QHeaderView` use Kestrel state formats.
  Give named dock and toolbar widgets stable object names before restoring.
- Kestrel renders a regular `QTabWidget` strip above the page and follows
  `SH_TabBar_Alignment` for its natural-width placement. Its document mode
  uses all available strip space. A `QToolBox` insets each managed page to its
  header's title and mirrors the inset for right-to-left layouts.
- The main window applies tab position and shape to Kestrel's existing dock
  layout. Extra dock interaction flags can be queried. The SDL frame has no
  unified macOS title bar and toolbar.

- `QMessageBox.aboutQt` displays About KestrelUI. File, color and font choosers
  use Kestrel widgets. The file dialog displays absolute paths and preserves
  lexical symlink paths. The colour dialog previews its HSV and alpha
  edits with Kestrel sliders and swatches. The
  font chooser maps installed style names to weight and slant.
  `DontUseNativeDialog` can be set explicitly, and the family filters
  classify fonts using `QFontDatabase`.
- File dialogs accept local file URLs. Scheme allowlists are stored for API
  compatibility. Remote schemes need an application-provided chooser.
  MIME filters use Kestrel's catalog, and dialog state uses a versioned Kestrel
  encoding. `saveFileContent()` opens the desktop chooser and writes with
  `QSaveFile` after acceptance.

- Reusable `QInputDialog` instances support text, integer and decimal
  modes. Setting a value activates its mode. KestrelUI also activates the
  corresponding mode when setting numeric bounds, precision or step size,
  combo box items, or the text echo mode. PyQt5 5.15 keeps the current mode
  for those configuration setters. The static helpers also cover password,
  multiline and list input.

- `QWizard` uses Kestrel chrome for all style preferences. Toolkit-specific
  banner and watermark pixmaps are outside the supported subset. Call
  `setStepPanelVisible(True)` to list page titles in the built-in sidebar.
- `QProgressDialog` uses elapsed time for its automatic visibility delay.
  A fast task completed before that delay stays hidden.
- `QFontComboBox` determines writing-system support from representative
  glyph coverage in the system or registered typeface.
- `QErrorMessage.qtHandler()` opens the shared error-message facility. Automatic
  logging starts when `kestrelui.core.qInstallMessageHandler` is available.
- `QSystemTrayIcon` on SDL stores the requested icon, visibility, menu, tooltip,
  and most recent notification. Platform support queries return false, geometry
  is empty, and native activation and message-click signals never fire.
- `QWhatsThis` renders rich help in a transient bubble with non-interactive
  links. Shift+F1 displays help for the focused widget.
- `QSplashScreen.finish(widget)` observes the widget's show event and returns
  immediately when the target is still hidden.
- `QLCDNumber` uses flat palette-aware vector segments. The Filled and Outline
  styles use a single outline stroke for each segment.

- MDI documents run inside the scroll-area viewport. System menu Move and Size use arrows,
  Shift for larger steps, Enter to accept, and Escape to cancel. Kestrel uses a flat internal frame.
- Text editors keep their existing undo history. Use `QUndoStack` for commands supplied by your application.
- Date and time controls follow Kestrel's `QLocale` catalog and Gregorian calendar. Year menus offer the
  displayed year and nearby years. PageUp and PageDown move the selected day by a month.
- `QDateTimeEdit.setTimeSpec()` switches between local time and UTC. A date-time supplied at construction
  can also establish a fixed offset or IANA zone.

- `QComboBox` starts with an editable single-column model and accepts a
  supplied model. The virtualized list popup uses the chosen root, column
  and delegate, with its own row geometry and navigation. `view()` exposes
  the supplied view for delegate and selection-model configuration.
- `QScreen.grabWindow()` captures a window managed by KestrelUI. Desktop-wide
  capture through window ID zero and capture of other applications yield a
  null pixmap. The two DPI axes use the platform's common scale.
- `QClipboard.setImage()` and `setPixmap()` use the same in-process MIME
  buffer as `setMimeData()`. Native clipboard interchange covers plain text.

### Style sheets

Set sheets on `QApplication` or on a widget and its descendants. The nearest
sheet wins conflicting declarations, then selector specificity and source
order break ties within that sheet. The parser accepts comments and grouped
selectors, skips at-rules and treats `!important` as ordinary precedence.

- Selectors support `*`, type names (including Python subclasses),
  `.ClassName` (exact class), `#objectName`, `[property]`, `[property=value]`,
  `[property~=word]`, `[property|=prefix]`, descendant and direct-child
  relationships, and `::subcontrol`. Attribute comparisons are case-sensitive
  and booleans compare as `true` or `false`.
- Chain pseudo-states for AND or use `:!state` for negation. Widget states
  include hover, pressed, checked, unchecked, indeterminate, enabled,
  disabled, focus, default, flat, on, off, open, closed, editable, read-only,
  horizontal, vertical, active, window, no-frame, exclusive, non-exclusive,
  minimized, maximized, edit-focus, closable, floatable and movable where the
  widget exposes that state.
  Tab and item states include selected, first, last, middle, only-one,
  previous-selected, next-selected, alternate, top, bottom, left and right.
  The tree branch states are has-children, has-siblings and adjoins-item.
  Per-item, tab and branch state inputs are available to the subcontrol matcher
  and are consumed by the corresponding renderer.
  Chained states after a subcontrol also accept double colons, as in
  `QHeaderView::section::horizontal::first`.
- Box properties include margins, padding, per-side border widths, colors and
  styles, corner radii, and nine-slice `border-image` with stretch, repeat
  and round. Background properties include color, image, repeat, position,
  attachment, origin and clip. Use absolute paths, paths relative to the
  working directory, or `:/` resource URLs. Subcontrol `image` accepts a
  single raster or SVG URL and can be aligned with `image-position`.
- Appearance properties include `color`, `selection-color`,
  `selection-background-color`, `alternate-background-color`, `gridline-color`,
  font shorthand and longhands, `text-align` and `text-decoration`. Geometry
  supports minimum and maximum dimensions, spacing, icon size and
  subcontrol dimensions and offsets. Other supported declarations include
  tooltip opacity, line-edit password character and mask delay, and
  `qproperty-<name>` on a writable property. Kestrel keeps its external focus
  ring unless an applicable rule uses `outline: none` or a focus border.
- `QWidget` and `QFrame`-based controls draw their matched stylesheet boxes.
  A custom subclass of plain `QWidget` can opt in with
  `Qt.WA_StyledBackground` or draw `PE_Widget` in its paint event.
  A standalone capture of an unflagged widget can still use its Window
  palette brush when drawing the window background.
- `background-color: none` clears a matched color while preserving an
  independent background image. An explicit `transparent` brush also
  updates the widget's background palette roles. Stylesheet colors are
  resolved on the matching widget. A child with `autoFillBackground`
  uses its own resolved background role. Stylesheet box rules suppress
  automatic palette filling during polish and release it when the box rule
  is removed.
- Set `QPalette.PlaceholderText` to choose the placeholder color.
- Functional stylesheet colors accept normalized alpha from 0 to 1,
  percentages or byte-scale values above 1.
- Subcontrol sizes, origins and alignment use logical pixels. Explicit
  `left` and `right` alignment is physical in RTL. Unspecified parts use
  Kestrel geometry and rendering. Nonzero negative margins can extend the
  painted slider handle or let adjacent tabs overlap.
- A spin box, date/time editor or editable combo paints the input panel for
  its frameless child editor. Apply background and border rules to the
  container. Text, selection and padding rules still apply to its line edit.
- Dock buttons use the title box as their positioning reference. When button
  positions collide, Kestrel keeps the close button anchored and moves the
  float button beside it. Button images take precedence over
  `titlebar-close-icon` and `titlebar-normal-icon` fallback artwork.
- `QTabBar.tabRect()` returns the layout rectangle. `tabAt()`, hover,
  tooltips and close clicks follow the painted tab order when margins
  overlap, with the selected tab on top. Query
  `SE_TabBarTabLeftButton` or `SE_TabBarTabRightButton` for each tab's
  button geometry.
- For a styled `QComboBox::down-arrow`, `SC_ComboBoxArrow` returns the
  arrow's geometry. The full `::drop-down` still activates the popup.
- Styled sliders expose the Kestrel-specific `SC_SliderAddPage` and
  `SC_SliderSubPage` through `subControlRect()` and
  `hitTestComplexControl()`. The page names follow the direction of value
  changes, including vertical, mirrored and inverted sliders. Styled
  scrollbars expose their page areas through the existing
  `SC_ScrollBarAddPage` and `SC_ScrollBarSubPage`.
- `combobox-popup: 0` anchors the list below the combo when it fits.
  `combobox-popup: 1` aligns the current row with the combo when it fits.
  Kestrel's virtual combo popup matches `QComboBox QAbstractItemView` and
  `QComboBox QListView` selectors. Both placements use the same view.
- `menu-scrollable` controls whether long menus show scroll strips.
  Oversized menus stay reachable by keyboard and wheel. A styled
  `::tearoff` strip appears with `setTearOffEnabled(True)`.
  Styled scrollbars reserve space at their styled extent in scroll areas.
- Built-in item delegates resolve `::item` and `::indicator` with the
  item's selection, hover, focus, alternation, enabled and active state.
  The base view supports `show-decoration-selected`, `selection-color`,
  `selection-background-color` and `alternate-background-color`.
  Table views also accept `gridline-color`.
- Calendar selectors can use `#qt_calendar_navigationbar`,
  `#qt_calendar_prevmonth`, `#qt_calendar_nextmonth`,
  `#qt_calendar_monthbutton`, `#qt_calendar_yearbutton`,
  `#qt_calendar_yearedit`, `#qt_calendar_calendarview`, and
  `#qt_calendar_monthmenu`. Kestrel opens its inline year editor with F2 and
  keeps its year menu on mouse activation. The calendar grid is painted
  by Kestrel's calendar widget and takes the named view's palette and box.
- As a Kestrel extension, changing a dynamic property used by an attribute
  selector automatically refreshes affected widgets. Existing
  `widget.style().unpolish(widget)` / `polish(widget)` calls remain valid.
  Removing a sheet restores palette and font values resolved from the widget
  and its normal inheritance. Polish-time `qproperty-` assignments remain
  ordinary widget property writes.

| Widget | Styled subcontrols and related support |
| --- | --- |
| `QAbstractScrollArea` | `::corner` at the intersection of both scrollbars |
| `QCheckBox`, `QRadioButton` | `::indicator`, including checked and partial images, and `spacing` |
| `QComboBox` | `::drop-down`, `::down-arrow`, editable `QLineEdit`, popup view box and `::item` |
| `QDateEdit`, `QDateTimeEdit`, `QTimeEdit`, `QSpinBox`, `QDoubleSpinBox` | `::up-button`, `::down-button`, `::up-arrow`, `::down-arrow`. Calendar-popup mode accepts `::drop-down` and `::down-arrow`. |
| `QDockWidget` | `::title`, `::close-button`, `::float-button`. A floating panel returns to the same dock area. |
| `QGroupBox` | `::title` |
| `QHeaderView` | `::section`, `::up-arrow`, `::down-arrow` |
| `QListView`, `QTreeView`, `QTableView`, `QColumnView` | `::item`, `::indicator`. Tree views add `::branch`, tables add `QTableCornerButton::section`, and column views add `::left-arrow` and `::right-arrow`. |
| `QMainWindow` | `::separator` |
| `QMenu` | `::item`, `::separator`, `::indicator`, `::icon`, `::right-arrow`, `::scroller`, `::tearoff` |
| `QMenuBar` | `::item` and `spacing` |
| `QProgressBar` | `::chunk`, including segmented widths and margins, and `text-align` |
| `QPushButton` | `::menu-indicator` |
| `QScrollBar` | `::handle`, `::add-line`, `::sub-line`, `::up-arrow`, `::down-arrow`, `::left-arrow`, `::right-arrow`, `::add-page`, `::sub-page` |
| `QSlider` | `::groove`, `::handle`, `::add-page`, `::sub-page` |
| `QSplitter` | `::handle` |
| `QStatusBar` | `::item` |
| `QTabBar` | `::tab`, `::tear`, `::scroller`, `::close-button`, and descendant `QToolButton` overflow chrome |
| `QTabWidget` | `::pane`, `::tab-bar` |
| `QToolBar` | `::handle`, `::separator` |
| `QToolBox` | `::tab` |
| `QToolButton` | `::menu-button`, `::menu-arrow`, `::menu-indicator`, `::arrow`, and `qproperty-arrowType` |

`QCalendarWidget`, `QDial`, `QLCDNumber` and `QRubberBand` support styled
boxes. `QSizeGrip` takes a direct `image` declaration.

Qt parts still outside this subset include `QGroupBox::indicator`,
`QAbstractItemView::icon`, the line-edit clear button, the tab widget
`::left-corner` and `::right-corner`, the scrollbar `::up-button` and
`::down-button` aliases (use `::sub-line` and `::add-line`), the scrollbar
first and last buttons, and native or MDI title-bar controls. Kestrel uses
its own scroll menu layout, dock restoration, calendar grid, and virtual
combo popup. A custom delegate renders its own art and can query the widget
style with a `QStyleOptionViewItem`.

See the [theme switcher](../examples/theme_switcher.py), the
[themed profile form](../examples/style_sheets.py), and the
[Qt 5 syntax](https://doc.qt.io/archives/qt-5.15/stylesheet-syntax.html) and
[property reference](https://doc.qt.io/archives/qt-5.15/stylesheet-reference.html).

### Text, painting, and model/view

- Gradient presets provide named stops and endpoints through `QGradient.Preset` and paint through the existing Skia brush.
- `QImage` supports LSB-first monochrome storage for binary masks. Raster transforms use Skia sampling. Text keys, resolution and offsets are available on the image. Image encoders keep their existing metadata support.
- `QStandardItem.read()` and `write()` transfer item roles and flags through the supported `QDataStream` variant types. Descendants and model-specific application values require application-level serialization.
- `QTextCharFormat` stores vertical alignment and outline preferences, and `QTextBlockFormat` stores page-break and tab-stop preferences. The renderer continues to apply the existing subset of text formatting. Font metrics constructed with an explicit paint device use its logical resolution. Kestrel painter text uses the toolkit's logical layout coordinates.
- `QTextDocument.setDefaultStyleSheet()` supports simple tag and class
  selectors for subsequently imported HTML. Document positions, including
  `characterAt()`, use Python code points.

- `QImage.bits()` exposes a writable sized byte buffer. `memoryview(image.bits())` gives the Python memoryview interface.
- `QPainterPath.addText()` adds shaped vector glyph outlines. Bitmap-only glyphs and font decorations have no outline in this path.

- `QPainterPath` can read Qt 5 path records from `QDataStream`. The
  renderer stores geometry at Skia precision. Writable `QPolygonF.data()`
  buffers retain their allocation if a later resize replaces it.
- `QDoubleValidator` follows an explicitly set locale's decimal separator.
  Grouping and non-ASCII digits remain outside its validation subset.
- `QGraphicsObject` properties such as `scale` remain animatable when an
  application subclass uses the same name for its own Python attribute.

- `QColorSpace` supports RGB matrix profiles understood by Skia. `QImage.setColorSpace` assigns the profile, while `convertToColorSpace` converts pixels if both profiles are valid. `QColorTransform.map` uses the same 8-bit conversion path.
- `QIcon(QIconEngine)` renders custom icons at logical sizes and device pixel ratios. Engines that override `pixmap()` receive physical sizes when the default `scaledPixmap()` adapts them for high DPI.
- `QIcon` can resolve explicitly configured theme directories, theme inheritance
  and fallback paths. Theme lookups use the available codecs. A previously
  returned icon keeps its loaded artwork when the selected theme changes.

- Kestrel's vector standard icons rasterize at the destination scale. A
  single-resolution pixmap icon retains its logical size at other screen
  scales. Painting uses smooth interpolation where a denser bitmap is
  unavailable.
- Graphics View grids and linear layouts use Kestrel spacing and subpixel
  stretch allocation. Explicit size bounds constrain virtual hints, and
  nested layouts participate in surplus distribution with an expanding
  default policy.
- `QPicture` saves a versioned Kestrel format containing a serialized Skia picture. It cannot read or write Qt QPIC data or portably exchange snapshots across incompatible Skia builds. `QPictureIO` is an unsupported compatibility placeholder.
- `QPaintDevice.paintEngine()` identifies the backend and exposes feature flags. Custom engines receive text and pixmap operations with painter state snapshots. Other painter primitives use the native Skia path.
- `QImage.pixelFormat()` describes Kestrel's raster formats. `QRawFont` exposes resolved face metrics and glyph outlines, grayscale glyph coverage and HarfBuzz tables. Raw glyph kerning uses HarfBuzz when nominal characters map back to the same glyph IDs and uses the typeface’s kerning pairs otherwise. `QTextLayout.glyphRuns()` uses the same shaped glyphs as the painter.

- Text offsets use Python Unicode code points. Caret movement and selection
  follow grapheme and bidi boundaries. Ligature carets divide the shaped
  advance evenly. Font fallback depends on the installed font faces. Soft
  hyphens can break a line without drawing a hyphen.
- `QPainter.drawText` and its `boundingRect` overloads treat markup as
  literal text. Use `drawStaticText` with `QStaticText` for the supported
  rich-text subset. `QTextEdit` and `QTextBrowser` support a subset of HTML
  and Markdown, including nested lists, task markers and pipe tables.
  Syntax highlighting affects display only. Distant layout geometry can
  be estimated until a block is measured.
- Text layout and document hit-test positions use Python code-point offsets.
  `QTextLayout` exposes the composed buffer for line and caret queries while
  preedit is active.
- The plain text editor retains the supported HTML subset through its document.
  Text block positions count Unicode code points. History step counts
  describe Kestrel's reversible edit records. Model MIME drag data retains
  Kestrel's existing versioned format. The explicit model stream methods
  use the supported `QDataStream` QVariant subset.

- Markdown uses embedded HTML for frames, spanning cells and styles without
  a native Markdown representation. Reference-style links and full CSS are
  outside the supported markup subset.
- Table pagination repeats headers when a row group moves to a new page.
  Oversize rows can span page clips. Advanced border relief styles use a
  solid stroke, and table alignment and widths use logical pixels.
- Inline images resolve registered resources and local files. Inline object
  callbacks receive logical-pixel boxes. The text engine uses its own font
  metrics for both settings of `QTextOption.useDesignMetrics()`.
- `QTextDocumentWriter` supports UTF-8 plaintext, HTML and Markdown. OpenDocument
  Text is currently unsupported. PDF uses `QTextDocument.print_()` with
  a paged device.
- SDL2 clipboard interchange publishes plain text. URI lists, images, HTML
  and custom formats are retained in-process. Primary selection publishes
  text through SDL when available and otherwise uses a local buffer.
- MIME URLs are QUrl values when QUrl is available at import time and strings
  otherwise. Byte formats return bytes or QByteArray when supplied by the core.
  The text browser handles string URLs, local files and registered resources.
- Font strings preserve the usual Qt 5 fields. Integer font metrics are
  rounded from the text engine and minimum bearings are estimates.
  Raster sampling, hatch patterns, indexed image palette reconstruction,
  and Skia's single-precision path coordinates can produce different pixels.
- QDrag transfers data between KestrelUI windows in one process. Its pixmap
  is composited at 80% opacity in the window under the pointer. SDL2 provides
  no outgoing drag to other applications. Native file and text drops use
  the last known pointer position in the receiving window, or its centre.
- Model/view transfers use versioned Kestrel JSON under
  `application/x-qabstractitemmodeldatalist`. Qt's binary encoding is
  incompatible. In-process standard item copies retain additional Python
  values and subtrees. Internal moves use model row moves. QFileSystemModel
  remains read-only for drops. Tree expansion is immediate. Standard list
  and tree rows use Kestrel's fixed metrics. Proxy models can implement their
  own MIME forwarding.
- Regular expression APIs use Python `re`. Partial matches for constructs
  such as lookaround or backreferences have limitations. Spin boxes use the
  widget locale for decimal input and output. `setGroupSeparatorShown(True)`
  enables grouped display for decimal values.

- Graphics View uses a uniform spatial grid for `BspTreeIndex`; the depth
  hint is stored. Floating-point inputs to `mapFromScene` preserve point
  precision. `QGraphicsView` does not zoom on the wheel by default.
- Graphics item drag-and-drop and touch delivery are deferred. Scene event
  filters, selection, and keyboard focus work through the view. Scene
  focus is shared by the views attached to it.
- `QGraphicsTextItem` uses Kestrel's rich text subset. The editor supports
  cursor movement, selection, clipboard, and committed input-method text.
  Pixmap heuristic masks use alpha coverage, and simple text uses pen
  color when a pen is set.
- Graphics proxy widgets embed a parentless widget and its child controls
  for painting and basic input. Native child windows and popup embedding
  are outside the subset. Anchor layouts support simple edge and center
  relations with fixed gaps.
- Graphics effects use Skia raster layers. Blur radii and shadow offsets
  are measured in the source coordinate system. Selection uses Kestrel's
  solid accent outline.
- `QPdfWriter` supports vector paths and embedded fonts with Skia. It writes
  to a file path or a writable binary device. `QPageSize` covers common ISO,
  JIS, and North American formats plus user-supplied dimensions.

- `QStandardItemEditorCreator` takes a Python widget class and an optional property name.
  `QItemEditorFactory` accepts Python types alongside common Qt metatype numbers.
- `QDataWidgetMapper` resolves built-in editor properties and declared Python properties by name.
  Auto-submit also commits pending fields during mapper navigation, including programmatically changed fields.
- `QColumnView` uses list views and supports explicit column widths and a leaf preview.
- `QTreeWidgetItemIterator` supports built-in item flags and follows live sibling order.
  Recreate an iterator if its current item is removed.

- `QImageReader` reads GIF, WebP and APNG animations. Input is buffered
  on the first metadata query. The APNG container is parsed in KestrelUI when
  Skia exposes only a still PNG. Frame pixels still use the Skia decoder.
  The reader supports Latin-1 PNG `tEXt` fields.
- `QImageWriter` encodes PNG, JPEG and WebP. Compression, optimized write
  and progressive scan preferences are stored because Skia's encoder
  binding exposes only quality. PNG text is stored as Latin-1 `tEXt`.
  `QImageIOHandler` can be subclassed independently of the built-in codecs.
- `QMovie` uses the toolkit's event-loop timers, including when
  `KESTRELUI_NO_ANIMATIONS` is set. That flag skips subtracting decode
  time from timer intervals. For deterministic frame advancement, create
  the offscreen application with an injected clock and pump its events
  after advancing the clock. A buffered source supports seeking and repeats
  in both cache modes.
- `kestrelui.QtSvg` renders static SVG through Skia. Skia determines which
  SVG features are available. Bounds for complex nodes are estimated from a
  sampled raster. Graphics SVG items paint from the vector document and
  store their maximum cache size hint. SVG generation follows Skia SVGCanvas
  and can approximate edge coverage when SVG is rasterized.
- Set an explicit logical size and `devicePixelRatio` on SVG image and
  pixmap loads when they need a particular resolution. SVG icons render
  each request directly at the requested physical size.
- `QStyleHints` and `QApplication` share input timing and drag settings.
  Platform-specific read-only hints use KestrelUI defaults. Tab focus behavior
  is stored as a hint while widget focus policies control actual traversal.
- Vector and matrix calculations use double precision. Vector equality
  tolerates small rounding errors. The matrix data methods return Python
  lists with column-major `data()` and row-major `copyDataTo()`.

- `QConcatenateTablesProxyModel` works with flat sources. The narrowest source determines the visible width. At a shared column position, a single source can change its cell data independently of the others. A source add or remove that changes both dimensions resets the proxy.
- `QTransposeProxyModel` exchanges table axes, including tree parent coordinates, header orientation, and structural notifications.
- `QRegExp` supports common legacy constructs, wildcards, and fixed strings.
  `QRegExpValidator` takes a `QRegExp` and distinguishes complete matches from
  supported prefixes. The legacy matcher uses Python alternation and capture
  rules. XML Schema mode supports Unicode general categories and name
  classes. Qt's nested greedy captures, Unicode character-class differences,
  XML Schema class subtraction, and block names can change results.
  Offsets are Python code points. Use `rx.replace(text, replacement)` with
  backslash-number references for regex replacement.
- `QCollator` uses Unicode decomposition and base-letter, accent and case
  weights, with tailoring for Swedish and Spanish and standard German accent
  ordering. Dictionary contractions and full ICU collation are outside this
  subset.
- `QTextBoundaryFinder` uses Unicode 16 default boundaries and Python
  code-point offsets. Word-item flags use an alphanumeric and underscore
  heuristic. Dictionary segmentation is outside this subset.

- `QPainterPath.reserve()` and `clear()` retain a point reservation. The
  reported capacity reflects the explicit reservation and the points in use.
  Skia controls automatic allocation and its growth can differ from Qt.
- `QTextCharFormat` stores font matching, underline pattern, and underline
  color properties. The text renderer draws single underlining in the text
  color. Individual dash, wave and spelling patterns are available as
  format data.
- `QListWidget.items()` and `QTableWidget.items()` recover live items from
  an in-process drag. External or serialized MIME carries role data only.
- Enum names and signed values follow the PyQt5 5.15 surface. Enum
  availability is separate from support for its operation. Image storage,
  painter composition, OpenGL textures, page dimensions and locale data
  retain their documented subsets. `QImage.Format_RGBX8888` supports
  opaque RGBA byte order, raster painting and format conversion.

### Graphics View

- Scene events from a graphics view pass through the corresponding Python scene
  handlers. A scene can also receive synthetic input through
  `QCoreApplication.sendEvent()`. Focus proxies resolve within a scene, and
  modal panels restrict pointer and focus delivery within that scene.
- Graphics windows use Kestrel-drawn frames and item-local resize hit areas.
  Decoration metrics can differ from other styles. A custom frame can override
  `paintWindowFrame()` and `windowFrameSectionAt()`.
- The default graphics window frame uses the scene or item's palette, with
  background, foreground, border color and font overrides from the observing
  `QGraphicsView` stylesheet. The standard close glyph follows
  `WindowCloseButtonHint` and sends the item's regular close event.
- Graphics-widget shortcut registration supports single chords in the active
  scene. A graphics proxy forwards input through the embedded widget tree.
  Embedded native surfaces need a platform window and cannot be drawn as items.
- `boundingRegion()` samples the item's alpha at the requested granularity.
  Very large samples use transformed bounds. `scroll()` queues a repaint of the
  affected item area. Scene update coalescing applies to that repaint.

### Settings and files

- Qt 5 compiled Python resource data supports formats 1 and 2 with raw
  or zlib-compressed files and language-neutral entries. `QFile` can
  read these resources with either `:/path` or `:path`.

- `QFileSelector` works with local files and mounted resources. It also tries a language-only locale token such as `+de/` after `+de_DE/` and before platform selectors.
- `QDirModel` lists local directories synchronously and shares the filesystem model's watcher. It starts at the filesystem root of the current drive and handles local file and empty-directory mutations.

- `QSettings.NativeFormat` selects the Windows registry, macOS plist files, or Linux INI files. On first sync with changes it migrates existing organization-scoped Kestrel JSON if a native store does not exist. Explicit NativeFormat `.json` files retain their encoding. On Windows, `setPath()` enables a file-backed override.
- Settings updates merge in one process. File backends require atomic replacement by default and can allow a direct write if requested. Organization-based settings consult application and organization locations across user and system scopes. Explicit files have one location. The supported QVariant subset uses Kestrel's encodings, and macOS global preference synchronization is unavailable. Independent file writers can race.
- `QStandardPaths` uses Windows profile environment variables and conventional profile subdirectories. It uses home-relative Library folders and standard bundle resources on macOS. See the [platform guide](PLATFORMS.md).
- Windows `QProcess.terminate()` sends a close request to the child's top-level windows and its earliest running thread. Console processes without a message handler can be stopped with `kill()`.


`QDir`, `QFileInfo`, and `QStandardPaths` cover common local filesystem
operations. Prefixed local file lookup supports paths registered with
`QDir.setSearchPaths()`.

- `QFileInfo` and `QFileSystemModel` report timestamps as `QDateTime` values.
  This includes `lastModified()` on both classes and `QFileInfo.birthTime()`.
  A timestamp unavailable from the host filesystem yields an invalid value.
  Call `toPyDateTime()` for a Python datetime.

- `QFileSystemWatcher` polls file metadata and directory listings on a worker
  thread. The default interval is 500 ms and can be set with
  `KESTRELUI_FSWATCH_INTERVAL_MS`. Transient changes between polls may be missed.
  `QFileSystemModel` loads descendants synchronously on demand and refreshes
  watched listings when the polling worker reports a change.
- `QResource.registerResource` mounts a directory or ZIP at the root of the
  `:/` namespace or at a supplied prefix. `QFile`, `QImage`, `QPixmap`, and
  `QIcon` read mounted files. Kestrel binary bundles use the ZIP format
  described under Qt Designer files.
- `QTextStream` accepts Python codec names and `QTextCodec` objects for device
  and byte-array text. Input uses line reads and whole-stream reads.
- `QTextCodec` offers common IANA entries backed by Python conversion tables.
  Alias coverage and substitutions can differ. Incremental converters retain
  incomplete sequences between chunks.
- `QMimeDatabase` uses Kestrel's built-in catalog and a bounded content probe.
  It prefers known suffixes in default mode. MIME aliases, descriptions and
  icon hints come from the bundled entries. System and user MIME registrations
  are outside this subset.
- `QXmlStreamReader` uses Expat and reports token-start positions with a
  one-based line and zero-based column. `addData()` can resume a premature
  end. The reader retains input for character offsets. External entities are
  skipped and the entity resolver is a stub.
- `QXmlStreamWriter` accepts a device, byte array, or text buffer. With no
  target, use `string()` to retrieve the output. Disable auto-formatting
  when whitespace is significant in mixed content.
- `QDataStream` supports Qt 5 version constants and explicit read and write
  methods for the documented subset. Null QStrings are represented by
  `None`. QVariant supports the listed built-in value types and lists.
  Qt 5.0 and 5.1 date-time formats cannot preserve named zones or original UTC
  offsets. Custom QVariant types and stream operators are outside this subset.
  Use matching version, byte order and floating-point precision at both ends.
- `QSaveFile` creates a temporary file in the destination directory and
  publishes it through an atomic replace on commit. A destination whose
  directory disallows temporary files cannot use a direct-write fallback.
- `QLockFile` uses hostname, PID and file age for stale detection. `QStorageInfo`
  obtains mount points and capacity from the operating system and uses the
  mount path as its display label.
- `QFileIconProvider` uses the Kestrel glyph set for files and locations. File type strings use
  local entry metadata and file extensions.

### Printing

- `QPagedPaintDevice` accepts legacy page-size IDs and millimeter margins. Actual output capabilities depend on the printer backend and the available spool service.
- `kestrelui.QtPrintSupport` uses Kestrel dialogs on every platform. Save as PDF
  asks for a path, and the printer settings are committed on acceptance.
  The option flags control which settings appear and start enabled.
- Native output stages a PDF for `lp` or `lpr` on Linux and macOS. On Windows
  it opens the PDF with the associated application's print verb and keeps
  the temporary file available for that application. The Windows application
  controls queue and job settings. A missing spool command switches the
  printer to PDF output with a warning. Without an explicit output path,
  read `outputFileName()` after the painter ends for the generated file.
- `QPrinterInfo` uses `lpstat -p -d` on POSIX. Printer names double as
  descriptions when no description appears in the command output. Platforms
  without the command return no queues. Media capabilities are unavailable,
  and `QPrinter.supportedResolutions()` reports the configured drawing DPI.
- Copies, collation and duplex are native submission settings. File output
  writes one copy. Output is vector where Skia supports the drawing operation.
  Grayscale processing can rasterize filtered PDF content.
- `QTextDocument.print_()` and the text editors use the same document layout
  for the printer's printable area, including tables with repeated headers,
  lists, frames, and registered inline objects. Printing restores the
  document's page size and text width. Editors print a formatted copy for
  Selection. Current Page refers to the preview page when printing from
  preview, or the cursor's paragraph in an editor. Custom paint handlers can use
  `fromPage()`, `toPage()`, and `printRange()` to choose their own content.
- Pass an active `QPainter(printer)` to scene, view, or widget render methods
  when drawing more than one object or page in a job. Passing the printer
  directly creates a one-page job. Graphics View fits its viewport content;
  QWidget uses its normal rendering coordinates and visible children.
- Preview's `paintRequested` supplies a recording printer for preview and the
  associated output printer for `print_()`. Record synchronously using the
  supplied device. The preview shows the whole document, with one, two or
  three columns. Preview arrangements and zoom never change the PDF layout.

- `QLibrary.resolve(symbol)` returns a ctypes function-pointer object wrapping the exported address, with ctypes' default integer result and no argument prototype. Use the Kestrel overload `library.resolve(symbol, restype, argtypes)` for native calls with a declared signature, such as `library.resolve("cos", ctypes.c_double, [ctypes.c_double])`. Explicit unload releases this loader's native handle, so do not call old pointers after that. The operating system controls unloading across handles.
- `QPluginLoader` imports a Python module from a file path. Its `instance()` invokes and caches that module's `kestrel_plugin_instance()` result. Static instances are empty and native Qt plugin binaries require a Python replacement.

### Qt Designer files

Import `uic` from `kestrelui`. `uic.loadUi(path_or_file, baseinstance=self)`
populates an existing window. Omitting `baseinstance` creates the widget.
`uic.loadUiType(path_or_file)` returns the form and base classes for the
usual `form.setupUi(widget)` workflow. Call `form.retranslateUi(widget)`
after installing a new translator to refresh translated labels, titles and items.
Designer `comment` values provide disambiguation. `extracomment` provides translator
context in the source file, and `notr` preserves the original text.

```sh
python -m kestrelui.uic main.ui -o ui_main.py
python -m kestrelui.uic dialog.ui -o ui_dialog.py -x
python -m kestrelui.rcc resources.qrc -o resources_rc.py --compress-level 6
python -m kestrelui.rcc resources.qrc --binary -o resources.rcc
```

- Generated form modules contain the form data and use KestrelUI's Designer
  runtime. The original `.ui` file is unnecessary after compilation. Keep
  external assets and Python modules available. The generated file's directory
  is searched first for local assets, with a fallback to the form's source
  directory relative to the generated file. `--pyqt5-imports` targets the
  PyQt5 import alias for widget imports while retaining KestrelUI's form runtime.
- A form's `<resources>` entries import the corresponding `<name>_rc` modules.
  Compile the `.qrc` files before loading the form. Use `--resource-suffix`
  to match a different suffix, `--from-imports` for imports in the generated
  file's package, or `--import-from PKG` to name a resource package explicitly.
  Use `loadUi(..., package="PKG")` for runtime package imports.
- For promoted widgets, `<header>parts/status.h</header>` imports the class
  from `parts.status`. The class must inherit the declared built-in
  `<extends>` class. A promoted container can provide an `<addpagemethod>`.
  The loader identifies missing classes and unavailable widgets in its errors.
- Designer object names become form attributes and can shadow Python methods.
  Use `type(widget).show(widget)` or `type(widget).layout(widget)` to call a
  shadowed method explicitly. KestrelUI preserves access to its private bookkeeping.
  The root geometry supplies the initial size. Placement follows the window
  manager and the platform's normal window position rules.
- Unknown widget properties are logged once per class and skipped. Properties
  marked `stdset="0"` can set dynamic properties. `layoutfunction` can call
  a no-argument size function on the form or base widget. If the function
  is unavailable, the loader uses the Designer or toolkit default.
- `kestrelui.rcc` resolves source files relative to the `.qrc` and uses the
  `qresource` prefix and file alias as the `:/` lookup path. Its generated
  modules register embedded bytes on import and expose `qInitResources()`
  and `qCleanupResources()`. Language-specific resource groups are skipped.
- Kestrel binary resource bundles are standard ZIP archives. A member such as
  `icons/open.svg` represents `:/icons/open.svg`. Bundles use stored or
  DEFLATE entries without a manifest. Pass the file to
  `QResource.registerResource(path, mapRoot="")`. Qt's native binary
  `.rcc` bundles and PyQt5-generated resource registration code require
  recompilation from the original `.qrc`.

The [Field Notes example](../examples/designer_app/app.py) uses a Designer main
window, a compiled dialog, and packed resources in the same application.

### Unsupported modules

KestrelUI does not provide QtMultimedia, QtWebEngine (including
QtWebEngineWidgets), QtQml or QtQuick. Native Qt ABI integrations require a Qt runtime.

### QtNetwork

- Import networking classes from `kestrelui.QtNetwork` or keep PyQt5 imports
  when launching through `kestrelui.run`. The port rewriter recognizes the
  module and reports unsupported names.
- HTTP requests use HTTP/1.1. The HTTP/2 usage attribute is false. Request
  bodies are buffered. Upload and download progress timing can differ with
  dispatcher and transport buffering.
- `QHostInfo` uses system resolution. Linux supplies the most complete
  interface and datagram metadata. Local sockets use POSIX pathname sockets.
  Windows named pipes and Linux abstract local sockets are unavailable.
- Waiting synchronously for socket operations can dispatch other callbacks.
  Use signals to drive asynchronous interactions.
- TLS uses Python's linked OpenSSL. Accepting certificate errors via
  `ignoreSslErrors` can require a second automatic client connection.
  Reusing a failed TLS handshake on the same stream is unavailable, and the
  error may carry no certificate. PSK, OCSP and DTLS are outside the subset.
- The access manager supports direct HTTP and HTTPS plus HTTP proxies and
  CONNECT. It supports Basic authentication. Raw TCP/UDP proxy preferences
  are stored, without routing raw sockets through a proxy.
- The in-memory cookie jar has no public suffix or SameSite support. Disk
  cache files use KestrelUI's format and do not support conditional HTTP
  revalidation.

See [Networking](NETWORK.md) for usage and limits.

### SQLite and QtSql

- Import `kestrelui.QtSql` or keep `PyQt5.QtSql` under `python -m kestrelui.run`.
  The built-in driver uses Python's SQLite and accepts both `QSQLITE` and
  `QSQLITE3`. Other driver names return an invalid connection. Driver
  registration, native handles and change notifications are unavailable.
- SQL NULL is Python `None`. In the PyQt5 reference it reads as an empty
  string in many SQLite results. KestrelUI accepts `bytes` directly as BLOB
  input and returns BLOBs as `QByteArray`. Dates, times and datetimes
  round-trip through ISO-formatted SQLite text.
- KestrelUI enables SQLite `file:` URIs automatically. It recognizes
  `QSQLITE_OPEN_URI`, `QSQLITE_OPEN_READONLY` and `QSQLITE_BUSY_TIMEOUT`.
  Other connection options have no effect.
- Connections and active cursors belong to the thread that created them.
  Clone settings into a new connection for worker threads. A thread may
  remove a connection it owns or one whose owner has exited.
- The Python SQLite API omits result-origin metadata. Column names and
  values come from SQLite. KestrelUI infers declared types and originating
  tables for simple projections, with limited coverage for expressions,
  views and complex joins. Native SQLite diagnostics can vary by version.
- The relational model selects the base keys alongside related labels so
  the editor can disambiguate duplicate labels. It uses its own SQL
  quoting and aliases. The delegate inherits KestrelUI's existing standard
  item delegate behavior.
- Prepared statement validation uses SQLite's EXPLAIN facility. PRAGMA
  validation happens on execution because SQLite can apply PRAGMAs during
  statement compilation.

See [SQLite connections, queries and models](SQL.md).

### OpenGL

- `PyQt5.QtOpenGL` is available for import probes. Legacy `QGLWidget` and
  `QGLFormat` applications can migrate to `QOpenGLWidget` and
  `QSurfaceFormat`.
- Import `QOpenGLWidget` from `QtWidgets` and context and helper
  classes from `QtGui`. GL renders into a physical-pixel offscreen
  framebuffer. `resizeGL()` receives logical dimensions and the
  viewport uses physical pixels.
- The GL frame is read back into the raster pipeline before painting
  the widget tree. `frameSwapped` tracks raster presentation. Request
  a reduced render size or update rate if synchronous readback limits
  frame time.
- `QGraphicsView` keeps a valid GL viewport and paints the scene with
  its raster painter. It installs a plain widget when GL is unavailable.
- Painter native-paint brackets synchronize the current Skia device and
  restore painter state. Raw GL drawing requires a GL context supplied by
  the application. Legacy raw X11 names report the unavailable font value.

- Function tables use ctypes pointer arguments. `QOffscreenSurface`
  validates the requested format and uses the drawable owned by its current
  context. QOpenGLPaintDevice
  and QPainter's native GL painting are unavailable. See the
  [OpenGL guide](OPENGL.md) for provider selection and helper limits.
- `QOpenGLTexture.Feature` and the associated texture enums expose the Qt
  constants for GL calls. The wrapper allocates and uploads 2D textures.

### Accessibility

- Import the `QAccessible` interfaces and events from `kestrelui.QtGui` and
  `QAccessibleWidget` from `kestrelui.QtWidgets`. KestrelUI exposes these Qt-style
  extension classes in Python for custom controls and testing.
- For ordinary controls, use the widget's `accessibleName` and
  `accessibleDescription` properties. An empty name permits buddy labels and
  built-in labels or tooltips to supply the name.
- Text offsets are Python Unicode code-point offsets. Screen rectangles are
  logical coordinates at all device pixel ratios.
- Item-view children represent visible cells and headers. Use the table
  interface for logical dimensions and direct cell access, including offscreen
  cells. Graphics scenes currently expose only the view.
- Install `kestrelui[a11y]` to enable the Linux AT-SPI2 bridge. Windows and macOS
  have the in-process object model. See [Accessibility](ACCESSIBILITY.md).

## Porting scanner

```sh
python -m kestrelui.port --diff path/to/program.py
python -m kestrelui.port --write path/to/package/
python -m kestrelui.port --check path/to/package/
```

The command accepts a file or recursively visits Python files in a directory.
It rewrites PyQt5 and qtpy imports, including module aliases, `sip`, and
literal `importlib.import_module(...)` names. It expands
`from PyQt5.Qt import *` into the supported compatibility modules. It
preserves the original encoding, line endings, and bytes outside the edited
tokens and their insertions. A second write produces the same bytes.

- `--diff` prints a unified diff and leaves files alone.
- `--write` applies changes to each source file.
- `--check` exits 1 when imports still need rewriting and 0 otherwise.
  A read, write, or parse error exits 2.
- With no flag, the original scanner prints suggestions and API diagnostics.

The rewrite modes send unsupported-name diagnostics to stderr. These
diagnostics cover explicit imports and some qualified references and
wildcards. Statically computed import paths and runtime rebinding require
application testing. A diagnostic for an unavailable API can still appear
after all imports have been rewritten. For Designer imports, the rewrite
targets `kestrelui.uic`, supplied by the separate Designer tooling feature.

When the report-only scanner encounters translation catalog usage, it reports
the runtime formats supported by `QTranslator`. Load the Linguist `.ts`
directly and omit the `lrelease` step.

## Runtime alias

Launch an existing script with its PyQt5 imports intact.

```sh
python -m kestrelui.run path/to/app.py --profile studio
```

The launcher runs the script as `__main__`, passes its command-line arguments,
and preserves its exit code. To enable the same imports in your own entry
point, install the alias before any library imports the original bindings.

```python
from kestrelui.compat import install

install(names=("PyQt5",), qtpy=True)
from PyQt5.QtWidgets import QApplication, QWidget
```

- `install()` registers PyQt5 and qtpy by default. Pass `qtpy=False` to
  use the separately installed QtPy package under `QT_API=pyqt5`.
  With `names=("PySide2",)`, PySide2 imports are best effort and include
  the QtCore `Signal`, `Slot`, `Property`, and `qVersion()`
  names. The qtpy alias supplies module imports and minimal backend
  metadata. See the [ecosystem report](ECOSYSTEM.md) for tested integrations.
- Imported submodules are the same objects available as `kestrelui.*`.
  While the alias is installed, `QtCore.QT_VERSION_STR` and `qVersion()`
  advertise the Qt **compatibility target** `5.15.2`. `QtCore.QT_VERSION`
  and `QLibraryInfo.version()` correspond to that target. Treat `PYQT_VERSION_STR` and
  `PYQT_VERSION` as KestrelUI version information.
- The PyQt5 alias also supplies the legacy top-level `sip` import.
- While `PyQt5.QtWidgets` is aliased, `QToolBar.__module__` reports that
  name for backends that inspect the toolbar class hierarchy. Uninstalling
  the alias restores the KestrelUI module name.
- Install at process startup. An already imported PyQt5 package,
  submodule or top-level SIP module raises `RuntimeError`. An already
  imported PySide2 or qtpy module also raises when you request that name. `kestrelui.compat.uninstall()`
  removes the alias import hook and its registrations. Existing references
  still point to the KestrelUI objects they obtained.
- KestrelUI's alias is MIT-licensed. It contains no PyQt5 code, only import
  names routed to KestrelUI's own modules. An application's own dependencies
  and their licenses continue to apply.
- `kestrelui.QtTest` exposes offscreen `QTest` input and `QSignalSpy`.
  Use `KESTRELUI_PLATFORM=offscreen` for end-to-end input tests. The
  [compatibility report](COMPAT_REPORT.md) records both routes across the
  original application corpus.
