"""Temporary outline for viewport and geometry selection."""

from enum import IntEnum

from kestrelui.core import Qt

from .style import QStyleOptionRubberBand, QStylePainter
from .style.kestrel._widgets_a import RUBBER_BAND
from .widget import QWidget


class QRubberBand(QWidget):
    """Draw a line or rectangular selection overlay without accepting input."""

    _qss_background_mode = "auto"

    class Shape(IntEnum):
        """Available outline geometries."""
        Line = 0
        Rectangle = 1

    Line, Rectangle = Shape

    def __init__(self, shape, parent=None):
        flags = Qt.ToolTip | Qt.FramelessWindowHint if parent is None else Qt.Widget
        super().__init__(parent, flags)
        self._shape = self.Shape(shape)
        type(self).setAttribute(self, Qt.WA_TransparentForMouseEvents)
        type(self).setAttribute(self, Qt.WA_ShowWithoutActivating)
        type(self).setAttribute(self, Qt.WA_TranslucentBackground)
        type(self).setAttribute(self, Qt.WA_QuitOnClose, False)

    def shape(self):
        """Return the construction-time band shape."""
        return self._shape

    def initStyleOption(self, option):
        """Populate the style option for the selection overlay."""
        option.initFrom(self)
        option.shape = self._shape
        option.opaque = False

    def showEvent(self, event):
        """Position the band above its sibling widgets."""
        type(self).raise_(self)

    def paintEvent(self, event):
        """Draw the current band."""
        option = QStyleOptionRubberBand()
        type(self).initStyleOption(self, option)
        with QStylePainter(self) as painter:
            painter.drawPrimitive(RUBBER_BAND, option)
