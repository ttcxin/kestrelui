"""Kestrel geometry and painting for push, tool, check, and radio buttons."""

from functools import lru_cache
from math import hypot

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QEasingCurve, QRect, QRectF, QSize, Qt, QVariantAnimation
from kestrelui.core import animation as _animation
from kestrelui.gui import QColor, QIcon, QPainterPath, QPalette, QPen
from kestrelui.gui.glyphs import GLYPHS
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from ..option import QStyleOptionButton
from . import (register_complex_control, register_contents, register_control,
               register_primitive, register_style_hint, register_sub_element)
from ._base import (CONTROL_HEIGHT, CONTROL_RADIUS, MINIMUM_HIT_SIZE, SMALL_ICON_SIZE,
                    _dark_palette, elided_mnemonic, mnemonic_flags)

_ICON_GAP = 6
_CHOICE_GAP = 8
_MENU_WIDTH = 10
_MENU_SPACE = 24
_ARROWS = {Qt.UpArrow: "arrow-up", Qt.DownArrow: "arrow-down",
           Qt.LeftArrow: "arrow-left", Qt.RightArrow: "arrow-right"}


def _blend(first, second, amount):
    if amount <= 0:
        return first
    if amount >= 1:
        return second
    return QColor(*(round(a + (b - a) * amount)
                    for a, b in zip(first.getRgb(), second.getRgb())))


def _accent_soft(palette, base, dark):
    return _blend(base, palette.color(QPalette.Highlight), tokenColor("accent-soft", dark).alphaF())


def _shape(painter, rect, radius, fill, border=None):
    painter.setPen(Qt.NoPen if border is None else QPen(border, 1))
    painter.setBrush(Qt.NoBrush if fill is None else fill)
    if border is not None:
        rect = QRectF(rect).adjusted(.5, .5, -.5, -.5)
        radius -= .5
    painter.drawRoundedRect(rect, radius, radius)


def _transition(widget, name, on, duration):
    if not _animation._animations_enabled or widget is None or not type(widget).isVisible(widget) or not widget._kestrel_app.isEffectEnabled(Qt.UI_General):
        return float(on)
    transitions = getattr(widget, "_kestrel_button_transitions", None)
    if transitions is None:
        transitions = widget._kestrel_button_transitions = {}
    if name not in transitions:
        transitions[name] = float(on)
        return float(on)
    animation = transitions[name]
    if isinstance(animation, float):
        if animation == on:
            return animation
        start = animation
        animation = transitions[name] = QVariantAnimation(widget)
        animation.setDuration(duration)
        animation.setEasingCurve(QEasingCurve.OutCubic)
        animation.valueChanged.connect(lambda _value: widget._request_update())
    elif animation.endValue() == float(on):
        return animation.currentValue()
    else:
        start = animation.currentValue()
        animation.stop()
    animation.setStartValue(start)
    animation.setEndValue(float(on))
    animation.start()
    return animation.currentValue()


def _motion(style, option, widget):
    over = bool(option.state & QStyle.State_MouseOver)
    down = bool(option.state & QStyle.State_Sunken)
    if not _animation._animations_enabled or widget is None or not widget._kestrel_app.isEffectEnabled(Qt.UI_General):
        return float(over), float(down)
    return style.hoverProgress(widget), _transition(widget, "press", down, 120)


def _measure(option, text):
    return option.fontMetrics.size(Qt.TextHideMnemonic, text) if text else QSize(0, 0)


def _icon_size(option):
    return option.iconSize if not option.icon.isNull() else QSize(0, 0)


def _content_size(option, text, icon, stacked):
    label = _measure(option, text)
    gap = _ICON_GAP if text and not icon.isEmpty() else 0
    if stacked:
        return QSize(max(label.width(), icon.width()), label.height() + gap + icon.height())
    return QSize(label.width() + gap + icon.width(), max(label.height(), icon.height()))


