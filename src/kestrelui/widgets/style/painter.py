"""Convenience painter for the widget's active style."""

from kestrelui.core._dispatch import _virtual
from kestrelui.gui import QPainter, QPalette


class QStylePainter(QPainter):
    """Draw style elements on a widget or an alternate paint device."""

    __slots__ = ("_widget", "_style")

    def __init__(self, *args):
        self._widget = self._style = None
        if len(args) <= 1:
            super().__init__(*args)
        else:
            super().__init__()
            self.begin(*args)

    def begin(self, device, widget=None):
        """Begin painting using the style of the supplied widget."""
        widget = device if widget is None else widget
        if not super().begin(device):
            return False
        self._widget, self._style = widget, type(widget).style(widget)
        return True

    def style(self):
        """Return the style used for intercepted drawing calls."""
        return self._style

    def drawPrimitive(self, element, option):
        """Draw a primitive on this painter."""
        _virtual(self._style, "drawPrimitive")(element, option, self, self._widget)

    def drawControl(self, element, option):
        """Draw a control on this painter."""
        _virtual(self._style, "drawControl")(element, option, self, self._widget)

    def drawComplexControl(self, control, option):
        """Draw a complex control on this painter."""
        _virtual(self._style, "drawComplexControl")(control, option, self, self._widget)

    def drawItemPixmap(self, rect, alignment, pixmap):
        """Draw an aligned pixmap using the current style."""
        self._style.drawItemPixmap(self, rect, alignment, pixmap)

    def drawItemText(self, rect, alignment, palette, enabled, text, textRole=QPalette.NoRole):
        """Draw aligned text using the current style."""
        self._style.drawItemText(self, rect, alignment, palette, enabled, text, textRole)
