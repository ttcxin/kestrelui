"""Value types for document character and paragraph formatting."""

from enum import IntEnum, IntFlag
from dataclasses import dataclass

from kestrelui.core import Qt

from .brush import QBrush
from .color import QColor
from .font import QFont
from .pen import QPen


class QTextFormat:
    """A sparse set of formatting properties with value semantics."""

    class Property(IntEnum):
        """Property identifiers for the supported text formats."""

        ObjectIndex = 0
        ObjectType = 0x2f00
        CssFloat = 0x800
        LayoutDirection = 0x801
        PageBreakPolicy = 0x7000
        ImageQuality = 0x5014
        BlockMarker = 0x10a0
        BlockTrailingHorizontalRulerWidth = 0x1060
        ListStyle = 0x3000
        ListIndent = 0x3001
        ListNumberPrefix = 0x3002
        ListNumberSuffix = 0x3003
        FrameBorder = 0x4000
        FrameMargin = 0x4001
        FramePadding = 0x4002
        FrameWidth = 0x4003
        FrameHeight = 0x4004
        FrameTopMargin = 0x4005
        FrameBottomMargin = 0x4006
        FrameLeftMargin = 0x4007
        FrameRightMargin = 0x4008
        FrameBorderBrush = 0x4009
        TableColumns = 0x4100
        TableColumnWidthConstraints = 0x4101
        TableCellSpacing = 0x4102
        TableCellPadding = 0x4103
        TableHeaderRowCount = 0x4104
        TableBorderCollapse = 0x4105
        TableCellRowSpan = 0x4810
        TableCellColumnSpan = 0x4811
        TableCellTopPadding = 0x4812
        TableCellBottomPadding = 0x4813
        TableCellLeftPadding = 0x4814
        TableCellRightPadding = 0x4815
        TableCellTopBorder = 0x4816
        TableCellBottomBorder = 0x4817
        TableCellLeftBorder = 0x4818
        TableCellRightBorder = 0x4819
        TableCellTopBorderStyle = 0x481a
        TableCellBottomBorderStyle = 0x481b
        TableCellLeftBorderStyle = 0x481c
        TableCellRightBorderStyle = 0x481d
        TableCellTopBorderBrush = 0x481e
        TableCellBottomBorderBrush = 0x481f
        TableCellLeftBorderBrush = 0x4820
        TableCellRightBorderBrush = 0x4821
        FrameBorderStyle = 0x4010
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
        AnchorName = 8242
        BackgroundImageUrl = 2083
        BlockCodeFence = 4241
        BlockCodeLanguage = 4240
        BlockLeftMargin = 4146
        BlockNonBreakableLines = 4176
        BlockQuoteLevel = 4224
        BlockRightMargin = 4147
        FirstFontProperty = 8160
        FontCapitalization = 8160
        FontFamilies = 8167
        FontFixedPitch = 8200
        FontHintingPreference = 8166
        FontKerning = 8165
        FontLetterSpacing = 8161
        FontLetterSpacingType = 8243
        FontOverline = 8198
        FontSizeAdjustment = 8194
        FontSizeIncrement = 8194
        FontStretch = 8244
        FontStyleHint = 8163
        FontStyleName = 8168
        FontStyleStrategy = 8164
        FontWordSpacing = 8162
        ImageAltText = 20482
        ImageTitle = 20481
        LastFontProperty = 8201
        OutlinePen = 2064
        TabPositions = 4149
        TextIndent = 4148
        TextOutline = 8226
        TextToolTip = 8228
        TextUnderlineColor = 8208
        TextUnderlineStyle = 8227
        TextVerticalAlignment = 8225

    class FormatType(IntEnum):
        """Distinguish character and block formats."""

        InvalidFormat = -1
        BlockFormat = 1
        CharFormat = 2
        ListFormat = 3
        FrameFormat = 5
        UserFormat = 100
        TableFormat = 4

    class ObjectTypes(IntEnum):
        """Object identifiers stored in a text format."""

        NoObject, ImageObject, TableObject, TableCellObject = range(4)
        UserObject = 0x1000

    class PageBreakFlag(IntFlag):
        """Page-break preferences for block-level objects."""

        PageBreak_Auto = 0
        PageBreak_AlwaysBefore = 1
        PageBreak_AlwaysAfter = 16

    PageBreakFlags = PageBreakFlag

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

    def isEmpty(self):
        """Return whether this format has any explicitly set properties."""
        return not self._props

    def _typed_property(self, key, kind):
        value = self._props.get(key)
        return kind(value) if type(value) is kind else kind()

    def boolProperty(self, key):
        """Read a boolean property, using false if its type differs."""
        return self._typed_property(key, bool)

    def intProperty(self, key):
        """Read an integer property, using zero if its type differs."""
        value = self._props.get(key)
        return int(value) if isinstance(value, int) and not isinstance(value, bool) else 0

    def doubleProperty(self, key):
        """Read a floating-point property, using zero if its type differs."""
        return self._typed_property(key, float)

    def stringProperty(self, key):
        """Read a string property, using an empty string if its type differs."""
        return self._typed_property(key, str)

    def colorProperty(self, key):
        """Copy a color property, using an invalid color if its type differs."""
        return self._typed_property(key, QColor)

    def brushProperty(self, key):
        """Copy a brush property, using an empty brush if its type differs."""
        return self._typed_property(key, QBrush)

    def penProperty(self, key):
        """Copy a pen property, using the default pen if its type differs."""
        return self._typed_property(key, QPen)

    def lengthProperty(self, key):
        """Return a length property or a variable length for another type."""
        value = self._props.get(key)
        return value if isinstance(value, QTextLength) else QTextLength()

    def lengthVectorProperty(self, key):
        """Return a copy of a length list, or an empty list for another type."""
        value = self._props.get(key)
        if isinstance(value, (list, tuple)) and all(isinstance(item, QTextLength) for item in value):
            return list(value)
        return []

    def swap(self, other):
        """Exchange the format type and explicit properties of two values."""
        self._type, other._type = other._type, self._type
        self._props, other._props = other._props, self._props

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


    def objectIndex(self):
        """Return the index of the associated document object."""
        return self._props.get(self.ObjectIndex, -1)

    def setObjectIndex(self, index):
        """Set the associated document object index."""
        self.setProperty(self.ObjectIndex, int(index))

    def objectType(self):
        """Return the inline or structural object type."""
        return self._props.get(self.ObjectType, self.NoObject)

    def setObjectType(self, type):
        """Set the inline or structural object type."""
        self.setProperty(self.ObjectType, int(type))

    def isListFormat(self):
        """Return whether this describes a list."""
        return self.type() == self.ListFormat

    def toListFormat(self):
        """Return a list format copy."""
        return QTextListFormat(self if self.isListFormat() else None)

    def isFrameFormat(self):
        """Return whether this describes a frame."""
        return self.type() == self.FrameFormat

    def toFrameFormat(self):
        """Return a frame format copy."""
        return QTextFrameFormat(self if self.isFrameFormat() else None)

    def isTableFormat(self):
        """Return whether this describes a table."""
        return self.isFrameFormat() and self.objectType() == self.TableObject

    def toTableFormat(self):
        """Return a table format copy."""
        return QTextTableFormat(self if self.isTableFormat() else None)

    def isTableCellFormat(self):
        """Return whether this describes a tablecell."""
        return self.isCharFormat() and self.objectType() == self.TableCellObject

    def toTableCellFormat(self):
        """Return a tablecell format copy."""
        return QTextTableCellFormat(self if self.isTableCellFormat() else None)

    def isImageFormat(self):
        """Return whether this describes a image."""
        return self.isCharFormat() and self.objectType() == self.ImageObject

    def toImageFormat(self):
        """Return a image format copy."""
        return QTextImageFormat(self if self.isImageFormat() else None)

    def layoutDirection(self):
        """Return the explicitly assigned layout direction or automatic direction."""
        return self._props.get(self.LayoutDirection, Qt.LayoutDirectionAuto)

    def setLayoutDirection(self, direction):
        """Set the layout direction for this format."""
        self.setProperty(self.LayoutDirection, Qt.LayoutDirection(direction))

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


