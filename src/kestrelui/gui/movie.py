"""Timer-driven playback of animated image sources."""

from enum import IntEnum
import os

from kestrelui.core._dispatch import _signal
from kestrelui.core import QObject, QRect, QSize, QTimer, Qt, Signal

from .color import QColor
from .guiapplication import QGuiApplication
from .image import QImage, QPixmap
from .imageio import QImageReader
from .painter import QPainter


class QMovie(QObject):
    """Play image frames through the application's timer dispatcher."""

    class MovieState(IntEnum):
        """Playback states."""

        NotRunning, Paused, Running = range(3)

    class CacheMode(IntEnum):
        """Choose whether to retain decoded frames."""

        CacheNone, CacheAll = range(2)

    locals().update(MovieState.__members__)
    locals().update(CacheMode.__members__)

    started = Signal()
    resized = Signal(QSize)
    updated = Signal(QRect)
    stateChanged = Signal(MovieState)
    error = Signal(QImageReader.ImageReaderError)
    finished = Signal()
    frameChanged = Signal(int)

    def __init__(self, source=None, format=b"", parent=None, *, fileName=None, device=None):
        if isinstance(source, QObject) and not hasattr(source, "read") and parent is None:
            parent, source = source, None
        super().__init__(parent)
        self._reader = QImageReader(source, format, fileName=fileName, device=device)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._advance)
        self._speed = 100
        self._background = QColor()
        self._cache_mode = self.CacheNone
        self._cache = {}
        self._state = self.NotRunning
        self._serial = 0
        self._reset()

    def _reset(self):
        type(self).stop(self)
        self._cache.clear()
        self._number, self._duration = -1, 0
        self._image, self._pixmap = QImage(), QPixmap()
        self._last_error = QImageReader.UnknownError
        self._error_string = "Unknown error"

    def fileName(self):
        """Return the movie filename."""
        return self._reader.fileName()

    def setFileName(self, filename):
        """Stop playback and select a new file."""
        self._reader.setFileName(filename)
        self._reset()

    def device(self):
        """Return the movie's input device."""
        return self._reader.device()

    def setDevice(self, device):
        """Stop playback and select a new input device."""
        self._reader.setDevice(device)
        self._reset()

    def format(self):
        """Return the explicit or detected image format."""
        return self._reader.format()

    def setFormat(self, format):
        """Stop playback and select an explicit image format."""
        self._reader.setFormat(format)
        self._reset()

    def state(self):
        """Return the current playback state."""
        return self._state

    def _set_state(self, state):
        if state != self._state:
            self._state = state
            _signal(self, "stateChanged").emit(state)

    def _now(self):
        app = QGuiApplication.instance()
        if hasattr(app, "_clock"):
            return app._clock()
        return None

    def _schedule(self, before=None):
        self._timer.stop()
        if self._state == self.Running and self._speed:
            elapsed = 0 if before is None else round((self._now() - before) * 1000)
            self._timer.start(max(1, type(self).nextFrameDelay(self) - elapsed))

    def start(self):
        """Start playback from frame zero, or resume a paused movie."""
        if self._state == self.Paused:
            type(self).setPaused(self, False)
        elif self._state == self.NotRunning:
            self._loops = 0
            self._show_frame(0, starting=True)

    def stop(self):
        """Stop playback and retain the last displayed frame."""
        self._serial += 1
        self._timer.stop()
        self._loops = 0
        self._set_state(self.NotRunning)

    def setPaused(self, paused):
        """Suspend or resume playback."""
        if paused and self._state == self.Running:
            self._timer.stop()
            self._set_state(self.Paused)
        elif not paused and self._state == self.Paused:
            self._set_state(self.Running)
            self._schedule()

    def _advance(self):
        number = self._number + 1
        if number >= type(self).frameCount(self):
            loops = type(self).loopCount(self)
            if loops >= 0 and self._loops >= loops:
                type(self).stop(self)
                _signal(self, "finished").emit()
                return
            self._loops += 1
            number = 0
        self._show_frame(number)

    def _show_frame(self, number, *, starting=False):
        before = None if os.getenv("KESTRELUI_NO_ANIMATIONS") else self._now()
        entry = self._cache.get(number)
        if entry is None:
            image = self._reader.read() if self._reader.jumpToImage(number) else QImage()
            if image.isNull():
                self._last_error = self._reader.error()
                self._error_string = self._reader.errorString()
                if self._last_error == QImageReader.UnknownError:
                    self._last_error = QImageReader.InvalidDataError
                    self._error_string = "Could not read the requested movie frame"
                self._timer.stop()
                serial = self._serial
                _signal(self, "error").emit(self._last_error)
                if serial == self._serial:
                    type(self).stop(self)
                    _signal(self, "finished").emit()
                return False
            if self._background.isValid() and self._background.alpha():
                combined = QImage(image.size(), QImage.Format_ARGB32_Premultiplied)
                combined.fill(self._background)
                with QPainter(combined) as painter:
                    painter.drawImage(0, 0, image)
                image = combined
            pixmap = QPixmap.fromImage(image)
            duration = self._reader.nextImageDelay()
            entry = (image, pixmap, duration)
            if self._cache_mode == self.CacheAll:
                self._cache[number] = entry

        previous_size = self._image.size()
        self._image, self._pixmap, self._duration = entry
        self._number = number
        self._serial += 1
        serial = self._serial
        if starting:
            self._set_state(self.Running)
            if serial == self._serial:
                _signal(self, "started").emit()
        if serial == self._serial and previous_size != self._image.size():
            _signal(self, "resized").emit(self._image.size())
        if serial == self._serial:
            _signal(self, "updated").emit(type(self).frameRect(self))
        if serial == self._serial:
            _signal(self, "frameChanged").emit(number)
        if serial == self._serial:
            self._schedule(before)
        return True

    def jumpToFrame(self, number):
        """Decode and display a frame in any playback state."""
        if number == self._number and number >= 0:
            return True
        return 0 <= number < type(self).frameCount(self) and self._show_frame(number)

    def jumpToNextFrame(self):
        """Display the frame following the current frame."""
        return type(self).jumpToFrame(self, self._number + 1)

    def currentFrameNumber(self):
        """Return the zero-based displayed frame number, or -1 before decoding."""
        return self._number

    def currentImage(self):
        """Return a copy of the displayed image."""
        return QImage(self._image)

    def currentPixmap(self):
        """Return a copy of the displayed pixmap."""
        return QPixmap(self._pixmap)

    def frameRect(self):
        """Return the rectangle updated by the current frame."""
        return QRect(0, 0, self._image.width(), self._image.height())

    def frameCount(self):
        """Return the source frame count."""
        return self._reader.imageCount()

    def loopCount(self):
        """Return the source repeat count, or -1 for an infinite loop."""
        return self._reader.loopCount()

    def speed(self):
        """Return playback speed as a percentage."""
        return self._speed

    def setSpeed(self, percent):
        """Set playback speed. Zero holds the current frame."""
        self._speed = max(0, int(percent))
        self._schedule()

    def nextFrameDelay(self):
        """Return the speed-adjusted display duration in milliseconds."""
        return self._duration * 100 // self._speed if self._speed else 0

    def cacheMode(self):
        """Return the decoded-frame caching policy."""
        return self._cache_mode

    def setCacheMode(self, mode):
        """Choose whether decoded frames are retained across repeats and seeks."""
        self._cache_mode = self.CacheMode(mode)
        if self._cache_mode == self.CacheNone:
            self._cache.clear()

    def setScaledSize(self, size):
        """Set the size at which subsequent frames are displayed."""
        self._reader.setScaledSize(size)
        self._cache.clear()

    def scaledSize(self):
        """Return the requested playback size."""
        return self._reader.scaledSize()

    def setBackgroundColor(self, color):
        """Set the background composited beneath subsequent frames."""
        self._background = QColor(color)
        self._cache.clear()

    def backgroundColor(self):
        """Return the background color used for playback."""
        return QColor(self._background)

    def isValid(self):
        """Return whether the source has at least one readable frame."""
        valid = type(self).frameCount(self) > 0
        if not valid:
            self._last_error = self._reader.error()
            self._error_string = self._reader.errorString()
        return valid

    def lastError(self):
        """Return the most recent movie decoding error."""
        return self._last_error

    def lastErrorString(self):
        """Return a description of the most recent decoding error."""
        return self._error_string

    @staticmethod
    def supportedFormats():
        """Return the supported animated image formats."""
        return [b"gif", b"png", b"webp"]
