# KestrelUI widget kernel: semantics spec

This is the binding spec for `QGuiApplication`/`QApplication`, `QWidget`, input routing, focus, popups, modality, shortcuts, layouts and the test harness. Where it is silent, follow PyQt5's documented behaviour. Where it differs from Qt on purpose, it says so and gives the reason.

## 1. Application objects
- `kestrelui.gui.QGuiApplication(QCoreApplication)` owns the platform. It is created with `createPlatform()`; `KESTRELUI_PLATFORM=offscreen` selects the test platform. It installs a `PlatformEventDispatcher` for the main thread:
  - `processNative(t)` calls `platform.waitEvents(t)` and sends each raw event to `self._handleRawEvent`.
  - `wakeUp()` calls `platform.wakeUp()`.
- `QGuiApplication` provides:
  - **Screens:** `primaryScreen`, `screens`, and the `screenAdded`/`screenRemoved` signals. `QScreen` exposes `geometry`, `availableGeometry`, `devicePixelRatio`, `logicalDotsPerInch` (96 × dpr), `refreshRate` and `name`.
  - **Clipboard:** `clipboard()`, a `QClipboard` with native plain text, application-local MIME, and a primary-selection buffer.
  - **Input state:** `keyboardModifiers`, `queryKeyboardModifiers`, `mouseButtons`.
  - **Cursors:** `setOverrideCursor`, `changeOverrideCursor`, `restoreOverrideCursor`, `overrideCursor`. It also installs the `QCursor._provider` hook.
  - **Input method:** `inputMethod()`, a `QInputMethod` with `update(queries)`, `show`, `hide`, `isVisible` and `reset`.
  - **Look:** `font`/`setFont`, `palette`/`setPalette`.
  - **Windows:** `focusWindow`, `topLevelWindows`, `lastWindowClosed`, `setQuitOnLastWindowClosed`.
  - **State:** `applicationState`/`applicationStateChanged`.
  - **Timings and thresholds:** `doubleClickInterval` = 400 ms, `startDragDistance` = 10 logical px, `startDragTime` = 500 ms, `cursorFlashTime` = 1060 ms, `wheelScrollLines` = 3, `keyboardInputInterval` = 400 ms.
  - **Other:** `setApplicationDisplayName` and `setDesktopSettingsAware`.
- `kestrelui.widgets.QApplication(QGuiApplication)` adds:
  - `style`/`setStyle`, application-wide `styleSheet`/`setStyleSheet`
  - `focusWidget`, `activeWindow`/`setActiveWindow`, `activePopupWidget`, `activeModalWidget`
  - `topLevelWidgets`, `allWidgets`, `widgetAt(pos)`
  - `focusChanged(old, new)`, `closeAllWindows`, `beep`, `setEffectEnabled`/`isEffectEnabled`
  - `exec()` and `exec_()`
- Constructing a widget before a `QApplication` exists raises `RuntimeError("Must construct a QApplication before a QWidget")`.

