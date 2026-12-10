"""Font descriptors, system fallback, and Skia metrics."""

from dataclasses import dataclass
from functools import lru_cache
from math import isfinite
import sys
from threading import RLock

import skia

from kestrelui._lazy import exports as _exports
from ._properties import _deferred_lookup

__getattr__, __dir__ = _exports(
    globals(), aliases={"_data": ("._data.segmentation", None)},
)

_WINDOWS = ("Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", "Yu Gothic UI", "Malgun Gothic")
_MAC = (".AppleSystemUIFont", ".SF NS Text", "SF Pro Text", "Helvetica Neue",
        "PingFang SC", "Hiragino Sans", "Apple SD Gothic Neo")
_LINUX = ("Inter", "Noto Sans", "Cantarell", "DejaVu Sans", "Noto Sans CJK SC")
_CJK = {
    "SC": ("Microsoft YaHei UI", "PingFang SC"),
    "TC": ("Microsoft JhengHei UI", "PingFang TC"),
    "JP": ("Yu Gothic UI", "Hiragino Sans"),
    "KR": ("Malgun Gothic", "Apple SD Gothic Neo"),
}
_EMOJI = {
    "win32": ("Segoe UI Emoji", "Noto Color Emoji", "Apple Color Emoji"),
    "darwin": ("Apple Color Emoji", "Noto Color Emoji", "Segoe UI Emoji"),
    "linux": ("Noto Color Emoji", "Segoe UI Emoji", "Apple Color Emoji"),
}
_HINTING = {
    "none": skia.FontHinting.kNone,
    "slight": skia.FontHinting.kSlight,
    "full": skia.FontHinting.kFull,
}
_WIDTHS = (50, 62.5, 75, 87.5, 100, 112.5, 125, 150, 200)
_IGNORABLE = _deferred_lookup("segmentation", "IGNORABLE")
_EMOJI_PRESENTATION = _deferred_lookup("segmentation", "EMOJI_PRESENTATION")
_SCRIPT = _deferred_lookup("segmentation", "SCRIPT")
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
def _families(region, platform):
    if platform == "win32":
        base, common, native = _WINDOWS, 2, 0
    elif platform == "darwin":
        base, common, native = _MAC, 4, 1
    else:
        base, common, native = _LINUX, 4, None
    preferred = f"Noto Sans CJK {region}" if native is None else _CJK[region][native]
    return tuple(dict.fromkeys((*base[:common], preferred, *base[common:])))


