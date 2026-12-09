"""Read and write the document's supported HTML and Markdown subsets."""

from dataclasses import replace
from html import escape, unescape
from html.parser import HTMLParser
import re

from ._textdoc_blocks import (
    BLOCK_ANCHOR, INLINE_CODE, LIST_KIND, LIST_NUMBER, PREFORMATTED, Paragraph, Run, coalesce, full_runs,
)
from .color import QColor
from .font import QFont, _css_weight
from .textformat import QTextBlockFormat, QTextCharFormat, QTextFormat

_HEADINGS = {f"h{level}": level for level in range(1, 7)}
_BLOCKS = {"p", "div", "li", "pre", *_HEADINGS}
_HIDDEN = {"head", "script", "style"}
_SPACE = re.compile(r"[ \t\r\n\f]+")
_SIZE = re.compile(r"(\d+(?:\.\d+)?|\.\d+)(pt|px)?", re.I)
_WEIGHT = ((100, QFont.Thin), (200, QFont.ExtraLight), (300, QFont.Light), (400, QFont.Normal),
           (500, QFont.Medium), (600, QFont.DemiBold), (700, QFont.Bold),
           (800, QFont.ExtraBold), (900, QFont.Black))
_HEADING_SIZES = (24, 18, 14, 12, 10, 8)


def css_declarations(css):
    """Yield normalized property names and values from inline CSS."""
    for declaration in css.split(";"):
        name, separator, value = declaration.partition(":")
        if separator:
            yield name.strip().lower(), value.strip()


def _apply_css(fmt, css):
    for name, value in css_declarations(css):
        lower = value.lower()
        match name:
            case "color" | "background-color":
                color = QColor(value)
                if color.isValid():
                    (fmt.setForeground if name == "color" else fmt.setBackground)(color)
            case "font-family":
                fmt.setFontFamily(value.split(",")[0].strip(" '\""))
            case "font-size":
                size = _SIZE.fullmatch(value)
                if size and 0 < float(size[1]) <= 4096:
                    fmt.setFontPointSize(float(size[1]) * (.75 if size[2] == "px" else 1))
            case "font-weight":
                if lower in ("normal", "bold"):
                    fmt.setFontWeight(QFont.Bold if lower == "bold" else QFont.Normal)
                elif lower.isascii() and lower.isdecimal() and len(lower) <= 4:
                    fmt.setFontWeight(min(_WEIGHT, key=lambda pair: abs(pair[0] - int(lower)))[1])
            case "font-style":
                fmt.setFontItalic(lower in ("italic", "oblique"))
            case "text-decoration":
                fmt.setFontUnderline("underline" in lower.split())
                fmt.setFontStrikeOut("line-through" in lower.split())


