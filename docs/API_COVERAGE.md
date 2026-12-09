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
| `QAbstractEventDispatcher` | partial | Thread-local dispatcher, blocking notifications, wakeup, interrupt, and native filters. |
| `QAbstractItemModel` | partial | Model/view API subset, including item MIME methods and role handling. |
| `QAbstractListModel` | partial | Model/view APIs with a subset of virtual methods and role handling. |
| `QAbstractNativeEventFilter` | partial | SDL2 callback with a borrowed SDL event address and optional consumption. |
| `QAbstractProxyModel` | partial | Model/view APIs with a subset of virtual methods and role handling. |
| `QAbstractState` | implemented | Active configuration, parent and machine access, and entry and exit hooks. |
| `QAbstractTableModel` | partial | Model/view APIs with a subset of virtual methods and role handling. |
| `QAbstractTransition` | implemented | Custom guards and actions, target sets, internal transitions, and animations. |
| `QAnimationGroup` | implemented |  |
| `QBasicTimer` | implemented |  |
| `QBitArray` | implemented | Packed bits, range fill, resize, counts, and bitwise operations. |
| `QBuffer` | partial | Random-access byte-array I/O. |
| `QByteArray` | partial | Mutable byte operations, numeric conversions and common encodings. |
| `QByteArrayMatcher` | implemented | Reusable byte-pattern searches, including offset and length overloads. |
| `QCalendar` | partial | Five calendar systems, date conversion, calendar-specific lengths, and built-in locale labels. |
| `QCborError` | missing |  |
| `QCborStreamReader` | missing |  |
| `QCborStreamWriter` | missing |  |
| `QChildEvent` | implemented |  |
| `QCollator` | partial | Unicode weights with German, Swedish and Spanish ordering, numeric mode and punctuation options. |
| `QCollatorSortKey` | implemented | Reusable keys with comparison and swap. |
| `QCommandLineOption` | partial | Aliases, value labels, defaults and help flags. |
| `QCommandLineParser` | partial | Qt-style options, positional arguments and built-in help and version handling. |
| `QConcatenateTablesProxyModel` | partial | Flat sources, minimum column count, source mapping, and remapped model notifications. |
| `QCoreApplication` | partial | Kite event dispatcher, platform integration and runtime translators. |
| `QCryptographicHash` | partial | MD5, SHA-1/2/3, Keccak and BLAKE2. MD4 is unsupported. |
| `QDataStream` | partial | Qt 5 binary formats for primitive values, geometry, dates, colors, URLs and a subset of QVariant. |
| `QDate` | partial | Proleptic Gregorian arithmetic, Julian days and Qt-style patterns. |
| `QDateTime` | partial | Millisecond timestamps, zone conversion and Qt patterns within Python's date range. |
| `QDeadlineTimer` | partial | Monotonic relative deadlines, remaining time and Forever. |
| `QDir` | partial | Common local filesystem operations and locations. |
| `QDirIterator` | partial | Local paths, name filters and recursive traversal. |
| `QDynamicPropertyChangeEvent` | implemented |  |
| `QEasingCurve` | partial | Built-in curves, splines and custom curves with Kite interpolation. |
| `QElapsedTimer` | implemented | Uses the existing monotonic clock. |
| `QEvent` | partial | Common values and enumerations. |
| `QEventLoop` | partial | Kite event dispatcher, platform integration and application style sheets. |
| `QEventLoopLocker` | partial | Quit locks for application, worker and local event loops. |
| `QEventTransition` | implemented | Observe QObject events by type and source through an event filter. |
| `QFile` | partial | Local byte files and read-only mounted resources. |
| `QFileDevice` | partial | File descriptors, error reporting, resizing and permissions. |
| `QFileInfo` | partial | Common local filesystem operations and locations. |
| `QFileSelector` | missing |  |
| `QFileSystemWatcher` | partial | Polling file metadata and directory listings. |
| `QFinalState` | implemented | Signals completion of an exclusive or parallel state configuration. |
| `QGenericArgument` | implemented | Typed Python value for meta-object calls. |
| `QGenericReturnArgument` | implemented | Return-value marker for direct and blocking calls. |
| `QHistoryState` | implemented | Shallow and deep history with a customizable first-entry transition. |
| `QIODevice` | partial | Byte I/O, access modes and sequential or random-access devices. |
| `QIdentityProxyModel` | partial | Model/view APIs with a subset of virtual methods and role handling. |
| `QItemSelection` | implemented |  |
| `QItemSelectionModel` | implemented |  |
| `QItemSelectionRange` | implemented |  |
| `QJsonDocument` | partial | UTF-8 object and array documents with Python container interop. |
| `QJsonParseError` | partial | Syntax classification with a UTF-8 byte offset. |
| `QJsonValue` | partial | Typed JSON values with plain Python conversion. |
| `QLibrary` | partial | Host library probing and loading, plus ctypes symbol resolution and Python-call signatures. |
| `QLibraryInfo` | partial | Version reports KiteUI's package version. |
| `QLine` | implemented |  |
| `QLineF` | implemented |  |
| `QLocale` | partial | Built-in formatting and parsing data for 17 locales including C. |
| `QLockFile` | partial | PID and hostname lock files with timeout and stale recovery. |
| `QLoggingCategory` | partial | Category thresholds, severity overrides and wildcard rules. |
| `QMargins` | implemented |  |
| `QMarginsF` | implemented |  |
| `QMessageAuthenticationCode` | partial | Incremental HMAC over supported digest algorithms. |
| `QMessageLogContext` | partial | Source and category metadata passed to message handlers. |
| `QMessageLogger` | missing |  |
| `QMetaClassInfo` | implemented | Name and value entries on Python classes. |
| `QMetaEnum` | partial | Registered Python enum and flag descriptors. |
| `QMetaMethod` | partial | Signal and slot metadata and typed invocation. |
| `QMetaObject` | partial | Python introspection, affinity-aware invocation and slot autoconnection. |
| `QMetaProperty` | partial | Declared Python property access and notify metadata. |
| `QMetaType` | missing |  |
| `QMimeData` | implemented | Typed MIME values, formats, and lazy retrieval. |
| `QMimeDatabase` | partial | Built-in MIME catalog and format signatures, with filename, data, device and URL queries. |
| `QMimeType` | partial | Names, inheritance, extensions and icon hints from the built-in catalog. |
| `QModelIndex` | implemented |  |
| `QMutex` | implemented |  |
| `QMutexLocker` | implemented |  |
| `QObject` | partial | Explicit destruction, Python signals, ownership, metadata and translation. |
| `QObjectCleanupHandler` | partial | Track and explicitly delete QObject instances. |
| `QOperatingSystemVersion` | partial | Host OS families and version comparisons. |
| `QParallelAnimationGroup` | implemented |  |
| `QPauseAnimation` | implemented |  |
| `QPersistentModelIndex` | implemented |  |
| `QPluginLoader` | partial | Python module plugins with a kite_plugin_instance() factory. |
| `QPoint` | implemented |  |
| `QPointF` | implemented |  |
| `QProcess` | partial | Subprocess pipe threads, waits, and channel redirection. |
| `QProcessEnvironment` | partial | Copyable child process environment. |
| `QPropertyAnimation` | implemented |  |
| `QRandomGenerator` | partial | Seeded Python streams and system-backed random generation. |
| `QReadLocker` | implemented | Scope-based shared locking. |
| `QReadWriteLock` | implemented | Shared readers and exclusive writers with optional recursion. |
| `QRect` | implemented |  |
| `QRectF` | implemented |  |
| `QRecursiveMutex` | implemented | Python recursive mutex. |
| `QRegExp` | partial | Legacy regex dialects on Python re, with wildcard, fixed string and match state. |
| `QRegularExpression` | partial | Uses Python regular expressions. |
| `QRegularExpressionMatch` | partial | Uses Python regular expressions. |
| `QRegularExpressionMatchIterator` | missing |  |
| `QResource` | partial | Directory and ZIP mounts for colon-prefixed paths. |
| `QRunnable` | implemented | Runnable subclassing and callable factories. |
| `QSaveFile` | partial | Temporary sibling and atomic replacement, with cancellation. |
| `QSemaphore` | implemented | Counting semaphore with timed multi-permit acquisition. |
| `QSemaphoreReleaser` | implemented | Scope-based semaphore release. |
| `QSequentialAnimationGroup` | implemented |  |
| `QSettings` | partial | Kite JSON native format and an INI subset. |
| `QSharedMemory` | partial | Same-user POSIX shared segments with lock-file synchronization. |
| `QSignalBlocker` | implemented | Scope-based signal blocking with unblock and reblock. |
| `QSignalMapper` | partial | Integer, string and QObject sender mappings. |
| `QSignalTransition` | implemented | Bound signal overload or signature matching, with captured arguments. |
| `QSize` | implemented |  |
| `QSizeF` | implemented |  |
| `QSocketNotifier` | partial | Owner-thread activation for sockets and POSIX descriptors through a readiness thread. |
| `QSortFilterProxyModel` | partial | Model/view APIs including QRegExp filtering and a subset of virtual methods. |
| `QStandardPaths` | partial | Common local filesystem operations and locations. |
| `QState` | implemented | Hierarchical and parallel states, transitions, property assignment, and completion. |
| `QStateMachine` | partial | State chart microsteps, history, priorities, delayed events, and animated assignments. |
| `QStorageInfo` | partial | Volume enumeration and capacities from OS APIs. |
| `QStringListModel` | implemented | Editable strings, row moves, and item MIME transfer. |
| `QSysInfo` | partial | Host and interpreter metadata from Python's platform APIs. |
| `QSystemSemaphore` | partial | Same-user POSIX counting semaphore with a persistent file-backed counter. |
| `QT_VERSION` | implemented | Packed KiteUI release number. |
| `QT_VERSION_STR` | partial | Returns the KiteUI release number. |
| `QTemporaryDir` | implemented | Unique temporary directory with optional cleanup. |
| `QTemporaryFile` | partial | Unique temporary file with optional cleanup. |
| `QTextBoundaryFinder` | partial | Unicode 16 grapheme, word, sentence and line segmentation using code-point offsets. |
| `QTextCodec` | partial | Built-in codec registry and IANA MIBs backed by Python codecs. |
| `QTextDecoder` | partial | Incremental decoder with header handling and invalid-data flags. |
| `QTextEncoder` | partial | Incremental encoder with header handling and invalid-data flags. |
| `QTextStream` | partial | Device and byte-array text, codec names or QTextCodec objects, and output manipulators. |
| `QThread` | partial | Python threading, callable factory and event loops with affinity. |
| `QThreadPool` | partial | Priority queue, worker limits, reservations and idle expiry. |
| `QTime` | partial | Millisecond wall times, pattern formatting and wrapping arithmetic. |
| `QTimeLine` | partial | Timer-driven eased values, frames and traversal loops. |
| `QTimeZone` | partial | IANA and fixed-offset time zones via zoneinfo. |
| `QTimer` | partial | Timer types share the monotonic timer scheduler. |
| `QTimerEvent` | implemented |  |
| `QTranslator` | partial | Qt Linguist TS and Kite JSON catalogs with plural lookup. |
| `QTransposeProxyModel` | implemented | Transposed indices, headers, layout hints, and row and column operations. |
| `QUrl` | partial | URI components, flags, filesystem conversion and RFC 3986 resolution. |
| `QUrlQuery` | partial | Ordered query fields, repeated keys and percent escaping. |
| `QUuid` | partial | UUID text and binary formats, random and name-based generation. |
| `QVariant` | missing |  |
| `QVariantAnimation` | implemented |  |
| `QVersionNumber` | partial | Dotted versions, suffix indices and segment comparisons. |
| `QWaitCondition` | implemented |  |
| `QWinEventNotifier` | missing |  |
| `QWriteLocker` | implemented | Scope-based exclusive locking. |
| `QXmlStreamAttribute` | implemented | Attribute name, namespace, value and DTD default flag. |
| `QXmlStreamAttributes` | implemented | Ordered attributes with qualified-name and namespace lookup. |
| `QXmlStreamEntityDeclaration` | implemented | General entity declaration values exposed by Expat. |
| `QXmlStreamEntityResolver` | partial | Resolver interface stub. |
| `QXmlStreamNamespaceDeclaration` | implemented | Prefix and URI pairs on XML start elements. |
| `QXmlStreamNotationDeclaration` | implemented | Notation name and external identifiers exposed by Expat. |
| `QXmlStreamReader` | partial | Incremental Expat parsing, token traversal, namespace lookup and DTD declarations. |
| `QXmlStreamWriter` | partial | Escaped XML output with namespaces, layout and byte or text targets. |
| `Q_ARG` | implemented | Create an invocation argument. |
| `Q_ENUM` | partial | Register a Python enum in a QObject class body. |
| `Q_RETURN_ARG` | implemented | Request an invocation return value. |
| `Qt` | partial | Common values and enumerations. |
| `dec` | implemented | Select decimal QTextStream formatting. |
| `endl` | implemented | Write a newline and flush a QTextStream. |
| `fixed` | implemented | Select fixed-point QTextStream formatting. |
| `flush` | implemented | Flush a QTextStream. |
| `hex` | implemented | Select hexadecimal QTextStream formatting. |
| `QtMsgType` | implemented | Severity codes for message handlers. |
| `pyqtBoundSignal` | partial | Kite signal and descriptor semantics. |
| `pyqtClassInfo` | implemented | Register textual QObject class metadata. |
| `pyqtProperty` | partial | Kite signal and descriptor semantics. |
| `pyqtSignal` | partial | Kite signal and descriptor semantics. |
| `pyqtSlot` | partial | Kite signal and descriptor semantics. |
| `qCritical` | implemented | Emits a critical message. |
| `qDebug` | implemented | Emits a debug message. |
| `qFatal` | implemented | Emits a fatal message and terminates the process. |
| `qInfo` | implemented | Emits an informational message. |
| `qInstallMessageHandler` | implemented | Installs a process-wide callback with type, context and message. |
| `qSetMessagePattern` | partial | Supports type, message and category placeholders. |
| `qVersion` | partial | Returns the KiteUI release number. |
| `qWarning` | implemented | Emits a warning message. |
| `scientific` | implemented | Select scientific QTextStream formatting. |

