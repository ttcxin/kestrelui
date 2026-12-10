"""Wheel injection through the same raw event path as QTest mouse helpers."""

from kestrelui.core import Qt
from kestrelui.platform.base import WheelEvent
from kestrelui.test.qtest import _inject


def wheel(widget, dy=0, *, dx=0, pos=None, modifiers=Qt.NoModifier):
    point = widget.mapTo(widget.window(), widget.rect().center() if pos is None else pos)
    _inject(widget, lambda wid: (
        WheelEvent(wid, point.x(), point.y(), dx, dy, dy % 1 != 0 or dx % 1 != 0, False, modifiers),
    ))
