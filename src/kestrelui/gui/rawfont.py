"""Resolved font faces and glyph values for low-level text drawing."""

from dataclasses import replace
from enum import IntEnum, IntFlag
from functools import lru_cache
import math
import os

import skia
import uharfbuzz as hb

from kestrelui.core import QByteArray, QPointF, QRectF
from kestrelui.core.geometry import _round

from .font import QFont, _HINTING
from .image import QImage
from .path import QPainterPath
from .text.fonts import FontResolver, FontSpec, _FaceKey, _scale_x, defaultLocale
from .text.shaping import _UNITS, _face, _hb_font


@lru_cache(maxsize=16)
def _nominal_codepoints(key):
    font, (face, _) = _hb_font(key, 1., 1.)
    reverse = {}
    for codepoint in face.unicodes:
        glyph = font.get_nominal_glyph(codepoint)
        if glyph:
            reverse.setdefault(glyph, codepoint)
    return reverse


def _position_nominal_glyphs(font, key, ids):
    codepoints = _nominal_codepoints(key)
    if not all(glyph in codepoints for glyph in ids):
        return None
    buffer = hb.Buffer()
    buffer.add_codepoints([codepoints[glyph] for glyph in ids])
    buffer.guess_segment_properties()
    buffer.language = defaultLocale()
    hb.shape(font, buffer, {"kern": 1, "liga": 0, "clig": 0, "calt": 0})
    if [info.codepoint for info in buffer.glyph_infos or ()] != ids:
        return None
    return [point.x_advance / _UNITS for point in buffer.glyph_positions]


