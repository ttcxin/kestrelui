"""Tokenize style sheets and recover at declaration and rule boundaries."""

from dataclasses import dataclass
import re

from .values import declarations


_TOKEN = re.compile(
    r'(?P<space>\s+)|(?P<comment>/\*.*?(?:\*/|\Z))|'
    r'''(?P<string>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')|'''
    r'(?P<atom>(?:[\w-]|[^\x00-\x7f]|\\[^\n])+)|(?P<symbol>.)', re.S,
)
_IDENT = re.compile(r'(?:-?(?:[^\W\d]|\\.)|--)(?:[\w-]|\\.)*\Z')
_ESCAPE = re.compile(r'\\(?:([0-9a-fA-F]{1,6})(?:[ \t\r\n\f])?|([^\n]))')
_IMPORTANT = re.compile(r'!\s*important\s*\Z', re.I)


def tokenize(source):
    """Yield tokens without letting comments or quoted strings split a rule."""
    for match in _TOKEN.finditer(source):
        kind, value = match.lastgroup, match.group()
        if kind == "comment":
            continue
        yield kind, value


def unescape(value):
    """Decode an escaped name or string."""
    def decode(match):
        digits, other = match.groups()
        if other is not None:
            return other
        point = int(digits, 16)
        return chr(point) if 0 < point <= 0x10ffff and not 0xd800 <= point <= 0xdfff else "\ufffd"

    return _ESCAPE.sub(decode, value)


@dataclass(frozen=True, slots=True)
class Compound:
    """Tests for one widget in a selector chain."""

    type_name: str = ""
    classes: tuple = ()
    ids: tuple = ()
    attributes: tuple = ()
    states: tuple = ()
    pseudo_element: str = ""


@dataclass(frozen=True, slots=True)
class Selector:
    """A chain of compound selectors and the edges between them."""

    compounds: tuple
    combinators: tuple
    specificity: tuple

    @property
    def subcontrol(self):
        """Return the target subcontrol, or the empty string for the widget."""
        return self.compounds[-1].pseudo_element


@dataclass(frozen=True, slots=True)
class Rule:
    """One selector with its normalized declarations and source order."""

    selector: Selector
    values: tuple
    order: int


@dataclass(frozen=True, slots=True)
class Sheet:
    """The reusable parsed rules for one stylesheet source."""

    rules: tuple
    properties: frozenset
    states: frozenset
    has_ids: bool
    dropped_declarations: tuple = ()


class _Selectors:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos][1] if self.pos < len(self.tokens) else ""

    def take(self, value):
        if self.peek() != value:
            return False
        self.pos += 1
        return True

    def space(self):
        start = self.pos
        while self.pos < len(self.tokens) and self.tokens[self.pos][0] == "space":
            self.pos += 1
        return start != self.pos

    def name(self, *, hash_name=False):
        token = self.peek()
        if not token or (not _IDENT.fullmatch(token)
                         and not (hash_name and self.tokens[self.pos][0] == "atom")):
            raise ValueError("expected identifier")
        self.pos += 1
        return unescape(token)

    def attribute(self):
        self.space()
        name = self.name()
        self.space()
        if self.take("]"):
            return name, "", ""
        prefix = self.peek() if self.peek() in ("~", "|") else ""
        if prefix:
            self.pos += 1
        if not self.take("="):
            raise ValueError("expected attribute operator")
        self.space()
        if self.pos < len(self.tokens) and self.tokens[self.pos][0] == "string":
            value = unescape(self.peek()[1:-1])
            self.pos += 1
        else:
            value = self.name()
        self.space()
        if not self.take("]"):
            raise ValueError("expected closing bracket")
        return name, prefix + "=", value

    def compound(self):
        start = self.pos
        kind = ""
        if not self.take("*") and _IDENT.fullmatch(self.peek()):
            kind = self.name()
        classes, ids, attributes, states = [], [], [], []
        subcontrol = ""
        while True:
            if not subcontrol and self.take("."):
                classes.append(self.name())
            elif not subcontrol and self.take("#"):
                ids.append(self.name(hash_name=True))
            elif not subcontrol and self.take("["):
                attributes.append(self.attribute())
            elif self.take(":"):
                if not subcontrol and self.take(":"):
                    subcontrol = self.name().lower()
                else:
                    # Qt also accepts double colons before states following
                    # the first (and only) subcontrol name.
                    if subcontrol:
                        self.take(":")
                    negate = self.take("!")
                    states.append((self.name().lower(), negate))
            else:
                break
        if start == self.pos:
            raise ValueError("empty selector")
        return Compound(kind, tuple(classes), tuple(ids), tuple(attributes), tuple(states), subcontrol)

    def group(self):
        self.space()
        while True:
            parts, edges = [self.compound()], []
            while True:
                spaced = self.space()
                if self.peek() in ("", ","):
                    break
                if parts[-1].pseudo_element:
                    raise ValueError("subcontrol must be the last target")
                if self.take(">"):
                    edges.append(">")
                    self.space()
                elif spaced:
                    edges.append(" ")
                else:
                    raise ValueError("invalid combinator")
                parts.append(self.compound())
            yield Selector(tuple(parts), tuple(edges), (
                sum(len(p.ids) for p in parts),
                sum(len(p.classes) + len(p.attributes) + len(p.states) for p in parts),
                sum(bool(p.type_name) for p in parts),
            ))
            if not self.take(","):
                break
            self.space()


