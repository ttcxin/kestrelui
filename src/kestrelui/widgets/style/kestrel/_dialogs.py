"""Kestrel message-box vector icon presentation."""

from kestrelui.core import QRect
from kestrelui.gui import QPalette
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_primitive
from ._base import _dark_palette

MESSAGE_ICON = QStyle.PE_CustomBase + 24


@register_primitive(MESSAGE_ICON)
def _message_icon(style, option, painter, widget):
    palette = option.palette
    name, token = widget._appearance
    if name is not None:
        foreground = palette.color(QPalette.Highlight) if token == "accent" else tokenColor(token, _dark_palette(palette))
        background = palette.color(QPalette.HighlightedText)
        style.drawGlyph(name, painter, QRect(0, 0, 32, 32), palette, foreground, background)
