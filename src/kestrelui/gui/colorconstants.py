"""Named QColor constants and packed 16-bit channel values."""

from dataclasses import dataclass

from kestrelui.core import Qt

from ._svg_colors import SVG_COLORS
from .color import QColor


class _Constant:
    def __init__(self, color):
        self._color = QColor(color)

    def __get__(self, instance, owner):
        return QColor(self._color)


class QColorConstants:
    """Qt basic colors and SVG named colors as independent QColor values."""

    class Svg:
        """SVG named colors, indexed by their lowercase keyword."""


for _name, _value in SVG_COLORS.items():
    setattr(QColorConstants.Svg, _name, _Constant(0xFF000000 | _value))

for _name in (
    "color0", "color1", "black", "white", "darkGray", "gray", "lightGray",
    "red", "green", "blue", "cyan", "magenta", "yellow", "darkRed", "darkGreen",
    "darkBlue", "darkCyan", "darkMagenta", "darkYellow", "transparent",
):
    setattr(QColorConstants, _name, _Constant(getattr(Qt, _name)))
    if _name not in ("color0", "color1"):
        setattr(QColorConstants, _name[0].upper() + _name[1:], _Constant(getattr(Qt, _name)))

QColorConstants.Color0 = _Constant(Qt.black)
QColorConstants.Color1 = _Constant(Qt.white)


@dataclass(frozen=True, slots=True)
class QRgba64:
    """Value carrying four unsigned 16-bit color channels."""

    _red: int = 0
    _green: int = 0
    _blue: int = 0
    _alpha: int = 0

    @staticmethod
    def fromRgba64(*args):
        """Construct from four channel values or a packed unsigned 64-bit value."""
        if len(args) == 1:
            packed = int(args[0])
            args = tuple(packed >> shift for shift in (0, 16, 32, 48))
        red, green, blue, alpha = (int(value) & 0xffff for value in args)
        return QRgba64(red, green, blue, alpha)

    @staticmethod
    def fromRgba(red, green, blue, alpha):
        """Expand four 8-bit channels to full-range 16-bit channels."""
        return QRgba64.fromRgba64(*(int(value) * 257 for value in (red, green, blue, alpha)))

    @staticmethod
    def fromArgb32(packed):
        """Expand a packed 8-bit ARGB value into a 16-bit color."""
        return QRgba64.fromRgba(*((packed >> shift) & 255 for shift in (16, 8, 0, 24)))

    def red(self):
        """Return the red channel."""
        return self._red

    def green(self):
        """Return the green channel."""
        return self._green

    def blue(self):
        """Return the blue channel."""
        return self._blue

    def alpha(self):
        """Return the alpha channel."""
        return self._alpha

    def isOpaque(self):
        """Return whether alpha is fully opaque."""
        return self._alpha == 65535

    def isTransparent(self):
        """Return whether alpha is zero."""
        return self._alpha == 0

    def toArgb32(self):
        """Round channels to 8 bits and pack as 0xAARRGGBB."""
        values = ((value + 128) // 257 for value in (self._alpha, self._red, self._green, self._blue))
        return sum(value << shift for value, shift in zip(values, (24, 16, 8, 0)))

    def premultiplied(self):
        """Return RGB channels multiplied by the fractional alpha."""
        rgb = [(value * self._alpha + 32767) // 65535 for value in (self._red, self._green, self._blue)]
        return QRgba64(*rgb, self._alpha)

    def unpremultiplied(self):
        """Remove alpha multiplication from RGB, rounding to the nearest channel."""
        if self._alpha in (0, 65535):
            return self
        rgb = [min(65535, (value * 65535 + self._alpha // 2) // self._alpha)
               for value in (self._red, self._green, self._blue)]
        return QRgba64(*rgb, self._alpha)
