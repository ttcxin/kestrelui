"""QtTest names backed by KestrelUI's offscreen input and signal tools."""

from .test import QSignalSpy, QTest as _QTest
from .test.qtest import _inject

__all__ = ["QSignalSpy", "QTest"]


class QTest(_QTest):
    """Inject test input, directing keyboard events to the supplied widget."""

    @staticmethod
    def _inject_keys(widget, events, delay):
        _inject(widget, events, delay, key_target=widget)
