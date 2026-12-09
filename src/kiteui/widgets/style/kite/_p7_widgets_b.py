"""Kite painting for document windows, column browsers and date controls."""

from kiteui.core import QRectF, Qt
from kiteui.gui import QBrush, QFontMetrics, QPalette, QPen
from kiteui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_primitive
from ._base import _dark_palette
from ._motion import progress

COLUMN_BRANCH = QStyle.PE_CustomBase + 120
COLUMN_DIVIDER = QStyle.PE_CustomBase + 121
MDI_AREA = QStyle.PE_CustomBase + 122
MDI_FRAME = QStyle.PE_CustomBase + 123
MDI_BUTTON = QStyle.PE_CustomBase + 124
MDI_OUTLINE = QStyle.PE_CustomBase + 125


@register_primitive(COLUMN_BRANCH)
def _column_branch(style, option, painter, widget):
    name = "chevron-left" if option.direction == Qt.RightToLeft else "chevron-right"
    style.drawGlyph(name, painter, option.rect, option.palette,
                    tokenColor("text-secondary", _dark_palette(option.palette)))


@register_primitive(COLUMN_DIVIDER)
def _column_divider(style, option, painter, widget):
    painter.fillRect(option.rect, tokenColor("divider", _dark_palette(option.palette)))


def mdi_background(palette):
    """Tint the Window palette role for the internal workspace."""
    color = palette.color(QPalette.Window)
    return QBrush(color.lighter(104) if _dark_palette(palette) else color.darker(104))


@register_primitive(MDI_AREA)
def _mdi_area(style, option, painter, widget):
    painter.fillRect(option.rect, option.background)


@register_primitive(MDI_FRAME)
def _mdi_frame(style, option, painter, widget):
    palette = option.palette
    dark = _dark_palette(palette)
    painter.setRenderHint(painter.Antialiasing)
    radius = 0 if option.maximized else 8
    painter.setPen(QPen(tokenColor("divider", dark), 1))
    painter.setBrush(palette.brush(QPalette.Window))
    painter.drawRoundedRect(QRectF(option.rect).adjusted(.5, .5, -.5, -.5), radius, radius)
    if option.title_rect.isEmpty():
        return
    font = widget.font()
    if option.active:
        font.setWeight(63)
    painter.setFont(font)
    painter.setPen(palette.color(QPalette.WindowText) if option.active else tokenColor("text-secondary", dark))
    text = QFontMetrics(font).elidedText(option.title, Qt.ElideRight, option.title_rect.width())
    align = Qt.AlignRight if option.direction == Qt.RightToLeft else Qt.AlignLeft
    painter.drawText(option.title_rect, Qt.AlignVCenter | align, text)


@register_primitive(MDI_BUTTON)
def _mdi_button(style, option, painter, widget):
    palette = option.palette
    dark = _dark_palette(palette)
    painter.setRenderHint(painter.Antialiasing)
    for token, state in (("hover", "hover"), ("pressed", "press")):
        amount = progress(style, widget, state)
        if amount:
            fill = tokenColor(token, dark)
            fill.setAlphaF(amount)
            painter.setPen(Qt.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(option.rect.adjusted(1, 1, -1, -1), 6, 6)
    edge = (option.rect.width() - 16) // 2
    rect = option.rect.adjusted(edge, edge, -edge, -edge)
    style.drawGlyph(option.glyph, painter, rect, palette, tokenColor("text-secondary", dark))


@register_primitive(MDI_OUTLINE)
def _mdi_outline(style, option, painter, widget):
    painter.setRenderHint(painter.Antialiasing)
    painter.setPen(QPen(option.palette.color(QPalette.Highlight), 1))
    painter.setBrush(Qt.NoBrush)
    painter.drawRoundedRect(QRectF(option.rect).adjusted(.5, .5, -.5, -.5), 8, 8)
