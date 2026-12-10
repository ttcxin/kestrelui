"""Shared style interfaces and the built-in Kestrel theme."""

from .base import QCommonStyle, QStyle
from .factory import QStyleFactory
from .kestrel import KestrelStyle
from .option import (
    QStyleOption, QStyleOptionButton, QStyleOptionComboBox, QStyleOptionComplex,
    QStyleOptionDockWidget, QStyleOptionFocusRect, QStyleOptionFrame,
    QStyleOptionGraphicsItem, QStyleOptionGroupBox, QStyleOptionHeader,
    QStyleOptionMenuItem, QStyleOptionProgressBar, QStyleOptionRubberBand,
    QStyleOptionSizeGrip, QStyleOptionSlider, QStyleOptionSpinBox, QStyleOptionTab,
    QStyleOptionTabBarBase, QStyleOptionTabWidgetFrame, QStyleOptionTitleBar,
    QStyleOptionToolBar, QStyleOptionToolButton, QStyleOptionViewItem,
)
from .painter import QStylePainter
from .proxy import QProxyStyle

__all__ = [
    "KestrelStyle", "QCommonStyle", "QProxyStyle", "QStyle", "QStyleFactory", "QStylePainter",
    "QStyleOption", "QStyleOptionButton", "QStyleOptionComboBox", "QStyleOptionComplex",
    "QStyleOptionDockWidget", "QStyleOptionFocusRect", "QStyleOptionFrame",
    "QStyleOptionGraphicsItem", "QStyleOptionGroupBox", "QStyleOptionHeader",
    "QStyleOptionMenuItem", "QStyleOptionProgressBar", "QStyleOptionRubberBand",
    "QStyleOptionSizeGrip", "QStyleOptionSlider", "QStyleOptionSpinBox", "QStyleOptionTab",
    "QStyleOptionTabBarBase", "QStyleOptionTabWidgetFrame", "QStyleOptionTitleBar",
    "QStyleOptionToolBar", "QStyleOptionToolButton", "QStyleOptionViewItem",
]

# --- p9_misc exports ---
from .hintreturn import QStyleHintReturn, QStyleHintReturnMask, QStyleHintReturnVariant
from .option import QStyleOptionTabV4, QStyleOptionToolBox
from .kestrel import _p9_misc

__all__ += [
    "QStyleHintReturn", "QStyleHintReturnMask", "QStyleHintReturnVariant",
    "QStyleOptionTabV4", "QStyleOptionToolBox",
]
