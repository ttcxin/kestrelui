"""Render the Markdown subset used by the repository's documentation."""

from dataclasses import dataclass
from html import escape
from io import StringIO
import keyword
import re
import tokenize
from urllib.parse import urlsplit


FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})([\w+-]*)\s*$")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
ITEM = re.compile(r"^ {0,3}(-|\d+\.) (.*)")
RULE = re.compile(r"^\|?(?:\s*:?-{3,}:?\s*\|)+\s*(?::?-{3,}:?)?\s*$")
INLINE = re.compile(
    r'(?P<code>`+)(?P<literal>.+?)(?P=code)|'
    r'(?P<image>!?)\[(?P<label>[^\]]+)\]\((?P<url>[^\s)]+)\)|'
    r'\*\*(?P<strong>.+?)\*\*|(?<!\w)\*(?P<em>[^*]+)\*(?!\w)'
)


@dataclass(frozen=True)
class CodeBlock:
    """A fenced code block with its source location."""

    language: str
    source: str
    line: int
    indent: int = 0


def blocks(source):
    """Yield lines and fenced code blocks in source order."""
    lines = iter(enumerate(source.splitlines(), 1))
    for line, text in lines:
        match = FENCE.fullmatch(text)
        if not match:
            yield text
            continue
        marker, language = match.groups()
        closing = re.compile(rf"^ {{0,3}}{marker[0]}{{{len(marker)},}}\s*$")
        indent = len(text) - len(text.lstrip(" "))
        code = []
        for _, text in lines:
            if closing.fullmatch(text):
                break
            code.append(text.removeprefix(" " * indent))
        else:
            raise ValueError(f"Unclosed code fence on line {line}")
        yield CodeBlock(language, "\n".join(code) + "\n", line + 1, indent)


def python_html(source):
    """Highlight Python without changing whitespace or emitting source as HTML."""
    offsets = [0]
    for line in StringIO(source):
        offsets.append(offsets[-1] + len(line))

    parts, end = [], 0
    try:
        for token in tokenize.generate_tokens(StringIO(source).readline):
            if token.type == tokenize.NAME and (
                keyword.iskeyword(token.string) or keyword.issoftkeyword(token.string)
            ):
                style = "keyword"
            else:
                style = {tokenize.STRING: "string", tokenize.COMMENT: "comment"}.get(token.type)
            # Python 3.12+ exposes the literal segments of f-strings separately.
            if tokenize.tok_name[token.type].startswith("FSTRING_"):
                style = "string"
            if style:
                a = offsets[token.start[0] - 1] + token.start[1]
                b = offsets[token.end[0] - 1] + token.end[1]
                parts.extend((escape(source[end:a]), f'<span class="{style}">{escape(source[a:b])}</span>'))
                end = b
    except (tokenize.TokenError, IndentationError):
        pass
    parts.append(escape(source[end:]))
    return "".join(parts)


def code_html(source, language=""):
    """Build a code panel, applying Python highlighting only where appropriate."""
    code = python_html(source) if language in {"py", "python"} else escape(source)
    return f'<pre><code>{code}</code></pre>'


def inline(source, link=str):
    """Render inline Markdown while escaping text and rejecting active URL schemes."""
    parts, end = [], 0
    for match in INLINE.finditer(source):
        parts.append(escape(source[end:match.start()]))
        end = match.end()
        if match["code"]:
            parts.append(f'<code>{escape(match["literal"])}</code>')
        elif match["url"]:
            url = match["url"]
            if urlsplit(url).scheme.lower() not in {"", "https", "http", "mailto"}:
                parts.append(escape(match[0]))
                continue
            url = escape(link(url), quote=True)
            if match["image"]:
                parts.append(f'<img src="{url}" alt="{escape(match["label"], quote=True)}">')
            else:
                parts.append(f'<a href="{url}">{inline(match["label"], link)}</a>')
        else:
            tag = "strong" if match["strong"] else "em"
            parts.append(f'<{tag}>{inline(match[tag], link)}</{tag}>')
    parts.append(escape(source[end:]))
    return "".join(parts)