for _enum in (QTextFormat.Property, QTextFormat.FormatType, QTextFormat.ObjectTypes, QTextFormat.PageBreakFlag):
    for _name, _member in _enum.__members__.items():
        setattr(QTextFormat, _name, _member)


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

    class UnderlineStyle(IntEnum):
        """Decoration styles stored in character formats."""

        NoUnderline = 0
        SingleUnderline = 1
        DashUnderline = 2
        DotLine = 3
        DashDotLine = 4
        DashDotDotLine = 5
        WaveUnderline = 6
        SpellCheckUnderline = 7

    locals().update(UnderlineStyle.__members__)

    class VerticalAlignment(IntEnum):
        """Place a run relative to the surrounding line."""

        AlignNormal, AlignSuperScript, AlignSubScript, AlignMiddle, AlignTop, AlignBottom, AlignBaseline = range(7)

    class FontPropertiesInheritanceBehavior(IntEnum):
        """Select which font fields to copy into the format."""

        FontPropertiesSpecifiedOnly, FontPropertiesAll = range(2)

    locals().update(VerticalAlignment.__members__)
    locals().update(FontPropertiesInheritanceBehavior.__members__)

    _type = QTextFormat.CharFormat
    fontFamily, setFontFamily = _accessors(QTextFormat.FontFamily, "", str, "font family")
    fontPointSize, _set_point_size = _accessors(QTextFormat.FontPointSize, 0., float, "point size")
    fontWeight, setFontWeight = _accessors(QTextFormat.FontWeight, QFont.Normal, int, "font weight")
    fontItalic, setFontItalic = _accessors(QTextFormat.FontItalic, False, bool, "italic flag")
    fontStrikeOut, setFontStrikeOut = _accessors(QTextFormat.FontStrikeOut, False, bool, "strikeout flag")
    anchorHref, setAnchorHref = _accessors(QTextFormat.AnchorHref, "", str, "link destination")
    isAnchor, setAnchor = _accessors(QTextFormat.IsAnchor, False, bool, "anchor flag")

    toolTip, setToolTip = _accessors(QTextFormat.TextToolTip, "", str, "text tooltip")
    fontStyleHint, _set_style_hint = _accessors(QTextFormat.FontStyleHint, QFont.Helvetica,
                                               QFont.StyleHint, "font style hint")
    fontStyleStrategy, setFontStyleStrategy = _accessors(
        QTextFormat.FontStyleStrategy, QFont.PreferDefault, QFont.StyleStrategy, "font style strategy")

    fontCapitalization, setFontCapitalization = _accessors(
        QTextFormat.FontCapitalization, QFont.MixedCase, QFont.Capitalization, "capitalization mode")
    fontFixedPitch, setFontFixedPitch = _accessors(QTextFormat.FontFixedPitch, False, bool, "fixed-pitch flag")
    fontHintingPreference, setFontHintingPreference = _accessors(
        QTextFormat.FontHintingPreference, QFont.PreferDefaultHinting, QFont.HintingPreference, "hinting preference")
    fontKerning, setFontKerning = _accessors(QTextFormat.FontKerning, False, bool, "kerning flag")
    fontLetterSpacing, setFontLetterSpacing = _accessors(
        QTextFormat.FontLetterSpacing, 0., float, "letter spacing")
    fontLetterSpacingType, setFontLetterSpacingType = _accessors(
        QTextFormat.FontLetterSpacingType, QFont.PercentageSpacing, QFont.SpacingType, "letter spacing unit")
    fontOverline, setFontOverline = _accessors(QTextFormat.FontOverline, False, bool, "overline flag")
    fontStretch, setFontStretch = _accessors(QTextFormat.FontStretch, 0, int, "font stretch")
    fontStyleName, setFontStyleName = _accessors(QTextFormat.FontStyleName, None, str, "font style name")
    fontWordSpacing, setFontWordSpacing = _accessors(QTextFormat.FontWordSpacing, 0., float, "word spacing")
    verticalAlignment, setVerticalAlignment = _accessors(
        QTextFormat.TextVerticalAlignment, AlignNormal, VerticalAlignment, "vertical alignment")

    def textOutline(self):
        """Return a copy of the pen used to draw the text outline."""
        return QPen(self._props.get(self.TextOutline, QPen(Qt.NoPen)))

    def setTextOutline(self, pen):
        """Copy the pen that describes the text outline."""
        self.setProperty(self.TextOutline, QPen(pen))

    def tableCellColumnSpan(self):
        """Return the number of columns covered by the table cell."""
        return self._props.get(self.TableCellColumnSpan, 1)

    def setTableCellColumnSpan(self, span):
        """Set the horizontal span of the table cell."""
        self._set_cell_span(self.TableCellColumnSpan, span)

    def tableCellRowSpan(self):
        """Return the number of rows covered by the table cell."""
        return self._props.get(self.TableCellRowSpan, 1)

    def setTableCellRowSpan(self, span):
        """Set the vertical span of the table cell."""
        self._set_cell_span(self.TableCellRowSpan, span)

    def _set_cell_span(self, prop, span):
        if span <= 1:
            self.clearProperty(prop)
        else:
            self.setProperty(prop, int(span))

    def underlineColor(self):
        """Return a copy of the decoration color, invalid when inherited."""
        return QColor(self.property(self.TextUnderlineColor) or QColor())

    def setUnderlineColor(self, color):
        """Set the decoration color without changing the foreground brush."""
        self.setProperty(self.TextUnderlineColor, QColor(color))

    def setFontStyleHint(self, hint, strategy=QFont.PreferDefault):
        """Set the requested generic font family and its matching strategy."""
        self._set_style_hint(hint)
        QTextCharFormat.setFontStyleStrategy(self, strategy)

    def fontFamilies(self):
        """Return explicit family preferences, or None if this format inherits them."""
        families = self.property(self.FontFamilies)
        return None if families is None else list(families)

    def setFontFamilies(self, families):
        """Set the ordered font family preferences for this format."""
        self.setProperty(self.FontFamilies, tuple(map(str, families)))

    def underlineStyle(self):
        """Return the named underline decoration."""
        style = self.property(self.TextUnderlineStyle)
        if style is None:
            return self.SingleUnderline if self.property(self.FontUnderline) else self.NoUnderline
        return self.UnderlineStyle(style)

    def setUnderlineStyle(self, style):
        """Set the decoration and update the legacy single-underline flag."""
        style = self.UnderlineStyle(style)
        self.setProperty(self.TextUnderlineStyle, style)
        self.setProperty(self.FontUnderline, style == self.SingleUnderline)

    def fontUnderline(self):
        """Return whether single underlining is selected."""
        return QTextCharFormat.underlineStyle(self) == self.SingleUnderline

    def setFontUnderline(self, enabled):
        """Select single underlining or turn underlining off."""
        self.setProperty(self.TextUnderlineStyle, self.SingleUnderline if enabled else self.NoUnderline)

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
        self.setProperty(self.TextUnderlineStyle, self.SingleUnderline if font.underline() else self.NoUnderline)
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
        if self.hasProperty(self.FontFamilies):
            font.setFamilies(self.property(self.FontFamilies))
        if self.hasProperty(self.FontLetterSpacing) or self.hasProperty(self.FontLetterSpacingType):
            font.setLetterSpacing(self._props.get(self.FontLetterSpacingType, font.letterSpacingType()),
                                  self._props.get(self.FontLetterSpacing, font.letterSpacing()))
        if self.hasProperty(self.TextUnderlineStyle):
            font.setUnderline(QTextCharFormat.fontUnderline(self))
        if not self.hasProperty(self.FontPointSize) and self.hasProperty(self.FontPixelSize):
            pixel_size = self.property(self.FontPixelSize)
            if pixel_size > 0:
                font.setPixelSize(round(pixel_size))
        return font


