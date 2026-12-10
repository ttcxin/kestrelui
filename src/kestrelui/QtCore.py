"""PyQt5-style QtCore imports for KestrelUI."""

import sys as _sys

from . import __version__
from ._version import QT_VERSION


_NATIVE_VERSION = QT_VERSION
PYQT_VERSION_STR = __version__


def _set_compat_versions(version):
    global QT_VERSION_STR, QT_VERSION, PYQT_VERSION
    QT_VERSION_STR = version or __version__
    QT_VERSION = 0x050F02 if version else _NATIVE_VERSION
    PYQT_VERSION = 0x050F07 if version and _sys.version_info >= (3, 12) else _NATIVE_VERSION


_compat = _sys.modules.get("kestrelui.compat")
_set_compat_versions(_compat.QT_COMPAT_VERSION if _compat and _compat._finder.roots else None)
del _compat


def qVersion():
    """Return the KestrelUI release or, with aliases active, the Qt compatibility version."""
    return QT_VERSION_STR


__all__ = [
    "AbstractEventDispatcher",
    "PYQT_VERSION",
    "PYQT_VERSION_STR",
    "Property",
    "QAbstractAnimation",
    "QAbstractItemModel",
    "QAbstractListModel",
    "QAbstractProxyModel",
    "QAbstractTableModel",
    "QAnimationGroup",
    "QBasicTimer",
    "QChildEvent",
    "QCoreApplication",
    "QDir",
    "QDynamicPropertyChangeEvent",
    "QEasingCurve",
    "QElapsedTimer",
    "QEvent",
    "QEventLoop",
    "QFileInfo",
    "QIdentityProxyModel",
    "QItemSelection",
    "QItemSelectionModel",
    "QItemSelectionRange",
    "QLine",
    "QLineF",
    "QMargins",
    "QMarginsF",
    "QModelIndex",
    "QMimeData",
    "QMutex",
    "QMutexLocker",
    "QObject",
    "QParallelAnimationGroup",
    "QPauseAnimation",
    "QPersistentModelIndex",
    "QPoint",
    "QPointF",
    "QPropertyAnimation",
    "QRect",
    "QRectF",
    "QRegularExpression",
    "QRegularExpressionMatch",
    "QSequentialAnimationGroup",
    "QSettings",
    "QSize",
    "QSizeF",
    "QSortFilterProxyModel",
    "QStandardPaths",
    "QStringListModel",
    "QT_VERSION_STR",
    "QThread",
    "QTimer",
    "QTimerEvent",
    "QVariantAnimation",
    "QWaitCondition",
    "Qt",
    "Signal",
    "SimpleEventDispatcher",
    "Slot",
    "delete",
    "isDeleted",
    "pyqtBoundSignal",
    "pyqtProperty",
    "pyqtSignal",
    "pyqtSlot",
    "qVersion",
    "registerInterpolator",
    "setAnimationsEnabled",
]

# --- p7_core_b exports ---

__all__ += [
    "QBuffer",
    "QDeadlineTimer",
    "QDirIterator",
    "QEventLoopLocker",
    "QFile",
    "QFileDevice",
    "QFileSystemWatcher",
    "QGenericArgument",
    "QGenericReturnArgument",
    "QIODevice",
    "QLockFile",
    "QMetaClassInfo",
    "QMetaEnum",
    "QMetaMethod",
    "QMetaObject",
    "QMetaProperty",
    "QObjectCleanupHandler",
    "QProcess",
    "QProcessEnvironment",
    "QReadLocker",
    "QReadWriteLock",
    "QRecursiveMutex",
    "QResource",
    "QRunnable",
    "QSaveFile",
    "QSemaphore",
    "QSemaphoreReleaser",
    "QSignalBlocker",
    "QSignalMapper",
    "QStorageInfo",
    "QTemporaryDir",
    "QTemporaryFile",
    "QTextStream",
    "QThreadPool",
    "QTimeLine",
    "QTranslator",
    "QWriteLocker",
    "Q_ARG",
    "Q_ENUM",
    "Q_RETURN_ARG",
    "dec",
    "endl",
    "fixed",
    "flush",
    "hex",
    "pyqtClassInfo",
    "scientific",
]

# --- p7_core_a exports ---

__all__ += [
    "QByteArray",
    "QCommandLineOption",
    "QCommandLineParser",
    "QDate",
    "QDateTime",
    "QJsonDocument",
    "QJsonParseError",
    "QJsonValue",
    "QLibraryInfo",
    "QLocale",
    "QLoggingCategory",
    "QMessageLogContext",
    "QOperatingSystemVersion",
    "QRandomGenerator",
    "QSysInfo",
    "QT_VERSION",
    "QTime",
    "QTimeZone",
    "QUrl",
    "QUrlQuery",
    "QUuid",
    "QVersionNumber",
    "QtCriticalMsg",
    "QtDebugMsg",
    "QtFatalMsg",
    "QtInfoMsg",
    "QtMsgType",
    "QtSystemMsg",
    "QtWarningMsg",
    "qCritical",
    "qDebug",
    "qFatal",
    "qInfo",
    "qInstallMessageHandler",
    "qSetMessagePattern",
    "qWarning",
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
    "QRegularExpressionMatchIterator", "QVariant", "QWinEventNotifier",
]


# --- p13_eco exports ---

__all__ += ["qRegisterResourceData", "qUnregisterResourceData"]


_ALIASES = {
    "QAbstractProxyModel": (".core.identityproxymodel", "_ProxyModel"),
    "QRegularExpression": (".gui.validator", "QRegularExpression"),
    "QRegularExpressionMatch": (".gui.validator", "QRegularExpressionMatch"),
    "pyqtBoundSignal": (".core.signals", "_BoundSignal"),
}
_CORE_EXPORTS = frozenset(__all__)


def __getattr__(name):
    """Load and retain the canonical object for an exported name."""
    if name not in _CORE_EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from importlib import import_module

    module, member = _ALIASES.get(name, (".core", name))
    value = getattr(import_module(module, __package__), member)
    globals()[name] = value
    return value


def __dir__():
    """Include deferred exports in namespace inspection."""
    return sorted(set(globals()) | _CORE_EXPORTS)
