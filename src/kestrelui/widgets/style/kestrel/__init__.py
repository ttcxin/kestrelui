"""Kestrel style dispatch and registration for independent control modules."""

from importlib import import_module as _import_module

from kestrelui.core._dispatch import _virtual
from kestrelui._lazy import exports as _exports

from ..base import QCommonStyle, QStyle

# Style registration formerly loaded these modules with the widgets package.
__getattr__, __dir__ = _exports(globals(), submodules=(
    "_buttons", "_combo", "_dialogs", "_dnd", "_extras", "_glyphs", "_graphics",
    "_groupbox", "_inputs", "_label", "_mainwindow", "_menus", "_motion", "_p7_widgets_b",
    "_print", "_ranges", "_splitter", "_tabs", "_textedit", "_tooltip", "_views", "_widgets_a",
))


def _registrar(table):
    def register(element):
        """Register a handler for the indicated style element."""
        def decorate(handler):
            table[element] = handler
            return handler
        return decorate
    return register


_primitives, _controls, _complex = {}, {}, {}
_sub_elements, _sub_controls, _contents, _hit_tests = {}, {}, {}, {}
_metrics, _hints = {}, {}
_focus_paths = {}

register_primitive = _registrar(_primitives)
register_control = _registrar(_controls)
register_complex_control = _registrar(_complex)
register_sub_element = _registrar(_sub_elements)
register_sub_control = _registrar(_sub_controls)
register_contents = _registrar(_contents)
register_hit_test = _registrar(_hit_tests)
register_pixel_metric = _registrar(_metrics)
register_style_hint = _registrar(_hints)


def register_focus_path(element):
    """Register an overlay shape for a control or complex control."""
    return _registrar(_focus_paths)((type(element), element))


