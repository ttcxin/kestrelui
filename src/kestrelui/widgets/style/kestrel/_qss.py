"""Reuse Kestrel control content inside stylesheet geometry."""

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QRect, QSize, Qt
from kestrelui.gui import QPalette
from kestrelui.widgets._qss.computed import resolve_brush
from kestrelui.widgets._qss.render import draw_box, draw_image as _draw_image

from ..base import QStyle
from . import _buttons
from ._base import elided_mnemonic, mnemonic_flags
from ._qss_parts import glyph, paint, place, rule as part_rule
from ._groupbox import _group_box, _group_box_part


def button_size(base, kind, option, original, widget, rule):
    """Measure the Kestrel button and apply stylesheet insets and size limits."""
    if rule.get("icon-size") is not None:
        value = rule.metrics(widget).length("icon-size")
        option.iconSize = QSize(value, value)
    natural = _virtual(base, "sizeFromContents")(kind, option, original, widget)
    return rule.metrics(widget).size(natural, add=rule.box)


def button(base, option, painter, widget, rule, *, tool=False):
    """Draw styled button chrome and reuse Kestrel text, icon and menu glyphs."""
    box = rule.metrics(widget)
    palette = option.palette
    color = palette.color(QPalette.ButtonText)
    tint = False
    if rule.box:
        draw_box(painter, widget, rule, option.rect)
        content = box.rects(option.rect)["content"]
    else:
        padding = 6 if tool else base.pixelMetric(QStyle.PM_ButtonMargin, option, widget)
        content = option.rect.adjusted(padding, 0, -padding, 0)
        if tool:
            _, color, tint = _buttons._tool_chrome(base, option, painter, widget)
        else:
            fill, border, native_ink = _buttons._push_chrome(base, option, widget)
            if rule.get("color") is None:
                color = native_ink
            if fill is not None:
                painter.setRenderHint(painter.Antialiasing)
                _buttons._shape(painter, option.rect, 6, fill, border)
    if rule.get("icon-size") is not None:
        option.iconSize = QSize(box.length("icon-size"), box.length("icon-size"))
    if tool:
        text, icon, arrow, stacked = _buttons._tool_content(option)
        arrow_part = part_rule(widget, "arrow")
        if arrow and arrow_part.values:
            from ._qss_parts import dimensions

            icon = dimensions(widget, arrow_part, icon, intrinsic=True)
            option._qss_arrow = arrow_part
    else:
        text, icon, arrow, stacked = option.text, _buttons._icon_size(option), None, False
    if option.features & option.features.HasMenu:
        default = QRect(content.right() - (11 if tool else 9), content.y(), 10, content.height())
        slot = type(base).visualRect(option.direction, content, default)
        indicator = part_rule(widget, "menu-indicator")
        parent, frame = rule, option.rect
        if tool:
            menu = part_rule(widget, "menu-button")
            if option.features & option.features.MenuButtonPopup:
                frame = tool_menu_rect(option, widget)
                paint(painter, widget, menu, frame)
                slot = QStyle.alignedRect(option.direction, Qt.AlignCenter, QSize(10, 10), frame)
                indicator = part_rule(widget, "menu-arrow") if part_rule(widget, "menu-arrow").values else indicator
                parent = menu
        target = place(widget, parent, indicator, frame, slot, Qt.AlignRight | Qt.AlignVCenter,
                       origin="padding", intrinsic=True)
        glyph(base, painter, widget, indicator, target, "chevron-down", palette, color)
        if tool and option.features & option.features.MenuButtonPopup:
            slot = frame
        else:
            slot = target
        if slot.intersects(content):
            if slot.center().x() < content.center().x():
                content.setLeft(slot.right() + 4)
            else:
                content.setRight(slot.left() - 4)
    painter.save()
    painter.setClipRect(content, Qt.IntersectClip)
    _draw_image(painter, rule, content)
    if (align := rule.get("text-align")) is not None and icon.isEmpty():
        _buttons._label(base, option, painter, widget, content, color, text, align=align)
    else:
        _buttons._draw_content(base, option, painter, widget, content, color, text, icon,
                               arrow=arrow, stacked=stacked, tint=tint)
    painter.restore()



def tool_menu_rect(option, widget):
    """Return the split tool button's menu hit area."""
    frame = option.rect
    default = QStyle.alignedRect(option.direction, Qt.AlignRight | Qt.AlignVCenter,
                                 QSize(min(16, frame.width()), frame.height()), frame)
    part = part_rule(widget, "menu-button")
    return place(widget, part_rule(widget), part, frame, default, Qt.AlignRight | Qt.AlignVCenter,
                 origin="padding")

def group_box(base, option, painter, widget, rule, title):
    """Draw the group frame followed by the independently styled title."""
    if rule.box:
        draw_box(painter, widget, rule, option.rect)
    if not (rule.box or title.values):
        return False
    allowed = option.subControls
    option.subControls &= ~QStyle.SC_GroupBoxLabel
    if rule.box:
        option.subControls &= ~QStyle.SC_GroupBoxFrame
    _group_box(base, option, painter, widget)
    option.subControls = allowed
    if allowed & QStyle.SC_GroupBoxLabel:
        rect = _group_box_part(base, option, QStyle.SC_GroupBoxLabel, widget)
        if title.box:
            draw_box(painter, widget, title, rect)
            rect = title.metrics(widget).rects(rect)["content"]
        painter.save()
        ink = title.get("color")
        painter.setPen(option.palette.color(QPalette.WindowText) if ink is None
                       else resolve_brush(ink, widget._qss_base_palette()).color())
        align = title.get("text-align", (Qt.AlignRight if option.direction == Qt.RightToLeft else Qt.AlignLeft)
                          | Qt.AlignVCenter)
        flags = mnemonic_flags(base, option, widget, option.text)
        font = title.apply_font(painter.font()) if title.font else painter.font()
        painter.setFont(font)
        text = elided_mnemonic(option.text, font, painter.fontMetrics(), Qt.ElideRight, max(0, rect.width()), flags)
        painter.drawText(rect, align | flags, text)
        painter.restore()
    return True
