"""Read and write the document's supported HTML and Markdown subsets."""

from dataclasses import replace
from html import escape, unescape
from html.parser import HTMLParser
import re
from itertools import groupby

from kestrelui.core import Qt

from ._textdoc_blocks import (
    BLOCK_ANCHOR, INLINE_CODE, LIST_KIND, LIST_NUMBER, PREFORMATTED, Paragraph, Run, coalesce, full_runs,
)
from .color import QColor
from .font import QFont, _css_weight
from .textformat import (
    QTextBlockFormat, QTextCharFormat, QTextFormat, QTextFrameFormat, QTextImageFormat,
    QTextLength, QTextListFormat, QTextTableCellFormat, QTextTableFormat,
)
from .textobjects import _Cell, _Container, _group_path

_HEADINGS = {f"h{level}": level for level in range(1, 7)}
_BLOCKS = {"p", "div", "li", "pre", *_HEADINGS}
_HIDDEN = {"head", "script", "style"}
_SPACE = re.compile(r"[ \t\r\n\f]+")
_SIZE = re.compile(r"(\d+(?:\.\d+)?|\.\d+)(pt|px)?", re.I)
_WEIGHT = ((100, QFont.Thin), (200, QFont.ExtraLight), (300, QFont.Light), (400, QFont.Normal),
           (500, QFont.Medium), (600, QFont.DemiBold), (700, QFont.Bold),
           (800, QFont.ExtraBold), (900, QFont.Black))
_HEADING_SIZES = (24, 18, 14, 12, 10, 8)
_SIMPLE_SELECTOR = re.compile(r"([a-zA-Z][\w-]*)?(\.[\w-]+)?")


def document_css_rules(sheet):
    """Compile the tag and class selectors supported by HTML documents."""
    rules = []
    sheet = re.sub(r"/\*.*?\*/", "", sheet, flags=re.S)
    for selectors, css in re.findall(r"([^{}]+)\{([^{}]*)\}", sheet):
        for selector in selectors.split(","):
            match = _SIMPLE_SELECTOR.fullmatch(selector.strip())
            if match and any(match.groups()):
                tag, class_name = match.groups()
                specificity = (class_name is not None, tag is not None)
                rules.append((specificity, tag.lower() if tag else None, class_name[1:] if class_name else None, css))
    rules.sort(key=lambda rule: rule[0])
    return tuple((tag, class_name, css) for _, tag, class_name, css in rules)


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


_LIST_STYLES = {
    "disc": QTextListFormat.ListDisc, "circle": QTextListFormat.ListCircle, "square": QTextListFormat.ListSquare,
    "decimal": QTextListFormat.ListDecimal, "lower-alpha": QTextListFormat.ListLowerAlpha,
    "upper-alpha": QTextListFormat.ListUpperAlpha, "lower-roman": QTextListFormat.ListLowerRoman,
    "upper-roman": QTextListFormat.ListUpperRoman,
}
_STYLE_NAMES = {style: name for name, style in _LIST_STYLES.items()}
_BORDER_STYLES = {member.name.removeprefix("BorderStyle_").lower(): member for member in QTextFrameFormat.BorderStyle}
_ALIGNMENTS = {"left": Qt.AlignLeft, "right": Qt.AlignRight, "center": Qt.AlignHCenter, "justify": Qt.AlignJustify}


def _number(value, default=0.):
    match = _SIZE.fullmatch(str(value or "").strip())
    return min(100000., float(match[1])) if match else default


def _integer(value, default=1, limit=10000):
    return min(limit, int(value)) if re.fullmatch(r"[0-9]{1,9}", str(value)) else default


def _css_length(value):
    if value and value.endswith("%"):
        return QTextLength(QTextLength.PercentageLength, _number(value[:-1]))
    if value and _SIZE.fullmatch(value):
        return QTextLength(QTextLength.FixedLength, _number(value))
    return QTextLength()


