# PyQt5 API coverage

KestrelUI 0.1.0rc2 groups imports by the PyQt5 5.15 public module layout. The index includes
platform-specific classes. It lists top-level classes, plus selected compatibility names.
[PyQt5 class index](https://www.riverbankcomputing.com/static/Docs/PyQt5/sip-classes.html)

- **Implemented** means the primary API of the class is available. Individual overloads or behaviors may differ.
- **Partial** identifies a material limitation or a KestrelUI-specific implementation.
- **Missing** means the name is unavailable in that module.

See the [migration guide](MIGRATING_FROM_PYQT5.md) for behavioral differences.

The legacy `Qt` aggregate re-exports the public globals of QtCore, QtGui,
QtWidgets, QtNetwork, QtPrintSupport, QtSql and QtSvg.

The [Qt6 API coverage](API_COVERAGE_QT6.md) surveys the PyQt6 and PySide6 module views.

## Method and enum surface

The [surface audit](api_surface/README.md) inventories public names declared or
inherited by each shared export, including declared KestrelUI instance fields. Counts include inherited occurrences on each
class. The member lists include extension names and separate kind and value
mismatches. The scoped enum tables record the integer values from PyQt5 5.15.11
on Linux. Modern OpenGL helpers appear in QtGui and QtWidgets. The legacy
QtOpenGL import namespace supports availability probes. Its legacy classes are outside the implemented API.

<!-- api-surface:start -->

| Module | Shared exports | KestrelUI-only exports | Missing members | KestrelUI-only members | Matched enums |
| --- | ---: | ---: | ---: | ---: | ---: |
| QtCore | 193 | 18 | 518 | 514 | 240 |
| QtGui | 167 | 23 | 455 | 678 | 250 |
| QtWidgets | 196 | 5 | 1,667 | 919 | 653 |
| QtSvg | 4 | 0 | 24 | 4 | 7 |
| QtPrintSupport | 7 | 0 | 153 | 16 | 31 |
| QtOpenGL | 0 | 0 | 0 | 0 | 0 |
| QtNetwork | 31 | 0 | 217 | 8 | 67 |
| QtSql | 14 | 0 | 8 | 8 | 23 |

<!-- api-surface:end -->

## QtCore

| Name | Implemented / partial / missing | Notes |
| --- | --- | --- |
| `PYQT_VERSION` | partial | Packed KestrelUI release number or runtime-alias binding feature level. |
| `PYQT_VERSION_STR` | partial | Equals `kestrelui.__version__`, including the pre-release suffix. |
| `QAbstractAnimation` | implemented |  |
| `QAbstractEventDispatcher` | partial | Thread-local dispatcher, blocking notifications, wakeup, interrupt, and native filters. |
| `QAbstractItemModel` | partial | Role-data stream encoding and decoding, reset callbacks and immediate submission. |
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
| `QCborArray` | implemented | Mutable CBOR array and JSON and Python conversions. |
| `QCborError` | implemented | Decoder status codes and descriptions. |
| `QCborKnownTags` | implemented | Common CBOR semantic tag constants. |
| `QCborMap` | implemented | Ordered map with arbitrary CBOR keys and JSON and Python conversions. |
| `QCborNegativeInteger` | implemented | Unsigned magnitude used for negative streaming integers. |
| `QCborParserError` | implemented | Error details and byte offset from the value decoder. |
| `QCborSimpleType` | implemented | Known and custom CBOR simple values. |
| `QCborStreamReader` | partial | Incremental token, container and string-chunk reading with buffered input. |
| `QCborStreamWriter` | partial | Byte array and device output including definite and indefinite containers. |
| `QCborTag` | implemented | Unsigned 64-bit CBOR tag number. |
| `QCborValue` | partial | RFC 8949 data items, original wire preservation, deterministic encoding and JSON conversion. |
| `QChildEvent` | implemented |  |
| `QCollator` | partial | Unicode weights with German, Swedish and Spanish ordering, numeric mode and punctuation options. |
| `QCollatorSortKey` | implemented | Reusable keys with comparison and swap. |
| `QCommandLineOption` | partial | Aliases, value labels, defaults and help flags. |
| `QCommandLineParser` | partial | Qt-style options, positional arguments and built-in help and version handling. |
| `QConcatenateTablesProxyModel` | partial | Flat sources, minimum column count, source mapping, and remapped model notifications. |
| `QCoreApplication` | partial | Event dispatcher, queued event queries, executable metadata, plugin path settings and runtime translators. |
| `QCryptographicHash` | partial | MD5, SHA-1/2/3, Keccak and BLAKE2. MD4 is unsupported. |
| `QDataStream` | partial | Qt 5 binary formats for primitive values, geometry, dates, colors, URLs and a subset of QVariant. |
| `QDate` | partial | Gregorian arithmetic, Julian days, locale names, and boundaries in a time zone. |
| `QDateTime` | partial | Millisecond timestamps, setters, legacy Unix seconds, and date-time conversions within Python’s range. |
| `QDeadlineTimer` | partial | Monotonic relative deadlines, remaining time and Forever. |
| `QDir` | partial | Path manipulation, ordered directory listings, local mutations and search path prefixes. |
| `QDirIterator` | partial | Local paths, name filters and recursive traversal. |
| `QDynamicPropertyChangeEvent` | implemented |  |
| `QEasingCurve` | partial | Built-in curves, splines and custom curves with Kestrel interpolation. |
| `QElapsedTimer` | implemented | Uses the existing monotonic clock. |
| `QEvent` | partial | Common values and enumerations. |
| `QEventLoop` | partial | QObject ownership, local dispatch, process flags and nested loops. |
| `QEventLoopLocker` | partial | Quit locks for application, worker and local event loops. |
| `QEventTransition` | implemented | Observe QObject events by type and source through an event filter. |
| `QFile` | partial | Local byte files and read-only mounted resources. |
| `QFileDevice` | partial | File descriptors, error reporting, resizing and permissions. |
| `QFileInfo` | partial | Local stat caching, timestamps, paths, owners, permissions and symbolic links. |
| `QFileSelector` | implemented | Ordered nested variants for filesystem paths and local or resource URLs. |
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
| `QLibraryInfo` | partial | Installation locations and active Qt compatibility version. |
| `QLine` | implemented |  |
| `QLineF` | implemented |  |
| `QLocale` | partial | Built-in formatting and parsing data for 17 locales including C. |
| `QLockFile` | partial | PID and hostname lock files with timeout and stale recovery. |
| `QLoggingCategory` | partial | Category thresholds, severity overrides and wildcard rules. |
| `QMargins` | implemented |  |
| `QMarginsF` | implemented |  |
| `QMessageAuthenticationCode` | partial | Incremental HMAC over supported digest algorithms. |
| `QMessageLogContext` | partial | Source and category metadata passed to message handlers. |
| `QMessageLogger` | partial | Contextual string logging with format arguments and category filtering. |
| `QMetaClassInfo` | implemented | Name and value entries on Python classes. |
| `QMetaEnum` | partial | Registered Python enum and flag descriptors. |
| `QMetaMethod` | partial | Signal and slot metadata and typed invocation. |
| `QMetaObject` | partial | Python introspection, invocation, slot autoconnection, and signal connection handles. |
| `QMetaProperty` | partial | Declared Python property access and notify metadata. |
| `QMetaType` | partial | Built-in Qt 5 IDs, names, storage flags, reflection and nominal sizes. |
| `QMimeData` | implemented | Typed MIME values, formats, and lazy retrieval. |
| `QMimeDatabase` | partial | Built-in MIME catalog and format signatures, with filename, data, device and URL queries. |
| `QMimeType` | partial | Names, inheritance, extensions and icon hints from the built-in catalog. |
| `QModelIndex` | implemented |  |
| `QMutex` | implemented |  |
| `QMutexLocker` | implemented |  |
| `QObject` | partial | Object ownership, signal notifications, connection introspection and runtime configuration. |
| `QObjectCleanupHandler` | partial | Track and explicitly delete QObject instances. |
| `QOperatingSystemVersion` | partial | Host OS families and version comparisons. |
| `QParallelAnimationGroup` | implemented |  |
| `QPauseAnimation` | implemented |  |
| `QPersistentModelIndex` | implemented |  |
| `QPluginLoader` | partial | Python module plugins with a kestrel_plugin_instance() factory. |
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
| `QRegularExpression` | partial | Translates a subset of PCRE2, with diagnostics in original pattern coordinates. |
| `QRegularExpressionMatch` | partial | Captures from translated PCRE2 patterns, with code-point offsets. |
| `QRegularExpressionMatchIterator` | partial | Lookahead and iteration over translated PCRE2 matches, with code-point offsets. |
| `QResource` | partial | Kestrel bundles, ZIP and directory mounts, and Qt 5 generated Python resources. |
| `QRunnable` | implemented | Runnable subclassing and callable factories. |
| `QSaveFile` | partial | Temporary sibling and atomic replacement, with cancellation. |
| `QSemaphore` | implemented | Counting semaphore with timed multi-permit acquisition. |
| `QSemaphoreReleaser` | implemented | Scope-based semaphore release. |
| `QSequentialAnimationGroup` | implemented |  |
| `QSettings` | partial | QObject ownership, registry, plist and INI backends, fallbacks, codecs and atomic sync. |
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
| `QT_VERSION` | partial | Packed KestrelUI version, or 5.15.2 with the runtime alias. |
| `QT_VERSION_STR` | partial | KestrelUI version string, or 5.15.2 with the runtime alias. |
| `QTemporaryDir` | implemented | Unique temporary directory with optional cleanup. |
| `QTemporaryFile` | partial | Unique temporary file with optional cleanup. |
| `QTextBoundaryFinder` | partial | Unicode 16 grapheme, word, sentence and line segmentation using code-point offsets. |
| `QTextCodec` | partial | Built-in codec registry and IANA MIBs backed by Python codecs. |
| `QTextDecoder` | partial | Incremental decoder with header handling and invalid-data flags. |
| `QTextEncoder` | partial | Incremental encoder with header handling and invalid-data flags. |
| `QTextStream` | partial | Device and byte-array text, codec names or QTextCodec objects, and output manipulators. |
| `QThread` | partial | Python threading, callable factory, nested loop levels and recorded scheduling preferences. |
| `QThreadPool` | partial | Priority queue, worker limits, reservations and idle expiry. |
| `QTime` | partial | Millisecond wall times, wrapping arithmetic and stopwatch methods. |
| `QTimeLine` | partial | Timer-driven eased values, frames and traversal loops. |
| `QTimeZone` | partial | IANA and fixed-offset time zones via zoneinfo. |
| `QTimer` | partial | Constructor property keywords and timer types sharing the monotonic scheduler. |
| `QTimerEvent` | implemented |  |
| `QTranslator` | partial | Qt Linguist TS, source-retaining QM, and Kestrel JSON catalogs with locale plural lookup. |
| `QTransposeProxyModel` | implemented | Transposed indices, headers, layout hints, and row and column operations. |
| `QUrl` | partial | URI components, URI-list conversions, IDNA, parent tests and RFC 3986 resolution. |
| `QUrlQuery` | partial | Ordered query fields, repeated keys and percent escaping. |
| `QUuid` | partial | UUID text and binary formats, random and name-based generation. |
| `QVariant` | partial | Explicit wrappers, built-in conversions and native unwrapping at supported boundaries. |
| `QVariantAnimation` | implemented |  |
| `QVersionNumber` | partial | Dotted versions, suffix indices and segment comparisons. |
| `QWaitCondition` | implemented |  |
| `QWinEventNotifier` | partial | Polls Windows wait handles in the event loop and raises elsewhere. |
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
| `Qt` | partial | Common values and enumerations, including high-DPI rounding and image conversion flags. |
| `dec` | implemented | Select decimal QTextStream formatting. |
| `endl` | implemented | Write a newline and flush a QTextStream. |
| `fixed` | implemented | Select fixed-point QTextStream formatting. |
| `flush` | implemented | Flush a QTextStream. |
| `hex` | implemented | Select hexadecimal QTextStream formatting. |
| `QtMsgType` | implemented | Severity codes for message handlers. |
| `pyqtBoundSignal` | partial | Kestrel signal and descriptor semantics. |
| `pyqtClassInfo` | implemented | Register textual QObject class metadata. |
| `pyqtProperty` | partial | Kestrel signal and descriptor semantics. |
| `pyqtSignal` | partial | Kestrel signal and descriptor semantics. |
| `pyqtSlot` | partial | Kestrel signal and descriptor semantics. |
| `qCritical` | implemented | Emits a critical message. |
| `qDebug` | implemented | Emits a debug message. |
| `qFatal` | implemented | Emits a fatal message and terminates the process. |
| `qInfo` | implemented | Emits an informational message. |
| `qInstallMessageHandler` | implemented | Installs a process-wide callback with type, context and message. |
| `qSetMessagePattern` | partial | Supports type, message and category placeholders. |
| `qVersion` | partial | KestrelUI version string, or 5.15.2 with the runtime alias. |
| `qWarning` | implemented | Emits a warning message. |
| `scientific` | implemented | Select scientific QTextStream formatting. |

## QtGui

| Name | Implemented / partial / missing | Notes |
| --- | --- | --- |
| `QAbstractOpenGLFunctions` | missing | Not planned for 0.1. |
| `QAbstractTextDocumentLayout` | partial | Document extents, page and hit geometry, paint contexts, and inline handlers. |
| `QAccessible` | partial | Factories, built-in widget adapters, root and event dispatch. |
| `QAccessibleActionInterface` | partial | Canonical actions, localized labels and key bindings. |
| `QAccessibleEditableTextInterface` | partial | Insert, replace and delete editor ranges. |
| `QAccessibleEvent` | partial | Object and child event routing. |
| `QAccessibleInterface` | partial | Tree, geometry, role, state and optional interface queries. |
| `QAccessibleObject` | partial | Weakly referenced QObject adapter. |
| `QAccessibleStateChangeEvent` | partial | Changed-state mask. |
| `QAccessibleTableCellInterface` | partial | Logical position, spans, selection and headers. |
| `QAccessibleTableInterface` | partial | Dimensions, lazy cells and selection operations. |
| `QAccessibleTableModelChangeEvent` | partial | Structural and data change ranges. |
| `QAccessibleTextCursorEvent` | partial | Caret position notification. |
| `QAccessibleTextInsertEvent` | partial | Inserted range payload. |
| `QAccessibleTextInterface` | partial | Code-point ranges, Unicode boundaries, selection and formatting. |
| `QAccessibleTextRemoveEvent` | partial | Removed range payload. |
| `QAccessibleTextSelectionEvent` | partial | Selection range notification. |
| `QAccessibleTextUpdateEvent` | partial | Replacement range payload. |
| `QAccessibleValueChangeEvent` | partial | Value change payload. |
| `QAccessibleValueInterface` | partial | Numeric values, bounds and increments. |
| `QActionEvent` | implemented |  |
| `QBackingStore` | partial | DPR-aware raster painting and regional flush |
| `QBitmap` | partial | Raster formats and in-memory image operations. |
| `QBrush` | partial | Skia raster drawing and a subset of paint operations. |
| `QClipboard` | partial | Native text and primary selection where supported, with in-process MIME, image and pixmap access. |
| `QCloseEvent` | implemented |  |
| `QColor` | implemented | RGB, HSV, HSL, CMYK, extended RGB and 16-bit channel conversion. |
| `QColorConstants` | implemented | Qt basic colors and SVG color keywords. |
| `QColorSpace` | partial | RGB working spaces, matrix primaries, transfer functions and Skia ICC handling. |
| `QColorTransform` | implemented | Skia transformation of QColor and packed ARGB values. |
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
| `QExposeEvent` | implemented | Exposed logical region |
| `QFileOpenEvent` | partial | File and URL payloads, windowless SDL file-open delivery |
| `QFocusEvent` | implemented |  |
| `QFont` | partial | Font selection, request inheritance and copy identity, with legacy raw-font fallback values. |
| `QFontDatabase` | partial | System and registered font resolution, including vector scalability queries. |
| `QFontInfo` | partial | Kestrel text engine and system font resolution. |
| `QFontMetrics` | partial | Kestrel text engine, device resolution and single-character metric overloads. |
| `QFontMetricsF` | partial | Fractional metrics from the Kestrel text engine, including explicit device resolution. |
| `QGlyphRun` | partial | Positioned glyphs from QTextLayout or custom data. |
| `QGradient` | implemented | Built-in gradient presets, coordinate modes, stops and brush painting. |
| `QGuiApplication` | partial | Window and focus queries, change signals, layout direction and Kestrel platform integration. |
| `QHelpEvent` | implemented | Tooltip and context-help coordinates |
| `QHideEvent` | implemented |  |
| `QHoverEvent` | implemented |  |
| `QIcon` | partial | Raster and SVG variants, mask hints, cache keys and filesystem theme inheritance. |
| `QIconDragEvent` | partial | Constructible accepted event for application-supplied delivery. |
| `QIconEngine` | partial | Subclassable icon painting and scaled pixmaps. |
| `QImage` | partial | Raster masks, metadata, bounded SIP-style pixel views and Skia transforms for supported formats. |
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
| `QMatrix4x4` | implemented | 4D transforms, projections, mapping, inverse and normal matrix. |
| `QMouseEvent` | implemented |  |
| `QMoveEvent` | implemented |  |
| `QMovie` | implemented | Timer playback, seeking, scaling and frame caches. |
| `QNativeGestureEvent` | partial | Constructible native gesture values. Platform delivery is unavailable. |
| `QOffscreenSurface` | partial | Valid offscreen drawable token using the current context's provider. |
| `QOpenGLBuffer` | partial | Vertex, index and pixel buffers, allocation, writes and mapping. |
| `QOpenGLContext` | partial | SDL/EGL creation, context sharing, formats, extensions, current context and function tables. |
| `QOpenGLContextGroup` | implemented | Live context-group membership and current group. |
| `QOpenGLDebugLogger` | partial | KHR_debug callbacks, filters and application messages. |
| `QOpenGLDebugMessage` | implemented | Driver and application debug message values. |
| `QOpenGLFramebufferObject` | partial | Single color attachment, depth/stencil, MSAA, image readback and blits. |
| `QOpenGLFramebufferObjectFormat` | implemented | Value semantics for framebuffer sampling, attachments and texture format. |
| `QOpenGLFunctions` | partial | ctypes entry points for common desktop GL and ES operations. |
| `QOpenGLPaintDevice` | missing | QPainter uses the raster pipeline. A GL paint engine is unavailable. |
| `QOpenGLPixelTransferOptions` | missing | Texture uploads support tightly packed input. |
| `QOpenGLShader` | implemented | GLSL stage compilation, status and diagnostics. |
| `QOpenGLShaderProgram` | partial | Shader linking, attribute arrays and scalar, vector and matrix uniforms. |
| `QOpenGLTexture` | partial | 2D image and buffer upload, mipmaps, filters and wrap modes. |
| `QOpenGLTextureBlitter` | partial | Shader-based 2D texture blits, origins, transforms and opacity. |
| `QOpenGLTimeMonitor` | missing | Not planned for 0.1. |
| `QOpenGLTimerQuery` | missing | Not planned for 0.1. |
| `QOpenGLVersionProfile` | implemented | Version and desktop profile preferences. |
| `QOpenGLVertexArrayObject` | implemented | Context-local vertex arrays and Binder. |
| `QOpenGLWindow` | partial | Offscreen GL lifecycle and readback into a top-level raster window. |
| `QPageLayout` | implemented | Page orientation, units, margins, and printable geometry. |
| `QPageSize` | partial | Standard ISO, JIS, envelope and North American page dimensions, plus custom sizes. |
| `QPagedPaintDevice` | partial | Legacy and modern page sizes, orientation, margins and page layout. |
| `QPaintDevice` | partial | Raster device metrics, Skia drawing and a subset of paint operations. |
| `QPaintDeviceWindow` | implemented | Damage-coalesced window paint device |
| `QPaintEngine` | partial | Raster, PDF, SVG and user metadata, with custom text and pixmap callbacks. |
| `QPaintEngineState` | partial | Read-only painter snapshots passed to custom callbacks. |
| `QPaintEvent` | implemented |  |
| `QPainter` | partial | Skia raster drawing, painter text direction and native-paint state boundaries. |
| `QPainterPath` | partial | Skia geometry, reserve and clear, shaped glyph outlines and Qt 5 stream extraction. |
| `QPainterPathStroker` | partial | Vector and raster geometry built on Skia. |
| `QPalette` | implemented |  |
| `QPdfWriter` | implemented | QObject-owned Skia vector PDF output, page geometry, DPI and metadata. |
| `QPen` | implemented |  |
| `QPicture` | partial | Skia command recording, replay and versioned Kestrel serialization. |
| `QPictureIO` | partial | Compatibility placeholder for obsolete handlers. |
| `QPixelFormat` | partial | Channel layout information for supported QImage formats. |
| `QPixmap` | partial | Raster transforms, scrolling, masks, cache keys and DPR-aware SVG loading. |
| `QPixmapCache` | implemented | Byte-limited LRU for named and generated keys. |
| `QPlatformSurfaceEvent` | implemented | Native window surface lifecycle |
| `QPointingDeviceUniqueId` | partial | Numeric ID value type |
| `QPolygon` | implemented |  |
| `QPolygonF` | implemented | Writable contiguous vertex buffers. |
| `QQuaternion` | implemented | Rotations, conversions and interpolation. |
| `QRadialGradient` | implemented |  |
| `QRasterWindow` | implemented | QPainter raster window |
| `QRawFont` | partial | Resolved fonts, glyph metrics, raster coverage, outlines and OpenType tables. |
| `QRegExpValidator` | partial | Validates complete matches and prefixes of supported QRegExp patterns. |
| `QRegion` | partial | Vector and raster geometry built on Skia. |
| `QRegularExpressionValidator` | partial | Validates complete matches and prefixes of supported PCRE2 patterns. |
| `QResizeEvent` | implemented |  |
| `QRgba64` | implemented | 16-bit channels, ARGB32 conversion and alpha arithmetic. |
| `QScreen` | partial | Screen geometry and DPI, refresh rate, name and capture of KestrelUI windows. |
| `QScrollEvent` | implemented | Content position, overshoot and sequence state |
| `QScrollPrepareEvent` | implemented | Scroll viewport and content-range negotiation |
| `QSessionManager` | partial | Placeholder API with inert session signals. |
| `QShortcutEvent` | implemented |  |
| `QShowEvent` | implemented |  |
| `QStandardItem` | partial | Role data, column operations, accessibility fields, flags and supported item streaming. |
| `QStandardItemModel` | partial | Item roles, hierarchical mutation, header removal, matching and Kestrel item transfers. |
| `QStaticText` | implemented |  |
| `QStatusTipEvent` | implemented |  |
| `QStyleHints` | partial | Shared interaction settings and fixed platform defaults. |
| `QSurface` | partial | Raster surfaces, other surface types stored |
| `QSurfaceFormat` | implemented | Copyable context, framebuffer and swap preferences with application defaults. |
| `QSyntaxHighlighter` | implemented |  |
| `QTabletEvent` | partial | Constructible tablet event. SDL2 pen delivery is unavailable. |
| `QTextBlock` | partial | Paragraph format indices and ranges, code-point positions, line metadata and layout. |
| `QTextBlockFormat` | partial | Paragraph margins, indentation, wrapping, page breaks, tab and task-marker data. |
| `QTextBlockGroup` | partial | Document block membership and virtual member-change notifications. |
| `QTextBlockUserData` | implemented |  |
| `QTextCharFormat` | partial | Font properties, outline and positioning data, hyperlink and decoration properties. |
| `QTextCursor` | partial | Live editing cursors, copy identity, visual navigation and document structures. |
| `QTextDocument` | partial | Rich paragraphs, revision and undo queries, custom object creation and paged layout. |
| `QTextDocumentFragment` | partial | Plain text, HTML and Markdown fragments with supported structure metadata. |
| `QTextDocumentWriter` | partial | UTF-8 plaintext, HTML and Markdown to paths or binary devices. |
| `QTextFormat` | partial | Sparse formats with typed properties, copying and value conversions. |
| `QTextFragment` | partial | Kestrel text model with Python code-point positions. |
| `QTextFrame` | partial | Nested frame queries, immediate child iteration and boundary cursors. |
| `QTextFrameFormat` | partial | Borders, margins, length constraints, float position and page-break preferences. |
| `QTextImageFormat` | partial | Inline image resource name, size and quality metadata. |
| `QTextInlineObject` | partial | Inline metrics and format information. |
| `QTextItem` | partial | Text and metrics for custom paint-engine callbacks. |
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
| `QTouchDevice` | partial | Discovered SDL devices and registered test devices |
| `QTouchEvent` | partial | Contact positions, pressure, state and sequence delivery |
| `QTransform` | partial | Vector and raster geometry built on Skia. |
| `QValidator` | implemented |  |
| `QVector2D` | implemented | Vector arithmetic, geometry and coordinate conversions. |
| `QVector3D` | implemented | Vector arithmetic, geometry and coordinate conversions. |
| `QVector4D` | implemented | Vector arithmetic, geometry and coordinate conversions. |
| `QWhatsThisClickedEvent` | implemented |  |
| `QWheelEvent` | implemented |  |
| `QWindow` | partial | SDL and offscreen raster window lifecycle, geometry and input |
| `QWindowStateChangeEvent` | implemented |  |

## QtNetwork

| Name | Implemented / partial / missing | Notes |
| --- | --- | --- |
| `QAbstractNetworkCache` | implemented | Base cache API for body devices and metadata. |
| `QAbstractSocket` | partial | TCP/UDP descriptors, I/O, options, state and waits. Raw socket proxy preferences are stored. |
| `QAuthenticator` | implemented | Mutable credentials, authentication realm and options. |
| `QDnsDomainNameRecord` | missing | QHostInfo provides system host-address resolution. |
| `QDnsHostAddressRecord` | missing | QHostInfo provides system host-address resolution. |
| `QDnsLookup` | missing | QHostInfo provides system host-address resolution. |
| `QDnsMailExchangeRecord` | missing |  |
| `QDnsServiceRecord` | missing |  |
| `QDnsTextRecord` | missing |  |
| `QHostAddress` | implemented | IPv4, IPv6, scopes, special addresses and subnet operations. |
| `QHostInfo` | partial | System resolver with asynchronous callbacks and cancellation of delivery. |
| `QHstsPolicy` | missing |  |
| `QHttp2Configuration` | missing | HTTP/1.1 is supported. |
| `QHttpMultiPart` | partial | Multipart subtypes, custom boundary and buffered request bodies. |
| `QHttpPart` | implemented | Raw or typed headers and body data from bytes or a device. |
| `QLocalServer` | partial | POSIX filesystem sockets and access permissions. |
| `QLocalSocket` | partial | POSIX AF_UNIX stream with sequential I/O and waits. |
| `QNetworkAccessManager` | partial | HTTP/1.1, TLS, HTTP proxy, redirects, gzip/deflate, authentication, cache and local URL schemes. |
| `QNetworkAddressEntry` | partial | Address, mask, prefix and broadcast fields. |
| `QNetworkCacheMetaData` | implemented | Cache URL, headers, dates, attributes and persistence flag. |
| `QNetworkConfiguration` | missing |  |
| `QNetworkConfigurationManager` | missing |  |
| `QNetworkCookie` | partial | Cookie values, scope, security, expiry and raw forms. |
| `QNetworkCookieJar` | partial | In-memory host, domain, path, expiry and secure-transport matching. |
| `QNetworkDatagram` | partial | Payload, endpoint metadata and Linux ancillary packet data. |
| `QNetworkDiskCache` | partial | Persistent HTTP cache with explicit freshness and size eviction. |
| `QNetworkInterface` | partial | Interface enumeration and Linux address, hardware and flag details. |
| `QNetworkProxy` | partial | Direct routing and HTTP proxy with CONNECT support for HTTPS. |
| `QNetworkProxyFactory` | missing |  |
| `QNetworkProxyQuery` | missing |  |
| `QNetworkReply` | partial | Buffered sequential response, metadata, progress, TLS signals and abort. |
| `QNetworkRequest` | partial | URL, headers, attributes, TLS, redirect and timeout settings. |
| `QNetworkSession` | missing |  |
| `QOcspCertificateStatus` | missing |  |
| `QOcspResponse` | missing |  |
| `QOcspRevocationReason` | missing |  |
| `QPasswordDigestor` | missing |  |
| `QSsl` | implemented | Common protocol, encoding, key, and option identifiers. |
| `QSslCertificate` | partial | PEM/DER certificate values, hashing and available peer metadata. |
| `QSslCertificateExtension` | missing |  |
| `QSslCipher` | partial | Available or negotiated cipher name, protocol and bit strength. |
| `QSslConfiguration` | partial | Protocol policy, verification modes, CA trust, local chain, key and ALPN. |
| `QSslDiffieHellmanParameters` | missing |  |
| `QSslEllipticCurve` | missing |  |
| `QSslError` | partial | OpenSSL verification error mapping and error descriptions. |
| `QSslKey` | partial | Encoded key value, passphrase and PEM key loading by OpenSSL. |
| `QSslPreSharedKeyAuthenticator` | partial | Identity and key storage. PSK handshakes are unavailable. |
| `QSslSocket` | partial | Client and server TLS, peer verification and opt-in client retry. |
| `QTcpServer` | implemented | TCP listen, descriptor adoption, accept queue, signals and waits. |
| `QTcpSocket` | implemented | Nonblocking TCP transport and sequential I/O. |
| `QUdpSocket` | partial | Unicast, broadcast, connected I/O and multicast membership. |

## QtPrintSupport

| Name | Status | Notes |
| --- | --- | --- |
| `QAbstractPrintDialog` | partial | Printer, range bounds and option flags for Kestrel print settings. |
| `QPageSetupDialog` | implemented | Paper size, orientation, margins and live sheet preview. |
| `QPrintDialog` | partial | Kestrel printer and PDF settings with transactional acceptance. |
| `QPrintEngine` | missing |  |
| `QPrintPreviewDialog` | implemented | Picture-backed preview with zoom, navigation, setup and print. |
| `QPrintPreviewWidget` | implemented | Per-page Skia recording, zoom, and single, facing or overview layouts. |
| `QPrinter` | partial | Paged PDF output and OS command-line spool submission. |
| `QPrinterInfo` | partial | POSIX queue discovery through lpstat. Media capabilities are unavailable. |

## QtSql

| Name | Implemented / partial / missing | Notes |
| --- | --- | --- |
| `QSql` | implemented | Table, cursor, parameter and precision enums. |
| `QSqlDatabase` | partial | Thread-owned QSQLITE connections, including files and URIs. |
| `QSqlDriver` | partial | SQLite features, metadata and SQL generation. Notifications and native handles are unavailable. |
| `QSqlError` | implemented | Error categories, engine codes and paired messages. |
| `QSqlField` | implemented | Column values, type IDs, generated flags and schema metadata. |
| `QSqlIndex` | implemented | Ordered key fields and per-field sort direction. |
| `QSqlQuery` | implemented | Prepared and batch SQL, scrolling and forward-only reads with SQLite. |
| `QSqlQueryModel` | implemented | Incremental SQL results with field headers and row records. |
| `QSqlRecord` | implemented | Ordered, detached field records with indexed or named access. |
| `QSqlRelation` | implemented | Lookup table, key and display column descriptors. |
| `QSqlRelationalDelegate` | partial | Combo-box foreign-key editing plus the standard Kestrel item delegate. |
| `QSqlRelationalTableModel` | implemented | Inner and left joins, display labels and writable keys. |
| `QSqlResult` | partial | SQLite cursor and binding storage behind QSqlQuery. |
| `QSqlTableModel` | implemented | Filtered and sorted table editing with the three submission strategies. |

## QtSvg

| Name | Status | Notes |
| --- | --- | --- |
| `QGraphicsSvgItem` | partial | Static SVG scene item and shared renderer. |
| `QSvgGenerator` | partial | Skia SVGCanvas recording and document metadata. |
| `QSvgRenderer` | partial | Static SVG DOM rendering, element selection and view boxes. |
| `QSvgWidget` | implemented | Display a static SVG document in a widget. |

## QtTest

| Name | Status | Notes |
| --- | --- | --- |
| `QSignalSpy` | partial | Records Python signal arguments and waits through the Kestrel event loop. |
| `QTest` | partial | Widget input and waiting helpers for the offscreen platform. |

## QtWidgets

| Name | Implemented / partial / missing | Notes |
| --- | --- | --- |
| `QAbstractButton` | implemented |  |
| `QAbstractGraphicsShapeItem` | implemented | Pen, brush, path geometry, and default selection painting. |
| `QAbstractItemDelegate` | implemented |  |
| `QAbstractItemView` | partial | Virtualized painting, dirty regions, deferred layouts, selection commands and editor lifecycle. |
| `QAbstractScrollArea` | implemented |  |
| `QAbstractSlider` | implemented |  |
| `QAbstractSpinBox` | implemented |  |
| `QAccessibleWidget` | partial | Default widget text, role, state, geometry, traversal and actions. |
| `QAction` | implemented | Widget and graphics-widget associations, menu presentation and shortcuts. |
| `QActionGroup` | implemented |  |
| `QApplication` | partial | Kestrel event dispatcher, platform integration, application font metrics and global layout strut. |
| `QBoxLayout` | implemented |  |
| `QButtonGroup` | implemented |  |
| `QCalendarWidget` | partial | Locale-aware Gregorian month grid, date ranges, ISO weeks and date formatting. |
| `QCheckBox` | implemented |  |
| `QColorDialog` | partial | Kestrel-drawn choosers with common options. |
| `QColumnView` | partial | Miller columns, keyboard traversal, preview and horizontal scrolling. |
| `QComboBox` | partial | Editing, placeholder text, external model roots and columns, and popup delegate selection. |
| `QCommandLinkButton` | implemented | Two-line command presentation with push-button and default-button behavior. |
| `QCommonStyle` | partial | Kestrel style primitives, metrics, options and widget stylesheet polish. |
| `QCompleter` | implemented |  |
| `QDataWidgetMapper` | partial | Record navigation, user-property mappings, delegates and submit policies. |
| `QDateEdit` | implemented | Section-based date editing, locale formats and a calendar popup. |
| `QDateTimeEdit` | partial | Date and time sections, bounded values, time specifications and a calendar popup. |
| `QDesktopWidget` | implemented | Legacy screen and work-area queries backed by platform screens. |
| `QDial` | implemented |  |
| `QDialog` | implemented |  |
| `QDialogButtonBox` | implemented |  |
| `QDirModel` | partial | Synchronous local directory model with filters, sorting and filesystem changes. |
| `QDockWidget` | partial | Docked layout, visibility, and floating to an owned tool window. Interactive relocation is unavailable. |
| `QDoubleSpinBox` | partial | Locale-independent number entry. |
| `QErrorMessage` | partial | Queued dialogs and suppression by text or type. Logging integration requires the core message hook. |
| `QFileDialog` | partial | Local file URLs and signals, MIME filters, sidebar, history, proxy models and Kestrel state. |
| `QFileIconProvider` | partial | Kestrel vector icons and local file type descriptions. |
| `QFileSystemModel` | partial | Lazy synchronous listing, directory polling and pluggable icon provider. |
| `QFocusFrame` | implemented | Tracks target geometry and uses the Kestrel focus outline. |
| `QFontComboBox` | implemented | Writing-system and font filters with visible-row font previews. |
| `QFontDialog` | partial | Kestrel-drawn chooser with button visibility and font family filters. |
| `QFormLayout` | implemented | Form rows, wrapping, alignment and ownership-preserving row extraction. |
| `QFrame` | partial | Kestrel windowing, painting, focus and local style sheets. See the migration guide. |
| `QGesture` | implemented | Gesture state, hot spot and cancellation policy |
| `QGestureEvent` | implemented | Per-gesture acceptance and scene mapping |
| `QGestureRecognizer` | partial | Custom touch recognizers and result flags |
| `QGraphicsAnchor` | partial | Spacing and stored sizing policy for same-axis anchors. |
| `QGraphicsAnchorLayout` | partial | Simple edge and center anchors on each layout axis. |
| `QGraphicsBlurEffect` | implemented | Skia Gaussian blur with radius and stored quality hints. |
| `QGraphicsColorizeEffect` | implemented | Skia luminance-based tint with color and strength. |
| `QGraphicsDropShadowEffect` | implemented | Skia drop shadow with offset, color, and blur radius. |
| `QGraphicsEffect` | partial | Item and widget source drawing, effect bounds, lifecycle, and enable state. |
| `QGraphicsEllipseItem` | implemented | Ellipse and pie-sector geometry, hit shape, and drawing. |
| `QGraphicsGridLayout` | implemented | Rows, columns, spanning items, spacing, sizing, stretch, and alignment. |
| `QGraphicsItem` | partial | Transforms, clipping, focus proxies, modal panels, coverage regions and viewport scrolling. |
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
| `QGraphicsProxyWidget` | partial | Embedded QWidget trees, child proxy creation and pointer, keyboard and input-method routing. |
| `QGraphicsRectItem` | implemented | Rectangle geometry, styling, and painting. |
| `QGraphicsRotation` | implemented | Axis and origin-relative rotation |
| `QGraphicsScale` | implemented | Origin-relative 3D scaling |
| `QGraphicsScene` | partial | Indexed rendering, modal focus and activation, animation phases and overridable scene input routing. |
| `QGraphicsSceneContextMenuEvent` | implemented | Context-menu reason, position, and modifiers. |
| `QGraphicsSceneDragDropEvent` | implemented | MIME data and item-local drag/drop delivery |
| `QGraphicsSceneEvent` | implemented | Base event with originating widget and timestamp. |
| `QGraphicsSceneHelpEvent` | implemented | Scene help position and item tooltip dispatch |
| `QGraphicsSceneHoverEvent` | implemented | Current and previous hover positions across coordinate spaces. |
| `QGraphicsSceneMouseEvent` | implemented | Pointer coordinates, button state, and per-button press positions. |
| `QGraphicsSceneMoveEvent` | implemented | Previous and current graphics-widget positions. |
| `QGraphicsSceneResizeEvent` | implemented | Previous and current graphics-widget sizes. |
| `QGraphicsSceneWheelEvent` | implemented | Wheel delta, orientation, modifiers, buttons, and positions. |
| `QGraphicsSimpleTextItem` | partial | Plain text, font, brush, and optional pen color. |
| `QGraphicsTextItem` | partial | Document layout, hyperlinks, editable Tab navigation and input-method queries. |
| `QGraphicsTransform` | implemented | Composable item transform operations |
| `QGraphicsView` | partial | Scroll-area projection, interaction, render hints, background caching, and redraw modes. |
| `QGraphicsWidget` | partial | Window frames, inherited styling, layouts, focus navigation, actions and shortcuts. |
| `QGridLayout` | implemented | Spanning items, automatic positioning and configurable grid origin. |
| `QGroupBox` | implemented |  |
| `QHBoxLayout` | implemented |  |
| `QHeaderView` | partial | Section sizing, capped contents sampling, customizable painting and versioned Kestrel state. |
| `QInputDialog` | partial | Reusable text and numeric modes, plus static multiline and list prompts. |
| `QItemDelegate` | implemented |  |
| `QItemEditorCreatorBase` | implemented | Base protocol for Python editor creators. |
| `QItemEditorFactory` | partial | Per-type editor registration and shared defaults for common value types. |
| `QKeyEventTransition` | implemented | Key matching with a keyboard modifier mask. |
| `QKeySequenceEdit` | implemented | Four-chord recording with native display and an idle completion signal. |
| `QLCDNumber` | implemented | Seven-segment number bases, string display, segment styles and overflow checks. |
| `QLabel` | partial | Rich-text subset, mouse selection, and keyboard link navigation. |
| `QLayout` | implemented | Layout ownership, alignment, contents geometry, menu bar and host layout events. |
| `QLayoutItem` | implemented |  |
| `QLineEdit` | partial | Kestrel text editing, custom text margins, modified state, completions and popups. |
| `QListView` | partial | List and icon-grid rendering, item positioning, model drag/drop, wrapping and layout settings. |
| `QListWidget` | partial | Virtualized cells, editing, selection and in-process drag payloads. |
| `QListWidgetItem` | implemented |  |
| `QMacCocoaViewContainer` | partial | Compatibility placeholder for unsupported native Cocoa views. |
| `QMainWindow` | partial | Dock tabs, size-aware splits, internal layout size hints and versioned QByteArray state. |
| `QMdiArea` | partial | Internal document activation, layout, scrolling and document tabs. |
| `QMdiSubWindow` | partial | Internal title bar, move and resize, window states and system menu. |
| `QMenu` | partial | Kestrel menus, sections, style options, nested popups and detachable command windows. |
| `QMenuBar` | partial | Kestrel menu bar with style option hooks and upward-opening menus. |
| `QMessageBox` | partial | Kestrel-drawn message boxes. aboutQt displays About KestrelUI. |
| `QMouseEventTransition` | implemented | Mouse button, modifier mask, and local hit-path matching. |
| `QOpenGLWidget` | partial | OpenGL lifecycle and FBO readback with widget clipping, stacking and high DPI. |
| `QPanGesture` | implemented | Touch translation and acceleration |
| `QPinchGesture` | implemented | Pinch scale, rotation and center |
| `QPlainTextDocumentLayout` | partial | Plain-editor document geometry, redraw requests and caret width. |
| `QPlainTextEdit` | partial | Paragraph editing, character formats, interaction policies and document resource access. |
| `QProgressBar` | implemented |  |
| `QProgressDialog` | implemented | Delayed visibility, cancel callbacks, replaceable controls and completion reset. |
| `QProxyStyle` | partial | Kestrel style primitives, metrics and options. |
| `QPushButton` | implemented |  |
| `QRadioButton` | implemented |  |
| `QRubberBand` | implemented | Line and rectangular overlays with blank-space item-view drag selection. |
| `QScrollArea` | implemented |  |
| `QScrollBar` | implemented |  |
| `QScroller` | partial | Touch and mouse kinetic scrolling and programmatic animation |
| `QScrollerProperties` | partial | Scroll metrics, easing and overshoot policies |
| `QShortcut` | implemented |  |
| `QSizeGrip` | implemented |  |
| `QSizePolicy` | implemented |  |
| `QSlider` | implemented |  |
| `QSpacerItem` | implemented |  |
| `QSpinBox` | partial | Locale-independent number entry. |
| `QSplashScreen` | implemented | Frameless pixmap and status text with show-triggered dismissal. |
| `QSplitter` | partial | Directly parented panes and versioned Kestrel state format. |
| `QSplitterHandle` | implemented |  |
| `QStackedLayout` | implemented |  |
| `QStackedWidget` | implemented |  |
| `QStandardItemEditorCreator` | partial | Python editor class constructor with explicit or inferred user property. |
| `QStatusBar` | implemented |  |
| `QStyle` | partial | Kestrel style primitives, metrics, options and styled subcontrol geometry. |
| `QStyleFactory` | partial | Kestrel style primitives, metrics and options. |
| `QStyleHintReturn` | implemented | Base style hint result with type and version. |
| `QStyleHintReturnMask` | implemented | Region result for Kestrel tooltip, rubber-band and frame hints. |
| `QStyleHintReturnVariant` | implemented | Native Python payload for custom style hints. |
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
| `QStyleOptionTabV4` | implemented | Alias of QStyleOptionTab with a tabIndex. |
| `QStyleOptionTabWidgetFrame` | implemented |  |
| `QStyleOptionTitleBar` | implemented |  |
| `QStyleOptionToolBar` | implemented |  |
| `QStyleOptionToolBox` | implemented | Tab labels, icons and selection used by QToolBox styling. |
| `QStyleOptionToolButton` | implemented |  |
| `QStyleOptionViewItem` | implemented |  |
| `QStylePainter` | partial | Kestrel style primitives, metrics and options. |
| `QStyledItemDelegate` | implemented |  |
| `QSwipeGesture` | implemented | Direction and angle from a touch flick |
| `QSystemTrayIcon` | partial | Stateful API on SDL, with native tray and notification support reported unavailable. |
| `QTabBar` | partial | Tab selection, closable tabs, per-tab button widgets and styled overlaps. |
| `QTabWidget` | partial | North-facing tab strip. |
| `QTableView` | partial | Virtualized editing, header resize and count hooks, and model MIME drag/drop. |
| `QTableWidget` | partial | Virtualized cells, editing, selection and in-process drag payloads. |
| `QTableWidgetItem` | implemented |  |
| `QTableWidgetSelectionRange` | implemented | Inclusive cell ranges and table selection integration. |
| `QTapAndHoldGesture` | implemented | Clock-driven single-contact hold |
| `QTapGesture` | implemented | Single-contact tap recognition |
| `QTextBrowser` | partial | Kestrel text engine with a subset of formatting, navigation, printing and I/O. |
| `QTextEdit` | partial | Rich document editor with title, interaction policy and named-anchor navigation. |
| `QTimeEdit` | implemented | Section-based time editing, locale formats and time ranges. |
| `QToolBar` | partial | Docked layout, visibility, and floating to an owned tool window. Interactive relocation is unavailable. |
| `QToolBox` | implemented | Accordion paging, page metadata, keyboard headers and current-page signaling. |
| `QToolButton` | implemented |  |
| `QToolTip` | implemented |  |
| `QTreeView` | partial | Virtualized rendering, branch navigation, recursive expansion and model MIME drag/drop. |
| `QTreeWidget` | partial | Virtualized item rendering, editing, selection and model MIME drag/drop. |
| `QTreeWidgetItem` | implemented | Per-column font, brushes and sizing, and row spanning on attached items. |
| `QTreeWidgetItemIterator` | partial | Filtered pre-order traversal, signed stepping and Python iteration. |
| `QUndoCommand` | implemented | Reversible commands, macros, merging and obsolescence. |
| `QUndoGroup` | implemented | Active stack selection, signal forwarding and shared actions. |
| `QUndoStack` | implemented | Linear history, clean state, macros, undo limits and actions. |
| `QUndoView` | implemented | Selectable stack history with an initial entry and clean marker. |
| `QVBoxLayout` | implemented |  |
| `QWhatsThis` | partial | Context inspection and rich help bubbles. Help links are rendered as text. |
| `QWidget` | partial | Kestrel windowing, native resource release, painting and focus. See the migration guide. |
| `QWidgetAction` | implemented |  |
| `QWidgetItem` | implemented |  |
| `QWizard` | partial | Pages, fields, lifecycle, validation and footer options. Qt-specific pixmap layouts are omitted. |
| `QWizardPage` | partial | Page metadata, mandatory fields and navigation hooks. Qt-specific pixmaps are omitted. |

## uic

| Name | Implemented / partial / missing | Notes |
| --- | --- | --- |
| `compileUi` | implemented | Generates a Python form using the KestrelUI Designer runtime. |
| `compileUiDir` | implemented | Compiles a directory of forms with optional recursion and output mapping. |
| `loadUi` | partial | Reads Designer 4.x widget forms using the available KestrelUI widgets and properties. |
| `loadUiType` | partial | Returns the form and base widget classes for a Designer 4.x form. |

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

## KestrelUI extensions

The compatibility modules also expose these KestrelUI names.

| Module | Names |
| --- | --- |
| QtCore | `AbstractEventDispatcher`, `Property`, `Signal`, `SimpleEventDispatcher`, `Slot`, `delete`, `isDeleted`, `registerInterpolator`, `setAnimationsEnabled` |
| QtGui | `QTextDocumentLayout`, `QTextDocumentLite`, `kestrelDarkPalette`, `kestrelLightPalette` |
| QtWidgets | `KestrelStyle`, `setDefaultLayoutMetrics` |
| rcc | `compileQrc`, `main` |
