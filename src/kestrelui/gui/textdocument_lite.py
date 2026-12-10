"""Inline HTML subset for labels, static text and painter text boxes."""

from dataclasses import dataclass, replace

from kestrelui._lazy import exports as _exports
from kestrelui.core import QPointF, Qt

from .color import QColor
from .font import QFont, _capitalize
from .text import FontSpec, LayoutOptions, TextLayout, TextSpan
from .tokens import tokenColor

@dataclass(frozen=True, slots=True)
class RichTextRun:
    """Font, optional ARGB color, and optional link for a code-point range."""

    start: int
    end: int
    font: FontSpec
    color: int | None = None
    href: str | None = None


def _case_offsets(text, mode):
    """Map source code-point boundaries through Unicode case expansion."""
    display = _capitalize(text, mode)
    if len(display) == len(text):
        return display, range(len(text) + 1)
    offsets = [0]
    for index, char in enumerate(text):
        if mode == QFont.Capitalize and index and (text[index - 1].isalnum() or text[index - 1] == "_"):
            result = char
        else:
            result = _capitalize(char, mode)
        offsets.append(offsets[-1] + len(result))
    return display, offsets


def _is_rich(text, text_format):
    return text_format == Qt.RichText or (text_format == Qt.AutoText and Qt.mightBeRichText(text))


def _parse_rich(text, spec, caps, link_color=None):
    from ._inline_html import _RichParser

    color = tokenColor("accent") if link_color is None else QColor(link_color)
    parser = _RichParser(spec, color.rgba())
    parser.feed(text)
    parser.close()
    display, offsets = _case_offsets("".join(parser.pieces), caps)
    runs = tuple(replace(run, start=offsets[run.start], end=offsets[run.end]) for run in parser.runs)
    return display, runs


def _styled_spans(runs, spec, suppress_colors=False):
    return tuple(
        TextSpan(run.start, run.end, run.font, None if suppress_colors else run.color)
        for run in runs if run.font != spec or (run.color is not None and not suppress_colors)
    )


class QTextDocumentLite:
    """Parsed label text with immutable style runs and point-to-link hit testing."""

    def __init__(self, text="", font=None, textFormat=Qt.AutoText, linkColor=None):
        font = QFont() if font is None else font
        self._spec = font._spec()
        if _is_rich(text, textFormat):
            self._text, self._runs = _parse_rich(text, self._spec, font.capitalization(), linkColor)
        else:
            self._text = _capitalize(text, font.capitalization())
            self._runs = (RichTextRun(0, len(self._text), self._spec),) if self._text else ()

    def toPlainText(self):
        """Return the displayed text and its explicit line breaks."""
        return self._text

    def runs(self):
        """Return the paragraph's immutable style and link ranges."""
        return self._runs

    def layout(self, options=LayoutOptions()):
        """Create a styled text-engine layout with the requested width and wrapping."""
        return TextLayout(self._text, self._spec, options, spans=_styled_spans(self._runs, self._spec))

    def anchorAt(self, point, layout=None):
        """Return the link at a layout-local point or an empty string."""
        layout = self.layout() if layout is None else layout
        point = QPointF(point)
        x, y = point.x(), point.y()
        for run in self._runs:
            if run.href and any(
                left <= x < left + width and top <= y < top + height
                for left, top, width, height in layout.selectionRects(run.start, run.end)
            ):
                return run.href
        return ""


__getattr__, __dir__ = _exports(
    globals(), {"html.parser": ("HTMLParser",), "._textdoc_markup": ("css_declarations",)},
    aliases={"re": ("re", None)}, wildcard=True,
)
