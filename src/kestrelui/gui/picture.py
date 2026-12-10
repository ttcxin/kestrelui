"""Skia-backed recording, playback and Kestrel picture serialization."""

import math
import os
import struct

import skia

from kestrelui.core import QRect

from .paintdevice import QPaintDevice

_MAGIC = b"KSTRPIC\x01"
_HEADER = struct.Struct(">8s4iI")
_RECORDING_EXTENT = 16777216


class QPicture(QPaintDevice):
    """A paint device that records drawing operations for later playback."""

    _engine_type = 50
    _records_transformed_strokes = True

    def __init__(self, formatVersion=-1):
        super().__init__()
        original = formatVersion if isinstance(formatVersion, QPicture) else None
        self._picture = original._picture if original is not None else None
        self._bounds = (QRect(original._bounds) if original is not None and original._bounds is not None
                        else None)
        self._recorder = None

    def _begin_paint(self):
        self._recorder = skia.PictureRecorder()
        size = _RECORDING_EXTENT
        bounds = skia.Rect.MakeLTRB(-size, -size, size, size)
        return self._recorder.beginRecording(bounds, skia.RTreeFactory()())

    def _end_paint(self):
        if self._recorder is None:
            return
        self._picture = self._recorder.finishRecordingAsPicture()
        self._recorder = None

    def isNull(self):
        """Return whether any recording has been made or loaded."""
        return self._picture is None

    def boundingRect(self):
        """Return the assigned bounds or the recorded drawing bounds."""
        if self._bounds is not None:
            return QRect(self._bounds)
        if self._picture is None:
            return QRect()
        bounds = self._picture.cullRect()
        x, y = math.floor(bounds.left()), math.floor(bounds.top())
        return QRect(x, y, math.ceil(bounds.right()) - x, math.ceil(bounds.bottom()) - y)

    def setBoundingRect(self, r):
        """Override the logical bounds reported for this picture."""
        self._bounds = QRect(r)

    def width(self):
        """Return the width of the logical drawing bounds."""
        return type(self).boundingRect(self).width()

    def height(self):
        """Return the height of the logical drawing bounds."""
        return type(self).boundingRect(self).height()

    def play(self, painter):
        """Replay recorded operations using the target painter's transform and clip."""
        if type(self).isNull(self) or type(self).paintingActive(self) or not painter.isActive():
            return False
        painter._canvas.drawPicture(self._picture)
        return True

    def data(self):
        """Return the versioned Kestrel representation of the picture."""
        if type(self).isNull(self):
            return b""
        payload = bytes(self._picture.serialize())
        return _HEADER.pack(_MAGIC, *type(self).boundingRect(self).getRect(), len(payload)) + payload

    def size(self):
        """Return the serialized size in bytes."""
        return len(type(self).data(self))

    def setData(self, data, size=None):
        """Replace the picture with a valid Kestrel recording."""
        if type(self).paintingActive(self):
            return
        raw = bytes(data)[:size]
        if len(raw) < _HEADER.size:
            return
        magic, x, y, w, h, length = _HEADER.unpack_from(raw)
        if magic != _MAGIC or length != len(raw) - _HEADER.size:
            return
        try:
            result = skia.Picture.MakeFromData(skia.Data.MakeWithCopy(raw[_HEADER.size:]))
        except (ValueError, RuntimeError):
            return
        if result is not None:
            self._picture, self._bounds = result, QRect(x, y, w, h)

    @staticmethod
    def _accept_format(format):
        return format is None or (format.encode("ascii") if isinstance(format, str) else bytes(format)).lower() in (
            b"", b"kestrel", b"kestrelpic")

    def load(self, source, format=None):
        """Load a Kestrel picture from a filename or a readable binary device."""
        if not self._accept_format(format) or type(self).paintingActive(self):
            return False
        other = QPicture()
        try:
            if hasattr(source, "readAll"):
                raw = source.readAll()
            elif hasattr(source, "read"):
                raw = source.read()
            else:
                with open(os.fspath(source), "rb") as stream:
                    raw = stream.read()
            other.setData(raw)
        except (OSError, TypeError, ValueError):
            return False
        if other.isNull():
            return False
        self._picture, self._bounds = other._picture, other._bounds
        return True

    def save(self, destination, format=None):
        """Save the current recording to a filename or writable binary device."""
        if type(self).isNull(self) or type(self).paintingActive(self) or not self._accept_format(format):
            return False
        try:
            data = type(self).data(self)
            if hasattr(destination, "write"):
                return destination.write(data) in (None, len(data))
            with open(os.fspath(destination), "wb") as stream:
                return stream.write(data) == len(data)
        except (OSError, TypeError, ValueError, RuntimeError):
            return False

    def swap(self, other):
        """Exchange two inactive pictures."""
        if type(self).paintingActive(self) or other.paintingActive():
            raise RuntimeError("cannot swap pictures during painting")
        self._picture, other._picture = other._picture, self._picture
        self._bounds, other._bounds = other._bounds, self._bounds


class QPictureIO:
    """Compatibility placeholder for obsolete third-party picture handlers."""

    def __init__(self, *args, **kwargs):
        raise NotImplementedError("QPictureIO handlers are unavailable. Use QPicture.load or save.")
