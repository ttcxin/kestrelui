"""Qt-style cursor over Unicode text boundaries."""

from bisect import bisect_left, bisect_right
from enum import IntEnum, IntFlag


class QTextBoundaryFinder:
    """Navigate grapheme, word, sentence, and line boundaries in a string."""

    class BoundaryType(IntEnum):
        """Unicode segmentation algorithm to use."""

        Grapheme = 0
        Word = 1
        Sentence = 2
        Line = 3

    class BoundaryReason(IntFlag):
        """Why the current position is a boundary."""

        NotAtBoundary = 0
        BreakOpportunity = 0x1F
        StartOfItem = 0x20
        EndOfItem = 0x40
        MandatoryBreak = 0x80
        SoftHyphen = 0x100

    BoundaryReasons = BoundaryReason
    locals().update(BoundaryType.__members__)
    locals().update(BoundaryReason.__members__)

    def __init__(self, type=None, string=""):
        if isinstance(type, QTextBoundaryFinder):
            self.__dict__.update(type.__dict__)
            return
        from kestrelui.gui.text.graphemes import grapheme_boundaries
        from kestrelui.gui.text.linebreak import line_breaks
        from kestrelui.gui.text.words import word_boundaries

        from ._sentencebreak import sentence_boundaries

        self._valid = type is not None
        self._type = self.Grapheme if type is None else self.BoundaryType(type)
        self._string = string
        self._position = 0 if self._valid else -1
        boundaries = (grapheme_boundaries, word_boundaries, sentence_boundaries, line_breaks)
        points = boundaries[self._type](string) if self._valid else ()
        self._points = ((0,) + points) if self._type == self.Line else points

    def isValid(self):
        """Return whether a boundary type was supplied."""
        return self._valid

    def type(self):
        """Return the selected segmentation algorithm."""
        return self._type

    def string(self):
        """Return the segmented text."""
        return self._string

    def position(self):
        """Return the current code-point offset, or -1 after an unsuccessful step."""
        return self._position

    def setPosition(self, position):
        """Move to a code-point offset, clamping to the extent of the text."""
        if self._valid:
            self._position = max(0, min(position, len(self._string)))

    def toStart(self):
        """Move to the beginning of the text."""
        self.setPosition(0)

    def toEnd(self):
        """Move to the end of the text."""
        self.setPosition(len(self._string))

    def toNextBoundary(self):
        """Move to the next break, returning -1 after the final break."""
        if self._position != -1:
            index = bisect_right(self._points, self._position)
            self._position = self._points[index] if index < len(self._points) else -1
        return self._position

    def toPreviousBoundary(self):
        """Move to the previous break, returning -1 before the first break."""
        if self._position != -1:
            index = bisect_left(self._points, self._position)
            self._position = self._points[index - 1] if index else -1
        return self._position

    def isAtBoundary(self):
        """Return whether the current offset is a break."""
        index = bisect_left(self._points, self._position)
        return index < len(self._points) and self._points[index] == self._position

    def boundaryReasons(self):
        """Describe the break and the adjacent items at the current position."""
        if not self.isAtBoundary():
            return self.NotAtBoundary
        reason = self.BreakOpportunity
        pos = self._position
        index = bisect_left(self._points, pos)
        if self._type == self.Line:
            from kestrelui.gui.text.linebreak import _HARD, _line

            if pos in (0, len(self._string)) or _line(ord(self._string[pos - 1])) in _HARD:
                reason |= self.MandatoryBreak
                if pos:
                    reason |= self.EndOfItem
                if pos < len(self._string):
                    reason |= self.StartOfItem
            elif self._string[pos - 1] == "\u00ad":
                reason |= self.SoftHyphen
            return reason
        if index and (self._type != self.Word or self._has_word(self._points[index - 1], pos)):
            reason |= self.EndOfItem
        if index + 1 < len(self._points) and (
            self._type != self.Word or self._has_word(pos, self._points[index + 1])
        ):
            reason |= self.StartOfItem
        return reason

    def _has_word(self, start, end):
        return any(ch.isalnum() or ch == "_" for ch in self._string[start:end])
