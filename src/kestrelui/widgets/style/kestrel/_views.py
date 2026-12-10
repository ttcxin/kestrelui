"""Kestrel item, branch and header drawing."""

import skia as _skia

from kestrelui.core._dispatch import _class_method
from kestrelui.core import QRect, Qt
from kestrelui.gui import QBrush, QColor, QFont, QFontMetrics, QIcon, QPainter, QPalette, QPen, QPixmap
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from ..option import QStyleOptionButton, QStyleOptionViewItem
from . import KestrelStyle as _KestrelStyle
from . import register_control, register_primitive, register_sub_element
from ._base import _dark_palette
from ._item_text import draw_item_text as _draw_item_text

ITEM_VIEWPORT = QStyle.PE_CustomBase + 12
ITEM_GRID = QStyle.PE_CustomBase + 13
HEADER_BASELINE = QStyle.PE_CustomBase + 14


@register_primitive(ITEM_VIEWPORT)
def _viewport(style, option, painter, widget):
    painter.fillRect(option.rect, option._item_colors[0])


@register_primitive(HEADER_BASELINE)
def _header_baseline(style, option, painter, widget):
    rect = option.rect
    painter.fillRect(0, rect.bottom(), rect.width(), 1, tokenColor("divider", _dark_palette(option.palette)))


@register_control(QStyle.CE_HeaderEmptyArea)
def _header_empty(style, option, painter, widget):
    painter.fillRect(option.rect, option.palette.color(QPalette.Window))


