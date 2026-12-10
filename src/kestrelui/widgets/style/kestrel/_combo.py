"""Kestrel combo chrome and the virtualized popup's rows."""

from kestrelui.core import QRect, QRectF, Qt
from kestrelui.gui import QIcon, QPalette, QPen
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_complex_control, register_primitive, register_style_hint, register_sub_control
from ._base import _dark_palette
from ._inputs import INPUT_PADDING, panel

POPUP_PADDING = 4
ROW_HEIGHT = 28
ARROW_WIDTH = 30
POPUP_PANEL = QStyle.PE_CustomBase + 1


@register_style_hint(QStyle.SH_ComboBox_Popup)
def _popup_hint(style, option, widget, return_data):
    return True


@register_sub_control(QStyle.CC_ComboBox)
def _combo_rect(style, option, part, widget):
    rect = option.rect
    if part == QStyle.SC_ComboBoxFrame:
        return rect
    if part == QStyle.SC_ComboBoxArrow:
        logical = QRect(rect.right() - ARROW_WIDTH + 1, rect.y(), ARROW_WIDTH, rect.height())
    elif part == QStyle.SC_ComboBoxEditField:
        logical = rect.adjusted(0, 0, -ARROW_WIDTH, 0)
    elif part == QStyle.SC_ComboBoxListBoxPopup:
        return option.popupRect
    else:
        return QRect()
    return QStyle.visualRect(option.direction, rect, logical)


