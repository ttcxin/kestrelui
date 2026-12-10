"""Parse and normalize QSS values before they enter the cascade."""

from dataclasses import dataclass
from functools import lru_cache
import math
import re

from kestrelui.core import Qt
from kestrelui.gui import QColor, QFont, QPalette

_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?"
_LENGTH = re.compile(rf"({_NUMBER})(px|pt|em|ex)?\Z", re.I)
_FUNCTION = re.compile(r"([\w-]+)\((.*)\)\Z", re.S)
_WORD = re.compile(r'''(?:[^\s()"'\\]|\\.)*\((?:[^()"'\\]|\\.|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\([^()]*\))*\)|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|(?:[^\s()"'\\]|\\.)+''')
SIDES = ("top", "right", "bottom", "left")
CORNERS = ("top-left", "top-right", "bottom-right", "bottom-left")
BORDERS = frozenset("none solid dashed dotted double groove ridge inset outset dot-dash dot-dot-dash".split())
_BOXES = frozenset(("margin", "border", "padding", "content"))
_REPEAT = frozenset(("repeat", "repeat-x", "repeat-y", "no-repeat"))
_TILE = frozenset(("stretch", "repeat", "round"))
_PALETTE = {name.lower(): role for name, role in QPalette.ColorRole.__members__.items()
            if role not in (QPalette.NoRole, QPalette.NColorRoles)}
_COLOR_PROPERTIES = frozenset(("color", "selection-color", "selection-background-color",
                               "alternate-background-color", "gridline-color"))
_BRUSH_PROPERTIES = _COLOR_PROPERTIES | {"background-color"}
_DIMENSIONS = frozenset(("min-width", "min-height", "max-width", "max-height", "width", "height",
                         "spacing", "icon-size", "font-size", "top", "right", "bottom", "left"))
_OPTIONS = {
    "background-repeat": _REPEAT, "background-origin": _BOXES, "background-clip": _BOXES,
    "background-attachment": {"fixed", "scroll"}, "subcontrol-origin": _BOXES,
    "position": {"relative", "absolute"},
    "font-style": {"normal", "italic", "oblique"},
}


@dataclass(frozen=True, slots=True)
class Length:
    """A CSS length in logical pixels, points, ems or exs."""

    number: float = 0
    unit: str = "px"

    def pixels(self, em, ex, dpi=96):
        """Resolve the length with the widget's font metrics and DPI."""
        return self.number * {"px": 1, "pt": dpi / 72, "em": em, "ex": ex}[self.unit]


@dataclass(frozen=True, slots=True)
class PaletteColor:
    """A palette role resolved against the widget at use time."""

    role: QPalette.ColorRole


@dataclass(frozen=True, slots=True)
class Gradient:
    """A gradient specification with object-relative coordinates."""

    kind: str
    points: tuple
    stops: tuple
    spread: str


@dataclass(frozen=True, slots=True)
class BorderImage:
    """The source, slices and tiling modes for a nine-slice border."""

    source: str
    slices: tuple
    horizontal: str
    vertical: str


def number(raw):
    """Return a finite numeric value."""
    if not re.fullmatch(_NUMBER, raw, re.I):
        raise ValueError("expected a finite number")
    result = float(raw)
    if not math.isfinite(result):
        raise ValueError("expected a finite number")
    return result


def length(raw, *, negative=False):
    """Parse a length, treating unitless values as logical pixels."""
    match = _LENGTH.fullmatch(raw)
    if not match:
        raise ValueError("invalid length")
    amount = number(match[1])
    if not negative and amount < 0:
        raise ValueError("negative length")
    return Length(amount, (match[2] or "px").lower())


def words(raw):
    """Separate whitespace-delimited values while preserving functions and strings."""
    result = []
    end = 0
    for match in _WORD.finditer(raw):
        if raw[end:match.start()].strip():
            raise ValueError("invalid value token")
        result.append(match.group())
        end = match.end()
    if raw[end:].strip():
        raise ValueError("invalid value token")
    return result


def unquote(raw):
    """Remove a matching quote pair and decode escapes."""
    from .parser import unescape

    return unescape(raw[1:-1] if raw[:1] in ('"', "'") and raw[-1:] == raw[:1] else raw)


