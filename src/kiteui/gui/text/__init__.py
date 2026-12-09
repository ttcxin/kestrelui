"""Platform-independent text shaping, layout, editing geometry, and drawing."""

from .fonts import FontMetricsData, FontResolver, FontSpec, defaultFontFamilies, defaultLocale, setDefaultLocale
from .layout import HAlign, LayoutOptions, LineInfo, Selection, TextDirection, TextLayout, WrapMode, elideText
from .shaping import TextSpan

__all__ = [
    "FontSpec",
    "FontResolver",
    "FontMetricsData",
    "TextLayout",
    "TextSpan",
    "LayoutOptions",
    "WrapMode",
    "TextDirection",
    "HAlign",
    "LineInfo",
    "Selection",
    "elideText",
    "defaultFontFamilies",
    "setDefaultLocale",
    "defaultLocale",
]
