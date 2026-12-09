"""Compatibility objects for unavailable native GUI services."""

from kiteui import gui
from kiteui.core import QObject, QSize, Signal


class QOffscreenSurface(QObject):
    """Store offscreen surface settings without creating an OpenGL drawable."""

    screenChanged = Signal(object)

    def __init__(self, screen=None, parent=None):
        super().__init__(parent)
        self._screen = None
        self._format = None
        self.setScreen(screen)

    def setFormat(self, format):
        """Store the requested surface format."""
        self._format = type(format)(format) if format is not None else None

    def requestedFormat(self):
        """Return the stored format or the window layer's default when available."""
        if self._format is not None:
            return type(self._format)(self._format)
        surface_format = getattr(gui, "QSurfaceFormat", None)
        return surface_format.defaultFormat() if surface_format is not None else None

    format = requestedFormat

    def setScreen(self, screen):
        """Associate the placeholder with a screen."""
        if screen is None:
            from .guiapplication import QGuiApplication

            if QGuiApplication.instance() is not None:
                screen = QGuiApplication.primaryScreen()
        if screen is not self._screen:
            self._screen = screen
            self.screenChanged.emit(screen)

    def screen(self):
        """Return the associated screen."""
        return self._screen

    def create(self):
        """Leave the surface invalid because no offscreen GL backend is present."""

    def destroy(self):
        """Release the placeholder surface's native resources, if any."""

    def isValid(self):
        """Return False because this surface has no native drawable."""
        return False

    def size(self):
        """Return the nominal logical surface size."""
        return QSize(1, 1)

    def surfaceClass(self):
        """Return the offscreen surface class identifier."""
        surface = getattr(gui, "QSurface", None)
        return surface.Offscreen if surface is not None else 1

    def surfaceType(self):
        """Return the OpenGL surface type identifier."""
        surface = getattr(gui, "QSurface", None)
        return surface.OpenGLSurface if surface is not None else 1


class QSessionManager(QObject):
    """Placeholder session metadata for user code that shares Qt APIs."""

    def __init__(self, *args, **kwargs):
        raise TypeError("QSessionManager is provided by a native session manager")