@register_sub_element(QStyle.SE_ItemViewItemCheckIndicator)
def _check_rect(style, option, widget):
    rect = option.rect
    logical = QRect(rect.x() + 8, rect.y() + (rect.height() - 16) // 2, 16, 16)
    return style.visualRect(option.direction, rect, logical)


@register_primitive(QStyle.PE_IndicatorItemViewItemCheck)
def _item_check(style, option, painter, widget):
    checkbox = QStyleOptionButton()
    checkbox.rect, checkbox.palette = option.rect, option.palette
    checkbox.state = option.state & QStyle.State_Enabled
    if option.checkState == Qt.Checked:
        checkbox.state |= QStyle.State_On
    elif option.checkState == Qt.PartiallyChecked:
        checkbox.state |= QStyle.State_NoChange
    painter.save()
    style.proxy().drawControl(QStyle.CE_CheckBox, checkbox, painter, None)
    painter.restore()


@register_primitive(QStyle.PE_IndicatorBranch)
def _branch(style, option, painter, widget):
    if option.state & QStyle.State_Open:
        glyph = "chevron-down"
    else:
        glyph = "chevron-left" if option.direction == Qt.RightToLeft else "chevron-right"
    style.drawGlyph(glyph, painter, option.rect, option.palette,
                    tokenColor("text-secondary", _dark_palette(option.palette)))


def item_palette(option):
    """Collect colors used repeatedly within a viewport paint."""
    palette = option.palette
    dark = _dark_palette(palette)
    alternate = tokenColor("surface-sunken", dark)
    alternate.setAlphaF(.5)
    widget = option.styleObject
    selection = tokenColor("accent-soft", dark)
    selected_ink = None
    if widget is not None and getattr(widget, "_qss_context", None) is not None:
        rule = widget._qss_rule()
        if rule.get("alternate-background-color") is not None:
            alternate = palette.brush(QPalette.AlternateBase)
        if rule.get("selection-background-color") is not None:
            selection = palette.brush(QPalette.Highlight)
        if rule.get("selection-color") is not None:
            selected_ink = palette.color(QPalette.HighlightedText)
    return (palette.color(QPalette.Base), selection, tokenColor("hover", dark), alternate,
            palette.color(QPalette.Highlight), palette.color(QPalette.Active, QPalette.Text),
            tokenColor("text-disabled", dark), tokenColor("divider", dark), selected_ink)


def item_background(painter, rect, option, *, selected, hovered, alternate, focus):
    """Draw the cell or row background and optional focus bar."""
    _, selection, hover, alternating, accent, *_ = option._item_colors
    if selected:
        painter.fillRect(rect, selection)
    elif hovered:
        if hovered == 1:
            painter.fillRect(rect, hover)
        else:
            translucent = QColor(hover)
            translucent.setAlphaF(hovered)
            painter.fillRect(rect, translucent)
    elif alternate:
        painter.fillRect(rect, alternating)
    if focus and rect.height() > 8:
        x = rect.right() - 1 if option.direction == Qt.RightToLeft else rect.x()
        painter.save()
        painter.setRenderHint(painter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(accent)
        painter.drawRoundedRect(QRect(x, rect.y() + 4, 2, rect.height() - 8), 1, 1)
        painter.restore()


@register_primitive(QStyle.PE_PanelItemViewRow)
def _row_panel(style, option, painter, widget):
    selected, hovered, alternate, focus = option._backdrop
    item_background(painter, option.rect, option, selected=selected, hovered=hovered,
                    alternate=alternate, focus=focus)


@register_control(QStyle.CE_ItemViewItem)
def _item(style, option, painter, widget, *, part=None, proxy=None):
    if not hasattr(option, "_item_colors"):
        option._item_colors = item_palette(option)
    state = int(option.state)
    enabled = bool(state & int(QStyle.State_Enabled))
    selected = bool(state & int(QStyle.State_Selected))
    hovered = bool(state & int(QStyle.State_MouseOver))
    features = QStyleOptionViewItem.ViewItemFeature
    feature_bits = int(option.features)
    rect = option.rect
    styled_box = part is not None and part.box
    text_only = selected and getattr(option, "_selection_text_only", False)
    if styled_box:
        from ._qss_parts import paint

        if not text_only:
            paint(painter, widget, part, rect)
    elif not getattr(option, "_row_drawn", False):
        item_background(painter, rect, option, selected=selected and not text_only, hovered=getattr(option, "_hover_amount", hovered),
                        alternate=bool(feature_bits & int(features.Alternate)),
                        focus=selected and bool(state & int(QStyle.State_HasFocus)))
    bg = getattr(option, "backgroundBrush", None)
    if not styled_box and not selected and not hovered and isinstance(bg, (QColor, QBrush)):
        painter.fillRect(rect, bg)
    explicit_insets = styled_box and part.insets
    area = part.metrics(widget).rects(rect)["content"] if explicit_insets else rect
    left = 0 if explicit_insets else 8
    if feature_bits & int(features.HasCheckIndicator):
        proxy = proxy or style.proxy()
        saved = option.rect
        option.rect = area
        check_rect = proxy.subElementRect(QStyle.SE_ItemViewItemCheckIndicator, option, widget)
        option.rect = saved
        check = QStyleOptionViewItem()
        check.rect, check.palette, check.checkState = check_rect, option.palette, option.checkState
        check.state = option.state
        proxy.drawPrimitive(QStyle.PE_IndicatorItemViewItemCheck, check, painter, widget)
        left = (area.right() - check_rect.left() + 9 if option.direction == Qt.RightToLeft
                else check_rect.right() - area.left() + 9)
    text_rect = area.adjusted(left, 0, 0 if explicit_insets else -8, 0)
    stacked = getattr(option, "_icon_grid", False)
    if feature_bits & int(features.HasDecoration):
        icon = option.icon
        width = min(max(0, text_rect.width()), option.decorationSize.width())
        height = min(max(0, rect.height() - (18 if stacked else 0)), option.decorationSize.height())
        if width and height:
            if isinstance(icon, QIcon):
                icon = icon.pixmap(QRect(0, 0, width, height).size(), mode=QIcon.Normal if enabled else QIcon.Disabled,
                                   devicePixelRatio=type(widget).devicePixelRatio(widget) if widget is not None else 1)
            if isinstance(icon, QPixmap) and not type(icon).isNull(icon):
                if stacked:
                    target = QRect(rect.center().x() - width // 2, rect.y() + max(4, (rect.height() - height - 20) // 2),
                                   width, height)
                    text_rect.setTop(target.bottom() + 3)
                else:
                    target = QRect(text_rect.x(), rect.y() + (rect.height() - height) // 2, width, height)
                    text_rect.adjust(width + 8, 0, 0, 0)
                painter.drawPixmap(type(style).visualRect(option.direction, rect, target), icon)
    if not option.text or text_rect.width() <= 0:
        return
    if text_only:
        logical = QRect(text_rect)
        logical.setWidth(min(logical.width(), option.fontMetrics.horizontalAdvance(option.text) + 2))
        highlight = style.visualRect(option.direction, area, logical)
        if styled_box:
            paint(painter, widget, part, highlight)
        else:
            painter.fillRect(highlight, option._item_colors[1])
    foreground = getattr(option, "foregroundBrush", None)
    if isinstance(foreground, QBrush):
        foreground = foreground.color()
    if not enabled or not isinstance(foreground, QColor):
        foreground = option._item_colors[5 if enabled else 6]
    if selected and option._item_colors[8] is not None:
        foreground = option._item_colors[8]
    if part is not None and (ink := part.get("color")) is not None:
        from ..._qss.computed import resolve_brush

        foreground = resolve_brush(ink, option.palette).color()
    painter.setPen(foreground)
    font = part.apply_font(option.font) if part is not None and part.font else option.font
    previous_font = getattr(option, "_paint_font", None)
    if previous_font is not font and previous_font != font:
        painter.setFont(font)
        option._paint_font = font
    builtin_style = type(style) is _KestrelStyle
    if option.direction == Qt.RightToLeft or not builtin_style or "visualRect" in vars(style):
        text_rect = style.visualRect(option.direction, area, text_rect)
    if stacked:
        align = Qt.AlignHCenter
    elif (builtin_style and option.direction == Qt.LeftToRight and option.displayAlignment == Qt.AlignLeft
          and "visualAlignment" not in vars(style)):
        align = int(Qt.AlignLeft) | int(Qt.AlignAbsolute)
    else:
        align = style.visualAlignment(option.direction, option.displayAlignment)
    if part is not None:
        align = part.get("text-align", align)
    flags = int(align)
    if not flags & int(Qt.AlignVertical_Mask):
        flags |= int(Qt.AlignVCenter)
    text = option.text
    if feature_bits & int(features.WrapText) and rect.height() > 28:
        flags |= int(Qt.TextWordWrap)
    else:
        flags |= int(Qt.TextSingleLine)
        metrics = option.fontMetrics if font is option.font else QFontMetrics(font)
        if (type(painter) is QPainter and part is None and builtin_style
                and _draw_item_text(painter, text_rect, flags, text, metrics, foreground._skia(), option.textElideMode)):
            return
        text = metrics.elidedText(text, option.textElideMode, text_rect.width())
    if type(painter) is QPainter:
        painter._paint_text_rect(text_rect, flags, text)
    else:
        painter.drawText(text_rect, flags, text)


def header_surface(option, painter):
    """Draw standard header section feedback and dividers."""
    straight = option.orientation == Qt.Horizontal
    dark = _dark_palette(option.palette)
    rect = option.rect
    hover = option.state & QStyle.State_MouseOver
    pressed = option.state & QStyle.State_Sunken
    if pressed or hover or option.state & QStyle.State_Selected:
        painter.fillRect(rect, tokenColor("pressed" if pressed else "hover", dark))
    divider = tokenColor("divider", dark)
    painter.fillRect(rect.right(), rect.y(), 1, rect.height(), divider)
    if not straight:
        painter.fillRect(rect.x(), rect.bottom(), rect.width(), 1, divider)


@register_control(QStyle.CE_Header)
def _header(style, option, painter, widget):
    header_surface(option, painter)
    palette = option.palette
    dark = _dark_palette(palette)
    rect = option.rect
    content = rect.adjusted(8, 0, -8, 0)
    if option.sortIndicator:
        glyph = "chevron-up" if option.sortIndicator == option.SortIndicator.SortUp else "chevron-down"
        arrow = QRect(content.right() - 9, rect.y() + (rect.height() - 10) // 2, 10, 10)
        style.drawGlyph(glyph, painter, style.visualRect(option.direction, rect, arrow), palette,
                        tokenColor("text-secondary", dark))
        content.adjust(0, 0, -16, 0)
    if not option.icon.isNull() and content.width() >= 16:
        point = QRect(content.x(), rect.y() + (rect.height() - 16) // 2, 16, 16)
        pixmap = option.icon.pixmap(point.size(), devicePixelRatio=type(widget).devicePixelRatio(widget))
        painter.drawPixmap(style.visualRect(option.direction, rect, point), pixmap)
        content.adjust(22, 0, 0, 0)
    if option.text and content.width() > 0:
        font = type(widget).font(widget)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        foreground = palette.color(QPalette.WindowText)
        painter.setPen(foreground)
        metrics = QFontMetrics(font)
        alignment = type(style).visualAlignment(option.direction, option.textAlignment)
        flags = int(alignment | Qt.AlignVCenter) | int(Qt.TextSingleLine)
        content = type(style).visualRect(option.direction, rect, content)
        if (type(painter) is QPainter and type(style) is _KestrelStyle
                and _draw_item_text(painter, content, flags, option.text, metrics, foreground._skia(), Qt.ElideRight)):
            return
        text = metrics.elidedText(option.text, Qt.ElideRight, content.width())
        painter.drawText(content, flags, text)


@register_primitive(ITEM_GRID)
def _table_grid(style, option, painter, widget):
    damage = option.rect
    width = _class_method(type(widget).viewport(widget), "width")()
    xoffset, yoffset = widget._offsets(width)
    columns = widget._layout_columns(width)
    first = max(0, widget._y_slot(damage.top() + yoffset, width))
    last = min(widget._row_count() - 1, widget._y_slot(damage.bottom() + yoffset, width))
    divider = option._item_colors[7]
    if widget._qss_context is not None and (ink := widget._qss_rule().get("gridline-color")) is not None:
        from ..._qss.computed import resolve_brush

        divider = resolve_brush(ink, widget._qss_base_palette()).color()
    solid = widget._grid_style == Qt.SolidLine
    if not solid:
        painter.setPen(QPen(divider, 1, widget._grid_style))
    rtl = type(widget).layoutDirection(widget) == Qt.RightToLeft
    extent = max((x + cw for _, x, cw in columns), default=0)
    if not widget._spans:
        batch = (_skia.Path() if solid and type(painter) is QPainter
                 and painter._canvas is not None and painter._state.opacity == 1.
                 and painter.compositionMode() == QPainter.CompositionMode_SourceOver
                 and not painter._is_aa() and divider.alpha() == 255 else None)
        start, end = (width - extent + xoffset, width + xoffset) if rtl else (-xoffset, extent - xoffset)
        bottom = widget._row_y(last + 1, width) - yoffset
        for _, x, cw in columns:
            line = width - x - cw + xoffset if rtl else x + cw - xoffset - 1
            if damage.left() <= line <= damage.right():
                if batch is not None:
                    batch.addRect(_skia.Rect.MakeXYWH(line, damage.top(), 1, max(0, bottom - damage.top())))
                elif solid:
                    painter.fillRect(line, damage.top(), 1, max(0, bottom - damage.top()), divider)
                else:
                    painter.drawLine(line, damage.top(), line, bottom)
        for row in range(first, last + 1):
            line = widget._row_y(row + 1, width) - yoffset - 1
            if batch is not None:
                batch.addRect(_skia.Rect.MakeXYWH(start, line, end - start, 1))
            elif solid:
                painter.fillRect(start, line, end - start, 1, divider)
            else:
                painter.drawLine(start, line, end, line)
        if batch is not None:
            painter._canvas.drawPath(batch, painter._solid_fill_paint(divider._skia()))
        return
    for slot in range(first, last + 1):
        row, _, _ = widget._row_info(slot)
        for column, x, cw in columns:
            top, left, rows, cols = widget._span_at(row, column)
            rect = widget._rtl_rect(QRect(x - xoffset, widget._row_y(slot, width) - yoffset,
                                       cw, widget._row_height(slot, width)), width)
            if not rect.intersects(damage):
                continue
            side = rect.left() if rtl else rect.right()
            if column == left + cols - 1:
                if solid:
                    painter.fillRect(side, rect.y(), 1, rect.height(), divider)
                else:
                    painter.drawLine(side, rect.y(), side, rect.bottom())
            if row == top + rows - 1:
                if solid:
                    painter.fillRect(rect.x(), rect.bottom(), rect.width(), 1, divider)
                else:
                    painter.drawLine(rect.x(), rect.bottom(), rect.right(), rect.bottom())
