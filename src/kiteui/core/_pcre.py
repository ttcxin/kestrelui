"""Tokenize the PCRE2 subset used by QRegularExpression for Python's re engine."""

from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
import re


_HEX = "0123456789abcdefABCDEF"
_OCTAL = "01234567"
_SPACE = " \t\r\n\f\v"
_HORIZONTAL = r"\t\x20\xa0\u1680\u180e\u2000-\u200a\u202f\u205f\u3000"
_VERTICAL = r"\n\v\f\r\x85\u2028\u2029"
_POSIX = {
    "alnum": "A-Za-z0-9",
    "alpha": "A-Za-z",
    "ascii": r"\x00-\x7f",
    "blank": r"\t\x20",
    "cntrl": r"\x00-\x1f\x7f",
    "digit": "0-9",
    "graph": r"\x21-\x7e",
    "lower": "a-z",
    "print": r"\x20-\x7e",
    "punct": r"\x21-\x2f\x3a-\x40\x5b-\x60\x7b-\x7e",
    "space": r"\x09-\x0d\x20",
    "upper": "A-Z",
    "word": "A-Za-z0-9_",
    "xdigit": "0-9A-Fa-f",
}
_FLAGS = {"i": re.I, "m": re.M, "s": re.S, "x": re.X}
_SCOPED = "ims"  # Extended mode is handled by the tokenizer.
_OPTIONS = re.compile(r"\(\?(\^?)([imsx]*)(?:-([imsx]+))?([:)])")
_SUBROUTINE = re.compile(r"\(\?(?:R|[+-]?[0-9]+|&[^)]*|P>[^)]*)\)")
_NUMERIC_CONDITIONAL = re.compile(r"\(\?\([1-9][0-9]*\)")
_NUMERIC_REFERENCE = re.compile(r"\\[1-9][0-9]?")
_POSIX_TOKEN = re.compile(r"\[:(\^?)([^][:\n]*):\]")
_QUANTIFIER = re.compile(r"\{[ \t]*([0-9]+)[ \t]*(?:,[ \t]*([0-9]*)[ \t]*)?\}")


def _literal(point):
    if point <= 0xFF:
        return rf"\x{point:02x}"
    if point <= 0xFFFF:
        return rf"\u{point:04x}"
    return rf"\U{point:08x}"


def _intervals(starts, values, includes):
    for start, end, value in zip(starts, (*starts[1:], 0x110000), values):
        if includes(value):
            yield start, end


def _class_ranges(intervals):
    """Merge half-open intervals and render a class body."""
    parts = []
    start = end = 0
    for first, limit in sorted(intervals):
        if first > end:
            if end > start:
                parts.append((start, end))
            start, end = first, limit
        else:
            end = max(end, limit)
    if end > start:
        parts.append((start, end))
    return "".join(_literal(a) + ("-" + _literal(b - 1) if b > a + 1 else "") for a, b in parts)


def _character_set(body, negative=False):
    if not body:
        return r"[\s\S]" if negative else r"(?:(?!)\n)"
    return f"[{'^' if negative else ''}{body}]"


def _normalized(name):
    return re.sub(r"[\s_-]", "", name).lower()


@lru_cache(maxsize=64)
def _property_body(name):
    from . import _regex_unicode as ucd

    kind, sep, value = name.replace(":", "=").partition("=")
    if not sep:
        kind, value = "", kind
    category_names = {"gc", "generalcategory"}
    script_names = {"sc", "script", "scx", "scriptextensions"}
    if not kind or kind in category_names:
        categories = {key.lower(): key for key in set(ucd.CATEGORY_VALUES) | set("CLMNPSZ") | {"LC"}}
        categories.update({_normalized(a): short for a, short in ucd.CATEGORY_ALIASES.items()})
        categories["l&"] = "LC"
        if value in categories:
            category = categories[value]
            selected = ("Lu", "Ll", "Lt") if category == "LC" else (category,)
            return _class_ranges(_intervals(ucd.CATEGORY_STARTS, ucd.CATEGORY_VALUES,
                                            lambda code: code.startswith(selected)))
    if not kind or kind in script_names:
        scripts = {code.lower(): code for code in ucd.SCRIPT_VALUES}
        scripts.update({_normalized(a): short for a, short in ucd.SCRIPT_ALIASES.items()})
        if value in scripts:
            script = scripts[value]
            intervals = list(_intervals(ucd.SCRIPT_STARTS, ucd.SCRIPT_VALUES, script.__eq__))
            if kind not in {"sc", "script"}:
                intervals.extend((first, last + 1) for first, last, names in ucd.SCRIPT_EXTENSIONS
                                 if script in names)
            return _class_ranges(intervals)
    if not kind and value == "any":
        return _class_ranges([(0, 0x110000)])
    return None