_FONT_PROPERTIES = (
    (QTextFormat.FontFamily, "family", "setFamily"),
    (QTextFormat.FontStyleHint, "styleHint", "setStyleHint"),
    (QTextFormat.FontStyleStrategy, "styleStrategy", "setStyleStrategy"),
    (QTextFormat.FontPointSize, "pointSizeF", "setPointSizeF"),
    (QTextFormat.FontWeight, "weight", "setWeight"),
    (QTextFormat.FontItalic, "italic", "setItalic"),
    (QTextFormat.FontUnderline, "underline", "setUnderline"),
    (QTextFormat.FontStrikeOut, "strikeOut", "setStrikeOut"),
    (QTextFormat.FontCapitalization, "capitalization", "setCapitalization"),
    (QTextFormat.FontFixedPitch, "fixedPitch", "setFixedPitch"),
    (QTextFormat.FontHintingPreference, "hintingPreference", "setHintingPreference"),
    (QTextFormat.FontKerning, "kerning", "setKerning"),
    (QTextFormat.FontOverline, "overline", "setOverline"),
    (QTextFormat.FontStretch, "stretch", "setStretch"),
    (QTextFormat.FontStyleName, "styleName", "setStyleName"),
    (QTextFormat.FontWordSpacing, "wordSpacing", "setWordSpacing"),
)