class _HtmlParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = [("", QTextCharFormat(), False)]
        self.blocks = []
        self.parts = []
        self.runs = []
        self.length = 0
        self.block = None
        self.tag = None
        self.pending = None
        self.anchor = None
        self.hidden = []
        self.lists = []

    def finish_block(self):
        if self.anchor:
            if self.block is None:
                self.block = QTextBlockFormat()
            self.block.setProperty(BLOCK_ANCHOR, self.anchor)
            self.anchor = None
        if self.block is not None or self.length:
            self.blocks.append(Paragraph("".join(self.parts), coalesce(self.runs), self.block))
        self.parts.clear()
        self.runs.clear()
        self.length = 0
        self.block = self.tag = self.pending = None

    def append(self, text, fmt):
        if text:
            if self.anchor and not fmt.anchorNames():
                fmt = QTextCharFormat(fmt)
                fmt.setAnchor(True)
                fmt.setAnchorNames((self.anchor,))
            self.anchor = None
            self.parts.append(text)
            end = self.length + len(text)
            if fmt.propertyCount():
                self.runs.append(Run(self.length, end, fmt))
            self.length = end

    def flush_space(self):
        if self.pending is not None:
            self.append(" ", self.pending)
            self.pending = None

    def handle_starttag(self, tag, attrs):
        if self.hidden or tag in _HIDDEN:
            if tag in _HIDDEN:
                self.hidden.append(tag)
            return
        attrs = dict(attrs)
        css = attrs.get("style") or ""
        _, parent, preserve = self.stack[-1]
        fmt = QTextCharFormat(parent)
        preserve = preserve or tag == "pre" or bool(re.search(r"white-space\s*:\s*pre", css, re.I))
        if tag == "br":
            self.pending = None
            self.append("\u2028", parent)
            return
        if tag in ("ol", "ul"):
            self.finish_block()
            start = attrs.get("start") or "1"
            self.lists.append([tag, int(start) if re.fullmatch(r"-?\d{1,9}", start) else 1])
            return
        if tag in _BLOCKS:
            self.finish_block()
            self.block = QTextBlockFormat()
            self.tag = tag
            if attrs.get("id"):
                self.block.setProperty(BLOCK_ANCHOR, attrs["id"])
            if tag in _HEADINGS:
                level = _HEADINGS[tag]
                self.block.setHeadingLevel(level)
                fmt.setFontWeight(QFont.Bold)
                fmt.setFontPointSize(_HEADING_SIZES[level - 1])
            if tag == "pre":
                self.block.setProperty(PREFORMATTED, True)
                fmt.setFontFamily("monospace")
            if tag == "li":
                kind, number = self.lists[-1] if self.lists else ("ul", 1)
                self.block.setProperty(LIST_KIND, kind)
                if kind == "ol":
                    self.block.setProperty(LIST_NUMBER, number)
                    self.lists[-1][1] += 1
            for name, setter in (("text-align", self.block.setAlignment), ("margin-top", self.block.setTopMargin),
                                 ("margin-bottom", self.block.setBottomMargin), ("-kite-indent", self.block.setIndent)):
                match = re.search(rf"(?:^|;)\s*{name}\s*:\s*([^;]+)", css, re.I)
                if match:
                    from kiteui.core import Qt
                    value = match[1].strip()
                    if name == "text-align":
                        alignment = {"left": Qt.AlignLeft, "right": Qt.AlignRight, "center": Qt.AlignHCenter,
                                     "justify": Qt.AlignJustify}.get(value)
                        if alignment is not None:
                            setter(alignment)
                    else:
                        size = _SIZE.fullmatch(value)
                        if size:
                            setter(float(size[1]))
        if tag in ("b", "strong"):
            fmt.setFontWeight(QFont.Bold)
        elif tag in ("i", "em"):
            fmt.setFontItalic(True)
        elif tag == "u":
            fmt.setFontUnderline(True)
        elif tag in ("s", "strike", "del"):
            fmt.setFontStrikeOut(True)
        elif tag == "code":
            fmt.setFontFamily("monospace")
            fmt.setProperty(INLINE_CODE, True)
        elif tag == "a":
            href = attrs.get("href")
            name = attrs.get("name") or attrs.get("id")
            if href is not None or name:
                fmt.setAnchor(True)
                if href is not None:
                    fmt.setAnchorHref(href)
                if name:
                    fmt.setAnchorNames((name,))
                    self.anchor = name
        elif tag == "font":
            color = QColor(attrs.get("color") or "")
            if color.isValid():
                fmt.setForeground(color)
        _apply_css(fmt, css)
        if tag == "img":
            self.flush_space()
            fmt.setProperty(QTextFormat.ImageName, attrs.get("src") or "")
            for key, prop in (("width", QTextFormat.ImageWidth), ("height", QTextFormat.ImageHeight)):
                if (size := _SIZE.fullmatch(attrs.get(key) or "")):
                    fmt.setProperty(prop, min(4096., float(size[1])))
            self.append("\ufffc", fmt)
        elif tag not in ("meta", "link", "hr", "input", "wbr"):
            self.stack.append((tag, fmt, preserve))

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
            return
        if tag in ("ol", "ul"):
            self.finish_block()
            if self.lists:
                self.lists.pop()
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i][0] == tag:
                if tag == self.tag:
                    self.finish_block()
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.hidden:
            return
        _, fmt, preserve = self.stack[-1]
        if preserve:
            self.flush_space()
            self.append(data.replace("\n", "\u2028"), fmt)
            return
        start = 0
        for match in _SPACE.finditer(data):
            if start < match.start():
                self.flush_space()
                self.append(data[start:match.start()], fmt)
            if self.length and (not self.parts or not self.parts[-1].endswith("\u2028")) and self.pending is None:
                self.pending = fmt
            start = match.end()
        if start < len(data):
            self.flush_space()
            self.append(data[start:], fmt)


def parse_html(value):
    parser = _HtmlParser()
    parser.feed(value)
    parser.close()
    parser.finish_block()
    return tuple(parser.blocks) or (Paragraph(),)


