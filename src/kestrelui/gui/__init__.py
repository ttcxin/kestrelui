"""KestrelUI graphics primitives and paint devices."""

from .accessible import *
from .accessible import __all__ as _accessible_exports

__all__ = [
    "QBitmap", "QBrush", "QColor", "QConicalGradient", "QGradient", "QIcon", "QImage",
    "QLinearGradient", "QPaintDevice", "QPainter", "QPainterPath", "QPainterPathStroker",
    "QPalette", "QPen", "QPixmap", "QPolygon", "QPolygonF", "QRadialGradient", "QRegion",
    "QTransform", "kestrelDarkPalette", "kestrelLightPalette",
]

__all__ += [
    "QFont", "QFontDatabase", "QFontInfo", "QFontMetrics", "QFontMetricsF",
    "QStaticText", "QTextDocumentLite", "QTextOption",
]

__all__ += ["QClipboard", "QCursor", "QDesktopServices", "QGuiApplication", "QInputMethod", "QKeySequence", "QScreen"]

__all__ += ["QDoubleValidator", "QIntValidator", "QRegularExpression", "QRegularExpressionValidator", "QValidator"]

__all__ += [
    "QSyntaxHighlighter", "QTextBlock", "QTextBlockFormat", "QTextBlockUserData",
    "QTextCharFormat", "QTextCursor", "QTextDocument", "QTextDocumentFragment",
    "QTextDocumentLayout", "QTextFormat", "QTextFragment",
]

__all__ += ["QStandardItem", "QStandardItemModel"]

__all__ += ["QDrag", "QDragEnterEvent", "QDragLeaveEvent", "QDragMoveEvent", "QDropEvent"]

__all__ += ["QPagedPaintDevice", "QPageLayout", "QPageSize", "QPdfWriter"]

__all__ += [
    "QColorConstants", "QGraphicsSvgItem", "QImageIOHandler", "QImageReader", "QImageWriter",
    "QMatrix2x2", "QMatrix2x3", "QMatrix2x4", "QMatrix3x2", "QMatrix3x3", "QMatrix3x4",
    "QMatrix4x2", "QMatrix4x3", "QMatrix4x4", "QMovie", "QPixmapCache", "QQuaternion",
    "QRgba64", "QStyleHints", "QSvgGenerator", "QSvgRenderer", "QSvgWidget", "QVector2D",
    "QVector3D", "QVector4D",
]

__all__ += ["QPrinter", "QPrinterInfo"]

__all__ += ["QRegExpValidator"]

__all__ += [
    "QAbstractTextDocumentLayout", "QTextBlockGroup", "QTextDocumentWriter", "QTextFrame",
    "QTextFrameFormat", "QTextImageFormat", "QTextInlineObject", "QTextLayout", "QTextLength",
    "QTextLine", "QTextList", "QTextListFormat", "QTextObject", "QTextObjectInterface",
    "QTextTable", "QTextTableCell", "QTextTableCellFormat", "QTextTableFormat",
]

__all__ += [
    "QBackingStore", "QExposeEvent", "QFileOpenEvent", "QHelpEvent", "QPaintDeviceWindow",
    "QPlatformSurfaceEvent", "QPointingDeviceUniqueId", "QRasterWindow", "QScrollEvent",
    "QScrollPrepareEvent", "QSurface", "QSurfaceFormat", "QTouchDevice", "QTouchEvent", "QWindow",
]

__all__ += [
    "QColorSpace", "QColorTransform", "QGlyphRun", "QIconDragEvent", "QIconEngine",
    "QNativeGestureEvent", "QOffscreenSurface", "QPaintEngine", "QPaintEngineState",
    "QPicture", "QPictureIO", "QPixelFormat", "QRawFont", "QSessionManager", "QTabletEvent",
    "QTextItem",
]

__all__ += _accessible_exports

__all__ += ["qRgb", "qRgba"]