def split_fields(raw):
    """Split a comma-separated argument list, preserving nested functions."""
    fields, start, depth, quote, escaped = [], 0, 0, "", False
    for index, char in enumerate(raw):
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif quote:
            if char == quote:
                quote = ""
        elif char in ("'", '"'):
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "," and depth == 0:
            fields.append(raw[start:index].strip())
            start = index + 1
    if depth or quote:
        raise ValueError("unbalanced function")
    return (*fields, raw[start:].strip())


def _channel(raw):
    value = number(raw[:-1]) / 100 if raw.endswith("%") else number(raw) / 255
    return max(0., min(1., value))


def _alpha(raw):
    if raw.endswith("%"):
        percent = max(0., min(100., number(raw[:-1])))
        return int(percent * 2.55 + .5) / 255
    value = number(raw)
    if value <= 1:
        return int(255 * max(0., value)) / 255
    return min(255., value) / 255


@lru_cache(maxsize=512)
def color(raw):
    """Parse a named, hexadecimal, functional or palette color."""
    match = _FUNCTION.fullmatch(raw)
    if not match:
        if re.fullmatch(r"#(?:[0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})|[a-z]+", raw, re.I):
            value = QColor(raw)
            if value.isValid():
                return value
        raise ValueError("unknown color")
    name, args = match[1].lower(), split_fields(match[2])
    if name == "palette" and len(args) == 1 and args[0].lower() in _PALETTE:
        return PaletteColor(_PALETTE[args[0].lower()])
    model = name.rstrip("a")
    if model not in ("rgb", "hsv", "hsl") or name not in (model, model + "a") or len(args) != len(name):
        raise ValueError("invalid color function")
    channels = tuple(map(_channel, args[:3] if model == "rgb" else args[1:3]))
    if name.endswith("a"):
        channels += (_alpha(args[3]),)
    if model == "rgb":
        return QColor.fromRgbF(*channels)
    hue = (number(args[0][:-1]) * 3.6 if args[0].endswith("%") else number(args[0])) % 360 / 360
    make = QColor.fromHsvF if model == "hsv" else QColor.fromHslF
    return make(hue, *channels)


_GRADIENT_POINTS = {
    "qlineargradient": ("x1", "y1", "x2", "y2"),
    "qradialgradient": ("cx", "cy", "radius", "fx", "fy"),
    "qconicalgradient": ("cx", "cy", "angle"),
}


@lru_cache(maxsize=256)
def brush(raw):
    """Parse a solid color or an object-relative gradient."""
    match = _FUNCTION.fullmatch(raw)
    if not match or match[1].lower() not in _GRADIENT_POINTS:
        return color(raw)
    kind = match[1].lower()
    options, stops, spread = {}, {}, "pad"
    for field in split_fields(match[2]):
        key, colon, value = field.partition(":")
        if not colon:
            raise ValueError("invalid gradient field")
        key, value = key.strip().lower(), value.strip()
        if key == "stop":
            parts = value.split(None, 1)
            if len(parts) != 2 or not 0 <= (offset := number(parts[0])) <= 1:
                raise ValueError("invalid gradient stop")
            stops[offset] = color(parts[1])
        elif key == "spread" and value.lower() in ("pad", "repeat", "reflect"):
            spread = value.lower()
        elif key in _GRADIENT_POINTS[kind]:
            options[key] = number(value)
        else:
            raise ValueError("unknown gradient field")
    defaults = {"x1": 0, "y1": 0, "x2": 1, "y2": 1, "cx": .5, "cy": .5, "radius": .5, "angle": 0}
    defaults.update(fx=options.get("cx", .5), fy=options.get("cy", .5))
    if not stops or options.get("radius", .5) < 0:
        raise ValueError("invalid gradient")
    return Gradient(kind, tuple(options.get(key, defaults[key]) for key in _GRADIENT_POINTS[kind]),
                    tuple(sorted(stops.items())), spread)


def url(raw):
    """Decode a filesystem or resource URL."""
    if raw.lower() == "none":
        return None
    match = _FUNCTION.fullmatch(raw)
    if not match or match[1].lower() != "url":
        raise ValueError("expected a URL")
    value = match[2].strip()
    if not value or len(words(value)) != 1:
        raise ValueError("invalid URL")
    return unquote(value)


