"""Flat Kestrel frame and divider drawing."""

from math import floor

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QRectF, Qt
from kestrelui.gui import QPalette, QPen
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_control, register_primitive
from ._base import FRAME_RADIUS, FRAME_WIDTH, _dark_palette


@register_control(QStyle.CE_ShapedFrame)
def _shaped_frame(style, option, painter, widget):
    _virtual(type(style).proxy(style), "drawPrimitive")(QStyle.PE_Frame, option, painter, widget)


@register_primitive(QStyle.PE_Frame)
def _frame(style, option, painter, widget):
    from ...frame import QFrame

    shape = getattr(option, "frameShape", QFrame.StyledPanel)
    rect = QRectF(option.rect)
    if shape == QFrame.NoFrame or rect.isEmpty():
        return
    if shape in (QFrame.HLine, QFrame.VLine):
        color = tokenColor("divider", _dark_palette(option.palette))
        if shape == QFrame.HLine:
            area = QRectF(rect.x(), floor(rect.y() + (rect.height() - FRAME_WIDTH) / 2),
                          rect.width(), FRAME_WIDTH)
        else:
            area = QRectF(floor(rect.x() + (rect.width() - FRAME_WIDTH) / 2), rect.y(),
                          FRAME_WIDTH, rect.height())
        painter.fillRect(area, color)
        return
    thickness = 2 if shape == QFrame.WinPanel else FRAME_WIDTH
    inset = thickness / 2
    outline = rect.adjusted(inset, inset, -inset, -inset)
    if outline.isEmpty():
        return
    painter.save()
    try:
        painter.setRenderHint(painter.Antialiasing)
        painter.setPen(QPen(option.palette.color(QPalette.Mid), thickness))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(outline, FRAME_RADIUS, FRAME_RADIUS)
    finally:
        painter.restore()
