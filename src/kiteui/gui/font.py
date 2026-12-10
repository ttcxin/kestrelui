"""Font requests and resolved font information."""

from bisect import bisect_right
from enum import IntEnum, IntFlag
from functools import lru_cache
from math import floor, isfinite
import re

from .text import FontResolver, FontSpec, defaultFontFamilies


class _Weight(IntEnum):
    Thin = 0
    ExtraLight = 12
    Light = 25
    Normal = 50
    Medium = 57
    DemiBold = 63
    Bold = 75
    ExtraBold = 81
    Black = 87


class _Style(IntEnum):
    StyleNormal = 0
    StyleItalic = 1
    StyleOblique = 2


class _Capitalization(IntEnum):
    MixedCase = 0
    AllUppercase = 1
    AllLowercase = 2
    SmallCaps = 3
    Capitalize = 4


class _SpacingType(IntEnum):
    PercentageSpacing = 0
    AbsoluteSpacing = 1


class _HintingPreference(IntEnum):
    PreferDefaultHinting = 0
    PreferNoHinting = 1
    PreferVerticalHinting = 2
    PreferFullHinting = 3


class _Stretch(IntEnum):
    AnyStretch = 0
    UltraCondensed = 50
    ExtraCondensed = 62
    Condensed = 75
    SemiCondensed = 87
    Unstretched = 100
    SemiExpanded = 112
    Expanded = 125
    ExtraExpanded = 150
    UltraExpanded = 200


class _StyleHint(IntEnum):
    Helvetica = SansSerif = 0
    Times = Serif = 1
    Courier = TypeWriter = 2
    OldEnglish = Decorative = 3
    System = 4
    AnyStyle = 5
    Cursive = 6
    Monospace = 7
    Fantasy = 8


class _StyleStrategy(IntFlag):
    PreferDefault = 0x0001
    PreferBitmap = 0x0002
    PreferDevice = 0x0004
    PreferOutline = 0x0008
    ForceOutline = 0x0010
    PreferMatch = 0x0020
    PreferQuality = 0x0040
    PreferAntialias = 0x0080
    NoAntialias = 0x0100
    OpenGLCompatible = 0x0200
    ForceIntegerMetrics = 0x0400
    NoSubpixelAntialias = 0x0800
    PreferNoShaping = 0x1000
    NoFontMerging = 0x8000


_DEFAULTS = dict(
    families=(), size=(9.75, -1), weight=int(_Weight.Normal), style=_Style.StyleNormal,
    underline=False, overline=False, strikeout=False, fixed=False, kerning=True,
    letter=(_SpacingType.PercentageSpacing, 100.0), word=0.0,
    caps=_Capitalization.MixedCase, stretch=100, hinting=_HintingPreference.PreferDefaultHinting,
    style_hint=_StyleHint.AnyStyle, strategy=_StyleStrategy.PreferDefault, style_name="",
)
_BITS = {name: 1 << i for i, name in enumerate(_DEFAULTS)}
_WEIGHT_STOPS = tuple(_Weight)
_CSS_STOPS = tuple(range(100, 1000, 100))
_GENERIC = {
    _StyleHint.SansSerif: "sans-serif", _StyleHint.Serif: "serif",
    _StyleHint.Monospace: "monospace", _StyleHint.TypeWriter: "monospace",
}
_HINTING = ("slight", "none", "slight", "full")
_WORD_START = re.compile(r"\b[^\W_]", re.UNICODE)
_FONT_SUBSTITUTIONS = {}
_FONT_SUBSTITUTION_GENERATION = 0


def _round(value):
    return floor(value + 0.5) if value >= 0 else -floor(-value + 0.5)


def _interpolate(value, source, target):
    index = bisect_right(source, value)
    if not index:
        return target[0]
    if index == len(source):
        return target[-1]
    fraction = (value - source[index - 1]) / (source[index] - source[index - 1])
    return _round(target[index - 1] + fraction * (target[index] - target[index - 1]))


def _css_weight(weight):
    return _interpolate(weight, _WEIGHT_STOPS, _CSS_STOPS)


def _qt_weight(weight):
    return _interpolate(weight, _CSS_STOPS, _WEIGHT_STOPS)


def _capitalize(text, mode):
    if mode in (_Capitalization.AllUppercase, _Capitalization.SmallCaps):
        return text.upper()
    if mode == _Capitalization.AllLowercase:
        return text.lower()
    if mode == _Capitalization.Capitalize:
        return _WORD_START.sub(lambda match: match[0].upper(), text)
    return text