def _scope(old, new):
    add = "".join(c for c in _SCOPED if new & _FLAGS[c] and not old & _FLAGS[c])
    remove = "".join(c for c in _SCOPED if old & _FLAGS[c] and not new & _FLAGS[c])
    return add + ("-" + remove if remove else "")


@dataclass
class _Group:
    base: re.RegexFlag
    options: re.RegexFlag
    wrapper: str = ""


@dataclass(frozen=True)
class _Atom:
    text: str
    start: int
    end: int
    kind: str = "literal"


class _Tokenizer:
    def __init__(self, pattern, flags):
        self.pattern = pattern
        self.pos = 0
        self.parts = []
        self.ends = []
        self.origins = []
        self.groups = [_Group(flags, flags)]
        self.capture_count = 0
        self.names = set()
        self.references = []
        self.lookbehinds = []
        self.repeat_barrier = False

    def fail(self, message, offset=None):
        raise re.error(message, self.pattern, self.pos if offset is None else offset)

    def emit(self, text, start, end):
        if text:
            # A translated numeric reference must end before a following digit.
            if (text[0] in "0123456789" and self.parts
                    and _NUMERIC_REFERENCE.fullmatch(self.parts[-1])):
                text = _literal(ord(text[0])) + text[1:]
            self.parts.append(text)
            self.ends.append((self.ends[-1] if self.ends else 0) + len(text))
            self.origins.append((start, end))

    def sync_flags(self, pos, close=False):
        group = self.groups[-1]
        scope = "" if close else _scope(group.base, group.options)
        if scope != group.wrapper:
            if group.wrapper:
                self.emit(")", pos, pos)
            if scope:
                self.emit(f"(?{scope}:", pos, pos)
            group.wrapper = scope

    def group(self, start, prefix, options=None, capture=False):
        self.sync_flags(start)
        parent = self.groups[-1].options
        self.emit(prefix, start, self.pos)
        flags = parent if options is None else options
        self.groups.append(_Group(flags, flags))
        self.capture_count += capture

    def name(self, end):
        start = self.pos
        while (char := self.pattern[self.pos:self.pos + 1]) and (char.isalnum() or char == "_"):
            self.pos += 1
        name = self.pattern[start:self.pos]
        if not name or not name.isidentifier() or char != end:
            self.fail("Invalid capture name", start if not name or not name.isidentifier() else self.pos)
        self.pos += 1
        return name

    def reference(self, target, offset):
        self.references.append((target, offset))
        return (rf"\{target}" if isinstance(target, int) else f"(?P={target})")

    def open_group(self, start):
        pattern = self.pattern
        if pattern.startswith("(?#", start):
            end = pattern.find(")", start + 3)
            if end < 0:
                self.fail("Missing closing parenthesis for comment", len(pattern))
            self.pos = end + 1
            return
        if pattern.startswith("(*", start):
            end = pattern.find(")", self.pos)
            self.fail("Unsupported PCRE2 verb", len(pattern) if end < 0 else end)
        if not pattern.startswith("(?", start):
            self.group(start, "(", capture=True)
            return
        for prefix in ("(?:", "(?=", "(?!", "(?<=", "(?<!", "(?>"):
            if pattern.startswith(prefix, start):
                self.pos = start + len(prefix)
                if prefix in ("(?<=", "(?<!"):
                    self.lookbehinds.append(start)
                self.group(start, prefix)
                return
        for prefix, end in (("(?<", ">"), ("(?'", "'"), ("(?P<", ">"), ("(?P=", ")")):
            if pattern.startswith(prefix, start):
                self.pos = start + len(prefix)
                name_start = self.pos
                name = self.name(end)
                if prefix == "(?P=":
                    self.sync_flags(start)
                    self.emit(self.reference(name, name_start), start, self.pos)
                else:
                    if name in self.names:
                        self.fail("Duplicate capture name", self.pos)
                    self.names.add(name)
                    self.group(start, f"(?P<{name}>", capture=True)
                return
        match = _OPTIONS.match(pattern, start)
        if match and any(match.groups()[:3]):
            reset, add, remove, end = match.groups()
            if reset and remove:
                self.fail("A reset option cannot include a hyphen", match.start(3) - 1)
            flags = self.groups[-1].options
            new = flags & ~(re.I | re.M | re.S | re.X) if reset else flags
            for char in add:
                new |= _FLAGS[char]
            for char in remove or "":
                new &= ~_FLAGS[char]
            self.pos = match.end()
            if end == ":":
                scope = _scope(flags, new)
                self.group(start, f"(?{scope}:", new)
            else:
                self.groups[-1].options = new
                self.repeat_barrier = True
            return
        if pattern.startswith("(?|", start):
            self.fail("Branch-reset groups are unsupported", start + 2)
        if _SUBROUTINE.match(pattern, start):
            self.fail("Recursion and subroutine calls are unsupported", start + 2)
        if condition := _NUMERIC_CONDITIONAL.match(pattern, start):
            self.pos = condition.end()
            self.group(start, condition[0])
            return
        if pattern.startswith("(?(", start):
            self.fail("Conditional groups on names or assertions are unsupported", start + 3)
        if pattern.startswith("(?C", start):
            self.fail("Callouts are unsupported", start + 2)
        if pattern[start:] in ("(?", "(?P"):
            self.fail("Missing closing parenthesis", len(pattern))
        self.fail("Unsupported group or inline option", min(start + 2, len(pattern)))

    def quoted(self):
        pattern = self.pattern
        end = pattern.find(r"\E", self.pos)
        limit = end if end >= 0 else len(pattern)
        atoms = [_Atom(re.escape(pattern[i]), i, i + 1) for i in range(self.pos, limit)]
        self.pos = end + 2 if end >= 0 else limit
        return atoms

    def escape(self, start, in_class):
        pattern = self.pattern
        if self.pos == len(pattern):
            self.fail("Trailing backslash")
        code = pattern[self.pos]
        self.pos += 1
        if code in "pP":
            return self.property(code)
        if code in "hHvV":
            space = _HORIZONTAL if code.lower() == "h" else _VERTICAL
            return space, "negative set" if code.isupper() else "set"
        if code in "AzZGRN":
            if in_class:
                self.fail("Escape is invalid in a character class", start + (2 if code == "N" else 1))
            if code == "G":
                self.fail(r"The \G anchor is unsupported", start + 1)
            if code == "N" and pattern.startswith("{U+", self.pos):
                return self.codepoint("x", prefix=3), "literal"
            return {"A": r"\A", "z": r"\Z", "Z": r"(?=\n?\Z)",
                    "R": rf"(?>\r\n|[{_VERTICAL}])", "N": r"[^\n]"}[code], "atom"
        if code == "e":
            return r"\x1b", "literal"
        if code == "c":
            char = pattern[self.pos:self.pos + 1]
            if not char or not " " <= char <= "~":
                self.fail("Expected a printable ASCII control character")
            self.pos += 1
            return _literal(ord(char.upper()) ^ 64), "literal"
        if code in "xo":
            return self.codepoint(code), "literal"
        if code in "uU":
            end = self.pos + (4 if code == "u" else 8)
            digits = pattern[self.pos:end]
            if len(digits) != end - self.pos or any(char not in _HEX for char in digits):
                self.fail("Incomplete Unicode character escape", start + 1)
            self.pos = end
            return pattern[start:end], "literal"
        if code in "gk":
            if in_class:
                return code, "literal"
            return self.backreference(code), "atom"
        if code.isascii() and code.isalpha() and code not in "abBdDfnrsStuwUW":
            self.fail("Unrecognized escape", start + 1)
        if code == "B" and in_class:
            self.fail("Escape is invalid in a character class", start + 1)
        if in_class and code in "01234567":
            while self.pos < min(start + 4, len(pattern)) and pattern[self.pos] in _OCTAL:
                self.pos += 1
            return _literal(int(pattern[start + 1:self.pos], 8)), "literal"
        if in_class and code in "89":
            return code, "literal"
        if not in_class and code in "0123456789":
            digits = pattern[start + 1:start + 4]
            if code == "0" or len(digits) == 3 and all(digit in _OCTAL for digit in digits):
                while self.pos < min(start + 4, len(pattern)) and pattern[self.pos] in _OCTAL:
                    self.pos += 1
                return _literal(int(pattern[start + 1:self.pos], 8)), "literal"
            if self.pos < len(pattern) and pattern[self.pos] in "0123456789":
                self.pos += 1
        kind = "set" if in_class and code in "dDsSwW" else "literal"
        return pattern[start:self.pos], kind

    def property(self, code):
        pattern = self.pattern
        negate = code == "P"
        if pattern[self.pos:self.pos + 1] == "{":
            end = pattern.find("}", self.pos + 1)
            if end < 0:
                self.fail("Unterminated Unicode property", len(pattern))
            name = pattern[self.pos + 1:end]
            self.pos = end + 1
            if name.startswith("^"):
                negate = not negate
                name = name[1:]
        else:
            name = pattern[self.pos:self.pos + 1]
            self.pos += len(name)
        body = _property_body(_normalized(name)) if name else None
        if body is None:
            self.fail("Unknown or malformed Unicode property")
        return body, "negative set" if negate else "set"

    def codepoint(self, code, prefix=1):
        pattern = self.pattern
        digits = _HEX if code == "x" else _OCTAL
        if pattern[self.pos:self.pos + 1] == "{":
            start = self.pos = self.pos + prefix
            while self.pos < len(pattern) and pattern[self.pos] in digits:
                self.pos += 1
            if self.pos == start or pattern[self.pos:self.pos + 1] != "}":
                self.fail("Invalid digits or missing brace in character escape")
            digits = pattern[start:self.pos].lstrip("0") or "0"
            point = int(digits, 16 if code == "x" else 8) if len(digits) <= 8 else 0x110000
            self.pos += 1
            if point >= 0x110000 or 0xD800 <= point <= 0xDFFF:
                self.fail("Invalid Unicode code point", self.pos - 1)
        else:
            if code == "o":
                self.fail(r"Missing opening brace after \o", self.pos - 1)
            start = self.pos
            while self.pos < min(start + 2, len(pattern)) and pattern[self.pos] in _HEX:
                self.pos += 1
            point = int(pattern[start:self.pos] or "0", 16)
        return _literal(point)

    def backreference(self, code):
        pattern = self.pattern
        opener = pattern[self.pos:self.pos + 1]
        if code == "g" and opener in ("<", "'"):
            self.fail("Subroutine calls are unsupported", self.pos)
        if code == "g" and opener == "{":
            match = re.match(r"\{([+-]?[0-9]+)\}", pattern[self.pos:])
            if match:
                self.pos += len(match[0])
                text = match[1]
                offset = self.pos - len(match[0]) if text[0] in "+-" else self.pos - 1
                digits = text.lstrip("+-").lstrip("0") or "0"
                if len(digits) > 2:
                    self.fail("Numeric backreferences above 99 are unsupported", offset)
                number = int(("-" if text.startswith("-") else "") + digits)
                if text[0] in "+-":
                    if number == 0:
                        self.fail("A relative backreference cannot be zero", offset)
                    number += self.capture_count + (number < 0)
                if not 1 <= number < 100:
                    self.fail("Invalid numeric backreference", offset)
                return self.reference(number, offset)
        closers = {"{": "}"} if code == "g" else {"{": "}", "<": ">", "'": "'"}
        if opener not in closers:
            self.fail("Expected a delimited backreference")
        self.pos += 1
        offset = self.pos
        return self.reference(self.name(closers[opener]), offset)

    def character_class(self, start):
        pattern = self.pattern
        negative = pattern[self.pos:self.pos + 1] == "^"
        self.pos += negative
        body_start = self.pos
        atoms = []
        while self.pos < len(pattern):
            pos = self.pos
            char = pattern[pos]
            self.pos += 1
            if char == "]" and atoms:
                break
            if char == "\\":
                if pattern.startswith("Q", self.pos):
                    self.pos += 1
                    atoms.extend(self.quoted())
                    continue
                if pattern.startswith("E", self.pos):
                    self.pos += 1
                    continue
                body, kind = self.escape(pos, True)
            elif (posix := _POSIX_TOKEN.match(pattern, pos)):
                negate, name = posix.groups()
                self.pos = posix.end()
                if name not in _POSIX:
                    self.fail("Unknown POSIX class", self.pos)
                body, kind = _POSIX[name], "negative set" if negate else "set"
            elif pattern.startswith(("[.", "[="), pos):
                self.fail("POSIX collating elements and equivalence classes are unsupported", pos)
            else:
                body = re.escape(char)
                kind = "dash" if char == "-" else "literal"
            atoms.append(_Atom(body, pos, self.pos, kind))
        else:
            self.fail("Missing terminating ] for character class")
        complements = [atom for atom in atoms if atom.kind == "negative set"]
        has_body = any(atom.text and atom.kind != "negative set" for atom in atoms)
        if complements:
            self.emit("(?:" if not negative else "(?:(?!(?:", start, body_start)
        if has_body:
            prefix = "[^" if negative and not complements else "["
            self.emit(prefix, start, body_start)
        index = 0
        while index < len(atoms):
            first = atoms[index]
            if index + 2 < len(atoms) and atoms[index + 1].kind == "dash":
                dash, last = atoms[index + 1:index + 3]
                if first.kind.endswith("set") or last.kind.endswith("set"):
                    offset = last.end if last.kind.endswith("set") else last.end - 1
                    self.fail("Invalid range in character class", offset)
                self.emit(first.text + "-" + last.text, dash.start, last.end)
                index += 3
            else:
                if first.kind != "negative set":
                    self.emit(first.text, first.start, first.end)
                index += 1
        if has_body:
            self.emit("]", pos, self.pos)
        for index, atom in enumerate(complements):
            separator = "|" if has_body or index else ""
            self.emit(separator + _character_set(atom.text, True), atom.start, atom.end)
        if complements:
            self.emit(r"))[\s\S])" if negative else ")", pos, self.pos)
        elif not has_body:
            self.emit(_character_set("", negative), start, self.pos)

    def quantifier(self, match):
        self.pos = match.end()
        minimum, maximum = match.groups()
        for digits in (minimum, maximum):
            if digits:
                significant = digits.lstrip("0")
                if len(significant) > 5 or int(significant or "0") > 65535:
                    self.fail("Number too large in quantifier", self.pos - 1)
        tail = "" if maximum is None else "," + ((maximum.lstrip("0") or "0") if maximum else "")
        return "{" + (minimum.lstrip("0") or "0") + tail + "}"

    def translate(self):
        pattern = self.pattern
        while pattern.startswith(("(*UTF)", "(*UCP)"), self.pos):
            self.pos += 6
        while self.pos < len(pattern):
            start = self.pos
            char = pattern[start]
            self.pos += 1
            if self.groups[-1].options & re.X:
                if char in _SPACE:
                    continue
                if char == "#":
                    end = pattern.find("\n", self.pos)
                    self.pos = len(pattern) if end < 0 else end + 1
                    continue
            barrier, self.repeat_barrier = self.repeat_barrier, False
            if char == "(":
                self.open_group(start)
            elif char in "|)":
                self.sync_flags(start, close=True)
                if char == ")":
                    if len(self.groups) == 1:
                        self.fail("Unmatched closing parenthesis", start)
                    self.groups.pop()
                self.emit(char, start, self.pos)
            elif char == "[":
                self.sync_flags(start)
                if _POSIX_TOKEN.match(pattern, start):
                    self.fail("POSIX classes belong inside a character class", start)
                self.character_class(start)
            else:
                self.sync_flags(start)
                if char == "\\":
                    if pattern.startswith("Q", self.pos):
                        self.pos += 1
                        for atom in self.quoted():
                            self.emit(atom.text, atom.start, atom.end)
                    elif pattern.startswith("E", self.pos):
                        self.pos += 1
                    else:
                        body, kind = self.escape(start, False)
                        text = _character_set(body, kind == "negative set") if kind.endswith("set") else body
                        self.emit(text, start, self.pos)
                else:
                    quantifier = _QUANTIFIER.match(pattern, start) if char == "{" else None
                    if barrier and (char in "*+?" or quantifier):
                        self.fail("Quantifier has no repeatable item", start)
                    text = self.quantifier(quantifier) if quantifier else char
                    self.emit(text, start, self.pos)
        if len(self.groups) != 1:
            self.fail("Missing closing parenthesis")
        self.sync_flags(self.pos, close=True)
        for target, offset in self.references:
            exists = target <= self.capture_count if isinstance(target, int) else target in self.names
            if not exists:
                self.fail("Reference to a nonexistent capture", offset)
        return "".join(self.parts)

    def original_offset(self, error):
        if error.pos is None:
            if "look-behind" in error.msg and self.lookbehinds:
                return self.lookbehinds[0]
            return len(self.pattern)
        index = bisect_right(self.ends, error.pos)
        if index == len(self.ends):
            return len(self.pattern)
        start, end = self.origins[index]
        if error.msg.startswith(("bad character range", "min repeat greater")):
            return end - 1
        if error.msg.startswith(("bad escape", "incomplete escape", "invalid group reference")):
            return start + 1
        return start


def compile_pattern(pattern, flags):
    """Compile a PCRE2 pattern and report errors against the original source."""
    tokenizer = _Tokenizer(pattern, flags)
    translated = tokenizer.translate()
    try:
        return re.compile(translated, flags & ~re.X)
    except re.error as error:
        raise re.error(error.msg, pattern, tokenizer.original_offset(error)) from None
