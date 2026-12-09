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
