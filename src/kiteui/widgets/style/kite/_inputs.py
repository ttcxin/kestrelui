"""Kite input chrome, editable text, and spin button geometry."""

from kiteui.core import QRect, QRectF, Qt
from kiteui.gui import QColor, QPainter, QPalette, QPen
from kiteui.gui.text import Selection
from kiteui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_complex_control, register_primitive, register_sub_control
from ._base import CONTROL_HEIGHT, CONTROL_RADIUS, _dark_palette

RING_SPACE = 3
INPUT_PADDING = 8
SPIN_BUTTON_WIDTH = 20
SPIN_GLYPH_SIZE = 14
EDITOR_CONTENTS = QStyle.PE_CustomBase + 2


def panel_rect(rect):
    """Leave space inside the widget clip for the exterior focus ring."""
    return rect.adjusted(RING_SPACE, RING_SPACE, -RING_SPACE, -RING_SPACE)


def blend(first, second, progress):
    """Interpolate two theme colors for a hover or press transition."""
    return QColor(*(round(a + (b - a) * progress)
                    for a, b in zip(first.getRgb(), second.getRgb())))


def panel(style, option, painter, widget, *, combo=False):
    """Paint a rounded input or button with its outline and focus ring."""
    rect = panel_rect(option.rect)
    if rect.isEmpty():
        return
    palette = option.palette
    dark = _dark_palette(palette)
    enabled = bool(option.state & QStyle.State_Enabled)
    focused = bool(option.state & QStyle.State_HasFocus)
    read_only = bool(option.state & QStyle.State_ReadOnly)
    button = combo and not option.editable
    if button:
        focused = focused and bool(option.state & QStyle.State_KeyboardFocusChange)
    invalid = getattr(option, "invalid", False)
    fill_role = QPalette.Window if read_only else QPalette.Button if button else QPalette.Base
    fill = palette.color(fill_role)
    border = palette.color(QPalette.Mid)
    if enabled and not read_only:
        hover = style.hoverProgress(widget)
        border = blend(border, palette.color(QPalette.Dark), hover)
        if combo:
            press = style.pressProgress(widget)
            if option.editable and widget is not None:
                press = max(press, style.pressProgress(widget.focusProxy()))
            fill = blend(fill, tokenColor("hover", dark), hover)
            fill = blend(fill, tokenColor("pressed", dark), max(press, getattr(option, "popupOpen", False)))
    elif not enabled and button:
        fill, border = palette.color(QPalette.Window), tokenColor("divider", dark)
    if invalid or focused:
        border = tokenColor("danger", dark) if invalid else palette.color(QPalette.Highlight)
    painter.save()
    try:
        painter.setRenderHint(QPainter.Antialiasing)
        if focused:
            ring = QColor(border)
            ring.setAlphaF(.35 if invalid else tokenColor("focus-ring", dark).alphaF())
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(ring, 2))
            painter.drawRoundedRect(QRectF(rect).adjusted(-2, -2, 2, 2), CONTROL_RADIUS + 1, CONTROL_RADIUS + 1)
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
    if not editor.isClearButtonEnabled() or editor.isReadOnly() or not editor.isEnabled() or not editor._buffer:
        return QRect()
    rect = editor.contentsRect()
    button = QRect(rect.right() - 27, rect.y(), 22, rect.height())
    return QStyle.visualRect(editor.layoutDirection(), rect, button)


def editor_rect(editor):
    """Return the single-line text viewport, excluding the clear button."""
    # Include the caret pixel at the right edge of the text viewport.
    rect = editor.contentsRect().adjusted(INPUT_PADDING, 4, 1 - INPUT_PADDING, -4)
    if not clear_rect(editor).isEmpty():
        if editor.layoutDirection() == Qt.RightToLeft:
            rect.adjust(19, 0, 0, 0)
        else:
            rect.adjust(0, 0, -19, 0)
    return rect


