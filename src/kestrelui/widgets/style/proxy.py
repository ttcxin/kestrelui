"""Style delegation with selective overrides."""

from functools import wraps
from weakref import ref

from kestrelui.core._dispatch import _virtual
from kestrelui.core import delete
from .base import QStyle


class QProxyStyle(QStyle):
    """Forward style operations to a replaceable, owned base style."""

    def __init__(self, baseStyle=None):
        super().__init__()
        self._base_style = None
        type(self).setBaseStyle(self, baseStyle)

    def baseStyle(self):
        """Return the style currently providing default behavior."""
        return self._base_style

    def __getattr__(self, name):
        # Stylesheet renderers also use these Kestrel drawing and animation hooks.
        if name in ("drawGlyph", "hoverProgress", "pressProgress"):
            return getattr(self._base_style, name)
        raise AttributeError(name)

    def setBaseStyle(self, style):
        """Take ownership of a base style or choose one by name."""
        from .factory import QStyleFactory

        if style is None or isinstance(style, str):
            name = style or "Kestrel"
            style = QStyleFactory.create(name)
            if style is None:
                raise ValueError(f"unknown style {name!r}")
        if not isinstance(style, QStyle):
            raise TypeError("base style must implement QStyle")
        if style is self._base_style:
            return
        type(style).setParent(style, self)
        if self._base_style is not None:
            self._base_style._proxy = None
            delete(self._base_style)
        self._base_style = style
        style._proxy = ref(self)


def _forward(method):
    @wraps(getattr(QStyle, method))
    def call(self, *args, **kwargs):
        return _virtual(self._base_style, method)(*args, **kwargs)
    return call


for _name in (
    "drawPrimitive", "drawControl", "drawComplexControl", "subElementRect", "subControlRect",
    "hitTestComplexControl", "sizeFromContents", "pixelMetric", "styleHint", "standardPalette",
    "standardIcon", "standardPixmap", "polish", "unpolish", "itemTextRect", "itemPixmapRect",
    "drawItemText", "drawItemPixmap", "generatedIconPixmap", "layoutSpacing", "combinedLayoutSpacing",
    "focusRingPath", "focusRingColor",
):
    setattr(QProxyStyle, _name, _forward(_name))