# These handlers used to register as a side effect of importing every widget.
_handler_modules = {
    ('_hints', '_buttons'): (
        QStyle.SH_ToolButtonStyle,
    ),
    ('_contents', '_buttons'): (
        QStyle.CT_PushButton,
        QStyle.CT_ToolButton,
        QStyle.CT_CheckBox,
        QStyle.CT_RadioButton,
    ),
    ('_controls', '_buttons'): (
        QStyle.CE_PushButton,
        QStyle.CE_CheckBox,
        QStyle.CE_RadioButton,
    ),
    ('_complex', '_buttons'): (
        QStyle.CC_ToolButton,
    ),
    ('_sub_elements', '_buttons'): (
        QStyle.SE_CheckBoxIndicator,
        QStyle.SE_RadioButtonIndicator,
        QStyle.SE_CheckBoxClickRect,
        QStyle.SE_RadioButtonClickRect,
    ),
    ('_primitives', '_buttons'): (
        QStyle.PE_IndicatorCheckBox,
    ),
    ('_hints', '_combo'): (
        QStyle.SH_ComboBox_Popup,
    ),
    ('_sub_controls', '_combo'): (
        QStyle.CC_ComboBox,
    ),
    ('_complex', '_combo'): (
        QStyle.CC_ComboBox,
    ),
    ('_primitives', '_dnd'): (
        QStyle.PE_IndicatorItemViewItemDrop,
    ),
    ('_controls', '_graphics'): (
        QStyle.CE_RubberBand,
    ),
    ('_sub_controls', '_groupbox'): (
        QStyle.CC_GroupBox,
    ),
    ('_focus_paths', '_groupbox'): (
        QStyle.CC_GroupBox,
    ),
    ('_complex', '_groupbox'): (
        QStyle.CC_GroupBox,
    ),
    ('_primitives', '_inputs'): (
        QStyle.PE_PanelLineEdit,
    ),
    ('_sub_controls', '_inputs'): (
        QStyle.CC_SpinBox,
    ),
    ('_complex', '_inputs'): (
        QStyle.CC_SpinBox,
    ),
    ('_controls', '_mainwindow'): (
        QStyle.CE_ToolBar,
        QStyle.CE_SizeGrip,
    ),
    ('_hints', '_menus'): (
        QStyle.SH_UnderlineShortcut,
    ),
    ('_controls', '_menus'): (
        QStyle.CE_MenuBarEmptyArea,
        QStyle.CE_MenuBarItem,
    ),
    ('_hints', '_p9_misc'): (
        QStyle.SH_ToolTip_Mask,
        QStyle.SH_WindowFrame_Mask,
        QStyle.SH_RubberBand_Mask,
    ),
    ('_controls', '_p9_misc'): (
        QStyle.CE_ToolBoxTab,
    ),
    ('_sub_controls', '_ranges'): (
        QStyle.CC_Slider,
        QStyle.CC_ScrollBar,
    ),
    ('_focus_paths', '_ranges'): (
        QStyle.CC_Slider,
        QStyle.CC_Dial,
    ),
    ('_complex', '_ranges'): (
        QStyle.CC_Slider,
        QStyle.CC_ScrollBar,
        QStyle.CC_Dial,
    ),
    ('_controls', '_ranges'): (
        QStyle.CE_ProgressBar,
    ),
    ('_metrics', '_ranges'): (
        QStyle.PM_ScrollBarExtent,
        QStyle.PM_ScrollBarSliderMin,
        QStyle.PM_SliderLength,
        QStyle.PM_SliderThickness,
        QStyle.PM_SliderControlThickness,
        QStyle.PM_SliderTickmarkOffset,
    ),
    ('_controls', '_splitter'): (
        QStyle.CE_Splitter,
    ),
    ('_metrics', '_splitter'): (
        QStyle.PM_SplitterWidth,
    ),
    ('_hints', '_tabs'): (
        QStyle.SH_TabBar_Alignment,
    ),
    ('_sub_elements', '_tabs'): (
        QStyle.SE_TabBarTabLeftButton,
        QStyle.SE_TabBarTabRightButton,
    ),
    ('_focus_paths', '_tabs'): (
        QStyle.CE_TabBarTab,
    ),
    ('_primitives', '_tabs'): (
        QStyle.PE_FrameTabBarBase,
        QStyle.PE_FrameTabWidget,
    ),
    ('_controls', '_tabs'): (
        QStyle.CE_TabBarTab,
        QStyle.CE_TabBarTabShape,
        QStyle.CE_TabBarTabLabel,
    ),
    ('_metrics', '_tabs'): (
        QStyle.PM_TabBarScrollButtonWidth,
    ),
    ('_primitives', '_tooltip'): (
        QStyle.PE_PanelTipLabel,
    ),
    ('_controls', '_views'): (
        QStyle.CE_HeaderEmptyArea,
        QStyle.CE_ItemViewItem,
        QStyle.CE_Header,
    ),
    ('_sub_elements', '_views'): (
        QStyle.SE_ItemViewItemCheckIndicator,
    ),
    ('_primitives', '_views'): (
        QStyle.PE_IndicatorItemViewItemCheck,
        QStyle.PE_IndicatorBranch,
        QStyle.PE_PanelItemViewRow,
    ),
}
_handler_modules = {(table, element): module for (table, module), elements in _handler_modules.items()
                    for element in elements}
del QStyle


def _handler(table, name, key, element):
    handler = table.get(key)
    if handler is None and (module := _handler_modules.get((name, element))) is not None:
        _import_module("." + module, __name__)
        handler = table.get(key)
    return handler