@register_primitive(EDITOR_CONTENTS)
def _paint_editor(style, option, painter, editor):
    """Paint shaped text, selection, placeholder, preedit and caret."""
    from kiteui.gui.text import LayoutOptions, TextDirection, TextLayout

    layout, area, x, y, caret, height = editor._placement()
    palette = option.palette
    color = palette.color(QPalette.Text)
    painter.save()
    try:
        painter.setClipRect(area)
        if not editor._buffer and not editor._preedit and editor.placeholderText():
            placeholder = TextLayout(
                editor.placeholderText(), editor.font()._spec(),
                LayoutOptions(width=max(0, area.width()), direction=TextDirection.Auto, elide="right", max_lines=1))
            alignment = QStyle.visualAlignment(editor.layoutDirection(), editor.alignment())
            extra = max(0, area.width() - placeholder.width - 1)
            offset = extra / 2 if alignment & Qt.AlignHCenter else extra if alignment & Qt.AlignRight else 0
            placeholder.draw(painter._canvas, area.x() + offset, y, palette.color(QPalette.PlaceholderText)._skia())
        else:
            selections = ()
            if layout.preeditCursor is None and editor.hasSelectedText() and editor.echoMode() != editor.NoEcho:
                selection = palette.color(QPalette.Highlight)
                selection.setAlphaF(tokenColor("selection", _dark_palette(palette)).alphaF())
                selections = (Selection(editor.selectionStart(), editor.selectionEnd(), selection._skia()),)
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
        logical = rect.adjusted(0, 0, -(SPIN_BUTTON_WIDTH + RING_SPACE if show else 0), 0)
    elif show and part in (QStyle.SC_SpinBoxUp, QStyle.SC_SpinBoxDown):
        body = panel_rect(rect)
        half = body.height() // 2
        logical = QRect(body.right() - SPIN_BUTTON_WIDTH + 1, body.y(), SPIN_BUTTON_WIDTH, half)
        if part == QStyle.SC_SpinBoxDown:
            logical.adjust(0, half, 0, body.height() - half)
    else:
        return QRect()
    return QStyle.visualRect(option.direction, rect, logical)


@register_complex_control(QStyle.CC_SpinBox)
def _spinbox(style, option, painter, widget):
    if option.frame:
        panel(style, option, painter, widget)
    palette = option.palette
    dark = _dark_palette(palette)
    enabled = bool(option.state & QStyle.State_Enabled) and not option.state & QStyle.State_ReadOnly
    for part, glyph, flag in ((QStyle.SC_SpinBoxUp, "spin-up", 1), (QStyle.SC_SpinBoxDown, "spin-down", 2)):
        rect = _spin_rect(style, option, part, widget)
        if rect.isEmpty():
            continue
        active = enabled and option.stepEnabled & flag
        ink = palette.color(QPalette.PlaceholderText) if active else tokenColor("text-disabled", dark)
        if active and option.activeSubControls & part:
            hover = style.hoverProgress(widget)
            press = style.pressProgress(widget) if getattr(option, "pressedSubControl", None) == part else 0
            fill = blend(palette.color(QPalette.Base), tokenColor("hover", dark), hover)
            fill = blend(fill, tokenColor("pressed", dark), press)
            ink = blend(ink, palette.color(QPalette.Text), hover)
            top, bottom = (2, 1) if part == QStyle.SC_SpinBoxUp else (1, 2)
            painter.save()
            try:
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(Qt.NoPen)
                painter.setBrush(fill)
                painter.drawRoundedRect(rect.adjusted(2, top, -2, -bottom), 4, 4)
            finally:
                painter.restore()
        size = SPIN_GLYPH_SIZE
        glyph_rect = QRectF(rect.x() + (rect.width() - size) / 2,
                            rect.y() + (rect.height() - size) / 2, size, size)
        style.drawGlyph(glyph, painter, glyph_rect, palette, ink)
