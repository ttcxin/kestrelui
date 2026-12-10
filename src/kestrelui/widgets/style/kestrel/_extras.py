"""Kestrel rendering for file icons and the colour chooser."""

from kestrelui.core import QRectF, Qt
from kestrelui.gui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_primitive
from ._base import CONTROL_RADIUS, _dark_palette
from ._glyphs import draw_glyph


PE_ColorSquare = QStyle.PE_CustomBase + 50
PE_ColorSwatch = QStyle.PE_CustomBase + 51
PE_ColorSliderTrack = QStyle.PE_CustomBase + 52


@register_primitive(PE_ColorSliderTrack)
def _color_slider_track(style, option, painter, widget):
    rect = QRectF(option.rect)
    if rect.isEmpty():
        return
    path = QPainterPath()
    path.addRoundedRect(rect, 3, 3)
    start, end = rect.left(), rect.right()
    if option.upsideDown:
        start, end = end, start
    gradient = QLinearGradient(start, 0, end, 0)
    if option.colorTrack == "hue":
        for hue in (0, 60, 120, 180, 240, 300, 359):
            gradient.setColorAt(hue / 359, QColor.fromHsv(hue, 255, 255))
        painter.fillPath(path, gradient)
    else:
        dark = _dark_palette(option.palette)
        painter.save()
        painter.setClipPath(path, Qt.IntersectClip)
        painter.fillRect(rect, tokenColor("window", dark))
        divider = tokenColor("divider", dark)
        for row, y in enumerate(range(0, option.rect.height(), 4)):
            for x in range(4 * (row % 2), option.rect.width(), 8):
                painter.fillRect(QRectF(rect.x() + x, rect.y() + y, 4, 4), divider)
        transparent = QColor(option.trackColor)
        transparent.setAlpha(0)
        gradient.setColorAt(0, transparent)
        gradient.setColorAt(1, option.trackColor)
        painter.fillRect(rect, gradient)
        painter.restore()


def file_glyph_icon(name, palette):
    """Rasterize a Kestrel file glyph into a copyable, high-DPI QIcon."""
    icon = QIcon()
    for mode, group in ((QIcon.Normal, QPalette.Active), (QIcon.Disabled, QPalette.Disabled)):
        foreground = palette.color(group, QPalette.Text)
        for size in (16, 24, 32):
            for dpr in (1, 2):
                image = QPixmap(size * dpr, size * dpr)
                type(image).setDevicePixelRatio(image, dpr)
                type(image).fill(image, Qt.transparent)
                with QPainter(image) as painter:
                    draw_glyph(name, painter, QRectF(0, 0, size, size), palette, foreground)
                icon.addPixmap(image, mode)
    return icon


@register_primitive(PE_ColorSquare)
def paint_color_square(style, option, painter, widget):
    """Draw the HSV square and a two-tone marker visible over any colour."""
    hue, saturation, value = option.hsv
    rect = QRectF(option.rect)
    saturation_gradient = QLinearGradient(0, 0, rect.width(), 0)
    saturation_gradient.setColorAt(0, QColor("white"))
    saturation_gradient.setColorAt(1, QColor.fromHsv(hue, 255, 255))
    value_gradient = QLinearGradient(0, 0, 0, rect.height())
    value_gradient.setColorAt(0, QColor(0, 0, 0, 0))
    value_gradient.setColorAt(1, QColor("black"))
    x = saturation * max(0, rect.width() - 1) / 255
    y = (255 - value) * max(0, rect.height() - 1) / 255
    painter.fillRect(rect, saturation_gradient)
    painter.fillRect(rect, value_gradient)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor("black"), 3))
    painter.drawEllipse(QRectF(x - 5, y - 5, 10, 10))
    painter.setPen(QPen(QColor("white"), 1.5))
    painter.drawEllipse(QRectF(x - 5, y - 5, 10, 10))

@register_primitive(PE_ColorSwatch)
def paint_swatch(style, option, painter, widget):
    """Draw a colour sample over a checkerboard with Kestrel control chrome."""
    rect = QRectF(option.rect).adjusted(.5, .5, -.5, -.5)
    palette = option.palette
    color = option.color
    state = QStyle.State_MouseOver | QStyle.State_HasFocus | QStyle.State_Sunken
    focused = bool(option.state & state) and bool(option.state & QStyle.State_Enabled)
    path = QPainterPath()
    path.addRoundedRect(rect, CONTROL_RADIUS, CONTROL_RADIUS)
    painter.setRenderHint(QPainter.Antialiasing)
    if color.isValid():
        painter.save()
        painter.setClipPath(path)
        if color.alpha() < 255:
            painter.fillRect(rect, QColor("#ffffff"))
            for y in range(0, option.rect.height(), 6):
                for x in range((y // 6 % 2) * 6, option.rect.width(), 12):
                    painter.fillRect(QRectF(x, y, 6, 6), QColor("#bfbfbf"))
        painter.fillRect(rect, color)
        painter.restore()
    else:
        painter.fillPath(path, palette.color(QPalette.Base))
    color = palette.color(QPalette.Highlight if focused else QPalette.Mid)
    painter.setPen(QPen(color, 1))
    painter.setBrush(Qt.NoBrush)
    painter.drawPath(path)