def edges(values):
    """Expand one to four values to top, right, bottom and left."""
    match tuple(values):
        case (a,):
            return a, a, a, a
        case (a, b):
            return a, b, a, b
        case (a, b, c):
            return a, b, c, b
        case (a, b, c, d):
            return a, b, c, d
        case _:
            raise ValueError("expected one to four values")


def alignment(raw):
    """Convert QSS alignment keywords into physical alignment flags."""
    horizontal = {"left": Qt.AlignLeft, "right": Qt.AlignRight, "hcenter": Qt.AlignHCenter}
    vertical = {"top": Qt.AlignTop, "bottom": Qt.AlignBottom, "vcenter": Qt.AlignVCenter}
    x = y = 0
    for word in raw.lower().split():
        if word == "center":
            x = x or Qt.AlignHCenter
            y = y or Qt.AlignVCenter
        elif word in horizontal:
            x = horizontal[word]
        elif word in vertical:
            y = vertical[word]
        else:
            raise ValueError("unknown alignment")
    if not (x or y):
        raise ValueError("expected alignment")
    return Qt.AlignAbsolute | (x or Qt.AlignHCenter) | (y or Qt.AlignVCenter)


def _weight(raw):
    low = raw.lower()
    if low in ("normal", "bold"):
        return QFont.Bold if low == "bold" else QFont.Normal
    value = number(raw)
    if value not in range(100, 1000, 100):
        raise ValueError("invalid font weight")
    return dict(zip(range(100, 1000, 100), (0, 12, 25, 50, 57, 63, 75, 81, 87)))[value]


def _families(raw):
    families = tuple(" ".join(unquote(part) for part in words(field)) for field in split_fields(raw))
    if not all(families):
        raise ValueError("empty font family")
    return families


def font(raw):
    """Expand a CSS font shorthand into longhand values."""
    parts = words(raw)
    result = {"font-style": "normal", "font-weight": QFont.Normal}
    for index, part in enumerate(parts):
        low = part.lower()
        if low in ("italic", "oblique", "normal"):
            result["font-style"] = low
        elif low == "bold" or part in tuple(map(str, range(100, 1000, 100))):
            result["font-weight"] = _weight(part)
        else:
            result["font-size"] = length(part.split("/", 1)[0])
            result["font-family"] = _families(" ".join(parts[index + 1:]))
            return result
    raise ValueError("expected a font size and family")


def _border(raw):
    result = {"width": Length(3), "style": "none", "color": None}
    seen = set()
    for part in words(raw):
        low = part.lower()
        if low in BORDERS:
            key, value = "style", low
        elif low in ("thin", "medium", "thick"):
            key, value = "width", Length({"thin": 1, "medium": 3, "thick": 5}[low])
        elif _LENGTH.fullmatch(part):
            key, value = "width", length(part)
        else:
            key, value = "color", brush(part)
        if key in seen:
            raise ValueError("duplicate border component")
        result[key] = value
        seen.add(key)
    return result


def _radius(raw):
    x, sep, y = raw.partition("/")
    horizontal = edges(map(length, words(x)))
    return tuple(zip(horizontal, edges(map(length, words(y))) if sep else horizontal))


def _background(raw):
    result = {"background-color": None, "background-image": None, "background-repeat": "repeat",
              "background-position": alignment("top left"), "background-attachment": "scroll",
              "background-origin": "padding", "background-clip": "border"}
    position, boxes = [], []
    for part in words(raw):
        low = part.lower()
        if low in _REPEAT:
            result["background-repeat"] = low
        elif low in ("fixed", "scroll"):
            result["background-attachment"] = low
        elif low in _BOXES:
            boxes.append(low)
        elif low in ("left", "right", "top", "bottom", "center", "hcenter", "vcenter"):
            position.append(low)
        elif low == "none" or low.startswith("url("):
            result["background-image"] = url(part)
        else:
            result["background-color"] = brush(part)
    if position:
        result["background-position"] = alignment(" ".join(position))
    if boxes:
        if len(boxes) > 2:
            raise ValueError("too many box keywords")
        result["background-origin"], result["background-clip"] = boxes[0], boxes[-1]
    return result


