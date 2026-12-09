# PyQt5 API coverage

KiteUI 0.1.0 groups imports by the PyQt5 5.15 public module layout. The index includes
platform-specific classes. It lists top-level classes, plus selected compatibility names.
[PyQt5 class index](https://www.riverbankcomputing.com/static/Docs/PyQt5/sip-classes.html)

- **Implemented** means the primary API of the class is available. Individual overloads or behaviors may differ.
- **Partial** identifies a material limitation or a KiteUI-specific implementation.
- **Missing** means the name is unavailable in that module.

See the [migration guide](MIGRATING_FROM_PYQT5.md) for behavioral differences.

## QtCore

| Name | Implemented / partial / missing | Notes |
| --- | --- | --- |
| `PYQT_VERSION_STR` | partial | Returns the KiteUI release number. |
| `QAbstractAnimation` | implemented |  |
| `QAbstractEventDispatcher` | missing |  |
| `QAbstractItemModel` | partial | Model/view APIs with a subset of virtual methods and role handling. |
| `QAbstractListModel` | partial | Model/view APIs with a subset of virtual methods and role handling. |
| `QAbstractNativeEventFilter` | missing |  |
| `QAbstractProxyModel` | partial | Model/view APIs with a subset of virtual methods and role handling. |
| `QAbstractState` | missing |  |
| `QAbstractTableModel` | partial | Model/view APIs with a subset of virtual methods and role handling. |
| `QAbstractTransition` | missing |  |
| `QAnimationGroup` | implemented |  |
| `QBasicTimer` | implemented |  |
| `QBitArray` | missing |  |
| `QBuffer` | missing |  |
| `QByteArray` | missing |  |
| `QByteArrayMatcher` | missing |  |
| `QCalendar` | missing |  |
| `QCborError` | missing |  |
| `QCborStreamReader` | missing |  |
| `QCborStreamWriter` | missing |  |
| `QChildEvent` | implemented |  |
| `QCollator` | missing |  |
| `QCollatorSortKey` | missing |  |
| `QCommandLineOption` | missing |  |
| `QCommandLineParser` | missing |  |
| `QConcatenateTablesProxyModel` | missing |  |
| `QCoreApplication` | partial | Kite event dispatcher and platform integration. |
| `QCryptographicHash` | missing |  |
| `QDataStream` | missing |  |
| `QDate` | missing |  |
| `QDateTime` | missing |  |
| `QDeadlineTimer` | missing |  |
| `QDir` | partial | Common local filesystem operations and locations. |
| `QDirIterator` | missing |  |
| `QDynamicPropertyChangeEvent` | implemented |  |
| `QEasingCurve` | partial | Built-in curves, splines and custom curves with Kite interpolation. |
| `QElapsedTimer` | implemented |  |
| `QEvent` | partial | Common values and enumerations. |
| `QEventLoop` | partial | Kite event dispatcher and platform integration. |
| `QEventLoopLocker` | missing |  |
| `QEventTransition` | missing |  |
| `QFile` | missing |  |
| `QFileDevice` | missing |  |
| `QFileInfo` | partial | Common local filesystem operations and locations. |
| `QFileSelector` | missing |  |
| `QFileSystemWatcher` | missing |  |
| `QFinalState` | missing |  |
| `QGenericArgument` | missing |  |
| `QGenericReturnArgument` | missing |  |
| `QHistoryState` | missing |  |
| `QIODevice` | missing |  |
| `QIdentityProxyModel` | partial | Model/view APIs with a subset of virtual methods and role handling. |
| `QItemSelection` | implemented |  |
| `QItemSelectionModel` | implemented |  |
| `QItemSelectionRange` | implemented |  |
| `QJsonDocument` | missing |  |
| `QJsonParseError` | missing |  |
| `QJsonValue` | missing |  |
| `QLibrary` | missing |  |
| `QLibraryInfo` | missing |  |
| `QLine` | implemented |  |
| `QLineF` | implemented |  |
| `QLocale` | missing |  |
| `QLockFile` | missing |  |
| `QLoggingCategory` | missing |  |
| `QMargins` | implemented |  |
| `QMarginsF` | implemented |  |
| `QMessageAuthenticationCode` | missing |  |
| `QMessageLogContext` | missing |  |
| `QMessageLogger` | missing |  |
| `QMetaClassInfo` | missing |  |
| `QMetaEnum` | missing |  |
| `QMetaMethod` | missing |  |
| `QMetaObject` | missing |  |
| `QMetaProperty` | missing |  |
| `QMetaType` | missing |  |
| `QMimeData` | missing |  |
| `QMimeDatabase` | missing |  |
| `QMimeType` | missing |  |
| `QModelIndex` | implemented |  |
| `QMutex` | implemented |  |
| `QMutexLocker` | implemented |  |
| `QObject` | partial | Explicit destruction and Python signals, properties and object ownership. |
| `QObjectCleanupHandler` | missing |  |
| `QOperatingSystemVersion` | missing |  |
| `QParallelAnimationGroup` | implemented |  |
| `QPauseAnimation` | implemented |  |
| `QPersistentModelIndex` | implemented |  |
| `QPluginLoader` | missing |  |
| `QPoint` | implemented |  |
| `QPointF` | implemented |  |
| `QProcess` | missing |  |
| `QProcessEnvironment` | missing |  |
| `QPropertyAnimation` | implemented |  |
| `QRandomGenerator` | missing |  |
| `QReadLocker` | missing |  |
| `QReadWriteLock` | missing |  |
| `QRect` | implemented |  |
| `QRectF` | implemented |  |
| `QRecursiveMutex` | missing |  |
| `QRegExp` | missing |  |
| `QRegularExpression` | partial | Uses Python regular expressions. |
| `QRegularExpressionMatch` | partial | Uses Python regular expressions. |
| `QRegularExpressionMatchIterator` | missing |  |
| `QResource` | missing |  |
| `QRunnable` | missing |  |
| `QSaveFile` | missing |  |
| `QSemaphore` | missing |  |
| `QSemaphoreReleaser` | missing |  |
| `QSequentialAnimationGroup` | implemented |  |
| `QSettings` | partial | Kite JSON native format and an INI subset. |
| `QSharedMemory` | missing |  |
| `QSignalBlocker` | missing |  |
| `QSignalMapper` | missing |  |
| `QSignalTransition` | missing |  |
| `QSize` | implemented |  |
| `QSizeF` | implemented |  |
| `QSocketNotifier` | missing |  |
| `QSortFilterProxyModel` | partial | Model/view APIs with a subset of virtual methods and role handling. |
| `QStandardPaths` | partial | Common local filesystem operations and locations. |
| `QState` | missing |  |
| `QStateMachine` | missing |  |
| `QStorageInfo` | missing |  |
| `QStringListModel` | implemented |  |
| `QSysInfo` | missing |  |
| `QSystemSemaphore` | missing |  |
| `QT_VERSION_STR` | partial | Returns the KiteUI release number. |
| `QTemporaryDir` | missing |  |
| `QTemporaryFile` | missing |  |
| `QTextBoundaryFinder` | missing |  |
| `QTextCodec` | missing |  |
| `QTextDecoder` | missing |  |
| `QTextEncoder` | missing |  |
| `QTextStream` | missing |  |
| `QThread` | partial | Thread affinity and event loops with Python threading semantics. |
| `QThreadPool` | missing |  |
| `QTime` | missing |  |
| `QTimeLine` | missing |  |
| `QTimeZone` | missing |  |
| `QTimer` | partial | Timer types share the monotonic timer scheduler. |
| `QTimerEvent` | implemented |  |
| `QTranslator` | missing |  |
| `QTransposeProxyModel` | missing |  |
| `QUrl` | missing |  |
| `QUrlQuery` | missing |  |
| `QUuid` | missing |  |
| `QVariant` | missing |  |
| `QVariantAnimation` | implemented |  |
| `QVersionNumber` | missing |  |
| `QWaitCondition` | implemented |  |
| `QWinEventNotifier` | missing |  |
| `QWriteLocker` | missing |  |
| `QXmlStreamAttribute` | missing |  |
| `QXmlStreamAttributes` | missing |  |
| `QXmlStreamEntityDeclaration` | missing |  |
| `QXmlStreamEntityResolver` | missing |  |
| `QXmlStreamNamespaceDeclaration` | missing |  |
| `QXmlStreamNotationDeclaration` | missing |  |
| `QXmlStreamReader` | missing |  |
| `QXmlStreamWriter` | missing |  |
| `Qt` | partial | Common values and enumerations. |
| `pyqtBoundSignal` | partial | Kite signal and descriptor semantics. |
| `pyqtProperty` | partial | Kite signal and descriptor semantics. |
| `pyqtSignal` | partial | Kite signal and descriptor semantics. |
| `pyqtSlot` | partial | Kite signal and descriptor semantics. |
| `qVersion` | partial | Returns the KiteUI release number. |

## QtGui

| Name | Implemented / partial / missing | Notes |
| --- | --- | --- |
| `QAbstractOpenGLFunctions` | missing |  |
| `QAbstractTextDocumentLayout` | missing |  |
| `QActionEvent` | implemented |  |
| `QBackingStore` | missing |  |
| `QBitmap` | partial | Raster formats and in-memory image operations. |
| `QBrush` | partial | Skia raster drawing and a subset of paint operations. |
| `QClipboard` | partial | Native plain text and app-local rich clipboard data. |
| `QCloseEvent` | implemented |  |
| `QColor` | implemented |  |
| `QColorConstants` | missing |  |
| `QColorSpace` | missing |  |
| `QColorTransform` | missing |  |
| `QConicalGradient` | implemented |  |
| `QContextMenuEvent` | implemented |  |
| `QCursor` | implemented |  |
| `QDesktopServices` | partial | Desktop dispatch for string URLs. |
| `QDoubleValidator` | implemented |  |
| `QDrag` | missing |  |
| `QDragEnterEvent` | missing |  |
| `QDragLeaveEvent` | missing |  |
| `QDragMoveEvent` | missing |  |
| `QDropEvent` | missing |  |
| `QEnterEvent` | implemented |  |
| `QExposeEvent` | missing |  |
| `QFileOpenEvent` | missing |  |
| `QFocusEvent` | implemented |  |
| `QFont` | partial | Kite text engine and system font resolution. |
| `QFontDatabase` | partial | Kite text engine and system font resolution. |
| `QFontInfo` | partial | Kite text engine and system font resolution. |
| `QFontMetrics` | partial | Kite text engine and system font resolution. |
| `QFontMetricsF` | partial | Kite text engine and system font resolution. |
| `QGlyphRun` | missing |  |
| `QGradient` | implemented |  |
| `QGuiApplication` | partial | Kite event dispatcher and platform integration. |
| `QHelpEvent` | missing |  |
| `QHideEvent` | implemented |  |
| `QHoverEvent` | implemented |  |
| `QIcon` | partial | Raster formats and in-memory image operations. |
| `QIconDragEvent` | missing |  |
| `QIconEngine` | missing |  |
| `QImage` | partial | Raster formats and in-memory image operations. |
| `QImageIOHandler` | missing |  |
| `QImageReader` | missing |  |
| `QImageWriter` | missing |  |
| `QInputEvent` | implemented |  |
| `QInputMethod` | partial | SDL2 text input and IME bridge. |
| `QInputMethodEvent` | implemented |  |
| `QInputMethodQueryEvent` | implemented |  |
| `QIntValidator` | implemented |  |
| `QKeyEvent` | implemented |  |
| `QKeySequence` | partial | Common key sequences and platform shortcut conventions. |
| `QLinearGradient` | implemented |  |
| `QMatrix2x2` | missing |  |
| `QMatrix2x3` | missing |  |
| `QMatrix2x4` | missing |  |
| `QMatrix3x2` | missing |  |
| `QMatrix3x3` | missing |  |
| `QMatrix3x4` | missing |  |
| `QMatrix4x2` | missing |  |
| `QMatrix4x3` | missing |  |
| `QMatrix4x4` | missing |  |
| `QMouseEvent` | implemented |  |
| `QMoveEvent` | implemented |  |
| `QMovie` | missing |  |
| `QNativeGestureEvent` | missing |  |
| `QOffscreenSurface` | missing |  |
| `QOpenGLBuffer` | missing |  |
| `QOpenGLContext` | missing |  |
| `QOpenGLContextGroup` | missing |  |
| `QOpenGLDebugLogger` | missing |  |
| `QOpenGLDebugMessage` | missing |  |
| `QOpenGLFramebufferObject` | missing |  |
| `QOpenGLFramebufferObjectFormat` | missing |  |
| `QOpenGLPaintDevice` | missing |  |
| `QOpenGLPixelTransferOptions` | missing |  |
| `QOpenGLShader` | missing |  |
| `QOpenGLShaderProgram` | missing |  |
| `QOpenGLTexture` | missing |  |
| `QOpenGLTextureBlitter` | missing |  |
| `QOpenGLTimeMonitor` | missing |  |
| `QOpenGLTimerQuery` | missing |  |
| `QOpenGLVersionProfile` | missing |  |
| `QOpenGLVertexArrayObject` | missing |  |
| `QOpenGLWindow` | missing |  |
| `QPageLayout` | missing |  |
| `QPageSize` | missing |  |
| `QPagedPaintDevice` | missing |  |
| `QPaintDevice` | partial | Skia raster drawing and a subset of paint operations. |
| `QPaintDeviceWindow` | missing |  |
| `QPaintEngine` | missing |  |
| `QPaintEngineState` | missing |  |
| `QPaintEvent` | implemented |  |
| `QPainter` | partial | Skia raster drawing and a subset of paint operations. |
| `QPainterPath` | partial | Vector and raster geometry built on Skia. |
| `QPainterPathStroker` | partial | Vector and raster geometry built on Skia. |
| `QPalette` | implemented |  |
| `QPdfWriter` | missing |  |
| `QPen` | implemented |  |
| `QPicture` | missing |  |
| `QPictureIO` | missing |  |
| `QPixelFormat` | missing |  |
| `QPixmap` | partial | Raster formats and in-memory image operations. |
| `QPixmapCache` | missing |  |
| `QPlatformSurfaceEvent` | missing |  |
| `QPointingDeviceUniqueId` | missing |  |
| `QPolygon` | implemented |  |
| `QPolygonF` | implemented |  |
| `QQuaternion` | missing |  |
| `QRadialGradient` | implemented |  |
| `QRasterWindow` | missing |  |
| `QRawFont` | missing |  |
| `QRegExpValidator` | partial | Alias of QRegularExpressionValidator. Legacy QRegExp is unavailable. |
| `QRegion` | partial | Vector and raster geometry built on Skia. |
| `QRegularExpressionValidator` | partial | Uses Python regular expressions. |
| `QResizeEvent` | implemented |  |
| `QRgba64` | missing |  |
| `QScreen` | partial | Platform screen geometry, DPR, refresh rate and name. |
| `QScrollEvent` | missing |  |
| `QScrollPrepareEvent` | missing |  |
| `QSessionManager` | missing |  |
| `QShortcutEvent` | implemented |  |
| `QShowEvent` | implemented |  |
| `QStandardItem` | partial | Item roles and hierarchical mutation. Drag/drop transfer is unavailable. |
| `QStandardItemModel` | partial | Item roles and hierarchical mutation. Drag/drop transfer is unavailable. |
| `QStaticText` | implemented |  |
| `QStatusTipEvent` | implemented |  |
| `QStyleHints` | missing |  |
| `QSurface` | missing |  |
| `QSurfaceFormat` | missing |  |
| `QSyntaxHighlighter` | implemented |  |
| `QTabletEvent` | missing |  |
| `QTextBlock` | partial | Kite text model with Python code-point positions. |
| `QTextBlockFormat` | partial | Kite text model with Python code-point positions. |
| `QTextBlockGroup` | missing |  |
| `QTextBlockUserData` | implemented |  |
| `QTextCharFormat` | partial | Kite text model with Python code-point positions. |
| `QTextCursor` | partial | Kite text model with Python code-point positions. |
| `QTextDocument` | partial | Kite text model with Python code-point positions. |
| `QTextDocumentFragment` | partial | Kite text model with Python code-point positions. |
| `QTextDocumentWriter` | missing |  |
| `QTextFormat` | partial | Kite text model with Python code-point positions. |
| `QTextFragment` | partial | Kite text model with Python code-point positions. |
| `QTextFrame` | missing |  |
| `QTextFrameFormat` | missing |  |
| `QTextImageFormat` | missing |  |
| `QTextInlineObject` | missing |  |
| `QTextItem` | missing |  |
| `QTextLayout` | missing |  |
| `QTextLength` | missing |  |
| `QTextLine` | missing |  |
| `QTextList` | missing |  |
| `QTextListFormat` | missing |  |
| `QTextObject` | missing |  |
| `QTextObjectInterface` | missing |  |
| `QTextOption` | partial | Kite text model with Python code-point positions. |
| `QTextTable` | missing |  |
| `QTextTableCell` | missing |  |
| `QTextTableCellFormat` | missing |  |
| `QTextTableFormat` | missing |  |
| `QTouchDevice` | missing |  |
| `QTouchEvent` | missing |  |
| `QTransform` | partial | Vector and raster geometry built on Skia. |
| `QValidator` | implemented |  |
| `QVector2D` | missing |  |
| `QVector3D` | missing |  |
| `QVector4D` | missing |  |
| `QWhatsThisClickedEvent` | implemented |  |
| `QWheelEvent` | implemented |  |
| `QWindow` | missing |  |
| `QWindowStateChangeEvent` | implemented |  |

## QtWidgets

| Name | Implemented / partial / missing | Notes |
| --- | --- | --- |
| `QAbstractButton` | implemented |  |
| `QAbstractGraphicsShapeItem` | missing |  |
| `QAbstractItemDelegate` | implemented |  |
| `QAbstractItemView` | partial | Virtualized item rendering, editing and selection. Drag/drop transfer is unavailable. |
| `QAbstractScrollArea` | implemented |  |
| `QAbstractSlider` | implemented |  |
| `QAbstractSpinBox` | implemented |  |
| `QAction` | implemented |  |
| `QActionGroup` | implemented |  |
| `QApplication` | partial | Kite event dispatcher and platform integration. |
| `QBoxLayout` | implemented |  |
| `QButtonGroup` | implemented |  |
| `QCalendarWidget` | missing |  |
| `QCheckBox` | implemented |  |
| `QColorDialog` | partial | Kite-drawn choosers with common options. |
| `QColumnView` | partial | Miller columns, keyboard traversal, preview and horizontal scrolling. |
| `QComboBox` | partial | Kite text engine, with common editing, completions and popup behavior. |
| `QCommandLinkButton` | missing |  |
| `QCommonStyle` | partial | Kite style primitives, metrics and options. |
| `QCompleter` | implemented |  |
| `QDataWidgetMapper` | partial | Record navigation, user-property mappings, delegates and submit policies. |
| `QDateEdit` | missing |  |
| `QDateTimeEdit` | missing |  |
| `QDesktopWidget` | missing |  |
| `QDial` | implemented |  |
| `QDialog` | implemented |  |
| `QDialogButtonBox` | implemented |  |
| `QDirModel` | missing |  |
| `QDockWidget` | partial | Docked layout and visibility. Floating and interactive relocation are unavailable. |
| `QDoubleSpinBox` | partial | Locale-independent number entry. |
| `QErrorMessage` | missing |  |
| `QFileDialog` | partial | Kite-drawn choosers with common options. |
| `QFileIconProvider` | partial | Kite vector icons and local file type descriptions. |
| `QFileSystemModel` | partial | Synchronous cached listing with no filesystem watcher. |
| `QFocusFrame` | missing |  |
| `QFontComboBox` | missing |  |
| `QFontDialog` | partial | Kite-drawn choosers with common options. |
| `QFormLayout` | implemented |  |
| `QFrame` | partial | Kite windowing, painting and focus. See the migration guide. |
| `QGesture` | missing |  |
| `QGestureEvent` | missing |  |
| `QGestureRecognizer` | missing |  |
| `QGraphicsAnchor` | missing |  |
| `QGraphicsAnchorLayout` | missing |  |
| `QGraphicsBlurEffect` | missing |  |
| `QGraphicsColorizeEffect` | missing |  |
| `QGraphicsDropShadowEffect` | missing |  |
| `QGraphicsEffect` | missing |  |
| `QGraphicsEllipseItem` | missing |  |
| `QGraphicsGridLayout` | missing |  |
| `QGraphicsItem` | missing |  |
| `QGraphicsItemGroup` | missing |  |
| `QGraphicsLayout` | missing |  |
| `QGraphicsLayoutItem` | missing |  |
| `QGraphicsLineItem` | missing |  |
| `QGraphicsLinearLayout` | missing |  |
| `QGraphicsObject` | missing |  |
| `QGraphicsOpacityEffect` | missing |  |
| `QGraphicsPathItem` | missing |  |
| `QGraphicsPixmapItem` | missing |  |
| `QGraphicsPolygonItem` | missing |  |
| `QGraphicsProxyWidget` | missing |  |
| `QGraphicsRectItem` | missing |  |
| `QGraphicsRotation` | missing |  |
| `QGraphicsScale` | missing |  |
| `QGraphicsScene` | missing |  |
| `QGraphicsSceneContextMenuEvent` | missing |  |
| `QGraphicsSceneDragDropEvent` | missing |  |
| `QGraphicsSceneEvent` | missing |  |
| `QGraphicsSceneHelpEvent` | missing |  |
| `QGraphicsSceneHoverEvent` | missing |  |
| `QGraphicsSceneMouseEvent` | missing |  |
| `QGraphicsSceneMoveEvent` | missing |  |
| `QGraphicsSceneResizeEvent` | missing |  |
| `QGraphicsSceneWheelEvent` | missing |  |
| `QGraphicsSimpleTextItem` | missing |  |
| `QGraphicsTextItem` | missing |  |
| `QGraphicsTransform` | missing |  |
| `QGraphicsView` | missing |  |
| `QGraphicsWidget` | missing |  |
| `QGridLayout` | implemented |  |
| `QGroupBox` | implemented |  |
| `QHBoxLayout` | implemented |  |
| `QHeaderView` | partial | Versioned Kite state format. |
| `QInputDialog` | implemented |  |
| `QItemDelegate` | implemented |  |
| `QItemEditorCreatorBase` | implemented | Base protocol for Python editor creators. |
| `QItemEditorFactory` | partial | Per-type editor registration and shared defaults for common value types. |
| `QKeyEventTransition` | missing |  |
| `QKeySequenceEdit` | missing |  |
| `QLCDNumber` | missing |  |
| `QLabel` | partial | Rich-text subset, mouse selection, and keyboard link navigation. |
| `QLayout` | implemented |  |
| `QLayoutItem` | implemented |  |
| `QLineEdit` | partial | Kite text engine, with common editing, completions and popup behavior. |
| `QListView` | partial | Virtualized item rendering, editing and selection. Drag/drop transfer is unavailable. |
| `QListWidget` | partial | Virtualized item rendering, editing and selection. Drag/drop transfer is unavailable. |
| `QListWidgetItem` | implemented |  |
| `QMacCocoaViewContainer` | missing |  |
| `QMainWindow` | partial | Versioned Kite state format. |
| `QMdiArea` | partial | Internal document activation, layout, scrolling and document tabs. |
| `QMdiSubWindow` | partial | Internal title bar, move and resize, window states and system menu. |
| `QMenu` | partial | Kite-drawn menus. Native menu bars and tear-off are unavailable. |
| `QMenuBar` | partial | Kite-drawn menus. Native menu bars and tear-off are unavailable. |
| `QMessageBox` | partial | Kite-drawn message boxes. aboutQt displays About KiteUI. |
| `QMouseEventTransition` | missing |  |
| `QOpenGLWidget` | missing |  |
| `QPanGesture` | missing |  |
| `QPinchGesture` | missing |  |
| `QPlainTextDocumentLayout` | missing |  |
| `QPlainTextEdit` | partial | Kite text engine and a subset of formatting, navigation and I/O. |
| `QProgressBar` | implemented |  |
| `QProgressDialog` | missing |  |
| `QProxyStyle` | partial | Kite style primitives, metrics and options. |
| `QPushButton` | implemented |  |
| `QRadioButton` | implemented |  |
| `QRubberBand` | missing |  |
| `QScrollArea` | implemented |  |
| `QScrollBar` | implemented |  |
| `QScroller` | missing |  |
| `QScrollerProperties` | missing |  |
| `QShortcut` | implemented |  |
| `QSizeGrip` | implemented |  |
| `QSizePolicy` | implemented |  |
| `QSlider` | implemented |  |
| `QSpacerItem` | implemented |  |
| `QSpinBox` | partial | Locale-independent number entry. |
| `QSplashScreen` | missing |  |
| `QSplitter` | partial | Versioned Kite state format. |
| `QSplitterHandle` | implemented |  |
| `QStackedLayout` | implemented |  |
| `QStackedWidget` | implemented |  |
| `QStandardItemEditorCreator` | partial | Python editor class constructor with explicit or inferred user property. |
| `QStatusBar` | implemented |  |
| `QStyle` | partial | Kite style primitives, metrics and options. |
| `QStyleFactory` | partial | Kite style primitives, metrics and options. |
| `QStyleHintReturn` | missing |  |
| `QStyleHintReturnMask` | missing |  |
| `QStyleHintReturnVariant` | missing |  |
| `QStyleOption` | implemented |  |
| `QStyleOptionButton` | implemented |  |
| `QStyleOptionComboBox` | implemented |  |
| `QStyleOptionComplex` | implemented |  |
| `QStyleOptionDockWidget` | implemented |  |
| `QStyleOptionFocusRect` | implemented |  |
| `QStyleOptionFrame` | implemented |  |
| `QStyleOptionGraphicsItem` | partial | Basic option state and exposed rectangle. Graphics View is unavailable. |
| `QStyleOptionGroupBox` | implemented |  |
| `QStyleOptionHeader` | implemented |  |
| `QStyleOptionMenuItem` | implemented |  |
| `QStyleOptionProgressBar` | implemented |  |
| `QStyleOptionRubberBand` | implemented |  |
| `QStyleOptionSizeGrip` | implemented |  |
| `QStyleOptionSlider` | implemented |  |
| `QStyleOptionSpinBox` | implemented |  |
| `QStyleOptionTab` | implemented |  |
| `QStyleOptionTabBarBase` | implemented |  |
| `QStyleOptionTabV4` | missing |  |
| `QStyleOptionTabWidgetFrame` | implemented |  |
| `QStyleOptionTitleBar` | implemented |  |
| `QStyleOptionToolBar` | implemented |  |
| `QStyleOptionToolBox` | missing |  |
| `QStyleOptionToolButton` | implemented |  |
| `QStyleOptionViewItem` | implemented |  |
| `QStylePainter` | partial | Kite style primitives, metrics and options. |
| `QStyledItemDelegate` | implemented |  |
| `QSwipeGesture` | missing |  |
| `QSystemTrayIcon` | missing |  |
| `QTabBar` | partial | North-facing tab strip. |
| `QTabWidget` | partial | North-facing tab strip. |
| `QTableView` | partial | Virtualized item rendering, editing and selection. Drag/drop transfer is unavailable. |
| `QTableWidget` | partial | Virtualized item rendering, editing and selection. Drag/drop transfer is unavailable. |
| `QTableWidgetItem` | implemented |  |
| `QTableWidgetSelectionRange` | implemented | Inclusive cell ranges and table selection integration. |
| `QTapAndHoldGesture` | missing |  |
| `QTapGesture` | missing |  |
| `QTextBrowser` | partial | Kite text engine and a subset of formatting, navigation and I/O. |
| `QTextEdit` | partial | Kite text engine and a subset of formatting, navigation and I/O. |
| `QTimeEdit` | missing |  |
| `QToolBar` | partial | Docked layout and visibility. Floating and interactive relocation are unavailable. |
| `QToolBox` | missing |  |
| `QToolButton` | implemented |  |
| `QToolTip` | implemented |  |
| `QTreeView` | partial | Virtualized item rendering, editing and selection. Drag/drop transfer is unavailable. |
| `QTreeWidget` | partial | Virtualized item rendering, editing and selection. Drag/drop transfer is unavailable. |
| `QTreeWidgetItem` | implemented |  |
| `QTreeWidgetItemIterator` | partial | Filtered pre-order traversal, signed stepping and Python iteration. |
| `QUndoCommand` | implemented | Reversible commands, macros, merging and obsolescence. |
| `QUndoGroup` | implemented | Active stack selection, signal forwarding and shared actions. |
| `QUndoStack` | implemented | Linear history, clean state, macros, undo limits and actions. |
| `QUndoView` | implemented | Selectable stack history with an initial entry and clean marker. |
| `QVBoxLayout` | implemented |  |
| `QWhatsThis` | missing |  |
| `QWidget` | partial | Kite windowing, painting and focus. See the migration guide. |
| `QWidgetAction` | implemented |  |
| `QWidgetItem` | implemented |  |
| `QWizard` | missing |  |
| `QWizardPage` | missing |  |

## KiteUI extensions

The compatibility modules also expose these KiteUI names.

| Module | Names |
| --- | --- |
| QtCore | `AbstractEventDispatcher`, `Property`, `Signal`, `SimpleEventDispatcher`, `Slot`, `delete`, `isDeleted`, `registerInterpolator`, `setAnimationsEnabled` |
| QtGui | `QTextDocumentLayout`, `QTextDocumentLite`, `kiteDarkPalette`, `kiteLightPalette` |
| QtWidgets | `KiteStyle`, `setDefaultLayoutMetrics` |
