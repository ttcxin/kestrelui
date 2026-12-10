"""PyQt5-style QtGui imports for KestrelUI."""

from .gui import (
    QBitmap,
    QBrush,
    QClipboard,
    QColor,
    QConicalGradient,
    QCursor,
    QDesktopServices,
    QDoubleValidator,
    QDrag,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QFont,
    QFontDatabase,
    QFontInfo,
    QFontMetrics,
    QFontMetricsF,
    QGradient,
    QGuiApplication,
    QIcon,
    QImage,
    QInputMethod,
    QIntValidator,
    QKeySequence,
    QLinearGradient,
    QPaintDevice,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPalette,
    QPen,
    QPixmap,
    QPolygon,
    QPolygonF,
    QRadialGradient,
    QRegion,
    QRegularExpressionValidator,
    QScreen,
    QStandardItem,
    QStandardItemModel,
    QStaticText,
    QSyntaxHighlighter,
    QTextBlock,
    QTextBlockFormat,
    QTextBlockUserData,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextDocumentFragment,
    QTextDocumentLayout,
    QTextDocumentLite,
    QTextFormat,
    QTextFragment,
    QTextOption,
    QTransform,
    QValidator,
    kestrelDarkPalette,
    kestrelLightPalette,
)
from .gui.events import (
    QActionEvent,
    QCloseEvent,
    QContextMenuEvent,
    QEnterEvent,
    QFocusEvent,
    QHideEvent,
    QHoverEvent,
    QInputEvent,
    QInputMethodEvent,
    QInputMethodQueryEvent,
    QKeyEvent,
    QMouseEvent,
    QMoveEvent,
    QPaintEvent,
    QResizeEvent,
    QShortcutEvent,
    QShowEvent,
    QStatusTipEvent,
    QWhatsThisClickedEvent,
    QWheelEvent,
    QWindowStateChangeEvent,
)
from .gui.validator import (
    QRegExpValidator,
)


__all__ = [
    "QActionEvent",
    "QBitmap",
    "QBrush",
    "QClipboard",
    "QCloseEvent",
    "QColor",
    "QConicalGradient",
    "QContextMenuEvent",
    "QCursor",
    "QDesktopServices",
    "QDoubleValidator",
    "QEnterEvent",
    "QFocusEvent",
    "QDrag",
    "QDragEnterEvent",
    "QDragLeaveEvent",
    "QDragMoveEvent",
    "QDropEvent",
    "QFont",
    "QFontDatabase",
    "QFontInfo",
    "QFontMetrics",
    "QFontMetricsF",
    "QGradient",
    "QGuiApplication",
    "QHideEvent",
    "QHoverEvent",
    "QIcon",
    "QImage",
    "QInputEvent",
    "QInputMethod",
    "QInputMethodEvent",
    "QInputMethodQueryEvent",
    "QIntValidator",
    "QKeyEvent",
    "QKeySequence",
    "QLinearGradient",
    "QMouseEvent",
    "QMoveEvent",
    "QPaintDevice",
    "QPaintEvent",
    "QPainter",
    "QPainterPath",
    "QPainterPathStroker",
    "QPalette",
    "QPen",
    "QPixmap",
    "QPolygon",
    "QPolygonF",
    "QRadialGradient",
    "QRegExpValidator",
    "QRegion",
    "QRegularExpressionValidator",
    "QResizeEvent",
    "QScreen",
    "QShortcutEvent",
    "QShowEvent",
    "QStandardItem",
    "QStandardItemModel",
    "QStaticText",
    "QStatusTipEvent",
    "QSyntaxHighlighter",
    "QTextBlock",
    "QTextBlockFormat",
    "QTextBlockUserData",
    "QTextCharFormat",
    "QTextCursor",
    "QTextDocument",
    "QTextDocumentFragment",
    "QTextDocumentLayout",
    "QTextDocumentLite",
    "QTextFormat",
    "QTextFragment",
    "QTextOption",
    "QTransform",
    "QValidator",
    "QWhatsThisClickedEvent",
    "QWheelEvent",
    "QWindowStateChangeEvent",
    "kestrelDarkPalette",
    "kestrelLightPalette",
]

# --- p7_graphics exports ---
from .gui import QPagedPaintDevice, QPageLayout, QPageSize, QPdfWriter

__all__ += ["QPagedPaintDevice", "QPageLayout", "QPageSize", "QPdfWriter"]


