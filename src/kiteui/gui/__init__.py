"""KiteUI graphics primitives and paint devices."""

from .brush import QBrush, QConicalGradient, QGradient, QLinearGradient, QRadialGradient
from .color import QColor
from .icon import QIcon
from .image import QBitmap, QImage, QPixmap
from .paintdevice import QPaintDevice, _SkiaCanvasDevice
from .painter import QPainter
from .palette import QPalette, kiteDarkPalette, kiteLightPalette
from .path import QPainterPath, QPainterPathStroker
from .pen import QPen
from .polygon import QPolygon, QPolygonF
from .region import QRegion
from .transform import QTransform

# P2-text and P2-events add their imports and public names here.

__all__ = [
    "QBitmap", "QBrush", "QColor", "QConicalGradient", "QGradient", "QIcon", "QImage",
    "QLinearGradient", "QPaintDevice", "QPainter", "QPainterPath", "QPainterPathStroker",
    "QPalette", "QPen", "QPixmap", "QPolygon", "QPolygonF", "QRadialGradient", "QRegion",
    "QTransform", "kiteDarkPalette", "kiteLightPalette",
]

# --- font exports ---
from .font import QFont, QFontInfo
from .fontdatabase import QFontDatabase
from .fontmetrics import QFontMetrics, QFontMetricsF
from .statictext import QStaticText
from .textdocument_lite import QTextDocumentLite
from .textoption import QTextOption

__all__ += [
    "QFont", "QFontDatabase", "QFontInfo", "QFontMetrics", "QFontMetricsF",
    "QStaticText", "QTextDocumentLite", "QTextOption",
]

# --- guiapplication exports ---
from .clipboard import QClipboard
from .cursor import QCursor
from .desktopservices import QDesktopServices
from .guiapplication import QGuiApplication
from .inputmethod import QInputMethod
from .keysequence import QKeySequence
from .screen import QScreen

__all__ += ["QClipboard", "QCursor", "QDesktopServices", "QGuiApplication", "QInputMethod", "QKeySequence", "QScreen"]
# --- end guiapplication exports ---

from .validator import QDoubleValidator, QIntValidator, QRegularExpression, QRegularExpressionValidator, QValidator

__all__ += ["QDoubleValidator", "QIntValidator", "QRegularExpression", "QRegularExpressionValidator", "QValidator"]

# --- p5_text exports ---
from .textblock import QTextBlock, QTextBlockUserData, QTextFragment
from .textcursor import QTextCursor, QTextDocumentFragment
from .textdocument import QTextDocument
from .textdocumentlayout import QTextDocumentLayout
from .textformat import QTextBlockFormat, QTextCharFormat, QTextFormat
from .syntaxhighlighter import QSyntaxHighlighter

__all__ += [
    "QSyntaxHighlighter", "QTextBlock", "QTextBlockFormat", "QTextBlockUserData",
    "QTextCharFormat", "QTextCursor", "QTextDocument", "QTextDocumentFragment",
    "QTextDocumentLayout", "QTextFormat", "QTextFragment",
]

# --- p5_views exports ---
from .standarditemmodel import QStandardItem, QStandardItemModel

__all__ += ["QStandardItem", "QStandardItemModel"]

# --- p7_dnd exports ---
from .drag import QDrag, QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent

__all__ += ["QDrag", "QDragEnterEvent", "QDragLeaveEvent", "QDragMoveEvent", "QDropEvent"]

# --- p7_graphics exports ---
from .pagedpaint import QPagedPaintDevice, QPageLayout, QPageSize, QPdfWriter

__all__ += ["QPagedPaintDevice", "QPageLayout", "QPageSize", "QPdfWriter"]


# --- p8_gui_a exports ---
from .colorconstants import QColorConstants, QRgba64
from .imageio import QImageIOHandler, QImageReader, QImageWriter
from .matrices import (
    QMatrix2x2, QMatrix2x3, QMatrix2x4, QMatrix3x2, QMatrix3x3, QMatrix3x4,
    QMatrix4x2, QMatrix4x3, QMatrix4x4,
)
from .movie import QMovie
from .pixmapcache import QPixmapCache
from .quaternion import QQuaternion
from .stylehints import QStyleHints
from .vectors import QVector2D, QVector3D, QVector4D

__all__ += [
    "QColorConstants", "QGraphicsSvgItem", "QImageIOHandler", "QImageReader", "QImageWriter",
    "QMatrix2x2", "QMatrix2x3", "QMatrix2x4", "QMatrix3x2", "QMatrix3x3", "QMatrix3x4",
    "QMatrix4x2", "QMatrix4x3", "QMatrix4x4", "QMovie", "QPixmapCache", "QQuaternion",
    "QRgba64", "QStyleHints", "QSvgGenerator", "QSvgRenderer", "QSvgWidget", "QVector2D",
    "QVector3D", "QVector4D",
]


