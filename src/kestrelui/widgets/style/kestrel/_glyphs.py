"""Parse and cache the built-in Kestrel icon paths."""

from functools import lru_cache
from math import ceil
import re

from kestrelui.core import QRectF, QSize, Qt
from kestrelui.gui import QColor, QIcon, QIconEngine, QPainter, QPainterPath, QPalette, QPen, QPixmap
from kestrelui.gui.glyphs import GLYPHS, GRID, LARGE_STROKE_FACTOR, STROKE_WIDTH
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from ._base import _dark_palette

_PATH_TOKENS = re.compile(r"[MLCZ]|-?(?:\d+(?:\.\d*)?|\.\d+)")


def _make_path(geometry, scale):
    path = QPainterPath()
    if geometry.startswith("circle "):
        x, y, radius = (float(value) * scale for value in geometry.split()[1:])
        path.addEllipse(QRectF(x - radius, y - radius, radius * 2, radius * 2))
        return path
    tokens = iter(_PATH_TOKENS.findall(geometry))
    commands = {"M": (path.moveTo, 2), "L": (path.lineTo, 2),
                "C": (path.cubicTo, 6), "Z": (path.closeSubpath, 0)}
    for token in tokens:
        draw, arity = commands[token]
        draw(*(float(next(tokens)) * scale for _ in range(arity)))
    return path


@lru_cache(maxsize=512)
def _paths(name, size):
    scale = size / GRID
    return tuple((kind, _make_path(path, scale), role) for kind, path, role in GLYPHS[name])


def draw_glyph(name, painter, rect, palette, foreground=None, background=None):
    """Draw a built-in glyph using cached paths and the current theme."""
    size = min(rect.width(), rect.height())
    if size <= 0:
        return
    dark = _dark_palette(palette)
    colors = {
        "FG": QColor(foreground) if foreground is not None else palette.color(QPalette.Text),
        "BG": QColor(background) if background is not None else palette.color(QPalette.Base),
        "SECONDARY": tokenColor("text-secondary", dark),
        "ACCENT": palette.color(QPalette.Highlight),
        "ON": palette.color(QPalette.HighlightedText),
        "WARNING": tokenColor("warning", dark),
        "DANGER": tokenColor("danger", dark),
    }
    width = STROKE_WIDTH * size / GRID * (LARGE_STROKE_FACTOR if size > GRID else 1)
    painter.save()
    try:
        painter.translate(rect.x() + (rect.width() - size) / 2, rect.y() + (rect.height() - size) / 2)
        painter.setRenderHint(QPainter.Antialiasing)
        for kind, path, role in _paths(name, size):
            name, _, opacity = role.partition("@")
            color = QColor(colors[name])
            if opacity:
                color.setAlphaF(color.alphaF() * int(opacity) / 100)
            if kind == "fill":
                painter.setPen(Qt.NoPen)
            else:
                painter.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(Qt.NoBrush if kind == "stroke" else color)
            painter.drawPath(path)
    finally:
        painter.restore()


_STANDARD_NAMES = {
    QStyle.SP_MessageBoxInformation: "info",
    QStyle.SP_MessageBoxWarning: "warning",
    QStyle.SP_MessageBoxCritical: "critical",
    QStyle.SP_MessageBoxQuestion: "question",
    QStyle.SP_ArrowUp: "arrow-up",
    QStyle.SP_ArrowDown: "arrow-down",
    QStyle.SP_ArrowLeft: "arrow-left",
    QStyle.SP_ArrowRight: "arrow-right",
    QStyle.SP_TitleBarCloseButton: "close",
    QStyle.SP_LineEditClearButton: "clear",
    QStyle.SP_ToolBarHorizontalExtensionButton: "more",
    QStyle.SP_ToolBarVerticalExtensionButton: "more",
}


class _StandardGlyph(QIconEngine):
    def __init__(self, name, size, palette):
        self._name = name
        self._size = size
        self._palette = QPalette(palette)

    def actualSize(self, size, mode, state):
        """Fit the glyph into the requested logical rectangle."""
        side = min(size.width(), size.height(), self._size)
        return QSize(side, side)

    def paint(self, painter, rect, mode, state):
        """Render the glyph at the paint device's scale."""
        palette = QPalette(self._palette)
        if mode == QIcon.Disabled:
            palette.setCurrentColorGroup(QPalette.Disabled)
        draw_glyph(self._name, painter, rect, palette)

    def _render(self, size, mode, state, scale):
        return super()._render(self.actualSize(size, mode, state), mode, state, scale)


def _standard_glyph(style, pixmap, option, widget):
    name = _STANDARD_NAMES.get(pixmap)
    if name is None:
        return None
    metric = style.PM_MessageBoxIconSize if name in ("info", "warning", "critical", "question") else style.PM_SmallIconSize
    size = style.proxy().pixelMetric(metric, option, widget)
    palette = (option.palette if option is not None else type(widget).palette(widget)
               if widget is not None else style.standardPalette())
    return name, size, palette


def standard_icon(style, icon, option, widget):
    """Keep a standard glyph vector-backed until the icon is drawn."""
    glyph = _standard_glyph(style, icon, option, widget)
    return QIcon(_StandardGlyph(*glyph)) if glyph is not None else None


def standard_pixmap(style, pixmap, option, widget):
    """Render the requested standard glyph at the widget's device scale."""
    glyph = _standard_glyph(style, pixmap, option, widget)
    if glyph is None:
        return None
    name, size, palette = glyph
    dpr = type(widget).devicePixelRatio(widget) if widget is not None else 1.0
    image = QPixmap(ceil(size * dpr), ceil(size * dpr))
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        draw_glyph(name, painter, QRectF(0, 0, size, size), palette)
    return image
