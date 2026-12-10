"""Raster images, pixmaps and monochrome bitmaps."""

import math
import os
import struct
import sys
from itertools import count as _count
from weakref import WeakSet as _WeakSet
from enum import IntEnum

import skia

from kestrelui._lazy import exports as _exports
from kestrelui.core import QPoint, QRect, QRectF, QSize, Qt
from kestrelui.core.geometry import _round

from .color import QColor
from .colorspace import QColorSpace, _png_profile
from .pixelformat import QPixelFormat
from .paintdevice import QPaintDevice


__getattr__, __dir__ = _exports(globals(), aliases={"np": ("numpy", None)}, wildcard=True)


class _ImageFormat(IntEnum):
    """Pixel layouts available for images."""

    Format_Invalid = 0
    Format_Mono = 1
    Format_Indexed8 = 3
    Format_RGB32 = 4
    Format_ARGB32 = 5
    Format_ARGB32_Premultiplied = 6
    Format_RGB888 = 13
    Format_RGBA8888 = 17
    Format_RGBA8888_Premultiplied = 18
    Format_Grayscale8 = 24
    Format_A2BGR30_Premultiplied = 20
    Format_A2RGB30_Premultiplied = 22
    Format_ARGB4444_Premultiplied = 15
    Format_ARGB6666_Premultiplied = 10
    Format_ARGB8555_Premultiplied = 12
    Format_ARGB8565_Premultiplied = 8
    Format_Alpha8 = 23
    Format_BGR30 = 19
    Format_BGR888 = 29
    Format_Grayscale16 = 28
    Format_MonoLSB = 2
    Format_RGB16 = 7
    Format_RGB30 = 21
    Format_RGB444 = 14
    Format_RGB555 = 11
    Format_RGB666 = 9
    Format_RGBA64 = 26
    Format_RGBA64_Premultiplied = 27
    Format_RGBX64 = 25
    Format_RGBX8888 = 16


_F = _ImageFormat
_DEPTH = {
    _F.Format_Mono: 1, _F.Format_MonoLSB: 1, _F.Format_Indexed8: 8, _F.Format_RGB32: 32,
    _F.Format_ARGB32: 32, _F.Format_ARGB32_Premultiplied: 32,
    _F.Format_RGB888: 24, _F.Format_RGBX8888: 32, _F.Format_RGBA8888: 32,
    _F.Format_RGBA8888_Premultiplied: 32, _F.Format_Grayscale8: 8,
}
_MONO = {_F.Format_Mono, _F.Format_MonoLSB}
_INDEXED = {*_MONO, _F.Format_Indexed8}
_PREMUL = {_F.Format_ARGB32_Premultiplied, _F.Format_RGBA8888_Premultiplied}
_NATIVE = {_F.Format_RGB32, _F.Format_ARGB32, _F.Format_ARGB32_Premultiplied}
_OPAQUE_32 = {_F.Format_RGB32, _F.Format_RGBX8888}
_ALPHA = {*_PREMUL, _F.Format_ARGB32, _F.Format_RGBA8888}
_NATIVE_ORDER = (2, 1, 0, 3) if sys.byteorder == "little" else (3, 0, 1, 2)
_FROM_NATIVE = tuple(_NATIVE_ORDER.index(i) for i in range(4))
_ENCODERS = {b"PNG": skia.kPNG, b"JPG": skia.kJPEG, b"JPEG": skia.kJPEG, b"WEBP": skia.kWEBP}


def _sampling(mode):
    return skia.SamplingOptions(skia.FilterMode.kLinear if mode == Qt.SmoothTransformation
                                else skia.FilterMode.kNearest)


def _scaled_size(width, height, target, aspect):
    tw, th = target.width(), target.height()
    if aspect == Qt.IgnoreAspectRatio or min(width, height, tw, th) <= 0:
        return tw, th
    factor = (min if aspect == Qt.KeepAspectRatio else max)(tw / width, th / height)
    return max(1, _round(width * factor)), max(1, _round(height * factor))


def _format_name(value):
    return value.encode("ascii").upper() if isinstance(value, str) else bytes(value or b"").upper()


def _packed(rgba):
    r, g, b, a = map(int, rgba)
    return a << 24 | r << 16 | g << 8 | b


def _gray(rgb):
    import numpy as np

    r, g, b = np.moveaxis(rgb.astype(np.uint16), -1, 0)
    return (11*r + 16*g + 5*b) // 32


