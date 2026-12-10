"""Kestrel tab strip, tab content, and overflow glyphs."""

from kestrelui.core import QRect, QRectF, Qt
from kestrelui.gui import QFont, QIcon, QPainter, QPainterPath, QPalette
from kestrelui.gui.keysequence import _platform

from ..base import QStyle
from . import (register_control, register_focus_path, register_pixel_metric, register_primitive,
               register_style_hint, register_sub_element)
from ._base import CONTROL_RADIUS, _constant, elided_mnemonic, focus_ring_path, mnemonic_flags
from ._ranges import _blend, _opacity, _rounded, _token


register_pixel_metric(QStyle.PM_TabBarScrollButtonWidth)(_constant(24))


@register_style_hint(QStyle.SH_TabBar_Alignment)
def _tab_bar_alignment(style, option, widget, return_data):
    return Qt.AlignHCenter if _platform() == "mac" else Qt.AlignLeading


def _tab_button_rect(option, widget, size, alignment):
    if option.rect.isEmpty() or size.isEmpty():
        return QRect()
    tab_bar = hasattr(widget, "_logical_button_rect")
    rect = widget._logical_button_rect(option.rect) if tab_bar else option.rect
    button = QStyle.alignedRect(option.direction, alignment | Qt.AlignVCenter, size, rect.adjusted(6, 0, -6, 0))
    return widget._visual_tab_rect(button) if tab_bar else button


@register_sub_element(QStyle.SE_TabBarTabLeftButton)
def _tab_left_button(style, option, widget):
    return _tab_button_rect(option, widget, option.leftButtonSize, Qt.AlignLeft)


@register_sub_element(QStyle.SE_TabBarTabRightButton)
def _tab_right_button(style, option, widget):
    return _tab_button_rect(option, widget, option.rightButtonSize, Qt.AlignRight)


@register_focus_path(QStyle.CE_TabBarTab)
def _tab_focus(style, option, widget):
    tab = type(widget).tabRect(widget, type(widget).currentIndex(widget))
    strip = widget._visual_tab_rect(widget._clip)
    if not tab.intersects(strip):
        return QPainterPath()
    path = focus_ring_path(tab, CONTROL_RADIUS)
    if not strip.contains(tab) or strip != option.rect:
        # Keep the overlay clear of the scroll buttons and any hidden tabs.
        left = 3 if strip.left() == option.rect.left() and tab.left() >= strip.left() else 0
        right = 3 if strip.right() == option.rect.right() and tab.right() <= strip.right() else 0
        clip = QPainterPath()
        clip.addRect(QRectF(strip.adjusted(-left, -3, right, 3)))
        path = path.intersected(clip)
    return path


@register_primitive(QStyle.PE_FrameTabBarBase)
def _tab_base(style, option, painter, widget):
    rect = option.rect
    y = rect.y() if _top_baseline(option, widget) else rect.bottom()
    painter.fillRect(QRect(rect.x(), y, rect.width(), 1), _token(option, "divider"))


def _top_baseline(option, widget):
    return getattr(widget, "_honor_tab_shape", False) and option.shape in (widget.RoundedSouth, widget.RoundedWest)


@register_primitive(QStyle.PE_FrameTabWidget)
def _tab_frame(style, option, painter, widget):
    rect = getattr(option, "contentRect", option.rect)
    if not rect.isEmpty():
        painter.fillRect(rect, option.palette.color(QPalette.Base))
        if option.lineWidth:
            divider = _token(option, "divider")
            painter.fillRect(QRect(rect.x(), rect.y(), 1, rect.height()), divider)
            painter.fillRect(QRect(rect.right(), rect.y(), 1, rect.height()), divider)
            painter.fillRect(QRect(rect.x(), rect.bottom(), rect.width(), 1), divider)
    if option.lineWidth and option.tabBarSize.height() and getattr(option, "drawTabBarBase", False):
        painter.fillRect(QRect(rect.x(), rect.y() - 1, rect.width(), 1), _token(option, "divider"))


@register_control(QStyle.CE_TabBarTab)
def _tab(style, option, painter, widget):
    rect = option.rect
    if rect.isEmpty():
        return
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    if getattr(option, "scrollArrow", 0):
        _scroll_button(style, option, painter, widget)
    else:
        style.proxy().drawControl(QStyle.CE_TabBarTabShape, option, painter, widget)
        style.proxy().drawControl(QStyle.CE_TabBarTabLabel, option, painter, widget)
    painter.restore()


def _scroll_button(style, option, painter, widget):
    rect = option.rect
    _rounded(painter, rect.adjusted(3, 4, -3, -4), 6,
             _opacity(_token(option, "accent-soft"), style.hoverProgress(widget)))
    style.drawGlyph("chevron-left" if option.scrollArrow < 0 else "chevron-right", painter,
                    QRect(rect.center().x() - 6, rect.center().y() - 6, 12, 12),
                    option.palette, option.palette.color(QPalette.WindowText))


