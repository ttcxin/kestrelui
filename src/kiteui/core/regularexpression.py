"""Regular expression search and iteration over Python strings."""

from enum import IntEnum, IntFlag
import re



class QRegularExpressionMatch:
    """The result of searching for a regular expression in text."""

    __slots__ = ("_match", "_regex", "_type", "_options", "_valid", "_partial")

    def __init__(self, match=None, regex=None, type=0, options=0, valid=True, partial=False):
        if isinstance(match, QRegularExpressionMatch):
            match, regex, type, options, valid, partial = (match._match, match._regex, match._type,
                                                            match._options, match._valid, match._partial)
        self._match, self._regex, self._valid, self._partial = match, regex, valid, partial
        self._type = QRegularExpression.MatchType(type)
        self._options = QRegularExpression.MatchOption(options)

    def hasMatch(self):
        """Return whether the search matched the pattern."""
        return self._match is not None and not self._partial

    def captured(self, group=0):
        """Return the capture by index or name, or an empty string if absent."""
        if self._match is None:
            return ""
        try:
            return self._match.group(group) or ""
        except IndexError:
            return ""

    def hasPartialMatch(self):
        """Return whether the result is a partial match."""
        return self._partial

    def isValid(self):
        """Return whether the pattern and search parameters were valid."""
        return self._valid

    def regularExpression(self):
        """Return a copy of the expression used to produce this result."""
        return QRegularExpression() if self._regex is None else QRegularExpression(self._regex)

    def matchType(self):
        """Return the requested match type."""
        return self._type

    def matchOptions(self):
        """Return the options used by the search."""
        return self._options

    def _position(self, group, accessor):
        try:
            return getattr(self._match, accessor)(group) if self._match is not None else -1
        except IndexError:
            return -1

    def capturedStart(self, group=0):
        """Return the start of the capture, or -1 if no text was captured."""
        return self._position(group, "start")

    def capturedEnd(self, group=0):
        """Return the exclusive end of the capture, or -1 if absent."""
        return self._position(group, "end")

    def capturedLength(self, group=0):
        """Return the captured text length."""
        return self.capturedEnd(group) - self.capturedStart(group)

    def lastCapturedIndex(self):
        """Return the highest participating capture index."""
        if self._match is None:
            return -1
        return max(index for index in range(self._match.re.groups + 1)
                   if self.capturedStart(index) != -1)

    def capturedTexts(self):
        """Return the match and its participating captures."""
        return [self.captured(index) for index in range(self.lastCapturedIndex() + 1)]


class QRegularExpression:
    """A Qt-style regular expression backed by Python's regex engine."""

    __slots__ = ("_pattern", "_options", "_compiled", "_error", "_error_offset")

    class PatternOption(IntFlag):
        """Options controlling matching throughout the pattern."""

        NoPatternOption = 0
        CaseInsensitiveOption = 1
        DotMatchesEverythingOption = 2
        MultilineOption = 4
        ExtendedPatternSyntaxOption = 8

    PatternOptions = PatternOption
    NoPatternOption = PatternOption.NoPatternOption
    CaseInsensitiveOption = PatternOption.CaseInsensitiveOption
    DotMatchesEverythingOption = PatternOption.DotMatchesEverythingOption
    MultilineOption = PatternOption.MultilineOption
    ExtendedPatternSyntaxOption = PatternOption.ExtendedPatternSyntaxOption
    # Short names also describe the supported options.
    CaseInsensitive = CaseInsensitiveOption
    MultiLine = MultilineOption
    DotMatchesEverything = DotMatchesEverythingOption

    class MatchType(IntEnum):
        """Whether to accept full matches, partial matches, or neither."""

        NormalMatch = 0
        PartialPreferCompleteMatch = 1
        PartialPreferFirstMatch = 2
        NoMatch = 3

    class MatchOption(IntFlag):
        """Options that apply to a single matching operation."""

        NoMatchOption = 0
        AnchoredMatchOption = 1
        DontCheckSubjectStringMatchOption = 2

    MatchOptions = MatchOption
    locals().update(MatchType.__members__)
    locals().update(MatchOption.__members__)

    def __init__(self, pattern="", options=PatternOption.NoPatternOption):
        if isinstance(pattern, QRegularExpression):
            self._pattern, self._options = pattern._pattern, pattern._options
            self._compiled = pattern._compiled
            self._error, self._error_offset = pattern._error, pattern._error_offset
            return
        self._pattern = pattern
        self._options = self.PatternOption(options)
        self._compile()

    def _compile(self):
        flags = re.NOFLAG
        for option, flag in ((self.CaseInsensitiveOption, re.IGNORECASE),
                             (self.MultilineOption, re.MULTILINE),
                             (self.DotMatchesEverythingOption, re.DOTALL),
                             (self.ExtendedPatternSyntaxOption, re.VERBOSE)):
            if self._options & option:
                flags |= flag
        self._error, self._error_offset = "no error", -1
        try:
            from ._pcre import compile_pattern

            self._compiled = compile_pattern(self._pattern, flags)
        except (re.error, OverflowError, RecursionError) as error:
            self._compiled = None
            self._error = error.msg if isinstance(error, re.error) else str(error)
            pos = error.pos if isinstance(error, re.error) else None
            prefix = self._pattern[:pos]
            self._error_offset = len(prefix.encode("utf-16-le", errors="surrogatepass")) // 2

    def pattern(self):
        """Return the expression text."""
        return self._pattern

    def setPattern(self, pattern):
        """Replace and compile the expression text."""
        self._pattern = pattern
        self._compile()

    def patternOptions(self):
        """Return the active pattern options."""
        return self._options

    def setPatternOptions(self, options):
        """Replace the matching options and compile the expression."""
        self._options = self.PatternOption(options)
        self._compile()

    def isValid(self):
        """Return whether the pattern compiled successfully."""
        return self._compiled is not None

    def errorString(self):
        """Return the reason an invalid pattern could not be compiled."""
        return self._error

    def patternErrorOffset(self):
        """Return the error's UTF-16 offset in the original pattern, or -1."""
        return self._error_offset

    def match(self, subject, offset=0, matchType=NormalMatch, matchOptions=NoMatchOption):
        """Search for the first match, using a negative offset relative to the end."""
        return self.globalMatch(subject, offset, matchType, matchOptions).next()

    def globalMatch(self, subject, offset=0, matchType=NormalMatch, matchOptions=NoMatchOption):
        """Return a cursor over non-overlapping matches, including empty matches."""
        return QRegularExpressionMatchIterator(self, subject, offset, matchType, matchOptions)

    def captureCount(self):
        """Return the number of explicit capture groups, or -1 for an invalid pattern."""
        return -1 if self._compiled is None else self._compiled.groups

    def namedCaptureGroups(self):
        """Return capture names indexed by group number."""
        if self._compiled is None:
            return []
        names = [""] * (self._compiled.groups + 1)
        for name, index in self._compiled.groupindex.items():
            names[index] = name
        return names

    def __eq__(self, other):
        if not isinstance(other, QRegularExpression):
            return NotImplemented
        return (self._pattern, self._options) == (other._pattern, other._options)