def _tool_content(option):
    mode = option.toolButtonStyle
    text = "" if mode == Qt.ToolButtonIconOnly else option.text
    arrow = _ARROWS.get(option.arrowType)
    if mode == Qt.ToolButtonTextOnly:
        return text, QSize(0, 0), None, False
    icon = option.iconSize if arrow else _icon_size(option)
    return text, icon, arrow, mode == Qt.ToolButtonTextUnderIcon


@register_style_hint(QStyle.SH_ToolButtonStyle)
def _tool_style(style, option, widget, return_data):
    return Qt.ToolButtonIconOnly


@register_contents(QStyle.CT_PushButton)
def _push_size(style, option, size, widget):
    content = _content_size(option, option.text, _icon_size(option), False)
    menu = _MENU_SPACE if option.features & QStyleOptionButton.HasMenu else 0
    padding = _virtual(style, "pixelMetric")(QStyle.PM_ButtonMargin, option, widget)
    return QSize(max(64 if option.text else CONTROL_HEIGHT, content.width() + 2 * padding + menu),
                 max(CONTROL_HEIGHT, content.height() + 4))


@register_contents(QStyle.CT_ToolButton)
def _tool_size(style, option, size, widget):
    text, icon, _, stacked = _tool_content(option)
    content = _content_size(option, text, icon, stacked)
    menu = 14 if option.features & option.ToolButtonFeature.HasMenu else 0
    return QSize(max(CONTROL_HEIGHT, content.width() + 12 + menu),
                 max(CONTROL_HEIGHT, content.height() + 10))


@register_contents(QStyle.CT_CheckBox)
@register_contents(QStyle.CT_RadioButton)
def _choice_size(style, option, size, widget):
    content = _content_size(option, option.text, _icon_size(option), False)
    width = SMALL_ICON_SIZE
    if content.width():
        width += _CHOICE_GAP + content.width()
    return QSize(max(MINIMUM_HIT_SIZE, width), max(CONTROL_HEIGHT, content.height()))


def _label(style, option, painter, widget, rect, color, text, *, align=Qt.AlignCenter):
    if not text or rect.isEmpty():
        return
    has_mnemonic = "&" in text
    flags = mnemonic_flags(style, option, widget, text) if has_mnemonic else Qt.TextHideMnemonic
    width = (_measure(option, text).width() if has_mnemonic
             else option.fontMetrics.horizontalAdvance(text))
    if width > rect.width():
        text = elided_mnemonic(text, painter.font(), option.fontMetrics, Qt.ElideRight, rect.width(), flags)
    painter.setPen(color)
    painter.drawText(rect, int(align) | int(flags), text)


