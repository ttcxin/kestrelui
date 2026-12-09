"""Compatibility widget for applications that offer an optional OpenGL viewport."""

from .widget import QWidget


class QOpenGLWidget(QWidget):
    """Expose an unavailable OpenGL context on KiteUI's raster backend."""

    def isValid(self):
        """Return false because a native OpenGL context is unavailable."""
        return False

    def context(self):
        """Return no native context."""
        return None
