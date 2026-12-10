"""Computed declarations, palette/font overlays, and box geometry."""



from kestrelui.core import QMargins, QRect, QSize, Qt
from kestrelui.gui import QBrush, QColor, QConicalGradient, QFont, QGradient, QLinearGradient, QPalette, QRadialGradient

from .values import CORNERS, SIDES, Gradient, Length, PaletteColor

_PALETTE_ROLES = {
    "color": (QPalette.WindowText, QPalette.Text, QPalette.ButtonText, QPalette.ToolTipText),
    "alternate-background-color": (QPalette.AlternateBase,),
    "selection-background-color": (QPalette.Highlight,),
    "selection-color": (QPalette.HighlightedText,),
}
_BACKGROUND_ROLES = (QPalette.Window, QPalette.Base, QPalette.Button)


def resolve_brush(value, palette):
    """Resolve a parsed brush against a role palette."""
    if isinstance(value, PaletteColor):
        return palette.brush(value.role)
    if isinstance(value, Gradient):
        factory = {"qlineargradient": QLinearGradient, "qradialgradient": QRadialGradient,
                   "qconicalgradient": QConicalGradient}[value.kind]
        gradient = factory(*value.points)
        gradient.setCoordinateMode(QGradient.ObjectBoundingMode)
        gradient.setSpread({"pad": QGradient.PadSpread, "repeat": QGradient.RepeatSpread,
                            "reflect": QGradient.ReflectSpread}[value.spread])
        gradient.setStops([(pos, resolve_brush(col, palette).color()) for pos, col in value.stops])
        return QBrush(gradient)
    return QBrush(value)


def _edges(values, rect):
    top, right, bottom, left = values
    return QRect(rect.x() + left, rect.y() + top,
                 max(0, rect.width() - left - right), max(0, rect.height() - top - bottom))


class Computed:
    """A cascade result shared by widgets with equivalent selector inputs."""

    __slots__ = ("values", "box", "insets", "focus_border", "font", "palette", "properties", "geometry",
                 "_without_panel", "_palette_roles", "_background")

    def __init__(self, values, *, focus_border=False):
        self.values = values
        self._background = values.get("background-color")
        self.box = (self._background is not None or values.get("background-image") is not None
                    or any(name.startswith(("border-", "padding-", "margin-")) for name in values))
        self.insets = any(name.startswith(("margin-", "padding-"))
                          or name == "border-image"
                          or name.startswith("border-") and name.endswith("-style") and values[name] != "none"
                          for name in values)
        self.focus_border = focus_border
        self.font = any(name.startswith("font-") or name == "text-decoration" for name in values)
        self._palette_roles = tuple(
            (roles, QBrush(value) if isinstance(value, QColor) else value)
            for name, roles in _PALETTE_ROLES.items() if (value := values.get(name)) is not None
        )
        if isinstance(self._background, QColor):
            self._background = QBrush(self._background)
        self.palette = bool(self._palette_roles) or self._background is not None
        self.properties = tuple((name[10:], value) for name, value in values.items()
                                if name.startswith("qproperty-"))
        self.geometry = tuple((name, value) for name, value in values.items()
                              if name.startswith(("margin-", "padding-", "min-", "max-"))
                              or name.startswith("border-") and name.endswith(("-width", "-style"))
                              or name in ("spacing", "icon-size", "border-image"))
        self._without_panel = None

    def without_panel(self):
        """Keep text and spacing rules when a containing widget owns the panel."""
        if self._without_panel is None:
            values = {name: value for name, value in self.values.items()
                      if not name.startswith(("background-", "border-"))}
            self._without_panel = Computed(values) if len(values) != len(self.values) else self
        return self._without_panel

    def get(self, name, default=None):
        """Read a normalized declaration."""
        return self.values.get(name, default)

    def apply_palette(self, palette, background_role=QPalette.Window):
        """Overlay the Qt palette roles affected by declarations."""
        roles_and_values = self._palette_roles
        if self._background is not None:
            roles = _BACKGROUND_ROLES
            if background_role not in roles and background_role != QPalette.NoRole:
                roles += (background_role,)
            roles_and_values += ((roles, self._background),)
        resolved = (
            (roles, value if isinstance(value, QBrush) else resolve_brush(value, palette))
            for roles, value in roles_and_values
        )
        return palette._with_role_brushes((role, brush) for roles, brush in resolved for role in roles)

    def apply_font(self, base):
        """Overlay declared font attributes on the widget's resolved font."""
        result = QFont(base)
        if family := self.get("font-family"):
            result.setFamilies(family)
        if size := self.get("font-size"):
            if size.number > 0:
                if size.unit == "pt":
                    result.setPointSizeF(size.number)
                else:
                    em = base._spec().pixel_size
                    result.setPixelSize(max(1, round(size.pixels(em, em / 2))))
        if (weight := self.get("font-weight")) is not None:
            result.setWeight(weight)
        if (style := self.get("font-style")) is not None:
            result.setStyle({"normal": QFont.StyleNormal, "italic": QFont.StyleItalic,
                             "oblique": QFont.StyleOblique}[style])
        if (decoration := self.get("text-decoration")) is not None:
            result.setUnderline("underline" in decoration)
            result.setOverline("overline" in decoration)
            result.setStrikeOut("line-through" in decoration)
        return result

    def metrics(self, widget):
        """Resolve the box measurements for the supplied widget."""
        return Box(self, widget)


