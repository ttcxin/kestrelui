"""Kestrel input chrome, editable text, and spin button geometry."""

from functools import lru_cache

import skia

from kestrelui.core import QRect, QRectF, Qt
from kestrelui.gui import QColor, QPainter, QPalette, QPen
from kestrelui.gui.text import Selection
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_complex_control, register_primitive, register_sub_control
from ._base import CONTROL_HEIGHT, CONTROL_RADIUS, INPUT_PADDING, _dark_palette

SPIN_BUTTON_WIDTH = 20
SPIN_GLYPH_SIZE = 14
EDITOR_CONTENTS = QStyle.PE_CustomBase + 2


def blend(first, second, progress):
    """Interpolate two theme colors for a hover or press transition."""
    return QColor(*(round(a + (b - a) * progress)
                    for a, b in zip(first.getRgb(), second.getRgb())))


@lru_cache(maxsize=128)
def _panel_outline(x, y, width, height):
    rect = skia.Rect.MakeXYWH(x + .5, y + .5, width - 1., height - 1.)
    return skia.RRect.MakeRectXY(rect, min(CONTROL_RADIUS, (width - 1.) / 2),
                                min(CONTROL_RADIUS, (height - 1.) / 2))


@lru_cache(maxsize=128)
def _panel_paints(fill, border):
    from kestrelui.gui.painter import _DEFAULT_PEN, _solid_paint

    stroke = _DEFAULT_PEN._paint()
    stroke.setAntiAlias(True)
    stroke.setColor(border)
    return _solid_paint(fill, True, skia.BlendMode.kSrcOver, 1.), stroke


def _input_colors(style, widget, palette, enabled, focused, read_only, invalid, option=None):
    combo = option is not None
    button = combo and not option.editable
    if button:
        focused = focused and bool(option.state & QStyle.State_KeyboardFocusChange)
    fill_role = QPalette.Window if read_only else QPalette.Button if button else QPalette.Base
    fill = palette.color(fill_role)
    border = palette.color(QPalette.Mid)
    if enabled and not read_only:
        hover = style.hoverProgress(widget)
        if hover:
            border = blend(border, palette.color(QPalette.Dark), hover)
        if combo:
            dark = _dark_palette(palette)
            press = style.pressProgress(widget)
            if option.editable and widget is not None:
                press = max(press, style.pressProgress(type(widget).focusProxy(widget)))
            fill = blend(fill, tokenColor("hover", dark), hover)
            fill = blend(fill, tokenColor("pressed", dark), max(press, getattr(option, "popupOpen", False)))
    elif not enabled and button:
        fill, border = palette.color(QPalette.Window), tokenColor("divider", _dark_palette(palette))
    if invalid or focused:
        border = tokenColor("danger", _dark_palette(palette)) if invalid else palette.color(QPalette.Highlight)
    return fill, border


def _draw_panel(canvas, rect, fill, border):
    if rect.width() > 1 and rect.height() > 1:
        outline = _panel_outline(*rect.getRect())
        fill_paint, stroke_paint = _panel_paints(fill._skia(), border._skia())
        canvas.drawRRect(outline, fill_paint)
        canvas.drawRRect(outline, stroke_paint)


def draw_empty_editor(style, widget, canvas, dpr):
    """Paint the chrome of an empty unfocused editor using its current state."""
    if not widget._frame:
        return
    colors = _input_colors(style, widget, type(widget).palette(widget), type(widget).isEnabled(widget),
                           type(widget).hasFocus(widget), type(widget).isReadOnly(widget),
                           widget._invalid or bool(type(widget).property(widget, "invalid")))
    rect = type(widget).rect(widget)
    if dpr == 1.:
        _draw_panel(canvas, rect, *colors)
    else:
        saved = canvas.save()
        try:
            canvas.scale(dpr, dpr)
            _draw_panel(canvas, rect, *colors)
        finally:
            canvas.restoreToCount(saved)


def panel(style, option, painter, widget, *, combo=False):
    """Paint the input fill and outline to the full widget bounds."""
    rect = option.rect
    if rect.isEmpty():
        return
    state = int(option.state)
    fill, border = _input_colors(
        style, widget, option.palette, bool(state & int(QStyle.State_Enabled)),
        bool(state & int(QStyle.State_HasFocus)), bool(state & int(QStyle.State_ReadOnly)),
        getattr(option, "invalid", False), option if combo else None,
    )
    if (type(painter) is QPainter and painter.isActive() and painter._custom_engine is None
            and painter.opacity() == 1. and painter.compositionMode() == QPainter.CompositionMode_SourceOver):
        _draw_panel(painter._canvas, rect, fill, border)
        return
    painter.save()
    try:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(fill)
        painter.setPen(QPen(border, 1))
        painter.drawRoundedRect(QRectF(rect).adjusted(.5, .5, -.5, -.5), CONTROL_RADIUS, CONTROL_RADIUS)
    finally:
        painter.restore()


@register_primitive(QStyle.PE_PanelLineEdit)
def _lineedit_panel(style, option, painter, widget):
    panel(style, option, painter, widget)


def clear_rect(editor):
    """Return the clear-button hit area while the affordance is visible."""
    if not type(editor).isClearButtonEnabled(editor) or editor.isReadOnly() or not editor.isEnabled() or not editor._buffer:
        return QRect()
    rect = editor.contentsRect()
    button = QRect(rect.right() - 27, rect.y(), 22, rect.height())
    return QStyle.visualRect(editor.layoutDirection(), rect, button)


