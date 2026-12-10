"""Subclassable icon renderers."""

from copy import copy

from kestrelui.core import QRect, QSize, Qt
from kestrelui.core.geometry import _round

from .image import QPixmap
from .painter import QPainter


class QIconEngine:
    """Supply a custom icon by drawing into the rectangle passed to paint."""

    def paint(self, painter, rect, mode, state):
        """Render the given mode and state inside the requested rectangle."""
        raise NotImplementedError

    def pixmap(self, size, mode, state):
        """Rasterize this icon in a transparent pixmap of the requested size."""
        return self._render(size, mode, state, 1.)

    def _render(self, size, mode, state, scale):
        physical = QSize(_round(size.width() * scale), _round(size.height() * scale))
        if physical.isEmpty():
            return QPixmap()
        pixmap = QPixmap(physical)
        pixmap.setDevicePixelRatio(scale)
        pixmap.fill(Qt.transparent)
        with QPainter(pixmap) as painter:
            self.paint(painter, QRect(0, 0, size.width(), size.height()), mode, state)
        return pixmap

    def scaledPixmap(self, size, mode, state, scale):
        """Return a high-DPI rendition for the given logical size."""
        if type(self).pixmap is QIconEngine.pixmap:
            return self._render(size, mode, state, scale)
        result = self.pixmap(QSize(_round(size.width() * scale), _round(size.height() * scale)), mode, state)
        result.setDevicePixelRatio(scale)
        return result

    def actualSize(self, size, mode, state):
        """Return the logical size the engine can render."""
        return QSize(size)

    def availableSizes(self, mode=None, state=None):
        """Return intrinsic sizes for this mode and state, if any."""
        return []

    def clone(self):
        """Return a copy of the engine for use by another icon."""
        return copy(self)

    def key(self):
        """Return the engine's format identifier."""
        return ""

    def iconName(self):
        """Return the engine-provided icon name, if any."""
        return ""

    def isNull(self):
        """Return whether the engine has no icon."""
        return False

    def addPixmap(self, pixmap, mode, state):
        """Handle an additional pixmap variant in engines that support it."""

    def addFile(self, fileName, size, mode, state):
        """Handle an additional file variant in engines that support it."""
