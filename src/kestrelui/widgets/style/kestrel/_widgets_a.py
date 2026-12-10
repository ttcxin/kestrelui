"""Kestrel rendering for accordion headers, command links, and utility displays."""

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QRect, QRectF, Qt
from kestrelui.gui import QFont, QPalette, QPen

from ..base import QStyle
from . import register_control, register_primitive
from ._base import elided_mnemonic, mnemonic_flags
from ._ranges import _token

TOOLBOX_HEADER = QStyle.CE_CustomBase + 31
COMMAND_LINK = QStyle.CE_CustomBase + 32
LCD_DISPLAY = QStyle.PE_CustomBase + 31
RUBBER_BAND = QStyle.PE_CustomBase + 32
TOOLBOX_INSET = 12
TOOLBOX_ICON_GAP = 8

_SEGMENTS = (
    (0.16, 0.04, 0.68, 0.09), (0.80, 0.14, 0.13, 0.32),
    (0.80, 0.54, 0.13, 0.32), (0.16, 0.87, 0.68, 0.09),
    (0.07, 0.54, 0.13, 0.32), (0.07, 0.14, 0.13, 0.32),
    (0.16, 0.455, 0.68, 0.09),
)
_DIGITS = dict(zip("0123456789abcdefhilorusty-",
                   ("012345", "12", "01346", "01236", "1256", "02356", "023456", "012",
                    "0123456", "012356", "012456", "23456", "0345", "12346", "03456", "0456",
                    "2456", "12", "345", "2346", "46", "234", "02356", "3456", "12356", "6")))


def _one_segments():
    # Keep b and c on the same right-hand rail as the other digits. With no
    # middle bar, only a narrow break is needed to distinguish the two.
    x, top, width, _ = _SEGMENTS[1]
    _, lower_top, _, height = _SEGMENTS[2]
    return (x, top, width, .49 - top), (x, .51, width, lower_top + height - .51)


_ONE_SEGMENTS = _one_segments()


def _button_surface(style, option, painter, widget):
    background = type(option)(option)
    background.text = ""
    background.icon = type(option.icon)()
    _virtual(style, "drawControl")(QStyle.CE_PushButton, background, painter, widget)


