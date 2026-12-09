"""Kite's Graphics View selection overlays."""

from kiteui.core import QRectF, Qt
from kiteui.gui import QPalette, QPen

from ..base import QStyle
from . import register_control


def draw_selection(painter, option, bounds):
    """Draw a one-pixel accent outline two viewport pixels outside a shape."""
    if bounds.isEmpty():
        return
    painter.save()
    matrix = painter.worldTransform()
    scale_x = (matrix.m11() ** 2 + matrix.m12() ** 2) ** .5 or 1.
    scale_y = (matrix.m21() ** 2 + matrix.m22() ** 2) ** .5 or 1.
    dx, dy = 2 / scale_x, 2 / scale_y
    pen = QPen(option.palette.color(QPalette.Highlight))
    pen.setWidthF(painter._dpr)
    pen.setCosmetic(True)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawRect(bounds.adjusted(-dx, -dy, dx, dy))
    painter.restore()


@register_control(QStyle.CE_RubberBand)
def draw_rubber_band(style, option, painter, widget=None):
    """Paint the selection marquee with a translucent accent fill."""
    color = option.palette.color(QPalette.Highlight)
    fill = option.palette.color(QPalette.Highlight)
    fill.setAlphaF(.12)
    rect = QRectF(option.rect).adjusted(.5, .5, -.5, -.5)
    painter.save()
    painter.setPen(QPen(color))
    painter.setBrush(fill)
    painter.drawRect(rect)
    painter.restore()