def _frame_format(attrs, css, table=False):
    fmt = QTextTableFormat() if table else QTextFrameFormat()
    if table:
        fmt.setCellPadding(_number(attrs.get("cellpadding"), fmt.cellPadding()))
        fmt.setCellSpacing(_number(attrs.get("cellspacing"), fmt.cellSpacing()))
        fmt.setAlignment(_ALIGNMENTS.get(attrs.get("align"), Qt.AlignLeft))
        fmt.setBorder(_number(attrs.get("border"), 0.))
        fmt.setBorderCollapse(css.get("border-collapse") == "collapse")
    elif "border" in attrs:
        fmt.setBorder(_number(attrs["border"]))
    for attr in ("width", "height"):
        value = css.get(attr, attrs.get(attr))
        if value:
            getattr(fmt, "set" + attr.title())(_css_length(value))
    for key, setter in (("padding", fmt.setPadding), ("margin", fmt.setMargin), ("border-width", fmt.setBorder),
                        ("margin-top", fmt.setTopMargin), ("margin-bottom", fmt.setBottomMargin),
                        ("margin-left", fmt.setLeftMargin), ("margin-right", fmt.setRightMargin)):
        if key in css:
            setter(_number(css[key]))
    if "border" in css:
        for part in css["border"].split():
            if _SIZE.fullmatch(part):
                fmt.setBorder(_number(part))
            elif part in _BORDER_STYLES:
                fmt.setBorderStyle(_BORDER_STYLES[part])
            elif (color := QColor(part)).isValid():
                fmt.setBorderBrush(color)
    if "border-style" in css:
        fmt.setBorderStyle(_BORDER_STYLES.get(css["border-style"], fmt.BorderStyle_Solid))
    if (color := QColor(css.get("border-color") or "")).isValid():
        fmt.setBorderBrush(color)
    if (color := QColor(css.get("background-color") or attrs.get("bgcolor") or "")).isValid():
        fmt.setBackground(color)
    fmt.setPosition({"left": fmt.FloatLeft, "right": fmt.FloatRight}.get(css.get("float"), fmt.InFlow))
    if css.get("page-break-before") == "always":
        fmt.setPageBreakPolicy(fmt.pageBreakPolicy() | fmt.PageBreak_AlwaysBefore)
    if css.get("page-break-after") == "always":
        fmt.setPageBreakPolicy(fmt.pageBreakPolicy() | fmt.PageBreak_AlwaysAfter)
    return fmt


class _HtmlTable:
    def __init__(self, node, parent, first):
        self.node = node
        self.parent = parent
        self.first = first
        self.row = -1
        self.column = 0
        self.rows = 0
        self.columns = 0
        self.headers = 0
        self.in_header = False
        self.occupied = set()
        self.widths = {}
        self.cell_first = None

    def start_row(self):
        self.row += 1
        self.column = 0
        self.rows = max(self.rows, self.row + 1)

    def start_cell(self, attrs, css, header):
        if self.row < 0:
            self.start_row()
        row_span = max(1, _integer(attrs.get("rowspan"), limit=1000))
        col_span = max(1, _integer(attrs.get("colspan"), limit=1000))
        while any((self.row, column) in self.occupied for column in range(self.column, self.column + col_span)):
            self.column += 1
        fmt = QTextTableCellFormat()
        _apply_css(fmt, css.get("raw", ""))
        if (color := QColor(attrs.get("bgcolor") or "")).isValid():
            fmt.setBackground(color)
        for side in ("top", "bottom", "left", "right"):
            pad = css.get("padding-" + side, css.get("padding"))
            if pad is not None:
                getattr(fmt, "set" + side.title() + "Padding")(_number(pad))
            border = css.get("border-" + side, css.get("border"))
            if border:
                for part in border.split():
                    if _SIZE.fullmatch(part):
                        getattr(fmt, "set" + side.title() + "Border")(_number(part))
                    elif part in _BORDER_STYLES:
                        getattr(fmt, "set" + side.title() + "BorderStyle")(_BORDER_STYLES[part])
                    elif (color := QColor(part)).isValid():
                        getattr(fmt, "set" + side.title() + "BorderBrush")(color)
        cell = _Cell(self.row, self.column, row_span, col_span, fmt if fmt.propertyCount() > 1 else None)
        width = _css_length(css.get("width", attrs.get("width")))
        if col_span == 1 and width.type() != QTextLength.VariableLength:
            self.widths.setdefault(self.column, width)
        self.occupied.update(cell.coordinates())
        self.column += col_span
        self.columns = max(self.columns, self.column)
        self.rows = max(self.rows, self.row + row_span)
        if (header or self.in_header) and self.row <= self.headers:
            self.headers = max(self.headers, self.row + 1)
        return cell

    def finish(self, blocks):
        level = len(self.parent)
        contents = {}
        for block in blocks:
            if len(block.path) > level + 1 and block.path[level] is self.node:
                cell = block.path[level + 1]
                contents.setdefault((cell.row, cell.column), []).append(block)
        fmt = QTextTableFormat(self.node.format)
        columns = max(1, self.columns, max(self.widths, default=-1) + 1)
        rows = max(1, self.rows)
        fmt.setColumns(columns)
        fmt.setHeaderRowCount(self.headers)
        if self.widths:
            fmt.setColumnWidthConstraints([self.widths.get(i, QTextLength()) for i in range(columns)])
        node = replace(self.node, format=fmt, rows=rows)
        for row in range(rows):
            for column in range(columns):
                cell_contents = contents.get((row, column))
                if cell_contents:
                    for block in cell_contents:
                        yield replace(block, path=(*self.parent, node, *block.path[level + 1:]))
                elif (row, column) not in self.occupied:
                    yield Paragraph(path=(*self.parent, node, _Cell(row, column)))


