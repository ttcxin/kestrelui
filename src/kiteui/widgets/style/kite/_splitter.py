"""Kite splitter divider and resize preview."""

from kiteui.core import QRect

from ..base import QStyle
from . import register_control, register_pixel_metric
from ._base import _constant
from ._ranges import _accent, _focus, _opacity


register_pixel_metric(QStyle.PM_SplitterWidth)(_constant(6))


@register_control(QStyle.CE_Splitter)
def _divider(style, option, painter, widget):
    progress = 1.0 if getattr(option, "preview", False) else style.hoverProgress(widget)
    rect = option.rect
    _focus(style, option, painter, widget, rect)
    if not progress:
        return
    if option.state & QStyle.State_Horizontal:
        width = min(2, rect.width())
        area = QRect(rect.x() + (rect.width() - width) // 2, rect.y(), width, rect.height())
    else:
        height = min(2, rect.height())
        area = QRect(rect.x(), rect.y() + (rect.height() - height) // 2, rect.width(), height)
    painter.fillRect(area, _opacity(_accent(option), 0.5 * progress))