def slug(text):
    """Return a lowercase HTML anchor for a heading."""
    return re.sub(r"[^\w-]", "", re.sub(r"\s+", "-", text.lower())).strip("-")


def _cells(row):
    """Split a pipe row, preserving pipes in code spans and escaped pipes."""
    parts = re.findall(r"`[^`]*`|\\\||[^`\\|]+|.", row.strip().strip("|"))
    cells = [""]
    for part in parts:
        if part == "|":
            cells.append("")
        else:
            cells[-1] += part.replace(r"\|", "|")
    return [cell.strip() for cell in cells]


def _table(rows, link):
    """Render header cells and body cells for a pipe table."""
    header, _, *body = rows
    headings = "".join(f'<th scope="col">{inline(cell, link)}</th>' for cell in _cells(header))
    rendered = []
    for row in body:
        cells = "".join(f"<td>{inline(cell, link)}</td>" for cell in _cells(row))
        rendered.append(f"<tr>{cells}</tr>")
    return f'<div class="table"><table><thead><tr>{headings}</tr></thead><tbody>{"".join(rendered)}</tbody></table></div>'


def _list(items, start, link, headings):
    """Consume a list and recursively render its indented item blocks."""
    i = start
    first = ITEM.match(items[i])
    ordered = first[1].endswith(".")
    tag = "ol" if ordered else "ul"
    attr = f' start="{int(first[1][:-1])}"' if ordered and first[1] != "1." else ""
    result = [f"<{tag}{attr}>"]
    while i < len(items) and isinstance(items[i], str):
        match = ITEM.match(items[i])
        if not match or match[1].endswith(".") != ordered:
            break
        indent = match.start(2)
        content = [match[2]]
        i += 1
        while i < len(items):
            following = items[i]
            if isinstance(following, CodeBlock):
                if following.indent < indent:
                    break
                content.append(CodeBlock(
                    following.language, following.source, following.line, following.indent - indent,
                ))
            elif not following.strip():
                content.append("")
            elif following.startswith(" " * indent):
                content.append(following[indent:])
            else:
                break
            i += 1
        result.append(f'<li>{_render(content, link, headings)}</li>')
    result.append(f"</{tag}>")
    return "".join(result), i


def _render(items, link, headings):
    """Render an already tokenized sequence of Markdown blocks."""
    output, paragraph = [], []

    def flush():
        if paragraph:
            output.append(f'<p>{inline(" ".join(paragraph), link)}</p>')
            paragraph.clear()

    i = 0
    while i < len(items):
        text = items[i]
        i += 1
        if isinstance(text, CodeBlock):
            flush()
            output.append(code_html(text.source, text.language))
        elif not text.strip():
            flush()
        elif match := HEADING.match(text):
            flush()
            level, title = len(match[1]), match[2]
            anchor = slug(title)
            suffix = 1
            while anchor in headings:
                anchor = f"{slug(title)}-{suffix}"
                suffix += 1
            headings.add(anchor)
            output.append(f'<h{level} id="{anchor}">{inline(title, link)}</h{level}>')
        elif re.fullmatch(r"---+|\*\*\*+", text):
            flush()
            output.append("<hr>")
        elif ITEM.match(text):
            flush()
            content, i = _list(items, i - 1, link, headings)
            output.append(content)
        elif "|" in text and i < len(items) and isinstance(items[i], str) and RULE.fullmatch(items[i]):
            flush()
            start = i - 1
            i += 1
            while i < len(items) and isinstance(items[i], str) and items[i].strip().startswith("|"):
                i += 1
            output.append(_table(items[start:i], link))
        else:
            paragraph.append(text.strip())
    flush()
    return "\n".join(output)


def markdown(source, link=str):
    """Render prose, headings, lists, tables and fenced code to escaped HTML."""
    return _render(list(blocks(source)), link, set())
