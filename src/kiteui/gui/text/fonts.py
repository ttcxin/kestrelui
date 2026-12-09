"""Font descriptors, system fallback, and Skia metrics."""

from dataclasses import dataclass
from functools import lru_cache
from math import isfinite
import sys
from threading import RLock

import skia

from ._data import segmentation as _data
from ._properties import _lookup

_WINDOWS = ("Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", "Yu Gothic UI", "Malgun Gothic")
_MAC = (".AppleSystemUIFont", "PingFang SC", "Hiragino Sans", "Apple SD Gothic Neo")
_LINUX = ("Inter", "Noto Sans", "Cantarell", "DejaVu Sans", "Noto Sans CJK SC")
_CJK = {
    "SC": ("Microsoft YaHei UI", "PingFang SC"),
    "TC": ("Microsoft JhengHei UI", "PingFang TC"),
    "JP": ("Yu Gothic UI", "Hiragino Sans"),
    "KR": ("Malgun Gothic", "Apple SD Gothic Neo"),
}
_EMOJI = ("Noto Color Emoji", "Segoe UI Emoji", "Apple Color Emoji")
_HINTING = {
    "none": skia.FontHinting.kNone,
    "slight": skia.FontHinting.kSlight,
    "full": skia.FontHinting.kFull,
}
_WIDTHS = (50, 62.5, 75, 87.5, 100, 112.5, 125, 150, 200)
_IGNORABLE = _lookup(_data.IGNORABLE_STARTS, _data.IGNORABLE_VALUES)
_EMOJI_PRESENTATION = _lookup(_data.EMOJI_PRESENTATION_STARTS, _data.EMOJI_PRESENTATION_VALUES)
_SCRIPT = _lookup(_data.SCRIPT_STARTS, _data.SCRIPT_VALUES)
_CJK_SCRIPTS = {"Hani", "Hira", "Kana", "Hang", "Bopo"}
_default_locale = "und"


def setDefaultLocale(locale: str) -> None:
    """Set the BCP 47 language tag used for new layouts and font fallback."""
    global _default_locale
    if not isinstance(locale, str):
        raise TypeError("locale must be a language tag")
    _default_locale = locale.strip().replace("_", "-") or "und"


def defaultLocale() -> str:
    """Return the current application language tag."""
    return _default_locale


def _region(locale):
    language, *subtags = locale.lower().split("-")
    if language == "ja":
        return "JP"
    if language == "ko":
        return "KR"
    if language == "zh" and any(tag in {"hant", "tw", "hk", "mo"} for tag in subtags):
        return "TC"
    return "SC"


@lru_cache(maxsize=16)
def _families(region):
    if sys.platform == "win32":
        base, common, native = _WINDOWS, 2, 0
    elif sys.platform == "darwin":
        base, common, native = _MAC, 1, 1
    else:
        base, common, native = _LINUX, 4, None
    preferred = f"Noto Sans CJK {region}" if native is None else _CJK[region][native]
    return tuple(dict.fromkeys((*base[:common], preferred, *base[common:])))


def defaultFontFamilies() -> tuple[str, ...]:
    """Return the platform's UI family list in application locale order."""
    return _families(_region(defaultLocale()))


@dataclass(frozen=True, slots=True)
class FontSpec:
    """Immutable font request using pixel size and CSS weight/stretch values."""

    families: tuple[str, ...] = ()
    pixel_size: float = 13.0
    weight: int = 400
    italic: bool = False
    stretch: int = 100
    letter_spacing: float = 0.0
    word_spacing: float = 0.0
    features: tuple[tuple[str, int], ...] = ()
    underline: bool = False
    strikeout: bool = False
    overline: bool = False
    hinting: str = "slight"
    kerning: bool = True

    def __post_init__(self):
        if not isfinite(self.pixel_size) or self.pixel_size <= 0:
            raise ValueError("pixel_size must be finite and positive")
        if not 100 <= self.weight <= 900 or self.stretch <= 0:
            raise ValueError("weight must be 100–900 and stretch must be positive")
        if self.hinting not in _HINTING:
            raise ValueError("hinting must be none, slight or full")
        if not (isfinite(self.letter_spacing) and isfinite(self.word_spacing)):
            raise ValueError("spacing must be finite")


@dataclass(frozen=True, slots=True)
class FontMetricsData:
    """Font metrics in pixels, with positive ascent/descent and baseline-relative decorations."""

    ascent: float
    descent: float
    leading: float
    height: float
    line_spacing: float
    x_height: float
    cap_height: float
    avg_char_width: float
    max_char_width: float
    underline_pos: float
    underline_thickness: float
    strikeout_pos: float
    strikeout_thickness: float


@lru_cache(maxsize=256)
def _style(weight, italic, stretch):
    width = min(range(1, 10), key=lambda item: abs(_WIDTHS[item - 1] - stretch))
    slant = skia.FontStyle.kItalic_Slant if italic else skia.FontStyle.kUpright_Slant
    return skia.FontStyle(weight, width, slant)


