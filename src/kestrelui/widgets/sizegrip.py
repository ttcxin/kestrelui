"""Pointer resizing from the trailing lower window corner."""

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QSize, Qt
from kestrelui.gui import QPainter

from .style import QStyle, QStyleOptionSizeGrip
from .widget import QWidget


class QSizeGrip(QWidget):
    """Resize a containing window by dragging its lower corner."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._drag = None
        type(self).setCursor(self, Qt.SizeFDiagCursor)

    def sizeHint(self):
        """Return the grip's preferred hit target."""
        return QSize(24, 24)

    def minimumSizeHint(self):
        """Return the preferred hit target."""
        return _virtual(self, "sizeHint")()

    def mousePressEvent(self, event):
        """Capture the window size and pointer position for a drag."""
        window = type(self).window(self)
        if event.button() != Qt.LeftButton or type(window).isMaximized(window) or type(window).isFullScreen(window):
            event.ignore()
            return
        self._drag = event.globalPos(), type(window).geometry(window)
        event.accept()

    mouseDoubleClickEvent = mousePressEvent

    def mouseMoveEvent(self, event):
        """Resize the window, anchoring its opposite lower-corner edge."""
        if self._drag is None or not event.buttons() & Qt.LeftButton:
            event.ignore()
            return
        origin, rect = self._drag
        delta = event.globalPos() - origin
        window = type(self).window(self)
        rtl = type(self).layoutDirection(self) == Qt.RightToLeft
        width = rect.width() + (-delta.x() if rtl else delta.x())
        width = max(type(window).minimumWidth(window), min(width, type(window).maximumWidth(window)))
        height = rect.height() + delta.y()
        x = rect.right() + 1 - width if rtl else rect.x()
        type(window).setGeometry(window, x, rect.y(), width, height)
        event.accept()

    def mouseReleaseEvent(self, event):
        """End the current resize drag."""
        self._drag = None
        event.accept()

    def paintEvent(self, event):
        """Draw the lower-corner grip through the style registry."""
        option = QStyleOptionSizeGrip()
        option.initFrom(self)
        with QPainter(self) as painter:
            _virtual(type(self).style(self), "drawControl")(QStyle.CE_SizeGrip, option, painter, self)
