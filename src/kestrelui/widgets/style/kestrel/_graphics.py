"""Kestrel's Graphics View selection overlays."""

from kestrelui.core import QRectF, Qt
from kestrelui.gui import QFont as _QFont, QPalette, QPen
from kestrelui.gui.tokens import tokenColor as _tokenColor

from ..base import QStyle
from . import register_control
from ._base import _dark_palette
from ._glyphs import draw_glyph as _draw_glyph
from ._mainwindow import _draw_chrome_title
from ._menus import rounded as _rounded


def _draw_window_frame(painter, option, item, surface):
    left, top, right, bottom = item.getWindowFrameMargins()
    if max(left, top, right, bottom) <= 0:
        return
    frame, content = item.windowFrameRect(), item.rect()
    palette = QPalette(option.palette)
    active = bool(option.state & QStyle.State_Active)
    enabled = bool(option.state & QStyle.State_Enabled)
    group = (QPalette.Active if active else QPalette.Inactive) if enabled else QPalette.Disabled
    palette.setCurrentColorGroup(group)
    font = type(item).font(item)
    font.setWeight(_QFont.DemiBold if active else _QFont.Normal)

    # A graphics widget has no QWidget stylesheet context. Use the view's
    # declarations over the item's scene palette when painting into a view.
    if surface is not None and surface._qss_context is not None:
        rule = surface._qss_rule()
        if rule.palette:
            palette = rule.apply_palette(palette)
        if rule.font:
            font = rule.apply_font(font)
        if rule.get("color") is not None:
            palette.setBrush(group, QPalette.PlaceholderText, palette.brush(QPalette.WindowText))
        if (edge := rule.get("border-top-color")) is not None:
            from ..._qss.computed import resolve_brush

            for role in (QPalette.Dark, QPalette.Midlight):
                palette.setBrush(group, role, resolve_brush(edge, palette))

    outline = palette.brush(QPalette.Dark if active else QPalette.Midlight)
    divider = palette.brush(QPalette.Midlight)
    fill = palette.brush(QPalette.Window)
    painter.save()
    try:
        title = QRectF(frame.x(), frame.y(), frame.width(), top)
        if left > 0:
            painter.fillRect(QRectF(frame.x(), 0, left, content.height()), fill)
        if right > 0:
            painter.fillRect(QRectF(content.right(), 0, right, content.height()), fill)
        if bottom > 0:
            painter.fillRect(QRectF(frame.x(), content.bottom(), frame.width(), bottom), fill)
            painter.fillRect(QRectF(frame.x(), frame.bottom() - min(bottom, 1.),
                                    frame.width(), min(bottom, 1.)), outline)
        if top > 0:
            line = min(top, 1.)
            painter.fillRect(title, fill)
            painter.fillRect(QRectF(frame.x(), frame.y(), frame.width(), line), outline)
            painter.fillRect(QRectF(frame.x(), -line, frame.width(), line), divider)

            close = item._frame_close_rect(option.direction)
            inset = 8 if close.isEmpty() else close.width() + 10
            rtl = option.direction == Qt.RightToLeft
            text = title.adjusted(inset if rtl else 8, 0, -8 if rtl else -inset, 0)
            _draw_chrome_title(painter, text, option.direction, type(item).windowTitle(item), font,
                               palette.color(QPalette.WindowText if active else QPalette.PlaceholderText))
            if not close.isEmpty():
                if item._frame_close_pressed:
                    _rounded(painter, close, 6, _tokenColor("pressed", _dark_palette(palette)))
                size = min(16., close.width())
                glyph = QRectF(close.center().x() - size / 2, close.center().y() - size / 2, size, size)
                _draw_glyph("close", painter, glyph, palette, palette.color(QPalette.PlaceholderText))
        # Side rules stay continuous across the title and bottom rail.
        if left > 0:
            painter.fillRect(QRectF(frame.x(), frame.y(), min(left, 1.), frame.height()), outline)
        if right > 0:
            painter.fillRect(QRectF(frame.right() - min(right, 1.), frame.y(), min(right, 1.), frame.height()), outline)
    finally:
        painter.restore()


def draw_selection(painter, option, bounds):
    """Draw a one-pixel accent outline two viewport pixels outside a shape."""
    if bounds.isEmpty():
        return
    painter.save()
    matrix = painter.worldTransform()
    scale_x = (matrix.m11() ** 2 + matrix.m12() ** 2) ** .5 or 1.
    scale_y = (matrix.m21() ** 2 + matrix.m22() ** 2) ** .5 or 1.
    dx, dy = 2 / scale_x, 2 / scale_y
    pen = QPen(option.palette.color(QPalette.Highlight))
    pen.setWidthF(painter._dpr)
    pen.setCosmetic(True)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawRect(bounds.adjusted(-dx, -dy, dx, dy))
    painter.restore()


@register_control(QStyle.CE_RubberBand)
def draw_rubber_band(style, option, painter, widget=None):
    """Paint the selection marquee with a translucent accent fill."""
    color = option.palette.color(QPalette.Highlight)
    fill = option.palette.color(QPalette.Highlight)
    fill.setAlphaF(.12)
    rect = QRectF(option.rect).adjusted(.5, .5, -.5, -.5)
    painter.save()
    painter.setPen(QPen(color))
    painter.setBrush(fill)
    painter.drawRect(rect)
    painter.restore()
