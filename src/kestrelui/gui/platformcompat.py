"""Compatibility objects for unavailable native GUI services."""

from kestrelui.core import QObject

class QSessionManager(QObject):
    """Placeholder session metadata for user code that shares Qt APIs."""

    def __init__(self, *args, **kwargs):
        raise TypeError("QSessionManager is provided by a native session manager")


def __getattr__(name):
    if name == "QOffscreenSurface":
        from .opengl import QOffscreenSurface

        globals()[name] = QOffscreenSurface
        return QOffscreenSurface
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | {"QOffscreenSurface"})
