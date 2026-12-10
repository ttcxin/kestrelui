"""Paragraph storage, sparse format ranges and document position indexing."""

from dataclasses import dataclass, replace
from itertools import accumulate

from .textformat import QTextBlockFormat, QTextCharFormat


@dataclass(frozen=True, slots=True)
class Run:
    start: int
    end: int
    format: QTextCharFormat


_EMPTY_CHAR = QTextCharFormat()
_EMPTY_BLOCK = QTextBlockFormat()
LIST_KIND = QTextBlockFormat.UserProperty + 1
LIST_NUMBER = LIST_KIND + 1
PREFORMATTED = LIST_NUMBER + 1
INLINE_CODE = PREFORMATTED + 1
BLOCK_ANCHOR = INLINE_CODE + 1


@dataclass(frozen=True, slots=True)
class Paragraph:
    text: str = ""
    runs: tuple = ()
    format: QTextBlockFormat | None = None
    char_format: QTextCharFormat | None = None
    path: tuple = ()
    listing: object = None

    def block_format(self):
        return _EMPTY_BLOCK if self.format is None else self.format

    def initial_format(self):
        return _EMPTY_CHAR if self.char_format is None else self.char_format


class BlockRecord:
    __slots__ = ("number", "data", "state", "user_data", "visible", "highlight", "revision", "line_count")

    def __init__(self, number, data):
        self.number = number
        self.data = data
        self.state = -1
        self.user_data = None
        self.visible = True
        self.highlight = ()
        self.revision = 0
        self.line_count = None


class Positions:
    """Prefix sums with logarithmic length updates and position lookup."""

    def __init__(self, records):
        totals = [0, *accumulate(len(record.data.text) + 1 for record in records)]
        self.tree = [0, *(totals[i] - totals[i - (i & -i)] for i in range(1, len(totals)))]
        self.total = totals[-1]
        self._last_start = totals[-2] if records else 0

    def shift(self, index, delta):
        self.total += delta
        index += 1
        if index < len(self.tree) - 1:
            self._last_start += delta
        while index < len(self.tree):
            self.tree[index] += delta
            index += index & -index

    def start(self, index):
        total = 0
        while index:
            total += self.tree[index]
            index -= index & -index
        return total

    def locate(self, position):
        tree = self.tree
        if self._last_start <= position < self.total:
            return len(tree) - 2, position - self._last_start
        index = 0
        step = 1 << (len(tree).bit_length() - 1)
        while step:
            candidate = index + step
            if candidate < len(tree) and tree[candidate] <= position:
                index = candidate
                position -= tree[index]
            step >>= 1
        return index, position


def normalized(text):
    return str(text).replace("\r\n", "\n").replace("\r", "\n").replace("\u2029", "\n")


def plain_paragraphs(text, fmt=None):
    text = normalized(text)
    if fmt is None or not fmt.propertyCount():
        return tuple(map(Paragraph, text.split("\n")))
    return tuple(Paragraph(line, (Run(0, len(line), fmt),) if line else ()) for line in text.split("\n"))


def coalesce(runs):
    result = []
    for run in runs:
        if run.start >= run.end or not run.format.propertyCount():
            continue
        if result and result[-1].end == run.start and result[-1].format == run.format:
            result[-1] = replace(result[-1], end=run.end)
        else:
            result.append(run)
    return tuple(result)


def slice_runs(runs, start, end, offset=0):
    for run in runs:
        if run.end > start and run.start < end:
            yield Run(max(start, run.start) - start + offset, min(end, run.end) - start + offset, run.format)


def full_runs(data):
    end = 0
    for run in data.runs:
        if run.start > end:
            yield Run(end, run.start, _EMPTY_CHAR)
        yield run
        end = run.end
    if end < len(data.text):
        yield Run(end, len(data.text), _EMPTY_CHAR)


def at_format(data, index):
    for run in data.runs:
        if run.start <= index < run.end:
            return run.format
    return data.initial_format() if index < 0 or not data.text else _EMPTY_CHAR
