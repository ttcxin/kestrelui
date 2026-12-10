"""Colour values and conversions for raster painting."""

import colorsys
import math
import re
from enum import IntEnum
from struct import pack, unpack

from kestrelui.core import Qt

from ._svg_colors import SVG_COLORS


_GLOBAL = (
    0xFFFFFF, 0, 0, 0xFFFFFF, 0x808080, 0xA0A0A4, 0xC0C0C0,
    0xFF0000, 0x00FF00, 0x0000FF, 0x00FFFF, 0xFF00FF, 0xFFFF00,
    0x800000, 0x008000, 0x000080, 0x008080, 0x800080, 0x808000,
)


def _integer(value, maximum=255):
    return math.floor(min(1, max(0, value)) * maximum + 0.5)


def _cylindrical_channels(hue, *components):
    hue = -1. if hue < 0 else math.floor(hue * 36000 + 0.5) % 36000 / 36000
    return (hue, *(_integer(c, 65535) / 65535 for c in components))


def _half_toward_zero(value):
    magnitude = min(abs(value), 65504.)
    encoded = int.from_bytes(pack(">e", magnitude), "big")
    rounded = unpack(">e", encoded.to_bytes(2, "big"))[0]
    if rounded > magnitude:
        rounded = unpack(">e", (encoded - 1).to_bytes(2, "big"))[0]
    return math.copysign(rounded, value)