class KestrelStyle(QCommonStyle):
    """Draw the built-in Kestrel theme using handlers registered by element."""

    def __init__(self):
        super().__init__()
        type(self).setObjectName(self, "Kestrel")

    def drawPrimitive(self, element, option, painter, widget=None):
        """Draw a registered primitive or use the common style."""
        handler = _handler(_primitives, "_primitives", element, element)
        if handler is not None:
            return handler(self, option, painter, widget)
        return super().drawPrimitive(element, option, painter, widget)

    def focusRingPath(self, option, widget):
        """Return the overlay around the control, or its choice indicator."""
        from ._base import CONTROL_RADIUS, focus_ring_path

        if widget is not None and not type(widget).focusPolicy(widget):
            return super().focusRingPath(option, widget)
        control = getattr(widget, "_kestrel_focus_control", None)
        handler = _handler(_focus_paths, "_focus_paths", (type(control), control), control)
        if handler is not None:
            return handler(self, option, widget)
        indicator = getattr(widget, "_kestrel_focus_indicator", None)
        if indicator is None:
            return focus_ring_path(option.rect, CONTROL_RADIUS)
        element, radius = indicator
        return focus_ring_path(_virtual(type(self).proxy(self), "subElementRect")(element, option, widget), radius)

    def focusRingColor(self, option):
        """Return the palette's highlight with Kestrel's focus-ring opacity."""
        from ._base import focus_ring_color
        if getattr(option, "invalid", False):
            from kestrelui.gui.tokens import tokenColor
            from ._base import _dark_palette

            color = tokenColor("danger", _dark_palette(option.palette))
            color.setAlphaF(.35)
            return color

        return focus_ring_color(option.palette)

    def drawControl(self, element, option, painter, widget=None):
        """Draw a registered control or use the common style."""
        handler = _handler(_controls, "_controls", element, element)
        if handler is not None:
            return handler(self, option, painter, widget)
        return super().drawControl(element, option, painter, widget)

    def drawComplexControl(self, control, option, painter, widget=None):
        """Draw a registered composite control or use the common style."""
        handler = _handler(_complex, "_complex", control, control)
        if handler is not None:
            return handler(self, option, painter, widget)
        return super().drawComplexControl(control, option, painter, widget)

    def subElementRect(self, element, option, widget=None):
        """Resolve registered element geometry or use the common style."""
        handler = _handler(_sub_elements, "_sub_elements", element, element)
        if handler is not None:
            return handler(self, option, widget)
        return super().subElementRect(element, option, widget)

    def subControlRect(self, control, option, subControl, widget=None):
        """Resolve registered subcontrol geometry or use the common style."""
        handler = _handler(_sub_controls, "_sub_controls", control, control)
        if handler is not None:
            return handler(self, option, subControl, widget)
        return super().subControlRect(control, option, subControl, widget)

    def sizeFromContents(self, kind, option, contentsSize, widget=None):
        """Resolve registered content measurements or use the common style."""
        handler = _handler(_contents, "_contents", kind, kind)
        if handler is not None:
            return handler(self, option, contentsSize, widget)
        return super().sizeFromContents(kind, option, contentsSize, widget)

    def hitTestComplexControl(self, control, option, pos, widget=None):
        """Use registered hit testing or walk the subcontrols."""
        handler = _handler(_hit_tests, "_hit_tests", control, control)
        if handler is not None:
            return handler(self, option, pos, widget)
        return super().hitTestComplexControl(control, option, pos, widget)

    def pixelMetric(self, metric, option=None, widget=None):
        """Return a registered metric or use the common style."""
        handler = _handler(_metrics, "_metrics", metric, metric)
        if handler is not None:
            return handler(self, option, widget)
        return super().pixelMetric(metric, option, widget)

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        """Return a registered style hint or use the common style."""
        handler = _handler(_hints, "_hints", hint, hint)
        if handler is not None:
            return handler(self, option, widget, returnData)
        return super().styleHint(hint, option, widget, returnData)

    def drawGlyph(self, name, painter, rect, palette=None, foreground=None, background=None):
        """Draw a Kestrel glyph centered in the supplied rectangle."""
        from ._glyphs import draw_glyph
        draw_glyph(name, painter, rect, palette or _virtual(self, "standardPalette")(), foreground, background)

    def standardPixmap(self, pixmap, option=None, widget=None):
        """Render a built-in icon or fall back to the common style."""
        from ._glyphs import standard_pixmap
        result = standard_pixmap(self, pixmap, option, widget)
        return result if result is not None else super().standardPixmap(pixmap, option, widget)

    def standardIcon(self, icon, option=None, widget=None):
        """Return a standard glyph that can be rendered at the target device scale."""
        from ._glyphs import standard_icon

        if type(type(self).proxy(self)).standardPixmap is KestrelStyle.standardPixmap:
            result = standard_icon(self, icon, option, widget)
            if result is not None:
                return result
        return super().standardIcon(icon, option, widget)

    def polish(self, target):
        """Prepare a widget for hover and press color transitions."""
        from ._motion import polish
        polish(self, target)
        return super().polish(target)

    def unpolish(self, target):
        """Detach the style's animation state from a widget."""
        from ._motion import unpolish
        unpolish(self, target)
        super().unpolish(target)

    def hoverProgress(self, widget):
        """Return the current hover color blend amount, between zero and one."""
        from ._motion import progress
        return progress(self, widget, "hover")

    def pressProgress(self, widget):
        """Return the current pressed color blend amount, between zero and one."""
        from ._motion import progress
        return progress(self, widget, "press")


from . import _base, _frames