def _border_image(raw):
    if raw.lower() == "none":
        return None
    source, *parts = words(raw)
    path = url(source)
    slices = []
    modes = []
    for part in parts:
        if part.lower() in _TILE:
            modes.append(part.lower())
        elif not modes and re.fullmatch(r"\d+(?:px)?", part, re.I):
            slices.append(int(part.lower().removesuffix("px")))
        else:
            raise ValueError("invalid border slice")
    if len(modes) > 2:
        raise ValueError("too many tile modes")
    return BorderImage(path, edges(slices) if slices else (),
                       modes[0] if modes else "stretch", modes[-1] if modes else "stretch")


def _single(name, raw):
    low = raw.lower()
    if name.startswith("qproperty-"):
        return raw
    if name in ("combobox-popup", "menu-scrollable", "show-decoration-selected"):
        if low in ("0", "1", "false", "true"):
            return low in ("1", "true")
    if name == "background-color" and low == "none":
        # Keep the declaration in the cascade so it clears a less specific brush.
        return None
    if name in _BRUSH_PROPERTIES:
        return brush(raw)
    if name in _DIMENSIONS:
        return length(raw, negative=name in SIDES)
    if name in _OPTIONS and low in _OPTIONS[name]:
        return low
    if name in ("background-position", "subcontrol-position", "image-position", "text-align"):
        return alignment(raw)
    if name in ("background-image", "image", "titlebar-close-icon", "titlebar-normal-icon"):
        return url(raw)
    if name == "border-image":
        return _border_image(raw)
    if name == "font-family":
        return _families(raw)
    if name == "font-weight":
        return _weight(raw)
    if name == "text-decoration":
        items = frozenset(low.split())
        if items <= {"none", "underline", "overline", "line-through"}:
            return items
    if name in ("lineedit-password-character", "lineedit-password-mask-delay", "opacity"):
        if low.startswith("0x") and name == "lineedit-password-character":
            return int(low, 16)
        value = number(raw)
        if value >= 0 and value.is_integer():
            return int(value)
    if name == "outline":
        return "none" if low in ("none", "0", "0px") else raw
    raise ValueError("unknown property or value")


def _expanded(name, raw):
    if name in ("margin", "padding"):
        return {f"{name}-{side}": value for side, value in
                zip(SIDES, edges(length(part, negative=True) for part in words(raw)))}
    if name in ("border", *(f"border-{side}" for side in SIDES)):
        sides = SIDES if name == "border" else (name[7:],)
        return {f"border-{side}-{field}": value for field, value in _border(raw).items() for side in sides}
    if name == "border-radius":
        return {f"border-{corner}-radius": value for corner, value in zip(CORNERS, _radius(raw))}
    if name == "background":
        return _background(raw)
    if name == "font":
        return font(raw)
    for prefix in ("margin", "padding"):
        if name in tuple(f"{prefix}-{side}" for side in SIDES):
            return {name: length(raw, negative=True)}
    if name.startswith("border-"):
        field = name.rsplit("-", 1)[-1]
        if field in ("width", "style", "color"):
            def component(part):
                if field == "width":
                    return length(part)
                if field == "color":
                    return brush(part)
                if part.lower() in BORDERS:
                    return part.lower()
                raise ValueError("unknown border style")

            if name == f"border-{field}":
                return {f"border-{side}-{field}": value for side, value in
                        zip(SIDES, edges(map(component, words(raw))))}
            if name in tuple(f"border-{side}-{field}" for side in SIDES):
                return {name: component(raw)}
        if name in tuple(f"border-{corner}-radius" for corner in CORNERS):
            radii = tuple(map(length, words(raw)))
            if 1 <= len(radii) <= 2:
                return {name: (radii[0], radii[-1])}
    return {name: _single(name, raw)}


def declarations(name, raw):
    """Expand one declaration, ignoring invalid or unknown values atomically."""
    if raw:
        try:
            return tuple(_expanded(name, raw).items())
        except (ValueError, OverflowError):
            pass
    return ()