class _HtmlParser(HTMLParser):
    def __init__(self, rules):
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
        self.listing = None
        self.path = ()
        self.tables = []
        self.divs = []
        self.rules = rules

    def finish_block(self):
        if self.anchor:
            if self.block is None:
                self.block = QTextBlockFormat()
            self.block.setProperty(BLOCK_ANCHOR, self.anchor)
            self.anchor = None
        if self.block is not None or self.length:
            self.blocks.append(Paragraph("".join(self.parts), coalesce(self.runs), self.block,
                                         path=self.path, listing=self.listing))
        self.parts.clear()
        self.runs.clear()
        self.length = 0
        self.block = self.tag = self.pending = self.listing = None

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
        if self.rules:
            classes = (attrs.get("class") or "").split()
            matched = [style for element, class_name, style in self.rules
                       if (element is None or element == tag) and (class_name is None or class_name in classes)]
            css = ";".join((*matched, css))
        declarations = dict(css_declarations(css))
        if tag == "table":
            self.finish_block()
            node = _Container(_frame_format(attrs, declarations, table=True), rows=1)
            self.tables.append(_HtmlTable(node, self.path, len(self.blocks)))
            self.path = (*self.path, node)
            return
        if self.tables and tag in ("tr", "td", "th", "thead", "tbody", "tfoot", "col", "colgroup"):
            table = self.tables[-1]
            if tag in ("tr", "td", "th"):
                self._finish_cell(table)
                if tag == "tr":
                    table.start_row()
                else:
                    declarations["raw"] = css
                    cell = table.start_cell(attrs, declarations, tag == "th")
                    table.cell_first = len(self.blocks)
                    self.path = (*table.parent, table.node, cell)
            elif tag == "thead":
                table.in_header = True
            elif tag == "col":
                width = _css_length(declarations.get("width", attrs.get("width")))
                index = len(table.widths)
                for i in range(_integer(attrs.get("span"), limit=1000)):
                    table.widths[index + i] = width
            return
        if tag == "div":
            structural = bool(attrs.get("data-kestrel-frame")) or bool(
                declarations.keys() & {"float", "border", "border-width", "width", "height", "padding"})
            self.divs.append((self.path, len(self.blocks)) if structural else None)
            if structural:
                self.finish_block()
                self.divs[-1] = (self.path, len(self.blocks))
                self.path = (*self.path, _Container(_frame_format(attrs, declarations)))
                return
        if tag == "hr":
            self.finish_block()
            fmt = QTextBlockFormat()
            fmt.setProperty(fmt.BlockTrailingHorizontalRulerWidth, _css_length(declarations.get("width", attrs.get("width"))))
            self.blocks.append(Paragraph(format=fmt, path=self.path))
            return
        if tag == "input" and attrs.get("type") == "checkbox" and self.block is not None:
            self.block.setMarker(self.block.Checked if "checked" in attrs else self.block.Unchecked)
            return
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
            number = int(start) if re.fullmatch(r"-?\d{1,9}", start) else 1
            fmt = QTextListFormat()
            fmt.setIndent(_integer(attrs.get("data-kestrel-indent"), len(self.lists) + 1))
            style = {"a": "lower-alpha", "A": "upper-alpha", "i": "lower-roman", "I": "upper-roman"}.get(attrs.get("type"))
            fmt.setStyle(_LIST_STYLES.get(declarations.get("list-style-type", style),
                                          fmt.ListDecimal if tag == "ol" else fmt.ListDisc))
            fmt.setNumberPrefix(attrs.get("data-kestrel-prefix", ""))
            fmt.setNumberSuffix(attrs.get("data-kestrel-suffix", "."))
            self.lists.append([tag, number, _Container(fmt, start=number)])
            return
        if tag in _BLOCKS:
            self.finish_block()
            self.block = QTextBlockFormat()
            self.tag = tag
            direction = declarations.get("direction", attrs.get("dir"))
            if direction in ("rtl", "ltr"):
                self.block.setLayoutDirection(Qt.RightToLeft if direction == "rtl" else Qt.LeftToRight)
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
                kind, number, self.listing = self.lists[-1] if self.lists else ("ul", 1, None)
                self.block.setProperty(LIST_KIND, kind)
                if kind == "ol":
                    self.block.setProperty(LIST_NUMBER, number)
                    self.lists[-1][1] += 1
            for name, setter in (("text-align", self.block.setAlignment), ("margin-top", self.block.setTopMargin),
                                 ("margin-bottom", self.block.setBottomMargin), ("-kestrel-indent", self.block.setIndent)):
                match = re.search(rf"(?:^|;)\s*{name}\s*:\s*([^;]+)", css, re.I)
                if match:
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
            fmt = QTextImageFormat(fmt)
            fmt.setProperty(QTextFormat.ImageName, attrs.get("src") or "")
            for key, prop in (("width", QTextFormat.ImageWidth), ("height", QTextFormat.ImageHeight)):
                if (size := _SIZE.fullmatch(attrs.get(key) or "")):
                    fmt.setProperty(prop, min(4096., float(size[1])))
            self.append("\ufffc", fmt)
        elif tag not in ("meta", "link", "hr", "input", "wbr"):
            self.stack.append((tag, fmt, preserve))

    def _finish_cell(self, table):
        self.finish_block()
        if table.cell_first is not None:
            if len(self.blocks) == table.cell_first:
                self.blocks.append(Paragraph(path=self.path))
            self.path = (*table.parent, table.node)
            table.cell_first = None

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
            return
        if self.tables and tag in ("td", "th", "tr", "table", "thead", "tbody", "tfoot", "colgroup", "col"):
            table = self.tables[-1]
            if tag in ("td", "th", "tr", "table"):
                self._finish_cell(table)
            if tag == "thead":
                table.in_header = False
            if tag == "table":
                self.tables.pop()
                self.blocks[table.first:] = table.finish(self.blocks[table.first:])
                self.path = table.parent
            return
        if tag == "div" and self.divs:
            div = self.divs.pop()
            if div is not None:
                self.finish_block()
                parent, first = div
                if len(self.blocks) == first:
                    self.blocks.append(Paragraph(path=self.path))
                self.path = parent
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


