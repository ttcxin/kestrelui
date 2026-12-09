"""Kite tab strip, tab content, and overflow glyphs."""

from kiteui.core import QRect, QRectF, Qt
from kiteui.gui import QFont, QIcon, QPainter, QPalette

from ..base import QStyle
from . import register_control, register_pixel_metric, register_primitive
from ._base import _constant
from ._ranges import _blend, _focus, _opacity, _rounded, _token


register_pixel_metric(QStyle.PM_TabBarScrollButtonWidth)(_constant(24))


@register_primitive(QStyle.PE_FrameTabBarBase)
def _tab_base(style, option, painter, widget):
    rect = option.rect
    painter.fillRect(QRect(rect.x(), rect.bottom(), rect.width(), 1), _token(option, "divider"))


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
            band = QRectF(rect.x() + 4, rect.y() + rect.height() - 2, max(0, rect.width() - 8), 2)
            _rounded(painter, band, 1, option.palette.color(QPalette.Highlight))
    _focus(style, option, painter, widget, rect.adjusted(3, 2, -3, -3))


@register_control(QStyle.CE_TabBarTabLabel)
def _tab_label(style, option, painter, widget):
    rect = option.rect
    enabled = bool(option.state & QStyle.State_Enabled)
    selected = bool(option.state & QStyle.State_Selected)
    hover = bool(option.state & QStyle.State_MouseOver)
    hover_amount = getattr(option, "hoverAmount", float(hover))
    rtl = option.direction == Qt.RightToLeft
    close = getattr(option, "closeRect", QRect())
    content = rect.adjusted(12, 0, -12, 0)
    if not close.isEmpty():
        content.adjust(22 if rtl else 0, 0, 0 if rtl else -22, 0)
        if (hover or selected) and enabled:
            style.drawGlyph("close", painter, close, option.palette, option.palette.color(QPalette.PlaceholderText))
    if content.isEmpty():
        return
    font = QFont(painter.font())
    if selected:
        font.setWeight(QFont.DemiBold)
    painter.setFont(font)
    metrics = painter.fontMetrics()
    total_icon = option.iconSize.width() + 6 if not option.icon.isNull() else 0
    available = max(0, content.width() - total_icon)
    text = metrics.elidedText(option.text, getattr(option, "elideMode", Qt.ElideRight),
                              available, Qt.TextShowMnemonic)
    text_width = min(available, metrics.size(Qt.TextShowMnemonic, text).width())
    width = min(content.width(), text_width + total_icon)
    content = QRect(content.x() + (content.width() - width) // 2, content.y(), width, content.height())
    if total_icon:
        mode = QIcon.Normal if enabled else QIcon.Disabled
        pixmap = option.icon.pixmap(option.iconSize, mode=mode, devicePixelRatio=widget.devicePixelRatio())
        if not pixmap.isNull():
            pix_width, pix_height = pixmap.width() / pixmap.devicePixelRatio(), pixmap.height() / pixmap.devicePixelRatio()
            icon_x = content.right() + 1 - pix_width if rtl else content.x()
            painter.drawPixmap(round(icon_x), round(content.y() + (content.height() - pix_height) / 2), pixmap)
        content.adjust(0 if rtl else total_icon, 0, -total_icon if rtl else 0, 0)
    color = option.palette.color(QPalette.WindowText)
    if enabled and not selected:
        color = _blend(option.palette.color(QPalette.PlaceholderText), color, hover_amount)
    painter.setPen(color)
    painter.save()
    painter.setClipRect(content, Qt.IntersectClip)
    painter.drawText(content, Qt.AlignVCenter | Qt.AlignHCenter | Qt.TextShowMnemonic, text)
    painter.restore()