class QColor:
    """A mutable colour with RGB, HSV and HSL representations."""

    __slots__ = ("_spec", "_channels")

    class Spec(IntEnum):
        """Identify the stored colour model."""

        Invalid, Rgb, Hsv, Cmyk, Hsl, ExtendedRgb = range(6)

    class NameFormat(IntEnum):
        """Select RGB or alpha-prefixed RGB hexadecimal output."""

        HexRgb, HexArgb = range(2)

    Invalid, Rgb, Hsv, Cmyk, Hsl, ExtendedRgb = Spec
    HexRgb, HexArgb = NameFormat

    def __init__(self, *args):
        self._spec = self.Invalid
        self._channels = (0., 0., 0., 1.)
        if len(args) == 1:
            value = args[0]
            if isinstance(value, QColor):
                self._spec, self._channels = value._spec, value._channels
            elif isinstance(value, Qt.GlobalColor):
                self.setRgba(0 if value == Qt.transparent else 0xFF000000 | _GLOBAL[value])
            elif isinstance(value, str):
                self.setNamedColor(value)
            elif isinstance(value, int):
                self.setRgba(value | 0xFF000000)
            else:
                raise TypeError("expected a colour name, packed RGB or QColor")
        elif args:
            self.setRgb(*args)

    def _set(self, spec, channels):
        if spec in (self.Rgb, self.Cmyk):
            channels = tuple(_integer(c, 65535) / 65535 for c in channels)
        elif spec == self.ExtendedRgb:
            channels = tuple(map(_half_toward_zero, channels))
        elif spec in (self.Hsv, self.Hsl):
            channels = _cylindrical_channels(*channels)
        self._spec, self._channels = spec, channels

    def isValid(self):
        """Return whether this colour has a recognised value."""
        return self._spec != self.Invalid

    def spec(self):
        """Return the stored colour model."""
        return self._spec

    def setNamedColor(self, name):
        """Replace the colour using a hexadecimal string or an SVG keyword."""
        if re.fullmatch(r"#[0-9a-fA-F]+", name):
            value = name[1:]
            if len(value) == 8:
                self.setRgba(int(value, 16))
                return
            if len(value) in (3, 6, 9, 12):
                digits = len(value) // 3
                self.setRgbF(*(int(value[i:i + digits], 16) / (16**digits - 1)
                               for i in range(0, len(value), digits)))
                return
        key = name.replace(" ", "").replace("\t", "").lower()
        if key == "transparent":
            self.setRgba(0)
        elif key in SVG_COLORS:
            self.setRgba(0xFF000000 | SVG_COLORS[key])
        else:
            self.__init__()

    @staticmethod
    def colorNames():
        """Return recognised named colours in alphabetical order."""
        return sorted((*SVG_COLORS, "transparent"))

    @staticmethod
    def isValidColor(name):
        """Return whether a string denotes a recognised colour."""
        return QColor(name).isValid()

    def name(self, format=HexRgb):
        """Format the colour as a lowercase RGB or ARGB string."""
        if format == self.HexArgb:
            return f"#{self.rgba():08x}"
        return f"#{self.rgb() & 0xffffff:06x}"

    def setRgb(self, r, g=None, b=None, a=255):
        """Replace the colour using bytes or packed opaque RGB."""
        if g is None and b is None:
            self.setRgba(r | 0xFF000000)
        elif all(0 <= c <= 255 for c in (r, g, b, a)):
            self.setRgbF(r / 255, g / 255, b / 255, a / 255)
        else:
            self.__init__()

    def setRgba(self, rgba):
        """Replace the colour using a packed ARGB integer."""
        self.setRgb(*((rgba >> shift) & 255 for shift in (16, 8, 0, 24)))

    def setRgbF(self, r, g, b, a=1.):
        """Replace the colour using floating-point channels."""
        if not all(map(math.isfinite, (r, g, b, a))) or not 0 <= a <= 1:
            self.__init__()
        else:
            spec = self.Rgb if all(0 <= c <= 1 for c in (r, g, b)) else self.ExtendedRgb
            self._set(spec, (r, g, b, a))

    @classmethod
    def fromRgb(cls, *args):
        """Create a colour from channel bytes or packed opaque RGB."""
        return cls(*args)

    @classmethod
    def fromRgba(cls, rgba):
        """Create a colour from packed ARGB."""
        result = cls()
        result.setRgba(rgba)
        return result

    @classmethod
    def fromRgbF(cls, r, g, b, a=1.):
        """Create a colour from floating-point RGB channels."""
        result = cls()
        result.setRgbF(r, g, b, a)
        return result

    def getRgbF(self):
        """Return red, green, blue and alpha as floats."""
        if self._spec == self.Cmyk:
            cyan, magenta, yellow, black, alpha = self._channels
            return (*(_integer((1 - channel) * (1 - black), 65535) / 65535
                      for channel in (cyan, magenta, yellow)), alpha)
        first, second, third, alpha = self._channels
        if self._spec == self.Hsv:
            return (*colorsys.hsv_to_rgb(max(0, first), second if first >= 0 else 0, third), alpha)
        if self._spec == self.Hsl:
            return (*colorsys.hls_to_rgb(max(0, first), third, second if first >= 0 else 0), alpha)
        return self._channels

    def getRgb(self):
        """Return red, green, blue and alpha as bytes."""
        return tuple(map(_integer, self.getRgbF()))

    def rgba(self):
        """Return the packed 32-bit ARGB colour."""
        r, g, b, a = self.getRgb()
        return a << 24 | r << 16 | g << 8 | b

    def rgb(self):
        """Return packed RGB with an opaque alpha byte."""
        return self.rgba() | 0xFF000000

    def rgba64(self):
        """Return the red, green, blue and alpha channels at 16 bits each."""
        from .colorconstants import QRgba64

        return QRgba64(*(_integer(c, 65535) for c in self.getRgbF()))

    def setRgba64(self, rgba):
        """Replace this color with the channels in a QRgba64 value."""
        self.setRgbF(*(channel / 65535 for channel in
                       (rgba.red(), rgba.green(), rgba.blue(), rgba.alpha())))

    @classmethod
    def fromRgba64(cls, *args):
        """Build a color from a QRgba64 value or individual 16-bit channels."""
        from .colorconstants import QRgba64

        result = cls()
        if len(args) == 3:
            args += (65535,)
        rgba = args[0] if len(args) == 1 else QRgba64.fromRgba64(*args)
        result.setRgba64(rgba)
        return result

    def setCmyk(self, c, m, y, k, a=255):
        """Replace the color using cyan, magenta, yellow, black and alpha bytes."""
        self.setCmykF(c / 255, m / 255, y / 255, k / 255, a / 255)

    def setCmykF(self, c, m, y, k, a=1.):
        """Replace the color using fractional CMYK and alpha channels."""
        channels = (c, m, y, k, a)
        if all(0 <= value <= 1 for value in channels):
            self._set(self.Cmyk, channels)

    @classmethod
    def fromCmyk(cls, c, m, y, k, a=255):
        """Create a CMYK color from channel bytes."""
        result = cls()
        result.setCmyk(c, m, y, k, a)
        return result

    @classmethod
    def fromCmykF(cls, c, m, y, k, a=1.):
        """Create a CMYK color from fractional channel intensities."""
        result = cls()
        result.setCmykF(c, m, y, k, a)
        return result

    def getCmykF(self):
        """Return fractional cyan, magenta, yellow, black and alpha channels."""
        if self._spec == self.Cmyk:
            return self._channels
        r, g, b, alpha = (_integer(value, 65535) / 65535 for value in self.getRgbF())
        light = max(r, g, b)
        chroma = tuple(1 - value / light for value in (r, g, b)) if light else (0., 0., 0.)
        if not self.isValid():
            light = 1.
        return tuple(_integer(value, 65535) / 65535 for value in (*chroma, 1 - light, alpha))

    def getCmyk(self):
        """Return cyan, magenta, yellow, black and alpha as bytes."""
        return tuple(map(_integer, self.getCmykF()))

    def cyan(self):
        """Return the cyan byte."""
        return self.getCmyk()[0]

    def cyanF(self):
        """Return the fractional cyan component."""
        return self.getCmykF()[0]

    def magenta(self):
        """Return the magenta byte."""
        return self.getCmyk()[1]

    def magentaF(self):
        """Return the fractional magenta component."""
        return self.getCmykF()[1]

    def yellow(self):
        """Return the yellow byte."""
        return self.getCmyk()[2]

    def yellowF(self):
        """Return the fractional yellow component."""
        return self.getCmykF()[2]

    def black(self):
        """Return the black byte."""
        return self.getCmyk()[3]

    def blackF(self):
        """Return the fractional black component."""
        return self.getCmykF()[3]

    def toCmyk(self):
        """Return the color expressed in the CMYK model."""
        return QColor.fromCmykF(*self.getCmykF()) if self.isValid() else QColor()

    def toExtendedRgb(self):
        """Return the color with half-precision extended RGB channels."""
        result = QColor()
        if self.isValid():
            result._set(self.ExtendedRgb, self.getRgbF())
        return result

    def convertTo(self, colorSpec):
        """Return the color expressed in the requested color model."""
        spec = self.Spec(colorSpec)
        if spec == self._spec:
            return QColor(self)
        conversions = {self.Invalid: QColor, self.Rgb: self.toRgb, self.Hsv: self.toHsv,
                       self.Cmyk: self.toCmyk, self.Hsl: self.toHsl,
                       self.ExtendedRgb: self.toExtendedRgb}
        return conversions[spec]()

    def _set_cylindrical(self, spec, h, s, component, a):
        if (h == -1 or 0 <= h <= 1) and all(0 <= c <= 1 for c in (s, component, a)):
            self._set(spec, (h, s, component, a))
        else:
            self.__init__()

    def _set_cylindrical_int(self, spec, h, s, component, a):
        self._set_cylindrical(spec, h % 360 / 360 if h >= 0 else h,
                              s / 255, component / 255, a / 255)

    def setHsv(self, h, s, v, a=255):
        """Replace the colour from hue in degrees and channel bytes."""
        self._set_cylindrical_int(self.Hsv, h, s, v, a)

    def setHsvF(self, h, s, v, a=1.):
        """Replace the colour from normalized HSV and alpha."""
        self._set_cylindrical(self.Hsv, h, s, v, a)

    def setHsl(self, h, s, l, a=255):
        """Replace the colour from hue in degrees and HSL channel bytes."""
        self._set_cylindrical_int(self.Hsl, h, s, l, a)

    def setHslF(self, h, s, l, a=1.):
        """Replace the colour from normalized HSL and alpha."""
        self._set_cylindrical(self.Hsl, h, s, l, a)

    @classmethod
    def fromHsv(cls, h, s, v, a=255):
        """Create a colour from hue in degrees and HSV channel bytes."""
        result = cls()
        result.setHsv(h, s, v, a)
        return result

    @classmethod
    def fromHsvF(cls, h, s, v, a=1.):
        """Create a colour from normalized HSV and alpha."""
        result = cls()
        result.setHsvF(h, s, v, a)
        return result

    @classmethod
    def fromHsl(cls, h, s, l, a=255):
        """Create a colour from hue in degrees and HSL channel bytes."""
        result = cls()
        result.setHsl(h, s, l, a)
        return result

    @classmethod
    def fromHslF(cls, h, s, l, a=1.):
        """Create a colour from normalized HSL and alpha."""
        result = cls()
        result.setHslF(h, s, l, a)
        return result

    def getHsvF(self):
        """Return normalized HSV and alpha, with hue -1 for gray."""
        if self._spec == self.Hsv:
            return self._channels
        r, g, b, a = self.getRgbF()
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        return _cylindrical_channels(h if s else -1., s, v, a)

    def getHslF(self):
        """Return normalized HSL and alpha, with hue -1 for gray."""
        if self._spec == self.Hsl:
            return self._channels
        r, g, b, a = self.getRgbF()
        h, l, s = colorsys.rgb_to_hls(r, g, b)
        return _cylindrical_channels(h if s else -1., s, l, a)

    def getHsv(self):
        """Return HSV as hue in degrees and channel bytes."""
        h, s, v, a = self.getHsvF()
        return (-1 if h < 0 else math.floor(h * 360 + 1e-9), *map(_integer, (s, v, a)))

    def getHsl(self):
        """Return HSL as hue in degrees and channel bytes."""
        h, s, l, a = self.getHslF()
        return (-1 if h < 0 else math.floor(h * 360 + 1e-9), *map(_integer, (s, l, a)))

    def toRgb(self):
        """Return the same colour in the RGB model."""
        result = QColor()
        if self.isValid():
            result._set(self.Rgb, self.getRgbF())
        return result

    def toHsv(self):
        """Return the same colour in the HSV model."""
        return QColor.fromHsvF(*self.getHsvF()) if self.isValid() else QColor()

    def toHsl(self):
        """Return the same colour in the HSL model."""
        return QColor.fromHslF(*self.getHslF()) if self.isValid() else QColor()

    def _brightness(self, factor, lighten):
        if factor <= 0 or not self.isValid():
            return QColor(self)
        if factor < 100:
            return self._brightness(10000 // factor, not lighten)
        h, s, v, a = self.getHsvF()
        level = _integer(v, 65535)
        level = level * factor // 100 if lighten else level * 100 // factor
        saturation = max(0, _integer(s, 65535) - max(0, level - 65535))
        result = QColor.fromHsvF(h, saturation / 65535, min(level, 65535) / 65535, a)
        if self._spec == self.Hsv:
            return result
        return result.convertTo(self._spec)

    def lighter(self, factor=150):
        """Increase HSV value and reduce saturation by any overflow."""
        return self._brightness(factor, True)

    def darker(self, factor=200):
        """Divide HSV value by the given percentage factor."""
        return self._brightness(factor, False)

    def _set_channel(self, index, value):
        channels = list(self.getRgbF())
        channels[index] = value
        self.setRgbF(*channels)

    def setAlphaF(self, alpha):
        """Set opacity from a normalized value while preserving the colour model."""
        self._set(self._spec, (*self._channels[:-1], _integer(alpha, 65535) / 65535))

    def __eq__(self, other):
        if not isinstance(other, QColor):
            return NotImplemented
        return (self._spec, self._channels) == (other._spec, other._channels)

    def __repr__(self):
        return f"QColor({self.name(self.HexArgb)!r})" if self.isValid() else "QColor()"

    def _skia(self):
        return self.rgba()

    def red(self):
        """Return the red component as an integer."""
        return self.getRgb()[0]

    def redF(self):
        """Return the red component as a float."""
        return self.getRgbF()[0]

    def setRed(self, value):
        """Set the red channel from a byte."""
        self.setRedF(min(255, max(0, value)) / 255)

    def setRedF(self, value):
        """Set the red channel from a float."""
        self._set_channel(0, value)

    def green(self):
        """Return the green component as an integer."""
        return self.getRgb()[1]

    def greenF(self):
        """Return the green component as a float."""
        return self.getRgbF()[1]

    def setGreen(self, value):
        """Set the green channel from a byte."""
        self.setGreenF(min(255, max(0, value)) / 255)

    def setGreenF(self, value):
        """Set the green channel from a float."""
        self._set_channel(1, value)

    def blue(self):
        """Return the blue component as an integer."""
        return self.getRgb()[2]

    def blueF(self):
        """Return the blue component as a float."""
        return self.getRgbF()[2]

    def setBlue(self, value):
        """Set the blue channel from a byte."""
        self.setBlueF(min(255, max(0, value)) / 255)

    def setBlueF(self, value):
        """Set the blue channel from a float."""
        self._set_channel(2, value)

    def alpha(self):
        """Return the alpha component as an integer."""
        return self.getRgb()[3]

    def alphaF(self):
        """Return the alpha component as a float."""
        return self.getRgbF()[3]

    def setAlpha(self, value):
        """Set the alpha channel from a byte."""
        self.setAlphaF(min(255, max(0, value)) / 255)

    def hue(self):
        """Return the hue component as an integer."""
        return self.getHsv()[0]

    def hueF(self):
        """Return the hue component as a float."""
        return self.getHsvF()[0]

    def saturation(self):
        """Return the saturation component as an integer."""
        return self.getHsv()[1]

    def saturationF(self):
        """Return the saturation component as a float."""
        return self.getHsvF()[1]

    def value(self):
        """Return the value component as an integer."""
        return self.getHsv()[2]

    def valueF(self):
        """Return the value component as a float."""
        return self.getHsvF()[2]

    def hslHue(self):
        """Return the hslHue component as an integer."""
        return self.getHsl()[0]

    def hslHueF(self):
        """Return the hslHue component as a float."""
        return self.getHslF()[0]

    def hslSaturation(self):
        """Return the hslSaturation component as an integer."""
        return self.getHsl()[1]

    def hslSaturationF(self):
        """Return the hslSaturation component as a float."""
        return self.getHslF()[1]

    def lightness(self):
        """Return the lightness component as an integer."""
        return self.getHsl()[2]

    def lightnessF(self):
        """Return the lightness component as a float."""
        return self.getHslF()[2]

    hsvHue = hue
    hsvHueF = hueF
    hsvSaturation = saturation
    hsvSaturationF = saturationF


def qRgba(red, green, blue, alpha):
    """Pack the low byte of each channel into a 32-bit ARGB value."""
    return ((alpha & 255) << 24 | (red & 255) << 16 | (green & 255) << 8 | (blue & 255))


def qRgb(red, green, blue):
    """Pack the low byte of each channel into an opaque 32-bit ARGB value."""
    return qRgba(red, green, blue, 255)