def __getattr__(name):
    """Resolve SVG exports when they are first requested."""
    if name in ("QGraphicsSvgItem", "QSvgWidget"):
        from kiteui.widgets import svg
    elif name in ("QSvgGenerator", "QSvgRenderer"):
        from . import svg
    else:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(svg, name)
    globals()[name] = value
    return value


def __dir__():
    """List GUI exports, including deferred SVG names."""
    return sorted(set(globals()) | set(__all__))


# --- p8_print exports ---
from .printer import QPrinter, QPrinterInfo

__all__ += ["QPrinter", "QPrinterInfo"]

# --- p8_core_c exports ---
from .validator import QRegExpValidator

__all__ += ["QRegExpValidator"]

# --- p8_richtext exports ---
from .textdocumentlayout import QAbstractTextDocumentLayout, QTextInlineObject, QTextObjectInterface
from .textdocumentwriter import QTextDocumentWriter
from .textformat import (
    QTextFrameFormat, QTextImageFormat, QTextLength, QTextListFormat, QTextTableCellFormat, QTextTableFormat,
)
from .textlayout import QTextLayout, QTextLine
from .textobjects import QTextBlockGroup, QTextFrame, QTextList, QTextObject, QTextTable, QTextTableCell

__all__ += [
    "QAbstractTextDocumentLayout", "QTextBlockGroup", "QTextDocumentWriter", "QTextFrame",
    "QTextFrameFormat", "QTextImageFormat", "QTextInlineObject", "QTextLayout", "QTextLength",
    "QTextLine", "QTextList", "QTextListFormat", "QTextObject", "QTextObjectInterface",
    "QTextTable", "QTextTableCell", "QTextTableCellFormat", "QTextTableFormat",
]

# --- p9_gui_b exports ---
from .surface import QSurface, QSurfaceFormat
from .touch import QPointingDeviceUniqueId, QTouchDevice, QTouchEvent
from .window import QBackingStore, QPaintDeviceWindow, QRasterWindow, QWindow
from .windowevents import QExposeEvent, QFileOpenEvent, QHelpEvent, QPlatformSurfaceEvent, QScrollEvent, QScrollPrepareEvent

__all__ += [
    "QBackingStore", "QExposeEvent", "QFileOpenEvent", "QHelpEvent", "QPaintDeviceWindow",
    "QPlatformSurfaceEvent", "QPointingDeviceUniqueId", "QRasterWindow", "QScrollEvent",
    "QScrollPrepareEvent", "QSurface", "QSurfaceFormat", "QTouchDevice", "QTouchEvent", "QWindow",
]

# --- p9_misc exports ---
from .colorspace import QColorSpace, QColorTransform
from .iconengine import QIconEngine
from .miscevents import QIconDragEvent, QNativeGestureEvent, QTabletEvent
from .paintengine import QPaintEngine, QPaintEngineState, QTextItem
from .picture import QPicture, QPictureIO
from .pixelformat import QPixelFormat
from .platformcompat import QOffscreenSurface, QSessionManager
from .rawfont import QGlyphRun, QRawFont

__all__ += [
    "QColorSpace", "QColorTransform", "QGlyphRun", "QIconDragEvent", "QIconEngine",
    "QNativeGestureEvent", "QOffscreenSurface", "QPaintEngine", "QPaintEngineState",
    "QPicture", "QPictureIO", "QPixelFormat", "QRawFont", "QSessionManager", "QTabletEvent",
    "QTextItem",
]

# --- p11_a11y exports ---
from .accessible import *
from .accessible import __all__ as _accessible_exports

__all__ += _accessible_exports


# --- p13_eco exports ---
from .color import qRgb, qRgba

__all__ += ["qRgb", "qRgba"]

# --- p16_gl exports ---
from .opengl import QOpenGLContext, QOpenGLContextGroup, QOpenGLFunctions, QOpenGLVersionProfile
from ._glresources import QOpenGLBuffer, QOpenGLVertexArrayObject
from ._glframebuffer import QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat
from ._glshader import QOpenGLShader, QOpenGLShaderProgram
from ._gltexture import QOpenGLTexture, QOpenGLTextureBlitter
from ._gldebug import QOpenGLDebugLogger, QOpenGLDebugMessage
from ._glpaint import QOpenGLWindow

__all__ += [
    "QOpenGLBuffer", "QOpenGLContext", "QOpenGLContextGroup", "QOpenGLDebugLogger",
    "QOpenGLDebugMessage", "QOpenGLFramebufferObject", "QOpenGLFramebufferObjectFormat",
    "QOpenGLFunctions", "QOpenGLShader", "QOpenGLShaderProgram", "QOpenGLTexture",
    "QOpenGLTextureBlitter", "QOpenGLVersionProfile", "QOpenGLVertexArrayObject", "QOpenGLWindow",
]