EMPTY = Computed({})


class Box:
    """Resolve box lengths and calculate the four rectangles."""

    def __init__(self, rule, widget):
        self.rule = rule
        self.widget = widget
        self._font_metrics = None
        self.margin = self._edges("margin")
        self.padding = self._edges("padding")
        image = rule.get("border-image")
        self.border = tuple(
            max(0, self.length(f"border-{side}-width", image.slices[i] if image and image.slices else 0))
            if image or rule.get(f"border-{side}-style", "none") != "none" else 0
            for i, side in enumerate(SIDES)
        )
        self.insets = tuple(sum(parts) for parts in zip(self.margin, self.border, self.padding))

    def resolve(self, value):
        """Resolve one typed length to a bounded logical pixel count."""
        if value.unit == "px":
            result = value.number
        elif value.unit == "pt":
            result = value.number * 96 / 72
        else:
            if self._font_metrics is None:
                self._font_metrics = self.widget.fontMetrics()
            em = self.widget._effective_font()._spec().pixel_size
            result = value.pixels(em, self._font_metrics.xHeight())
        return round(max(-16777215, min(16777215, result)))

    def length(self, name, default=0):
        """Resolve a length declaration or supply a default pixel count."""
        value = self.rule.get(name)
        return self.resolve(value) if isinstance(value, Length) else default

    def _edges(self, prefix):
        return tuple(self.length(f"{prefix}-{side}") for side in SIDES)

    def margins(self):
        """Return the aggregate insets for a layout host."""
        top, right, bottom, left = self.insets
        return QMargins(left, top, right, bottom)

    def rects(self, rect):
        """Return margin, border, padding and contents rectangles."""
        border = _edges(self.margin, rect)
        padding = _edges(self.border, border)
        return {"margin": rect, "border": border, "padding": padding, "content": _edges(self.padding, padding)}

    def radii(self):
        """Return per-corner horizontal and vertical border radii."""
        zero = Length()
        return tuple(tuple(self.resolve(value) for value in self.rule.get(f"border-{corner}-radius", (zero, zero)))
                     for corner in CORNERS)

    def bounds(self, low, high):
        """Apply content size limits after adding the box insets."""
        top, right, bottom, left = self.insets
        width, height = left + right, top + bottom
        def bound(axis, default, inset):
            return default if self.rule.get(axis) is None else max(0, self.length(axis) + inset)

        minimum = QSize(max(low.width(), bound("min-width", 0, width)),
                        max(low.height(), bound("min-height", 0, height)))
        maximum = QSize(min(high.width(), bound("max-width", high.width(), width)),
                        min(high.height(), bound("max-height", high.height(), height)))
        return minimum.boundedTo(high), maximum.expandedTo(minimum).boundedTo(high)

    def size(self, size, *, add=False):
        """Adjust the preferred or minimum size for the box and its limits."""
        top, right, bottom, left = self.insets
        if add:
            size = QSize(max(0, size.width()) + left + right, max(0, size.height()) + top + bottom)
        minimum, maximum = self.bounds(QSize(0, 0), QSize(16777215, 16777215))
        if self.rule.get("min-width") is not None or self.rule.get("max-width") is not None:
            size = QSize(max(minimum.width(), min(size.width(), maximum.width())), size.height())
        if self.rule.get("min-height") is not None or self.rule.get("max-height") is not None:
            size = QSize(size.width(), max(minimum.height(), min(size.height(), maximum.height())))
        return size
