"""Public text layout and line handles backed by the Kestrel text engine."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field, replace
from enum import IntEnum
from math import inf, isfinite, nextafter

from kestrelui.core import QPointF, QRectF, Qt
from .font import QFont
from .text import Selection, TextLayout, TextSpan
from .textoption import QTextOption
from .textformat import QTextCharFormat


@dataclass
class _FormatRange:
    """A paragraph-relative range and its character properties."""

    start: int = 0
    length: int = 0
    format: QTextCharFormat = field(default_factory=QTextCharFormat)


def _formatted_ranges(ranges, length):
    ranges = tuple((max(0, fmt.start), min(length, fmt.start + fmt.length), fmt.format) for fmt in ranges)
    boundaries = sorted({point for start, end, _ in ranges if start < end for point in (start, end)})
    for start, end in zip(boundaries, boundaries[1:]):
        fmt = QTextCharFormat()
        for left, right, overlay in ranges:
            if left <= start < right:
                fmt.merge(overlay)
        if fmt.propertyCount():
            yield _FormatRange(start, end - start, fmt)


def _selection(ranges):
    return tuple(Selection(item.start, item.start + item.length,
                           item.format.background().color().rgba() if item.format.hasProperty(item.format.BackgroundBrush) else 0,
                           item.format.foreground().color().rgba() if item.format.hasProperty(item.format.ForegroundBrush) else None)
                 for item in ranges if item.length > 0)


def _draw_marks(engine, painter, x, y, flags, ink, only_line=None):
    active = flags & (QTextOption.ShowTabsAndSpaces | QTextOption.ShowLineAndParagraphSeparators |
                      QTextOption.ShowDocumentTerminator)
    if not active:
        return
    lines = engine._data.lines if only_line is None else (engine._data.lines[only_line],)
    for line in lines:
        info = line.info
        characters = []
        if flags & QTextOption.ShowTabsAndSpaces:
            for cell in line.cells:
                char = engine.text[cell.start]
                if char in (" ", "\t", "\xa0"):
                    characters.append(("→" if char == "\t" else "·", cell.left, cell.right))
        if ((info.hard_break and flags & QTextOption.ShowLineAndParagraphSeparators)
                or (info.end == len(engine.text) and flags & QTextOption.ShowDocumentTerminator)):
            edge = line.caret_starts[info.end]
            char = "↵" if info.end < len(engine.text) and engine.text[info.end] == "\u2028" else "¶"
            characters.append((char, edge, edge))
        for char, left, right in characters:
            marker = TextLayout(char, engine._spec)
            marker.draw(painter._canvas, x + (left + right - marker.width) / 2,
                        y + info.baseline - marker.lines[0].ascent, ink)


class QTextLayout:
    """Shape and wrap one text buffer, with explicit control of each line."""

    class CursorMode(IntEnum):
        """Unit used when advancing to another cursor position."""

        SkipCharacters, SkipWords = range(2)

    SkipCharacters, SkipWords = CursorMode
    FormatRange = _FormatRange

    def __init__(self, text="", font=None, paintDevice=None):
        block = text if hasattr(text, "_record") else None
        self._text = "" if block is not None else str(text)
        self._font = QFont(font) if font is not None else QFont()
        self._option = QTextOption()
        self._formats = ()
        self._preedit_at, self._preedit_text = -1, ""
        self._position = QPointF()
        self._cache_enabled = False
        self._cursor_style = 0
        self._engine = None
        self._lines = []
        self._settings = []
        self._building = False
        if block is not None and block.isValid():
            geometry = block.document().documentLayout()._block_geometry(block._record)
            self._text = block.text()
            self._font = block.document().defaultFont()
            self._formats = tuple(_FormatRange(run.start, run.end - run.start, QTextCharFormat(run.format))
                                  for run in (*block._record.data.runs, *block._record.highlight))
            self._option = block.document().defaultTextOption()
            self._engine = geometry.engine
            self._lines = [QTextLine(self, i) for i in range(len(geometry.lines))]
            for line in self._lines:
                line.setPosition(QPointF(geometry.left, geometry.top + line._info.y))

    def _get_engine(self):
        if self._engine is None:
            options = self._option._engine_options(None, None)
            preedit = (self._preedit_at, self._preedit_text, 0) if self._preedit_text else None
            options = replace(options, preedit=preedit, line_constraints=tuple(self._settings))
            spans = []
            for item in _formatted_ranges(self._formats, len(self._text)):
                fmt = item.format
                color = (fmt.foreground().color().rgba()
                         if fmt.hasProperty(fmt.ForegroundBrush) and not self._option.flags() & self._option.SuppressColors else None)
                spans.append(TextSpan(item.start, item.start + item.length, fmt._font(self._font)._spec(), color))
            self._engine = TextLayout(self._text, self._font._spec(), options, spans=spans)
            self._engine.layout()
        return self._engine

    def _set_line(self, index, width, columns):
        setting = (width, columns)
        prior = self._settings[-1] if self._settings else (None, None)
        self._settings.extend([prior] * max(0, index - len(self._settings)))
        previous = self._settings[index - 1] if index else (None, None)
        if index == len(self._settings):
            self._settings.append(setting)
            if setting != previous:
                self._engine = None
        elif self._settings[index] != setting:
            self._settings[index] = setting
            self._engine = None
        self._get_engine()

    def clearLayout(self):
        """Discard created lines so the buffer can be laid out again."""
        self._lines.clear()
        self._settings.clear()
        self._engine = None
        self._building = False

    def text(self):
        """Return the committed text."""
        return self._text

    def setText(self, text):
        """Replace the committed text and invalidate its lines."""
        self._text = str(text)
        if self._preedit_at > len(self._text):
            self._preedit_at, self._preedit_text = -1, ""
        self.clearLayout()

    def font(self):
        """Return a copy of the base font."""
        return QFont(self._font)

    def setFont(self, font):
        """Set the base font and invalidate any created lines."""
        self._font = QFont(font)
        self.clearLayout()

    def textOption(self):
        """Return a copy of the wrapping and display options."""
        return QTextOption(self._option)

    def setTextOption(self, option):
        """Set wrapping and display options."""
        self._option = QTextOption(option)
        self.clearLayout()

    def formats(self):
        """Return independent copies of the formatting ranges."""
        return [_FormatRange(fmt.start, fmt.length, QTextCharFormat(fmt.format)) for fmt in self._formats]

    def setFormats(self, formats):
        """Set formatting ranges, with later ranges taking precedence in overlaps."""
        self._formats = tuple(_FormatRange(fmt.start, fmt.length, QTextCharFormat(fmt.format)) for fmt in formats)
        self.clearLayout()

    additionalFormats = formats
    setAdditionalFormats = setFormats

    def clearFormats(self):
        """Remove all formatting ranges."""
        self.setFormats(())

    clearAdditionalFormats = clearFormats

    def beginLayout(self):
        """Start constructing a new sequence of visual lines."""
        self.clearLayout()
        self._building = True

    def createLine(self):
        """Create a line at the next offset, or return an invalid line at the end."""
        index = len(self._lines)
        if not self._building or index >= len(self._get_engine()._data.lines):
            return QTextLine()
        line = QTextLine(self, index)
        self._lines.append(line)
        return line

    def endLayout(self):
        """Finish creating lines."""
        self._building = False

    def lineCount(self):
        """Return the number of created lines."""
        return len(self._lines)

    def lineAt(self, index):
        """Return a created line or an invalid handle."""
        return self._lines[index] if 0 <= index < self.lineCount() else QTextLine()

    def lineForTextPosition(self, position):
        """Return the created line containing the text offset."""
        engine = self._get_engine()
        return self.lineAt(engine.lineForIndex(position)) if 0 <= position <= len(engine.text) else QTextLine()

    def boundingRect(self):
        """Return the union of the created line boxes."""
        rect = QRectF()
        for line in self._lines:
            rect = rect.united(line.rect())
        return rect

    def maximumWidth(self):
        """Return the widest natural line before wrapping."""
        return self._get_engine().naturalWidth

    def minimumWidth(self):
        """Return the engine's intrinsic word-wrap width."""
        return self._get_engine().minIntrinsicWidth

    def position(self):
        """Return the layout origin."""
        return QPointF(self._position)

    def setPosition(self, position):
        """Set the origin used when drawing."""
        self._position = QPointF(position)

    def isValidCursorPosition(self, position):
        """Return whether the index is an extended grapheme boundary."""
        return position in self._get_engine()._boundaries()

    def nextCursorPosition(self, oldPos, mode=CursorMode.SkipCharacters):
        """Advance logically by one grapheme or word boundary."""
        engine = self._get_engine()
        return engine.nextWordBoundary(oldPos) if mode == self.SkipWords else engine.nextCursorPosition(oldPos)

    def previousCursorPosition(self, oldPos, mode=CursorMode.SkipCharacters):
        """Move back logically by one grapheme or word boundary."""
        engine = self._get_engine()
        return engine.previousWordBoundary(oldPos) if mode == self.SkipWords else engine.previousCursorPosition(oldPos)

    def leftCursorPosition(self, oldPos):
        """Move one visual position to the left."""
        return self._get_engine().leftCursorPosition(oldPos)

    def rightCursorPosition(self, oldPos):
        """Move one visual position to the right."""
        return self._get_engine().rightCursorPosition(oldPos)

    def cursorMoveStyle(self):
        """Return the preferred logical or visual movement style."""
        return self._cursor_style

    def setCursorMoveStyle(self, style):
        """Set the preferred movement style."""
        from kestrelui.core import Qt

        self._cursor_style = Qt.CursorMoveStyle(style)

    def preeditAreaPosition(self):
        """Return the preedit insertion offset."""
        return self._preedit_at

    def preeditAreaText(self):
        """Return the current preedit string."""
        return self._preedit_text

    def setPreeditArea(self, position, text):
        """Set transient text at a committed-buffer offset."""
        value = str(text)
        if value and not 0 <= position <= len(self._text):
            raise ValueError("preedit position is outside the text")
        self._preedit_at, self._preedit_text = position, value
        self.clearLayout()

    def cacheEnabled(self):
        """Return the caller's layout cache preference."""
        return self._cache_enabled

    def setCacheEnabled(self, enabled):
        """Set the layout cache preference."""
        self._cache_enabled = bool(enabled)

    def glyphRuns(self, from_=-1, length=-1):
        """Return positioned glyph runs intersecting a range of layout text."""
        return [run for line in self._lines for run in line.glyphRuns(from_, length)]

    def draw(self, painter, pos, selections=(), clip=None):
        """Draw the created lines with optional formatted selections and clip."""
        painter.save()
        try:
            if clip is not None and not clip.isEmpty():
                painter.setClipRect(clip, operation=Qt.IntersectClip)
            origin = QPointF(pos) + self._position
            for line in self._lines:
                line._draw(painter, origin, selections)
        finally:
            painter.restore()

    def drawCursor(self, painter, pos, cursorPosition, width=1):
        """Draw a caret in the painter's current pen color."""
        line = self.lineForTextPosition(cursorPosition)
        if line.isValid():
            point = QPointF(pos) + self._position
            x, _ = line.cursorToX(cursorPosition)
            painter.fillRect(QRectF(point.x() + x, point.y() + line.y(), width, line.height()), painter.pen().brush())


