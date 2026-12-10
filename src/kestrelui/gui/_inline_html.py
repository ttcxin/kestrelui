"""HTML parsing for the inline text subset."""

from dataclasses import dataclass, replace
from html.parser import HTMLParser
import re

from .color import QColor
from .font import QFont, _css_weight
from .text import FontSpec
from .textdocument_lite import RichTextRun


_INLINE_TAGS = {"b", "strong", "i", "em", "u", "s", "span", "font", "a", "code"}
_SPACE = re.compile(r"[ \t\r\n\f]+")
_CSS_SIZE = re.compile(r"(\d+(?:\.\d+)?|\.\d+)px", re.I)


@dataclass(frozen=True, slots=True)
class _Style:
    font: FontSpec
    color: int | None = None
    href: str | None = None


def _apply_color(style, name):
    if name:
        color = QColor(name)
        if color.isValid():
            return replace(style, color=color.rgba())
    return style


def _apply_css(style, css):
    from ._textdoc_markup import css_declarations

    changes = {}
    for name, value in css_declarations(css):
        if name == "font-family":
            families = tuple(family.strip(" '\"") for family in value.split(",") if family.strip(" '\""))
            if families:
                changes["families"] = families
            continue
        value = value.lower()
        if name == "color":
            style = _apply_color(style, value)
        elif name == "font-weight":
            if value == "normal":
                changes["weight"] = 400
            elif value == "bold":
                changes["weight"] = 700
            elif value.isascii() and value.isdecimal() and len(value) <= 4:
                changes["weight"] = min(900, max(100, int(value)))
        elif name == "font-style":
            changes["italic"] = value in ("italic", "oblique")
        elif name == "text-decoration":
            changes["underline"] = "underline" in value.split()
            changes["strikeout"] = "line-through" in value.split()
        elif name == "font-size" and _CSS_SIZE.fullmatch(value):
            size = float(value[:-2])
            if 0 < size <= 4096:
                changes["pixel_size"] = size
    return replace(style, font=replace(style.font, **changes)) if changes else style


class _RichParser(HTMLParser):
    def __init__(self, spec, link_color):
        super().__init__(convert_charrefs=True)
        self.stack = [("", _Style(spec))]
        self.pieces = []
        self.runs = []
        self.length = 0
        self.link_color = link_color
        self.paragraph_end = False
        self.space = None
        self.at_line_start = True
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if tag in {"head", "script", "style"}:
            self.hidden.append(tag)
        if self.hidden:
            return
        if tag == "p":
            self.paragraph_end = not self.at_line_start
            self.space = None
        if tag == "br":
            self._break()
        if tag not in _INLINE_TAGS:
            return
        tag = {"strong": "b", "em": "i"}.get(tag, tag)
        attrs = dict(attrs)
        style = self.stack[-1][1]
        changes = {
            "b": {"weight": max(style.font.weight, _css_weight(QFont.Bold))},
            "i": {"italic": True},
            "u": {"underline": True},
            "s": {"strikeout": True},
            "code": {"families": ("monospace",)},
        }.get(tag)
        if changes is not None:
            style = replace(style, font=replace(style.font, **changes))
        if tag == "font":
            style = _apply_color(style, attrs.get("color"))
        if tag == "a" and attrs.get("href") is not None:
            style = _Style(replace(style.font, underline=True), self.link_color, attrs["href"])
        style = _apply_css(style, attrs.get("style") or "")
        self.stack.append((tag, style))

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
            return
        if tag == "p":
            self.paragraph_end = not self.at_line_start
            self.space = None
        tag = {"strong": "b", "em": "i"}.get(tag, tag)
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self.hidden:
            return
        style = self.stack[-1][1]
        start = 0
        for whitespace in _SPACE.finditer(data):
            self._content(data[start:whitespace.start()], style)
            if not self.at_line_start and self.space is None:
                self.space = style
            start = whitespace.end()
        self._content(data[start:], style)

    def _content(self, text, style):
        if not text:
            return
        if self.paragraph_end:
            self._break()
        if self.space is not None:
            self._append(" ", self.space)
            self.space = None
        self._append(text, style)
        self.at_line_start = False

    def _break(self):
        self.space = None
        self.paragraph_end = False
        self._append("\n", self.stack[0][1])
        self.at_line_start = True

    def _append(self, text, style):
        end = self.length + len(text)
        self.pieces.append(text)
        previous = self.runs[-1] if self.runs else None
        if previous and (previous.font, previous.color, previous.href) == (style.font, style.color, style.href):
            self.runs[-1] = replace(previous, end=end)
        else:
            self.runs.append(RichTextRun(self.length, end, style.font, style.color, style.href))
        self.length = end
