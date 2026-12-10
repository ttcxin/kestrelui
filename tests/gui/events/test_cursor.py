"""Check cursor shape, custom hot spots and global positioning."""

import pytest

from kestrelui.core import QPoint, Qt
from kestrelui.gui.cursor import QCursor


@pytest.mark.parametrize("shape", list(Qt.CursorShape))
def test_cursor_shapes(shape):
    cursor = QCursor()
    assert cursor.shape() == Qt.ArrowCursor
    cursor.setShape(shape)
    assert cursor.shape() is shape
    assert cursor.hotSpot() == QPoint(0, 0)
    assert cursor.pixmap() is None


@pytest.mark.parametrize(("hot_x", "hot_y", "expected"), [
    (3, 4, QPoint(3, 4)), (-1, -1, QPoint(5, 4)), (-1, 2, QPoint(5, 2)),
])
def test_custom_cursor(hot_x, hot_y, expected):
    class Pixmap:
        def width(self):
            return 11

        def height(self):
            return 8

    pixmap = Pixmap()
    cursor = QCursor(pixmap, hot_x, hot_y)
    assert cursor.shape() == Qt.BitmapCursor
    assert cursor.pixmap() is pixmap
    assert cursor.hotSpot() == expected
    clone = QCursor(cursor)
    cursor.hotSpot().setX(0)
    cursor.setShape(Qt.IBeamCursor)
    assert clone.hotSpot() == expected
    assert cursor.pixmap() is None
    assert clone.pixmap() is pixmap


def test_custom_cursor_accepts_opaque_pixmap():
    pixmap = object()
    assert QCursor(pixmap, 2, 3).pixmap() is pixmap
    assert QCursor(pixmap, 2, 3).hotSpot() == QPoint(2, 3)
    assert QCursor(pixmap).hotSpot() == QPoint()


def test_custom_cursor_keyword_and_attribute_dimensions():
    class Pixmap:
        width = 12
        height = 9

    pixmap = Pixmap()
    cursor = QCursor(pixmap=pixmap)
    assert cursor.pixmap() is pixmap
    assert cursor.hotSpot() == QPoint(6, 4)


def test_default_position_is_headless(monkeypatch):
    monkeypatch.setattr(QCursor, "_provider", None)
    assert QCursor.pos() == QPoint()
    QCursor.setPos(QPoint(5, 5))
    QCursor.setPos(7, 8)
    assert QCursor.pos() == QPoint()


def test_provider_position_and_point_copies(monkeypatch):
    class Provider:
        def __init__(self):
            self.position = QPoint(9, 12)

        def pos(self):
            return self.position

        def setPos(self, point):
            self.position = point

    provider = Provider()
    monkeypatch.setattr(QCursor, "_provider", provider)
    pos = QCursor.pos()
    assert pos == QPoint(9, 12)
    pos.setX(100)
    assert QCursor.pos() == QPoint(9, 12)
    point = QPoint(13, 19)
    QCursor.setPos(point)
    point.setX(100)
    assert provider.position == QPoint(13, 19)
    QCursor.setPos(100, 200)
    assert provider.position == QPoint(100, 200)