def _item(painter, widget, rect, text, icon, icon_size, palette, role, font=None):
    if not icon.isNull():
        width = min(icon_size.width(), rect.width())
        height = min(icon_size.height(), rect.height())
        if width > 0 and height > 0:
            logical = QRect(rect.left(), rect.y() + (rect.height() - height) // 2, width, height)
            target = QStyle.visualRect(type(widget).layoutDirection(widget), rect, logical)
            mode = QIcon.Normal if type(widget).isEnabled(widget) else QIcon.Disabled
            pixmap = icon.pixmap(target.size(), mode=mode, devicePixelRatio=type(widget).devicePixelRatio(widget))
            painter.drawPixmap(target, pixmap)
            if type(widget).layoutDirection(widget) == Qt.RightToLeft:
                rect.adjust(0, 0, -(width + 6), 0)
            else:
                rect.adjust(width + 6, 0, 0, 0)
    alignment = QStyle.visualAlignment(type(widget).layoutDirection(widget), Qt.AlignLeft | Qt.AlignVCenter)
    painter.setPen(palette.color(role))
    if font is not None:
        painter.save()
        painter.setFont(font)
    metrics = painter.fontMetrics() if font is not None else type(widget).fontMetrics(widget)
    painter.drawText(rect, int(alignment) | int(Qt.TextSingleLine),
                     metrics.elidedText(text, Qt.ElideRight, max(0, rect.width())))
    if font is not None:
        painter.restore()


@register_complex_control(QStyle.CC_ComboBox)
def _combo(style, option, painter, widget):
    if option.frame:
        panel(style, option, painter, widget, combo=True)
    rect = option.rect
    glyph = QRect(rect.right() - 19, rect.y() + (rect.height() - 10) // 2, 10, 10)
    glyph = QStyle.visualRect(option.direction, rect, glyph)
    role = QPalette.Text if option.editable else QPalette.ButtonText
    style.drawGlyph("chevron-down", painter, glyph, option.palette, option.palette.color(role))
    if not option.editable:
        text_rect = _combo_rect(style, option, QStyle.SC_ComboBoxEditField, widget)
        text_rect = QStyle.visualRect(option.direction, text_rect, text_rect.adjusted(INPUT_PADDING, 0, -2, 0))
        _item(painter, widget, text_rect, option.currentText, option.currentIcon, option.iconSize, option.palette, role)

    elif not option.currentIcon.isNull():
        field = _combo_rect(style, option, QStyle.SC_ComboBoxEditField, widget)
        icon_area = QRect(field.x() + INPUT_PADDING, field.y(), option.iconSize.width(), field.height())
        icon_area = QStyle.visualRect(option.direction, field, icon_area)
        _item(painter, widget, icon_area, "", option.currentIcon, option.iconSize, option.palette, role)


@register_primitive(POPUP_PANEL)
def _popup(style, option, painter, widget):
    combo = widget._combo
    palette = option.palette
    dark = _dark_palette(palette)
    styled = widget._qss_context is not None
    parent = widget._qss_rule() if styled else None
    # An opaque popup uses the one-pixel platform fallback outline.
    painter.setRenderHint(painter.Antialiasing)
    if parent is None or not parent.box:
        painter.setPen(QPen(palette.color(QPalette.Mid), 1))
        painter.setBrush(palette.color(QPalette.Base))
        painter.drawRoundedRect(QRectF(option.rect).adjusted(.5, .5, -.5, -.5), 8, 8)
    for index in range(widget._top, min(combo.count(), widget._top + widget._rows)):
        row = widget._row_rect(index)
        item = combo._item(index)
        if item.separator:
            painter.fillRect(QRect(row.x() + 8, row.center().y(), max(0, row.width() - 16), 1),
                             tokenColor("divider", dark))
            continue
        selected = index == widget._highlight
        if widget._paint_item_delegate(painter, row, index, selected):
            continue
        item_rule = widget._qss_rule("item", {"selected": selected, "hover": selected}) if styled else None
        role = QPalette.Text
        if item_rule is not None and item_rule.box:
            from ._qss_parts import paint

            paint(painter, widget, item_rule, row)
        elif selected and parent is not None and parent.get("selection-background-color") is not None:
            painter.fillRect(row, palette.brush(QPalette.Highlight))
        elif selected:
            painter.save()
            painter.setRenderHint(painter.Antialiasing)
            painter.setPen(Qt.NoPen)
            painter.setBrush(tokenColor("hover", dark))
            painter.drawRoundedRect(row, 4, 4)
            painter.restore()
        if selected and parent is not None and parent.get("selection-color") is not None:
            role = QPalette.HighlightedText
        if item_rule is not None and item_rule.palette:
            ink = item_rule.get("color")
            if ink is not None:
                from ..._qss.computed import resolve_brush
                item_palette = QPalette(palette)
                item_palette.setBrush(role, resolve_brush(ink, palette))
            else:
                item_palette = palette
        else:
            item_palette = palette
        if index == combo.currentIndex():
            check = QRect(row.x() + 5, row.y() + (row.height() - 14) // 2, 14, 14)
            check = QStyle.visualRect(option.direction, row, check)
            style.drawGlyph("check", painter, check, palette, palette.color(QPalette.Highlight))
        area = item_rule.metrics(widget).rects(row)["content"] if item_rule is not None and item_rule.box else row
        logical = area.adjusted(24, 0, -9, 0)
        content = QStyle.visualRect(option.direction, row, logical)
        font = combo.itemData(index, Qt.FontRole)
        if item_rule is not None and item_rule.font:
            font = item_rule.apply_font(font or type(widget).font(widget))
        _item(painter, widget, content, item.text, item.icon, combo.iconSize(), item_palette, role, font)
    if combo.count() > widget._rows:
        track = widget._rows * widget._row_height()
        height = max(24, round(track * widget._rows / combo.count()))
        offset = round((track - height) * widget._top / (combo.count() - widget._rows))
        thumb = QRect(option.rect.right() - 8, widget._popup_insets()[0] + offset, 6, height)
        thumb = QStyle.visualRect(option.direction, option.rect, thumb)
        color = palette.color(QPalette.Text)
        color.setAlphaF(.28)
        painter.save()
        painter.setRenderHint(painter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(thumb, 3, 3)
        painter.restore()
