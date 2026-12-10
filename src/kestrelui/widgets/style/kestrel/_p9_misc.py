"""Kestrel style hints and toolbox dispatch using public option types."""

from kestrelui.gui import QPainterPath, QRegion

from ..base import QStyle
from ..hintreturn import QStyleHintReturnMask
from ..option import QStyleOptionButton, QStyleOptionToolBox
from . import register_control, register_style_hint


@register_style_hint(QStyle.SH_ToolTip_Mask)
def _tooltip_mask(style, option, widget, output):
    if not isinstance(output, QStyleHintReturnMask) or option is None and widget is None:
        return 0
    rect = type(widget).rect(widget) if option is None else option.rect
    path = QPainterPath()
    path.addRoundedRect(rect, 4, 4)
    output.region = QRegion._from_path(path._path)
    return 1


@register_style_hint(QStyle.SH_WindowFrame_Mask)
@register_style_hint(QStyle.SH_RubberBand_Mask)
def _rect_mask(style, option, widget, output):
    if not isinstance(output, QStyleHintReturnMask) or option is None and widget is None:
        return 0
    output.region = QRegion(type(widget).rect(widget) if option is None else option.rect)
    return 1


@register_control(QStyle.CE_ToolBoxTab)
def _toolbox_tab(style, option, painter, widget):
    if isinstance(option, QStyleOptionToolBox) and widget is not None:
        from ._widgets_a import TOOLBOX_HEADER

        button = QStyleOptionButton(option)
        button.features = QStyleOptionButton.Flat
        button.iconSize = widget.iconSize()
        style.drawControl(TOOLBOX_HEADER, button, painter, widget)