__all__ += [
    "QOpenGLBuffer", "QOpenGLContext", "QOpenGLContextGroup", "QOpenGLDebugLogger",
    "QOpenGLDebugMessage", "QOpenGLFramebufferObject", "QOpenGLFramebufferObjectFormat",
    "QOpenGLFunctions", "QOpenGLShader", "QOpenGLShaderProgram", "QOpenGLTexture",
    "QOpenGLTextureBlitter", "QOpenGLVersionProfile", "QOpenGLVertexArrayObject", "QOpenGLWindow",
]

from kestrelui._lazy import exports as _exports

# --- p22_qt6 exports ---
__all__ += ["QPointerEvent", "QSinglePointEvent"]


_GROUPS = {
    '.events': ('QPointerEvent', 'QSinglePointEvent'),
    '.brush': ('QBrush', 'QConicalGradient', 'QGradient', 'QLinearGradient', 'QRadialGradient'),
    '.color': ('QColor', 'qRgb', 'qRgba'),
    '.icon': ('QIcon',),
    '.image': ('QBitmap', 'QImage', 'QPixmap'),
    '.paintdevice': ('QPaintDevice', '_SkiaCanvasDevice'),
    '.painter': ('QPainter',),
    '.palette': ('QPalette', 'kestrelDarkPalette', 'kestrelLightPalette'),
    '.path': ('QPainterPath', 'QPainterPathStroker'),
    '.pen': ('QPen',),
    '.polygon': ('QPolygon', 'QPolygonF'),
    '.region': ('QRegion',),
    '.transform': ('QTransform',),
    '.font': ('QFont', 'QFontInfo'),
    '.fontdatabase': ('QFontDatabase',),
    '.fontmetrics': ('QFontMetrics', 'QFontMetricsF'),
    '.statictext': ('QStaticText',),
    '.textdocument_lite': ('QTextDocumentLite',),
    '.textoption': ('QTextOption',),
    '.clipboard': ('QClipboard',),
    '.cursor': ('QCursor',),
    '.desktopservices': ('QDesktopServices',),
    '.guiapplication': ('QGuiApplication',),
    '.inputmethod': ('QInputMethod',),
    '.keysequence': ('QKeySequence',),
    '.screen': ('QScreen',),
    '.validator': (
        'QDoubleValidator', 'QIntValidator', 'QRegularExpression', 'QRegularExpressionValidator',
        'QValidator', 'QRegExpValidator',
    ),
    '.textblock': ('QTextBlock', 'QTextBlockUserData', 'QTextFragment'),
    '.textcursor': ('QTextCursor', 'QTextDocumentFragment'),
    '.textdocument': ('QTextDocument',),
    '.textdocumentlayout': (
        'QTextDocumentLayout', 'QAbstractTextDocumentLayout', 'QTextInlineObject',
        'QTextObjectInterface',
    ),
    '.textformat': (
        'QTextBlockFormat', 'QTextCharFormat', 'QTextFormat', 'QTextFrameFormat', 'QTextImageFormat',
        'QTextLength', 'QTextListFormat', 'QTextTableCellFormat', 'QTextTableFormat',
    ),
    '.syntaxhighlighter': ('QSyntaxHighlighter',),
    '.standarditemmodel': ('QStandardItem', 'QStandardItemModel'),
    '.drag': ('QDrag', 'QDragEnterEvent', 'QDragLeaveEvent', 'QDragMoveEvent', 'QDropEvent'),
    '.pagedpaint': ('QPagedPaintDevice', 'QPageLayout', 'QPageSize', 'QPdfWriter'),
    '.colorconstants': ('QColorConstants', 'QRgba64'),
    '.imageio': ('QImageIOHandler', 'QImageReader', 'QImageWriter'),
    '.matrices': (
        'QMatrix2x2', 'QMatrix2x3', 'QMatrix2x4', 'QMatrix3x2', 'QMatrix3x3', 'QMatrix3x4', 'QMatrix4x2',
        'QMatrix4x3', 'QMatrix4x4',
    ),
    '.movie': ('QMovie',),
    '.pixmapcache': ('QPixmapCache',),
    '.quaternion': ('QQuaternion',),
    '.stylehints': ('QStyleHints',),
    '.vectors': ('QVector2D', 'QVector3D', 'QVector4D'),
    '.printer': ('QPrinter', 'QPrinterInfo'),
    '.textdocumentwriter': ('QTextDocumentWriter',),
    '.textlayout': ('QTextLayout', 'QTextLine'),
    '.textobjects': (
        'QTextBlockGroup', 'QTextFrame', 'QTextList', 'QTextObject', 'QTextTable', 'QTextTableCell',
    ),
    '.surface': ('QSurface', 'QSurfaceFormat'),
    '.touch': ('QPointingDeviceUniqueId', 'QTouchDevice', 'QTouchEvent'),
    '.window': ('QBackingStore', 'QPaintDeviceWindow', 'QRasterWindow', 'QWindow'),
    '.windowevents': (
        'QExposeEvent', 'QFileOpenEvent', 'QHelpEvent', 'QPlatformSurfaceEvent', 'QScrollEvent',
        'QScrollPrepareEvent',
    ),
    '.colorspace': ('QColorSpace', 'QColorTransform'),
    '.iconengine': ('QIconEngine',),
    '.miscevents': ('QIconDragEvent', 'QNativeGestureEvent', 'QTabletEvent'),
    '.paintengine': ('QPaintEngine', 'QPaintEngineState', 'QTextItem'),
    '.picture': ('QPicture', 'QPictureIO'),
    '.pixelformat': ('QPixelFormat',),
    '.platformcompat': ('QOffscreenSurface', 'QSessionManager'),
    '.rawfont': ('QGlyphRun', 'QRawFont'),
    '.opengl': ('QOpenGLContext', 'QOpenGLContextGroup', 'QOpenGLFunctions', 'QOpenGLVersionProfile'),
    '._glresources': ('QOpenGLBuffer', 'QOpenGLVertexArrayObject'),
    '._glframebuffer': ('QOpenGLFramebufferObject', 'QOpenGLFramebufferObjectFormat'),
    '._glshader': ('QOpenGLShader', 'QOpenGLShaderProgram'),
    '._gltexture': ('QOpenGLTexture', 'QOpenGLTextureBlitter'),
    '._gldebug': ('QOpenGLDebugLogger', 'QOpenGLDebugMessage'),
    '._glpaint': ('QOpenGLWindow',),
    'kestrelui.widgets.svg': ('QGraphicsSvgItem', 'QSvgWidget'),
    '.svg': ('QSvgGenerator', 'QSvgRenderer'),
}

