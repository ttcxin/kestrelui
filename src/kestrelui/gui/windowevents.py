"""Public events for exposed surfaces, help requests and scrolling."""

from enum import IntEnum

from kestrelui.core import QEvent, QPoint, QPointF, QRectF, QSizeF, QUrl

from .region import QRegion


class QExposeEvent(QEvent):
    """Describe the newly exposed area of a window."""

    def __init__(self, region):
        super().__init__(QEvent.Expose)
        self._region = QRegion(region)

    def region(self):
        """Return the exposed region in window coordinates."""
        return QRegion(self._region)


class QPlatformSurfaceEvent(QEvent):
    """Announce creation or imminent destruction of a native surface."""

    class SurfaceEventType(IntEnum):
        """Native surface lifecycle stages."""

        SurfaceCreated = 0
        SurfaceAboutToBeDestroyed = 1

    locals().update(SurfaceEventType.__members__)

    def __init__(self, surfaceEventType):
        super().__init__(QEvent.PlatformSurface)
        self._surface_type = self.SurfaceEventType(surfaceEventType)

    def surfaceEventType(self):
        """Return the lifecycle stage."""
        return self._surface_type


class QFileOpenEvent(QEvent):
    """Carry a document path or URL requested by the operating system."""

    def __init__(self, file):
        super().__init__(QEvent.FileOpen)
        self._url = QUrl(file) if isinstance(file, QUrl) else QUrl.fromLocalFile(str(file))
        self._file = self._url.toLocalFile() if isinstance(file, QUrl) else str(file)

    def file(self):
        """Return the local path, if available."""
        return self._file

    def url(self):
        """Return the document URL."""
        return QUrl(self._url)

    def openFile(self, file, flags):
        """Open the local event path using an existing QFile."""
        if not self._file or file.isOpen():
            return False
        file.setFileName(self._file)
        return file.open(flags)


class QHelpEvent(QEvent):
    """Request tooltip or What's This help at a pointer position."""

    def __init__(self, type, pos, globalPos):
        super().__init__(type)
        self._pos, self._global_pos = QPoint(pos), QPoint(globalPos)

    def pos(self):
        """Return the receiver-local position."""
        return QPoint(self._pos)

    def globalPos(self):
        """Return the desktop position."""
        return QPoint(self._global_pos)

    def x(self):
        """Return the local horizontal coordinate."""
        return self._pos.x()

    def y(self):
        """Return the local vertical coordinate."""
        return self._pos.y()

    def globalX(self):
        """Return the desktop horizontal coordinate."""
        return self._global_pos.x()

    def globalY(self):
        """Return the desktop vertical coordinate."""
        return self._global_pos.y()


class QScrollPrepareEvent(QEvent):
    """Ask a receiver for the geometry needed to start scrolling."""

    def __init__(self, startPos):
        super().__init__(QEvent.ScrollPrepare)
        self._start = QPointF(startPos)
        self._viewport = QSizeF()
        self._range = QRectF()
        self._content = QPointF()

    def startPos(self):
        """Return the pointer position when scrolling was requested."""
        return QPointF(self._start)

    def viewportSize(self):
        """Return the receiver's viewport dimensions."""
        return QSizeF(self._viewport)

    def setViewportSize(self, size):
        """Supply the dimensions of the visible viewport."""
        self._viewport = QSizeF(size)

    def contentPosRange(self):
        """Return the rectangle of valid content origins."""
        return QRectF(self._range)

    def setContentPosRange(self, rect):
        """Supply the range of valid content origins."""
        self._range = QRectF(rect)

    def contentPos(self):
        """Return the current content origin."""
        return QPointF(self._content)

    def setContentPos(self, pos):
        """Supply the current content origin."""
        self._content = QPointF(pos)


class QScrollEvent(QEvent):
    """Deliver content position, overshoot, and scroll sequence state."""

    class ScrollState(IntEnum):
        """Stages of a scroll sequence."""

        ScrollStarted = 0
        ScrollUpdated = 1
        ScrollFinished = 2

    locals().update(ScrollState.__members__)

    def __init__(self, contentPos, overshootDistance, scrollState):
        super().__init__(QEvent.Scroll)
        self._content = QPointF(contentPos)
        self._overshoot = QPointF(overshootDistance)
        self._state = self.ScrollState(scrollState)

    def contentPos(self):
        """Return the content position clamped to the receiver's range."""
        return QPointF(self._content)

    def overshootDistance(self):
        """Return the displacement beyond the valid content range."""
        return QPointF(self._overshoot)

    def scrollState(self):
        """Return the stage of the scroll sequence."""
        return self._state
