"""Sheet chrome and preview toolbar glyphs for Kestrel print widgets."""

import skia

from kestrelui.core import QRectF, Qt
from kestrelui.gui import QColor, QIcon, QPainter, QPalette, QPen, QPixmap
from kestrelui.gui.tokens import tokenColor

from ...widget import QWidget
from ..base import QStyle
from . import register_control
from ._base import _dark_palette
from ._glyphs import draw_glyph


# Private element IDs leave the public style enumeration independent of printing.
PREVIEW_BACKDROP = QStyle.CE_CustomBase + 0x80
PRINT_SHEET = PREVIEW_BACKDROP + 1


@register_control(PREVIEW_BACKDROP)
def _preview_backdrop(style, option, painter, widget):
    painter.fillRect(option.rect, option.palette.color(QPalette.Window).darker(108))


@register_control(PRINT_SHEET)
def _print_sheet(style, option, painter, widget):
    rect = QRectF(option.rect)
    painter.fillRect(rect, tokenColor("divider", _dark_palette(option.palette)))
    painter.fillRect(rect.adjusted(1, 1, -1, -1), QColor(Qt.white))


def draw_margins(painter, rect, palette):
    """Outline the printable area in the miniature sheet."""
    painter.setPen(QPen(palette.color(QPalette.Highlight), 1, Qt.DashLine))
    painter.setBrush(Qt.NoBrush)
    painter.drawRect(rect)


def replay_picture(painter, rect, picture):
    """Replay a sheet in point coordinates inside its one-pixel outline."""
    interior = QRectF(rect).adjusted(1, 1, -1, -1)
    if interior.isEmpty():
        return
    canvas = painter._canvas
    bounds = picture.cullRect()
    save = canvas.save()
    try:
        canvas.clipRect(skia.Rect.MakeXYWH(*interior.getRect()))
        canvas.translate(interior.x(), interior.y())
        canvas.scale(interior.width() / bounds.width(), interior.height() / bounds.height())
        canvas.drawPicture(picture)
    finally:
        canvas.restoreToCount(save)


def preview_icon(name, palette):
    """Build the toolbar's vector glyph at supported display scales."""
    icon = QIcon()
    for mode, group in ((QIcon.Normal, QPalette.Active), (QIcon.Disabled, QPalette.Disabled)):
        for dpr in (1, 2):
            pixmap = QPixmap(20 * dpr, 20 * dpr)
            pixmap.setDevicePixelRatio(dpr)
            pixmap.fill(Qt.transparent)
            with QPainter(pixmap) as painter:
                draw_glyph(name, painter, QRectF(0, 0, 20, 20), palette,
                           palette.color(group, QPalette.ButtonText))
            icon.addPixmap(pixmap, mode)
    return icon


class PreviewSeparator(QWidget):
    """Draw a 1-pixel divider between preview toolbar groups."""

    def __init__(self, parent):
        super().__init__(parent)
        type(self).setFixedSize(self, 1, 20)
        type(self).setAttribute(self, Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        """Paint the divider using the dialog's current palette."""
        palette = type(self).palette(self)
        with QPainter(self) as painter:
            painter.fillRect(type(self).rect(self), tokenColor("divider", _dark_palette(palette)))
