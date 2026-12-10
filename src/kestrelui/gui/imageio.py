"""Still and animated image I/O through Skia's codecs."""

from abc import ABC, abstractmethod
from enum import IntEnum
from io import BytesIO
import os
import struct

import numpy as np
import skia

from kestrelui.core import QIODevice, QRect, QSize, Qt

from ._apng import animation as _png_animation, chunk as _png_chunk, chunks as _png_chunks
from .image import QImage, _decoded_format, _encoded_names, _format_name


_READ_FORMATS = (b"bmp", b"gif", b"ico", b"jpeg", b"jpg", b"png", b"svg", b"wbmp", b"webp")
_WRITE_FORMATS = (b"jpeg", b"jpg", b"png", b"webp")


def _file_bytes(filename):
    from kestrelui.core import QDir

    filename = QDir._resolve_search_path(os.fsdecode(filename))
    if filename.startswith(":"):
        from kestrelui.core.resource import QResource

        data = QResource._read(filename)
        if data is None:
            raise FileNotFoundError(filename)
        return bytes(data)
    with open(filename, "rb") as stream:
        return stream.read()


def _read_bytes(device, *, peek=False):
    if isinstance(device, QIODevice):
        if not device.isOpen() and not device.open(QIODevice.ReadOnly):
            raise OSError("Could not open the image device")
        if not device.isReadable():
            raise OSError("Image device is not readable")
        return bytes(device.peek(-1) if peek else device.readAll())
    if peek:
        position = device.tell()
        try:
            return bytes(device.read())
        finally:
            device.seek(position)
    return bytes(device.read())


def _write_bytes(device, filename, data):
    if device is None:
        with open(filename, "wb") as stream:
            return stream.write(data) == len(data)
    if isinstance(device, QIODevice) and not device.isOpen():
        if not device.open(QIODevice.WriteOnly):
            return False
    return device.write(data) in (None, len(data))


def _png_text(data):
    for tag, payload in _png_chunks(data):
        if tag == b"tEXt":
            key, sep, value = payload.partition(b"\0")
            if sep:
                yield key.decode("latin1"), value.decode("latin1")


def _text_chunk(key, value):
    raw_key, raw_value = key.encode("latin1"), value.encode("latin1")
    if not 1 <= len(raw_key) <= 79 or b"\0" in raw_key or b"\0" in raw_value:
        raise ValueError("Invalid PNG text entry")
    return _png_chunk(b"tEXt", raw_key + b"\0" + raw_value)


def _orient(pixels, origin):
    if origin >= 5:
        pixels = pixels.transpose(1, 0, 2)
    if origin in (2, 3, 6, 7):
        pixels = pixels[:, ::-1]
    if origin in (3, 4, 7, 8):
        pixels = pixels[::-1]
    return pixels


