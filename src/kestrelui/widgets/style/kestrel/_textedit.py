"""Kestrel input chrome and viewport painting for text editors."""

from kestrelui.core._dispatch import _class_method
from kestrelui.core import QRectF, Qt
from kestrelui.gui import QBrush, QPainter, QPainterPath, QPalette, QPen, QTextFormat
from kestrelui.gui.text import Selection, TextLayout
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_focus_path, register_primitive
from ._base import CONTROL_RADIUS, _dark_palette, focus_ring_path
from ._inputs import blend

TEXT_EDIT_PANEL = QStyle.PE_CustomBase + 40
TEXT_EDIT_CONTENTS = QStyle.PE_CustomBase + 41


@register_focus_path(TEXT_EDIT_PANEL)
def _focus_path(style, option, editor):
    if not type(editor).frameWidth(editor):
        return QPainterPath()
    return focus_ring_path(option.rect, CONTROL_RADIUS)


@register_primitive(TEXT_EDIT_PANEL)
def _panel(style, option, painter, editor):
    palette = option.palette
    dark = _dark_palette(palette)
    readonly = type(editor).isReadOnly(editor)
    border = palette.color(QPalette.Mid)
    if not readonly and type(editor).isEnabled(editor):
        border = blend(border, palette.color(QPalette.Dark), style.hoverProgress(editor))
    if type(editor).hasFocus(editor):
        border = palette.color(QPalette.Highlight)
    if type(editor).property(editor, "invalid"):
        border = tokenColor("danger", dark)
    fill = palette.color(QPalette.Window if readonly else QPalette.Base)
    if not type(editor).frameWidth(editor):
        painter.fillRect(option.rect, fill)
        return
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(fill)
    painter.setPen(QPen(border, 1.))
    painter.drawRoundedRect(QRectF(option.rect).adjusted(.5, .5, -.5, -.5), CONTROL_RADIUS, CONTROL_RADIUS)


def _selection_rects(editor, record, geometry, x, y, palette, extras):
    start = editor._doc._positions.start(record.number)
    end = start + len(record.data.text)
    xoff, yoff = x + geometry.left, y + geometry.top
    selections = [(extra.cursor, extra.format.background(), bool(extra.format.property(QTextFormat.FullWidthSelection)))
                  for extra in extras if extra.cursor.document() is editor._doc]
    if (geometry.engine.preeditCursor is None and editor._cursor.hasSelection()
            and not editor._cursor.hasComplexSelection()):
        color = palette.color(QPalette.Highlight)
        rule = editor._qss_rule() if editor._qss_context is not None else None
        if rule is None or rule.get("selection-background-color") is None:
            color.setAlphaF(tokenColor("selection", _dark_palette(palette)).alphaF())
        selections.append((editor._cursor, QBrush(color), False))
    width = _class_method(type(editor).viewport(editor), "width")()
    for cursor, brush, full_width in selections:
        if brush.style() == Qt.NoBrush:
            continue
        low, high = cursor.selectionStart(), cursor.selectionEnd()
        if full_width and not cursor.hasSelection() and cursor.blockNumber() == record.number:
            line = cursor._line_hint
            if line is None:
                line = geometry.engine.lineForIndex(cursor.position() - start)
            rect = geometry.line_rect(min(line, len(geometry.lines) - 1))
            yield QRectF(0, y + rect.y(), width, rect.height()), brush
            continue
        if high <= start or low > end or high <= low:
            continue
        if full_width:
            first = geometry.engine.lineForIndex(max(0, low - start))
            last = geometry.engine.lineForIndex(min(end, high - 1) - start)
            yield QRectF(0, yoff + geometry.tops[first], width,
                         geometry.tops[last + 1] - geometry.tops[first]), brush
            continue
        for left, top, span, height in geometry.engine.selectionRects(max(0, low - start), min(end, high) - start):
            yield QRectF(xoff + left, yoff + top, span, height), brush
        if high > end and record.number + 1 < editor._doc.blockCount():
            caret_x, caret_y, _, caret_height = geometry.engine.cursorRect(end - start)
            direction = geometry.lines[-1].is_rtl
            yield QRectF(xoff + caret_x - (4 if direction else 0), yoff + caret_y, 4, caret_height), brush


