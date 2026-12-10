"""Kestrel rendering for label text, selection, and pixmaps."""

import skia

from kestrelui.core._dispatch import _virtual
from kestrelui.core import Qt
from kestrelui.gui import QPalette
from kestrelui.gui.text import Selection
from kestrelui.gui.tokens import tokenColor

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

    draw_label_text(style, widget, painter._canvas, option.rect, option.palette, option=option)


def draw_label_text(style, widget, canvas, rect, palette, *, option=None, dpr=1.):
    """Draw label text inside its content rectangle."""
    if rect.isEmpty():
        return
    direct = option is None
    layout = widget._layout_for(rect.width())
    position = widget._text_position(rect, layout)
    selections = []
    if type(widget).hasSelectedText(widget) or widget._focused_link is not None:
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
    if widget._mnemonic_span:
        if option is None:
            from ..option import QStyleOption

            option = QStyleOption._from_widget(widget)
            option.rect = rect
        if _virtual(style, "styleHint")(QStyle.SH_UnderlineShortcut, option, widget):
            underlines = widget._mnemonic_span
    color = palette.color(type(widget).foregroundRole(widget)).rgba()
    if not direct:
        layout.draw(canvas, position.x(), position.y(), color, selections, underlines=underlines)
        return
    saved = canvas.save()
    try:
        if dpr != 1.:
            canvas.scale(dpr, dpr)
        canvas.clipRect(skia.Rect.MakeXYWH(*rect.getRect()))
        layout.draw(canvas, position.x(), position.y(), color, selections, underlines=underlines)
    finally:
        canvas.restoreToCount(saved)