@lru_cache(maxsize=512)
def _font_spec(values, generation):
    f = dict(zip(_DEFAULTS, values))
    families = tuple(dict.fromkeys(
        name for family in f["families"]
        for name in (family, *_FONT_SUBSTITUTIONS.get(family.casefold(), ()))
    ))
    generic = _GENERIC.get(f["style_hint"])
    if generic is None and f["fixed"]:
        generic = "monospace"
    if generic is not None:
        families += (generic,)
    points, pixels = f["size"]
    spacing_type, spacing = f["letter"]
    return FontSpec(
        families=families, pixel_size=pixels if pixels > 0 else points * 96 / 72,
        weight=_css_weight(f["weight"]), italic=f["style"] != _Style.StyleNormal,
        oblique=f["style"] == _Style.StyleOblique,
        stretch=f["stretch"] or 100, letter_spacing=spacing if spacing_type else 0.0,
        letter_spacing_factor=1.0 if spacing_type else spacing / 100,
        word_spacing=f["word"], underline=f["underline"], overline=f["overline"],
        strikeout=f["strikeout"], hinting=_HINTING[f["hinting"]], kerning=f["kerning"],
        style_name=f["style_name"],
    )


class QFont:
    """Mutable font request with inheritance for explicitly set properties.

    The hash describes the current properties. Keep a font unchanged while
    it serves as a dictionary key or set member.
    """

    Weight = _Weight
    Style = _Style
    Capitalization = _Capitalization
    SpacingType = _SpacingType
    HintingPreference = _HintingPreference
    Stretch = _Stretch
    StyleHint = _StyleHint
    StyleStrategy = _StyleStrategy

    __slots__ = ("_values", "_mask", "_cached_spec", "_substitution_generation")

    def __init__(self, family="", pointSize=-1, weight=-1, italic=False):
        self._cached_spec = None
        self._substitution_generation = _FONT_SUBSTITUTION_GENERATION
        if isinstance(family, QFont):
            self._values, self._mask = family._values, family._mask
            self._cached_spec = family._cached_spec
            self._substitution_generation = family._substitution_generation
            return
        self._values, self._mask = _DEFAULTS.copy(), 0
        if family:
            self.setFamily(family)
        if pointSize > 0:
            self.setPointSize(pointSize)
        if weight >= 0:
            self.setWeight(weight)
        if italic:
            self.setItalic(True)

    def _set(self, name, value):
        self._values = {**self._values, name: value}
        self._mask |= _BITS[name]
        self._cached_spec = None

    def _identity(self):
        return tuple(self._values.values())

    def _spec(self) -> FontSpec:
        """Return a cached immutable request in logical pixels and CSS weight units."""
        if self._cached_spec is None or self._substitution_generation != _FONT_SUBSTITUTION_GENERATION:
            self._cached_spec = _font_spec(self._identity(), _FONT_SUBSTITUTION_GENERATION)
            self._substitution_generation = _FONT_SUBSTITUTION_GENERATION
        return self._cached_spec

    def family(self):
        """Return the first requested family or an empty string."""
        return next(iter(self._values["families"]), "")

    def setFamily(self, family):
        """Replace the family list with the named family."""
        self.setFamilies([family] if family else [])

    def families(self):
        """Return a copy of the ordered family preferences."""
        return list(self._values["families"])

    def setFamilies(self, families):
        """Set the ordered family preferences."""
        self._set("families", tuple(str(family) for family in families if family))

    def pointSize(self):
        """Return the point size rounded to an integer, or -1 for a pixel request."""
        return _round(self.pointSizeF())

    def pointSizeF(self):
        """Return the requested point size, or -1 for a pixel request."""
        return self._values["size"][0]

    def setPointSize(self, size):
        """Set the size in whole points."""
        self.setPointSizeF(int(size))

    def setPointSizeF(self, size):
        """Set a positive finite size in points."""
        if isfinite(size) and size > 0:
            self._set("size", (float(size), -1))

    def pixelSize(self):
        """Return the explicit pixel size, or -1 for a point request."""
        return self._values["size"][1]

    def setPixelSize(self, size):
        """Set a positive size in whole logical pixels."""
        if (size := int(size)) > 0:
            self._set("size", (-1.0, size))

    def weight(self):
        """Return the requested weight on the 0–99 scale."""
        return self._values["weight"]

    def setWeight(self, weight):
        """Set a weight on the 0–99 scale."""
        weight = int(weight)
        if not 0 <= weight <= 99:
            raise ValueError("font weight must be between 0 and 99")
        self._set("weight", weight)

    def bold(self):
        """Return whether the request is heavier than Normal."""
        return self.weight() > self.Normal

    def setBold(self, enabled):
        """Select Bold or Normal weight."""
        self.setWeight(self.Bold if enabled else self.Normal)

    def italic(self):
        """Return whether the requested style is italic or oblique."""
        return self.style() != self.StyleNormal

    def setItalic(self, enabled):
        """Select italic or upright style."""
        self.setStyle(self.StyleItalic if enabled else self.StyleNormal)

    def style(self):
        """Return the requested slant."""
        return self._values["style"]

    def styleName(self):
        """Return the requested typeface style name."""
        return self._values["style_name"]

    def setStyleName(self, styleName):
        """Request a named style within the selected family."""
        self._set("style_name", str(styleName))

    def setStyle(self, style):
        """Set the requested slant."""
        self._set("style", self.Style(style))

    def underline(self):
        """Return whether text has an underline."""
        return self._values["underline"]

    def setUnderline(self, enabled):
        """Toggle underlining."""
        self._set("underline", bool(enabled))

    def overline(self):
        """Return whether text has an overline."""
        return self._values["overline"]

    def setOverline(self, enabled):
        """Toggle overlining."""
        self._set("overline", bool(enabled))

    def strikeOut(self):
        """Return whether text has a strikeout."""
        return self._values["strikeout"]

    def setStrikeOut(self, enabled):
        """Toggle strikeout."""
        self._set("strikeout", bool(enabled))

    def fixedPitch(self):
        """Return whether a fixed-pitch fallback is requested."""
        return self._values["fixed"]

    def setFixedPitch(self, enabled):
        """Toggle the fixed-pitch family preference."""
        self._set("fixed", bool(enabled))

    def kerning(self):
        """Return whether pair kerning is enabled."""
        return self._values["kerning"]

    def setKerning(self, enabled):
        """Toggle pair kerning."""
        self._set("kerning", bool(enabled))

    def letterSpacing(self):
        """Return spacing in percent of advance or added logical pixels."""
        return self._values["letter"][1]

    def letterSpacingType(self):
        """Return the units used for letter spacing."""
        return self._values["letter"][0]

    def setLetterSpacing(self, spacing_type, spacing):
        """Set percentage or absolute letter spacing."""
        if isfinite(spacing):
            self._set("letter", (self.SpacingType(spacing_type), float(spacing)))

    def wordSpacing(self):
        """Return added spacing for word separators in logical pixels."""
        return self._values["word"]

    def setWordSpacing(self, spacing):
        """Set added spacing for word separators in logical pixels."""
        if isfinite(spacing):
            self._set("word", float(spacing))

    def capitalization(self):
        """Return the text case transformation."""
        return self._values["caps"]

    def setCapitalization(self, mode):
        """Set the text case transformation."""
        self._set("caps", self.Capitalization(mode))

    def stretch(self):
        """Return the requested horizontal scale in percent."""
        return self._values["stretch"]

    def setStretch(self, factor):
        """Set a stretch from 1 to 4000 percent, or zero for the default."""
        factor = int(factor)
        if 0 <= factor <= 4000:
            self._set("stretch", factor)

    def hintingPreference(self):
        """Return the glyph hinting preference."""
        return self._values["hinting"]

    def setHintingPreference(self, preference):
        """Set the glyph hinting preference."""
        self._set("hinting", self.HintingPreference(preference))

    def styleHint(self):
        """Return the generic family preference."""
        return self._values["style_hint"]

    def setStyleHint(self, hint, strategy=_StyleStrategy.PreferDefault):
        """Set the family hint together with a matching strategy."""
        hint, strategy = self.StyleHint(hint), self.StyleStrategy(strategy)
        self._set("style_hint", hint)
        self._set("strategy", strategy)

    def styleStrategy(self):
        """Return the recorded font matching strategy."""
        return self._values["strategy"]

    def setStyleStrategy(self, strategy):
        """Record the desired font matching strategy."""
        self._set("strategy", self.StyleStrategy(strategy))

    def resolveMask(self):
        """Return the bit mask of properties explicitly assigned on this request."""
        return self._mask

    def setResolveMask(self, mask):
        """Replace the mask used for subsequent inheritance."""
        self._mask = int(mask)

    def resolve(self, other=None):
        """Fill unset properties from another font, or return the mask without an argument."""
        if other is None:
            return self.resolveMask()
        if isinstance(other, int):
            self.setResolveMask(other)
            return None
        if not isinstance(other, QFont):
            raise TypeError("resolve expects a QFont or a property mask")
        result = QFont(other)
        for name, bit in _BITS.items():
            if self._mask & bit:
                result._set(name, self._values[name])
        return result

    def toString(self):
        """Serialize the request in the Qt 5 comma-separated font format."""
        return ",".join(map(str, (
            self.family(), str(self.pointSizeF()).removesuffix(".0"), self.pixelSize(),
            int(self.styleHint()), int(self.weight()), int(self.style()),
            int(self.underline()), int(self.strikeOut()), int(self.fixedPitch()), 0,
        )))

    def fromString(self, description):
        """Load the Qt 5 font fields atomically, returning success."""
        fields = description.split(",")
        if len(fields) not in (1, 9, 10, 11) or not any(fields):
            return False
        font = QFont()
        try:
            font.setFamily(fields[0])
            if len(fields) > 1:
                points, pixels = float(fields[1]), int(fields[2])
                if not isfinite(points):
                    return False
                if pixels > 0:
                    font.setPixelSize(pixels)
                else:
                    font.setPointSizeF(points)
                font.setStyleHint(int(fields[3]))
                font.setWeight(int(fields[4]))
                font.setStyle(int(fields[5]))
                font.setUnderline(int(fields[6]))
                font.setStrikeOut(int(fields[7]))
                font.setFixedPitch(int(fields[8]))
                if len(fields) >= 10:
                    int(fields[9])
        except (ValueError, OverflowError):
            return False
        self._values, self._mask, self._cached_spec = font._values, font._mask, None
        return True

    def key(self):
        """Return a stable string key for the font properties."""
        return repr(self._identity())

    def defaultFamily(self):
        """Resolve the platform default family for this font's generic hint."""
        generic = _GENERIC.get(self.styleHint())
        spec = FontSpec(families=(generic,) if generic else defaultFontFamilies())
        return FontResolver().primary(spec).getFamilyName()


    def isCopyOf(self, other):
        """Return whether this font shares the same unmodified request."""
        return isinstance(other, QFont) and self._values is other._values and self._mask == other._mask

    def lastResortFamily(self):
        """Return the compatibility family name for the final font fallback."""
        return "helvetica"

    def lastResortFont(self):
        """Return the compatibility name for the final fallback font."""
        return self.lastResortFamily()

    def rawMode(self):
        """Report whether this backend uses native X11 font names."""
        return self.rawName() != "unknown"

    def rawName(self):
        """Return the raw font name, or the unavailable-name marker."""
        return getattr(FontResolver().primary(self._spec()), "_x11_raw_name", "unknown")

    def setRawMode(self, enable):
        """Request native font-name selection if the resolver exposes it."""
        resolver = FontResolver()
        setter = getattr(resolver, "setNativeFontNameMode", None)
        if setter is not None:
            setter(self, bool(enable))

    def setRawName(self, name):
        """Set a native font name on a provider that can resolve it."""
        resolver = FontResolver()
        setter = getattr(resolver, "setNativeFontName", None)
        if setter is not None:
            setter(self, str(name))

    @staticmethod
    def initialize():
        """Initialize the shared platform font resolver."""
        FontResolver()

    @staticmethod
    def cleanup():
        """Clear cached font selections and metrics."""
        from .text.fonts import _metrics

        FontResolver()._fonts_changed()
        _metrics.cache_clear()

    @staticmethod
    def cacheStatistics():
        """Display font lookup cache sizes and hit counts."""
        import sys

        resolver = FontResolver()
        print(f"font lookup {resolver._primary.cache_info()}, fallback {resolver._cluster.cache_info()}",
              file=sys.stderr)

    def exactMatch(self):
        """Return whether family, weight, slant and requested pitch were matched."""
        return QFontInfo(self).exactMatch()

    def swap(self, other):
        """Exchange the font requests and their explicit property masks."""
        for name in QFont.__slots__:
            first, second = getattr(self, name), getattr(other, name)
            setattr(self, name, second)
            setattr(other, name, first)

    @staticmethod
    def insertSubstitution(family, substitute):
        """Append one fallback family to the requested family."""
        QFont.insertSubstitutions(family, [substitute])

    @staticmethod
    def insertSubstitutions(family, substitutes):
        """Append ordered fallback families for a case-insensitive family name."""
        global _FONT_SUBSTITUTION_GENERATION
        key = family.casefold()
        existing = _FONT_SUBSTITUTIONS.get(key, ())
        values = tuple(dict.fromkeys((*existing, *(value.casefold() for value in substitutes))))
        if values != existing:
            _FONT_SUBSTITUTIONS[key] = values
            _FONT_SUBSTITUTION_GENERATION += 1

    @staticmethod
    def removeSubstitutions(family):
        """Remove all explicitly configured fallback families for this family."""
        global _FONT_SUBSTITUTION_GENERATION
        if _FONT_SUBSTITUTIONS.pop(family.casefold(), None) is not None:
            _FONT_SUBSTITUTION_GENERATION += 1

    @staticmethod
    def substitute(family):
        """Return the first configured substitute, or the original name."""
        return next(iter(_FONT_SUBSTITUTIONS.get(family.casefold(), ())), family)

    @staticmethod
    def substitutes(family):
        """Return the ordered names configured to substitute for this family."""
        return list(_FONT_SUBSTITUTIONS.get(family.casefold(), ()))

    @staticmethod
    def substitutions():
        """Return the family names with explicitly configured substitutes."""
        return sorted(_FONT_SUBSTITUTIONS)

    def __eq__(self, other):
        if not isinstance(other, QFont):
            return NotImplemented
        return self._values == other._values

    def __hash__(self):
        return hash(self._identity())