## 2. QWidget basics
- **Style sheets.** A local `setStyleSheet()` applies to the widget and its descendants. See the [supported syntax and properties](MIGRATING_FROM_PYQT5.md#style-sheets).
- `QWidget(parent=None, flags=Qt.WindowType(0))`. `isWindow()` is True when there is no parent, or when the flags include the `Window` bit (`Dialog`, `Popup`, `Tool` and `ToolTip` all have it). Only windows get a `PlatformWindow`, and it is created lazily on the first show (`create()`, `winId()`).
- **Window kinds.** `Qt.Popup` maps to `WindowKind.POPUP` and `Qt.ToolTip` to `TOOLTIP`. `Qt.Dialog`, or a parented window that is not a popup, maps to `DIALOG` and is made modal-for its parent's window when it is modal. Everything else is `NORMAL`.
  - `FramelessWindowHint` maps to `FRAMELESS`, `WindowStaysOnTopHint` to `STAYS_ON_TOP`, and `WA_TranslucentBackground` to `TRANSPARENT`.
  - A window is `RESIZABLE` unless its minimum size equals its maximum size.
- **Geometry.** `geometry()` is relative to the parent; for a window it is the client area in global logical coordinates, and `frameGeometry()` is the same as `geometry()` for now.
  - Accessors: `pos`, `size`, `rect`, `x`, `y`, `width`, `height`; `move`, `resize`, `setGeometry`.
  - Size bounds: `minimumSize`/`maximumSize` (default 0..16777215), `setFixedSize`/`Width`/`Height`, `sizeIncrement`, `baseSize`.
  - Sizing hints: `sizeHint()` and `minimumSizeHint()`, both virtual. The defaults return the layout's hint, or an invalid `QSize(-1, -1)` when there is no layout.
  - Policy: `sizePolicy`/`setSizePolicy`, `updateGeometry()`, `adjustSize()`, `contentsMargins`/`setContentsMargins`, `contentsRect`.
  - Size clamping: setting a size clamps it to the minimum and maximum. A window keeps its platform minimum and maximum in sync.
  - Event timing: Move and Resize events go out immediately when the widget is visible. When it is hidden, a single pending Move/Resize pair is sent just before the Show event (`WA_PendingMoveEvent`/`WA_PendingResizeEvent`).
- **Visibility, following Qt exactly:**
  - Widgets start hidden. `show()`/`setVisible(True)` on a window shows it. A child becomes visible when its parent becomes visible, unless it was explicitly hidden (`WA_WState_ExplicitShowHide` together with `WA_WState_Hidden`).
  - A child added to an already-visible parent stays hidden until `show()`. Adding it to a layout schedules that show automatically, the way Qt's `addChildWidget` does.
  - `isVisible()` means effectively visible (the widget and all its ancestors). `isHidden()` means explicitly hidden. `isVisibleTo(ancestor)`.
  - On the first show, `ensurePolished()` runs: the style's `polish(widget)` and a `Polish` event.
  - A window shown without an explicit size gets `adjustSize()`: the layout's `sizeHint`, clamped to 2/3 of the available screen.
  - A window shown without an explicit position is centred on its parent window, or on the primary screen if it has none.
- **Window API.**
  - Title and icon: `setWindowTitle`/`windowTitle`/`windowTitleChanged`, `setWindowIcon`.
  - Flags and modality: `setWindowFlags` (recreates the platform window if it is visible), `windowFlags`, `setWindowFlag`, `setWindowModality`, `isModal`.
  - State: `setWindowState`, `windowState`, `showMaximized`/`showMinimized`/`showFullScreen`/`showNormal`, `isMaximized`, and so on.
  - Stacking and activation: `raise_`, `lower`, `stackUnder`, `activateWindow`, `isActiveWindow`.
  - Opacity: `setWindowOpacity`/`windowOpacity`.
  - Closing: `close()` sends a `QCloseEvent`. If the event is accepted, the widget is hidden; with `WA_DeleteOnClose` it is then deleted with `deleteLater`. When the last visible primary window closes, `lastWindowClosed` is emitted and, if `quitOnLastWindowClosed` is set, the application quits. Windows of type Popup, ToolTip and Tool do not count as primary windows.
  - A platform `CLOSE_REQUESTED` event calls `close()`. It is ignored while the window is blocked by a modal window.
- **Coordinate mapping:** `mapTo`, `mapFrom`, `mapToParent`, `mapFromParent`, `mapToGlobal`, `mapFromGlobal`. They accept both `QPoint` and `QPointF` and return the same type they were given. Also `window()`, `parentWidget()`, `childAt(pos)` (topmost visible child, skipping `WA_TransparentForMouseEvents`), and `underMouse()`.
- **Stacking.** The order of `children()` among widget siblings is the stacking order; later means on top. `raise_` and `lower` reorder it.
- **Enabled state.** `setEnabled`/`setDisabled`/`isEnabled()`, where `isEnabled()` also requires every ancestor to be enabled, and `isEnabledTo`. A change sends `EnabledChange` to the widget and its descendants. Disabled widgets receive no mouse, key or wheel input. Those events are swallowed, not passed to the parent. If the focus widget becomes disabled, focus moves to the next widget in the chain.
- **Font and palette.** Values are resolved through the parent chain. Only explicitly set attributes override inherited ones (`QFont.resolve`/`QPalette.resolve`). A change sends `FontChange`/`PaletteChange` to the widget and its descendants that do not set the value themselves. Related API: `fontMetrics()`, `fontInfo()`, `setForegroundRole`/`setBackgroundRole`, `setAutoFillBackground`.
- **Supported attributes** (`setAttribute`/`testAttribute`):
  - `WA_DeleteOnClose`, `WA_TransparentForMouseEvents`, `WA_Hover`, `WA_UnderMouse`
  - `WA_NoSystemBackground`, `WA_OpaquePaintEvent`, `WA_TranslucentBackground`, `WA_StyledBackground`
  - `WA_InputMethodEnabled`, `WA_ShowWithoutActivating`, `WA_NoMousePropagation`, `WA_MouseTracking` (set by `setMouseTracking`)
  - `WA_SetFont`, `WA_SetPalette`, `WA_SetCursor`, `WA_KeyCompression` (ignored)
  - `WA_AlwaysShowToolTips`, `WA_Disabled`, `WA_WState_Visible`, `WA_WState_Hidden`, `WA_WState_ExplicitShowHide`, `WA_DontShowOnScreen`
  - `WA_QuitOnClose` (default on)
- **Other API:**
  - Tooltips and help text: `setToolTip`, `toolTip`, `setToolTipDuration`, `setStatusTip`, `setWhatsThis`.
  - Properties: `setProperty`, inherited from `QObject`.
  - Actions: `addAction`/`addActions`/`insertAction`/`removeAction`/`actions` (the storage lives here; `QAction` itself comes in P5), and `setContextMenuPolicy` / `customContextMenuRequested`.
  - Scrolling: `scroll(dx, dy)`, which may simply repaint the area.
  - Capturing: `grab(rect=QRect(0,0,-1,-1)) -> QPixmap`, and `render(target: QPainter | QPaintDevice, targetOffset, sourceRegion, flags)`.

## 3. Painting
- `update()`, `update(rect)`, `update(x,y,w,h)` and `update(region)` merge into the window's dirty region and post one `UpdateRequest` to the window. All of these do nothing for invisible widgets and while `updatesEnabled()` is False. `repaint(...)` paints synchronously.
- **Paint pass** (`QWidget._paintWindow(dirty: QRegion)`):
  1. Get `surface = platformWindow.backingStore()` and its canvas. Save the canvas and scale it by dpr.
  2. Clip to the dirty region. Clear to transparent first when `WA_TranslucentBackground` is set; otherwise fill the window's Window palette colour.
  3. Walk the tree in pre-order: a parent before its children, siblings from bottom to top. For every visible, non-`WA_DontShowOnScreen` widget whose rect intersects the dirty region:
     - Translate to the widget's position in the window.
     - Clip to `widget.rect() ∩ dirty ∩ every ancestor's rect`.
     - If `autoFillBackground` is set, fill the `backgroundRole` brush.
     - Send a `QPaintEvent(region ∩ rect, in widget coordinates)`.
  4. A `QPainter(widget)` is valid only inside that widget's `paintEvent`. Elsewhere `begin()` returns False and logs a warning.
  5. Restore the canvas and call `flush` with the dirty rects scaled to physical pixels and rounded out.
- Opaque-children culling and real scrolling come later. Keep the pass simple and correct.
- `grab()` renders through the same code into an offscreen `QPixmap` at the window's dpr. Pixel tests use it.

## 4. Raw event translation (`QGuiApplication._handleRawEvent`)
The platform window id maps to its window widget. Events for unknown or destroyed windows are dropped.

### 4.1 Mouse
- **Choosing the receiver.**
  - If any popup is open, mouse events go to the topmost popup's window, with coordinates converted to it, even when the pointer is elsewhere.
  - Otherwise the receiver is `childAt(pos)` in the window, or the window itself.
  - If that widget is blocked by modality, the event is dropped, and a press calls `QApplication.beep()` and activates the modal window.
- **Implicit grab.** The widget that accepts a press becomes the grabber until every button is released. Moves and releases go to it, in its coordinates. `grabMouse()` and `releaseMouse()` set an explicit grabber that takes precedence.
- **Propagation.** If a widget ignores a mouse event (`isAccepted()` is False after `event()` returns), the event goes up the chain to each ancestor in turn, with coordinates remapped, stopping at the window or at a widget with `WA_NoMousePropagation`. A press that nobody accepts creates no grab.
- **Double click.** A second press within `doubleClickInterval` and 8 logical px of the first, on the same widget with the same button, is delivered as `MouseButtonDblClick` instead of `MouseButtonPress`. The sequence is Press, Release, DblClick, Release. KestrelUI decides this itself, ignoring the platform's `clicks` value, so behaviour is the same on every platform.
- **Move events.** A move with no buttons held reaches only widgets that have mouse tracking. While a grab is active, moves go to the grabber whatever its tracking setting. `WA_Hover` widgets get `HoverEnter`, `HoverMove` and `HoverLeave`.
- **Enter and leave.** KestrelUI keeps the chain of widgets under the mouse. When it changes, `Leave` goes to the widgets that dropped out (deepest first) and `Enter` to the new ones (outermost first), each with `WA_UnderMouse` updated.
  - While a grab is active, enter and leave are frozen and recomputed on release.
  - A platform `LEAVE` sends Leave to the whole chain.
  - The effective cursor is the nearest `cursor()` set in the chain, or the override cursor. The platform cursor is updated when that changes.
- **Context menu.** A right-button press is delivered normally. Its release is followed by `QContextMenuEvent(Mouse)` to the widget under the mouse, which propagates while ignored. The menu key sends `QContextMenuEvent(Keyboard)` to the focus widget.
  - With `CustomContextMenu` policy, `customContextMenuRequested` is emitted instead.
  - With `ActionsContextMenu` policy, a `QMenu` of `actions()` is shown (P5).
  - With `NoContextMenu`, the widget is skipped.
- **Wheel.** The wheel event goes to the widget under the mouse, not the grabber, and propagates while ignored. Platform notches become `angleDelta` = notches × 120, and `pixelDelta` is set when the platform reports `precise`. Shift+wheel is not converted to horizontal here; scroll widgets decide that.

### 4.2 Keyboard and text
- **Receiver.** Key events go to the focus widget of the active popup if there is one, otherwise of the active window, otherwise to the window itself.
- **Shortcuts first.** `ShortcutOverride` is sent to the receiver. If it is accepted, the key goes to the receiver as a normal key. Otherwise the shortcut map (§6) gets a chance, and if a shortcut fires, the key is consumed.
- **Delivery.** If the key is not consumed, a `KeyPress` goes to the receiver and propagates up while ignored, stopping at the window. `QWidget.event()` handles Tab and Backtab (without Ctrl or Alt) by calling `focusNextPrevChild` before `keyPressEvent`. A widget that wants Tab can override `event()`, as in Qt.
- **Text.**
  - When the focus widget has `WA_InputMethodEnabled` (line edits and text editors set it):
    - SDL text input is started.
    - A `KeyEvent` immediately followed by a `TextInputEvent` from the same `waitEvents` batch becomes one `QKeyEvent` carrying that text.
    - A `TextInputEvent` with no preceding key event in the batch (an IME commit) becomes `QInputMethodEvent(commitString=text)`.
    - A `TextEditingEvent` becomes `QInputMethodEvent(preedit, [Attribute(Cursor, cursor, 1), Attribute(TextFormat, 0, len, underline)])`.
  - Otherwise text input is stopped, and the `QKeyEvent` text is synthesized from the key and Shift for printable keys:
    - Letters are lower case, or upper case with Shift or Caps Lock.
    - Digits and punctuation follow the US layout.
    - Control characters cover Return (`\r`), Tab, Backspace (`\x08`) and Escape.
    - With Ctrl, text is empty except for the Ctrl+letter control codes, as Qt does on X11.
    - **Documented limitation:** this text is layout-approximate.
- **Cursor rectangle.** After any `QInputMethod.update(Qt.ImCursorRectangle)`, and after focus changes, KestrelUI queries the focus widget's `inputMethodQuery(ImCursorRectangle)`, maps it to window coordinates and calls `platform.setTextInputRect`.

### 4.3 Window events
- **Platform state.**
  - `SHOWN`/`HIDDEN`/`EXPOSED` force an `update()` of the whole window.
  - `RESIZED` resizes the window widget, which sends a Resize event and triggers a layout. `MOVED` updates its position.
  - `DPR_CHANGED` sends `ScreenChangeInternal` (and `DevicePixelRatioChange`) and repaints everything.
- **Focus and activation.** `FOCUS_IN` makes the window active and sends `WindowActivate` and `ActivationChange` to every widget in it. It also restores focus to the window's last focus widget, or to the first widget in the chain that takes Tab focus, with `ActiveWindowFocusReason`. `FOCUS_OUT` sends `WindowDeactivate` and a `FocusOut` with `ActiveWindowFocusReason` to the focus widget, which stays remembered as the window's focus widget.
- **Window state.** `MINIMIZED`/`MAXIMIZED`/`RESTORED` send `QWindowStateChangeEvent`.
- **Quit request.** `QuitRequestedEvent` calls `closeAllWindows()`, and the application quits if all of them closed.

## 5. Focus
- `focusPolicy` defaults to `NoFocus`. Also: `setFocus(reason=OtherFocusReason)`, `clearFocus`, `hasFocus`, `focusWidget()` (the window's focus widget), `setFocusProxy`/`focusProxy`, `nextInFocusChain`/`previousInFocusChain`, the static `QWidget.setTabOrder(a, b)`, and `focusNextChild`/`focusPreviousChild`/`focusNextPrevChild(next)`.
- **Focus chain.** Each window has a circular chain of its descendant widgets in creation order. Reparenting moves a widget's subtree to the new window's chain, at the end. `setTabOrder(a, b)` moves `b`, together with its focus-proxy children, directly after `a`.
- **Tab traversal** takes the next widget in the chain that is visible, enabled and has `TabFocus` in its policy, following focus proxies.
- **Click focus.** A press on a widget gives focus, with `MouseFocusReason`, to the first widget up the parent chain, the widget itself included, whose policy includes `ClickFocus`. This happens before the press is delivered. A press on a `NoFocus` area leaves focus where it was.
- **Wheel focus.** Wheel focus follows the same rule with `WheelFocus`.
- **Events.** A focus change sends `FocusOut` to the old widget, then `FocusIn` to the new one, then emits `QApplication.focusChanged(old, new)`.
  - Calling `setFocus` in a window that is not active only records the focus widget. No events are sent until the window is activated.
  - When the focus widget is hidden, disabled or deleted, focus moves to the next widget in the chain that accepts Tab focus, with `OtherFocusReason`.
- **Popups.** A popup gets keyboard focus, and its window's focus widget receives the keys. When the popup opens, the previous focus widget gets `FocusOut(PopupFocusReason)`; when the popup closes, it gets `FocusIn(PopupFocusReason)` back. Its window stays active throughout, and no `WindowDeactivate` is sent.

## 6. Shortcuts
- `QShortcut(key, parent, member=None, ambiguousMember=None, context=Qt.WindowShortcut)` provides `activated`, `activatedAmbiguously`, `setKey`, `setEnabled`, `setAutoRepeat`, `setContext` and `id`.
- **The shortcut map.**
  - **Chords.** A shortcut can be a sequence of up to 4 chords. While a partial sequence is pending, its key presses are consumed, and the state resets after a 1.5 s timeout or when a key does not match.
  - **Context.** `WindowShortcut` is active when the shortcut's parent widget is in the active window and visible. `WidgetShortcut` needs the parent to have focus. `WidgetWithChildrenShortcut` needs the focus widget to be the parent or one of its descendants. `ApplicationShortcut` is always active unless a modal window blocks the parent.
  - **Firing.** One match fires `QShortcutEvent` to the shortcut, which emits `activated`. Several matches emit `activatedAmbiguously` on each of them, in turn, on repeated presses.
- **Mnemonics.** A widget whose text contains `&X` registers `Alt+X`. `QPushButton` clicks itself. A `QLabel` with a buddy focuses the buddy; this is wired in P4.

## 7. Popups and modality
- **Popups.**
  - Showing a `Qt.Popup` window pushes it onto the popup stack, opens its platform window with `WindowKind.POPUP` at its global position, and routes all mouse and key input to it.
  - A press outside every popup closes the whole stack, topmost first, and is **consumed**. Clicking a combo box while its own popup is open therefore closes the popup and does not reopen it. Qt tracks this with `WA_NoMouseReplay`.
  - When a popup is hidden it is removed from the stack.
  - Escape is not special in the kernel. `QMenu` and the combo popup handle it themselves.
- **Modality.** `windowModality` may be `NonModal`, `WindowModal` or `ApplicationModal`. Blocking is checked on every input event.
  - An application-modal window blocks every other window except its own child windows and popups.
  - A window-modal window blocks its parent window chain.
  - The window shown last wins.
  - `QDialog.exec()` (P5) runs a nested `QEventLoop`.

## 8. Layouts (`kestrelui.widgets.layout`)
- `QSizePolicy` covers the policies (`Fixed`, `Minimum`, `Maximum`, `Preferred`, `Expanding`, `MinimumExpanding`, `Ignored`) built from the Grow/Expand/Shrink/Ignore flags, horizontal and vertical stretch, `setHeightForWidth`, `setRetainSizeWhenHidden` and `controlType`. The default is `Preferred`/`Preferred`.
- **Item classes.** `QLayoutItem` provides `sizeHint`, `minimumSize`, `maximumSize`, `expandingDirections`, `setGeometry`, `geometry`, `isEmpty`, `hasHeightForWidth`, `heightForWidth`, `minimumHeightForWidth`, `alignment`/`setAlignment`, `widget`, `layout`, `spacerItem` and `invalidate`. Subclasses:
  - `QSpacerItem(w, h, hPolicy, vPolicy)`.
  - `QWidgetItem(widget)`:
    - Its hints are the widget's own hints, combined Qt-style. With a minimum size set, the effective minimum is that size; otherwise it is `minimumSizeHint`, unless the policy ignores it (Ignored, or no Shrink flag means minimum = hint). The result is bounded by `maximumSize`.
    - It counts as empty when the widget is hidden and does not retain its size.
- `QLayout(QObject, QLayoutItem)` provides:
  - `contentsMargins`/`setContentsMargins`. A top-level layout defaults to the style's `PM_LayoutLeftMargin` and its siblings, which is 16 under Kestrel. A nested layout defaults to 0.
  - `spacing`/`setSpacing`, defaulting to `PM_LayoutHorizontalSpacing`/`VerticalSpacing`, which is 8 under Kestrel.
  - `addWidget`, `addItem`, `addLayout`. These reparent the widget to the layout's parent widget and schedule its show if that parent is visible.
  - `removeWidget`, `removeItem`, `indexOf`, `count`, `itemAt`, `takeAt`, `replaceWidget`, `setAlignment(widget | layout, alignment)`, `setSizeConstraint`, `setEnabled`, `activate`, `update`, `invalidate`, `parentWidget`, `totalSizeHint`, and so on.
- **Layout requests.** `QWidget.setLayout(layout)`.
  - The widget's `updateGeometry()` invalidates its layout and posts a single `LayoutRequest` to the parent (or to the window, for top-levels).
  - On a `LayoutRequest`, the layout activates and sets the geometry of every child inside `contentsRect` minus the layout margins.
  - A Resize of the widget activates its layout synchronously.
  - A window's minimum and maximum size follow the layout through `SetDefaultConstraint`.
- **Distribution algorithm** (box layouts and each grid axis):
  1. Each item has min ≤ hint ≤ max, a stretch, and grow, expand and shrink flags.
  2. If the space is at most the sum of minimums, every item gets its minimum (the content overflows).
  3. If the space is below the sum of hints, shrink the items that have the Shrink flag. Each gives up an amount proportional to its own (hint − min), and none goes below its minimum.
  4. If the space is at least the sum of hints, items with stretch > 0 share the space left after the zero-stretch items take their hints, in proportion to stretch, with each item's hint as a lower bound (an item whose proportional share is below its hint keeps its hint and drops out of the sharing). So stretches [1,2,1] with hints 100 in 400 give [100,200,100], not an equal split of the surplus. When every stretch is 0, it goes to items with the Expand flag, split equally. When none expand, it goes to items with the Grow flag, split equally. When none grow, it stays unused and the items are aligned to the layout's alignment.
  5. Items are capped at their maximum, and the leftover is redistributed by the same rule among the items that are still uncapped.
  6. All sizes are integers. Rounding remainders go to items in order, the first item first.

  Spacing goes between non-empty items only. `addSpacing` inserts a fixed `QSpacerItem`. `addStretch(n)` inserts an expanding spacer with stretch n.
- **Layout classes.**
  - `QBoxLayout`/`QHBoxLayout`/`QVBoxLayout`: direction (LeftToRight, RightToLeft, TopToBottom, BottomToTop), `insert*`, `setStretch`, `setStretchFactor(widget | layout, n)`, `addStrut`.
  - `QGridLayout`: `addWidget(w, row, col, rowSpan=1, colSpan=1, alignment)`, `setRowStretch`/`setColumnStretch`, `setRowMinimumHeight`/`setColumnMinimumWidth`, `setHorizontalSpacing`/`setVerticalSpacing`, `rowCount`/`columnCount`, `itemAtPosition`, `getItemPosition`, `cellRect`. A spanning item spreads its extra need across the columns it spans in proportion to their stretch, or equally.
  - `QFormLayout`: `addRow` (label + field, a single widget, or str + field), `insertRow`, `removeRow`, `setLabelAlignment`, `setFormAlignment`, `setFieldGrowthPolicy` (`AllNonFixedFieldsGrow` by default), `setRowWrapPolicy` (DontWrapRows, WrapLongRows, WrapAllRows), `labelForField`, `rowCount`, `setHorizontalSpacing`/`setVerticalSpacing`, `itemAt(row, role)`, `getWidgetPosition`. A label created from a string is a `QLabel`, and its buddy is set to the field.
  - `QStackedLayout`: `addWidget`, `insertWidget`, `setCurrentIndex`/`currentIndex`, `setCurrentWidget`/`currentWidget`, `count`, `currentChanged`, `widgetRemoved`, `setStackingMode` (StackOne, StackAll).
- **Height for width.** `QBoxLayout` and `QGridLayout` support items whose height depends on their width, such as a word-wrapped `QLabel`. A top-level window's minimum height follows its width when its layout has height-for-width.

## 9. Style infrastructure
- `QStyle` (QObject) is the abstract API.
  - Enums: `PrimitiveElement`, `ControlElement`, `ComplexControl`, `SubElement`, `SubControl`, `PixelMetric`, `StyleHint`, `ContentsType`, `StandardPixmap`, `State` flags.
  - Methods: `drawPrimitive`, `drawControl`, `drawComplexControl`, `subElementRect`, `subControlRect`, `hitTestComplexControl`, `sizeFromContents`, `pixelMetric`, `styleHint`, `standardPalette`, `standardIcon`, `polish`/`unpolish` (for widget, palette and application), `itemTextRect`, `drawItemText`, `drawItemPixmap`, `generatedIconPixmap`, `layoutSpacing`, `combinedLayoutSpacing`, and the statics `visualRect`, `visualPos`, `alignedRect`, `sliderPositionFromValue`, `sliderValueFromPosition`.
- `QStyleOption` and its subclasses, with `initFrom(widget)`:
  - `QStyleOptionButton`, `QStyleOptionToolButton`, `QStyleOptionComboBox`, `QStyleOptionSpinBox`, `QStyleOptionSlider`, `QStyleOptionProgressBar`
  - `QStyleOptionFrame`, `QStyleOptionFocusRect`, `QStyleOptionTab`, `QStyleOptionTabWidgetFrame`, `QStyleOptionTabBarBase`, `QStyleOptionGroupBox`
  - `QStyleOptionMenuItem`, `QStyleOptionHeader`, `QStyleOptionViewItem`, `QStyleOptionToolBar`, `QStyleOptionDockWidget`, `QStyleOptionTitleBar`
  - `QStyleOptionComplex`, `QStyleOptionSizeGrip`, `QStyleOptionRubberBand`, `QStyleOptionGraphicsItem` (stub)
- Other classes: `QCommonStyle` (shared geometry logic), `QProxyStyle` (forwards to a base style), `QStylePainter`, and `QStyleFactory` (`keys()` returns `["Kestrel"]`, `create(name)`).
- `KestrelStyle(QCommonStyle)` implements STYLE.md. It takes every metric and colour from `kestrelui.gui.tokens` and the palette.

## 10. Test harness (`kestrelui.test`)
- `QTest` (all static):
  - Mouse: `mouseClick`, `mousePress`, `mouseRelease`, `mouseMove`, `mouseDClick(widget, button=LeftButton, modifier=NoModifier, pos=None (centre), delay=-1)`.
  - Keys: `keyClick`, `keyClicks(widget, text)`, `keyPress`, `keyRelease`, `keySequence`, `keyEvent`.
  - Waiting: `qWait(ms)` (runs the loop), `qWaitForWindowExposed`, `qWaitForWindowActive`.
  - Other: `qWarn`, `ignoreMessage`, and `QTest.inputMethod(widget, preedit=..., commit=...)`.
  
  **All of these inject *raw platform events* into the offscreen platform**, mapping widget coordinates to window coordinates, then process events. Tests therefore run through the real translation path. `keyClicks` sends KeyEvent and TextInputEvent pairs in one batch.
- `QSignalSpy(signal)` is list-like: each item is the argument list of one emission. It also has `wait(timeout)` and `signal`.
- `kestrelui.test.offscreen()` is a context manager and pytest fixture that creates the `QApplication` on the offscreen platform (dpr is a parameter) and tears down every window after the test. `grabWindow(widget) -> QImage` reads the last flushed frame.
- **Determinism:**
  - Tests run with animations off.
  - Double-click timing uses a clock injected into `QGuiApplication` (`_clock`), which tests can advance.
  - Font-dependent assertions use relations (wider, taller, fits), not absolute pixel counts.