class QTextBlockFormat(QTextFormat):
    """Alignment, indentation, spacing and metadata for a paragraph."""

    class MarkerType(IntEnum):
        """Task-list marker shown beside a paragraph."""

        NoMarker, Unchecked, Checked = range(3)

    _type = QTextFormat.BlockFormat
    marker, setMarker = _accessors(QTextFormat.BlockMarker, MarkerType.NoMarker, MarkerType, "task marker")
    class LineHeightTypes(IntEnum):
        """Select how the stored height determines paragraph line spacing."""

        SingleHeight, ProportionalHeight, FixedHeight, MinimumHeight, LineDistanceHeight = range(5)

    locals().update(LineHeightTypes.__members__)

    alignment, setAlignment = _accessors(QTextFormat.BlockAlignment, Qt.AlignLeft, Qt.AlignmentFlag, "alignment")
    indent, setIndent = _accessors(QTextFormat.BlockIndent, 0, int, "indent level")
    topMargin, setTopMargin = _accessors(QTextFormat.BlockTopMargin, 0., float, "top margin")
    bottomMargin, setBottomMargin = _accessors(QTextFormat.BlockBottomMargin, 0., float, "bottom margin")
    leftMargin, setLeftMargin = _accessors(QTextFormat.BlockLeftMargin, 0., float, "left margin")
    rightMargin, setRightMargin = _accessors(QTextFormat.BlockRightMargin, 0., float, "right margin")
    textIndent, setTextIndent = _accessors(QTextFormat.TextIndent, 0., float, "first-line indent")
    nonBreakableLines, setNonBreakableLines = _accessors(
        QTextFormat.BlockNonBreakableLines, False, bool, "line wrapping constraint")
    pageBreakPolicy, setPageBreakPolicy = _accessors(
        QTextFormat.PageBreakPolicy, QTextFormat.PageBreak_Auto, QTextFormat.PageBreakFlags, "page break flags")
    headingLevel, setHeadingLevel = _accessors(QTextFormat.HeadingLevel, 0, int, "heading level")

    def tabPositions(self):
        """Return copies of the explicit tab stops for this paragraph."""
        return self.property(self.TabPositions) or []

    def setTabPositions(self, tabs):
        """Store a copy of the paragraph's tab stops."""
        self.setProperty(self.TabPositions, list(tabs))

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


