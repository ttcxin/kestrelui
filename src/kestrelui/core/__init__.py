"""Pure Python primitives for KestrelUI's object model and event processing."""

from kestrelui._version import QT_VERSION

from .application import QCoreApplication
from .eventloop import AbstractEventDispatcher, QEventLoop, SimpleEventDispatcher
from .events import QChildEvent, QDynamicPropertyChangeEvent, QEvent, QTimerEvent
from .geometry import QLine, QLineF, QMargins, QMarginsF, QPoint, QPointF, QRect, QRectF, QSize, QSizeF
from .object import QObject, delete, isDeleted
from .qt import QKeyCombination, Qt
from .signals import Property, Signal, Slot, pyqtProperty, pyqtSignal, pyqtSlot
from .thread import QMutex, QMutexLocker, QThread, QWaitCondition
from .timer import QBasicTimer, QElapsedTimer, QTimer

__all__ = [
    "QObject", "Signal", "Slot", "Property", "pyqtSignal", "pyqtSlot", "pyqtProperty",
    "QEvent", "QTimerEvent", "QChildEvent", "QDynamicPropertyChangeEvent",
    "QCoreApplication", "QEventLoop", "QTimer", "QElapsedTimer", "QBasicTimer",
    "QThread", "QMutex", "QMutexLocker", "QWaitCondition", "QPoint", "QPointF",
    "QSize", "QSizeF", "QRect", "QRectF", "QMargins", "QMarginsF", "QLine", "QLineF",
    "Qt", "delete", "isDeleted", "AbstractEventDispatcher", "SimpleEventDispatcher",
]

# --- animation exports ---

__all__ += [
    "QEasingCurve", "QAbstractAnimation", "QVariantAnimation", "QPropertyAnimation",
    "QAnimationGroup", "QSequentialAnimationGroup", "QParallelAnimationGroup",
    "QPauseAnimation", "registerInterpolator", "setAnimationsEnabled",
]

# --- p5_views exports ---

__all__ += [
    "QAbstractItemModel", "QAbstractListModel", "QAbstractTableModel", "QModelIndex",
    "QPersistentModelIndex", "QStringListModel",
]

__all__ += ["QIdentityProxyModel", "QSortFilterProxyModel"]

__all__ += ["QItemSelection", "QItemSelectionModel", "QItemSelectionRange"]

# --- p5_extras exports ---

__all__ += ["QDir", "QFileInfo", "QSettings", "QStandardPaths"]

# --- p7_dnd exports ---

__all__ += ["QMimeData"]

# --- p7_core_b exports ---

__all__ += [
    "QBuffer", "QDeadlineTimer", "QDirIterator", "QEventLoopLocker", "QFile",
    "QFileDevice", "QFileSystemWatcher", "QGenericArgument", "QGenericReturnArgument",
    "QIODevice", "QLockFile", "QMetaClassInfo", "QMetaEnum", "QMetaMethod", "QMetaObject",
    "QMetaProperty", "QObjectCleanupHandler", "QProcess", "QProcessEnvironment", "QReadLocker",
    "QReadWriteLock", "QRecursiveMutex", "QResource", "QRunnable", "QSaveFile", "QSemaphore",
    "QSemaphoreReleaser", "QSignalBlocker", "QSignalMapper", "QStorageInfo", "QTemporaryDir",
    "QTemporaryFile", "QTextStream", "QThreadPool", "QTimeLine", "QTranslator", "QWriteLocker",
    "Q_ARG", "Q_ENUM", "Q_RETURN_ARG", "dec", "endl", "fixed", "flush", "hex",
    "pyqtClassInfo", "scientific",
]

# --- p7_core_a exports ---

