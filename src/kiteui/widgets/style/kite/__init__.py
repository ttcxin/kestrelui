"""Kite style dispatch and registration for independent control modules."""

from ..base import QCommonStyle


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


class KiteStyle(QCommonStyle):
    """Draw the built-in Kite theme using handlers registered by element."""

    def __init__(self):
        super().__init__()
        self.setObjectName("Kite")

    def drawPrimitive(self, element, option, painter, widget=None):
        """Draw a registered primitive or use the common style."""
        handler = _primitives.get(element)
        if handler is not None:
            return handler(self, option, painter, widget)
        return super().drawPrimitive(element, option, painter, widget)

    def focusRingPath(self, option, widget):
        """Return the overlay around the control, or its choice indicator."""
        from ._base import CONTROL_RADIUS, focus_ring_path

        if widget is not None and not widget.focusPolicy():
            return super().focusRingPath(option, widget)
        control = getattr(widget, "_kite_focus_control", None)
        handler = _focus_paths.get((type(control), control))
        if handler is not None:
            return handler(self, option, widget)
        indicator = getattr(widget, "_kite_focus_indicator", None)
        if indicator is None:
            return focus_ring_path(option.rect, CONTROL_RADIUS)
        element, radius = indicator
        return focus_ring_path(self.proxy().subElementRect(element, option, widget), radius)

    def focusRingColor(self, option):
        """Return the palette's highlight with Kite's focus-ring opacity."""
        from ._base import focus_ring_color
        if getattr(option, "invalid", False):
            from kiteui.gui.tokens import tokenColor
            from ._base import _dark_palette

            color = tokenColor("danger", _dark_palette(option.palette))
            color.setAlphaF(.35)
            return color

        return focus_ring_color(option.palette)

    def drawControl(self, element, option, painter, widget=None):
        """Draw a registered control or use the common style."""
        handler = _controls.get(element)
        if handler is not None:
            return handler(self, option, painter, widget)
        return super().drawControl(element, option, painter, widget)

    def drawComplexControl(self, control, option, painter, widget=None):
        """Draw a registered composite control or use the common style."""
        handler = _complex.get(control)
        if handler is not None:
            return handler(self, option, painter, widget)
        return super().drawComplexControl(control, option, painter, widget)

    def subElementRect(self, element, option, widget=None):
        """Resolve registered element geometry or use the common style."""
        handler = _sub_elements.get(element)
        if handler is not None:
            return handler(self, option, widget)
        return super().subElementRect(element, option, widget)

    def subControlRect(self, control, option, subControl, widget=None):
        """Resolve registered subcontrol geometry or use the common style."""
        handler = _sub_controls.get(control)
        if handler is not None:
            return handler(self, option, subControl, widget)
        return super().subControlRect(control, option, subControl, widget)

    def sizeFromContents(self, kind, option, contentsSize, widget=None):
        """Resolve registered content measurements or use the common style."""
        handler = _contents.get(kind)
        if handler is not None:
            return handler(self, option, contentsSize, widget)
        return super().sizeFromContents(kind, option, contentsSize, widget)

    def hitTestComplexControl(self, control, option, pos, widget=None):
        """Use registered hit testing or walk the subcontrols."""
        handler = _hit_tests.get(control)
        if handler is not None:
            return handler(self, option, pos, widget)
        return super().hitTestComplexControl(control, option, pos, widget)

    def pixelMetric(self, metric, option=None, widget=None):
        """Return a registered metric or use the common style."""
        handler = _metrics.get(metric)
        if handler is not None:
            return handler(self, option, widget)
        return super().pixelMetric(metric, option, widget)

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        """Return a registered style hint or use the common style."""
        handler = _hints.get(hint)
        if handler is not None:
            return handler(self, option, widget, returnData)
        return super().styleHint(hint, option, widget, returnData)

    def drawGlyph(self, name, painter, rect, palette=None, foreground=None, background=None):
        """Draw a Kite glyph centered in the supplied rectangle."""
        from ._glyphs import draw_glyph
        draw_glyph(name, painter, rect, palette or self.standardPalette(), foreground, background)

    def standardPixmap(self, pixmap, option=None, widget=None):
        """Render a built-in icon or fall back to the common style."""
        from ._glyphs import standard_pixmap
        result = standard_pixmap(self, pixmap, option, widget)
        return result if result is not None else super().standardPixmap(pixmap, option, widget)

    def standardIcon(self, icon, option=None, widget=None):
        """Return a standard glyph that can be rendered at the target device scale."""
        from ._glyphs import standard_icon

        if type(self.proxy()).standardPixmap is KiteStyle.standardPixmap:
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