class QTextLine:
    """A visual line produced by a QTextLayout."""

    class Edge(IntEnum):
        """Choose the leading or trailing grapheme edge."""

        Leading, Trailing = range(2)

    class CursorPosition(IntEnum):
        """Choose nearest caret or the character under the coordinate."""

        CursorBetweenCharacters, CursorOnCharacter = range(2)

    Leading, Trailing = Edge
    CursorBetweenCharacters, CursorOnCharacter = CursorPosition

    def __init__(self, layout=None, index=-1):
        self._layout, self._index = layout, index
        self._position = None
        self._width = None
        self._leading_included = False

    @property
    def _line(self):
        return self._layout._get_engine()._data.lines[self._index]

    @property
    def _info(self):
        return self._line.info

    def isValid(self):
        """Return whether this handle refers to a created line."""
        return self._layout is not None and self._layout.lineAt(self._index) is self

    def setLineWidth(self, width):
        """Wrap the current line to a width in logical pixels."""
        if self.isValid() and isfinite(width):
            self._width = max(0., float(width))
            self._layout._set_line(self._index, self._width, None)

    def setNumColumns(self, columns, alignmentWidth=None):
        """Fit a number of grapheme columns with an optional alignment width."""
        if self.isValid():
            self._width = None if alignmentWidth is None else max(0., float(alignmentWidth))
            self._layout._set_line(self._index, self._width, int(columns))

    def setPosition(self, pos):
        """Set the line's layout-relative origin."""
        self._position = QPointF(pos)

    def position(self):
        """Return the line's layout-relative origin."""
        if not self.isValid():
            return QPointF()
        return QPointF(self._position) if self._position is not None else QPointF(0., self._info.y)

    def x(self):
        """Return the horizontal origin."""
        return self.position().x()

    def y(self):
        """Return the vertical origin."""
        return self.position().y()

    def width(self):
        """Return the assigned width or the natural advance."""
        return self.naturalTextWidth() if self._width is None else self._width

    def height(self):
        """Return the height of the line box."""
        return self.ascent() + self.descent() + (self.leading() if self._leading_included else 0.)

    def ascent(self):
        """Return the largest ascent in this line."""
        return self._info.ascent if self.isValid() else 0.

    def descent(self):
        """Return the largest descent in this line."""
        return self._info.descent if self.isValid() else 0.

    def leading(self):
        """Return the line spacing beyond ascent and descent."""
        return self._line.height - self.ascent() - self.descent() if self.isValid() else 0.

    def leadingIncluded(self):
        """Return whether leading is included in the line's height."""
        return self._leading_included

    def setLeadingIncluded(self, included):
        """Choose whether to include leading in the line's height."""
        self._leading_included = bool(included)

    def naturalTextWidth(self):
        """Return the advance occupied by text."""
        return self._info.width if self.isValid() else 0.

    horizontalAdvance = naturalTextWidth

    def naturalTextRect(self):
        """Return the aligned text rectangle in layout coordinates."""
        offset = self._info.x if self.isValid() else 0.
        return QRectF(self.x() + offset, self.y(), self.naturalTextWidth(), self.height())

    def rect(self):
        """Return the line box in layout coordinates."""
        return QRectF(self.x(), self.y(), self.width(), self.height())

    def textStart(self):
        """Return the first buffer offset of this line."""
        return self._info.start if self.isValid() else 0

    def textLength(self):
        """Return the number of characters assigned to this line, including a hard separator."""
        if not self.isValid():
            return 0
        engine = self._layout._get_engine()
        next_line = self._index + 1
        end = engine._data.lines[next_line].info.start if next_line < len(engine._data.lines) else self._info.end
        return end - self._info.start

    def lineNumber(self):
        """Return the zero-based visual line number."""
        return self._index

    def _visual_positions(self):
        origin = self.x()
        if not origin:
            return self._line.visual_x
        result = []
        previous = -inf
        for x in self._line.visual_x:
            previous = max(origin + x, nextafter(previous, inf))
            result.append(previous)
        return result

    def cursorToX(self, cursorPos, edge=Edge.Leading):
        """Return the requested caret edge and its snapped buffer offset."""
        if not self.isValid():
            return 0., cursorPos
        line = self._line
        index = max(0, bisect_right(line.logical_stops, cursorPos) - 1)
        stop = line.logical_stops[index]
        if edge == self.Trailing and stop in line.trailing:
            return self.x() + line.trailing[stop], stop
        return self._visual_positions()[line.visual_indices[stop]], stop

    def xToCursor(self, x, position=CursorPosition.CursorBetweenCharacters):
        """Return the nearest caret or character at a layout-relative x coordinate."""
        if not self.isValid():
            return 0
        line = self._line
        if position == self.CursorOnCharacter:
            local = x - self.x()
            for cell in line.cells:
                if cell.left <= local < cell.right:
                    return cell.start
        values = self._visual_positions()
        index = bisect_left(values, x)
        if index == len(values) or index and x - values[index - 1] < values[index] - x:
            index -= 1
        return line.visual_stops[index]

    def glyphRuns(self, from_=-1, length=-1):
        """Return this line's shaped glyphs, optionally restricted to a text range."""
        from .rawfont import QGlyphRun, QRawFont

        if not self.isValid():
            return []
        start = self.textStart() if from_ < 0 else from_
        end = self.textStart() + self.textLength() if length < 0 else start + length
        if start >= end:
            return []
        origin = self.position() + self._layout.position()
        baseline = origin.y() + self.ascent()
        runs = []
        for placed in self._line.runs:
            shape = placed.shape
            if shape is None or not shape.glyphs:
                continue
            clusters = sorted({*shape.clusters, shape.boundaries[-1]})
            stops = dict(zip(clusters, clusters[1:]))
            glyphs, positions, split = [], [], False
            for glyph, (x, y), cluster in zip(shape.glyphs, shape.positions, shape.clusters):
                first, last = placed.source_start + cluster, placed.source_start + stops[cluster]
                if first < end and last > start:
                    glyphs.append(glyph)
                    positions.append(QPointF(origin.x() + placed.x + x, baseline + y))
                    split |= first < start or last > end
            if glyphs:
                spec = self._layout._font._spec() if placed.style is None else placed.style.font
                run = QGlyphRun()
                run.setRawFont(QRawFont._from_face(shape.typeface, spec))
                run.setGlyphIndexes(glyphs)
                run.setPositions(positions)
                run.setRightToLeft(placed.rtl)
                run.setOverline(spec.overline)
                run.setUnderline(spec.underline)
                run.setStrikeOut(spec.strikeout)
                run.setFlag(run.SplitLigature, split)
                runs.append(run)
        return runs

    def _draw(self, painter, pos, selections):
        if not self.isValid():
            return
        layout, info = self._layout, self._info
        engine = layout._get_engine()
        x, y = pos.x() + self.x(), pos.y() + self.y() - info.y
        background = [] if layout._option.flags() & QTextOption.SuppressColors else [
            item for item in _formatted_ranges(layout._formats, len(engine.text))
            if item.format.hasProperty(item.format.BackgroundBrush)]
        ink = painter.pen().color().rgba()
        engine.draw(painter._canvas, x, y, ink, _selection((*background, *selections)), line_index=self._index)
        _draw_marks(engine, painter, x, y, layout._option.flags(), ink, self._index)

    def draw(self, painter, position, selection=None):
        """Draw this line at the supplied layout origin."""
        self._draw(painter, QPointF(position), () if selection is None else (selection,))
