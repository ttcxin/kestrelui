"""Base Kestrel constants, window backgrounds, and focus outlines."""

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QEvent, QRectF, Qt
from kestrelui.gui import QPainterPath, QPalette
from kestrelui.gui.fontmetrics import _plain_display
from kestrelui.gui.keysequence import _platform
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_pixel_metric, register_primitive, register_style_hint

CONTROL_HEIGHT = 32
COMPACT_HEIGHT = 26
BUTTON_PADDING = 14
INPUT_PADDING = 8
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
    (QStyle.SH_ScrollBar_Transient, True),
):
    register_style_hint(_hint)(_constant(_value))


def _dark_palette(palette):
    return palette.color(QPalette.Window).lightness() < 128


@register_style_hint(QStyle.SH_UnderlineShortcut)
def _underline_shortcut(style, option, widget, return_data):
    from ...application import QApplication

    if _platform() == "mac":
        return False
    app = QApplication.instance()
    if app is None:
        return False
    widget = widget if widget is not None else getattr(option, "styleObject", None)
    if widget is not None:
        app._mnemonic_widgets.add(widget)
    return app._alt_down


def mnemonic_flags(style, option, widget, text):
    if "&" in text and _virtual(type(style).proxy(style), "styleHint")(QStyle.SH_UnderlineShortcut, option, widget):
        return Qt.TextShowMnemonic
    return Qt.TextHideMnemonic


def elided_mnemonic(text, font, metrics, mode, width, flags):
    """Elide displayed text while preserving escapes and a surviving mnemonic."""
    if mode == Qt.ElideNone or metrics.size(flags, text).width() <= width:
        return text
    elided = metrics.elidedText(text, mode, width, flags)
    display, marks = _plain_display(text, font.capitalization(), flags)
    marked = set()
    for start, end in marks:
        if elided.startswith(display[:end]):
            marked.add(start)
        elif elided.endswith(display[start:]):
            marked.add(len(elided) - (len(display) - start))
    return "".join(("&" if index in marked else "") + char.replace("&", "&&")
                   for index, char in enumerate(elided))


@register_primitive(QStyle.PE_Widget)
def _window_background(style, option, painter, widget):
    painter.fillRect(option.rect, option.palette.brush(QPalette.Window))


@register_primitive(QStyle.PE_FrameFocusRect)
def _focus_outline(style, option, painter, widget):
    if not (option.state & QStyle.State_HasFocus and
            (option.state & QStyle.State_KeyboardFocusChange or
             getattr(widget, "_focus_ring_for_text_input", False))):
        return
    painter.save()
    try:
        painter.setRenderHint(painter.Antialiasing)
        painter.fillPath(style.proxy().focusRingPath(option, widget), style.proxy().focusRingColor(option))
    finally:
        painter.restore()


def focus_ring_path(rect, radius):
    """Build the filled overlay outside the supplied control outline."""
    path = QPainterPath()
    if not rect.isEmpty():
        rect = QRectF(rect)
        outer = FOCUS_OFFSET + FOCUS_WIDTH
        path.addRoundedRect(rect.adjusted(-outer, -outer, outer, outer),
                            radius + outer, radius + outer)
        path.addRoundedRect(rect.adjusted(-FOCUS_OFFSET, -FOCUS_OFFSET, FOCUS_OFFSET, FOCUS_OFFSET),
                            radius + FOCUS_OFFSET, radius + FOCUS_OFFSET)
        # The inner rounded contour is the hole under the odd-even fill rule.
        # Subtracting the control's bounding box would also cut away parts of
        # the ring that wrap around its rounded corners.
    return path


def focus_ring_color(palette):
    """Resolve the focus ring color against the palette and theme."""
    color = palette.color(QPalette.Highlight)
    color.setAlphaF(color.alphaF() * tokenColor("focus-ring", _dark_palette(palette)).alphaF())
    return color
