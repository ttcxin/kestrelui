"""Kite rendering for label text, selection, and pixmaps."""

from kiteui.core import Qt
from kiteui.gui import QPalette
from kiteui.gui.text import Selection
from kiteui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_control
from ._base import _dark_palette

LABEL_CONTENTS = QStyle.CE_CustomBase + 1


@register_control(LABEL_CONTENTS)
def _label(style, option, painter, widget):
    if option.rect.isEmpty():
        return
    if option.state & QStyle.State_HasFocus and widget.textInteractionFlags():
        content_rect = option.rect
        option.rect = widget.rect()
        style.drawPrimitive(QStyle.PE_FrameFocusRect, option, painter, widget)
        option.rect = content_rect
    painter.setClipRect(option.rect, operation=Qt.IntersectClip)
    if widget._pixmap is not None:
        pixmap = widget._pixmap
        if not pixmap.isNull():
            if widget.hasScaledContents():
                painter.setRenderHint(painter.SmoothPixmapTransform)
                painter.drawPixmap(option.rect, pixmap)
            else:
                rect = style.alignedRect(option.direction, widget.alignment(), widget._pixmap_size(), option.rect)
                painter.drawPixmap(rect.topLeft(), pixmap)
        return

    elide = (not widget.wordWrap() and not widget._rich() and
             not widget.textInteractionFlags() & (Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard))
    layout = widget._layout_for(option.rect.width(), elide=elide)
    position = widget._text_position(option.rect, layout)
    palette = option.palette
    selections = []
    if widget.hasSelectedText() or widget._focused_link is not None:
        color = palette.color(QPalette.Highlight)
        color.setAlphaF(color.alphaF() * tokenColor("selection", _dark_palette(palette)).alphaF())
        if widget.hasSelectedText():
            selections.append(Selection(*widget._selection, color.rgba()))
        if widget._focused_link is not None:
            run = widget._links()[widget._focused_link]
            selections.append(Selection(run.start, run.end, color.rgba()))
    underlines = widget._mnemonic_span if style.styleHint(QStyle.SH_UnderlineShortcut, option, widget) else ()
    layout.draw(painter._canvas, position.x(), position.y(),
                palette.color(widget.foregroundRole()).rgba(), selections, underlines=underlines)