## QtGui

| Name | Implemented / partial / missing | Notes |
| --- | --- | --- |
| `QAbstractOpenGLFunctions` | missing |  |
| `QAbstractTextDocumentLayout` | partial | Document extents, page and hit geometry, paint contexts, and inline handlers. |
| `QActionEvent` | implemented |  |
| `QBackingStore` | missing |  |
| `QBitmap` | partial | Raster formats and in-memory image operations. |
| `QBrush` | partial | Skia raster drawing and a subset of paint operations. |
| `QClipboard` | partial | Native text and primary selection where supported, with in-process MIME. |
| `QCloseEvent` | implemented |  |
| `QColor` | implemented |  |
| `QColorConstants` | implemented | Qt basic colors and SVG color keywords. |
| `QColorSpace` | missing |  |
| `QColorTransform` | missing |  |
| `QConicalGradient` | implemented |  |
| `QContextMenuEvent` | implemented |  |
| `QCursor` | implemented |  |
| `QDesktopServices` | partial | Desktop dispatch for string URLs. |
| `QDoubleValidator` | implemented |  |
| `QDrag` | partial | In-process drag loop, actions, cursor and image feedback. |
| `QDragEnterEvent` | implemented | Offers the payload as a drag enters. |
| `QDragLeaveEvent` | implemented | Reports departure or cancellation. |
| `QDragMoveEvent` | implemented | Reports movement with optional answer rectangles. |
| `QDropEvent` | implemented | Position, payload, actions, modifiers, and source. |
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
| `QIcon` | partial | Raster formats, in-memory operations and DPR-aware SVG loading. |
| `QIconDragEvent` | missing |  |
| `QIconEngine` | missing |  |
| `QImage` | partial | Raster formats, in-memory operations and DPR-aware SVG loading. |
| `QImageIOHandler` | partial | Abstract handler interface without codec plugins. |
| `QImageReader` | partial | Built-in codecs, animation, EXIF, scaling, clipping and PNG tEXt. |
| `QImageWriter` | partial | PNG, JPEG and WebP via Skia, with PNG tEXt. |
| `QInputEvent` | implemented |  |
| `QInputMethod` | partial | SDL2 text input and IME bridge. |
| `QInputMethodEvent` | implemented |  |
| `QInputMethodQueryEvent` | implemented |  |
| `QIntValidator` | implemented |  |
| `QKeyEvent` | implemented |  |
| `QKeySequence` | partial | Common key sequences and platform shortcut conventions. |
| `QLinearGradient` | implemented |  |
| `QMatrix2x2` | implemented | Matrix arithmetic, transpose and column-major data. |
| `QMatrix2x3` | implemented | Matrix arithmetic, transpose and column-major data. |
| `QMatrix2x4` | implemented | Matrix arithmetic, transpose and column-major data. |
| `QMatrix3x2` | implemented | Matrix arithmetic, transpose and column-major data. |
| `QMatrix3x3` | implemented | Matrix arithmetic, transpose and column-major data. |
| `QMatrix3x4` | implemented | Matrix arithmetic, transpose and column-major data. |
| `QMatrix4x2` | implemented | Matrix arithmetic, transpose and column-major data. |
| `QMatrix4x3` | implemented | Matrix arithmetic, transpose and column-major data. |
| `QMatrix4x4` | implemented | 4D transforms, projections, mapping and inverse. |
| `QMouseEvent` | implemented |  |
| `QMoveEvent` | implemented |  |
| `QMovie` | implemented | Timer playback, seeking, scaling and frame caches. |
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
| `QPageLayout` | implemented | Page orientation, units, margins, and printable geometry. |
| `QPageSize` | partial | Common ISO, JIS, North American, and custom physical page sizes. |
| `QPagedPaintDevice` | partial | Page size, orientation, margins, and layout for paged painting. |
| `QPaintDevice` | partial | Skia raster drawing and a subset of paint operations. |
| `QPaintDeviceWindow` | missing |  |
| `QPaintEngine` | missing |  |
| `QPaintEngineState` | missing |  |
| `QPaintEvent` | implemented |  |
| `QPainter` | partial | Skia raster drawing and a subset of paint operations. |
| `QPainterPath` | partial | Vector and raster geometry built on Skia. |
| `QPainterPathStroker` | partial | Vector and raster geometry built on Skia. |
| `QPalette` | implemented |  |
| `QPdfWriter` | implemented | Skia vector PDF pages, font resources, page layout, DPI, and title/creator. |
| `QPen` | implemented |  |
| `QPicture` | missing |  |
| `QPictureIO` | missing |  |
| `QPixelFormat` | missing |  |
| `QPixmap` | partial | Raster formats, in-memory operations and DPR-aware SVG loading. |
| `QPixmapCache` | implemented | Byte-limited LRU for named and generated keys. |
| `QPlatformSurfaceEvent` | missing |  |
| `QPointingDeviceUniqueId` | missing |  |
| `QPolygon` | implemented |  |
| `QPolygonF` | implemented |  |
| `QQuaternion` | implemented | Rotations, conversions and interpolation. |
| `QRadialGradient` | implemented |  |
| `QRasterWindow` | missing |  |
| `QRawFont` | missing |  |
| `QRegExpValidator` | partial | Validates complete matches and prefixes of supported QRegExp patterns. |
| `QRegion` | partial | Vector and raster geometry built on Skia. |
| `QRegularExpressionValidator` | partial | Uses Python regular expressions. |
| `QResizeEvent` | implemented |  |
| `QRgba64` | implemented | 16-bit channels, ARGB32 conversion and alpha arithmetic. |
| `QScreen` | partial | Platform screen geometry, DPR, refresh rate and name. |
| `QScrollEvent` | missing |  |
| `QScrollPrepareEvent` | missing |  |
| `QSessionManager` | missing |  |
| `QShortcutEvent` | implemented |  |
| `QShowEvent` | implemented |  |
| `QStandardItem` | partial | Item roles, flags and hierarchical mutation. |
| `QStandardItemModel` | partial | Item roles, hierarchical mutation, and Kite item MIME transfers. |
| `QStaticText` | implemented |  |
| `QStatusTipEvent` | implemented |  |
| `QStyleHints` | partial | Shared interaction settings and fixed platform defaults. |
| `QSurface` | missing |  |
| `QSurfaceFormat` | missing |  |
| `QSyntaxHighlighter` | implemented |  |
| `QTabletEvent` | missing |  |
| `QTextBlock` | partial | Code-point positions, fragment iteration, public layout and list membership. |
| `QTextBlockFormat` | partial | Paragraph format and task-list marker properties. |
| `QTextBlockGroup` | partial | Document block membership and object format access. |
| `QTextBlockUserData` | implemented |  |
| `QTextCharFormat` | partial | Kite text model with Python code-point positions. |
| `QTextCursor` | partial | Code-point text navigation, formatting, frames, tables, lists and inline images. |
| `QTextDocument` | partial | Rich paragraph storage, structure history, resources, pages and paged drawing. |
| `QTextDocumentFragment` | partial | Plain text, HTML and Markdown fragments with supported structure metadata. |
| `QTextDocumentWriter` | partial | UTF-8 plaintext, HTML and Markdown to paths or binary devices. |
| `QTextFormat` | partial | Sparse value formats with conversions and object, image and box properties. |
| `QTextFragment` | partial | Kite text model with Python code-point positions. |
| `QTextFrame` | partial | Nested frame queries, immediate child iteration and boundary cursors. |
| `QTextFrameFormat` | partial | Borders, margins, length constraints, float position and page-break preferences. |
| `QTextImageFormat` | partial | Inline image resource name, size and quality metadata. |
| `QTextInlineObject` | partial | Inline metrics and format information. |
| `QTextItem` | missing |  |
| `QTextLayout` | partial | Engine-backed visual lines, formats, selections, bidi carets and preedit. |
| `QTextLength` | implemented | Variable, fixed and percentage lengths. |
| `QTextLine` | partial | Visual line geometry, drawing and cursor edges at code-point offsets. |
| `QTextList` | implemented | Live paragraph membership and numbered or bullet marker text. |
| `QTextListFormat` | implemented | Marker style, nesting indent and numeric decorations. |
| `QTextObject` | partial | Document-owned object, format and index queries. |
| `QTextObjectInterface` | implemented | Inline intrinsic-size and drawing callbacks. |
| `QTextOption` | partial | Wrapping, alignment, direction, tabs and visible formatting marks. |
| `QTextTable` | partial | Table grids, editing, merges, cell-index lookup and row cursors. |
| `QTextTableCell` | partial | Live cell coordinates, spans, formatting and content cursors. |
| `QTextTableCellFormat` | partial | Cell padding, background and per-side border properties. |
| `QTextTableFormat` | partial | Column length constraints, table box styling and repeating headers. |
| `QTouchDevice` | missing |  |
| `QTouchEvent` | missing |  |
| `QTransform` | partial | Vector and raster geometry built on Skia. |
| `QValidator` | implemented |  |
| `QVector2D` | implemented | Vector arithmetic, geometry and coordinate conversions. |
| `QVector3D` | implemented | Vector arithmetic, geometry and coordinate conversions. |
| `QVector4D` | implemented | Vector arithmetic, geometry and coordinate conversions. |
| `QWhatsThisClickedEvent` | implemented |  |
| `QWheelEvent` | implemented |  |
| `QWindow` | missing |  |
| `QWindowStateChangeEvent` | implemented |  |

