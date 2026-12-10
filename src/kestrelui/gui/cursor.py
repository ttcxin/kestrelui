"""Cursor values and the application hook for global cursor position."""

from kestrelui.core import QPoint, Qt


def _dimension(pixmap, name):
    value = getattr(pixmap, name, 0)
    return value() if callable(value) else value


class QCursor:
    """A standard cursor shape or a custom pixmap and its hot spot."""

    __slots__ = ("_shape", "_pixmap", "_hot_spot")

    # A provider exposes pos() -> QPoint and setPos(QPoint).
    _provider = None

    def __init__(self, shape=Qt.ArrowCursor, hotX=-1, hotY=-1, *, pixmap=None):
        if pixmap is None and isinstance(shape, QCursor):
            self._shape = shape.shape()
            self._pixmap = shape.pixmap()
            self._hot_spot = shape.hotSpot()
        elif pixmap is None and isinstance(shape, int):
            self.setShape(shape)
        else:
            pixmap = shape if pixmap is None else pixmap
            self._shape = Qt.BitmapCursor
            self._pixmap = pixmap
            x = _dimension(pixmap, "width") // 2 if hotX < 0 else hotX
            y = _dimension(pixmap, "height") // 2 if hotY < 0 else hotY
            self._hot_spot = QPoint(x, y)

    def shape(self):
        """Return the cursor's shape identifier."""
        return self._shape

    def setShape(self, shape):
        """Replace the cursor with a standard shape."""
        self._shape = Qt.CursorShape(shape)
        self._pixmap = None
        self._hot_spot = QPoint()

    def hotSpot(self):
        """Return the cursor's pointing location within its image."""
        return QPoint(self._hot_spot)

    def pixmap(self):
        """Return the custom cursor image, if supplied."""
        return self._pixmap

    @staticmethod
    def pos():
        """Return the current global position, or the origin without a provider."""
        provider = QCursor._provider
        return QPoint() if provider is None else QPoint(provider.pos())

    @staticmethod
    def setPos(x, y=None):
        """Move the cursor to a global point or a pair of coordinates."""
        point = QPoint(x) if y is None else QPoint(x, y)
        provider = QCursor._provider
        if provider is not None:
            provider.setPos(point)
