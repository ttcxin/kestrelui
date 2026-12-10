"""Convert Designer property values to KestrelUI values."""

from operator import or_
from functools import reduce

from kestrelui import QtCore as C, QtGui as G, QtWidgets as W


_NAMESPACES = (C, G, W)
Qt = C.Qt


class UnsupportedValue(ValueError):
    """A property value whose type or enum is unavailable."""


def text(node):
    return node.text or ""


def boolean(value):
    return value.strip().lower() in ("true", "1")


def symbol(name, owner=Qt):
    parts = name.strip().split("::")
    scope = owner
    if len(parts) > 1:
        first = parts.pop(0)
        scope = next((getattr(module, first) for module in _NAMESPACES
                      if hasattr(module, first)), None)
        if scope is None and first == owner.__name__:
            scope = owner
    for part in parts:
        scope = getattr(scope, part, getattr(scope, part + "_", None))
        if scope is None:
            break
    if scope is None and "::" not in name and owner is not Qt:
        return symbol(name)
    if scope is None:
        try:
            return int(name, 10)
        except ValueError:
            raise UnsupportedValue(f"unknown enum member {name!r}") from None
    return scope


def flags(value, owner=Qt):
    return reduce(or_, (symbol(piece, owner) for piece in value.split("|") if piece.strip()), 0)


_GEOMETRY = {
    "point": (C.QPoint, "x y"), "pointf": (C.QPointF, "x y"),
    "size": (C.QSize, "width height"), "sizef": (C.QSizeF, "width height"),
    "rect": (C.QRect, "x y width height"), "rectf": (C.QRectF, "x y width height"),
}

_FONT_FIELDS = {
    "family": ("setFamily", str), "pointsize": ("setPointSize", int),
    "pixelsize": ("setPixelSize", int), "weight": ("setWeight", int),
    "italic": ("setItalic", boolean), "bold": ("setBold", boolean),
    "underline": ("setUnderline", boolean), "overline": ("setOverline", boolean),
    "strikeout": ("setStrikeOut", boolean), "kerning": ("setKerning", boolean),
    "fixedpitch": ("setFixedPitch", boolean),
}


