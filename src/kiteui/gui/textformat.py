"""Value types for document character and paragraph formatting."""

from enum import IntEnum

from kiteui.core import Qt

from .brush import QBrush
from .font import QFont


class QTextFormat:
    """A sparse set of formatting properties with value semantics."""

    class Property(IntEnum):
        """Property identifiers for the supported text formats."""

        ObjectIndex = 0
        BackgroundBrush = 0x820
        ForegroundBrush = 0x821
        BlockAlignment = 0x1010
        BlockTopMargin = 0x1030
        BlockBottomMargin = 0x1031
        BlockIndent = 0x1040
        LineHeight = 0x1048
        LineHeightType = 0x1049
        HeadingLevel = 0x1070
        FontFamily = 0x2000
        FontPointSize = 0x2001
        FontWeight = 0x2003
        FontItalic = 0x2004
        FontUnderline = 0x2005
        FontStrikeOut = 0x2007
        FontPixelSize = 0x2009
        IsAnchor = 0x2030
        AnchorHref = 0x2031
        AnchorNames = 0x2032
        ImageName = 0x5000
        ImageWidth = 0x5010
        ImageHeight = 0x5011
        FullWidthSelection = 0x06000
        UserProperty = 0x100000

    class FormatType(IntEnum):
        """Distinguish character and block formats."""

        InvalidFormat = -1
        BlockFormat = 1
        CharFormat = 2

    def __init__(self, other=None):
        if isinstance(other, QTextFormat):
            self._props = other.properties()
            self._type = other.type() if type(self) is QTextFormat else self._type
        else:
            self._props = {}
            if type(self) is QTextFormat:
                self._type = self.InvalidFormat if other is None else other

    def type(self):
        """Return the format type."""
        return self._type

    def isValid(self):
        """Return whether the format has a type."""
        return self._type != self.InvalidFormat

    def isCharFormat(self):
        """Return whether this format describes characters."""
        return self._type == self.CharFormat

    def isBlockFormat(self):
        """Return whether this format describes a paragraph."""
        return self._type == self.BlockFormat

    def toCharFormat(self):
        """Return a character-format copy."""
        return QTextCharFormat(self) if self.isCharFormat() else QTextCharFormat()

    def toBlockFormat(self):
        """Return a paragraph-format copy."""
        return QTextBlockFormat(self) if self.isBlockFormat() else QTextBlockFormat()

    def property(self, key):
        """Return the value assigned to key, or None."""
        value = self._props.get(key)
        return QBrush(value) if isinstance(value, QBrush) else value

    def properties(self):
        """Return a copy of the explicitly assigned values."""
        return {key: self.property(key) for key in self._props}

    def propertyCount(self):
        """Return the number of explicitly assigned properties."""
        return len(self._props)

    def hasProperty(self, key):
        """Return whether key is explicitly assigned."""
        return key in self._props

    def setProperty(self, key, value):
        """Assign a property value."""
        self._props[key] = QBrush(value) if isinstance(value, QBrush) else value

    def clearProperty(self, key):
        """Remove a property assignment."""
        self._props.pop(key, None)

    def merge(self, other):
        """Overlay the explicitly assigned properties of another format."""
        self._props.update(other.properties())

    def foreground(self):
        """Return the text brush."""
        return self.property(self.ForegroundBrush) or QBrush()

    def setForeground(self, brush):
        """Set the text brush."""
        self.setProperty(self.ForegroundBrush, QBrush(brush))

    def background(self):
        """Return the background brush."""
        return self.property(self.BackgroundBrush) or QBrush()

    def setBackground(self, brush):
        """Set the background brush."""
        self.setProperty(self.BackgroundBrush, QBrush(brush))

    def clearForeground(self):
        """Remove the explicit text brush."""
        self.clearProperty(self.ForegroundBrush)

    def clearBackground(self):
        """Remove the explicit background brush."""
        self.clearProperty(self.BackgroundBrush)

    def __eq__(self, other):
        return isinstance(other, QTextFormat) and self._type == other._type and self._props == other._props


for _enum in (QTextFormat.Property, QTextFormat.FormatType):
    for _member in _enum:
        setattr(QTextFormat, _member.name, _member)


def _accessors(key, default, convert, label):
    def get(self):
        return self._props.get(key, default)

    def set_(self, value):
        self.setProperty(key, convert(value))

    get.__doc__ = f"Return the {label}."
    set_.__doc__ = f"Set the {label}."
    return get, set_