@dataclass(frozen=True, slots=True, init=False)
class QTextLength:
    """Width or height measured in pixels, percentage, or remaining space."""

    class Type(IntEnum):
        """Unit used by the length."""

        VariableLength, FixedLength, PercentageLength = range(3)

    VariableLength, FixedLength, PercentageLength = Type
    _type: Type
    _value: float

    def __init__(self, type=Type.VariableLength, value=0):
        object.__setattr__(self, "_type", type.type() if isinstance(type, QTextLength) else self.Type(type))
        object.__setattr__(self, "_value", type.rawValue() if isinstance(type, QTextLength) else float(value))

    def type(self):
        """Return the unit of the length."""
        return self._type

    def rawValue(self):
        """Return the value in the length's own unit."""
        return self._value

    def value(self, maximumLength):
        """Resolve the length against the supplied available size."""
        if self._type == self.FixedLength:
            return self._value
        if self._type == self.PercentageLength:
            return maximumLength * self._value / 100
        return maximumLength


def _length(value):
    return value if isinstance(value, QTextLength) else QTextLength(QTextLength.FixedLength, value)


class QTextListFormat(QTextFormat):
    """Marker style, nesting depth and numeric marker decorations."""

    class Style(IntEnum):
        """Bullet and numbering styles."""

        ListDisc = -1
        ListCircle = -2
        ListSquare = -3
        ListDecimal = -4
        ListLowerAlpha = -5
        ListUpperAlpha = -6
        ListLowerRoman = -7
        ListUpperRoman = -8
        ListStyleUndefined = 0

    _type = QTextFormat.ListFormat
    style, setStyle = _accessors(QTextFormat.ListStyle, Style.ListStyleUndefined, Style, "marker style")
    indent, setIndent = _accessors(QTextFormat.ListIndent, 1, int, "list nesting level")
    numberPrefix, setNumberPrefix = _accessors(QTextFormat.ListNumberPrefix, "", str, "number prefix")
    numberSuffix, setNumberSuffix = _accessors(QTextFormat.ListNumberSuffix, ".", str, "number suffix")


