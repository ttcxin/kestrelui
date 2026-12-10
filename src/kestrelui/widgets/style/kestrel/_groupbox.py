"""Kestrel layout and drawing for a titled group frame."""

from kestrelui.core import QRect, QRectF, Qt
from kestrelui.gui import QPainter, QPalette, QPen

from ..base import QStyle
from ..option import QStyleOptionButton, QStyleOptionFrame, QStyleOptionGroupBox
from . import register_complex_control, register_focus_path, register_sub_control
from ._base import elided_mnemonic, focus_ring_path, mnemonic_flags
from ._ranges import _token


@register_sub_control(QStyle.CC_GroupBox)
def _group_box_part(style, option, sub, widget):
    title = getattr(option, "titleRect", option.rect)
    checkable = bool(option.subControls & QStyle.SC_GroupBoxCheckBox)
    rtl = option.direction == Qt.RightToLeft
    if sub == QStyle.SC_GroupBoxFrame:
        return option.rect.adjusted(0, getattr(option, "frameTop", 0), 0, 0)
    if sub == QStyle.SC_GroupBoxContents:
        return QRect(getattr(option, "contentRect", option.rect))
    if sub == QStyle.SC_GroupBoxCheckBox and checkable:
        return QRect(title.right() - 15 if rtl else title.x(), title.y() + (title.height() - 16) // 2, 16, 16)
    if sub == QStyle.SC_GroupBoxLabel:
        gap = 24 if checkable else 0
        return title.adjusted(0 if rtl else gap, 0, -gap if rtl else 0, 0)
    return QRect()


@register_focus_path(QStyle.CC_GroupBox)
def _group_focus(style, option, widget):
    group = QStyleOptionGroupBox()
    type(widget).initStyleOption(widget, group)
    indicator = style.proxy().subControlRect(QStyle.CC_GroupBox, group, QStyle.SC_GroupBoxCheckBox, widget)
    return focus_ring_path(indicator, 4)


@register_complex_control(QStyle.CC_GroupBox)
def _group_box(style, option, painter, widget):
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    if option.subControls & QStyle.SC_GroupBoxFrame:
        rect = _group_box_part(style, option, QStyle.SC_GroupBoxFrame, widget)
        divider = _token(option, "divider")
        if option.features & QStyleOptionFrame.Flat:
            painter.fillRect(QRect(rect.x(), rect.y(), rect.width(), 1), divider)
        elif not rect.isEmpty():
            painter.setPen(QPen(divider, 1))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
    if option.subControls & QStyle.SC_GroupBoxLabel:
        label = _group_box_part(style, option, QStyle.SC_GroupBoxLabel, widget)
        painter.setPen(option.palette.color(QPalette.WindowText))
        alignment = Qt.AlignRight if option.direction == Qt.RightToLeft else Qt.AlignLeft
        flags = mnemonic_flags(style, option, widget, option.text)
        text = elided_mnemonic(option.text, painter.font(), painter.fontMetrics(), Qt.ElideRight,
                               max(0, label.width()), flags)
        painter.drawText(label, alignment | Qt.AlignVCenter | flags, text)
    if option.subControls & QStyle.SC_GroupBoxCheckBox:
        indicator = QStyleOptionButton(option)
        indicator.rect = _group_box_part(style, option, QStyle.SC_GroupBoxCheckBox, widget)
        style.proxy().drawPrimitive(QStyle.PE_IndicatorCheckBox, indicator, painter, widget)
    painter.restore()