class QImageReader:
    """Read a file or binary device, with frame navigation and output geometry."""

    class ImageReaderError(IntEnum):
        """Reasons why an image could not be opened or decoded."""

        UnknownError, FileNotFoundError, DeviceError, UnsupportedFormatError, InvalidDataError = range(5)

    locals().update(ImageReaderError.__members__)

    def __init__(self, source=None, format=b"", *, fileName=None, device=None):
        self._filename = ""
        self._device = None
        self._format = _format_name(format)
        self._detect = True
        self._transform = False
        self._scaled = QSize()
        self._clip = QRect()
        self._scaled_clip = QRect()
        self._data = None
        self._reset()
        source = fileName if fileName is not None else device if device is not None else source
        if isinstance(source, (str, os.PathLike)):
            self.setFileName(source)
        elif source is not None:
            self.setDevice(source)

    def _reset(self):
        self._codec = self._svg = self._apng = None
        self._detected = b""
        self._frames = ()
        self._count = 0
        self._index = -1
        self._pending = 0
        self._pixels = None
        self._done = False
        self._error = self.UnknownError
        self._message = "Unknown error"

    def _fail(self, error, message):
        self._error, self._message = error, message
        return False

    def setFileName(self, filename):
        """Select a file and reset frame navigation."""
        self._filename, self._device = os.fsdecode(filename), None
        self._data = None
        self._reset()

    def fileName(self):
        """Return the selected filename."""
        return self._filename

    def setDevice(self, device):
        """Select a binary device and reset frame navigation."""
        self._filename, self._device = "", device
        self._data = None
        self._reset()

    def device(self):
        """Return the selected device, if supplied by the caller."""
        return self._device

    def setFormat(self, format):
        """Select the encoded format to accept."""
        self._format = _format_name(format)
        self._reset()

    def format(self):
        """Return the explicit format or the detected format."""
        if self._format:
            return self._format.lower()
        if self._open():
            return self._detected
        return b""

    def setAutoDetectImageFormat(self, enabled):
        """Set whether a format may be inferred from the filename or data."""
        self._detect = bool(enabled)
        self._reset()

    def autoDetectImageFormat(self):
        """Return whether format detection is enabled."""
        return self._detect

    def _open(self):
        if self._codec is not None or self._svg is not None:
            return True
        try:
            if self._data is None:
                if self._device is not None:
                    self._data = _read_bytes(self._device, peek=True)
                elif self._filename:
                    self._data = _file_bytes(self._filename)
                else:
                    return self._fail(self.DeviceError, "No image source was specified")
        except FileNotFoundError:
            return self._fail(self.FileNotFoundError, "Image file was not found")
        except (OSError, ValueError, TypeError):
            return self._fail(self.DeviceError, "Could not read the image source")

        name = self._format
        if not name and not self._detect:
            return self._fail(self.UnsupportedFormatError, "Image format detection is disabled")

        try:
            codec = skia.Codec.MakeFromData(self._data) if self._data else None
        except (RuntimeError, ValueError):
            codec = None
        if codec is not None:
            names = _encoded_names(codec.getEncodedFormat())
            if names and (not name or name in names):
                self._count = codec.getFrameCount()
                self._frames = codec.getFrameInfo()
                if names[0] == b"PNG" and self._count == 1:
                    try:
                        self._apng = _png_animation(self._data)
                    except (ValueError, struct.error):
                        return self._fail(self.InvalidDataError, "Invalid animated PNG data")
                self._codec = codec
                self._detected = names[0].lower()
                return True
        if not name or name == b"SVG":
            from .svg import QSvgRenderer

            renderer = QSvgRenderer(self._data)
            if renderer.isValid():
                self._svg, self._detected = renderer, b"svg"
                return True
        return self._fail(self.UnsupportedFormatError, "Unsupported image format")

    def size(self):
        """Return the encoded dimensions without output scaling or clipping."""
        if not self._open():
            return QSize()
        if self._svg is not None:
            return self._svg.defaultSize()
        return QSize(*self._codec.dimensions())

    def imageCount(self):
        """Return the number of frames, or zero on failure."""
        if not self._open():
            return 0
        if self._apng is not None:
            return len(self._apng.frames)
        return 1 if self._svg is not None else self._count

    def supportsAnimation(self):
        """Return whether this source uses a multi-frame codec."""
        return self._open() and (self._apng is not None or bool(self._frames))

    def loopCount(self):
        """Return extra repetitions, with -1 for an infinite loop."""
        if not self._open():
            return -1
        if self._apng is not None:
            return self._apng.repeats
        return 0 if self._svg is not None else self._codec.getRepetitionCount()

    def currentImageNumber(self):
        """Return the last read or explicitly selected frame, initially -1."""
        return self._index

    def nextImageDelay(self):
        """Return the display duration of the current or initial frame in milliseconds."""
        if not self._open():
            return -1
        index = max(0, self._index)
        if self._apng is not None:
            return self._apng.frames[index].delay
        return self._frames[index].fDuration if index < len(self._frames) else 0

    def jumpToImage(self, number):
        """Select a zero-based frame for the next read."""
        if not 0 <= number < self.imageCount():
            return False
        self._index = self._pending = number
        return True

    def jumpToNextImage(self):
        """Select the frame following the current frame."""
        return self.jumpToImage(self._index + 1)

    def canRead(self):
        """Return whether a frame is available for the next read."""
        return self._pending < self.imageCount()

    def _decode(self, index):
        codec = self._codec
        width, height = codec.dimensions()
        info = skia.ImageInfo.Make(width, height, skia.kRGBA_8888_ColorType,
                                   skia.kUnpremul_AlphaType)
        frames = self._frames
        chain = []
        last = self._pixels
        while True:
            if last is not None and last[0] == index:
                pixels = last[1].copy()
                break
            required = frames[index].fRequiredFrame if frames else -1
            chain.append((index, required))
            if required < 0:
                pixels = np.zeros((height, width, 4), dtype=np.uint8)
                break
            index = required
        for index, required in reversed(chain):
            options = skia.Codec.Options()
            options.fFrameIndex = index
            options.fPriorFrame = required
            if codec.getPixels(info, pixels, width * 4, options) != skia.Codec.kSuccess:
                return QImage()
        if chain:
            self._pixels = (chain[0][0], pixels)
        if self._transform:
            pixels = _orient(pixels, int(codec.getOrigin()))
        format = QImage.Format_ARGB32 if frames else _decoded_format(self._data, codec, pixels)
        return QImage._from_rgba(pixels, format)

    def read(self, image=None):
        """Decode the next frame, optionally replacing a supplied image on success."""
        result = QImage()
        if self.canRead():
            try:
                if self._svg is not None:
                    size = self._scaled if self._clip.isNull() else QSize()
                    result = self._svg._rasterize(size)
                elif self._apng is not None:
                    pixels = self._apng.decode(self._pending)
                    if self._transform:
                        pixels = _orient(pixels, int(self._codec.getOrigin()))
                    result = QImage._from_rgba(pixels, QImage.Format_ARGB32)
                else:
                    result = self._decode(self._pending)
                if not result.isNull():
                    if not self._clip.isNull():
                        result = result.copy(self._clip)
                    if not self._scaled.isEmpty() and result.size() != self._scaled:
                        result = result.scaled(self._scaled, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                    if not self._scaled_clip.isNull():
                        result = result.copy(self._scaled_clip)
                    if not self._done and self._device is not None:
                        self._device.read(len(self._data))
                    self._done = True
                    self._index = self._pending
                    self._pending += 1
            except (OSError, RuntimeError, TypeError, ValueError, OverflowError):
                result = QImage()
        if result.isNull() and self._error == self.UnknownError:
            self._fail(self.InvalidDataError, "Could not decode the requested image frame")
        if image is None:
            return result
        if result.isNull() or image.paintingActive():
            return False
        image._replace(result, share=True)
        return True

    def setScaledSize(self, size):
        """Set the output size before the final scaled clip is applied."""
        self._scaled = QSize(size)

    def scaledSize(self):
        """Return the requested output size."""
        return QSize(self._scaled)

    def setClipRect(self, rect):
        """Set the source crop applied before scaling."""
        self._clip = QRect(rect)

    def clipRect(self):
        """Return the source crop."""
        return QRect(self._clip)

    def setScaledClipRect(self, rect):
        """Set the crop applied after scaling."""
        self._scaled_clip = QRect(rect)

    def scaledClipRect(self):
        """Return the crop applied after scaling."""
        return QRect(self._scaled_clip)

    def setAutoTransform(self, enabled):
        """Enable applying EXIF orientation to decoded pixels."""
        self._transform = bool(enabled)

    def autoTransform(self):
        """Return whether EXIF orientation is applied on read."""
        return self._transform

    def error(self):
        """Return the last reader error code."""
        return self._error

    def errorString(self):
        """Return a human-readable reader error."""
        return self._message

    def textKeys(self):
        """Return the names of available PNG text fields."""
        return list(self._text())

    def text(self, key):
        """Return a Latin-1 PNG tEXt field, or an empty string."""
        return self._text().get(key, "")

    def _text(self):
        if self._open() and self._detected == b"png":
            return dict(_png_text(self._data))
        return {}

    @staticmethod
    def supportedImageFormats():
        """Return the format names accepted by the built-in decoders."""
        return list(_READ_FORMATS)

    @staticmethod
    def supportedMimeTypes():
        """Return MIME types for the built-in decoders."""
        return [b"image/bmp", b"image/gif", b"image/jpeg", b"image/png", b"image/svg+xml",
                b"image/vnd.microsoft.icon", b"image/vnd.wap.wbmp", b"image/webp"]

    @staticmethod
    def imageFormat(source):
        """Detect the encoded image format without advancing the input device."""
        return QImageReader(source).format()


class QImageWriter:
    """Encode a QImage as PNG, JPEG or WebP to a file or binary device."""

    class ImageWriterError(IntEnum):
        """Reasons why writing failed."""

        UnknownError, DeviceError, UnsupportedFormatError, InvalidImageError = range(4)

    locals().update(ImageWriterError.__members__)

    def __init__(self, source=None, format=b"", *, fileName=None, device=None):
        self._format = _format_name(format)
        self._filename, self._device = "", None
        self._quality = self._compression = -1
        self._optimized = self._progressive = False
        self._text = {}
        self._error, self._message = self.UnknownError, "Unknown error"
        source = fileName if fileName is not None else device if device is not None else source
        if isinstance(source, (str, os.PathLike)):
            self.setFileName(source)
        elif source is not None:
            self.setDevice(source)

    def setFileName(self, filename):
        """Select a file destination."""
        self._filename, self._device = os.fsdecode(filename), None

    def fileName(self):
        """Return the selected filename."""
        return self._filename

    def setDevice(self, device):
        """Select a binary output device."""
        self._filename, self._device = "", device

    def device(self):
        """Return the selected output device."""
        return self._device

    def setFormat(self, format):
        """Select an explicit output format."""
        self._format = _format_name(format)

    def format(self):
        """Return the format name, falling back to the filename suffix."""
        return (self._format or _format_name(os.path.splitext(self._filename)[1][1:])).lower()

    def setQuality(self, quality):
        """Set encoding quality, with -1 selecting the default."""
        self._quality = int(quality)

    def quality(self):
        """Return the encoding quality setting."""
        return self._quality

    def setCompression(self, compression):
        """Store the compression preference for encoder compatibility."""
        self._compression = int(compression)

    def compression(self):
        """Return the stored compression preference."""
        return self._compression

    def setOptimizedWrite(self, enabled):
        """Store the optimized-write preference."""
        self._optimized = bool(enabled)

    def optimizedWrite(self):
        """Return the stored optimized-write preference."""
        return self._optimized

    def setProgressiveScanWrite(self, enabled):
        """Store the progressive-scan preference."""
        self._progressive = bool(enabled)

    def progressiveScanWrite(self):
        """Return the stored progressive-scan preference."""
        return self._progressive

    def setText(self, key, text):
        """Store a Latin-1 PNG text entry for the next write."""
        self._text[str(key)] = str(text)

    def error(self):
        """Return the last writer error code."""
        return self._error

    def errorString(self):
        """Return a human-readable writer error."""
        return self._message

    def _fail(self, error, message):
        self._error, self._message = error, message
        return False

    def canWrite(self):
        """Return whether a destination and supported format are set."""
        if self._device is None and not self._filename:
            return self._fail(self.DeviceError, "No image destination was specified")
        if self.format() not in _WRITE_FORMATS:
            return self._fail(self.UnsupportedFormatError, "Unsupported image output format")
        return True

    def write(self, image):
        """Encode and write image, returning True on success."""
        if not self.canWrite():
            return False
        if image.isNull():
            return self._fail(self.InvalidImageError, "Cannot write a null image")
        stream = BytesIO()
        if not image.save(stream, self.format(), self._quality):
            return self._fail(self.InvalidImageError, "Could not encode image pixels")
        data = stream.getvalue()
        try:
            if self.format() == b"png" and self._text:
                chunks = b"".join(_text_chunk(key, value) for key, value in self._text.items())
                data = data[:-12] + chunks + data[-12:]
        except ValueError as error:
            return self._fail(self.InvalidImageError, str(error))
        try:
            if _write_bytes(self._device, self._filename, data):
                return True
        except (OSError, ValueError, TypeError):
            pass
        return self._fail(self.DeviceError, "Could not write to the image destination")

    @staticmethod
    def supportedImageFormats():
        """Return the format names supported by the Skia writer."""
        return list(_WRITE_FORMATS)

    @staticmethod
    def supportedMimeTypes():
        """Return MIME types for the built-in encoders."""
        return [b"image/jpeg", b"image/png", b"image/webp"]


class QImageIOHandler(ABC):
    """Abstract image handler interface. The reader and writer have no plugin registry."""

    def __init__(self):
        self._device = None
        self._format = b""

    def setDevice(self, device):
        """Associate an I/O device with this handler."""
        self._device = device

    def device(self):
        """Return the associated I/O device."""
        return self._device

    def setFormat(self, format):
        """Set the handler's format identifier."""
        self._format = _format_name(format).lower()

    def format(self):
        """Return the handler's format identifier."""
        return self._format

    @abstractmethod
    def canRead(self):
        """Return whether this handler recognizes the device content."""
        raise NotImplementedError

    @abstractmethod
    def read(self, image):
        """Decode into the supplied image and return success."""
        raise NotImplementedError

    def write(self, image):
        """Return False by default for read-only handlers."""
        return False