def _inline_html(text, fmt):
    if fmt.hasProperty(QTextFormat.ImageName):
        src = escape(fmt.property(QTextFormat.ImageName), quote=True)
        geometry = "".join(f' {key}="{fmt.property(prop):g}"' for key, prop in (
            ("width", QTextFormat.ImageWidth), ("height", QTextFormat.ImageHeight)) if fmt.hasProperty(prop))
        return f'<img src="{src}"{geometry}>'
    html = escape(text).replace("\u2028", "<br>")
    styles = []
    tags = []
    if fmt.hasProperty(fmt.FontFamily):
        styles.append(f"font-family:{fmt.fontFamily()}")
    if fmt.hasProperty(fmt.FontPointSize):
        styles.append(f"font-size:{fmt.fontPointSize():g}pt")
    elif fmt.hasProperty(fmt.FontPixelSize):
        styles.append(f"font-size:{fmt.property(fmt.FontPixelSize) * .75:g}pt")
    if fmt.hasProperty(fmt.FontWeight):
        if fmt.fontWeight() == QFont.Bold:
            tags.append("b")
        else:
            styles.append(f"font-weight:{_css_weight(fmt.fontWeight())}")
    if fmt.hasProperty(fmt.FontItalic):
        if fmt.fontItalic():
            tags.append("i")
        else:
            styles.append("font-style:normal")
    if fmt.hasProperty(fmt.FontUnderline) or fmt.hasProperty(fmt.FontStrikeOut):
        if fmt.hasProperty(fmt.FontUnderline) and fmt.hasProperty(fmt.FontStrikeOut):
            decorations = " ".join(name for name, enabled in (
                ("underline", fmt.fontUnderline()), ("line-through", fmt.fontStrikeOut())) if enabled)
            styles.append("text-decoration:" + (decorations or "none"))
        elif fmt.fontUnderline():
            tags.append("u")
        elif fmt.fontStrikeOut():
            tags.append("s")
        else:
            styles.append("text-decoration:none")
    for name, prop, brush in (("color", fmt.ForegroundBrush, fmt.foreground),
                              ("background-color", fmt.BackgroundBrush, fmt.background)):
        if fmt.hasProperty(prop):
            color = brush().color()
            styles.append(f"{name}:{color.name(QColor.HexArgb if color.alpha() != 255 else QColor.HexRgb)}")
    for tag in tags:
        html = f"<{tag}>{html}</{tag}>"
    if styles:
        html = f'<span style="{escape(";".join(styles), quote=True)}">{html}</span>'
    if fmt.property(INLINE_CODE):
        html = f"<code>{html}</code>"
    if fmt.isAnchor():
        href = f' href="{escape(fmt.anchorHref(), quote=True)}"' if fmt.hasProperty(fmt.AnchorHref) else ""
        names = fmt.anchorNames()
        name = f' name="{escape(names[0], quote=True)}"' if names else ""
        html = f'<a{href}{name}>{html}</a>'
    return html


def _block_css(fmt):
    from kiteui.core import Qt
    align = {Qt.AlignLeft: "left", Qt.AlignRight: "right", Qt.AlignHCenter: "center", Qt.AlignJustify: "justify"}
    rules = []
    if fmt.hasProperty(fmt.BlockAlignment):
        rules.append("text-align:" + align.get(fmt.alignment() & Qt.AlignHorizontal_Mask, "left"))
    for key, prop, getter in (("margin-top", fmt.BlockTopMargin, fmt.topMargin),
                              ("margin-bottom", fmt.BlockBottomMargin, fmt.bottomMargin),
                              ("-kite-indent", fmt.BlockIndent, fmt.indent)):
        if fmt.hasProperty(prop):
            rules.append(f"{key}:{getter():g}")
    style = f' style="{";".join(rules)}"' if rules else ""
    name = fmt.property(BLOCK_ANCHOR)
    return style + (f' id="{escape(name, quote=True)}"' if name else "")


def to_html(blocks):
    result = ["<!DOCTYPE html><html><head><meta charset=\"utf-8\"></head><body>"]
    active = None
    expected = 1
    for block in blocks:
        fmt = block.block_format()
        kind = fmt.property(LIST_KIND)
        number = fmt.property(LIST_NUMBER)
        if active != kind or (kind == "ol" and number != expected):
            if active:
                result.append(f"</{active}>")
            if kind == "ol":
                result.append(f'<ol start="{number or 1}">')
            elif kind:
                result.append(f"<{kind}>")
            active = kind
        expected = (number or 0) + 1
        heading = fmt.headingLevel()
        tag = "li" if kind else f"h{heading}" if 1 <= heading <= 6 else "pre" if fmt.property(PREFORMATTED) else "p"
        content = "".join(_inline_html(block.text[run.start:run.end], run.format) for run in full_runs(block))
        result.append(f'<{tag}{_block_css(fmt)}><span style="white-space:pre-wrap">{content}</span></{tag}>')
    if active:
        result.append(f"</{active}>")
    return "".join((*result, "</body></html>"))


