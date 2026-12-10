"""Kestrel chrome for tool bars, status bars, and dock titles."""

from kestrelui.core import QRect, Qt
from kestrelui.gui import QFont, QFontMetrics, QPalette
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_control, register_primitive
from ._base import _dark_palette
from ._buttons import _blend, _motion
from ._menus import rounded

STATUS_PANEL = QStyle.PE_CustomBase + 21
DOCK_TITLE = QStyle.PE_CustomBase + 22
CHROME_BUTTON = QStyle.PE_CustomBase + 23
DOCK_DIVIDER = QStyle.PE_CustomBase + 25


@register_primitive(DOCK_DIVIDER)
def _dock_divider(style, option, painter, widget):
    rect = option.rect
    if option.orientation == Qt.Horizontal:
        line = QRect(rect.center().x(), rect.y(), 1, rect.height())
    else:
        line = QRect(rect.x(), rect.center().y(), rect.width(), 1)
    painter.fillRect(line, tokenColor("divider", _dark_palette(option.palette)))


@register_control(QStyle.CE_ToolBar)
def _toolbar(style, option, painter, widget):
    painter.fillRect(option.rect, option.palette.brush(QPalette.Window))
    color = tokenColor("divider", _dark_palette(option.palette))
    for rect in widget._separators:
        if widget.orientation() == Qt.Horizontal:
            line = QRect(rect.center().x(), rect.center().y() - 9, 1, 20)
        else:
            line = QRect(rect.center().x() - 9, rect.center().y(), 20, 1)
        painter.fillRect(line, color)


@register_primitive(STATUS_PANEL)
def _status(style, option, painter, widget):
    palette, rect = option.palette, option.rect
    rule = widget._qss_rule() if widget._qss_context is not None else None
    if rule is None or not rule.box:
        painter.fillRect(rect, palette.brush(QPalette.Window))
        painter.fillRect(0, 0, rect.width(), 1, tokenColor("divider", _dark_palette(palette)))
    if type(widget).currentMessage(widget):
        font = QFont(type(widget).font(widget))
        if rule is None or not rule.font:
            font.setPixelSize(12)
        painter.setFont(font)
        role = QPalette.WindowText if rule is not None and rule.get("color") is not None else QPalette.PlaceholderText
        painter.setPen(palette.color(role))
        text_rect = widget._message_rect
        alignment = QStyle.visualAlignment(option.direction, Qt.AlignLeft | Qt.AlignVCenter)
        if rule is not None:
            alignment = rule.get("text-align", alignment)
        painter.drawText(text_rect, int(alignment) | int(Qt.TextSingleLine),
                         QFontMetrics(font).elidedText(widget.currentMessage(), Qt.ElideRight, text_rect.width()))


@register_primitive(DOCK_TITLE)
def _dock_title(style, option, painter, widget):
    palette = option.palette
    painter.fillRect(option.rect, palette.brush(QPalette.Window))
    painter.fillRect(0, 27, option.rect.width(), 1, tokenColor("divider", _dark_palette(palette)))
    rect = QRect(8, 0, max(0, type(widget).width(widget) - (40 if type(widget._close_button).isVisible(widget._close_button) else 16)), 28)
    rect = QStyle.visualRect(option.direction, option.rect, rect)
    font = type(widget).font(widget)
    font.setWeight(QFont.DemiBold)
    _draw_chrome_title(painter, rect, option.direction, type(widget).windowTitle(widget), font,
                       palette.color(QPalette.WindowText))


def _draw_chrome_title(painter, rect, direction, title, font, ink):
    if rect.isEmpty() or not title:
        return
    painter.setFont(font)
    painter.setPen(ink)
    alignment = QStyle.visualAlignment(direction, Qt.AlignVCenter | Qt.AlignLeft)
    painter.drawText(rect, int(alignment) | int(Qt.TextSingleLine),
                     QFontMetrics(font).elidedText(title, Qt.ElideRight, rect.width()))


@register_primitive(CHROME_BUTTON)
def _chrome_button(style, option, painter, widget):
    palette = option.palette
    dark = _dark_palette(palette)
    painter.setRenderHint(painter.Antialiasing)
    if type(widget).isDown(widget):
        option.state |= QStyle.State_Sunken
    hover, press = _motion(style, option, widget)
    if hover or press:
        fill = tokenColor("hover", dark)
        fill.setAlphaF(hover)
        rounded(painter, option.rect, 6, _blend(fill, tokenColor("pressed", dark), press))
    rect = QRect((type(widget).width(widget) - 16) // 2, (type(widget).height(widget) - 16) // 2, 16, 16)
    style.drawGlyph(widget._glyph, painter, rect, palette, palette.color(QPalette.PlaceholderText))


@register_control(QStyle.CE_SizeGrip)
def _grip(style, option, painter, widget):
    rect = QRect(option.rect.right() - 17, option.rect.bottom() - 17, 16, 16)
    rect = QStyle.visualRect(option.direction, option.rect, rect)
    if option.direction == Qt.RightToLeft:
        painter.translate(rect.x() * 2 + rect.width(), 0)
        painter.scale(-1, 1)
    style.drawGlyph("grip", painter, rect, option.palette, option.palette.color(QPalette.PlaceholderText))