@register_control(TOOLBOX_HEADER)
def _toolbox(style, option, painter, widget):
    part = widget._tab_rule() if widget._qss_context is not None else None
    if part is not None and part.box:
        from ._qss_parts import paint

        paint(painter, type(widget).parentWidget(widget), part, option.rect)
    else:
        _button_surface(style, option, painter, widget)
    rect = option.rect
    if widget.divided and not (part is not None and part.box):
        painter.fillRect(rect.x(), rect.y(), rect.width(), 1, _token(option, "divider"))
    rtl = option.direction == Qt.RightToLeft
    icon = QStyle.visualRect(option.direction, rect, QRect(rect.right() - 23, rect.y() + 15, 10, 10))
    center = QRectF(icon).center()
    painter.save()
    painter.translate(center)
    painter.rotate(-widget.angle if rtl else widget.angle)
    painter.translate(-center.x(), -center.y())
    style.drawGlyph("chevron-left" if rtl else "chevron-right", painter, icon, option.palette,
                    option.palette.color(QPalette.ButtonText))
    painter.restore()
    content = part.metrics(widget).rects(rect)["content"] if part is not None and part.box else rect
    text = QStyle.visualRect(option.direction, content, content.adjusted(
        0 if part is not None and part.box else TOOLBOX_INSET, 0, -36, 0))
    if not option.icon.isNull():
        size = option.iconSize
        logical = QRect(text.x(), text.y() + (text.height() - size.height()) // 2, size.width(), size.height())
        icon_rect = QStyle.visualRect(option.direction, text, logical)
        mode = option.icon.Disabled if not type(widget).isEnabled(widget) else option.icon.Normal
        painter.drawPixmap(icon_rect, option.icon.pixmap(size, mode=mode, devicePixelRatio=type(widget).devicePixelRatio(widget)))
        inset = size.width() + TOOLBOX_ICON_GAP
        if rtl:
            text.adjust(0, 0, -inset, 0)
        else:
            text.adjust(inset, 0, 0, 0)
    alignment = QStyle.visualAlignment(option.direction, Qt.AlignLeft | Qt.AlignVCenter)
    flags = mnemonic_flags(style, option, widget, option.text)
    ink = option.palette.color(QPalette.ButtonText)
    if part is not None and part.get("color") is not None:
        from ..._qss.computed import resolve_brush

        ink = resolve_brush(part.get("color"), option.palette).color()
    font = part.apply_font(type(widget).font(widget)) if part is not None and part.font else type(widget).font(widget)
    painter.setFont(font)
    painter.setPen(ink)
    painter.drawText(text, int(alignment | flags | Qt.TextSingleLine),
                     elided_mnemonic(option.text, font, painter.fontMetrics(),
                                     Qt.ElideRight, max(0, text.width()), flags))


@register_control(COMMAND_LINK)
def _command(style, option, painter, widget):
    _button_surface(style, option, painter, widget)
    rect, palette = option.rect, option.palette
    primary = bool(option.features & option.DefaultButton) and type(widget).isEnabled(widget)
    role = QPalette.HighlightedText if primary else QPalette.ButtonText
    secondary = role if primary or not type(widget).isEnabled(widget) else QPalette.PlaceholderText
    arrow_role = role if primary or not type(widget).isEnabled(widget) else QPalette.Highlight
    arrow = QStyle.visualRect(option.direction, rect, QRect(14, (rect.height() - 16) // 2, 16, 16))
    if option.icon.isNull():
        style.drawGlyph("arrow-left" if option.direction == Qt.RightToLeft else "arrow-right",
                        painter, arrow, palette, palette.color(arrow_role))
    else:
        painter.drawPixmap(arrow, option.icon.pixmap(arrow.size(), devicePixelRatio=type(widget).devicePixelRatio(widget)))
    content = QStyle.visualRect(option.direction, rect, rect.adjusted(40, 0, -14, 0))
    alignment = QStyle.visualAlignment(option.direction, Qt.AlignLeft | Qt.AlignVCenter)
    description = type(widget).description(widget)
    line = content.height() if not description else min(content.height() // 2, type(widget).fontMetrics(widget).height() + 2)
    top = content.y() + (content.height() - line * (2 if description else 1)) // 2
    title = QRect(content.x(), top, content.width(), line)
    heading = QFont(type(widget).font(widget))
    heading.setWeight(QFont.DemiBold)
    painter.setFont(heading)
    painter.setPen(palette.color(role))
    flags = mnemonic_flags(style, option, widget, option.text)
    painter.drawText(title, int(alignment | flags | Qt.TextSingleLine),
                     elided_mnemonic(option.text, heading, painter.fontMetrics(), Qt.ElideRight, title.width(), flags))
    if description:
        painter.setFont(type(widget).font(widget))
        painter.setPen(palette.color(secondary))
        painter.drawText(title.translated(0, line), int(alignment | Qt.TextSingleLine),
                         type(widget).fontMetrics(widget).elidedText(description, Qt.ElideRight, title.width()))


@register_primitive(LCD_DISPLAY)
def _lcd(style, option, painter, widget):
    area = QRectF(type(widget).contentsRect(widget)).adjusted(6, 4, -6, -4)
    count = type(widget).digitCount(widget)
    if count <= 0 or area.isEmpty():
        return
    width = min(area.width() / count, area.height() * .64)
    height = width / .64
    x = area.center().x() + width * count / 2
    y = area.center().y() - height / 2
    palette = option.palette
    color = palette.color(type(widget).foregroundRole(widget))
    segment_style = type(widget).segmentStyle(widget)
    painter.setRenderHint(painter.Antialiasing)
    painter.setPen(Qt.NoPen if segment_style == widget.Flat else QPen(color, min(1., width / 14)))
    painter.setBrush(Qt.NoBrush if segment_style == widget.Outline else color)
    dotted = False
    for char in reversed(widget._display_text):
        if char == "." and widget._inline_point:
            dotted = True
            continue
        x -= width
        pattern = {"H": "12456", "O": "012345", "P": "01456", "g": "012356"}.get(
            char, _DIGITS.get(char.lower(), ""))
        marks = list(_ONE_SEGMENTS) if char == "1" else [_SEGMENTS[int(index)] for index in pattern]
        if char == "'":
            marks.extend(((.30, .04, .34, .09), (.57, .11, .13, .16),
                          (.30, .25, .34, .09), (.23, .11, .13, .16)))
        if char == "." or dotted:
            marks.append((.45 if char == "." else .91, .87, .12, .09))
        if char == ":":
            marks.extend(((.44, .30, .12, .09), (.44, .61, .12, .09)))
        for left, top, span, thickness in marks:
            rect = QRectF(x + left * width, y + top * height, span * width, thickness * height)
            radius = min(rect.width(), rect.height()) / 2
            painter.drawRoundedRect(rect, radius, radius)
        dotted = False
    if dotted:
        painter.drawEllipse(QRectF(x, y + .87 * height, .12 * width, .09 * height))


@register_primitive(RUBBER_BAND)
def _rubber_band(style, option, painter, widget):
    color = option.palette.color(QPalette.Highlight)
    fill = type(color)(color)
    fill.setAlphaF(color.alphaF() * .12)
    rect = QRectF(option.rect)
    if type(widget).shape(widget) == widget.Line or min(rect.width(), rect.height()) <= 1:
        if rect.width() >= rect.height():
            rect = QRectF(rect.x(), rect.center().y() - .5, rect.width(), 1)
        else:
            rect = QRectF(rect.center().x() - .5, rect.y(), 1, rect.height())
        painter.fillRect(rect, color)
        return
    painter.setRenderHint(painter.Antialiasing)
    painter.setPen(QPen(color, 1))
    painter.setBrush(fill)
    painter.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), 2, 2)
