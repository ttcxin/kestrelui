"""Locate and replace import tokens while preserving the other source bytes."""

import ast
from bisect import bisect_left
import codecs
import io
import re
import tokenize


_ROOT_TARGETS = {
    "PyQt5": "kestrelui", "PySide2": "kestrelui", "qtpy": "kestrelui",
    "PyQt6": "kestrelui.qt6", "PySide6": "kestrelui.qt6.pyside",
    "sip": "kestrelui.sip", "shiboken6": "kestrelui.shiboken6",
}
_SOURCE_ROOTS = _ROOT_TARGETS.keys()
_STAR_MODULES = ("QtCore", "QtGui", "QtWidgets", "QtPrintSupport", "QtSvg", "QtNetwork", "QtSql")


def dynamic_import_argument(node):
    """Return the literal name argument of a recognized importlib call."""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "import_module" and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "importlib"):
        return None
    argument = (node.args[0] if node.args else
                next((item.value for item in node.keywords if item.arg == "name"), None))
    if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
        return argument
    return None


class _Source:
    def __init__(self, data, encoding):
        self.data = data
        self.encoding = encoding
        self.lines = re.split(rb"(?<=\n)|(?<=\r)(?!\n)", data)
        self.decoded = [line.decode(encoding) for line in self.lines]
        self.offsets = [0]
        for line in self.lines:
            self.offsets.append(self.offsets[-1] + len(line))
        self.text = "".join(self.decoded).replace("\r\n", "\n").replace("\r", "\n")
        self.tokens = list(tokenize.generate_tokens(io.StringIO(self.text).readline))
        self.starts = [token.start for token in self.tokens]
        self.edits = []

    def position(self, line, utf8_column):
        prefix = self.decoded[line - 1].encode("utf-8")[:utf8_column]
        return line, len(prefix.decode("utf-8"))

    def byte_offset(self, position):
        line, column = position
        raw = self.lines[line - 1]
        decoded = self.decoded[line - 1]
        if column == 0:
            return self.offsets[line - 1]
        if column == len(decoded):
            return self.offsets[line]
        prefix = decoded[:column].encode(self.encoding)
        if raw.startswith(prefix):
            return self.offsets[line - 1] + len(prefix)
        # Some codecs accept multiple byte sequences for the same character.
        decoder = codecs.getincrementaldecoder(self.encoding)()
        for index, byte in enumerate(raw, 1):
            column -= len(decoder.decode(bytes([byte])))
            if column <= 0:
                return self.offsets[line - 1] + index
        raise ValueError("could not locate source token")

    def at(self, node):
        return bisect_left(self.starts, self.position(node.lineno, node.col_offset))

    def end(self, node):
        return self.position(node.end_lineno, node.end_col_offset)

    def edit(self, start, end, value):
        self.edits.append((self.byte_offset(start), self.byte_offset(end),
                           value.encode(self.encoding)))

    def replace(self, token, value):
        self.edit(token.start, token.end, value)

    def result(self):
        chunks = []
        previous = 0
        for start, end, value in sorted(self.edits):
            chunks.extend((self.data[previous:start], value))
            previous = end
        chunks.append(self.data[previous:])
        return b"".join(chunks)


def _rewrite_import(source, node):
    bound_roots = set()
    for alias in node.names:
        root, dot, _ = alias.name.partition(".")
        token = source.tokens[source.at(alias)]
        if alias.asname in _SOURCE_ROOTS:
            bound_roots.discard(alias.asname)
        if root in _SOURCE_ROOTS and not (dot and root in {"sip", "shiboken6"}):
            target = _ROOT_TARGETS[root]
            if alias.asname is None and not dot:
                source.replace(token, f"{target} as {root}")
                bound_roots.add(root)
            else:
                source.replace(token, target)
                if alias.asname is None and root not in bound_roots:
                    end = source.end(alias)
                    source.edit(end, end, f", {target} as {root}")
                    bound_roots.add(root)


def _rewrite_from(source, node):
    root, dot, _ = node.module.partition(".")
    if root not in _SOURCE_ROOTS or dot and root in {"sip", "shiboken6"}:
        return
    start = source.at(node)
    end = source.end(node)
    tokens = (token for token in source.tokens[start:bisect_left(source.starts, end)]
              if token.type in (tokenize.NAME, tokenize.OP))
    next(tokens)  # from
    source.replace(next(tokens), _ROOT_TARGETS[root])
    if node.module == "PyQt5.Qt" and node.names[0].name == "*":
        next(tokens)  # dot
        source.replace(next(tokens), _STAR_MODULES[0])
        next(tokens)  # import
        star = next(tokens)
        source.replace(star, "*" + "".join(
            f"; from kestrelui.{module} import *" for module in _STAR_MODULES[1:]))


def _rewrite_dynamic(source, argument):
    root, dot, module = argument.value.partition(".")
    if root not in _SOURCE_ROOTS or dot and root in {"sip", "shiboken6"}:
        return
    replacement = _ROOT_TARGETS[root] + dot + module
    start = source.at(argument)
    end = bisect_left(source.starts, source.end(argument))
    strings = [token for token in source.tokens[start:end] if token.type == tokenize.STRING]
    for token in strings:
        prefix, quote, body = re.fullmatch(r"([rRuU]*)(\"\"\"|'''|\"|')(.*)\2",
                                           token.string, re.DOTALL).groups()
        # Retain the original suffix spelling for ordinary literals, including
        # adjacent literals that split the module name after the package.
        if token == strings[0] and body.startswith(root):
            replacement_root = _ROOT_TARGETS[root]
            start = (token.start[0], token.start[1] + len(prefix) + len(quote))
            source.edit(start, (start[0], start[1] + len(root)), replacement_root)
            return
        # For escaped and split package names, keep the literal tokens and
        # their surrounding trivia, putting the value in the first token.
        if token == strings[0]:
            source.replace(token, repr(replacement))
        else:
            source.replace(token, prefix + quote + quote)


def rewrite(data, filename):
    """Return rewritten bytes, source encoding and the AST of the original file."""
    encoding, _ = tokenize.detect_encoding(io.BytesIO(data.replace(b"\r\n", b"\n")
                                                        .replace(b"\r", b"\n")).readline)
    bom = codecs.BOM_UTF8 if encoding == "utf-8-sig" else b""
    source = _Source(data[len(bom):], "utf-8" if bom else encoding)
    tree = ast.parse(source.text, filename=filename)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            _rewrite_import(source, node)
        elif isinstance(node, ast.ImportFrom) and not node.level:
            _rewrite_from(source, node)
        elif (argument := dynamic_import_argument(node)) is not None:
            _rewrite_dynamic(source, argument)
    return bom + source.result(), encoding, tree