class QImage(QPaintDevice):
    """A raster image with addressable scanlines and an explicit pixel format."""

    __slots__ = ("_width", "_height", "_format", "_stride", "_data", "_dpr", "_table",
                 "_surface", "_staged", "_color_space", "_density", "_offset", "_text", "_identity", "__dict__", "__weakref__")

    _serials = _count(1)

    Format = _ImageFormat
    locals().update(Format.__members__)

    class InvertMode(IntEnum):
        """Select the channels affected by pixel inversion."""

        InvertRgb, InvertRgba = range(2)

    InvertRgb, InvertRgba = InvertMode

    def __init__(self, *args, size=None, devicePixelRatio=1.):
        super().__init__()
        self._width = self._height = self._stride = 0
        self._format = self.Format_Invalid
        self._data = bytearray()
        self._dpr = 1.
        self._table = ()
        self._surface = self._staged = None
        self._color_space = QColorSpace()
        self._density = (3937, 3937)
        self._offset = QPoint()
        self._text = {}
        self._identity = None
        if not args:
            return
        first = args[0]
        if len(args) == 1 and isinstance(first, QImage):
            self._replace(first)
        elif isinstance(first, (str, os.PathLike)):
            type(self).load(self, *args, size=size, devicePixelRatio=devicePixelRatio)
        elif isinstance(first, QSize):
            self._allocate(first.width(), first.height(), args[1])
        elif len(args) == 3:
            self._allocate(*args)
        elif len(args) in (4, 5):
            pixels, width, height, *rest = args
            stride = rest[0] if len(rest) == 2 else None
            self._allocate(width, height, rest[-1], stride, pixels)
        else:
            raise TypeError("expected a size, an image, a filename or a pixel buffer")

    def _allocate(self, width, height, format, stride=None, pixels=None):
        try:
            format = self.Format(format)
        except ValueError:
            return
        if width <= 0 or height <= 0 or format not in _DEPTH:
            return
        minimum = (width * _DEPTH[format] + 7) // 8
        if stride is None:
            stride = (minimum + 3) & ~3
        if stride < minimum:
            return
        if pixels is None:
            data = bytearray(stride * height)
        else:
            full = stride * height
            if isinstance(pixels, int):
                from kestrelui._pointer import voidptr

                if not pixels:
                    return
                pixels = voidptr(pixels, full)
            view = memoryview(pixels).cast("B")
            if len(view) < stride * (height-1) + minimum:
                return
            if view.readonly or len(view) < full:
                data = bytearray(full)
                data[:min(len(view), full)] = view[:full]
            else:
                data = view[:full]
        self._width, self._height, self._stride, self._format = width, height, stride, format
        self._data = data
        if format in _MONO:
            self._table = (0xFF000000, 0xFFFFFFFF)
        if format in _OPAQUE_32 and pixels is None:
            self._array()[..., _FROM_NATIVE[3] if format in _NATIVE else 3] = 255

    def _replace(self, image, *, share=False):
        image._sync_staged()
        self._width, self._height = image._width, image._height
        self._format, self._stride, self._dpr = image._format, image._stride, image._dpr
        self._table = image._table
        image._copy_metadata(self)
        self._data = image._data if share else bytearray(image._data)
        self._changed()
        if not type(image).isNull(image):
            self._identity = image._cache_identity()
            self._identity[1].add(self)


    def _cache_identity(self):
        if self._identity is None:
            self._identity = next(self._serials), _WeakSet((self,))
        return self._identity

    def _changed(self):
        if self._identity is not None:
            self._identity[1].discard(self)
            self._identity = None

    def cacheKey(self):
        """Return the cache identifier shared by unchanged copies."""
        return 0 if type(self).isNull(self) else self._cache_identity()[0]

    def isDetached(self):
        """Return whether this non-null image has no unmodified copies."""
        return not type(self).isNull(self) and (self._identity is None or len(self._identity[1]) == 1)

    def detach(self):
        """Make the image independent of an external pixel buffer and any copies."""
        if not type(self).isNull(self):
            self._sync_staged()
            if self._surface is None and isinstance(self._data, memoryview):
                self._data = bytearray(self._data)
            self._changed()

    def _copy_metadata(self, target):
        target._color_space = QColorSpace(self._color_space)
        target._density = self._density
        target._offset = QPoint(self._offset)
        target._text = self._text.copy()
        return target

    def devType(self):
        """Return the raster-image paint-device identifier."""
        return 3

    def metric(self, metric):
        """Return dimensions and resolution in the requested paint-device units."""
        if type(self).isNull(self):
            return 0
        x, y = self._density
        return {
            1: self._width, 2: self._height, 3: _round(self._width * 1000 / x),
            4: _round(self._height * 1000 / y), 5: len(self._table), 6: type(self).depth(self),
            7: _round(x * .0254), 8: _round(y * .0254),
            9: _round(x * .0254), 10: _round(y * .0254),
            11: int(self._dpr), 12: _round(self._dpr * 65536),
        }.get(int(metric), 0)

    def dotsPerMeterX(self):
        """Return horizontal pixel density, or zero for a null image."""
        return self._density[0] if not type(self).isNull(self) else 0

    def dotsPerMeterY(self):
        """Return vertical pixel density, or zero for a null image."""
        return self._density[1] if not type(self).isNull(self) else 0

    def setDotsPerMeterX(self, value):
        """Set horizontal pixel density in dots per meter."""
        if value > 0 and not type(self).isNull(self):
            self._changed()
            self._density = (int(value), self._density[1])

    def setDotsPerMeterY(self, value):
        """Set vertical pixel density in dots per meter."""
        if value > 0 and not type(self).isNull(self):
            self._changed()
            self._density = (self._density[0], int(value))

    def offset(self):
        """Return a copy of the image's metadata offset."""
        return QPoint(self._offset)

    def setOffset(self, offset):
        """Store the picture's offset relative to other images."""
        if not type(self).isNull(self):
            self._changed()
            self._offset = QPoint(offset)

    def textKeys(self):
        """Return the stored image text keys in alphabetical order."""
        return sorted(self._text)

    def text(self, key=""):
        """Return text for one key or a formatted summary of all entries."""
        if key:
            return self._text.get(key, "")
        return "\n\n".join(f"{key}: {' '.join(self._text[key].split())}" for key in type(self).textKeys(self))

    def setText(self, key, text):
        """Set an image text metadata entry."""
        if not type(self).isNull(self):
            self._changed()
            self._text[str(key)] = str(text)

    def swap(self, other):
        """Exchange the contents and metadata of two inactive images."""
        if self._surface is not None or other._surface is not None:
            raise RuntimeError("cannot swap an image during painting")
        if self is other:
            return
        for image in (self, other):
            if image._identity is not None:
                image._identity[1].discard(image)
        for name in self.__slots__:
            if name not in ("__dict__", "__weakref__"):
                first, second = getattr(self, name), getattr(other, name)
                setattr(self, name, second)
                setattr(other, name, first)
        for image in (self, other):
            if image._identity is not None:
                image._identity[1].add(image)

    def width(self):
        """Return the width in pixels."""
        return self._width

    def height(self):
        """Return the height in pixels."""
        return self._height

    def size(self):
        """Return the image dimensions."""
        return QSize(self._width, self._height)

    def rect(self):
        """Return the pixel bounds of the image."""
        return QRect(0, 0, self._width, self._height)

    def format(self):
        """Return the format of the pixel buffer."""
        return self._format

    def pixelFormat(self):
        """Describe the storage format of this image."""
        return type(self).toPixelFormat(self._format)

    @staticmethod
    def toPixelFormat(format):
        """Return a channel description for a supported image format."""
        pixel = QPixelFormat
        if format not in _DEPTH:
            return pixel()
        if format in _INDEXED or format == _F.Format_Grayscale8:
            model = pixel.Indexed if format in _INDEXED else pixel.Grayscale
            return pixel(model, _DEPTH[format], typeInterpretation=pixel.UnsignedByte,
                         byteOrder={_F.Format_Mono: pixel.BigEndian, _F.Format_MonoLSB: pixel.LittleEndian}
                         .get(format, pixel.CurrentSystemEndian))
        native = format in _NATIVE
        return pixel(pixel.RGB, 8, 8, 8, alphaSize=0 if format == _F.Format_RGB888 else 8,
                     alphaUsage=pixel.UsesAlpha if format in _ALPHA else pixel.IgnoresAlpha,
                     alphaPosition=pixel.AtBeginning if native else pixel.AtEnd,
                     premultiplied=pixel.Premultiplied if format in _PREMUL else pixel.NotPremultiplied,
                     typeInterpretation=pixel.UnsignedInteger if native else pixel.UnsignedByte)

    @staticmethod
    def toImageFormat(format):
        """Find the supported image format matching a pixel description."""
        return next((candidate for candidate in _DEPTH if QImage.toPixelFormat(candidate) == format),
                    QImage.Format_Invalid)

    def colorSpace(self):
        """Return the assigned profile or an invalid color space for untagged images."""
        return QColorSpace(self._color_space)

    def setColorSpace(self, colorSpace):
        """Assign a profile while preserving the stored component values."""
        self._changed()
        if type(self).paintingActive(self):
            raise RuntimeError("cannot change the color space during painting")
        self._color_space = QColorSpace(colorSpace)

    def convertToColorSpace(self, colorSpace):
        """Convert tagged image pixels to the target space in place."""
        if type(self).paintingActive(self):
            raise RuntimeError("cannot convert the color space during painting")
        if type(self).isNull(self) or not colorSpace.isValid() or not self._color_space.isValid():
            return
        transform = self._color_space.transformationToColorSpace(colorSpace)
        if not transform.isIdentity():
            if self._format in _INDEXED:
                self._table = tuple(transform.map(color) for color in self._table)
            else:
                self._write_rgba(transform._rgba(self._rgba()))
        type(self).setColorSpace(self, colorSpace)

    def convertedToColorSpace(self, colorSpace):
        """Return a converted copy, or a null image if either space is invalid."""
        if not self._color_space.isValid() or not colorSpace.isValid():
            return QImage()
        result = QImage(self)
        result.convertToColorSpace(colorSpace)
        return result

    def applyColorTransform(self, transform):
        """Apply a color transform to the stored pixel values."""
        if type(self).paintingActive(self):
            raise RuntimeError("cannot transform pixels during painting")
        if type(self).isNull(self) or transform.isIdentity():
            return
        if self._format in _INDEXED:
            self._table = tuple(transform.map(color) for color in self._table)
        else:
            self._write_rgba(transform._rgba(self._rgba()))

    def depth(self):
        """Return the number of bits per pixel."""
        return _DEPTH.get(self._format, 0)

    def bitPlaneCount(self):
        """Return the number of pixel bits carrying color and alpha data."""
        return 24 if self._format in _OPAQUE_32 else type(self).depth(self)

    def bytesPerLine(self):
        """Return the row stride, including padding."""
        return self._stride

    def sizeInBytes(self):
        """Return the size of the full image buffer."""
        return len(self._data)

    byteCount = sizeInBytes

    def bits(self):
        """Return a writable view of the full pixel buffer."""
        from kestrelui._pointer import voidptr

        self._sync_staged()
        self._changed()
        return voidptr(self._data, len(self._data))

    def constBits(self):
        """Return a read-only view of the full pixel buffer."""
        from kestrelui._pointer import _ConstImageBytes

        self._sync_staged()
        return _ConstImageBytes(memoryview(self._data).toreadonly())

    def scanLine(self, y):
        """Return a writable view of one row, including its padding."""
        self._sync_staged()
        self._changed()
        return memoryview(self._data)[y*self._stride:(y+1)*self._stride]

    def constScanLine(self, y):
        """Return a read-only view of one row."""
        self._sync_staged()
        return memoryview(self._data)[y*self._stride:(y+1)*self._stride].toreadonly()

    def devicePixelRatio(self):
        """Return the image's physical pixels per logical unit."""
        return self._dpr

    def setDevicePixelRatio(self, ratio):
        """Set the physical-to-logical pixel ratio."""
        if math.isfinite(ratio) and ratio > 0:
            self._changed()
            self._dpr = float(ratio)

    def isNull(self):
        """Return whether this image has no allocated pixels."""
        return not self._width

    def hasAlphaChannel(self):
        """Return whether the format or colour table can store alpha."""
        return self._format in _ALPHA or any(color >> 24 != 255 for color in self._table)

    def allGray(self):
        """Check that every pixel or indexed palette entry is gray."""
        import numpy as np

        if self._format in _INDEXED:
            return all((c >> 16) & 255 == (c >> 8) & 255 == c & 255 for c in self._table)
        if type(self).isNull(self) or self._format == self.Format_Grayscale8:
            return True
        rgb = self._rgba()[..., :3]
        return bool(np.all(rgb == rgb[..., :1]))

    def isGrayscale(self):
        """Check that the format and palette represent grayscale pixels."""
        if self._format in _MONO:
            return False
        if self._format == self.Format_Indexed8:
            return all((0xff000000 | n * 0x010101) == (color | 0xff000000)
                       for n, color in enumerate(self._table))
        return not type(self).isNull(self) and type(self).allGray(self)

    def rgbSwapped(self):
        """Return an image with its red and blue channels exchanged."""
        if type(self).isNull(self):
            return QImage()
        if self._format in _INDEXED:
            result = QImage(self)
            result.setColorTable((c & 0xff00ff00) | (c & 255) << 16 | (c >> 16) & 255
                                 for c in self._table)
            return result
        rgba = self._rgba()[..., [2, 1, 0, 3]]
        return self._copy_metadata(self._from_rgba(rgba, self._format, self._dpr))

    def invertPixels(self, mode=InvertRgb):
        """Invert the RGB channels and optionally the alpha channel in place."""
        self._changed()
        if type(self).isNull(self):
            return
        mode = self.InvertMode(mode)
        if self._format in _INDEXED:
            self._array()[...] ^= 255
        else:
            rgba = self._rgba()
            rgba[..., :4 if mode == self.InvertRgba else 3] ^= 255
            self._write_rgba(rgba)
            self._refresh_staged()

    def _mask(self, array, *, reverse=False):
        import numpy as np

        result = QImage(type(self).size(self), self.Format_MonoLSB)
        result._dpr = self._dpr
        if reverse:
            result._table = result._table[::-1]
        result._array()[...] = np.packbits(array, axis=1, bitorder="little")
        return result

    def createAlphaMask(self, flags=Qt.AutoColor):
        """Convert image alpha into a one-bit bitmap with a white background."""
        if type(self).isNull(self) or self._format in _OPAQUE_32 or self._format == self.Format_RGB888:
            return QImage()
        return self._mask(self._rgba()[..., 3] >= 128, reverse=True)

    def createMaskFromColor(self, color, mode=Qt.MaskInColor):
        """Build a binary mask by comparing a packed ARGB color to each pixel."""
        import numpy as np

        if type(self).isNull(self):
            return QImage()
        matching = np.all(self._rgba() == QColor.fromRgba(color).getRgb(), axis=-1)
        rgba_layout = self._format in (self.Format_RGBX8888, self.Format_RGBA8888,
                                       self.Format_RGBA8888_Premultiplied)
        return self._mask(~matching if rgba_layout == (mode == Qt.MaskInColor) else matching)

    def createHeuristicMask(self, clipTight=True):
        """Mask off the corner color connected to the image boundary."""
        import numpy as np

        from collections import deque
        from collections import Counter

        if type(self).isNull(self):
            return QImage()
        rgb = self._rgba()[..., :3]
        corners = [tuple(rgb[y, x]) for y in (0, -1) for x in (0, -1)]
        background = Counter(corners).most_common(1)[0][0]
        eligible = np.all(rgb == background, axis=-1)
        mask = np.ones(eligible.shape, dtype=bool)
        w, h = self._width, self._height
        pending = deque((x, y) for x, y in (
            *((x, y) for x in range(w) for y in (0, h - 1)),
            *((x, y) for y in range(1, h - 1) for x in (0, w - 1)),
        ) if eligible[y, x])
        while pending:
            x, y = pending.popleft()
            if mask[y, x]:
                mask[y, x] = False
                pending.extend((a, b) for a, b in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                               if 0 <= a < w and 0 <= b < h and eligible[b, a] and mask[b, a])
        if not clipTight:
            original = mask.copy()
            mask[1:] |= original[:-1]
            mask[:-1] |= original[1:]
            mask[:, 1:] |= original[:, :-1]
            mask[:, :-1] |= original[:, 1:]
        return self._mask(mask, reverse=True)

    def _array(self):
        import numpy as np

        if type(self).depth(self) < 8:
            return np.ndarray((self._height, (self._width + 7) // 8), np.uint8, self._data,
                              strides=(self._stride, 1))
        channels = type(self).depth(self) // 8
        return np.ndarray((self._height, self._width, channels), np.uint8, self._data,
                          strides=(self._stride, channels, 1))

    def _bit_order(self):
        return "little" if self._format == self.Format_MonoLSB else "big"

    def _bit_shift(self, x):
        return x % 8 if self._format == self.Format_MonoLSB else 7 - x % 8

    def _indexes(self):
        import numpy as np

        if self._format in _MONO:
            return np.unpackbits(self._array(), axis=1, bitorder=self._bit_order())[:, :self._width]
        return self._array()[..., 0]

    def _rgba(self, *, straight=True):
        import numpy as np

        self._sync_staged()
        data = self._array()
        if self._format in _INDEXED:
            table = np.zeros((256, 4), np.uint8)
            table[:len(self._table)] = np.array([QColor.fromRgba(c).getRgb() for c in self._table],
                                                dtype=np.uint8).reshape(-1, 4)
            return table[self._indexes()]
        if self._format in _NATIVE:
            result = data[..., _FROM_NATIVE].copy()
        elif type(self).depth(self) != 32:
            result = np.empty((*data.shape[:2], 4), np.uint8)
            result[..., :3] = data
            result[..., 3] = 255
        else:
            result = data.copy()
        if self._format in _OPAQUE_32:
            result[..., 3] = 255
        if straight and self._format in _PREMUL:
            alpha = result[..., 3:4].astype(np.uint16)
            rgb = result[..., :3].astype(np.uint16)
            result[..., :3] = np.minimum(255, (rgb * 255 + alpha//2) // np.maximum(1, alpha))
            result[..., :3] *= alpha != 0
        return result

    def _write_rgba(self, rgba):
        import numpy as np

        data = self._array()
        if self._format in _INDEXED:
            self._write_indexed(rgba)
            return
        if self._format == self.Format_Grayscale8:
            data[..., 0] = _gray(rgba[..., :3])
            return
        if self._format == self.Format_RGB888:
            data[...] = rgba[..., :3]
            return
        data[...] = rgba[..., _NATIVE_ORDER] if self._format in _NATIVE else rgba
        alpha_index = _FROM_NATIVE[3] if self._format in _NATIVE else 3
        if self._format in _OPAQUE_32:
            data[..., alpha_index] = 255
        elif self._format in _PREMUL:
            alpha = rgba[..., 3:4].astype(np.uint16)
            rgb = (rgba[..., :3].astype(np.uint16) * alpha + 127) // 255
            for index, channel in enumerate(_FROM_NATIVE[:3] if self._format in _NATIVE else (0, 1, 2)):
                data[..., channel] = rgb[..., index]

    def _write_indexed(self, rgba):
        import numpy as np

        colors, indexes = np.unique(rgba.reshape(-1, 4), axis=0, return_inverse=True)
        if len(colors) > (2 if self._format in _MONO else 256):
            if self._format in _MONO:
                colors = np.array([[0, 0, 0, 255], [255, 255, 255, 255]], np.uint8)
                indexes = _gray(rgba[..., :3]) >= 128
            else:
                # A uniform 3:3:2 RGB cube gives stable palette indices.
                r, g, b = np.moveaxis(rgba[..., :3], -1, 0)
                indexes = (r & 224) | ((g & 224) >> 3) | (b >> 6)
                colors = np.array([((n >> 5)*255//7, ((n >> 2) & 7)*255//7,
                                    (n & 3)*85, 255) for n in range(256)], np.uint8)
        self._table = tuple(map(_packed, colors))
        indexes = indexes.reshape(self._height, self._width)
        data = self._array()
        if self._format in _MONO:
            data[...] = np.packbits(indexes, axis=1, bitorder=self._bit_order())
        else:
            data[..., 0] = indexes

    def colorTable(self):
        """Return the ARGB palette of an indexed image."""
        return list(self._table)

    def setColorTable(self, colors):
        """Replace the packed ARGB palette of an indexed image."""
        self._changed()
        if self._format in _INDEXED:
            limit = 2 if self._format in _MONO else 256
            self._table = tuple(int(color) & 0xFFFFFFFF for color in colors)[:limit]

    def colorCount(self):
        """Return the number of colours in the image's palette."""
        return len(self._table)

    def setColorCount(self, count):
        """Resize an indexed image's palette, initializing new entries to zero."""
        self._changed()
        if self._format in _INDEXED and count >= 0:
            target = min(count, 2 if self._format in _MONO else 256)
            self._table = self._table[:target] + (0,) * max(0, target - len(self._table))

    def color(self, index):
        """Return the packed ARGB value of one palette entry."""
        return self._table[index]

    def setColor(self, index, value):
        """Change one palette value, extending the palette if necessary."""
        self._changed()
        limit = 2 if self._format in _MONO else 256
        if self._format in _INDEXED and 0 <= index < limit:
            colors = list(self._table)
            colors.extend([0] * (index + 1 - len(colors)))
            colors[index] = value
            type(self).setColorTable(self, colors)

    def valid(self, *args):
        """Return whether a point lies within the image bounds."""
        x, y = _coordinates(args)
        return 0 <= x < self._width and 0 <= y < self._height

    def pixelIndex(self, *args):
        """Read the palette index of a pixel in an indexed image."""
        x, y = _coordinates(args)
        if self._format not in _INDEXED or not type(self).valid(self, x, y):
            return -1
        self._changed()
        offset = y * self._stride
        if self._format in _MONO:
            return (self._data[offset + x//8] >> self._bit_shift(x)) & 1
        return self._data[offset + x]

    def pixel(self, *args):
        """Read packed ARGB channels as stored by the image format."""
        x, y = _coordinates(args)
        if not type(self).valid(self, x, y):
            return 0x3039
        self._sync_staged()
        if self._format in _INDEXED:
            index = type(self).pixelIndex(self, x, y)
            return self._table[index] if index < len(self._table) else 0
        count = type(self).depth(self) // 8
        offset = y * self._stride + x * count
        value = self._data[offset:offset + count]
        if self._format in _NATIVE:
            pixel = int.from_bytes(value, sys.byteorder)
            return pixel | 0xFF000000 if self._format == self.Format_RGB32 else pixel
        if count == 4:
            packed = _packed(value)
            return packed | 0xFF000000 if self._format == self.Format_RGBX8888 else packed
        if count == 1:
            return _packed((value[0], value[0], value[0], 255))
        return _packed((*value, 255))

    def pixelColor(self, *args):
        """Read a pixel as a straight-alpha colour."""
        if not type(self).valid(self, *args):
            return QColor()
        rgba = type(self).pixel(self, *args)
        color = QColor.fromRgba(rgba)
        if self._format in _PREMUL:
            r, g, b, a = color.getRgb()
            return QColor(*(min(255, (c*255 + a//2)//a) for c in (r, g, b)), a) if a else QColor(Qt.transparent)
        return color

    def _pixel_bytes(self, value):
        r, g, b, a = ((value >> shift) & 255 for shift in (16, 8, 0, 24))
        if self._format in _NATIVE:
            if self._format == self.Format_RGB32:
                value |= 0xFF000000
            return (value & 0xFFFFFFFF).to_bytes(4, sys.byteorder)
        if self._format == self.Format_Grayscale8:
            return bytes(((r*11 + g*16 + b*5)//32,))
        if self._format == self.Format_RGB888:
            return bytes((r, g, b))
        return bytes((r, g, b, 255 if self._format == self.Format_RGBX8888 else a))

    def setPixel(self, *args):
        """Write packed ARGB channels or a palette index."""
        x, y = _coordinates(args[:-1])
        value = args[-1]
        if not type(self).valid(self, x, y):
            return
        self._sync_staged()
        offset = y * self._stride
        if self._format in _MONO:
            mask = 1 << self._bit_shift(x)
            index = offset + x//8
            self._data[index] = (self._data[index] & ~mask) | (mask if value & 1 else 0)
        elif self._format == self.Format_Indexed8:
            self._data[offset+x] = value & 255
        else:
            raw = self._pixel_bytes(value)
            offset += len(raw)*x
            self._data[offset:offset+len(raw)] = raw
        self._refresh_staged()

    def _raw_color(self, color):
        r, g, b, a = color.getRgb()
        if self._format in _PREMUL:
            return _packed((*((c*a + 127)//255 for c in (r, g, b)), a))
        return color.rgba()

    def setPixelColor(self, *args):
        """Write a colour, converting to the format's storage layout."""
        if self._format not in _INDEXED:
            type(self).setPixel(self, *args[:-1], self._raw_color(QColor(args[-1])))

    def fill(self, color):
        """Fill every pixel with a colour or a format-native integer."""
        if type(self).isNull(self):
            return
        self._changed()
        is_color = isinstance(color, (QColor, Qt.GlobalColor))
        value = self._raw_color(QColor(color)) if is_color else color
        data = self._array()
        if self._format in _MONO:
            data[...] = 255 if value & 1 else 0
        elif self._format == self.Format_Indexed8:
            data[...] = value & 255
        elif self._format == self.Format_Grayscale8 and not is_color:
            data[...] = value & 255
        else:
            data[...] = list(self._pixel_bytes(value))
        self._refresh_staged()

    def copy(self, *args):
        """Copy the image or an area, padding outside the source with zeros."""
        import numpy as np

        rect = (args[0] if len(args) == 1 else QRect(*args)) if args else type(self).rect(self)
        if rect.isNull():
            rect = type(self).rect(self)
        if type(self).isNull(self) or rect.isEmpty():
            return QImage()
        self._sync_staged()
        result = QImage(rect.size(), self._format)
        result._dpr, result._table = self._dpr, self._table
        self._copy_metadata(result)
        area = rect.intersected(type(self).rect(self))
        if area.isEmpty():
            return result
        x, y, w, h = area.getRect()
        dx, dy = x - rect.x(), y - rect.y()
        if self._format in _MONO:
            values = result._indexes().copy()
            values[dy:dy+h, dx:dx+w] = self._indexes()[y:y+h, x:x+w]
            result._array()[...] = np.packbits(values, axis=1, bitorder=self._bit_order())
        else:
            result._array()[dy:dy+h, dx:dx+w] = self._array()[y:y+h, x:x+w]
        return result

    def _skia_image(self):
        if type(self).isNull(self):
            return None
        self._sync_staged()
        if (self._format == self.Format_Grayscale8
                or (self._format in _ALPHA and (self._format not in _NATIVE or sys.byteorder == "little"))):
            info = self._image_info()
            return skia.Image.MakeRasterCopy(skia.Pixmap(info, self._data, self._stride))
        data = self._rgba()
        alpha = skia.kUnpremul_AlphaType if type(self).hasAlphaChannel(self) else skia.kOpaque_AlphaType
        return skia.Image.fromarray(data, skia.kRGBA_8888_ColorType, alpha, self._color_space._space, copy=True)

    def _image_info(self):
        if self._format == self.Format_Grayscale8:
            color = skia.kGray_8_ColorType
        elif self._format in _NATIVE:
            color = skia.kBGRA_8888_ColorType
        else:
            color = skia.kRGBA_8888_ColorType
        alpha = (skia.kPremul_AlphaType if self._format in _PREMUL
                 else skia.kUnpremul_AlphaType if self._format in _ALPHA
                 else skia.kOpaque_AlphaType)
        return skia.ImageInfo.Make(self._width, self._height, color, alpha, self._color_space._space)

    def _begin_paint(self):
        import numpy as np

        if type(self).isNull(self) or self._format in _INDEXED:
            return None
        self._changed()
        if self._format in _OPAQUE_32 or self._format == self.Format_RGB888 or (
                sys.byteorder != "little" and self._format in _NATIVE):
            if type(self).hasAlphaChannel(self):
                color_type, alpha_type = skia.kRGBA_8888_ColorType, skia.kUnpremul_AlphaType
            else:
                color_type, alpha_type = skia.kRGB_888x_ColorType, skia.kOpaque_AlphaType
            info = skia.ImageInfo.Make(self._width, self._height, color_type, alpha_type, self._color_space._space)
            self._staged = np.ascontiguousarray(self._rgba())
            self._surface = skia.Surface.MakeRasterDirect(info, self._staged, self._width * 4)
        else:
            self._surface = skia.Surface.MakeRasterDirect(self._image_info(), self._data, self._stride)
        return self._surface.getCanvas() if self._surface else None

    def _sync_staged(self):
        if self._staged is not None:
            self._write_rgba(self._staged)

    def _refresh_staged(self):
        if self._staged is not None:
            staged, self._staged = self._staged, None
            try:
                staged[...] = self._rgba()
            finally:
                self._staged = staged

    def _end_paint(self):
        self._sync_staged()
        self._surface = self._staged = None

    @classmethod
    def _from_rgba(cls, rgba, format, dpr=1., color_space=None):
        height, width = rgba.shape[:2]
        result = cls(width, height, format)
        result._dpr = dpr
        if color_space is not None:
            result._color_space = QColorSpace(color_space)
        if not type(result).isNull(result):
            result._write_rgba(rgba)
        return result

    def convertToFormat(self, format, flags=0):
        """Return a copy with pixels converted to the requested format."""
        if type(self).isNull(self):
            return QImage()
        if format == self._format:
            return QImage(self)
        result = self._from_rgba(self._rgba(), format, self._dpr, self._color_space)
        return result if type(result).isNull(result) else self._copy_metadata(result)

    def convertTo(self, format, flags=Qt.AutoColor):
        """Convert the image to another pixel format in place."""
        if self._format != format and self._surface is None:
            self._replace(type(self).convertToFormat(self, format, flags), share=True)

    def reinterpretAsFormat(self, format):
        """Change the format tag when both formats use the same number of bits."""
        self._changed()
        format = self.Format(format)
        if type(self).isNull(self) or _DEPTH.get(format) != type(self).depth(self) or self._surface is not None:
            return False
        self._format = format
        return True

    def setAlphaChannel(self, alphaChannel):
        """Multiply existing pixel alpha by the grayscale values of the supplied image."""
        import numpy as np

        if type(self).isNull(self) or alphaChannel.size() != type(self).size(self) or self._surface is not None:
            return
        rgba = self._rgba()
        alpha = _gray(alphaChannel._rgba()[..., :3]).astype(np.uint16)
        rgba[..., 3] = (rgba[..., 3].astype(np.uint16) * alpha + 127) // 255
        result = self._from_rgba(rgba, self.Format_ARGB32_Premultiplied, self._dpr)
        self._replace(self._copy_metadata(result), share=True)

    @staticmethod
    def trueMatrix(matrix, width, height):
        """Return the transform translated to put the image bounds at the origin."""
        from .transform import QTransform

        bounds = matrix.mapRect(QRectF(0, 0, width, height))
        return matrix * QTransform.fromTranslate(-math.floor(bounds.x()), -math.floor(bounds.y()))

    def transformed(self, matrix, mode=Qt.FastTransformation):
        """Return the raster mapped into the transformed image bounds."""
        import numpy as np

        if type(self).isNull(self) or not matrix.isInvertible():
            return QImage()
        if matrix.type() <= matrix.TxTranslate:
            return QImage(self)
        bounds = matrix.mapRect(QRectF(type(self).rect(self))).toAlignedRect()
        if bounds.isEmpty():
            return QImage()
        surface = skia.Surface.MakeRasterN32Premul(bounds.width(), bounds.height())
        if surface is None:
            return QImage()
        canvas = surface.getCanvas()
        canvas.clear(skia.ColorTRANSPARENT)
        canvas.concat(type(self).trueMatrix(matrix, type(self).width(self), type(self).height(self))._skia())
        canvas.drawImage(self._skia_image(), 0, 0, _sampling(mode))
        rgba = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType,
                                                    alphaType=skia.kUnpremul_AlphaType)
        format = self._format
        if self._format not in _ALPHA and not np.all(rgba[..., 3] == 255):
            format = self.Format_ARGB32_Premultiplied
        return self._copy_metadata(self._from_rgba(rgba, format, self._dpr))

    def smoothScaled(self, width, height):
        """Resize to exact dimensions with interpolated pixel sampling."""
        return type(self).scaled(self, width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)

    def scaled(self, *args, aspectRatioMode=Qt.IgnoreAspectRatio, transformMode=Qt.FastTransformation):
        """Resize to a target size with optional aspect and sampling modes."""
        if isinstance(args[0], QSize):
            size, *modes = args
        else:
            size, modes = QSize(*args[:2]), args[2:]
        aspect = modes[0] if modes else aspectRatioMode
        sampling = modes[1] if len(modes) > 1 else transformMode
        w, h = _scaled_size(self._width, self._height, size, aspect)
        if type(self).isNull(self) or w <= 0 or h <= 0:
            return QImage()
        if (w, h) == (self._width, self._height):
            return QImage(self)
        image = self._skia_image().resize(w, h, _sampling(sampling))
        rgba = image.toarray(colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kUnpremul_AlphaType)
        return self._copy_metadata(self._from_rgba(rgba, self._format, self._dpr))

    def scaledToWidth(self, width, mode=Qt.FastTransformation):
        """Resize to the given width while preserving aspect ratio."""
        height = max(1, _round(self._height * width / self._width)) if not type(self).isNull(self) else 0
        return type(self).scaled(self, width, height, Qt.IgnoreAspectRatio, mode)

    def scaledToHeight(self, height, mode=Qt.FastTransformation):
        """Resize to the given height while preserving aspect ratio."""
        width = max(1, _round(self._width * height / self._height)) if not type(self).isNull(self) else 0
        return type(self).scaled(self, width, height, Qt.IgnoreAspectRatio, mode)

    def mirrored(self, horizontal=False, vertical=True):
        """Return an image flipped horizontally, vertically, or both."""
        import numpy as np

        if type(self).isNull(self):
            return QImage()
        result = QImage(self)
        rows, cols = slice(None, None, -1 if vertical else 1), slice(None, None, -1 if horizontal else 1)
        if self._format in _MONO:
            result._array()[...] = np.packbits(self._indexes()[rows, cols], axis=1, bitorder=self._bit_order())
        else:
            result._array()[...] = self._array()[rows, cols]
        return result

    def load(self, filename, format=None, *, size=None, devicePixelRatio=1.):
        """Read a file, optionally choosing an SVG raster size and device-pixel ratio."""
        from kestrelui.core import QDir

        if type(self).paintingActive(self):
            return False
        filename = QDir._resolve_search_path(os.fsdecode(filename))
        if not format and filename.lower().endswith(".svg"):
            format = b"svg"
        try:
            if filename.startswith(":"):
                from kestrelui.core.resource import QResource

                return type(self).loadFromData(self, QResource._read(filename), format, size=size,
                                         devicePixelRatio=devicePixelRatio)
            with open(filename, "rb") as file:
                return type(self).loadFromData(self, file.read(), format, size=size, devicePixelRatio=devicePixelRatio)
        except OSError:
            self._replace(QImage(), share=True)
            return False

    def loadFromData(self, data, format=None, *, size=None, devicePixelRatio=1.):
        """Decode encoded image data and return whether it succeeded."""
        import numpy as np

        if type(self).paintingActive(self):
            return False
        result = QImage()
        try:
            name = _format_name(format)
            data = bytes(data)
            if name == b"SVG" or not name and data and data[:256].lstrip().startswith((b"<", b"\xef\xbb\xbf<")):
                from .svg import QSvgRenderer

                result = QSvgRenderer(data)._rasterize(size, devicePixelRatio)
            else:
                codec = skia.Codec.MakeFromData(data)
                if codec is not None and (not name or name in _encoded_names(codec.getEncodedFormat())):
                    w, h = codec.dimensions()
                    rgba = np.empty((h, w, 4), np.uint8)
                    space = codec.getInfo().colorSpace()
                    info = skia.ImageInfo.Make(w, h, skia.kRGBA_8888_ColorType, skia.kUnpremul_AlphaType, space)
                    if codec.getPixels(info, rgba, w * 4) == skia.Codec.kSuccess:
                        result = self._from_rgba(rgba, _decoded_format(data, codec, rgba),
                                                 color_space=QColorSpace._from_skia(space, _png_profile(data)))
        except (RuntimeError, ValueError, TypeError, OverflowError):
            pass
        self._replace(result, share=True)
        return not type(self).isNull(self)

    @classmethod
    def fromData(cls, data, format=None, *, size=None, devicePixelRatio=1.):
        """Create an image from encoded data."""
        result = cls()
        result.loadFromData(data, format, size=size, devicePixelRatio=devicePixelRatio)
        return result

    def save(self, destination, format=None, quality=-1):
        """Encode the image to a filename or a binary file-like object."""
        if type(self).isNull(self):
            return False
        try:
            is_file = hasattr(destination, "write")
            name = _format_name(format)
            if not name and not is_file:
                name = _format_name(os.path.splitext(os.fspath(destination))[1][1:])
            if name == b"BMP":
                data = self._bmp_data()
            elif name in _ENCODERS:
                default_quality = 75 if name in (b"JPEG", b"JPG") else 100
                encoded = self._skia_image().encodeToData(
                    _ENCODERS[name], default_quality if quality < 0 else min(100, quality))
                if encoded is None:
                    return False
                data = bytes(encoded)
            else:
                return False
            if is_file:
                return destination.write(data) in (None, len(data))
            with open(destination, "wb") as file:
                return file.write(data) == len(data)
        except (OSError, RuntimeError, ValueError, TypeError):
            return False

    def _bmp_data(self):
        import numpy as np

        stride = (self._width * 3 + 3) & ~3
        rows = np.zeros((self._height, stride), np.uint8)
        rows[:, :self._width * 3] = self._rgba()[::-1, :, 2::-1].reshape(self._height, -1)
        size = stride * self._height
        header = struct.pack("<2sIHHIIIIHHIIiiII", b"BM", 54 + size, 0, 0, 54,
                             40, self._width, self._height, 1, 24, 0, size, 0, 0, 0, 0)
        return header + rows.tobytes()


def _coordinates(args):
    return (args[0].x(), args[0].y()) if len(args) == 1 else tuple(args)


def _encoded_names(format):
    names = {skia.kPNG: (b"PNG",), skia.kJPEG: (b"JPEG", b"JPG"), skia.kWEBP: (b"WEBP",),
             skia.kBMP: (b"BMP",), skia.kGIF: (b"GIF",), skia.kICO: (b"ICO",),
             skia.kWBMP: (b"WBMP",)}
    return names.get(format, ())


def _decoded_format(data, codec, rgba):
    import numpy as np

    header = bytes(memoryview(data)[:32])
    kind = codec.getEncodedFormat()
    if kind == skia.kPNG and len(header) >= 26:
        depth, color_type = header[24:26]
        if color_type == 3:
            return _F.Format_Mono if depth == 1 else _F.Format_Indexed8
        if color_type == 0 and np.all(rgba[..., 3] == 255):
            return _F.Format_Mono if depth == 1 else _F.Format_Grayscale8
    if kind == skia.kGIF:
        return _F.Format_Indexed8
    if kind == skia.kBMP and len(header) >= 30:
        dib = int.from_bytes(header[14:18], "little")
        offset = 24 if dib == 12 else 28
        depth = int.from_bytes(header[offset:offset+2], "little")
        if depth <= 8:
            return _F.Format_Mono if depth == 1 else _F.Format_Indexed8
    return _F.Format_RGB32 if np.all(rgba[..., 3] == 255) else _F.Format_ARGB32


class QPixmap(QPaintDevice):
    """A raster paint device intended for repeated drawing."""

    __slots__ = ("_image",)

    def __init__(self, *args, size=None, devicePixelRatio=1.):
        super().__init__()
        if not args:
            self._image = QImage()
        elif isinstance(args[0], QPixmap):
            self._image = QImage(args[0]._image)
        elif isinstance(args[0], (str, os.PathLike)):
            self._image = QImage(*args, size=size, devicePixelRatio=devicePixelRatio)
        else:
            self._image = QImage(*args, QImage.Format_RGB32)

    @classmethod
    def fromImage(cls, image, flags=0):
        """Create a pixmap, preserving the image format when requested."""
        result = cls()
        result._image = (QImage(image) if flags & Qt.NoFormatConversion
                         else image.convertToFormat(QImage.Format_ARGB32_Premultiplied))
        return result

    @classmethod
    def fromImageReader(cls, reader, flags=Qt.AutoColor):
        """Decode the image reader's current image into a pixmap."""
        return cls() if reader is None else cls.fromImage(reader.read(), flags)

    def convertFromImage(self, image, flags=Qt.AutoColor):
        """Replace the pixels with a conversion of the supplied image."""
        if type(self).paintingActive(self):
            return False
        self._image = type(self).fromImage(image, flags)._image
        return not type(self).isNull(self)

    @staticmethod
    def defaultDepth():
        """Return the depth of the platform's default pixmap format."""
        return 32

    def devType(self):
        """Return the pixmap paint-device identifier."""
        return 2

    def metric(self, metric):
        """Return a requested device metric from the backing raster."""
        if int(metric) in (7, 8, 9, 10) and not type(self).isNull(self):
            return 96
        return self._image.metric(metric)

    def swap(self, other):
        """Exchange two pixmaps, preserving their backing raster formats."""
        if type(self).paintingActive(self) or other.paintingActive():
            raise RuntimeError("cannot swap a pixmap during painting")
        self._image, other._image = other._image, self._image

    def isQBitmap(self):
        """Return whether this pixmap is a monochrome bitmap."""
        return isinstance(self, QBitmap) and not type(self).isNull(self)

    def mask(self):
        """Return a bitmap with bits set where the pixmap has visible pixels."""
        import numpy as np

        if not type(self).hasAlphaChannel(self) or type(self).isNull(self):
            return QBitmap()
        alpha = self._image._rgba()[..., 3]
        if np.all(alpha == 255):
            return QBitmap()
        mask = QBitmap(type(self).size(self))
        mask.setDevicePixelRatio(type(self).devicePixelRatio(self))
        mask._image._array()[...] = np.packbits(alpha > 0, axis=1)
        return mask

    def createHeuristicMask(self, clipTight=True):
        """Build a bitmap from the background color along the pixmap edges."""
        import numpy as np

        mask = self._image.createHeuristicMask(clipTight)
        result = QBitmap(mask.size())
        if not mask.isNull():
            result.setDevicePixelRatio(mask.devicePixelRatio())
            result._image._array()[...] = np.packbits(mask._indexes(), axis=1)
        return result

    trueMatrix = staticmethod(QImage.trueMatrix)

    def transformed(self, matrix, mode=Qt.FastTransformation):
        """Return a pixmap mapped into the bounds of the transformed image."""
        image = self._image.transformed(matrix, mode)
        return type(self).fromImage(image, Qt.NoFormatConversion)

    def scroll(self, dx, dy, *rect):
        """Move pixels within a rectangle and return the newly exposed region."""
        import numpy as np

        from .region import QRegion

        if type(self).paintingActive(self):
            return QRegion()
        area = (rect[0] if len(rect) == 1 else QRect(*rect)).intersected(type(self).rect(self))
        target = area.translated(dx, dy).intersected(area)
        if not target.isEmpty() and (dx or dy):
            x, y, w, h = target.getRect()
            image = self._image
            if image._format in _MONO:
                bits = image._indexes()
                bits[y:y+h, x:x+w] = bits[y-dy:y-dy+h, x-dx:x-dx+w].copy()
                image._array()[...] = np.packbits(bits, axis=1, bitorder=image._bit_order())
            else:
                data = image._array()
                data[y:y+h, x:x+w] = data[y-dy:y-dy+h, x-dx:x-dx+w].copy()
        uncovered = QRegion(area).subtracted(QRegion(target))
        return uncovered if not uncovered.isEmpty() else None


    def cacheKey(self):
        """Return a cache key for the current pixmap contents."""
        return self._image.cacheKey()

    def detach(self):
        """Make this pixmap independent of its pixel and cache identity."""
        self._image.detach()

    def hasAlpha(self):
        """Return whether this pixmap stores alpha or represents a bitmap mask."""
        return type(self).hasAlphaChannel(self) and not type(self).isQBitmap(self)

    def toImage(self):
        """Return an independent copy of the underlying image."""
        return QImage(self._image)

    def width(self):
        """Return the width in pixels."""
        return type(self._image).width(self._image)

    def height(self):
        """Return the height in pixels."""
        return type(self._image).height(self._image)

    def size(self):
        """Return the width and height in pixels."""
        return self._image.size()

    def rect(self):
        """Return the pixel bounds of the pixmap."""
        return type(self._image).rect(self._image)

    def depth(self):
        """Return the number of bits per pixel."""
        return self._image.depth()

    def isNull(self):
        """Return whether this pixmap has any pixels."""
        return type(self._image).isNull(self._image)

    def hasAlphaChannel(self):
        """Return whether the pixmap's surface can store alpha."""
        return type(self._image).hasAlphaChannel(self._image)

    def devicePixelRatio(self):
        """Return the ratio of physical pixels to logical units."""
        return type(self._image).devicePixelRatio(self._image)

    def setDevicePixelRatio(self, ratio):
        """Set the ratio of physical pixels to logical units."""
        type(self._image).setDevicePixelRatio(self._image, ratio)

    def fill(self, color=Qt.white):
        """Fill the pixmap, enabling an alpha channel for translucent colors."""
        color = QColor(color)
        if not type(self).isNull(self) and color.alpha() < 255 and not type(self).hasAlphaChannel(self):
            self._image = type(self._image).convertToFormat(self._image, QImage.Format_ARGB32_Premultiplied)
        type(self._image).fill(self._image, color)

    def createMaskFromColor(self, maskColor, mode=Qt.MaskInColor):
        """Make a one-bit mask from pixels whose color matches maskColor."""
        import numpy as np

        if type(self).isNull(self):
            return QBitmap()
        rgba = self._image._rgba()
        bits = np.all(rgba == QColor(maskColor).getRgb(), axis=-1)
        if Qt.MaskMode(mode) == Qt.MaskInColor:
            bits = ~bits
        mask = QBitmap(type(self).size(self))
        mask.setDevicePixelRatio(type(self).devicePixelRatio(self))
        mask._image._array()[...] = np.packbits(bits, axis=1)
        return mask

    def setMask(self, mask):
        """Make pixels transparent where a same-size bitmap has a zero bit."""
        if not isinstance(mask, QBitmap):
            raise TypeError("expected a QBitmap")
        if type(self).isNull(self) or (not mask.isNull() and mask.size() != type(self).size(self)):
            return
        if type(self).paintingActive(self):
            raise RuntimeError("cannot set the pixmap mask during painting")
        rgba = self._image._rgba().copy()
        if mask.isNull():
            rgba[..., :3][rgba[..., 3] == 0] = 0
            rgba[..., 3] = 255
        else:
            rgba[..., 3] *= mask._image._indexes()
        image = self._image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        image._write_rgba(rgba)
        self._image = image

    def copy(self, *args):
        """Return a copy of the pixmap or an area of it."""
        return type(self).fromImage(self._image.copy(*args))

    def scaled(self, *args, **kwargs):
        """Resize the pixmap to the target dimensions."""
        return type(self).fromImage(self._image.scaled(*args, **kwargs))

    def scaledToWidth(self, width, mode=Qt.FastTransformation):
        """Resize to a width while preserving aspect ratio."""
        return type(self).fromImage(self._image.scaledToWidth(width, mode))

    def scaledToHeight(self, height, mode=Qt.FastTransformation):
        """Resize to a height while preserving aspect ratio."""
        return type(self).fromImage(self._image.scaledToHeight(height, mode))

    def load(self, filename, format=None, flags=0, *, size=None, devicePixelRatio=1.):
        """Load a pixmap from an image file."""
        if type(self).paintingActive(self):
            return False
        return self._image.load(filename, format, size=size, devicePixelRatio=devicePixelRatio)

    def loadFromData(self, data, format=None, flags=0, *, size=None, devicePixelRatio=1.):
        """Decode a pixmap from encoded bytes."""
        if type(self).paintingActive(self):
            return False
        return self._image.loadFromData(data, format, size=size, devicePixelRatio=devicePixelRatio)

    def save(self, destination, format=None, quality=-1):
        """Encode the pixmap to a filename or binary stream."""
        return self._image.save(destination, format, quality)

    def _skia_image(self):
        return self._image._skia_image()

    def _begin_paint(self):
        return self._image._begin_paint()

    def _end_paint(self):
        self._image._end_paint()


class QBitmap(QPixmap):
    """A minimal one-bit pixmap."""

    __slots__ = ()

    def __init__(self, *args):
        super().__init__(*args)
        if not type(self).isNull(self):
            self._image = self._image.convertToFormat(QImage.Format_Mono)

    @classmethod
    def fromImage(cls, image, flags=0):
        """Create a one-bit bitmap from an image."""
        result = cls()
        result._image = image.convertToFormat(QImage.Format_Mono)
        return result

    def clear(self):
        """Reset every bitmap pixel to colour zero."""
        self._image.fill(0)

    def fill(self, color=Qt.color0):
        """Fill the bitmap with colour zero or colour one."""
        self._image.fill(int(QColor(color).lightness() < 128))