def parse_html(value, rules=()):
    parser = _HtmlParser(rules)
    parser.feed(value)
    parser.close()
    while parser.tables:
        parser.handle_endtag("table")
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
    has_underline = fmt.hasProperty(fmt.TextUnderlineStyle) or fmt.hasProperty(fmt.FontUnderline)
    if has_underline or fmt.hasProperty(fmt.FontStrikeOut):
        if has_underline and fmt.hasProperty(fmt.FontStrikeOut):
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
    align = {Qt.AlignLeft: "left", Qt.AlignRight: "right", Qt.AlignHCenter: "center", Qt.AlignJustify: "justify"}
    rules = []
    if fmt.hasProperty(fmt.BlockAlignment):
        rules.append("text-align:" + align.get(fmt.alignment() & Qt.AlignHorizontal_Mask, "left"))
    for key, prop, getter in (("margin-top", fmt.BlockTopMargin, fmt.topMargin),
                              ("margin-bottom", fmt.BlockBottomMargin, fmt.bottomMargin),
                              ("-kestrel-indent", fmt.BlockIndent, fmt.indent)):
        if fmt.hasProperty(prop):
            rules.append(f"{key}:{getter():g}")
    style = f' style="{";".join(rules)}"' if rules else ""
    name = fmt.property(BLOCK_ANCHOR)
    direction = {Qt.LeftToRight: ' dir="ltr"', Qt.RightToLeft: ' dir="rtl"'}.get(fmt.layoutDirection(), "")
    return style + direction + (f' id="{escape(name, quote=True)}"' if name else "")