def defaultFontFamilies() -> tuple[str, ...]:
    """Return the platform's UI family list in application locale order."""
    return _families(_region(defaultLocale()), sys.platform)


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
    letter_spacing_factor: float = 1.0
    oblique: bool = False
    style_name: str = ""

    def __post_init__(self):
        if not isfinite(self.pixel_size) or self.pixel_size <= 0:
            raise ValueError("pixel_size must be finite and positive")
        if not 100 <= self.weight <= 900 or self.stretch <= 0:
            raise ValueError("weight must be 100–900 and stretch must be positive")
        if self.hinting not in _HINTING:
            raise ValueError("hinting must be none, slight or full")
        if not all(map(isfinite, (self.letter_spacing, self.word_spacing, self.letter_spacing_factor))):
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
def _style(weight, italic, stretch, oblique=False):
    width = min(range(1, 10), key=lambda item: abs(_WIDTHS[item - 1] - stretch))
    if oblique:
        slant = skia.FontStyle.kOblique_Slant
    else:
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
                instance._font_manager = None
                instance._application_faces = {}
                instance._next_id = instance._revision = 0
                cls._instance = instance
            return cls._instance

    @property
    def _manager(self):
        with self._lock:
            if self._font_manager is None:
                self._font_manager = skia.FontMgr.RefDefault()
            return self._font_manager

    def _named(self, family, weight, italic, stretch, oblique=False, style_name=""):
        if style_name and (face := self._system_style_named(family, style_name.casefold())) is not None:
            return face
        system_face = self._system_named(family, weight, italic, stretch, oblique)
        matches = self._application_faces.get(family.casefold(), ())
        if matches:
            style = _style(weight, italic, stretch, oblique)

            def rank(entry):
                index, face = entry
                candidate = face.fontStyle()
                return (abs(int(candidate.slant()) - int(style.slant())), abs(candidate.width() - style.width()),
                        abs(candidate.weight() - style.weight()), -index)

            if system_face is not None:
                matches = (*matches, (-1, system_face))
            return min(matches, key=rank)[1]
        return system_face

    @lru_cache(maxsize=128)
    def _system_style_named(self, family, style_name):
        with self._lock:
            style_set = self._manager.matchFamily(family)
            for index in range(style_set.count()):
                if style_set.getStyle(index)[1].casefold() == style_name:
                    return style_set.createTypeface(index)
        return None

    @lru_cache(maxsize=512)
    def _system_named(self, family, weight, italic, stretch, oblique):
        with self._lock:
            return self._manager.matchFamilyStyle(family, _style(weight, italic, stretch, oblique))

    @lru_cache(maxsize=512)
    def _primary(self, families, weight, italic, stretch, region, oblique, style_name=""):
        for family in (*families, *_families(region, sys.platform)):
            if face := self._named(family, weight, italic, stretch, oblique, style_name):
                return face
        with self._lock:
            return self._manager.legacyMakeTypeface("", _style(weight, italic, stretch, oblique)) or skia.Typeface.MakeEmpty()

    def primary(self, spec: FontSpec, locale: str | None = None) -> skia.Typeface:
        """Return the first available typeface for the font request."""
        with self._lock:
            return self._primary(
                spec.families, spec.weight, spec.italic, spec.stretch, _region(locale or defaultLocale()),
                spec.oblique, spec.style_name
            )

    def fallback(self, spec: FontSpec, codepoint: int, locale: str | None = None) -> skia.Typeface:
        """Resolve a code point with the requested font, locale and emoji preferences."""
        return self.forCluster(spec, chr(codepoint), locale)

    def forCluster(self, spec: FontSpec, cluster: str, locale: str | None = None) -> skia.Typeface:
        """Choose a single face for an extended grapheme cluster."""
        with self._lock:
            return self._cluster(
                spec.families, spec.weight, spec.italic, spec.stretch, cluster, locale or defaultLocale(),
                spec.oblique, spec.style_name
            )

    def _fonts_changed(self):
        # Application faces are overlaid on the manager's system snapshot.
        # Recompute both hits and misses in caches that include this overlay.
        self._revision += 1
        self._primary.cache_clear()
        self._cluster.cache_clear()

    def _register_application_faces(self, faces):
        if not faces or any(face is None for face in faces):
            return -1
        with self._lock:
            font_id = self._next_id
            self._next_id += 1
            for face in faces:
                family = face.getFamilyName().casefold()
                self._application_faces.setdefault(family, []).append((font_id, face))
            self._fonts_changed()
            return font_id

    def _unregister_application_face(self, font_id):
        with self._lock:
            removed = False
            for family, faces in tuple(self._application_faces.items()):
                remaining = [(index, face) for index, face in faces if index != font_id]
                if len(remaining) == len(faces):
                    continue
                removed = True
                if remaining:
                    self._application_faces[family] = remaining
                else:
                    del self._application_faces[family]
            if removed:
                self._fonts_changed()
            return removed

    def _registered_faces(self):
        with self._lock:
            return tuple(entry for faces in self._application_faces.values() for entry in faces)

    @lru_cache(maxsize=8192)
    def _cluster(self, families, weight, italic, stretch, cluster, locale, oblique, style_name=""):
        region = _region(locale)
        primary = self._primary(families, weight, italic, stretch, region, oblique, style_name)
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
            for family in _EMOJI.get(sys.platform, _EMOJI["linux"]):
                face = self._named(family, weight, italic, stretch, oblique)
                if covers(face):
                    return face
        if covers(primary):
            return primary
        for family in families:
            face = self._named(family, weight, italic, stretch, oblique)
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
                face = self._named(family, weight, italic, stretch, oblique)
                if covers(face):
                    return face
        family = primary.getFamilyName()
        # Try all code points, including marks, so a fallback with complete
        # cluster coverage takes precedence over a fallback for only the base.
        found = primary
        for i, cp in enumerate(points):
            face = self._system_fallback(family, weight, italic, stretch, locale, cp, emoji, oblique)
            if covers(face):
                return face
            if i == 0 and face is not None:
                found = face
        return found

    @lru_cache(maxsize=8192)
    def _system_fallback(self, family, weight, italic, stretch, locale, codepoint, emoji, oblique):
        tags = [locale, "und-Zsye"] if emoji else [locale]
        with self._lock:
            return self._manager.matchFamilyStyleCharacter(
                family, _style(weight, italic, stretch, oblique), tags, codepoint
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