## QtPrintSupport

| Name | Status | Notes |
| --- | --- | --- |
| `QAbstractPrintDialog` | partial | Printer, range bounds and option flags for Kite print settings. |
| `QPageSetupDialog` | implemented | Paper size, orientation, margins and live sheet preview. |
| `QPrintDialog` | partial | Kite printer and PDF settings with transactional acceptance. |
| `QPrintEngine` | missing |  |
| `QPrintPreviewDialog` | implemented | Picture-backed preview with zoom, navigation, setup and print. |
| `QPrintPreviewWidget` | implemented | Per-page Skia recording, zoom, and single, facing or overview layouts. |
| `QPrinter` | partial | Paged PDF output and OS command-line spool submission. |
| `QPrinterInfo` | partial | POSIX queue discovery through lpstat. Media capabilities are unavailable. |

## QtSvg

| Name | Status | Notes |
| --- | --- | --- |
| `QGraphicsSvgItem` | partial | Static SVG scene item and shared renderer. |
| `QSvgGenerator` | partial | Skia SVGCanvas recording and document metadata. |
| `QSvgRenderer` | partial | Static SVG DOM rendering, element selection and view boxes. |
| `QSvgWidget` | implemented | Display a static SVG document in a widget. |

## QtWidgets

| Name | Implemented / partial / missing | Notes |
| --- | --- | --- |
| `QAbstractButton` | implemented |  |
| `QAbstractGraphicsShapeItem` | implemented | Pen, brush, path geometry, and default selection painting. |
| `QAbstractItemDelegate` | implemented |  |
| `QAbstractItemView` | partial | Virtualized item rendering, editing, selection and model MIME drag/drop. |
| `QAbstractScrollArea` | implemented |  |
| `QAbstractSlider` | implemented |  |
| `QAbstractSpinBox` | implemented |  |
| `QAction` | implemented |  |
| `QActionGroup` | implemented |  |
| `QApplication` | partial | Kite event dispatcher and platform integration. |
| `QBoxLayout` | implemented |  |
| `QButtonGroup` | implemented |  |
| `QCalendarWidget` | partial | Locale-aware Gregorian month grid, date ranges, ISO weeks and date formatting. |
| `QCheckBox` | implemented |  |
| `QColorDialog` | partial | Kite-drawn choosers with common options. |
| `QColumnView` | partial | Miller columns, keyboard traversal, preview and horizontal scrolling. |
| `QComboBox` | partial | Kite text engine, with common editing, completions and popup behavior. |
| `QCommandLinkButton` | implemented | Two-line command presentation with push-button and default-button behavior. |
| `QCommonStyle` | partial | Kite style primitives, metrics, options and widget stylesheet polish. |
| `QCompleter` | implemented |  |
| `QDataWidgetMapper` | partial | Record navigation, user-property mappings, delegates and submit policies. |
| `QDateEdit` | implemented | Section-based date editing, locale formats and a calendar popup. |
| `QDateTimeEdit` | partial | Date and time sections, bounded values, time specifications and a calendar popup. |
| `QDesktopWidget` | implemented | Legacy screen and work-area queries backed by platform screens. |
| `QDial` | implemented |  |
| `QDialog` | implemented |  |
| `QDialogButtonBox` | implemented |  |
| `QDirModel` | missing |  |
| `QDockWidget` | partial | Docked layout, visibility, and floating to an owned tool window. Interactive relocation is unavailable. |
| `QDoubleSpinBox` | partial | Locale-independent number entry. |
| `QErrorMessage` | partial | Queued dialogs and suppression by text or type. Logging integration requires the core message hook. |
| `QFileDialog` | partial | Kite-drawn choosers with common options. |
| `QFileIconProvider` | partial | Kite vector icons and local file type descriptions. |
| `QFileSystemModel` | partial | Lazy synchronous listing, directory polling and pluggable icon provider. |
| `QFocusFrame` | implemented | Tracks target geometry and uses the Kite focus outline. |
| `QFontComboBox` | implemented | Writing-system and font filters with visible-row font previews. |
| `QFontDialog` | partial | Kite-drawn choosers with common options. |
| `QFormLayout` | implemented |  |
| `QFrame` | partial | Kite windowing, painting, focus and local style sheets. See the migration guide. |
| `QGesture` | missing |  |
| `QGestureEvent` | missing |  |
| `QGestureRecognizer` | missing |  |
| `QGraphicsAnchor` | partial | Spacing and stored sizing policy for same-axis anchors. |
| `QGraphicsAnchorLayout` | partial | Simple edge and center anchors on each layout axis. |
| `QGraphicsBlurEffect` | implemented | Skia Gaussian blur with radius and stored quality hints. |
| `QGraphicsColorizeEffect` | implemented | Skia luminance-based tint with color and strength. |
| `QGraphicsDropShadowEffect` | implemented | Skia drop shadow with offset, color, and blur radius. |
| `QGraphicsEffect` | partial | Item and widget source drawing, effect bounds, lifecycle, and enable state. |
| `QGraphicsEllipseItem` | implemented | Ellipse and pie-sector geometry, hit shape, and drawing. |
| `QGraphicsGridLayout` | implemented | Rows, columns, spanning items, spacing, sizing, stretch, and alignment. |
| `QGraphicsItem` | partial | Hierarchy, transforms, geometry, state, selection, caching, and scene input hooks. |
| `QGraphicsItemGroup` | implemented | Groups items and preserves their scene transforms during reparenting. |
| `QGraphicsLayout` | implemented | Graphics layout base for size hints, ownership, and geometry activation. |
| `QGraphicsLayoutItem` | implemented | Floating layout geometry, constraints, policies, and size hints. |
| `QGraphicsLineItem` | implemented | Line segment, stroke shape, pen, and painting. |
| `QGraphicsLinearLayout` | implemented | Orientation, spacing, stretch, alignment, and nested graphics layouts. |
| `QGraphicsObject` | implemented | Graphics items with QObject signals and animatable geometry properties. |
| `QGraphicsOpacityEffect` | implemented | Opacity and brush alpha masks for a composited graphics source. |
| `QGraphicsPathItem` | implemented | Custom painter path, stroke and fill hit geometry. |
| `QGraphicsPixmapItem` | partial | Pixmap offsets and sampling, with bounds and alpha-mask hit modes. |
| `QGraphicsPolygonItem` | implemented | Vertices, fill rule, stroke and fill hit geometry. |
| `QGraphicsProxyWidget` | partial | Embed a QWidget subtree with painting, mouse and key delivery. |
| `QGraphicsRectItem` | implemented | Rectangle geometry, styling, and painting. |
| `QGraphicsRotation` | missing |  |
| `QGraphicsScale` | missing |  |
| `QGraphicsScene` | partial | Indexed scene, stacking, selection, collision queries, focus, and rendering. |
| `QGraphicsSceneContextMenuEvent` | implemented | Context-menu reason, position, and modifiers. |
| `QGraphicsSceneDragDropEvent` | missing |  |
| `QGraphicsSceneEvent` | implemented | Base event with originating widget and timestamp. |
| `QGraphicsSceneHelpEvent` | missing |  |
| `QGraphicsSceneHoverEvent` | implemented | Current and previous hover positions across coordinate spaces. |
| `QGraphicsSceneMouseEvent` | implemented | Pointer coordinates, button state, and per-button press positions. |
| `QGraphicsSceneMoveEvent` | implemented | Previous and current graphics-widget positions. |
| `QGraphicsSceneResizeEvent` | implemented | Previous and current graphics-widget sizes. |
| `QGraphicsSceneWheelEvent` | implemented | Wheel delta, orientation, modifiers, buttons, and positions. |
| `QGraphicsSimpleTextItem` | partial | Plain text, font, brush, and optional pen color. |
| `QGraphicsTextItem` | partial | QTextDocument layout, editing, selection, hyperlinks, and wrapping. |
| `QGraphicsTransform` | missing |  |
| `QGraphicsView` | partial | Scroll-area projection, interaction, render hints, background caching, and redraw modes. |
| `QGraphicsWidget` | partial | Sized graphics object with graphics layouts and move/resize events. |
| `QGridLayout` | implemented |  |
| `QGroupBox` | implemented |  |
| `QHBoxLayout` | implemented |  |
| `QHeaderView` | partial | Versioned Kite state format. |
| `QInputDialog` | implemented |  |
| `QItemDelegate` | implemented |  |
| `QItemEditorCreatorBase` | implemented | Base protocol for Python editor creators. |
| `QItemEditorFactory` | partial | Per-type editor registration and shared defaults for common value types. |
| `QKeyEventTransition` | implemented | Key matching with a keyboard modifier mask. |
| `QKeySequenceEdit` | implemented | Four-chord recording with native display and an idle completion signal. |
| `QLCDNumber` | implemented | Seven-segment number bases, string display, segment styles and overflow checks. |
| `QLabel` | partial | Rich-text subset, mouse selection, and keyboard link navigation. |
| `QLayout` | implemented |  |
| `QLayoutItem` | implemented |  |
| `QLineEdit` | partial | Kite text engine, with common editing, completions and popup behavior. |
| `QListView` | partial | Virtualized item rendering, editing, selection and model MIME drag/drop. |
| `QListWidget` | partial | Virtualized item rendering, editing, selection and model MIME drag/drop. |
| `QListWidgetItem` | implemented |  |
| `QMacCocoaViewContainer` | missing |  |
| `QMainWindow` | partial | Versioned Kite state format. |
| `QMdiArea` | partial | Internal document activation, layout, scrolling and document tabs. |
| `QMdiSubWindow` | partial | Internal title bar, move and resize, window states and system menu. |
| `QMenu` | partial | Kite-drawn menus. Native menu bars and tear-off are unavailable. |
| `QMenuBar` | partial | Kite-drawn menus. Native menu bars and tear-off are unavailable. |
| `QMessageBox` | partial | Kite-drawn message boxes. aboutQt displays About KiteUI. |
| `QMouseEventTransition` | implemented | Mouse button, modifier mask, and local hit-path matching. |
| `QOpenGLWidget` | missing |  |
| `QPanGesture` | missing |  |
| `QPinchGesture` | missing |  |
| `QPlainTextDocumentLayout` | partial | Plain-editor document geometry, redraw requests and caret width. |
| `QPlainTextEdit` | partial | Kite text engine with a subset of formatting, navigation, printing and I/O. |
| `QProgressBar` | implemented |  |
| `QProgressDialog` | implemented | Delayed visibility, cancel callbacks, replaceable controls and completion reset. |
| `QProxyStyle` | partial | Kite style primitives, metrics and options. |
| `QPushButton` | implemented |  |
| `QRadioButton` | implemented |  |
| `QRubberBand` | implemented | Line and rectangular overlays with blank-space item-view drag selection. |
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
| `QSplashScreen` | implemented | Frameless pixmap and status text with show-triggered dismissal. |
| `QSplitter` | partial | Versioned Kite state format. |
| `QSplitterHandle` | implemented |  |
| `QStackedLayout` | implemented |  |
| `QStackedWidget` | implemented |  |
| `QStandardItemEditorCreator` | partial | Python editor class constructor with explicit or inferred user property. |
| `QStatusBar` | implemented |  |
| `QStyle` | partial | Kite style primitives, metrics, options and styled subcontrol geometry. |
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
| `QStyleOptionGraphicsItem` | implemented | Item state, exposed rectangle, and transform level of detail. |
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
| `QSystemTrayIcon` | partial | Stateful API on SDL, with native tray and notification support reported unavailable. |
| `QTabBar` | partial | Tab selection, closable tabs, per-tab button widgets and styled overlaps. |
| `QTabWidget` | partial | North-facing tab strip. |
| `QTableView` | partial | Virtualized item rendering, editing, selection and model MIME drag/drop. |
| `QTableWidget` | partial | Virtualized item rendering, editing, selection and model MIME drag/drop. |
| `QTableWidgetItem` | implemented |  |
| `QTableWidgetSelectionRange` | implemented | Inclusive cell ranges and table selection integration. |
| `QTapAndHoldGesture` | missing |  |
| `QTapGesture` | missing |  |
| `QTextBrowser` | partial | Kite text engine with a subset of formatting, navigation, printing and I/O. |
| `QTextEdit` | partial | Kite text engine with a subset of formatting, navigation, printing and I/O. |
| `QTimeEdit` | implemented | Section-based time editing, locale formats and time ranges. |
| `QToolBar` | partial | Docked layout, visibility, and floating to an owned tool window. Interactive relocation is unavailable. |
| `QToolBox` | implemented | Accordion paging, page metadata, keyboard headers and current-page signaling. |
| `QToolButton` | implemented |  |
| `QToolTip` | implemented |  |
| `QTreeView` | partial | Virtualized item rendering, editing, selection and model MIME drag/drop. |
| `QTreeWidget` | partial | Virtualized item rendering, editing, selection and model MIME drag/drop. |
| `QTreeWidgetItem` | implemented |  |
| `QTreeWidgetItemIterator` | partial | Filtered pre-order traversal, signed stepping and Python iteration. |
| `QUndoCommand` | implemented | Reversible commands, macros, merging and obsolescence. |
| `QUndoGroup` | implemented | Active stack selection, signal forwarding and shared actions. |
| `QUndoStack` | implemented | Linear history, clean state, macros, undo limits and actions. |
| `QUndoView` | implemented | Selectable stack history with an initial entry and clean marker. |
| `QVBoxLayout` | implemented |  |
| `QWhatsThis` | partial | Context inspection and rich help bubbles. Help links are rendered as text. |
| `QWidget` | partial | Kite windowing, painting and focus. See the migration guide. |
| `QWidgetAction` | implemented |  |
| `QWidgetItem` | implemented |  |
| `QWizard` | partial | Pages, fields, lifecycle, validation and footer options. Qt-specific pixmap layouts are omitted. |
| `QWizardPage` | partial | Page metadata, mandatory fields and navigation hooks. Qt-specific pixmaps are omitted. |

