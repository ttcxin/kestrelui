"""Base Kite constants, window backgrounds, and focus outlines."""

from kiteui.core import QEvent, QRectF, Qt
from kiteui.gui import QPalette, QPen
from kiteui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_pixel_metric, register_primitive, register_style_hint

CONTROL_HEIGHT = 32
COMPACT_HEIGHT = 26
BUTTON_PADDING = 14
INPUT_PADDING = 10
CONTROL_RADIUS = 6
FRAME_RADIUS = 6
FRAME_WIDTH = 1
FOCUS_WIDTH = 2
FOCUS_OFFSET = 1
LAYOUT_MARGIN = 16
LAYOUT_SPACING = 8
SMALL_ICON_SIZE = 16
TOOLBAR_ICON_SIZE = 20
LARGE_ICON_SIZE = 32
MINIMUM_HIT_SIZE = 24

_METRIC_VALUES = {
    QStyle.PM_DefaultFrameWidth: FRAME_WIDTH,
    QStyle.PM_SpinBoxFrameWidth: FRAME_WIDTH,
    QStyle.PM_ComboBoxFrameWidth: FRAME_WIDTH,
    QStyle.PM_ButtonMargin: BUTTON_PADDING,
    QStyle.PM_LayoutLeftMargin: LAYOUT_MARGIN,
    QStyle.PM_LayoutTopMargin: LAYOUT_MARGIN,
    QStyle.PM_LayoutRightMargin: LAYOUT_MARGIN,
    QStyle.PM_LayoutBottomMargin: LAYOUT_MARGIN,
    QStyle.PM_LayoutHorizontalSpacing: LAYOUT_SPACING,
    QStyle.PM_LayoutVerticalSpacing: LAYOUT_SPACING,
    QStyle.PM_SmallIconSize: SMALL_ICON_SIZE,
    QStyle.PM_ButtonIconSize: SMALL_ICON_SIZE,
    QStyle.PM_TabBarIconSize: SMALL_ICON_SIZE,
    QStyle.PM_ToolBarIconSize: TOOLBAR_ICON_SIZE,
    QStyle.PM_LargeIconSize: LARGE_ICON_SIZE,
    QStyle.PM_MessageBoxIconSize: LARGE_ICON_SIZE,
    QStyle.PM_FocusFrameHMargin: FOCUS_OFFSET,
    QStyle.PM_FocusFrameVMargin: FOCUS_OFFSET,
    QStyle.PM_IndicatorWidth: SMALL_ICON_SIZE,
    QStyle.PM_IndicatorHeight: SMALL_ICON_SIZE,
    QStyle.PM_ExclusiveIndicatorWidth: SMALL_ICON_SIZE,
    QStyle.PM_ExclusiveIndicatorHeight: SMALL_ICON_SIZE,
    QStyle.PM_CheckBoxLabelSpacing: LAYOUT_SPACING,
    QStyle.PM_RadioButtonLabelSpacing: LAYOUT_SPACING,
}


def _constant(value):
    def handler(*args):
        return value
    return handler


for _metric, _value in _METRIC_VALUES.items():
    register_pixel_metric(_metric)(_constant(_value))

for _hint, _value in (
    (QStyle.SH_Button_FocusPolicy, Qt.StrongFocus),
    (QStyle.SH_TabBar_SelectMouseType, QEvent.MouseButtonPress),
    (QStyle.SH_UnderlineShortcut, True),
    (QStyle.SH_ScrollBar_Transient, True),
):
    register_style_hint(_hint)(_constant(_value))


def _dark_palette(palette):
    return palette.color(QPalette.Window).lightness() < 128


@register_primitive(QStyle.PE_Widget)
def _window_background(style, option, painter, widget):
    painter.fillRect(option.rect, option.palette.brush(QPalette.Window))


@register_primitive(QStyle.PE_FrameFocusRect)
def _focus_outline(style, option, painter, widget):
    rect = QRectF(option.rect).adjusted(FOCUS_WIDTH / 2, FOCUS_WIDTH / 2,
                                        -FOCUS_WIDTH / 2, -FOCUS_WIDTH / 2)
    if rect.isEmpty():
        return
    palette = option.palette
    dark = _dark_palette(palette)
    color = palette.color(QPalette.Highlight)
    color.setAlphaF(color.alphaF() * tokenColor("focus-ring", dark).alphaF())
    painter.save()
    try:
        painter.setRenderHint(painter.Antialiasing)
        painter.setPen(QPen(color, FOCUS_WIDTH))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(rect, CONTROL_RADIUS + FOCUS_OFFSET, CONTROL_RADIUS + FOCUS_OFFSET)
    finally:
        painter.restore()
