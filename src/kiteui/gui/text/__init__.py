"""Platform-independent text shaping, layout, editing geometry, and drawing."""

from .fonts import FontMetricsData, FontResolver, FontSpec, defaultFontFamilies, defaultLocale, setDefaultLocale
from .layout import HAlign, LayoutOptions, LineInfo, Selection, TextDirection, TextLayout, WrapMode, elideText

__all__ = [
    "FontSpec",
    "FontResolver",
    "FontMetricsData",
    "TextLayout",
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