def _body(tokens, dropped):
    group = []
    # Only paired delimiters protect semicolons. An unfinished function
    # therefore leaves the next declaration available for recovery.
    stack, opening, closing = [], set(), set()
    for index, (kind, value) in enumerate(tokens):
        if kind != "symbol":
            continue
        if value in ("(", "["):
            stack.append((index, value))
        elif value in (")", "]") and stack and stack[-1][1] == {")": "(", "]": "["}[value]:
            start, _ = stack.pop()
            opening.add(start)
            closing.add(index)
    depth = 0
    for index, (kind, value) in enumerate((*tokens, ("symbol", ";"))):
        if kind == "symbol" and value == ";" and not depth:
            raw = "".join(group).strip()
            name, colon, value = raw.partition(":")
            if colon and _IDENT.fullmatch(name.strip()):
                prop = unescape(name.strip())
                if prop.lower().startswith("qproperty-"):
                    prop = "qproperty-" + prop[10:]
                else:
                    prop = prop.lower()
                parsed = declarations(prop, _IMPORTANT.sub("", value).strip())
                if parsed:
                    yield from parsed
                else:
                    dropped.append(raw)
            elif raw:
                dropped.append(raw)
            group.clear()
            continue
        if index in opening:
            depth += 1
        elif index in closing:
            depth -= 1
        group.append(value)


def parse(source, *, inline=False):
    """Parse an application or widget stylesheet into reusable rules."""
    tokens = list(tokenize(source))
    if inline and not any(kind == "symbol" and value == "{" for kind, value in tokens):
        tokens = [("atom", "*"), ("symbol", "{"), *tokens, ("symbol", "}")]
    rules, header, body, dropped = [], [], [], []
    depth = 0
    for token in tokens:
        kind, value = token
        symbol = value if kind == "symbol" else ""
        if not depth:
            if symbol == "{":
                depth = 1
            elif symbol == "}" or (symbol == ";" and header and header[0][1] == "@"):
                header.clear()
            elif header or kind != "space":
                header.append(token)
            continue
        if symbol == "{":
            depth += 1
        elif symbol == "}":
            depth -= 1
            if not depth:
                if header and header[0][1] != "@":
                    try:
                        selectors = list(_Selectors(header).group())
                    except ValueError:
                        selectors = []
                    diagnostics = dropped if selectors else []
                    values = tuple(_body(body, diagnostics))
                    if not selectors and (values or diagnostics):
                        dropped.append("".join(value for _, value in body).strip())
                    if values:
                        rules.extend(Rule(selector, values, len(rules)) for selector in selectors)
                header.clear()
                body.clear()
                continue
        body.append(token)
    compounds = tuple(p for rule in rules for p in rule.selector.compounds)
    return Sheet(tuple(rules), frozenset(name for p in compounds for name, _, _ in p.attributes),
                 frozenset(name for p in compounds for name, _ in p.states), any(p.ids for p in compounds),
                 tuple(dropped))
