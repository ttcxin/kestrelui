"""Kestrel tooltip surface and typography."""

from kestrelui.core import Qt
from kestrelui.gui import QPalette

from ..base import QStyle
from . import register_primitive

TOOLTIP_PADDING_X = 8
TOOLTIP_PADDING_Y = 6
TOOLTIP_WIDTH = 360
TOOLTIP_FONT_SIZE = 12


@register_primitive(QStyle.PE_PanelTipLabel)
def _tooltip(style, option, painter, widget):
    painter.setRenderHint(painter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(option.palette.brush(QPalette.ToolTipBase))
    painter.drawRoundedRect(option.rect, 4, 4)
    layout = getattr(widget, "_text_layout", None)
    if layout is not None:
        layout.draw(painter._canvas, TOOLTIP_PADDING_X, TOOLTIP_PADDING_Y,
                    option.palette.color(QPalette.ToolTipText).rgba())
