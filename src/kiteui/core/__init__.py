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