class QRawFont:
    """One resolved font face at a logical pixel size."""

    class AntialiasingType(IntEnum):
        """Coverage mode used for glyph rasterization."""

        PixelAntialiasing = 0
        SubPixelAntialiasing = 1

    class LayoutFlag(IntFlag):
        """Options for per-glyph advance calculation."""

        SeparateAdvances = 0
        KernedAdvances = 1
        UseDesignMetrics = 2

    LayoutFlags = LayoutFlag
    locals().update(AntialiasingType.__members__)
    locals().update(LayoutFlag.__members__)

    def __init__(self, fileName=None, pixelSize=None, hintingPreference=QFont.PreferDefaultHinting):
        self._face = self._spec = None
        self._hinting = QFont.HintingPreference(hintingPreference)
        if isinstance(fileName, QRawFont):
            self._face, self._spec, self._hinting = fileName._face, fileName._spec, fileName._hinting
        elif fileName is not None:
            if isinstance(fileName, (bytes, bytearray, QByteArray, memoryview)):
                self.loadFromData(fileName, pixelSize, hintingPreference)
            else:
                self.loadFromFile(fileName, pixelSize, hintingPreference)

    @classmethod
    def _from_face(cls, face, spec):
        result = cls()
        result._face, result._spec = face, spec
        result._hinting = QFont.HintingPreference(_HINTING.index(spec.hinting))
        return result

    @classmethod
    def fromFont(cls, font, writingSystem=None):
        """Resolve the primary face used by the painter for the given QFont."""
        spec = font._spec()
        result = cls._from_face(FontResolver().primary(spec), spec)
        result._hinting = font._values["hinting"]
        return result

    def isValid(self):
        """Return whether the underlying font face was loaded."""
        return self._face is not None

    def loadFromFile(self, fileName, pixelSize, hintingPreference=QFont.PreferDefaultHinting):
        """Load a face from a local font file."""
        try:
            if os.fsdecode(fileName).startswith(":/"):
                from kestrelui.core.resource import QResource

                data = QResource(fileName).data()
            else:
                with open(os.fspath(fileName), "rb") as source:
                    data = source.read()
        except OSError:
            data = b""
        self.loadFromData(data or b"", pixelSize, hintingPreference)

    def loadFromData(self, fontData, pixelSize, hintingPreference=QFont.PreferDefaultHinting):
        """Load a font face from a memory buffer."""
        self._face = self._spec = None
        self._hinting = QFont.HintingPreference(hintingPreference)
        pixels = float(pixelSize)
        if not math.isfinite(pixels) or pixels <= 0:
            return
        data = bytes(fontData)
        face = skia.Typeface.MakeFromData(skia.Data.MakeWithCopy(data)) if data else None
        if face is not None:
            self._face = face
            self._spec = FontSpec(pixel_size=pixels, hinting=_HINTING[self._hinting])

    def familyName(self):
        """Return the family name embedded in the face."""
        return self._face.getFamilyName() if self.isValid() else ""

    def styleName(self):
        """Return the typographic subfamily name when available."""
        if not self.isValid():
            return ""
        table = bytes(self.fontTable("name"))
        if len(table) < 6:
            return ""
        count, storage = int.from_bytes(table[2:4], "big"), int.from_bytes(table[4:6], "big")
        names = []
        for i in range(6, min(len(table) - 11, 6 + 12 * count), 12):
            platform, _, language, identifier, size, offset = (
                int.from_bytes(table[j:j + 2], "big") for j in range(i, i + 12, 2))
            if identifier not in (2, 17) or platform not in (0, 1, 3):
                continue
            raw = table[storage + offset:storage + offset + size]
            encoding = "mac_roman" if platform == 1 else "utf-16-be"
            name = raw.decode(encoding, errors="replace")
            if name:
                names.append((identifier == 17, language in (0x409, 0), name))
        return max(names)[2] if names else ""

    def weight(self):
        """Return the face's weight on the QFont scale."""
        if not self.isValid():
            return QFont.Normal
        bounds = (QFont.Thin, QFont.ExtraLight, QFont.Light, QFont.Normal, QFont.Medium,
                  QFont.DemiBold, QFont.Bold, QFont.ExtraBold, QFont.Black)
        return bounds[min(max(1, round(self._face.fontStyle().weight() / 100)), 9) - 1]

    def style(self):
        """Return the upright, italic, or oblique face style."""
        if not self.isValid():
            return QFont.StyleNormal
        return QFont.Style(int(self._face.fontStyle().slant()))

    def pixelSize(self):
        """Return the size of this instance in logical pixels."""
        return self._spec.pixel_size if self.isValid() else 0.

    def setPixelSize(self, pixelSize):
        """Set the logical pixel size used by metrics and paths."""
        pixelSize = float(pixelSize)
        if self.isValid() and pixelSize > 0 and math.isfinite(pixelSize):
            self._spec = replace(self._spec, pixel_size=pixelSize)

    def hintingPreference(self):
        """Return the requested raster hinting preference."""
        return self._hinting

    def unitsPerEm(self):
        """Return the number of font design units in one em."""
        return self._face.getUnitsPerEm() if self.isValid() else 0

    def _metrics(self):
        return FontResolver().metrics(self._spec, self._face)

    def _font(self):
        return FontResolver().skiaFont(self._spec, self._face)

    def supportsCharacter(self, character):
        """Return whether the face contains a glyph for one code point."""
        code = ord(character) if isinstance(character, str) else int(character)
        return self.isValid() and 0 <= code <= 0x10ffff and bool(self._face.unicharToGlyph(code))

    def glyphIndexesForString(self, text):
        """Map Unicode code points directly to nominal glyph indices."""
        return list(self._face.unicharsToGlyphs([ord(char) for char in text])) if self.isValid() else []

    def advancesForGlyphIndexes(self, glyphIndexes, layoutFlags=SeparateAdvances):
        """Return logical advances for the supplied glyph IDs."""
        if not self.isValid():
            return []
        ids = list(map(int, glyphIndexes))
        key = _FaceKey(self._face)
        stretch = _scale_x(self._spec, self._face)
        font, _ = _hb_font(key, self.pixelSize(), stretch)
        advances = [font.get_glyph_h_advance(glyph) / _UNITS for glyph in ids]
        if layoutFlags & self.KernedAdvances and len(ids) > 1:
            positioned = _position_nominal_glyphs(font, key, ids)
            if positioned is not None:
                advances = positioned
            else:
                adjustments = self._face.getKerningPairAdjustments(ids)
                if adjustments:
                    factor = self.pixelSize() * stretch / self.unitsPerEm()
                    advances = [advance + _round(adjustment * factor * _UNITS) / _UNITS
                                for advance, adjustment in zip(advances, [*adjustments, 0])]
        return [QPointF(advance, 0.) for advance in advances]

    def fontTable(self, tagName):
        """Fetch an OpenType table by its four-character tag through HarfBuzz."""
        tag = tagName.decode("latin-1") if isinstance(tagName, bytes) else str(tagName)
        if not self.isValid() or len(tag) != 4 or not tag.isascii():
            return QByteArray()
        face, _ = _face(_FaceKey(self._face))
        return QByteArray(face.reference_table(tag).data)

    def boundingRect(self, glyphIndex):
        """Return the glyph's ink extent relative to its baseline origin."""
        if not self.isValid():
            return QRectF()
        rect = self._font().getBounds([int(glyphIndex)])[0]
        return QRectF(rect.x(), rect.y(), rect.width(), rect.height())

    def pathForGlyph(self, glyphIndex):
        """Return a painter path containing the glyph outline."""
        if self.isValid():
            path = self._font().getPath(int(glyphIndex))
            if path is not None:
                return QPainterPath._from_path(path)
        return QPainterPath()

    def alphaMapForGlyph(self, glyphIndex, antialiasingType=SubPixelAntialiasing, transform=None):
        """Rasterize glyph coverage into a grayscale image."""
        if not self.isValid():
            return QImage()
        font = self._font()
        if antialiasingType == self.PixelAntialiasing:
            font.setSubpixel(False)
        bounds = font.getBounds([int(glyphIndex)])[0]
        matrix = transform._skia() if transform is not None else skia.Matrix.I()
        mapped = matrix.mapRect(bounds)
        x, y = math.floor(mapped.left()), math.floor(mapped.top())
        width, height = math.ceil(mapped.right()) - x, math.ceil(mapped.bottom()) - y
        if width <= 0 or height <= 0:
            return QImage()
        surface = skia.Surface(width, height)
        canvas = surface.getCanvas()
        canvas.clear(skia.ColorTRANSPARENT)
        canvas.translate(-x, -y)
        canvas.concat(matrix)
        builder = skia.TextBlobBuilder()
        builder.allocRunPos(font, [int(glyphIndex)], [skia.Point(0, 0)])
        blob = builder.make()
        if blob is None:
            return QImage()
        canvas.drawTextBlob(blob, 0., 0., skia.Paint(Color=skia.ColorWHITE, AntiAlias=True))
        rgba = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)
        rgba[..., :3] = rgba[..., 3:4]
        return QImage._from_rgba(rgba, QImage.Format_Grayscale8)

    def swap(self, other):
        """Exchange the face and size with another raw font."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def __eq__(self, other):
        if not isinstance(other, QRawFont):
            return NotImplemented
        return self._spec == other._spec and self._face == other._face


def _metric(name, field):
    def get(self):
        return getattr(self._metrics(), field) if self.isValid() else 0.

    get.__name__ = name
    get.__doc__ = f"Return the face's {name} in logical pixels."
    return get


for _name, _field in {
    "ascent": "ascent", "descent": "descent", "leading": "leading", "xHeight": "x_height",
    "capHeight": "cap_height", "averageCharWidth": "avg_char_width", "maxCharWidth": "max_char_width",
    "lineThickness": "underline_thickness", "underlinePosition": "underline_pos",
}.items():
    setattr(QRawFont, _name, _metric(_name, _field))


class QGlyphRun:
    """Glyph indices and positions associated with a raw font face."""

    class GlyphRunFlag(IntFlag):
        """Direction and decoration flags attached to the glyph run."""

        Overline = 1
        Underline = 2
        StrikeOut = 4
        RightToLeft = 8
        SplitLigature = 16

    GlyphRunFlags = GlyphRunFlag
    locals().update(GlyphRunFlag.__members__)

    def __init__(self, other=None):
        self._glyphs, self._positions = (), ()
        self._font, self._flags, self._bounds = QRawFont(), self.GlyphRunFlags(0), None
        if other is not None:
            self.setGlyphIndexes(other._glyphs)
            self.setPositions(other._positions)
            self.setRawFont(other._font)
            self._flags = other._flags
            self._bounds = QRectF(other._bounds) if other._bounds is not None else None

    def rawFont(self):
        """Return the font face for these glyph IDs."""
        return QRawFont(self._font)

    def setRawFont(self, rawFont):
        """Assign the resolved face supplying the glyphs."""
        self._font = QRawFont(rawFont)

    def glyphIndexes(self):
        """Return the glyph ID sequence."""
        return list(self._glyphs)

    def setGlyphIndexes(self, glyphIndexes):
        """Replace the glyph ID sequence."""
        self._glyphs = tuple(map(int, glyphIndexes))

    def positions(self):
        """Return a copy of each baseline-relative glyph position."""
        return [QPointF(point) for point in self._positions]

    def setPositions(self, positions):
        """Replace the baseline-relative glyph positions."""
        self._positions = tuple(QPointF(point) for point in positions)

    def setRawData(self, glyphIndexArray, glyphPositionArray, size):
        """Copy the supplied glyph and position arrays."""
        self.setGlyphIndexes(glyphIndexArray[:size])
        self.setPositions(glyphPositionArray[:size])

    def isEmpty(self):
        """Return whether the run contains no positioned glyphs."""
        return not self._glyphs or not self._positions

    def clear(self):
        """Reset the run to its default state."""
        self.__init__()

    def flags(self):
        """Return the flags carried by this run."""
        return self._flags

    def setFlags(self, flags):
        """Replace the run's flag set."""
        self._flags = self.GlyphRunFlags(flags)

    def setFlag(self, flag, enabled=True):
        """Toggle an individual run flag."""
        self._flags = self._flags | flag if enabled else self._flags & ~flag

    def setBoundingRect(self, boundingRect):
        """Assign an explicit ink bounds rectangle."""
        self._bounds = QRectF(boundingRect)

    def boundingRect(self):
        """Return the explicit bounds or the union of the positioned glyph ink."""
        if self._bounds is not None:
            return QRectF(self._bounds)
        result = QRectF()
        for glyph, point in zip(self._glyphs, self._positions):
            result = result.united(self._font.boundingRect(glyph).translated(point))
        return result

    def _blob(self):
        if not self._font.isValid() or self.isEmpty():
            return None
        count = min(len(self._glyphs), len(self._positions))
        builder = skia.TextBlobBuilder()
        builder.allocRunPos(self._font._font(), self._glyphs[:count],
                            [skia.Point(point.x(), point.y()) for point in self._positions[:count]])
        return builder.make()

    def swap(self, other):
        """Exchange two glyph runs."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def __eq__(self, other):
        if not isinstance(other, QGlyphRun):
            return NotImplemented
        return (self._glyphs, self._positions, self._font, self._flags, self._bounds) == (
            other._glyphs, other._positions, other._font, other._flags, other._bounds)


def _flag_methods(name, flag):
    def enabled(self):
        return bool(self.flags() & flag)

    def set_enabled(self, enabled):
        self.setFlag(flag, enabled)

    enabled.__doc__ = f"Return whether {name} is enabled for the run."
    set_enabled.__doc__ = f"Set whether {name} is enabled for the run."
    return enabled, set_enabled


for _flag in (QGlyphRun.Overline, QGlyphRun.Underline, QGlyphRun.StrikeOut, QGlyphRun.RightToLeft):
    _get, _set = _flag_methods(_flag.name, _flag)
    _name = ("is" + _flag.name) if _flag == QGlyphRun.RightToLeft else _flag.name[0].lower() + _flag.name[1:]
    setattr(QGlyphRun, _name, _get)
    setattr(QGlyphRun, "set" + _flag.name, _set)