def _length_css(length):
    if length.type() == QTextLength.VariableLength:
        return ""
    suffix = "%" if length.type() == QTextLength.PercentageLength else "px"
    return f"{length.rawValue():g}{suffix}"


def _style_attribute(rules):
    return f' style="{escape(";".join(rules), quote=True)}"' if rules else ""


def _frame_css(fmt):
    rules = []
    for name, length in (("width", fmt.width()), ("height", fmt.height())):
        if value := _length_css(length):
            rules.append(f"{name}:{value}")
    for name, value in (("margin", fmt.margin()), ("margin-left", fmt.leftMargin()),
                        ("margin-right", fmt.rightMargin()), ("margin-top", fmt.topMargin()),
                        ("margin-bottom", fmt.bottomMargin()), ("padding", fmt.padding())):
        if value or (name.startswith("margin-") and fmt.margin() != value):
            rules.append(f"{name}:{value:g}px")
    if fmt.border():
        style = fmt.borderStyle().name.removeprefix("BorderStyle_").lower()
        rules.append(f"border:{fmt.border():g}px {style} {fmt.borderBrush().color().name()}")
    if fmt.hasProperty(fmt.BackgroundBrush):
        rules.append(f"background-color:{fmt.background().color().name()}")
    if isinstance(fmt, QTextTableFormat) and fmt.borderCollapse():
        rules.append("border-collapse:collapse")
    if fmt.position() != fmt.InFlow:
        rules.append("float:left" if fmt.position() == fmt.FloatLeft else "float:right")
    if fmt.pageBreakPolicy() & fmt.PageBreak_AlwaysBefore:
        rules.append("page-break-before:always")
    if fmt.pageBreakPolicy() & fmt.PageBreak_AlwaysAfter:
        rules.append("page-break-after:always")
    return _style_attribute(rules)


def _cell_css(fmt):
    if fmt is None:
        return ""
    rules = []
    if fmt.hasProperty(fmt.BackgroundBrush):
        rules.append(f"background-color:{fmt.background().color().name()}")
    for side in ("top", "bottom", "left", "right"):
        position = side.title()
        if fmt.hasProperty(getattr(fmt, "TableCell" + position + "Padding")):
            rules.append(f'padding-{side}:{getattr(fmt, side + "Padding")():g}px')
        if fmt.hasProperty(getattr(fmt, "TableCell" + position + "Border")):
            width = getattr(fmt, side + "Border")()
            style = getattr(fmt, side + "BorderStyle")().name.removeprefix("BorderStyle_").lower()
            brush = getattr(fmt, side + "BorderBrush")().color().name()
            rules.append(f"border-{side}:{width:g}px {style} {brush}")
    return _style_attribute(rules)


def _block_html(block, tag=None):
    fmt = block.block_format()
    ruler = fmt.property(fmt.BlockTrailingHorizontalRulerWidth)
    if ruler is not None:
        width = _length_css(ruler)
        return '<hr' + (_style_attribute(["width:" + width]) if width else "") + '>'
    heading = fmt.headingLevel()
    tag = tag or (f"h{heading}" if 1 <= heading <= 6 else "pre" if fmt.property(PREFORMATTED) else "p")
    content = "".join(_inline_html(block.text[run.start:run.end], run.format) for run in full_runs(block))
    marker = fmt.marker()
    check = ('<input type="checkbox" disabled' + (' checked' if marker == fmt.Checked else '') + '>') if marker else ""
    end = "" if tag == "li" else f"</{tag}>"
    return f'<{tag}{_block_css(fmt)}>{check}<span style="white-space:pre-wrap">{content}</span>{end}'