## Style sheets

`QApplication` and `QWidget` support `setStyleSheet()` and `styleSheet()`. The
stylesheet style wraps the current `QStyle` and implements palette, font,
polish and box integration. The following supports rendering and geometry
through the proxy or the corresponding widget layout and input APIs.

| Widget | Subcontrols |
| --- | --- |
| `QAbstractScrollArea` | `corner` |
| `QCheckBox`, `QRadioButton` | `indicator` |
| `QComboBox` | `drop-down`, `down-arrow`, editable field, popup item view box and `item` |
| `QDateEdit`, `QDateTimeEdit`, `QTimeEdit`, `QSpinBox`, `QDoubleSpinBox` | `up-button`, `down-button`, `up-arrow`, `down-arrow`. Date popup mode also accepts `drop-down`. |
| `QDockWidget` | `title`, `close-button`, `float-button` |
| `QGroupBox` | `title` |
| `QHeaderView` | `section`, `up-arrow`, `down-arrow` |
| `QListView`, `QTreeView`, `QTableView`, `QColumnView` | `item`, `indicator`, tree `branch`, `QTableCornerButton::section`, column `left-arrow` and `right-arrow` |
| `QMainWindow` | `separator` |
| `QMenu` | `item`, `separator`, `indicator`, `icon`, `right-arrow`, `scroller`, `tearoff` |
| `QMenuBar` | `item` |
| `QProgressBar` | `chunk` |
| `QPushButton` | `menu-indicator` |
| `QScrollBar` | `handle`, `add-line`, `sub-line`, `up-arrow`, `down-arrow`, `left-arrow`, `right-arrow`, `add-page`, `sub-page` |
| `QSlider` | `groove`, `handle`, `add-page`, `sub-page` |
| `QSplitter` | `handle` |
| `QStatusBar` | `item` |
| `QTabBar` | `tab`, `tear`, `scroller`, `close-button`, descendant `QToolButton` |
| `QTabWidget` | `pane`, `tab-bar` |
| `QToolBar` | `handle`, `separator` |
| `QToolBox` | `tab` |
| `QToolButton` | `menu-button`, `menu-arrow`, `menu-indicator`, `arrow` |

Calendar, dial, LCD, and rubber band boxes are stylable. `QSizeGrip`
accepts `image`. Unsupported parts include the group-box indicator, item-view icon, line-edit
clear button, tab widget corner slots, scrollbar up/down-button aliases
and first/last buttons, and MDI or native window decorations. The [migration guide](MIGRATING_FROM_PYQT5.md#style-sheets)
lists selectors, properties and compatibility details.

## KiteUI extensions

The compatibility modules also expose these KiteUI names.

| Module | Names |
| --- | --- |
| QtCore | `AbstractEventDispatcher`, `Property`, `Signal`, `SimpleEventDispatcher`, `Slot`, `delete`, `isDeleted`, `registerInterpolator`, `setAnimationsEnabled` |
| QtGui | `QTextDocumentLayout`, `QTextDocumentLite`, `kiteDarkPalette`, `kiteLightPalette` |
| QtWidgets | `KiteStyle`, `setDefaultLayoutMetrics` |
