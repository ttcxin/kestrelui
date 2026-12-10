"""Small style-painted controls shared by main-window furniture."""

from kestrelui.core import QSize
from kestrelui.gui import QPainter

from .style import QStyleOption
from .style.kestrel._mainwindow import CHROME_BUTTON
from .toolbutton import QToolButton


class ChromeButton(QToolButton):
    """A standard tool button with a Kestrel glyph."""

    def __init__(self, glyph, parent, size=32):
        super().__init__(parent)
        self._glyph = glyph
        self._extent = size
        self.setFixedSize(size, size)

    def sizeHint(self):
        """Return the prescribed square extent."""
        return QSize(self._extent, self._extent)

    def paintEvent(self, event):
        """Draw the glyph and tool-button feedback."""
        option = QStyleOption()
        option.initFrom(self)
        with QPainter(self) as painter:
            self.style().drawPrimitive(CHROME_BUTTON, option, painter, self)
