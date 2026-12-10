"""Alignment, wrapping and direction preferences for text layout."""

from enum import IntEnum
from dataclasses import dataclass
from math import isfinite

from kestrelui.core._signedflag import _SignedFlag
from kestrelui.core import Qt

from .text import HAlign, LayoutOptions, TextDirection, WrapMode


class _WrapMode(IntEnum):
    NoWrap = 0
    WordWrap = 1
    ManualWrap = 2
    WrapAnywhere = 3
    WrapAtWordBoundaryOrAnywhere = 4


class _Flag(_SignedFlag):
    ShowTabsAndSpaces = 0x01
    ShowLineAndParagraphSeparators = 0x02
    AddSpaceForLineAndParagraphSeparators = 0x04
    SuppressColors = 0x08
    ShowDocumentTerminator = 0x10
    IncludeTrailingSpaces = -2147483648


_ENGINE_WRAP = (
    WrapMode.NoWrap, WrapMode.WordWrap, WrapMode.NoWrap, WrapMode.WrapAnywhere,
    WrapMode.WrapAtWordBoundaryOrAnywhere,
)
_DIRECTIONS = (TextDirection.LeftToRight, TextDirection.RightToLeft, TextDirection.Auto)


class QTextOption:
    """Value object carrying paragraph layout options and display flags."""

    WrapMode = _WrapMode
    Flag = Flags = _Flag
    class TabType(IntEnum):
        """Alignment of the text following an explicit tab stop."""

        LeftTab, RightTab, CenterTab, DelimiterTab = range(4)

    LeftTab, RightTab, CenterTab, DelimiterTab = TabType

    @dataclass
    class Tab:
        """Position, alignment and optional delimiter of a tab stop."""

        position: float = 80.
        type: int = 0
        delimiter: str = ""

    __slots__ = ("_alignment", "_wrap", "_flags", "_tab_distance", "_direction", "_tabs", "_design_metrics")

    def __init__(self, alignment=None):
        if isinstance(alignment, QTextOption):
            for name in self.__slots__:
                setattr(self, name, getattr(alignment, name))
        else:
            self._tabs = ()
            self._design_metrics = False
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

    def tabs(self):
        """Return a copy of the explicit tab stops."""
        return [self.Tab(*tab) for tab in self._tabs]

    def setTabs(self, tabs):
        """Set explicit tab stops with alignment and delimiter preferences."""
        self._tabs = tuple(sorted((float(tab.position), self.TabType(tab.type), str(tab.delimiter))
                                  for tab in tabs if isfinite(tab.position) and tab.position >= 0))

    def tabArray(self):
        """Return the positions of the explicit stops."""
        return [tab[0] for tab in self._tabs]

    def setTabArray(self, positions):
        """Set the positions of explicit left-aligned stops."""
        self.setTabs(self.Tab(position) for position in positions)

    def useDesignMetrics(self):
        """Return whether font design metrics are requested."""
        return self._design_metrics

    def setUseDesignMetrics(self, enabled):
        """Set the design-metrics preference."""
        self._design_metrics = bool(enabled)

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
            tab_stops=self._tabs,
            space_for_separator=bool(self._flags & self.AddSpaceForLineAndParagraphSeparators),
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
    for _member in _enum.__members__.values():
        setattr(QTextOption, _member.name, _member)
