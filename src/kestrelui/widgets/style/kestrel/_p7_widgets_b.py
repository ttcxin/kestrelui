"""Kestrel painting for document windows, column browsers and date controls."""

from kestrelui.core import QRectF, Qt
from kestrelui.gui import QBrush, QFont, QFontMetrics, QPainterPath, QPalette, QPen
from kestrelui.gui.tokens import tokenColor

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
_MDI_RADIUS = 8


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


def mdi_inner_path(rect):
    """Return the rounded opening inside the document window's outline."""
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect).adjusted(1, 1, -1, -1), _MDI_RADIUS - 1, _MDI_RADIUS - 1)
    return path


@register_primitive(MDI_AREA)
def _mdi_area(style, option, painter, widget):
    painter.fillRect(option.rect, option.background)


@register_primitive(MDI_FRAME)
def _mdi_frame(style, option, painter, widget):
    palette = option.palette
    dark = _dark_palette(palette)
    painter.setRenderHint(painter.Antialiasing)
    radius = 0 if option.maximized else _MDI_RADIUS - .5
    divider = tokenColor("divider", dark)
    outline = palette.color(QPalette.Dark) if option.active and not option.maximized else divider
    painter.setPen(QPen(outline, 1))
    painter.setBrush(palette.brush(QPalette.Window))
    painter.drawRoundedRect(QRectF(option.rect).adjusted(.5, .5, -.5, -.5), radius, radius)
    if option.title_rect.isEmpty():
        return
    separator_y = option.title_rect.bottom()
    if not option.maximized and separator_y < option.rect.bottom():
        painter.fillRect(option.rect.x() + 1, separator_y, option.rect.width() - 2, 1, divider)
    font = type(widget).font(widget)
    if option.active:
        font.setWeight(QFont.DemiBold)
    painter.setFont(font)
    painter.setPen(palette.color(QPalette.WindowText if option.active else QPalette.PlaceholderText))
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
    painter.drawRoundedRect(QRectF(option.rect).adjusted(.5, .5, -.5, -.5), _MDI_RADIUS - .5, _MDI_RADIUS - .5)


CALENDAR_PANEL = QStyle.PE_CustomBase + 126
CALENDAR_CELL = QStyle.PE_CustomBase + 127
DATE_POPUP_BUTTON = QStyle.PE_CustomBase + 128
DATE_POPUP_PANEL = QStyle.PE_CustomBase + 129


@register_primitive(CALENDAR_PANEL)
def _calendar_panel(style, option, painter, widget):
    dark = _dark_palette(option.palette)
    parent_rule = widget._qss_rule()
    view = widget._calendar_view
    grid = view._qss_rule()
    if grid.box:
        from ..._qss.render import draw_box

        draw_box(painter, view, grid, widget._grid_rect())
    elif not parent_rule.box:
        painter.fillRect(option.rect, option.palette.brush(QPalette.Base))
    if not option.navigation.isEmpty() and not widget._navigation_bar._qss_rule().box:
        painter.fillRect(option.navigation, option.palette.brush(QPalette.Window))
        painter.fillRect(0, option.navigation.bottom(), option.rect.width(), 1, tokenColor("divider", dark))


@register_primitive(CALENDAR_CELL)
def _calendar_cell(style, option, painter, widget):
    view = widget._calendar_view
    palette = type(view).palette(view) if view._qss_context is not None and view._qss_rule().palette else option.palette
    dark = _dark_palette(palette)
    rect = option.rect
    fmt = option.text_format
    font = option.cell_font
    ink = palette.color(QPalette.Text)
    if option.header:
        ink = tokenColor("text-secondary", dark)
        painter.fillRect(rect, palette.brush(QPalette.Window))
        font.setWeight(63)
    elif option.disabled:
        ink = palette.color(QPalette.Disabled, QPalette.Text)
    elif option.other_month:
        secondary = tokenColor("text-secondary", dark)
        secondary.setAlphaF(.45)
        ink = secondary
    if fmt.hasProperty(fmt.BackgroundBrush):
        painter.fillRect(rect, fmt.background())
    if fmt.hasProperty(fmt.ForegroundBrush) and not option.disabled:
        ink = fmt.foreground().color()
    painter.setRenderHint(painter.Antialiasing)
    pill = QRectF(rect).adjusted(2, 2, -2, -2)
    if option.selected:
        painter.setPen(Qt.NoPen)
        painter.setBrush(palette.brush(QPalette.Highlight))
        painter.drawRoundedRect(pill, 6, 6)
        ink = palette.color(QPalette.HighlightedText)
    elif option.today:
        painter.setPen(QPen(palette.color(QPalette.Highlight), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(pill.adjusted(.5, .5, -.5, -.5), 6, 6)
    if option.grid:
        divider = tokenColor("divider", dark)
        painter.fillRect(rect.left(), rect.bottom(), rect.width(), 1, divider)
        painter.fillRect(rect.right(), rect.top(), 1, rect.height(), divider)
    painter.setFont(fmt._font(font))
    painter.setPen(ink)
    painter.drawText(rect, Qt.AlignCenter, option.text)


@register_primitive(DATE_POPUP_BUTTON)
def _date_popup_button(style, option, painter, widget):
    palette = option.palette
    dark = _dark_palette(palette)
    painter.setRenderHint(painter.Antialiasing)
    for token, phase in (("hover", "hover"), ("pressed", "press")):
        amount = progress(style, widget, phase)
        if amount:
            fill = tokenColor(token, dark)
            fill.setAlphaF(amount)
            painter.setPen(Qt.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(option.rect.adjusted(1, 2, -2, -2), 4, 4)
    ink = tokenColor("text-secondary", dark) if type(widget).isEnabled(widget) else palette.color(QPalette.Disabled, QPalette.Text)
    center = option.rect.center()
    style.drawGlyph("chevron-down", painter, QRectF(center.x() - 5, center.y() - 5, 10, 10), palette, ink)


@register_primitive(DATE_POPUP_PANEL)
def _date_popup_panel(style, option, painter, widget):
    painter.fillRect(option.rect, option.palette.brush(QPalette.Mid))