__all__ += [
    "QByteArray", "QCommandLineOption", "QCommandLineParser", "QDate", "QDateTime",
    "QJsonDocument", "QJsonParseError", "QJsonValue", "QLibraryInfo", "QLocale", "QLoggingCategory",
    "QMessageLogContext", "QOperatingSystemVersion", "QRandomGenerator", "QSysInfo", "QT_VERSION",
    "QTime", "QTimeZone", "QUrl", "QUrlQuery", "QUuid", "QVersionNumber", "QtCriticalMsg",
    "QtDebugMsg", "QtFatalMsg", "QtInfoMsg", "QtMsgType", "QtSystemMsg", "QtWarningMsg", "qCritical",
    "qDebug", "qFatal", "qInfo", "qInstallMessageHandler", "qSetMessagePattern", "qWarning",
]

# --- p8_core_d exports ---

__all__ += [
    "QAbstractEventDispatcher",
    "QAbstractNativeEventFilter",
    "QAbstractState",
    "QAbstractTransition",
    "QCalendar",
    "QConcatenateTablesProxyModel",
    "QEventTransition",
    "QFinalState",
    "QHistoryState",
    "QLibrary",
    "QPluginLoader",
    "QSignalTransition",
    "QSocketNotifier",
    "QState",
    "QStateMachine",
    "QTransposeProxyModel",
]

# --- p8_core_c exports ---

__all__ += [
    "QBitArray",
    "QByteArrayMatcher",
    "QCollator",
    "QCollatorSortKey",
    "QCryptographicHash",
    "QDataStream",
    "QMessageAuthenticationCode",
    "QMimeDatabase",
    "QMimeType",
    "QRegExp",
    "QSharedMemory",
    "QSystemSemaphore",
    "QTextBoundaryFinder",
    "QTextCodec",
    "QTextDecoder",
    "QTextEncoder",
    "QXmlStreamAttribute",
    "QXmlStreamAttributes",
    "QXmlStreamEntityDeclaration",
    "QXmlStreamEntityResolver",
    "QXmlStreamNamespaceDeclaration",
    "QXmlStreamNotationDeclaration",
    "QXmlStreamReader",
    "QXmlStreamWriter",
]

# --- p9_misc exports ---

__all__ += [
    "QCborArray", "QCborError", "QCborKnownTags", "QCborMap", "QCborNegativeInteger",
    "QCborParserError", "QCborSimpleType", "QCborStreamReader", "QCborStreamWriter",
    "QCborTag", "QCborValue", "QFileSelector", "QMessageLogger", "QMetaType",
    "QRegularExpression", "QRegularExpressionMatch", "QRegularExpressionMatchIterator",
    "QVariant", "QWinEventNotifier",
]


_CBOR_STREAM = {"QCborStreamReader", "QCborStreamWriter"}
_CBOR = frozenset(name for name in __all__ if name.startswith("QCbor"))


def _cbor_export(name):
    """Resolve CBOR exports without loading the codecs for other core APIs."""
    if name not in _CBOR:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from importlib import import_module

    module = import_module(".cborstream" if name in _CBOR_STREAM else ".cbor", __name__)
    value = getattr(module, name)
    globals()[name] = value
    return value


def __dir__():
    """List core exports, including deferred CBOR names."""
    return sorted(set(_dir_export()) | set(__all__))


# --- p13_eco exports ---

__all__ += ["qRegisterResourceData", "qUnregisterResourceData"]


# --- p22_qt6 exports ---
__all__ += ["ClassInfo", "QKeyCombination"]