for _enum in (
    _Weight, _Style, _Capitalization, _SpacingType, _HintingPreference, _Stretch, _StyleHint, _StyleStrategy,
):
    for _name, _member in _enum.__members__.items():
        setattr(QFont, _name, _member)


class QFontInfo:
    """Snapshot of the primary typeface and size resolved for a font request."""

    def __init__(self, font):
        if isinstance(font, QFontInfo):
            self._request, self._spec, self._face = font._request, font._spec, font._face
        else:
            self._request = QFont(font)
            self._spec = self._request._spec()
            self._face = FontResolver().primary(self._spec)


    def rawMode(self):
        """Return whether the resolved font is in native-name mode."""
        return self._request.rawMode()

    def family(self):
        """Return the resolved family name."""
        return self._face.getFamilyName()

    def pixelSize(self):
        """Return the resolved size rounded to whole logical pixels."""
        return _round(self._spec.pixel_size)

    def pointSize(self):
        """Return the resolved size rounded to whole points."""
        return _round(self.pointSizeF())

    def pointSizeF(self):
        """Return the resolved point size at 96 logical DPI."""
        return self._spec.pixel_size * 72 / 96

    def weight(self):
        """Return the resolved weight on the 0–99 scale."""
        return _qt_weight(self._face.fontStyle().weight())

    def style(self):
        """Return the face's actual slant."""
        return QFont.Style(int(self._face.fontStyle().slant()))

    def styleHint(self):
        """Return the generic family hint supplied by the font request."""
        return self._request.styleHint()

    def styleName(self):
        """Return the resolved typeface's style name."""
        from .fontdatabase import _face_style

        return _face_style(self._face)

    def swap(self, other):
        """Exchange both font information snapshots."""
        self._request, other._request = other._request, self._request
        self._spec, other._spec = other._spec, self._spec
        self._face, other._face = other._face, self._face

    def italic(self):
        """Return whether the face is slanted."""
        return self.style() != QFont.StyleNormal

    def bold(self):
        """Return whether the face is heavier than Normal."""
        return self.weight() > QFont.Normal

    def fixedPitch(self):
        """Return whether the resolved face uses fixed-width glyphs."""
        return self._face.isFixedPitch()

    def exactMatch(self):
        """Return whether the primary face matches the request."""
        request = self._request
        return (
            (not request.family() or request.family().casefold() == self.family().casefold())
            and self._face.fontStyle().weight() == self._spec.weight
            and request.style() == self.style()
            and (not request.resolveMask() & _BITS["fixed"] or request.fixedPitch() == self.fixedPitch())
        )