_MD_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:\s+|$)(.*)$")
_MD_LIST = re.compile(r"^ {0,3}(?:([-+*])|(\d{1,9})[.)])\s+(.*)$")
_MD_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_MD_LINK = re.compile(r"!?\[((?:\\.|[^\]\\])*)\]\((?:<([^>\n]*)>|([^\s()]+(?:\([^()]*\)[^\s()]*)*|))\)")
_MD_ENTITY = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")
_MD_INLINE_HTML = re.compile(
    r"""</?(?:b|strong|i|em|u|s|span|font|a|code|img|br)(?:\s+(?:[^<>"']|"[^"]*"|'[^']*')*)?/?>""",
    re.I,
)
_MD_ESCAPE = re.compile(r"([\\`*_\[\]<>])")
_MD_PUNCT = r"""!"#$%&'()*+,-./:;<=>?@[\]^_`{|}~"""


def _delimiter_end(text, start, delimiter):
    index = start
    while (index := text.find(delimiter, index)) >= 0:
        end = index + len(delimiter)
        escapes = len(text[:index]) - len(text[:index].rstrip("\\"))
        if delimiter[0] == "`":
            if text[index - 1] != "`" and (end == len(text) or text[end] != "`"):
                return index
        elif not escapes % 2 and index > start and not text[index - 1].isspace():
            # On a closing triple, outer strong consumes the final two marks.
            while end < len(text) and text[end] == delimiter[0]:
                index += 1
                end += 1
            return index
        index += len(delimiter)
    return -1


def _inline_markdown(text, depth=0):
    if depth >= 24:
        return escape(text)
    result = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text) and text[index + 1] in _MD_PUNCT:
            result.append(escape(text[index + 1]))
            index += 2
            continue
        if char == "<" and (tag := _MD_INLINE_HTML.match(text, index)):
            result.append(tag[0])
            index = tag.end()
            continue
        if char == "&" and (entity := _MD_ENTITY.match(text, index)):
            result.append(escape(unescape(entity[0])))
            index = entity.end()
            continue
        if char in "[!" and (link := _MD_LINK.match(text, index)):
            label, angle, target = link.groups()
            href = escape(angle if angle is not None else target, quote=True)
            if char == "!":
                result.append(f'<img src="{href}" alt="{escape(label, quote=True)}">')
            else:
                result.append(f'<a href="{href}">{_inline_markdown(label, depth + 1)}</a>')
            index = link.end()
            continue
        if char in "`*_":
            run_end = index + 1
            while run_end < len(text) and text[run_end] == char:
                run_end += 1
            length = run_end - index
            if char == "`":
                sizes = (length,)
            else:
                sizes = range(min(3, length), 0, -1)
            for size in sizes:
                start = index + size
                if start >= len(text) or (char != "`" and (
                        text[start].isspace() or char == "_" and index and text[index - 1].isalnum())):
                    continue
                end = _delimiter_end(text, start, char * size)
                if end >= 0:
                    content = text[start:end]
                    if char == "`":
                        content = content.replace("\n", " ")
                        if content.startswith(" ") and content.endswith(" ") and content.strip(" "):
                            content = content[1:-1]
                        result.append(f'<code style="white-space:pre-wrap">{escape(content)}</code>')
                    else:
                        tags = ("em",) if size == 1 else ("strong",) if size == 2 else ("strong", "em")
                        result.append("".join(f"<{tag}>" for tag in tags) + _inline_markdown(content, depth + 1)
                                      + "".join(f"</{tag}>" for tag in reversed(tags)))
                    index = end + size
                    break
            else:
                result.append(char * length)
                index += length
            continue
        result.append(escape(char))
        index += 1
    return "".join(result)