# --- p8_gui_a exports ---
from kestrelui.gui import (
    QColorConstants, QImageIOHandler, QImageReader, QImageWriter, QMatrix2x2, QMatrix2x3,
    QMatrix2x4, QMatrix3x2, QMatrix3x3, QMatrix3x4, QMatrix4x2, QMatrix4x3, QMatrix4x4,
    QMovie, QPixmapCache, QQuaternion, QRgba64, QStyleHints, QVector2D, QVector3D, QVector4D,
)

__all__ += [
    "QColorConstants", "QImageIOHandler", "QImageReader", "QImageWriter", "QMatrix2x2",
    "QMatrix2x3", "QMatrix2x4", "QMatrix3x2", "QMatrix3x3", "QMatrix3x4",
    "QMatrix4x2", "QMatrix4x3", "QMatrix4x4", "QMovie", "QPixmapCache", "QQuaternion",
    "QRgba64", "QStyleHints", "QVector2D", "QVector3D", "QVector4D",
]

# --- p8_richtext exports ---
from .gui import (
    QAbstractTextDocumentLayout, QTextBlockGroup, QTextDocumentWriter, QTextFrame, QTextFrameFormat,
    QTextImageFormat, QTextInlineObject, QTextLayout, QTextLength, QTextLine, QTextList, QTextListFormat,
    QTextObject, QTextObjectInterface, QTextTable, QTextTableCell, QTextTableCellFormat, QTextTableFormat,
)

__all__ += [
    "QAbstractTextDocumentLayout", "QTextBlockGroup", "QTextDocumentWriter", "QTextFrame",
    "QTextFrameFormat", "QTextImageFormat", "QTextInlineObject", "QTextLayout", "QTextLength",
    "QTextLine", "QTextList", "QTextListFormat", "QTextObject", "QTextObjectInterface",
    "QTextTable", "QTextTableCell", "QTextTableCellFormat", "QTextTableFormat",
]

# --- p9_gui_b exports ---
from .gui import (
    QBackingStore, QExposeEvent, QFileOpenEvent, QHelpEvent, QPaintDeviceWindow, QPlatformSurfaceEvent,
    QPointingDeviceUniqueId, QRasterWindow, QScrollEvent, QScrollPrepareEvent, QSurface, QSurfaceFormat,
    QTouchDevice, QTouchEvent, QWindow,
)

__all__ += [
    "QBackingStore", "QExposeEvent", "QFileOpenEvent", "QHelpEvent", "QPaintDeviceWindow",
    "QPlatformSurfaceEvent", "QPointingDeviceUniqueId", "QRasterWindow", "QScrollEvent",
    "QScrollPrepareEvent", "QSurface", "QSurfaceFormat", "QTouchDevice", "QTouchEvent", "QWindow",
]

# --- p9_misc exports ---
from .gui import (
    QColorSpace, QColorTransform, QGlyphRun, QIconDragEvent, QIconEngine,
    QNativeGestureEvent, QOffscreenSurface, QPaintEngine, QPaintEngineState,
    QPicture, QPictureIO, QPixelFormat, QRawFont, QSessionManager, QTabletEvent, QTextItem,
)

__all__ += [
    "QColorSpace", "QColorTransform", "QGlyphRun", "QIconDragEvent", "QIconEngine",
    "QNativeGestureEvent", "QOffscreenSurface", "QPaintEngine", "QPaintEngineState",
    "QPicture", "QPictureIO", "QPixelFormat", "QRawFont", "QSessionManager", "QTabletEvent",
    "QTextItem",
]

# --- p11_a11y exports ---
from .gui.accessible import *
from .gui.accessible import __all__ as _accessible_exports

__all__ += _accessible_exports


# --- p13_eco exports ---
from .gui import qRgb, qRgba

__all__ += ["qRgb", "qRgba"]

# --- p16_gl exports ---
from .gui import (
    QOpenGLBuffer, QOpenGLContext, QOpenGLContextGroup, QOpenGLDebugLogger,
    QOpenGLDebugMessage, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat,
    QOpenGLFunctions, QOpenGLShader, QOpenGLShaderProgram, QOpenGLTexture,
    QOpenGLTextureBlitter, QOpenGLVersionProfile, QOpenGLVertexArrayObject, QOpenGLWindow,
)

__all__ += [
    "QOpenGLBuffer", "QOpenGLContext", "QOpenGLContextGroup", "QOpenGLDebugLogger",
    "QOpenGLDebugMessage", "QOpenGLFramebufferObject", "QOpenGLFramebufferObjectFormat",
    "QOpenGLFunctions", "QOpenGLShader", "QOpenGLShaderProgram", "QOpenGLTexture",
    "QOpenGLTextureBlitter", "QOpenGLVersionProfile", "QOpenGLVertexArrayObject", "QOpenGLWindow",
]
