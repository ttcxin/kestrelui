"""Canonical Kestrel colour tokens for the light and dark themes."""

from types import MappingProxyType


# A tuple expresses an sRGB colour with a fractional alpha channel.
_TOKENS = {
    "window": ("#F5F6F8", "#1C1E22"),
    "surface": ("#FFFFFF", "#25282D"),
    "surface-sunken": ("#EEF0F3", "#191B1F"),
    "hover": ("#ECEEF2", "#2E3238"),
    "pressed": ("#E2E5EA", "#363A41"),
    "border": ("#D3D7DE", "#3A3E46"),
    "border-strong": ("#B5BBC5", "#50555F"),
    "divider": ("#E5E8EC", "#2F3238"),
    "text": ("#1A1D21", "#E8EAED"),
    "text-secondary": ("#5D6470", "#A0A6B0"),
    "text-disabled": ("#A6ACB6", "#5C626C"),
    "accent": ("#2F64E0", "#5B8DFF"),
    "accent-hover": ("#2756C8", "#76A0FF"),
    "accent-pressed": ("#1F48AD", "#4A7CF0"),
    "on-accent": ("#FFFFFF", "#0E1320"),
    "accent-soft": (("accent", .12), ("accent", .20)),
    "selection": (("accent", .28), ("accent", .40)),
    "focus-ring": (("accent", .45), ("accent", .60)),
    "danger": ("#D23B3B", "#FF6B6B"),
    "warning": ("#B86E00", "#E6A23C"),
    "success": ("#23935A", "#4CC38A"),
    "tooltip-bg": ("#262A31", "#E8EAED"),
    "tooltip-text": ("#F2F3F5", "#1A1D21"),
    "shadow": (("#000000", .14), ("#000000", .45)),
}


def _theme(index):
    colors = {}
    for name, themes in _TOKENS.items():
        value = themes[index]
        if isinstance(value, tuple):
            base, alpha = value
            value = (colors.get(base, base), alpha)
        colors[name] = value
    return MappingProxyType(colors)


LIGHT = _theme(0)
DARK = _theme(1)


def tokenColor(name, dark=False):
    """Return an independent QColor for the selected theme and token."""
    from .color import QColor

    value = (DARK if dark else LIGHT)[name]
    if isinstance(value, tuple):
        base, alpha = value
        result = QColor(base)
        result.setAlphaF(alpha)
        return result
    return QColor(value)