_SUBMODULES = (
    '_apng', '_geometry', '_gldebug', '_glframebuffer', '_glfunctions', '_glpaint',
    '_glresources', '_glshader', '_gltexture', '_svg_colors', '_textdoc_blocks',
    '_textdoc_flow', '_textdoc_markup',
    'accessible', 'brush', 'clipboard', 'color', 'colorconstants', 'colorspace', 'cursor',
    'desktopservices', 'drag', 'events', 'font', 'fontdatabase', 'fontmetrics',
    'guiapplication', 'icon', 'iconengine', 'image', 'imageio', 'inputmethod', 'keysequence', 'matrices',
    'miscevents', 'movie', 'opengl', 'pagedpaint', 'paintdevice', 'paintengine', 'painter', 'palette',
    'path', 'pen', 'picture', 'pixelformat', 'pixmapcache', 'platformcompat', 'polygon', 'printer',
    'quaternion', 'rawfont', 'region', 'screen', 'standarditemmodel', 'statictext', 'stylehints',
    'surface', 'syntaxhighlighter', 'text', 'textblock', 'textcursor', 'textdocument',
    'textdocument_lite', 'textdocumentlayout', 'textdocumentwriter', 'textformat', 'textlayout',
    'textobjects', 'textoption', 'tokens', 'touch', 'transform', 'validator', 'vectors', 'window',
    'windowevents',
)

__getattr__, __dir__ = _exports(globals(), _GROUPS, _SUBMODULES)
