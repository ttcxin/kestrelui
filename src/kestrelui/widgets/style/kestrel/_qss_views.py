"""Resolve styles for model indexes, headers, and branch indicators."""

from kestrelui.core import QRect, QSize, Qt
from kestrelui.gui import QFont, QFontMetrics, QPalette
from kestrelui.gui.tokens import tokenColor

from ..._qss.computed import EMPTY, resolve_brush
from ..base import QStyle as S
from . import _views
from ._base import _dark_palette
from ._qss_parts import glyph, has_parts, paint, place, rule, states, trim_trailing


def item_rule(widget, option):
    """Resolve an item using the delegate's QStyleOptionViewItem states."""
    if not has_parts(widget, ("item",)):
        return EMPTY
    alternate = bool(option.features & option.Alternate)
    cache = getattr(option, "_qss_item_rules", None)
    key = option.state, alternate
    if cache is not None and key in cache:
        return cache[key]
    override = states(option)
    override["alternate"] = alternate
    result = rule(widget, "item", override)
    if cache is not None:
        cache[key] = result
    return result


def indicator_rule(widget, option):
    """Resolve check-state styling from the index's CheckStateRole."""
    if not has_parts(widget, ("indicator",)):
        return EMPTY
    checked, partial = option.checkState == Qt.Checked, option.checkState == Qt.PartiallyChecked
    override = states(option)
    override.update(checked=checked, on=checked, off=not checked and not partial,
                    unchecked=not checked and not partial, indeterminate=partial)
    return rule(widget, "indicator", override)


def indicator_rect(base, option, widget):
    """Measure a checkable item's indicator within its content box."""
    default = base.subElementRect(S.SE_ItemViewItemCheckIndicator, option, widget)
    part = indicator_rule(widget, option)
    frame = option.rect.adjusted(8, 0, -8, 0)
    return place(widget, EMPTY, part, frame, default, Qt.AlignLeft | Qt.AlignVCenter, intrinsic=True)


def item_geometry(base, element, option, widget):
    """Return the item label, focus, and icon rectangles for styled delegates."""
    part = item_rule(widget, option)
    rect = part.metrics(widget).rects(option.rect)["content"] if part.insets else option.rect.adjusted(8, 0, -8, 0)
    if element == S.SE_ItemViewItemFocusRect:
        return rect
    if option.features & option.HasCheckIndicator:
        check = indicator_rect(base, option, widget)
        if option.direction == Qt.RightToLeft:
            rect.setRight(check.left() - 9)
        else:
            rect.setLeft(check.right() + 9)
    icon = QRect()
    if option.features & option.HasDecoration:
        icon = S.alignedRect(option.direction, Qt.AlignLeft | Qt.AlignVCenter,
                             option.decorationSize.boundedTo(rect.size()), rect)
        if option.direction == Qt.RightToLeft:
            rect.setRight(icon.left() - 9)
        else:
            rect.setLeft(icon.right() + 9)
    return icon if element == S.SE_ItemViewItemDecoration else rect


def column_arrow(option, painter, widget):
    """Draw the directional child indicator from the column view's rule."""
    name = "left-arrow" if option.direction == Qt.RightToLeft else "right-arrow"
    part = rule(widget, name, states(option))
    if not part.values:
        return False
    target = place(widget, EMPTY, part, option.rect, option.rect, Qt.AlignCenter, intrinsic=True)
    return paint(painter, widget, part, target)


def branch_rect(option, widget):
    """Position a branch image in one indentation cell."""
    part = _branch_rule(option, widget)
    target = place(widget, EMPTY, part, option.rect, option.rect, Qt.AlignCenter)
    return part, target


def _branch_rule(option, widget):
    state = option.state
    open_ = bool(state & S.State_Open)
    return rule(widget, "branch", {"open": open_, "closed": not open_,
                                  "has-children": bool(state & S.State_Children),
                                  "has-siblings": bool(state & S.State_Sibling),
                                  "adjoins-item": bool(state & S.State_Item)})


def branch_draw(base, option, painter, widget):
    """Paint the matching connector image or the native disclosure glyph."""
    part, target = branch_rect(option, widget)
    if paint(painter, widget, part, target):
        return
    if option.state & S.State_Children:
        original = option.rect
        option.rect = S.alignedRect(option.direction, Qt.AlignCenter, QSize(10, 10), target)
        base.drawPrimitive(S.PE_IndicatorBranch, option, painter, widget)
        option.rect = original


def section_state(option):
    """Extract pseudo-states for tabs and header sections."""
    override = states(option)
    override.update({name: option.position == index
                     for index, name in enumerate(("first", "middle", "last", "only-one"))})
    adjacent = option.selectedPosition
    override.update({"next-selected": adjacent in (1, 3), "previous-selected": adjacent in (2, 3)})
    return override


def header_rects(option, widget):
    """Resolve the header label and sort arrow in its section box."""
    override = section_state(option)
    section = rule(widget, "section", override)
    frame = option.rect
    content = section.metrics(widget).rects(frame)["content"] if section.box else frame.adjusted(8, 0, -8, 0)
    arrow, target = EMPTY, QRect()
    if option.sortIndicator:
        name = "up-arrow" if option.sortIndicator == option.SortIndicator.SortUp else "down-arrow"
        arrow = rule(widget, name, override)
        default = S.alignedRect(option.direction, Qt.AlignRight | Qt.AlignVCenter, QSize(10, 10), content)
        target = place(widget, section, arrow, frame, default, Qt.AlignRight | Qt.AlignVCenter, intrinsic=True)
        content = trim_trailing(content, target.adjusted(-6, 0, 6, 0), option.direction)
    return section, arrow, target, content


def header_draw(base, option, painter, widget):
    """Draw the header part rules with the section label and sort indicator."""
    section, arrow, target, content = header_rects(option, widget)
    if not (section.values or arrow.values):
        return False
    if not paint(painter, widget, section, option.rect):
        _views.header_surface(option, painter)
    palette = option.palette
    if not target.isEmpty():
        name = "chevron-up" if option.sortIndicator == option.SortIndicator.SortUp else "chevron-down"
        glyph(base, painter, widget, arrow, target, name, palette,
              tokenColor("text-secondary", _dark_palette(palette)))
    if not option.icon.isNull() and content.width() >= 16:
        slot = S.alignedRect(option.direction, Qt.AlignLeft | Qt.AlignVCenter, QSize(16, 16), content)
        painter.drawPixmap(slot, option.icon.pixmap(slot.size(), devicePixelRatio=type(widget).devicePixelRatio(widget)))
        content.adjust(*( (0, 0, -22, 0) if option.direction == Qt.RightToLeft else (22, 0, 0, 0)))
    font = type(widget).font(widget)
    font.setWeight(QFont.DemiBold)
    if section.font:
        font = section.apply_font(font)
    painter.setFont(font)
    color = section.get("color")
    painter.setPen(palette.color(QPalette.WindowText) if color is None else resolve_brush(color, palette).color())
    text = QFontMetrics(font).elidedText(option.text, Qt.ElideRight, max(0, content.width()))
    align = S.visualAlignment(option.direction, section.get("text-align", option.textAlignment))
    painter.drawText(content, align | Qt.AlignVCenter, text)
    return True