def _list_blocks_html(blocks, counts):
    active = []
    result = []

    def close():
        node, old_kind, _ = active.pop()
        result.append(f"</li></{old_kind}>")

    for block in blocks:
        node = block.listing
        if node is None:
            while active:
                close()
            result.append(_block_html(block))
            continue
        fmt = node.format
        indent = fmt.indent()
        while active and indent < active[-1][2]:
            close()
        kind = "ol" if fmt.style() <= fmt.ListDecimal else "ul"
        if active and indent == active[-1][2]:
            if node is active[-1][0]:
                result.append("</li>")
            else:
                close()
        if not active or active[-1][0] is not node:
            number = node.start + counts.get(node, 0)
            attrs = f' start="{number}"' if kind == "ol" and number != 1 else ""
            if indent != len(active) + 1:
                attrs += f' data-kestrel-indent="{indent}"'
            if fmt.style() in _STYLE_NAMES and fmt.style() not in (fmt.ListDisc, fmt.ListDecimal):
                attrs += f' style="list-style-type:{_STYLE_NAMES[fmt.style()]}"'
            if fmt.numberPrefix():
                attrs += f' data-kestrel-prefix="{escape(fmt.numberPrefix(), quote=True)}"'
            if fmt.numberSuffix() != ".":
                attrs += f' data-kestrel-suffix="{escape(fmt.numberSuffix(), quote=True)}"'
            result.append(f"<{kind}{attrs}>")
            active.append((node, kind, indent))
        counts[node] = counts.get(node, 0) + 1
        result.append(_block_html(block, "li"))
    while active:
        close()
    return "".join(result)


def _table_html(node, blocks, depth, counts):
    fmt = node.format
    alignment = next((key for key, value in _ALIGNMENTS.items() if value == fmt.alignment()), "left")
    result = [f'<table border="{fmt.border():g}" cellpadding="{fmt.cellPadding():g}" '
              f'cellspacing="{fmt.cellSpacing():g}" align="{alignment}"{_frame_css(fmt)}>']
    if widths := fmt.columnWidthConstraints():
        result.append("<colgroup>")
        for width in widths:
            length = _length_css(width)
            result.append(f'<col style="width:{length}">' if length else "<col>")
        result.append("</colgroup>")
    rows = {}
    for cell, contents in _group_path(blocks, depth):
        if cell is not None:
            rows.setdefault(cell.row, []).append((cell, tuple(contents)))
    headers = min(node.rows, fmt.headerRowCount())
    current = None
    for row in range(node.rows):
        section = "thead" if row < headers else "tbody"
        if current != section:
            if current:
                result.append(f"</{current}>")
            result.append(f"<{section}>")
            current = section
        result.append("<tr>")
        tag = "th" if row < headers else "td"
        for cell, contents in rows.get(row, ()):
            spans = (f' rowspan="{cell.rows}"' if cell.rows > 1 else "") + (
                f' colspan="{cell.columns}"' if cell.columns > 1 else "")
            result.append(f"<{tag}{spans}{_cell_css(cell.format)}>")
            result.append(_structure_html(contents, depth + 1, counts))
            result.append(f"</{tag}>")
        result.append("</tr>")
    result.append(f"</{current}></table>")
    return "".join(result)


def _structure_html(blocks, depth, counts):
    result = []
    for node, contents in _group_path(blocks, depth):
        if node is None:
            result.append(_list_blocks_html(contents, counts))
        elif node.rows:
            result.append(_table_html(node, contents, depth + 1, counts))
        else:
            result.append(f'<div data-kestrel-frame="1"{_frame_css(node.format)}>')
            result.append(_structure_html(contents, depth + 1, counts))
            result.append("</div>")
    return "".join(result)


def to_html(blocks):
    return ('<!DOCTYPE html><html><head><meta charset="utf-8"></head><body>'
            + _structure_html(blocks, 0, {}) + '</body></html>')


_MD_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:\s+|$)(.*)$")
_MD_LIST = re.compile(r"^ {0,3}(?:([-+*])|(\d{1,9})[.)])\s+(.*)$")
_MD_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_MD_LINK = re.compile(r"!?\[((?:\\.|[^\]\\])*)\]\((?:<([^>\n]*)>|([^\s()]+(?:\([^()]*\)[^\s()]*)*|))\)")
_MD_ENTITY = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")
_MD_NO_HTML = 0x0020 | 0x0040
_MD_GITHUB = 0x0004 | 0x0008 | 0x0100 | 0x0200 | 0x0400 | 0x0800
_MD_RAW_TAG = re.compile(r"""</?[A-Za-z][\w:-]*(?:\s+(?:[^<>"']|"[^"]*"|'[^']*')*)?/?>""")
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