class QRegularExpressionMatchIterator:
    """Forward cursor over search results with non-consuming lookahead."""

    def __init__(self, expression=None, subject="", offset=0, matchType=0, matchOptions=0):
        if isinstance(expression, QRegularExpressionMatchIterator):
            self.__dict__.update(expression.__dict__)
            return
        self._expression = QRegularExpression() if expression is None else QRegularExpression(expression)
        self._type = QRegularExpression.MatchType(matchType)
        self._options = QRegularExpression.MatchOption(matchOptions)
        self._subject = subject
        self._offset = offset + len(subject) if offset < 0 else offset
        self._valid = expression is not None and self._expression.isValid() and 0 <= self._offset <= len(subject)
        self._empty = False
        self._current = None
        self._finished = not self._valid or self._type == QRegularExpression.NoMatch

    def _advance(self):
        regex = self._expression
        compiled = regex._compiled
        subject, start = self._subject, self._offset
        anchored = bool(self._options & regex.AnchoredMatchOption)
        partial = False
        match = None
        if self._empty:
            candidates = compiled.finditer(subject, start)
            next(candidates, None)
            match = next(candidates, None)
            if anchored and match is not None and match.start() > start + 1:
                match = None
        elif anchored:
            match = compiled.match(subject, start)
        else:
            match = compiled.search(subject, start)
        if match is None and not self._empty and self._type != regex.NormalMatch:
            from kiteui.gui.validator import _prefix_pattern

            prefix = _prefix_pattern(compiled)
            if prefix is not None:
                offsets = (start,) if anchored else range(start, len(subject))
                for offset in offsets:
                    match = prefix.fullmatch(subject, offset)
                    if match is not None and match.end() > offset:
                        partial = True
                        break
                    match = None
        if match is None or partial:
            self._finished = True
        if match is not None:
            self._empty = match.start() == match.end()
            self._offset = match.end()
        return QRegularExpressionMatch(match, regex, self._type, self._options, self._valid, partial)

    def isValid(self):
        """Return whether the search was initialized with valid parameters."""
        return self._valid

    def hasNext(self):
        """Return whether another result is available."""
        match = self.peekNext()
        return match.hasMatch() or match.hasPartialMatch()

    def peekNext(self):
        """Return a copy of the next result without consuming it."""
        if self._current is None:
            self._current = (QRegularExpressionMatch(None, self._expression, self._type,
                                                     self._options, self._valid)
                             if self._finished else self._advance())
        return QRegularExpressionMatch(self._current)

    def next(self):
        """Consume and return the next result."""
        result = self.peekNext()
        self._current = None
        return result

    def regularExpression(self):
        """Return a copy of the expression that started the search."""
        return QRegularExpression(self._expression)

    def matchType(self):
        """Return the requested match type."""
        return self._type

    def matchOptions(self):
        """Return the search options."""
        return self._options

    def __iter__(self):
        return self

    def __next__(self):
        if self.hasNext():
            return self.next()
        raise StopIteration
