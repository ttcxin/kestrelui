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
    painter.setClipRect(option.rect, operation=Qt.IntersectClip)
    if widget._pixmap is not None:
        pixmap = widget._pixmap
        if not pixmap.isNull():
            if widget.hasScaledContents():
                painter.setRenderHint(painter.SmoothPixmapTransform)
                painter.drawPixmap(option.rect, pixmap)
            else:
                rect = style.alignedRect(option.direction, widget._effective_alignment(), widget._pixmap_size(), option.rect)
                if widget._qss_context is not None and widget._qss_rule().get("icon-size") is not None:
                    painter.drawPixmap(rect, pixmap)
                else:
                    painter.drawPixmap(rect.topLeft(), pixmap)
        return

    layout = widget._layout_for(option.rect.width())
    position = widget._text_position(option.rect, layout)
    palette = option.palette
    selections = []
    if widget.hasSelectedText() or widget._focused_link is not None:
        color = palette.color(QPalette.Highlight)
        rule = widget._qss_rule() if widget._qss_context is not None else None
        if rule is None or rule.get("selection-background-color") is None:
            color.setAlphaF(color.alphaF() * tokenColor("selection", _dark_palette(palette)).alphaF())
        if widget.hasSelectedText():
            ink = (palette.color(QPalette.HighlightedText).rgba()
                   if rule is not None and rule.get("selection-color") is not None else None)
            selections.append(Selection(*widget._selection, color.rgba(), ink))
        if widget._focused_link is not None:
            run = widget._links()[widget._focused_link]
            selections.append(Selection(run.start, run.end, color.rgba()))
    underlines = ()
    if widget._mnemonic_span and style.styleHint(QStyle.SH_UnderlineShortcut, option, widget):
        underlines = widget._mnemonic_span
    layout.draw(painter._canvas, position.x(), position.y(),
                palette.color(widget.foregroundRole()).rgba(), selections, underlines=underlines)
