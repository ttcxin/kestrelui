"""Pure Python primitives for KiteUI's object model and event processing."""

from .application import QCoreApplication
from .eventloop import AbstractEventDispatcher, SimpleEventDispatcher
from .localeventloop import QEventLoop
from .events import QChildEvent, QDynamicPropertyChangeEvent, QEvent, QTimerEvent
from .geometry import QLine, QLineF, QMargins, QMarginsF, QPoint, QPointF, QRect, QRectF, QSize, QSizeF
from .object import QObject, delete, isDeleted
from .qt import Qt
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
from .animation import (
    QAbstractAnimation, QAnimationGroup, QParallelAnimationGroup, QPauseAnimation,
    QPropertyAnimation, QSequentialAnimationGroup, QVariantAnimation,
    registerInterpolator, setAnimationsEnabled,
)
from .easing import QEasingCurve

__all__ += [
    "QEasingCurve", "QAbstractAnimation", "QVariantAnimation", "QPropertyAnimation",
    "QAnimationGroup", "QSequentialAnimationGroup", "QParallelAnimationGroup",
    "QPauseAnimation", "registerInterpolator", "setAnimationsEnabled",
]

# --- p5_views exports ---
from .abstractitemmodel import (
    QAbstractItemModel, QAbstractListModel, QAbstractTableModel, QModelIndex, QPersistentModelIndex,
)
from .stringlistmodel import QStringListModel

__all__ += [
    "QAbstractItemModel", "QAbstractListModel", "QAbstractTableModel", "QModelIndex",
    "QPersistentModelIndex", "QStringListModel",
]
from .identityproxymodel import QIdentityProxyModel
from .sortfilterproxymodel import QSortFilterProxyModel

__all__ += ["QIdentityProxyModel", "QSortFilterProxyModel"]
from .itemselectionmodel import QItemSelection, QItemSelectionModel, QItemSelectionRange

__all__ += ["QItemSelection", "QItemSelectionModel", "QItemSelectionRange"]

# --- p5_extras exports ---
from .paths import QDir, QFileInfo, QStandardPaths
from .settings import QSettings

__all__ += ["QDir", "QFileInfo", "QSettings", "QStandardPaths"]

# --- p7_dnd exports ---
from .mimedata import QMimeData

__all__ += ["QMimeData"]

# --- p7_core_b exports ---
from .buffer import QBuffer
from .file import QFile, QFileDevice, QSaveFile, QTemporaryDir, QTemporaryFile
from .iodevice import QIODevice
from .metaobject import (
    Q_ARG, Q_ENUM, Q_RETURN_ARG, QGenericArgument, QGenericReturnArgument,
    QMetaClassInfo, QMetaEnum, QMetaMethod, QMetaObject, QMetaProperty, pyqtClassInfo,
)
from .resource import QResource
from .translator import QTranslator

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
from .bytearray import QByteArray
from .commandline import QCommandLineOption, QCommandLineParser
from .datetime import QDate, QDateTime, QTime, QTimeZone
from .json import QJsonDocument, QJsonParseError, QJsonValue
from .locale import QLocale
from .logging import (
    QLoggingCategory, QMessageLogContext, QtCriticalMsg, QtDebugMsg, QtFatalMsg,
    QtInfoMsg, QtMsgType, QtSystemMsg, QtWarningMsg, qCritical, qDebug, qFatal,
    qInfo, qInstallMessageHandler, qSetMessagePattern, qWarning,
)
from .systemvalues import QLibraryInfo, QOperatingSystemVersion, QRandomGenerator, QSysInfo, QT_VERSION, QUuid, QVersionNumber
from .url import QUrl, QUrlQuery

__all__ += [
    "QByteArray", "QCommandLineOption", "QCommandLineParser", "QDate", "QDateTime",
    "QJsonDocument", "QJsonParseError", "QJsonValue", "QLibraryInfo", "QLocale", "QLoggingCategory",
    "QMessageLogContext", "QOperatingSystemVersion", "QRandomGenerator", "QSysInfo", "QT_VERSION",
    "QTime", "QTimeZone", "QUrl", "QUrlQuery", "QUuid", "QVersionNumber", "QtCriticalMsg",
    "QtDebugMsg", "QtFatalMsg", "QtInfoMsg", "QtMsgType", "QtSystemMsg", "QtWarningMsg", "qCritical",
    "qDebug", "qFatal", "qInfo", "qInstallMessageHandler", "qSetMessagePattern", "qWarning",
]

# --- p8_core_d exports ---
from .calendar import QCalendar
from .socketnotifier import (
    QSocketNotifier,
)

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
from .regexp import QRegExp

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
from .logging import QMessageLogger
from .regularexpression import QRegularExpression, QRegularExpressionMatch, QRegularExpressionMatchIterator
from .socketnotifier import QWinEventNotifier
from .variant import QMetaType, QVariant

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
    return sorted(set(globals()) | set(__all__))


# --- p13_eco exports ---
from .resource import qRegisterResourceData, qUnregisterResourceData

__all__ += ["qRegisterResourceData", "qUnregisterResourceData"]


_DEFERRED_EXPORTS = {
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
    'QAbstractEventDispatcher': ('.eventdispatcher', 'QAbstractEventDispatcher'),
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


def __getattr__(name):
    """Load an exported class or function on first access."""
    target = _DEFERRED_EXPORTS.get(name)
    if target is None:
        return _cbor_export(name)

    from importlib import import_module

    module, member = target
    value = getattr(import_module(module, __package__), member)
    globals()[name] = value
    return value