@register_primitive(TEXT_EDIT_CONTENTS)
def _contents(style, option, painter, editor):
    document = type(editor).document(editor)
    area = option.rect
    palette = option.palette
    ink = palette.color(QPalette.Text)
    x = editor._horizontal_pad() - _class_method(type(editor).horizontalScrollBar(editor), "value")()
    editor._layout_blocks_last_paint = 0
    rule = editor._qss_rule() if editor._qss_context is not None else None
    viewport_rule = type(editor).viewport(editor)._qss_rule() if type(editor).viewport(editor)._qss_context is not None else None
    if type(editor).frameWidth(editor) and (rule is None or not rule.box):
        frame = type(editor).frameWidth(editor)
        inner = QRectF(type(editor).rect(editor)).adjusted(frame, frame, -frame, -frame).translated(
            -_class_method(type(editor).viewport(editor), "x")(), -_class_method(type(editor).viewport(editor), "y")())
        path = QPainterPath()
        path.addRoundedRect(inner, max(0, CONTROL_RADIUS - frame), max(0, CONTROL_RADIUS - frame))
        painter.setClipPath(path, Qt.IntersectClip)
    base = palette.brush(QPalette.Window if type(editor).isReadOnly(editor) else QPalette.Base)
    styled_background = (rule is not None and (rule.get("background-color") is not None
                                                or rule.get("background-image") is not None)
                         or viewport_rule is not None and viewport_rule.box)
    if not styled_background:
        painter.fillRect(area, palette.brush(QPalette.Window) if type(editor).backgroundVisible(editor) else base)
    if type(document).isEmpty(document) and not editor._preedit and type(editor).placeholderText(editor):
        options = document.defaultTextOption()._engine_options(editor._content_width, 1.12)
        placeholder = TextLayout(editor.placeholderText(), document.defaultFont()._spec(), options)
        placeholder.draw(painter._canvas, x, document.documentMargin(), palette.color(QPalette.PlaceholderText).rgba())
    editor._draw_structure(painter, palette, x)
    context = getattr(option, "_editor_paint_context", None)
    extras = context.selections if context is not None else editor._extra
    for record, geom, y in editor._visible_rows(composing=True):
        editor._layout_blocks_last_paint += 1
        overlays = _selection_rects(editor, record, geom, x, y, palette, extras)
        underline = ()
        if geom.engine.preeditCursor is not None:
            first = editor._cursor.positionInBlock()
            underline = ((first, first + len(editor._preedit)),)
        if type(editor).backgroundVisible(editor) and not document._container_count and not styled_background:
            painter.fillRect(QRectF(0., y if record.number else 0., area.width(),
                                   geom.height + (y if not record.number else 0.)), base)
        foregrounds = []
        if rule is not None and rule.get("selection-color") is not None and editor._cursor.hasSelection():
            start = document._positions.start(record.number)
            stop = start + len(record.data.text)
            low = max(start, editor._cursor.selectionStart())
            high = min(stop, editor._cursor.selectionEnd())
            if high > low:
                foregrounds.append(Selection(low - start, high - start, 0, palette.color(QPalette.HighlightedText).rgba()))
        if extras:
            start = document._positions.start(record.number)
            stop = start + len(record.data.text)
            for selection in extras:
                cursor, fmt = selection.cursor, selection.format
                if cursor.document() is not document or not fmt.hasProperty(QTextFormat.ForegroundBrush):
                    continue
                low, high = max(start, cursor.selectionStart()), min(stop, cursor.selectionEnd())
                if high > low:
                    foregrounds.append(Selection(low - start, high - start, 0, fmt.foreground().color().rgba()))
        geom.draw(painter, x, y, ink.rgba(), underlines=underline, overlays=overlays, foregrounds=foregrounds)
    if editor._cursor_width and editor._caret_on and (not editor._preedit or editor._preedit_caret):
        cursor = editor._cursor
        if context is not None and context.cursorPosition < 0:
            return
        if context is not None and context.cursorPosition != cursor.position():
            cursor = type(cursor)(editor._doc)
            cursor.setPosition(min(context.cursorPosition, editor._doc.characterCount() - 1))
        caret = editor._caret_geometry(cursor)
        dpr = type(editor).devicePixelRatioF(editor)
        left = min(area.right() + 1 - 1., max(0., round(caret.x() * dpr) / dpr))
        top = round(caret.y() * dpr) / dpr
        height = round(caret.height() * dpr) / dpr
        if caret.right() >= 0 and caret.left() <= area.width() and caret.bottom() >= 0 and caret.top() <= area.height():
            painter.fillRect(QRectF(left, top, caret.width(), height), ink)