class QTextCharFormat(QTextFormat):
    """Per-run font, color, decoration and hyperlink properties."""

    _type = QTextFormat.CharFormat
    fontFamily, setFontFamily = _accessors(QTextFormat.FontFamily, "", str, "font family")
    fontPointSize, _set_point_size = _accessors(QTextFormat.FontPointSize, 0., float, "point size")
    fontWeight, setFontWeight = _accessors(QTextFormat.FontWeight, QFont.Normal, int, "font weight")
    fontItalic, setFontItalic = _accessors(QTextFormat.FontItalic, False, bool, "italic flag")
    fontUnderline, setFontUnderline = _accessors(QTextFormat.FontUnderline, False, bool, "underline flag")
    fontStrikeOut, setFontStrikeOut = _accessors(QTextFormat.FontStrikeOut, False, bool, "strikeout flag")
    anchorHref, setAnchorHref = _accessors(QTextFormat.AnchorHref, "", str, "link destination")
    isAnchor, setAnchor = _accessors(QTextFormat.IsAnchor, False, bool, "anchor flag")

    def setFontPointSize(self, size):
        """Set the point size and clear any previous pixel size."""
        self.clearProperty(self.FontPixelSize)
        self._set_point_size(size)

    def merge(self, other):
        """Overlay the incoming format, taking its explicit size unit."""
        if other.hasProperty(self.FontPointSize):
            self.clearProperty(self.FontPixelSize)
        if other.hasProperty(self.FontPixelSize):
            self.clearProperty(self.FontPointSize)
        super().merge(other)

    def anchorNames(self):
        """Return the names defined at this range."""
        return list(self.property(self.AnchorNames) or ())

    def setAnchorNames(self, names):
        """Set the names defined at this range."""
        self.setProperty(self.AnchorNames, tuple(map(str, names)))

    def font(self):
        """Return this format resolved on the default font."""
        return self._font(QFont())

    def setFont(self, font):
        """Copy the supported font properties from font."""
        for key, getter, _ in _FONT_PROPERTIES:
            self.setProperty(key, getattr(font, getter)())
        if font.pixelSize() > 0:
            self.setProperty(self.FontPixelSize, font.pixelSize())
            self.clearProperty(self.FontPointSize)
        else:
            self.clearProperty(self.FontPixelSize)

    def _font(self, base):
        font = QFont(base)
        for key, _, setter in _FONT_PROPERTIES:
            if self.hasProperty(key):
                value = self._props[key]
                if key != self.FontPointSize or value > 0:
                    getattr(font, setter)(value)
        if not self.hasProperty(self.FontPointSize) and self.hasProperty(self.FontPixelSize):
            pixel_size = self.property(self.FontPixelSize)
            if pixel_size > 0:
                font.setPixelSize(round(pixel_size))
        return font


_FONT_PROPERTIES = (
    (QTextFormat.FontFamily, "family", "setFamily"),
    (QTextFormat.FontPointSize, "pointSizeF", "setPointSizeF"),
    (QTextFormat.FontWeight, "weight", "setWeight"),
    (QTextFormat.FontItalic, "italic", "setItalic"),
    (QTextFormat.FontUnderline, "underline", "setUnderline"),
    (QTextFormat.FontStrikeOut, "strikeOut", "setStrikeOut"),
)


class QTextBlockFormat(QTextFormat):
    """Alignment, indentation, spacing and metadata for a paragraph."""

    _type = QTextFormat.BlockFormat
    SingleHeight, ProportionalHeight, FixedHeight, MinimumHeight, LineDistanceHeight = range(5)
    alignment, setAlignment = _accessors(QTextFormat.BlockAlignment, Qt.AlignLeft, Qt.AlignmentFlag, "alignment")
    indent, setIndent = _accessors(QTextFormat.BlockIndent, 0, int, "indent level")
    topMargin, setTopMargin = _accessors(QTextFormat.BlockTopMargin, 0., float, "top margin")
    bottomMargin, setBottomMargin = _accessors(QTextFormat.BlockBottomMargin, 0., float, "bottom margin")
    headingLevel, setHeadingLevel = _accessors(QTextFormat.HeadingLevel, 0, int, "heading level")

    def setLineHeight(self, height, heightType):
        """Store a line height and its unit policy."""
        self.setProperty(self.LineHeight, float(height))
        self.setProperty(self.LineHeightType, int(heightType))

    def lineHeight(self, scriptLineHeight=None, scaling=None):
        """Return the stored height or apply it to a supplied natural height."""
        height = self._props.get(self.LineHeight, 0.)
        if scriptLineHeight is None:
            return height
        scale = 1. if scaling is None else scaling
        rules = {
            self.ProportionalHeight: scriptLineHeight * height / 100,
            self.FixedHeight: height * scale,
            self.MinimumHeight: max(scriptLineHeight, height * scale),
            self.LineDistanceHeight: scriptLineHeight + height * scale,
        }
        return rules.get(self.lineHeightType(), scriptLineHeight)

    def lineHeightType(self):
        """Return the unit policy associated with the stored height."""
        return self._props.get(self.LineHeightType, self.SingleHeight)
