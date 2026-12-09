"""Pure Python primitives for KiteUI's object model and event processing."""

from .application import QCoreApplication
from .eventloop import AbstractEventDispatcher, QEventLoop, SimpleEventDispatcher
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
from .concurrency import (
    QDeadlineTimer, QEventLoopLocker, QReadLocker, QReadWriteLock, QRecursiveMutex,
    QRunnable, QSemaphore, QSemaphoreReleaser, QThreadPool, QWriteLocker,
)
from .file import QFile, QFileDevice, QSaveFile, QTemporaryDir, QTemporaryFile
from .filesystem import QDirIterator, QLockFile, QStorageInfo
from .filesystemwatcher import QFileSystemWatcher
from .iodevice import QIODevice
from .metaobject import (
    Q_ARG, Q_ENUM, Q_RETURN_ARG, QGenericArgument, QGenericReturnArgument,
    QMetaClassInfo, QMetaEnum, QMetaMethod, QMetaObject, QMetaProperty, pyqtClassInfo,
)
from .process import QProcess, QProcessEnvironment
from .resource import QResource
from .signaltools import QObjectCleanupHandler, QSignalBlocker, QSignalMapper
from .textstream import QTextStream, dec, endl, fixed, flush, hex, scientific
from .timeline import QTimeLine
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
from .eventdispatcher import (
    QAbstractEventDispatcher,
    QAbstractNativeEventFilter,
)
from .library import (
    QLibrary,
    QPluginLoader,
)
from .socketnotifier import (
    QSocketNotifier,
)
from .statemachine import (
    QAbstractState,
    QAbstractTransition,
    QEventTransition,
    QFinalState,
    QHistoryState,
    QSignalTransition,
    QState,
    QStateMachine,
)
from .tableproxymodels import (
    QConcatenateTablesProxyModel,
    QTransposeProxyModel,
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
from .bitarray import QBitArray, QByteArrayMatcher
from .collator import QCollator, QCollatorSortKey
from .cryptographichash import QCryptographicHash, QMessageAuthenticationCode
from .datastream import QDataStream
from .ipc import QSharedMemory, QSystemSemaphore
from .mimedatabase import QMimeDatabase, QMimeType
from .regexp import QRegExp
from .textboundaryfinder import QTextBoundaryFinder
from .textcodec import QTextCodec, QTextDecoder, QTextEncoder
from .xmlstream import (
    QXmlStreamAttribute,
    QXmlStreamAttributes,
    QXmlStreamEntityDeclaration,
    QXmlStreamEntityResolver,
    QXmlStreamNamespaceDeclaration,
    QXmlStreamNotationDeclaration,
    QXmlStreamReader,
    QXmlStreamWriter,
)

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
from .fileselector import QFileSelector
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


def __getattr__(name):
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
    return sorted(set(globals()) | _CBOR)


# --- p13_eco exports ---
from .resource import qRegisterResourceData, qUnregisterResourceData

__all__ += ["qRegisterResourceData", "qUnregisterResourceData"]
