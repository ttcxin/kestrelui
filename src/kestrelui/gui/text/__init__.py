"""Platform-independent text shaping, layout, editing geometry, and drawing."""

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

from kestrelui._lazy import exports as _exports

_GROUPS = {
    '.fonts': (
        'FontMetricsData', 'FontResolver', 'FontSpec', 'defaultFontFamilies', 'defaultLocale',
        'setDefaultLocale',
    ),
    '.layout': (
        'HAlign', 'LayoutOptions', 'LineInfo', 'Selection', 'TextDirection', 'TextLayout', 'WrapMode',
        'elideText',
    ),
    '.shaping': ('TextSpan',),
}

_SUBMODULES = ('_data', '_properties', 'bidi', 'fonts', 'graphemes', 'layout', 'linebreak',
               'shaping', 'words')

__getattr__, __dir__ = _exports(globals(), _GROUPS, _SUBMODULES)