_GROUPS = {
    '.animation': (
        'QAbstractAnimation', 'QAnimationGroup', 'QParallelAnimationGroup', 'QPauseAnimation',
        'QPropertyAnimation', 'QSequentialAnimationGroup', 'QVariantAnimation', 'registerInterpolator',
        'setAnimationsEnabled',
    ),
    '.easing': ('QEasingCurve',),
    '.abstractitemmodel': (
        'QAbstractItemModel', 'QAbstractListModel', 'QAbstractTableModel', 'QModelIndex',
        'QPersistentModelIndex',
    ),
    '.stringlistmodel': ('QStringListModel',),
    '.identityproxymodel': ('QIdentityProxyModel',),
    '.sortfilterproxymodel': ('QSortFilterProxyModel',),
    '.itemselectionmodel': ('QItemSelection', 'QItemSelectionModel', 'QItemSelectionRange'),
    '.paths': ('QDir', 'QFileInfo', 'QStandardPaths'),
    '.settings': ('QSettings',),
    '.mimedata': ('QMimeData',),
    '.buffer': ('QBuffer',),
    '.file': ('QFile', 'QFileDevice', 'QSaveFile', 'QTemporaryDir', 'QTemporaryFile'),
    '.iodevice': ('QIODevice',),
    '.metaobject': (
        'Q_ARG', 'Q_ENUM', 'Q_RETURN_ARG', 'QGenericArgument', 'QGenericReturnArgument',
        'ClassInfo', 'QMetaClassInfo', 'QMetaEnum', 'QMetaMethod', 'QMetaObject', 'QMetaProperty', 'pyqtClassInfo',
    ),
    '.translator': ('QTranslator',),
    '.bytearray': ('QByteArray',),
    '.commandline': ('QCommandLineOption', 'QCommandLineParser'),
    '.datetime': ('QDate', 'QDateTime', 'QTime', 'QTimeZone'),
    '.json': ('QJsonDocument', 'QJsonParseError', 'QJsonValue'),
    '.locale': ('QLocale',),
    '.systemvalues': (
        'QLibraryInfo', 'QOperatingSystemVersion', 'QRandomGenerator', 'QSysInfo', 'QUuid',
        'QVersionNumber',
    ),
    '.url': ('QUrl', 'QUrlQuery'),
    '.calendar': ('QCalendar',),
    '.regexp': ('QRegExp',),
    '.logging': (
        'QLoggingCategory', 'QMessageLogContext', 'QtCriticalMsg', 'QtDebugMsg', 'QtFatalMsg',
        'QtInfoMsg', 'QtMsgType', 'QtSystemMsg', 'QtWarningMsg', 'qCritical', 'qDebug', 'qFatal',
        'qInfo', 'qInstallMessageHandler', 'qSetMessagePattern', 'qWarning', 'QMessageLogger',
    ),
    '.regularexpression': (
        'QRegularExpression', 'QRegularExpressionMatch', 'QRegularExpressionMatchIterator',
    ),
    '.socketnotifier': ('QSocketNotifier', 'QWinEventNotifier'),
    '.variant': ('QMetaType', 'QVariant'),
    '.resource': ('QResource', 'qRegisterResourceData', 'qUnregisterResourceData'),
}
_DEFERRED_EXPORTS = {
    'QAbstractEventDispatcher': ('.eventdispatcher', 'QAbstractEventDispatcher'),
    'QDeadlineTimer': ('.concurrency', 'QDeadlineTimer'),
    'QEventLoopLocker': ('.concurrency', 'QEventLoopLocker'),
    'QReadLocker': ('.concurrency', 'QReadLocker'),
    'QReadWriteLock': ('.concurrency', 'QReadWriteLock'),
    'QRecursiveMutex': ('.concurrency', 'QRecursiveMutex'),
    'QRunnable': ('.concurrency', 'QRunnable'),
    'QSemaphore': ('.concurrency', 'QSemaphore'),
    'QSemaphoreReleaser': ('.concurrency', 'QSemaphoreReleaser'),
    'QThreadPool': ('.concurrency', 'QThreadPool'),
    'QWriteLocker': ('.concurrency', 'QWriteLocker'),
    'QDirIterator': ('.filesystem', 'QDirIterator'),
    'QLockFile': ('.filesystem', 'QLockFile'),
    'QStorageInfo': ('.filesystem', 'QStorageInfo'),
    'QFileSystemWatcher': ('.filesystemwatcher', 'QFileSystemWatcher'),
    'QProcess': ('.process', 'QProcess'),
    'QProcessEnvironment': ('.process', 'QProcessEnvironment'),
    'QObjectCleanupHandler': ('.signaltools', 'QObjectCleanupHandler'),
    'QSignalBlocker': ('.signaltools', 'QSignalBlocker'),
    'QSignalMapper': ('.signaltools', 'QSignalMapper'),
    'QTextStream': ('.textstream', 'QTextStream'),
    'dec': ('.textstream', 'dec'),
    'endl': ('.textstream', 'endl'),
    'fixed': ('.textstream', 'fixed'),
    'flush': ('.textstream', 'flush'),
    'hex': ('.textstream', 'hex'),
    'scientific': ('.textstream', 'scientific'),
    'QTimeLine': ('.timeline', 'QTimeLine'),
    'QAbstractNativeEventFilter': ('.eventdispatcher', 'QAbstractNativeEventFilter'),
    'QLibrary': ('.library', 'QLibrary'),
    'QPluginLoader': ('.library', 'QPluginLoader'),
    'QAbstractState': ('.statemachine', 'QAbstractState'),
    'QAbstractTransition': ('.statemachine', 'QAbstractTransition'),
    'QEventTransition': ('.statemachine', 'QEventTransition'),
    'QFinalState': ('.statemachine', 'QFinalState'),
    'QHistoryState': ('.statemachine', 'QHistoryState'),
    'QSignalTransition': ('.statemachine', 'QSignalTransition'),
    'QState': ('.statemachine', 'QState'),
    'QStateMachine': ('.statemachine', 'QStateMachine'),
    'QConcatenateTablesProxyModel': ('.tableproxymodels', 'QConcatenateTablesProxyModel'),
    'QTransposeProxyModel': ('.tableproxymodels', 'QTransposeProxyModel'),
    'QBitArray': ('.bitarray', 'QBitArray'),
    'QByteArrayMatcher': ('.bitarray', 'QByteArrayMatcher'),
    'QCollator': ('.collator', 'QCollator'),
    'QCollatorSortKey': ('.collator', 'QCollatorSortKey'),
    'QCryptographicHash': ('.cryptographichash', 'QCryptographicHash'),
    'QMessageAuthenticationCode': ('.cryptographichash', 'QMessageAuthenticationCode'),
    'QDataStream': ('.datastream', 'QDataStream'),
    'QSharedMemory': ('.ipc', 'QSharedMemory'),
    'QSystemSemaphore': ('.ipc', 'QSystemSemaphore'),
    'QMimeDatabase': ('.mimedatabase', 'QMimeDatabase'),
    'QMimeType': ('.mimedatabase', 'QMimeType'),
    'QTextBoundaryFinder': ('.textboundaryfinder', 'QTextBoundaryFinder'),
    'QTextCodec': ('.textcodec', 'QTextCodec'),
    'QTextDecoder': ('.textcodec', 'QTextDecoder'),
    'QTextEncoder': ('.textcodec', 'QTextEncoder'),
    'QXmlStreamAttribute': ('.xmlstream', 'QXmlStreamAttribute'),
    'QXmlStreamAttributes': ('.xmlstream', 'QXmlStreamAttributes'),
    'QXmlStreamEntityDeclaration': ('.xmlstream', 'QXmlStreamEntityDeclaration'),
    'QXmlStreamEntityResolver': ('.xmlstream', 'QXmlStreamEntityResolver'),
    'QXmlStreamNamespaceDeclaration': ('.xmlstream', 'QXmlStreamNamespaceDeclaration'),
    'QXmlStreamNotationDeclaration': ('.xmlstream', 'QXmlStreamNotationDeclaration'),
    'QXmlStreamReader': ('.xmlstream', 'QXmlStreamReader'),
    'QXmlStreamWriter': ('.xmlstream', 'QXmlStreamWriter'),
    'QFileSelector': ('.fileselector', 'QFileSelector'),
}


from kestrelui._lazy import exports as _exports

_SUBMODULES = tuple(source[1:] for source in _GROUPS) + (
    '_compat_bytes', '_datetime_format', '_gregorian', '_locale_data', '_locale_enums',
    '_model_mime', '_model_values', '_posted_call', '_settings_storage', 'bitarray',
)
_lookup_export, _dir_export = _exports(
    globals(), _GROUPS, _SUBMODULES, aliases=_DEFERRED_EXPORTS,
)


def __getattr__(name):
    """Load an exported class or function on first access."""
    if name in _CBOR:
        return _cbor_export(name)
    return _lookup_export(name)
