"""Placeholder for the macOS Cocoa view bridge."""

import sys

from .widget import QWidget


class QMacCocoaViewContainer(QWidget):
    """Compatibility name for embedding a native NSView."""

    def __init__(self, *args, **kwargs):
        if sys.platform != "darwin":
            raise NotImplementedError("QMacCocoaViewContainer requires macOS")
        raise NotImplementedError("The SDL backend has no Cocoa view bridge")
