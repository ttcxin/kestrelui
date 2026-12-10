"""Compose a raster window into a widget's normal paint and input paths."""

from kestrelui.core._dispatch import _signal
from kestrelui.core import QEvent, QRect, QSize, Qt
from kestrelui.gui.region import QRegion
from kestrelui.gui.window import QRasterWindow

from .widget import QWidget


class _WindowContainer(QWidget):
    def __init__(self, window, parent, flags):
        if not isinstance(window, QRasterWindow):
            raise TypeError("createWindowContainer requires a QRasterWindow")
        if window._container is not None:
            raise ValueError("the window is already embedded")
        visible = window.isVisible()
        size = window.size()
        window.destroy()
        super().__init__(parent, flags)
        self._window = window
        window._container = self
        window.setParent(self)
        type(self).setFocusPolicy(self, Qt.StrongFocus)
        type(self).setAttribute(self, Qt.WA_AcceptTouchEvents)
        type(self).setMouseTracking(self, True)
        if not size.isEmpty():
            type(self).resize(self, size)
        if visible:
            type(self).show(self)

    def sizeHint(self):
        """Use the raster window's current size as a layout hint."""
        return QSize(self._window.size()) if self._window.size().isValid() else super().sizeHint()

    def resizeEvent(self, event):
        """Resize the embedded surface to fit the container."""
        self._window._apply_geometry(QRect(type(self).rect(self)), native=True)

    def showEvent(self, event):
        """Expose the embedded surface when its widget becomes visible."""
        self._window._apply_geometry(QRect(type(self).rect(self)), native=True)
        if not self._window._visible:
            self._window._visible = True
            _signal(self._window, "visibleChanged").emit(True)
            self._window._check_visibility()
            self._window._send(QEvent(QEvent.Show))
        self._window._set_exposed(True)

    def hideEvent(self, event):
        """Withdraw exposure when the container is hidden."""
        self._window._set_exposed(False)
        if self._window._visible:
            self._window._visible = False
            _signal(self._window, "visibleChanged").emit(False)
            self._window._check_visibility()
            self._window._send(QEvent(QEvent.Hide))

    def paintEvent(self, event):
        """Give the raster window the clipped widget canvas."""
        window = self._window
        window._dirty = window._dirty.subtracted(QRegion(event.region()))
        window._paint(self._paint_canvas, event.region(), self._paint_dpr)

    def event(self, event):
        """Forward container input to the raster window."""
        if event.type() in _FORWARDED:
            return self._window._send(event)
        return super().event(event)

    def _destroy(self):
        if not self._deleted and not self._destroying:
            if type(self).isVisible(self):
                type(self).hide(self)
            self._window._container = None
        super()._destroy()


_FORWARDED = {
    QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick,
    QEvent.MouseMove, QEvent.Wheel, QEvent.KeyPress, QEvent.KeyRelease, QEvent.FocusIn,
    QEvent.FocusOut, QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd, QEvent.TouchCancel,
}