class QTextFrameFormat(QTextFormat):
    """Box geometry, border, flow and pagination preferences for a frame."""

    class Position(IntEnum):
        """Position of the frame in the text flow."""

        InFlow, FloatLeft, FloatRight = range(3)

    class BorderStyle(IntEnum):
        """Line treatment for the frame border."""

        BorderStyle_None, BorderStyle_Dotted, BorderStyle_Dashed, BorderStyle_Solid, BorderStyle_Double = range(5)
        BorderStyle_DotDash, BorderStyle_DotDotDash, BorderStyle_Groove = range(5, 8)
        BorderStyle_Ridge, BorderStyle_Inset, BorderStyle_Outset = range(8, 11)

    _type = QTextFormat.FrameFormat
    position, setPosition = _accessors(QTextFormat.CssFloat, Position.InFlow, Position, "flow position")
    width, setWidth = _accessors(QTextFormat.FrameWidth, QTextLength(), _length, "frame width")
    height, setHeight = _accessors(QTextFormat.FrameHeight, QTextLength(), _length, "frame height")
    margin, setMargin = _accessors(QTextFormat.FrameMargin, 0., float, "common margin")
    padding, setPadding = _accessors(QTextFormat.FramePadding, 0., float, "inner padding")
    border, setBorder = _accessors(QTextFormat.FrameBorder, 0., float, "border width")
    borderStyle, setBorderStyle = _accessors(
        QTextFormat.FrameBorderStyle, BorderStyle.BorderStyle_Outset, BorderStyle, "border style")
    pageBreakPolicy, setPageBreakPolicy = _accessors(
        QTextFormat.PageBreakPolicy, QTextFormat.PageBreak_Auto, QTextFormat.PageBreakFlags, "page break policy")

    def borderBrush(self):
        """Return a copy of the frame's border brush."""
        return self.property(self.FrameBorderBrush) or QBrush(Qt.darkGray)

    def setBorderBrush(self, brush):
        """Set the frame's border brush."""
        self.setProperty(self.FrameBorderBrush, QBrush(brush))


def _install_sides(format_class, prefix, suffix, default, convert):
    for side in ("Top", "Bottom", "Left", "Right"):
        key = getattr(QTextFormat, prefix + side + suffix)
        name = side + suffix
        get, setter = _accessors(key, default, convert, name.lower())
        if suffix == "Margin":
            def get(self, key=key):
                """Return this side's margin, falling back to the common margin."""
                return self._props.get(key, self.margin())
        elif convert is QBrush:
            def get(self, key=key):
                """Return a copy of this side's brush."""
                return self.property(key) or QBrush()
        setattr(format_class, name[0].lower() + name[1:], get)
        setattr(format_class, "set" + name, setter)


_install_sides(QTextFrameFormat, "Frame", "Margin", 0., float)