def _center(rect, width, height):
    return QRect(rect.x() + (rect.width() - width) // 2,
                 rect.y() + (rect.height() - height) // 2, width, height)


def _paint_icon(style, option, painter, icon_rect, color, arrow, tint):
    if arrow:
        part = getattr(option, "_qss_arrow", None)
        if part is not None:
            from ._qss_parts import glyph

            glyph(style, painter, option.styleObject, part, icon_rect, arrow, option.palette, color)
        else:
            style.drawGlyph(arrow, painter, icon_rect, option.palette, color)
        return
    mode = QIcon.Normal if option.state & QStyle.State_Enabled else QIcon.Disabled
    state = QIcon.On if option.state & QStyle.State_On else QIcon.Off
    pixmap = option.icon.pixmap(icon_rect.size(), mode=mode, state=state,
                                devicePixelRatio=option.styleObject.devicePixelRatio()
                                if option.styleObject is not None else 1)
    if pixmap.isNull():
        return
    dpr = pixmap.devicePixelRatio()
    if tint:
        from kestrelui.gui import QPainter
        with QPainter(pixmap) as icon_painter:
            icon_painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
            icon_painter.fillRect(QRectF(0, 0, pixmap.width() / dpr, pixmap.height() / dpr), color)
    widget = option.styleObject
    styled = widget is not None and widget._qss_context is not None
    if styled:
        size = pixmap.size().scaled(icon_rect.size(), Qt.KeepAspectRatio)
        target = _center(icon_rect, size.width(), size.height())
    else:
        target = _center(icon_rect, round(pixmap.width() / dpr), round(pixmap.height() / dpr))
    if dpr != painter.device().devicePixelRatio() or styled:
        option.icon._paint_pixmap(painter, target, pixmap)
    else:
        painter.drawPixmap(target, pixmap)


def _draw_content(style, option, painter, widget, rect, color, text, icon,
                  *, stacked=False, arrow=None, tint=False, leading=False):
    if icon.isEmpty():
        alignment = (Qt.AlignRight if option.direction == Qt.RightToLeft else Qt.AlignLeft) if leading else Qt.AlignHCenter
        _label(style, option, painter, widget, rect, color, text, align=alignment | Qt.AlignVCenter)
        return
    if not text:
        _paint_icon(style, option, painter, _center(rect, icon.width(), icon.height()), color, arrow, tint)
        return
    label = _measure(option, text)
    if stacked:
        icon_rect = _center(rect.adjusted(0, 0, 0, -label.height() - _ICON_GAP), icon.width(), icon.height())
        text_rect = rect.adjusted(0, icon_rect.y() + icon_rect.height() + _ICON_GAP - rect.y(), 0, 0)
    else:
        width = min(rect.width(), label.width() + icon.width() + _ICON_GAP)
        content = QRect(rect.x() if leading else rect.x() + (rect.width() - width) // 2,
                        rect.y(), width, rect.height())
        if leading:
            content = style.visualRect(option.direction, rect, content)
        icon_rect = QRect(content.x(), rect.y() + (rect.height() - icon.height()) // 2,
                          icon.width(), icon.height())
        text_rect = content.adjusted(icon.width() + _ICON_GAP, 0, 0, 0)
        icon_rect = style.visualRect(option.direction, content, icon_rect)
        text_rect = style.visualRect(option.direction, content, text_rect)
    _paint_icon(style, option, painter, icon_rect, color, arrow, tint)
    _label(style, option, painter, widget, text_rect, color, text)


def _push_chrome(style, option, widget):
    p = option.palette
    if not option.state & QStyle.State_Enabled:
        return p.color(QPalette.Window), tokenColor("divider", _dark_palette(p)), p.color(QPalette.ButtonText)
    hover, press = _motion(style, option, widget)
    if option.features & QStyleOptionButton.DefaultButton:
        accent = p.color(QPalette.Highlight)
        if not hover and not press:
            return accent, None, p.color(QPalette.HighlightedText)
        dark = _dark_palette(p)
        fill = _blend(accent, tokenColor("accent-hover", dark), hover)
        return _blend(fill, tokenColor("accent-pressed", dark), press), None, p.color(QPalette.HighlightedText)
    surface = p.color(QPalette.Button)
    checked = _transition(widget, "checked", bool(option.state & QStyle.State_On), 120)
    flat = bool(option.features & QStyleOptionButton.Flat)
    if not (hover or press or checked):
        return (None if flat else surface, None if flat else p.color(QPalette.Mid),
                p.color(QPalette.ButtonText))
    dark = _dark_palette(p)
    rest = p.color(QPalette.Window) if flat else surface
    fill = _blend(rest, tokenColor("hover", dark), hover)
    fill = _blend(fill, tokenColor("pressed", dark), press)
    if checked:
        fill = _blend(fill, _accent_soft(p, surface, dark), checked * (1 - .35 * press))
    border = _blend(p.color(QPalette.Mid), p.color(QPalette.Dark), hover)
    if checked:
        border = _blend(border, p.color(QPalette.Highlight), checked)
    return fill, border if not flat or checked else None, p.color(QPalette.ButtonText)


@register_control(QStyle.CE_PushButton)
def _push(style, option, painter, widget):
    rect = option.rect
    fill, border, text_color = _push_chrome(style, option, widget)
    painter.setRenderHint(painter.Antialiasing)
    if fill is not None:
        _shape(painter, rect, CONTROL_RADIUS, fill, border)
    padding = _virtual(style, "pixelMetric")(QStyle.PM_ButtonMargin, option, widget)
    content = option.rect.adjusted(padding, 0, -padding, 0)
    if option.features & QStyleOptionButton.HasMenu:
        slot = QRect(option.rect.right() - 8 - _MENU_WIDTH + 1, option.rect.y(),
                     _MENU_WIDTH, option.rect.height())
        style.drawGlyph("chevron-down", painter, style.visualRect(option.direction, option.rect, slot),
                        option.palette, text_color)
        if option.direction == Qt.RightToLeft:
            content.adjust(_MENU_SPACE - 6, 0, 0, 0)
        else:
            content.adjust(0, 0, -_MENU_SPACE + 6, 0)
    _draw_content(style, option, painter, widget, content, text_color, option.text, _icon_size(option))


def _tool_chrome(style, option, painter, widget):
    dark = _dark_palette(option.palette)
    p = option.palette
    enabled = bool(option.state & QStyle.State_Enabled)
    hover, press = _motion(style, option, widget) if enabled else (0, 0)
    checked = _transition(widget, "checked", bool(option.state & QStyle.State_On), 120) if enabled else 0
    rect = option.rect
    painter.setRenderHint(painter.Antialiasing)
    if hover or press or checked:
        fill = p.color(QPalette.Highlight)
        fill.setAlphaF(fill.alphaF() * tokenColor("accent-soft", dark).alphaF() * checked)
        fill = _blend(fill, tokenColor("hover", dark), hover)
        fill = _blend(fill, tokenColor("pressed", dark), press)
        _shape(painter, rect, CONTROL_RADIUS, fill)
    return p, _blend(p.color(QPalette.ButtonText), p.color(QPalette.Highlight), checked), bool(checked)


@register_complex_control(QStyle.CC_ToolButton)
def _tool(style, option, painter, widget):
    p, color, checked = _tool_chrome(style, option, painter, widget)
    rect = option.rect
    text, icon, arrow, stacked = _tool_content(option)
    content = option.rect.adjusted(6, 0, -6, 0)
    if option.features & option.ToolButtonFeature.HasMenu:
        slot = QRect(rect.right() - 11, rect.y(), 10, rect.height())
        style.drawGlyph("chevron-down", painter, type(style).visualRect(option.direction, option.rect, slot), p, color)
        if option.direction == Qt.RightToLeft:
            content.adjust(12, 0, 0, 0)
        else:
            content.adjust(0, 0, -12, 0)
    _draw_content(style, option, painter, widget, content, color, text, icon,
                  stacked=stacked, arrow=arrow, tint=bool(checked))


@register_sub_element(QStyle.SE_CheckBoxIndicator)
@register_sub_element(QStyle.SE_RadioButtonIndicator)
def _indicator(style, option, widget):
    rect = option.rect
    logical = QRect(rect.x(), rect.y() + (rect.height() - SMALL_ICON_SIZE) // 2,
                    SMALL_ICON_SIZE, SMALL_ICON_SIZE)
    return type(style).visualRect(option.direction, rect, logical)


@register_sub_element(QStyle.SE_CheckBoxClickRect)
@register_sub_element(QStyle.SE_RadioButtonClickRect)
def _choice_hit(style, option, widget):
    size = _choice_size(style, option, QSize(), widget)
    rect = option.rect
    return type(style).visualRect(option.direction, rect,
                            QRect(rect.x(), rect.y(), min(rect.width(), size.width()), rect.height()))


@lru_cache(maxsize=64)
def _check_path(name, progress):
    coords = GLYPHS[name][0][1].replace("M", " ").replace("L", " ").split()
    points = tuple(zip(map(float, coords[::2]), map(float, coords[1::2])))
    lengths = [hypot(x2 - x1, y2 - y1) for (x1, y1), (x2, y2) in zip(points, points[1:])]
    mark = QPainterPath()
    mark.moveTo(*points[0])
    remaining = sum(lengths) * progress
    for ((x1, y1), (x2, y2)), length in zip(zip(points, points[1:]), lengths):
        factor = min(1, remaining / length)
        mark.lineTo(x1 + factor * (x2 - x1), y1 + factor * (y2 - y1))
        remaining -= length
        if remaining <= 0:
            break
    return mark


def _draw_choice_indicator(style, option, painter, widget, *, radio):
    p = option.palette
    dark = _dark_palette(p)
    enabled = bool(option.state & QStyle.State_Enabled)
    checked = bool(option.state & (QStyle.State_On | QStyle.State_NoChange))
    amount = _transition(widget, "checked", checked, 120)
    hover, press = _motion(style, option, widget) if enabled else (0, 0)
    if enabled and not radio:
        hover = _transition(widget, "indicator hover", bool(option.state & QStyle.State_MouseOver), 120)
    accent = p.color(QPalette.Highlight)
    if not enabled:
        accent = _blend(p.color(QPalette.Window), accent, .5)
    accent = _blend(accent, tokenColor("accent-pressed", dark), press * .35)
    border = _blend(p.color(QPalette.Dark), accent, hover)
    bg = p.color(QPalette.Base if enabled else QPalette.Window)
    if press and not radio:
        bg = _blend(bg, tokenColor("pressed", dark), press)
    on_accent = p.color(QPalette.HighlightedText)
    indicator = option.rect
    painter.setRenderHint(painter.Antialiasing)
    radius = SMALL_ICON_SIZE / 2 if radio else 4
    _shape(painter, indicator, radius, _blend(bg, accent, amount), _blend(border, accent, amount))
    if radio and amount:
        width = 6 * (.6 + .4 * amount)
        center = (indicator.x() + SMALL_ICON_SIZE / 2, indicator.y() + SMALL_ICON_SIZE / 2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(_blend(accent, on_accent, amount))
        painter.drawEllipse(QRectF(center[0] - width / 2, center[1] - width / 2, width, width))
    if not radio:
        progress = _transition(widget, "check mark", checked, 150)
        if progress:
            painter.save()
            painter.translate(indicator.x(), indicator.y())
            painter.setPen(QPen(on_accent, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(Qt.NoBrush)
            name = "indeterminate" if option.state & QStyle.State_NoChange else "check"
            painter.drawPath(_check_path(name, round(progress * 30) / 30))
            painter.restore()


@register_primitive(QStyle.PE_IndicatorCheckBox)
def _check_indicator(style, option, painter, widget):
    _draw_choice_indicator(style, option, painter, widget, radio=False)


def _draw_choice(style, option, painter, widget, *, radio):
    indicator = QStyleOptionButton(option)
    indicator.rect = _indicator(style, option, widget)
    if radio:
        _draw_choice_indicator(style, indicator, painter, widget, radio=True)
    else:
        _virtual(type(style).proxy(style), "drawPrimitive")(QStyle.PE_IndicatorCheckBox, indicator, painter, widget)
    gap = SMALL_ICON_SIZE + _CHOICE_GAP
    margins = (0, 0, -gap, 0) if option.direction == Qt.RightToLeft else (gap, 0, 0, 0)
    _draw_content(style, option, painter, widget, option.rect.adjusted(*margins),
                  option.palette.color(QPalette.WindowText), option.text, _icon_size(option), leading=True)


@register_control(QStyle.CE_CheckBox)
def _check(style, option, painter, widget):
    _draw_choice(style, option, painter, widget, radio=False)


@register_control(QStyle.CE_RadioButton)
def _radio(style, option, painter, widget):
    _draw_choice(style, option, painter, widget, radio=True)
