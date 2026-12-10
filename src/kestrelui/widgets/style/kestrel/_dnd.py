"""Kestrel drop carets and item insertion indicators."""

from kestrelui.core._dispatch import _class_method
from kestrelui.core import QRectF, Qt
from kestrelui.gui import QPen
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_primitive
from ._base import _dark_palette

DROP_CARET = QStyle.PE_CustomBase + 90


@register_primitive(DROP_CARET)
def _drop_caret(style, option, painter, widget):
    painter.fillRect(option.rect, tokenColor("accent", _dark_palette(option.palette)))


@register_primitive(QStyle.PE_IndicatorItemViewItemDrop)
def _drop_indicator(style, option, painter, widget):
    accent = tokenColor("accent", _dark_palette(option.palette))
    rect = option.rect
    if option.dropPosition == widget.OnItem:
        painter.setRenderHint(painter.Antialiasing)
        painter.setPen(QPen(accent, 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(QRectF(rect).adjusted(.5, .5, -.5, -.5), 4, 4)
    elif option.dropPosition in (widget.AboveItem, widget.BelowItem):
        y = rect.top() if option.dropPosition == widget.AboveItem else rect.bottom() + 1
        y = min(max(2, y), _class_method(widget.viewport(), "height")() - 2)
        painter.fillRect(rect.left() + 2, y - 1, max(0, rect.width() - 4), 2, accent)
        x = rect.right() - 3 if option.direction == Qt.RightToLeft else rect.left() + 4
        painter.setRenderHint(painter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(accent)
        painter.drawEllipse(QRectF(x - 2, y - 2, 4, 4))