class QTextTableFormat(QTextFrameFormat):
    """Frame formatting with column constraints and table cell defaults."""

    def __init__(self, other=None):
        super().__init__(other)
        self.setObjectType(self.TableObject)

    columns, setColumns = _accessors(QTextFormat.TableColumns, 1, int, "column count")
    cellPadding, setCellPadding = _accessors(QTextFormat.TableCellPadding, 0., float, "cell padding")
    cellSpacing, setCellSpacing = _accessors(QTextFormat.TableCellSpacing, 2., float, "cell spacing")
    border, setBorder = _accessors(QTextFormat.FrameBorder, 1., float, "table border width")
    alignment, setAlignment = _accessors(QTextFormat.BlockAlignment, Qt.AlignLeft, Qt.AlignmentFlag, "table alignment")
    headerRowCount, setHeaderRowCount = _accessors(QTextFormat.TableHeaderRowCount, 0, int, "header row count")
    borderCollapse, setBorderCollapse = _accessors(QTextFormat.TableBorderCollapse, False, bool, "collapsed border flag")

    def columnWidthConstraints(self):
        """Return a copy of the column length constraints."""
        return list(self._props.get(self.TableColumnWidthConstraints, ()))

    def setColumnWidthConstraints(self, constraints):
        """Set the column length constraints in column order."""
        self.setProperty(self.TableColumnWidthConstraints, tuple(map(QTextLength, constraints)))

    def clearColumnWidthConstraints(self):
        """Return all columns to variable width."""
        self.clearProperty(self.TableColumnWidthConstraints)


class QTextTableCellFormat(QTextCharFormat):
    """Background, padding and per-side borders for a cell."""

    def __init__(self, other=None):
        super().__init__(other)
        self.setObjectType(self.TableCellObject)

    def setPadding(self, padding):
        """Set padding on all four sides of the cell."""
        for side in (self.setTopPadding, self.setBottomPadding, self.setLeftPadding, self.setRightPadding):
            side(padding)

    def setBorder(self, width):
        """Set border width on all four sides of the cell."""
        for side in (self.setTopBorder, self.setBottomBorder, self.setLeftBorder, self.setRightBorder):
            side(width)

    def setBorderStyle(self, style):
        """Set the border style on all four sides of the cell."""
        for side in (self.setTopBorderStyle, self.setBottomBorderStyle, self.setLeftBorderStyle, self.setRightBorderStyle):
            side(style)

    def setBorderBrush(self, brush):
        """Set the border brush on all four sides of the cell."""
        for side in (self.setTopBorderBrush, self.setBottomBorderBrush, self.setLeftBorderBrush, self.setRightBorderBrush):
            side(brush)


_install_sides(QTextTableCellFormat, "TableCell", "Padding", 0., float)
_install_sides(QTextTableCellFormat, "TableCell", "Border", 0., float)
_install_sides(QTextTableCellFormat, "TableCell", "BorderStyle", QTextFrameFormat.BorderStyle.BorderStyle_None,
               QTextFrameFormat.BorderStyle)
_install_sides(QTextTableCellFormat, "TableCell", "BorderBrush", None, QBrush)


class QTextImageFormat(QTextCharFormat):
    """Resource name, display size and encoding quality of an inline image."""

    def __init__(self, other=None):
        super().__init__(other)
        self.setObjectType(self.ImageObject)

    name, setName = _accessors(QTextFormat.ImageName, "", str, "image resource name")
    width, setWidth = _accessors(QTextFormat.ImageWidth, 0., float, "image width")
    height, setHeight = _accessors(QTextFormat.ImageHeight, 0., float, "image height")
    quality, setQuality = _accessors(QTextFormat.ImageQuality, 100, int, "image encoding quality")


for _class, _enums in ((QTextListFormat, (QTextListFormat.Style,)),
                       (QTextFrameFormat, (QTextFrameFormat.Position, QTextFrameFormat.BorderStyle)),
                       (QTextBlockFormat, (QTextBlockFormat.MarkerType,))):
    for _enum in _enums:
        for _member in _enum:
            setattr(_class, _member.name, _member)