def parse_markdown(value):
    lines = value.splitlines()
    result = []
    paragraph = []
    listing = None
    fence = None

    def flush():
        if paragraph:
            parts = []
            for index, line in enumerate(paragraph):
                hard = index + 1 < len(paragraph) and (line.endswith("  ") or line.endswith("\\"))
                parts.append(_inline_markdown(line[:-1].rstrip() if hard else line.strip()))
                if index + 1 < len(paragraph):
                    parts.append("<br>" if hard else " ")
            result.append("<p>" + "".join(parts) + "</p>")
            paragraph.clear()

    for line in lines:
        if fence:
            if re.fullmatch(rf" {{0,3}}{fence[0]}{{{len(fence)},}}\s*", line):
                result.append("<pre>" + escape("\n".join(paragraph)) + "</pre>")
                paragraph.clear()
                fence = None
            else:
                paragraph.append(line)
            continue
        item = _MD_LIST.match(line)
        kind = ("ol" if item[2] else "ul") if item else None
        if listing != kind:
            if listing:
                result.append(f"</{listing}>")
            if kind:
                flush()
                result.append(f'<ol start="{item[2]}">' if kind == "ol" else "<ul>")
            listing = kind
        if item:
            result.append(f"<li>{_inline_markdown(item[3])}</li>")
        elif (opening := _MD_FENCE.match(line)):
            flush()
            fence = opening[1]
        elif (heading := _MD_HEADING.match(line)):
            flush()
            level = len(heading[1])
            content = re.sub(r"\s+#+\s*$", "", heading[2])
            result.append(f"<h{level}>{_inline_markdown(content)}</h{level}>")
        elif paragraph and re.fullmatch(r" {0,3}(=+|-+)\s*", line):
            level = 1 if "=" in line else 2
            result.append(f"<h{level}>{_inline_markdown(' '.join(paragraph))}</h{level}>")
            paragraph.clear()
        elif line.strip():
            paragraph.append(line)
        else:
            flush()
    if fence:
        result.append("<pre>" + escape("\n".join(paragraph)) + "</pre>")
    else:
        flush()
    if listing:
        result.append(f"</{listing}>")
    return parse_html("".join(result))


def _needs_inline_html(fmt, heading):
    native = {fmt.FontItalic, fmt.FontWeight, fmt.IsAnchor, fmt.AnchorHref, INLINE_CODE}
    if heading and fmt.fontPointSize() == _HEADING_SIZES[heading - 1]:
        native.add(fmt.FontPointSize)
    if fmt.fontFamily() == "monospace" and fmt.property(INLINE_CODE):
        native.add(fmt.FontFamily)
    return (not fmt.properties().keys() <= native
            or fmt.hasProperty(fmt.FontWeight) and fmt.fontWeight() != QFont.Bold
            or fmt.hasProperty(fmt.FontItalic) and not fmt.fontItalic())


def to_markdown(blocks):
    result = []
    last_kind = None
    for block in blocks:
        fmt = block.block_format()
        kind = fmt.property(LIST_KIND)
        if result and not (kind and kind == last_kind):
            result.append("")
        last_kind = kind
        if fmt.property(PREFORMATTED):
            longest = max((len(mark) for mark in re.findall(r"`+", block.text)), default=0)
            fence = "`" * max(3, longest + 1)
            result.extend((fence, block.text.replace("\u2028", "\n"), fence))
            continue
        pieces = []
        for run in full_runs(block):
            form = run.format
            text = block.text[run.start:run.end]
            if form.hasProperty(form.ImageName):
                if form.hasProperty(form.ImageWidth) or form.hasProperty(form.ImageHeight):
                    pieces.append(_inline_html(text, form))
                else:
                    pieces.append(f"![](<{form.property(form.ImageName)}>)")
                continue
            if _needs_inline_html(form, max(0, min(6, fmt.headingLevel()))):
                pieces.append(_inline_html(text, form))
                continue
            if form.property(INLINE_CODE):
                longest = max((len(mark) for mark in re.findall(r"`+", text)), default=0)
                delimiter = "`" * (longest + 1)
                padding = " " if text.startswith((" ", "`")) or text.endswith((" ", "`")) else ""
                value = f"{delimiter}{padding}{text}{padding}{delimiter}"
            else:
                value = _MD_ESCAPE.sub(r"\\\1", text).replace("&", "&amp;").replace("\u2028", "  \n")
            if form.isAnchor():
                value = f"[{value}](<{form.anchorHref()}>)"
            if (not fmt.headingLevel() and form.fontWeight() >= QFont.Bold) or form.fontItalic():
                left = len(value) - len(value.lstrip())
                right = len(value.rstrip())
                if left < right:
                    mark = "*" * (2 * (not fmt.headingLevel() and form.fontWeight() >= QFont.Bold) + form.fontItalic())
                    value = value[:left] + mark + value[left:right] + mark + value[right:]
            pieces.append(value)
        prefix = ("#" * fmt.headingLevel() + " ") if fmt.headingLevel() else (
            f"{fmt.property(LIST_NUMBER) or 1}. " if kind == "ol" else "- " if kind else "")
        content = "".join(pieces)
        if not prefix and (_MD_HEADING.match(content) or _MD_LIST.match(content)):
            content = re.sub(r"^([ \t]*\d*)(.)", r"\1\\\2", content, count=1)
        result.append(prefix + content)
    return "\n".join(result)
