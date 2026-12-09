"""Compatibility objects for unavailable native GUI services."""

from kiteui.core import QObject

from .opengl import QOffscreenSurface


class QSessionManager(QObject):
    """Placeholder session metadata for user code that shares Qt APIs."""

    def __init__(self, *args, **kwargs):
        raise TypeError("QSessionManager is provided by a native session manager")