class Values:
    def __init__(self, directory, context, source_directory):
        self.directory = directory
        self.context = context
        self.source_directory = source_directory

    def translated(self, node):
        if boolean(node.get("notr", "false")):
            return False
        if node.tag == "string":
            return bool(text(node))
        if node.tag in ("url", "stringlist"):
            return any(self.translated(child) for child in node)
        return False

    def string(self, node, translate=True, inherited_comment=None):
        value = text(node)
        if translate and self.translated(node):
            comment = node.get("comment", inherited_comment)
            return C.QCoreApplication.translate(self.context, value, comment)
        return value

    def asset(self, value):
        value = value.strip()
        normalized = value.replace("\\", "/")
        if normalized.startswith("qrc:/"):
            return normalized[3:]
        if not value or normalized.startswith(":/"):
            return normalized
        for directory in dict.fromkeys((self.directory, self.source_directory)):
            original = directory / value
            portable = directory / normalized
            if original.exists():
                return str(original)
            if portable.exists():
                return str(portable)
        return str(self.source_directory / normalized)

    def read(self, node, owner=Qt):
        tag = node.tag.lower()
        value = text(node)
        if tag == "string":
            return self.string(node)
        if tag == "cstring":
            return value
        if tag == "stringlist":
            return [self.string(child, not boolean(node.get("notr", "")), node.get("comment"))
                    for child in node.findall("string")]
        if tag == "bool":
            return boolean(value)
        if tag in ("number", "numberint", "uint", "longlong", "ulonglong"):
            return int(value or "0")
        if tag in ("double", "float"):
            return float(value or "0")
        if tag in ("enum", "layoutdirection"):
            return symbol(value, owner)
        if tag == "set":
            return flags(value, owner)
        if tag in _GEOMETRY:
            factory, fields = _GEOMETRY[tag]
            cast = float if tag.endswith("f") else int
            return factory(*(cast(node.findtext(key, "0")) for key in fields.split()))
        if tag == "font":
            return self.font(node)
        if tag == "sizepolicy":
            return self.policy(node)
        if tag == "color":
            return self.color(node)
        if tag == "palette":
            return self.palette(node)
        if tag == "brush":
            return self.brush(node)
        if tag == "pixmap":
            return G.QPixmap(self.asset(value)) if value.strip() else G.QPixmap()
        if tag == "iconset":
            return self.icon(node)
        if tag in ("cursor", "cursorshape"):
            return G.QCursor(symbol(value))
        if tag == "url":
            child = node.find("string")
            return C.QUrl(self.string(child, not boolean(node.get("notr", ""))) if child is not None else value)
        if tag == "date":
            return self.date(node)
        if tag == "time":
            return self.time(node)
        if tag == "datetime":
            return C.QDateTime(self.date(node), self.time(node))
        if tag == "char":
            return chr(int(node.findtext("unicode", "0")))
        if tag == "locale":
            return C.QLocale(symbol(node.get("language", "AnyLanguage"), C.QLocale),
                             symbol(node.get("country", "AnyCountry"), C.QLocale))
        raise UnsupportedValue(f"unsupported property type <{node.tag}>")

    @staticmethod
    def date(node):
        return C.QDate(*(int(node.findtext(key, "0")) for key in ("year", "month", "day")))

    @staticmethod
    def time(node):
        return C.QTime(*(int(node.findtext(key, "0"))
                         for key in ("hour", "minute", "second", "msec")))

    @staticmethod
    def font(node):
        font = G.QFont()
        for field, (method, cast) in _FONT_FIELDS.items():
            value = node.findtext(field)
            if value is not None:
                getattr(font, method)(cast(value))
        for field, method in (("fontweight", font.setWeight),
                              ("hintingpreference", font.setHintingPreference)):
            value = node.findtext(field)
            if value:
                method(symbol(value, G.QFont))
        strategy = node.findtext("stylestrategy")
        antialiasing = node.findtext("antialiasing")
        if strategy:
            font.setStyleStrategy(flags(strategy, G.QFont))
        elif antialiasing is not None:
            font.setStyleStrategy(G.QFont.PreferAntialias if boolean(antialiasing)
                                  else G.QFont.NoAntialias)
        return font

    @staticmethod
    def policy(node):
        def axis(key):
            return symbol(node.get(key, node.findtext(key, "Preferred")), W.QSizePolicy)

        policy = W.QSizePolicy(axis("hsizetype"), axis("vsizetype"))
        policy.setHorizontalStretch(int(node.findtext("horstretch", "0")))
        policy.setVerticalStretch(int(node.findtext("verstretch", "0")))
        return policy

    @staticmethod
    def color(node):
        rgb = [int(node.findtext(key, "0")) for key in ("red", "green", "blue")]
        return G.QColor(*rgb, int(node.get("alpha", node.findtext("alpha", "255"))))

    def palette(self, node):
        palette = G.QPalette()
        for group in node:
            color_group = symbol(group.tag.capitalize(), G.QPalette)
            for index, entry in enumerate(group):
                name = entry.get("role", str(index))
                role = symbol(name, G.QPalette)
                brush = entry.find("brush")
                if brush is not None:
                    palette.setBrush(color_group, role, self.brush(brush))
                elif entry.tag == "color":
                    palette.setColor(color_group, role, self.color(entry))
        return palette

    def brush(self, node):
        child = next(iter(node), None)
        if child is not None:
            if child.tag == "gradient":
                return G.QBrush(self.gradient(child))
            if child.tag == "texture":
                pixmap = child.find("pixmap")
                if pixmap is not None:
                    return G.QBrush(self.read(pixmap))
                return G.QBrush(G.QPixmap(self.asset(text(child))))
        style = symbol(node.get("brushstyle", "SolidPattern"), Qt)
        return G.QBrush(self.color(child), style) if child is not None else G.QBrush(style)

    def gradient(self, node):
        def coords(names):
            return [float(node.get(name, "0")) for name in names.split()]

        kind = symbol(node.get("type", "LinearGradient"), G.QGradient)
        if kind == G.QGradient.LinearGradient:
            gradient = G.QLinearGradient(*coords("startx starty endx endy"))
        elif kind == G.QGradient.RadialGradient:
            gradient = G.QRadialGradient(*coords("centralx centraly radius focalx focaly"))
        elif kind == G.QGradient.ConicalGradient:
            gradient = G.QConicalGradient(*coords("centralx centraly angle"))
        else:
            raise UnsupportedValue(f"unsupported gradient type {kind!r}")
        gradient.setSpread(symbol(node.get("spread", "PadSpread"), G.QGradient))
        gradient.setCoordinateMode(symbol(node.get("coordinatemode", "LogicalMode"), G.QGradient))
        gradient.setStops([(float(stop.get("position", "0")), self.color(stop.find("color")))
                           for stop in node.findall("gradientStop")])
        return gradient

    def icon(self, node):
        value = self.asset(text(node))
        icon = G.QIcon(value) if value else G.QIcon()
        for mode in G.QIcon.Mode:
            for state in G.QIcon.State:
                path = node.findtext((mode.name + state.name).lower(), "").strip()
                if path:
                    icon.addFile(self.asset(path), C.QSize(), mode, state)
        theme = node.get("theme")
        return G.QIcon.fromTheme(theme, icon) if theme else icon