def _inline_markdown(text, depth=0, *, allow_html=True):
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
        if char == "<":
            pattern = _MD_INLINE_HTML if allow_html else _MD_RAW_TAG
            if tag := pattern.match(text, index):
                if allow_html:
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
                result.append(f'<a href="{href}">{_inline_markdown(label, depth + 1, allow_html=allow_html)}</a>')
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
                        result.append("".join(f"<{tag}>" for tag in tags) + _inline_markdown(content, depth + 1, allow_html=allow_html)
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


def _pipe_cells(line):
    value = line.strip()
    if "|" not in value:
        return []
    if value.startswith("|"):
        value = value[1:]
    if value.endswith("|") and not value.endswith(r"\|"):
        value = value[:-1]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", value)]


def _gfm_table(lines, index, inline):
    if index + 1 >= len(lines):
        return None
    headers = _pipe_cells(lines[index])
    dividers = _pipe_cells(lines[index + 1])
    if not headers or len(headers) != len(dividers) or not all(re.fullmatch(r":?-{3,}:?", value) for value in dividers):
        return None
    output = ["<table><thead><tr>", *(f"<th>{inline(cell)}</th>" for cell in headers), "</tr></thead><tbody>"]
    end = index + 2
    while end < len(lines) and (cells := _pipe_cells(lines[end])):
        cells = (cells + [""] * len(headers))[:len(headers)]
        output.append("<tr>" + "".join(f"<td>{inline(cell)}</td>" for cell in cells) + "</tr>")
        end += 1
    output.append("</tbody></table>")
    return "".join(output), end


def parse_markdown(value, features=None):
    flags = _MD_GITHUB if features is None else features
    allow_html = not flags & _MD_NO_HTML
    github = bool(flags & _MD_GITHUB)

    def inline(text):
        return _inline_markdown(text, allow_html=allow_html)

    lines = value.splitlines()
    result = []
    paragraph = []
    listings = []
    fence = None

    def flush():
        if paragraph:
            parts = []
            for index, line in enumerate(paragraph):
                hard = index + 1 < len(paragraph) and (line.endswith("  ") or line.endswith("\\"))
                parts.append(inline(line[:-1].rstrip() if hard else line.strip()))
                if index + 1 < len(paragraph):
                    parts.append("<br>" if hard else " ")
            result.append("<p>" + "".join(parts) + "</p>")
            paragraph.clear()

    index = 0
    while index < len(lines):
        line = lines[index]
        if fence:
            if re.fullmatch(rf" {{0,3}}{fence[0]}{{{len(fence)},}}\s*", line):
                result.append("<pre>" + escape("\n".join(paragraph)) + "</pre>")
                paragraph.clear()
                fence = None
            else:
                paragraph.append(line)
            index += 1
            continue
        item = _MD_LIST.match(line.lstrip())
        kind = ("ol" if item[2] else "ul") if item else None
        if item:
            flush()
            indent = len(line) - len(line.lstrip())
            while listings and (listings[-1][0] > indent or listings[-1][0] == indent and listings[-1][1] != kind):
                result.append(f"</{listings.pop()[1]}>")
            if not listings or listings[-1][0] < indent:
                result.append(f'<ol start="{item[2]}">' if kind == "ol" else "<ul>")
                listings.append((indent, kind))
            content = item[3]
            task = re.match(r"^\[([ xX])\](?:\s+|$)", content)
            marker = ""
            if task and github:
                marker = '<input type="checkbox"' + (' checked' if task[1].lower() == "x" else '') + '>'
                content = content[task.end():]
            result.append(f"<li>{marker}{inline(content)}</li>")
            index += 1
            continue
        if line.strip():
            while listings:
                result.append(f"</{listings.pop()[1]}>")
        table = _gfm_table(lines, index, inline) if github else None
        if table:
            flush()
            html, index = table
            result.append(html)
            continue
        if allow_html and re.match(r"^\s*<(table|div|ol|ul)(?:\s|>)", line, re.I):
            flush()
            result.append(line)
        elif (opening := _MD_FENCE.match(line)):
            flush()
            fence = opening[1]
        elif (heading := _MD_HEADING.match(line)):
            flush()
            level = len(heading[1])
            content = re.sub(r"\s+#+\s*$", "", heading[2])
            result.append(f"<h{level}>{inline(content)}</h{level}>")
        elif paragraph and re.fullmatch(r" {0,3}(=+|-+)\s*", line):
            level = 1 if "=" in line else 2
            result.append(f"<h{level}>{inline(' '.join(paragraph))}</h{level}>")
            paragraph.clear()
        elif re.fullmatch(r" {0,3}([-*_])(?: *\1){2,}\s*", line):
            flush()
            result.append("<hr>")
        elif line.strip():
            paragraph.append(line)
        else:
            flush()
        index += 1
    if fence:
        result.append("<pre>" + escape("\n".join(paragraph)) + "</pre>")
    else:
        flush()
    while listings:
        result.append(f"</{listings.pop()[1]}>")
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


def _plain_markdown(blocks, *, allow_html=True, github=True):
    result = []
    last_kind = None
    counts = {}
    for block in blocks:
        fmt = block.block_format()
        node = block.listing
        kind = ("ol" if node.format.style() <= QTextListFormat.ListDecimal else "ul") if node else fmt.property(LIST_KIND)
        if result and not (kind and last_kind):
            result.append("")
        last_kind = kind
        if fmt.hasProperty(fmt.BlockTrailingHorizontalRulerWidth):
            result.append("---")
            continue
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
                if allow_html and (form.hasProperty(form.ImageWidth) or form.hasProperty(form.ImageHeight)):
                    pieces.append(_inline_html(text, form))
                else:
                    pieces.append(f"![](<{form.property(form.ImageName)}>)")
                continue
            if allow_html and _needs_inline_html(form, max(0, min(6, fmt.headingLevel()))):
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
        if node:
            number = node.start + counts.get(node, 0)
            counts[node] = counts.get(node, 0) + 1
            prefix = "    " * max(0, node.format.indent() - 1) + (f"{number}. " if kind == "ol" else "- ")
            if github and fmt.marker():
                prefix += "[x] " if fmt.marker() == fmt.Checked else "[ ] "
        content = "".join(pieces)
        if not prefix and (_MD_HEADING.match(content) or _MD_LIST.match(content)):
            content = re.sub(r"^([ \t]*\d*)(.)", r"\1\\\2", content, count=1)
        result.append(prefix + content)
    return "\n".join(result)



def _table_markdown(node, blocks, *, allow_html):
    fmt = node.format
    columns = fmt.columns()
    cells = {}
    if (fmt.headerRowCount() != 1 or fmt.border() or fmt.cellPadding() or fmt.cellSpacing() != 2.
            or fmt.columnWidthConstraints() or fmt.hasProperty(fmt.BackgroundBrush)
            or fmt.width().type() != QTextLength.VariableLength):
        return None
    for cell, contents in _group_path(blocks, 1):
        parts = tuple(contents)
        if (cell is None or cell.rows != 1 or cell.columns != 1 or cell.format is not None
                or len(parts) != 1 or len(parts[0].path) > 2 or parts[0].listing):
            return None
        value = _plain_markdown(parts, allow_html=allow_html).replace("|", r"\|").replace("\n", "<br>")
        cells[cell.row, cell.column] = value
    lines = ["| " + " | ".join(cells.get((row, col), "") for col in range(columns)) + " |"
             for row in range(node.rows)]
    lines.insert(1, "| " + " | ".join("---" for _ in range(columns)) + " |")
    return "\n".join(lines)


def to_markdown(blocks, features=None):
    flags = _MD_GITHUB if features is None else features
    allow_html = not flags & _MD_NO_HTML
    github = bool(flags & _MD_GITHUB)
    result = []
    for node, contents in _group_path(blocks, 0):
        contents = tuple(contents)
        if node is not None:
            text = _table_markdown(node, contents, allow_html=allow_html) if github and node.rows else None
            if text is None:
                text = (_structure_html(contents, 0, {}) if allow_html
                        else _plain_markdown(contents, allow_html=False, github=github))
            result.append(text)
        else:
            for listed, group in groupby(contents, key=lambda block: block.listing is not None):
                group = tuple(group)
                exotic = listed and any(block.listing.format.style() not in (
                    QTextListFormat.ListDisc, QTextListFormat.ListDecimal, QTextListFormat.ListStyleUndefined)
                    or block.listing.format.numberPrefix() or block.listing.format.numberSuffix() != "."
                    for block in group)
                result.append(_list_blocks_html(group, {}) if exotic and allow_html
                              else _plain_markdown(group, allow_html=allow_html, github=github))
    return "\n\n".join(result)