class FontResolver:
    """Thread-safe shared cache of primary and fallback system typefaces."""

    _instance = None
    _lock = RLock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                instance = super().__new__(cls)
                instance._manager = skia.FontMgr.RefDefault()
                cls._instance = instance
            return cls._instance

    @lru_cache(maxsize=512)
    def _named(self, family, weight, italic, stretch):
        with self._lock:
            return self._manager.matchFamilyStyle(family, _style(weight, italic, stretch))

    @lru_cache(maxsize=512)
    def _primary(self, families, weight, italic, stretch, region):
        for family in (*families, *_families(region)):
            if face := self._named(family, weight, italic, stretch):
                return face
        with self._lock:
            return self._manager.legacyMakeTypeface("", _style(weight, italic, stretch)) or skia.Typeface.MakeEmpty()

    def primary(self, spec: FontSpec, locale: str | None = None) -> skia.Typeface:
        """Return the first available typeface for the font request."""
        return self._primary(
            spec.families, spec.weight, spec.italic, spec.stretch, _region(locale or defaultLocale())
        )

    def fallback(self, spec: FontSpec, codepoint: int, locale: str | None = None) -> skia.Typeface:
        """Resolve a code point with the requested font, locale and emoji preferences."""
        return self.forCluster(spec, chr(codepoint), locale)

    def forCluster(self, spec: FontSpec, cluster: str, locale: str | None = None) -> skia.Typeface:
        """Choose a single face for an extended grapheme cluster."""
        return self._cluster(
            spec.families, spec.weight, spec.italic, spec.stretch, cluster, locale or defaultLocale()
        )

    @lru_cache(maxsize=8192)
    def _cluster(self, families, weight, italic, stretch, cluster, locale):
        region = _region(locale)
        primary = self._primary(families, weight, italic, stretch, region)
        points = tuple(
            0xFFFD if 0xD800 <= cp <= 0xDFFF else cp
            for cp in map(ord, cluster) if not _IGNORABLE(cp)
        )
        if not points:
            return primary

        def covers(face):
            return face is not None and all(_has_glyph(_FaceKey(face), cp) for cp in points)

        emoji = "\ufe0e" not in cluster and (
            "\ufe0f" in cluster or "\u20e3" in cluster or any(map(_EMOJI_PRESENTATION, points))
        )
        if emoji:
            for family in _EMOJI:
                face = self._named(family, weight, italic, stretch)
                if covers(face):
                    return face
        if covers(primary):
            return primary
        for family in families:
            face = self._named(family, weight, italic, stretch)
            if covers(face):
                return face
        if any(_SCRIPT(cp) in _CJK_SCRIPTS for cp in points):
            native = _CJK[region]
            if sys.platform == "darwin":
                native = native[::-1]
            candidates = (*native, f"Noto Sans CJK {region}") if sys.platform != "linux" else (
                f"Noto Sans CJK {region}", *native,
            )
            for family in candidates:
                face = self._named(family, weight, italic, stretch)
                if covers(face):
                    return face
        family = primary.getFamilyName()
        # Try all code points, including marks, so a fallback with complete
        # cluster coverage takes precedence over a fallback for only the base.
        found = primary
        for i, cp in enumerate(points):
            face = self._system_fallback(family, weight, italic, stretch, locale, cp, emoji)
            if covers(face):
                return face
            if i == 0 and face is not None:
                found = face
        return found

    @lru_cache(maxsize=8192)
    def _system_fallback(self, family, weight, italic, stretch, locale, codepoint, emoji):
        tags = [locale, "und-Zsye"] if emoji else [locale]
        with self._lock:
            return self._manager.matchFamilyStyleCharacter(
                family, _style(weight, italic, stretch), tags, codepoint
            )

    def skiaFont(self, spec: FontSpec, typeface: skia.Typeface | None = None) -> skia.Font:
        """Create a configured Skia font, using the primary face by default."""
        return _skia_font(spec, typeface if typeface is not None else self.primary(spec))

    def metrics(self, spec: FontSpec, typeface: skia.Typeface | None = None) -> FontMetricsData:
        """Return cached font metrics for the primary or specified face."""
        return _metrics(spec, _FaceKey(typeface if typeface is not None else self.primary(spec)))


class _FaceKey:
    """Retain a Skia typeface while identifying it by its unique ID."""

    __slots__ = ("face", "id")

    def __init__(self, face):
        self.face = face
        self.id = face.uniqueID()

    def __hash__(self):
        return self.id

    def __eq__(self, other):
        return isinstance(other, _FaceKey) and self.id == other.id


@lru_cache(maxsize=8192)
def _has_glyph(key, codepoint):
    return bool(key.face.unicharToGlyph(codepoint))


def _scale_x(spec, face):
    matched_width = face.fontStyle().width()
    return spec.stretch / _WIDTHS[matched_width - 1]


def _skia_font(spec, face):
    font = skia.Font(face, spec.pixel_size, _scale_x(spec, face), 0)
    font.setSubpixel(True)
    font.setEdging(skia.Font.Edging.kAntiAlias)
    font.setHinting(_HINTING[spec.hinting])
    font.setBaselineSnap(True)
    font.setEmbeddedBitmaps(True)
    return font


@lru_cache(maxsize=512)
def _metrics(spec, key):
    font = _skia_font(spec, key.face)
    m = font.getMetrics()
    ascent, descent = max(0.0, -m.fAscent), max(0.0, m.fDescent)
    leading = max(0.0, m.fLeading)
    thickness = max(1.0, spec.pixel_size / 16)
    return FontMetricsData(
        ascent, descent, leading, ascent + descent, ascent + descent + leading,
        m.fXHeight or font.measureText("x") * 0.75, m.fCapHeight or ascent * 0.75,
        m.fAvgCharWidth or font.measureText("n"), m.fMaxCharWidth,
        m.fUnderlinePosition if m.fFlags & skia.FontMetrics.kUnderlinePositionIsValid_Flag else descent * 0.5,
        m.fUnderlineThickness or thickness,
        m.fStrikeoutPosition if m.fFlags & skia.FontMetrics.kStrikeoutPositionIsValid_Flag else -ascent * 0.35,
        m.fStrikeoutThickness or thickness,
    )