@register_control(QStyle.CE_TabBarTabShape)
def _tab_shape(style, option, painter, widget):
    rect = option.rect
    if option.state & QStyle.State_Enabled:
        selected = bool(option.state & QStyle.State_Selected)
        hover = getattr(option, "hoverAmount", float(bool(option.state & QStyle.State_MouseOver)))
        if hover:
            _rounded(painter, rect.adjusted(4, 4, -4, -4), 6, _opacity(_token(option, "accent-soft"), hover))
        if selected:
            y = rect.y() if _top_baseline(option, widget) else rect.bottom() - 1
            band = QRectF(rect.x() + 4, y, max(0, rect.width() - 8), 2)
            _rounded(painter, band, 1, option.palette.color(QPalette.Highlight))


@register_control(QStyle.CE_TabBarTabLabel)
def _tab_label(style, option, painter, widget):
    tab_label(style, option, painter, widget)


def tab_label(style, option, painter, widget, *, part=None, close_part=None):
    """Draw text, its icon, and an optional close affordance."""
    rect = option.rect
    enabled = bool(option.state & QStyle.State_Enabled)
    selected = bool(option.state & QStyle.State_Selected)
    hover = bool(option.state & QStyle.State_MouseOver)
    hover_amount = getattr(option, "hoverAmount", float(hover))
    rtl = option.direction == Qt.RightToLeft
    close = getattr(option, "closeRect", QRect())
    content = part.metrics(widget).rects(rect)["content"] if part is not None and part.box else rect.adjusted(12, 0, -12, 0)
    for button in (getattr(option, "leftButtonRect", QRect()), getattr(option, "rightButtonRect", QRect())):
        if not button.isEmpty() and button != close:
            if button.center().x() < rect.center().x():
                content.setLeft(max(content.left(), button.right() + 4))
            else:
                content.setRight(min(content.right(), button.left() - 4))
    if not close.isEmpty():
        if close_part is not None and close_part.values:
            if close.center().x() < rect.center().x():
                content.setLeft(max(content.left(), close.right() + 4))
            else:
                content.setRight(min(content.right(), close.left() - 4))
        else:
            content.adjust(22 if rtl else 0, 0, 0 if rtl else -22, 0)
        if (hover or selected) and enabled:
            close_hovered = getattr(option, "closeHovered", False)
            if close_hovered:
                _rounded(painter, close, 4, _token(option, "hover"))
            color = option.palette.color(QPalette.Text if close_hovered else QPalette.PlaceholderText)
            if close_part is not None and close_part.values:
                from ._qss_parts import glyph

                glyph(style, painter, widget, close_part, close, "close", option.palette, color)
            else:
                style.drawGlyph("close", painter, close, option.palette, color)
    if content.isEmpty():
        return
    font = QFont(painter.font())
    if selected:
        font.setWeight(QFont.DemiBold)
    if part is not None and part.font:
        font = part.apply_font(font)
    painter.setFont(font)
    metrics = painter.fontMetrics()
    total_icon = option.iconSize.width() + 6 if not option.icon.isNull() else 0
    available = max(0, content.width() - total_icon)
    flags = mnemonic_flags(style, option, widget, option.text)
    text = elided_mnemonic(option.text, font, metrics, getattr(option, "elideMode", Qt.ElideRight), available, flags)
    text_width = min(available, metrics.size(flags, text).width())
    width = min(content.width(), text_width + total_icon)
    content = QRect(content.x() + (content.width() - width) // 2, content.y(), width, content.height())
    if total_icon:
        mode = QIcon.Normal if enabled else QIcon.Disabled
        pixmap = option.icon.pixmap(option.iconSize, mode=mode, devicePixelRatio=type(widget).devicePixelRatio(widget))
        if not pixmap.isNull():
            pix_width, pix_height = pixmap.width() / pixmap.devicePixelRatio(), pixmap.height() / pixmap.devicePixelRatio()
            icon_x = content.right() + 1 - pix_width if rtl else content.x()
            painter.drawPixmap(round(icon_x), round(content.y() + (content.height() - pix_height) / 2), pixmap)
        content.adjust(0 if rtl else total_icon, 0, -total_icon if rtl else 0, 0)
    color = option.palette.color(QPalette.WindowText)
    if enabled and not selected:
        color = _blend(option.palette.color(QPalette.PlaceholderText), color, hover_amount)
    if part is not None and (ink := part.get("color")) is not None:
        from ..._qss.computed import resolve_brush

        color = resolve_brush(ink, option.palette).color()
    painter.setPen(color)
    painter.save()
    painter.setClipRect(content, Qt.IntersectClip)
    painter.drawText(content, Qt.AlignVCenter | Qt.AlignHCenter | flags, text)
    painter.restore()
