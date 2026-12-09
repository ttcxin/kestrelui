"""Alignment, wrapping and direction preferences for text layout."""

from enum import IntEnum, IntFlag
from math import isfinite

from kiteui.core import Qt

from .text import HAlign, LayoutOptions, TextDirection, WrapMode


class _WrapMode(IntEnum):
    NoWrap = 0
    WordWrap = 1
    ManualWrap = 2
    WrapAnywhere = 3
    WrapAtWordBoundaryOrAnywhere = 4


class _Flag(IntFlag):
    ShowTabsAndSpaces = 0x01
    ShowLineAndParagraphSeparators = 0x02
    AddSpaceForLineAndParagraphSeparators = 0x04
    SuppressColors = 0x08
    ShowDocumentTerminator = 0x10
    IncludeTrailingSpaces = 0x80000000


_ENGINE_WRAP = (
    WrapMode.NoWrap, WrapMode.WordWrap, WrapMode.NoWrap, WrapMode.WrapAnywhere,
    WrapMode.WrapAtWordBoundaryOrAnywhere,
)
_DIRECTIONS = (TextDirection.LeftToRight, TextDirection.RightToLeft, TextDirection.Auto)


class QTextOption:
    """Value object carrying paragraph layout options and display flags."""

    WrapMode = _WrapMode
    Flag = Flags = _Flag
    __slots__ = ("_alignment", "_wrap", "_flags", "_tab_distance", "_direction")

    def __init__(self, alignment=None):
        if isinstance(alignment, QTextOption):
            for name in self.__slots__:
                setattr(self, name, getattr(alignment, name))
        else:
            self._alignment = Qt.AlignLeft if alignment is None else Qt.AlignmentFlag(alignment)
            self._wrap = self.WordWrap
            self._flags = self.Flags(0)
            self._tab_distance = -1.0
            self._direction = Qt.LayoutDirectionAuto if alignment is None else Qt.LeftToRight

    def alignment(self):
        """Return the alignment flags."""
        return self._alignment

    def setAlignment(self, alignment):
        """Set the alignment flags."""
        self._alignment = Qt.AlignmentFlag(alignment)

    def wrapMode(self):
        """Return the paragraph wrapping policy."""
        return self._wrap

    def setWrapMode(self, mode):
        """Set the paragraph wrapping policy."""
        self._wrap = self.WrapMode(mode)

    def flags(self):
        """Return the display flags."""
        return self._flags

    def setFlags(self, flags):
        """Record the display flags."""
        self._flags = self.Flags(flags)

    def tabStopDistance(self):
        """Return the tab interval in pixels, or -1 for the font default."""
        return self._tab_distance

    def setTabStopDistance(self, distance):
        """Set the pixel interval between tab stops."""
        if not isfinite(distance):
            raise ValueError("tab stop distance must be finite")
        self._tab_distance = float(distance)

    tabStop = tabStopDistance
    setTabStop = setTabStopDistance

    def textDirection(self):
        """Return the base paragraph direction preference."""
        return self._direction

    def setTextDirection(self, direction):
        """Set a left-to-right, right-to-left, or automatic paragraph direction."""
        self._direction = Qt.LayoutDirection(direction)

    def _engine_options(self, width, line_height):
        if self._alignment & Qt.AlignHCenter:
            align = HAlign.Center
        elif self._alignment & Qt.AlignRight:
            align = HAlign.Right
        elif self._alignment & Qt.AlignJustify:
            align = HAlign.Justify
        else:
            align = HAlign.Left
        return LayoutOptions(
            width=width, wrap=_ENGINE_WRAP[self._wrap], align=align,
            direction=_DIRECTIONS[self._direction], line_height=line_height,
            tab_width=self._tab_distance if self._tab_distance > 0 else None,
            include_trailing_spaces=bool(self._flags & self.IncludeTrailingSpaces),
            relative_alignment=not self._alignment & Qt.AlignAbsolute,
        )

    @classmethod
    def _from_text_flags(cls, flags, tab_stops=0):
        option = cls()
        option._alignment = Qt.AlignmentFlag(flags & (Qt.AlignHorizontal_Mask | Qt.AlignTop | Qt.AlignVCenter | Qt.AlignBottom))
        option._wrap = cls.NoWrap
        if not flags & Qt.TextSingleLine:
            if flags & Qt.TextWrapAnywhere:
                option._wrap = cls.WrapAnywhere
            elif flags & Qt.TextWordWrap:
                option._wrap = cls.WordWrap
        if flags & Qt.TextIncludeTrailingSpaces:
            option._flags |= cls.IncludeTrailingSpaces
        if flags & Qt.TextExpandTabs:
            option.setTabStopDistance(tab_stops)
        if flags & Qt.TextForceLeftToRight:
            option._direction = Qt.LeftToRight
        elif flags & Qt.TextForceRightToLeft:
            option._direction = Qt.RightToLeft
        return option


for _enum in (_WrapMode, _Flag):
    for _member in _enum:
        setattr(QTextOption, _member.name, _member)