def editor_rect(editor):
    """Return the single-line text viewport, excluding the clear button."""
    # Include the caret pixel at the right edge of the text viewport.
    rect = type(editor).contentsRect(editor)
    if editor._qss_context is None or not editor._qss_rule().box:
        rect.adjust(INPUT_PADDING, 4, 1 - INPUT_PADDING, -4)
    if not clear_rect(editor).isEmpty():
        if editor.layoutDirection() == Qt.RightToLeft:
            rect.adjust(19, 0, 0, 0)
        else:
            rect.adjust(0, 0, -19, 0)
    return rect


@register_primitive(EDITOR_CONTENTS)
def _paint_editor(style, option, painter, editor):
    """Paint shaped text, selection, placeholder, preedit and caret."""
    from kestrelui.gui.text import LayoutOptions, TextDirection, TextLayout

    if not (editor._buffer or editor._preedit or editor._caret_on or type(editor).placeholderText(editor)):
        editor._scroll = 0.
        return
    layout, area, x, y, caret, height = editor._placement()
    palette = option.palette
    color = palette.color(QPalette.Text)
    painter.save()
    try:
        painter.setClipRect(area)
        if not editor._buffer and not editor._preedit and type(editor).placeholderText(editor):
            placeholder = TextLayout(
                type(editor).placeholderText(editor), type(editor).font(editor)._spec(),
                LayoutOptions(width=max(0, area.width()), direction=TextDirection.Auto, elide="right", max_lines=1))
            alignment = QStyle.visualAlignment(type(editor).layoutDirection(editor), editor._effective_alignment())
            extra = max(0, area.width() - placeholder.width - 1)
            offset = extra / 2 if alignment & Qt.AlignHCenter else extra if alignment & Qt.AlignRight else 0
            placeholder.draw(painter._canvas, area.x() + offset, y, palette.color(QPalette.PlaceholderText)._skia())
        else:
            selections = ()
            if layout.preeditCursor is None and type(editor).hasSelectedText(editor) and type(editor).echoMode(editor) != editor.NoEcho:
                selection = palette.color(QPalette.Highlight)
                rule = editor._qss_rule() if editor._qss_context is not None else None
                if rule is None or rule.get("selection-background-color") is None:
                    selection.setAlphaF(tokenColor("selection", _dark_palette(palette)).alphaF())
                ink = (palette.color(QPalette.HighlightedText).rgba()
                       if rule is not None and rule.get("selection-color") is not None else None)
                selections = (Selection(type(editor).selectionStart(editor), type(editor).selectionEnd(editor), selection.rgba(), ink),)
            layout.draw(painter._canvas, x, y, color._skia(), selections=selections)
        if editor._caret_on and (not editor._preedit or editor._preedit_caret):
            painter.fillRect(QRect(round(x + caret), round(y), 1, round(height)), color)
    finally:
        painter.restore()
    button = clear_rect(editor)
    if not button.isEmpty() and hasattr(style, "drawGlyph"):
        glyph = QRect(button.center().x() - 7, button.center().y() - 7, 16, 16)
        style.drawGlyph("clear", painter, glyph, palette, palette.color(QPalette.PlaceholderText))


@register_sub_control(QStyle.CC_SpinBox)
def _spin_rect(style, option, part, widget):
    rect = option.rect
    if part == QStyle.SC_SpinBoxFrame:
        return rect
    show = option.buttonSymbols != 2
    if part == QStyle.SC_SpinBoxEditField:
        logical = rect.adjusted(0, 0, -SPIN_BUTTON_WIDTH if show else 0, 0)
    elif show and part in (QStyle.SC_SpinBoxUp, QStyle.SC_SpinBoxDown):
        half = rect.height() // 2
        logical = QRect(rect.right() - SPIN_BUTTON_WIDTH + 1, rect.y(), SPIN_BUTTON_WIDTH, half)
        if part == QStyle.SC_SpinBoxDown:
            logical.adjust(0, half, 0, rect.height() - half)
    else:
        return QRect()
    return QStyle.visualRect(option.direction, rect, logical)


@register_complex_control(QStyle.CC_SpinBox)
def _spinbox(style, option, painter, widget):
    if option.frame:
        panel(style, option, painter, widget)
    enabled = bool(option.state & QStyle.State_Enabled) and not option.state & QStyle.State_ReadOnly
    for part, name, flag in ((QStyle.SC_SpinBoxUp, "up", 1), (QStyle.SC_SpinBoxDown, "down", 2)):
        rect = _spin_rect(style, option, part, widget)
        if not rect.isEmpty():
            spin_button(style, option, painter, widget, rect, name, enabled and option.stepEnabled & flag,
                        bool(option.activeSubControls & part), getattr(option, "pressedSubControl", None) == part)


def spin_button(style, option, painter, widget, rect, name, active, hovered, pressed,
                *, surface=True, draw_arrow=True):
    """Paint a stepper half using Kestrel's hover and press treatment."""
    palette = option.palette
    dark = _dark_palette(palette)
    ink = palette.color(QPalette.PlaceholderText) if active else tokenColor("text-disabled", dark)
    if active and hovered:
        hover = style.hoverProgress(widget)
        press = style.pressProgress(widget) if pressed else 0
        fill = blend(palette.color(QPalette.Base), tokenColor("hover", dark), hover)
        fill = blend(fill, tokenColor("pressed", dark), press)
        ink = blend(ink, palette.color(QPalette.Text), hover)
        if surface:
            top, bottom = (2, 1) if name == "up" else (1, 2)
            painter.save()
            try:
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(Qt.NoPen)
                painter.setBrush(fill)
                painter.drawRoundedRect(rect.adjusted(2, top, -2, -bottom), 4, 4)
            finally:
                painter.restore()
    if draw_arrow:
        size = SPIN_GLYPH_SIZE
        glyph_rect = QRectF(rect.x() + (rect.width() - size) / 2,
                            rect.y() + (rect.height() - size) / 2, size, size)
        style.drawGlyph("spin-" + name, painter, glyph_rect, palette, ink)
