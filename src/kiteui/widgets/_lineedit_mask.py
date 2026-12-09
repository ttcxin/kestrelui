"""Parsed input-mask slots and fixed-position editing."""

from dataclasses import dataclass
from string import hexdigits


def _matches(code, char):
    if code in "Aa":
        return char.isalpha()
    if code in "Nn":
        return char.isalnum()
    if code in "Xx":
        return char.isprintable()
    if code in "Hh":
        return char in hexdigits
    if code in "Bb":
        return char in "01"
    if code in "Dd":
        return char.isdecimal() and int(char) != 0
    return char.isdecimal() or code == "#" and char in "+-"


@dataclass(frozen=True)
class _Slot:
    code: str
    literal: bool
    case: str


class InputMask:
    """Represent literal separators and optional or required character slots."""

    def __init__(self, source):
        self.blank = " "
        self.slots = []
        escaped = False
        case = ""
        for index, char in enumerate(source):
            if not escaped and char == ";":
                self.blank = source[index + 1:index + 2] or " "
                break
            if not escaped and char == "\\":
                escaped = True
                continue
            if not escaped and char in "><!":
                case = char if char != "!" else ""
                continue
            self.slots.append(_Slot(char, escaped or char not in "90AaNnXxHhBbDd#", case))
            escaped = False
        if escaped:
            self.slots.append(_Slot("\\", True, ""))

    def empty(self):
        """Build the untouched display buffer."""
        return "".join(slot.code if slot.literal else self.blank for slot in self.slots)

    def strip(self, buffer):
        """Remove blank slots while keeping literal separators."""
        return "".join(char for char, slot in zip(buffer, self.slots)
                       if slot.literal or char != self.blank)

    def acceptable(self, buffer):
        """Check that all required positions contain input."""
        return all(slot.literal or slot.code in "0anxhbd#" or char != self.blank
                   for char, slot in zip(buffer, self.slots))

    def next(self, index):
        """Find the next editable position at or after the index."""
        while index < len(self.slots) and self.slots[index].literal:
            index += 1
        return index

    def previous(self, index):
        """Find the editable position before the index."""
        index -= 1
        while index >= 0 and self.slots[index].literal:
            index -= 1
        return max(0, index)

    def replace(self, buffer, start, end, text):
        """Apply an edit to fixed positions and report rejected input."""
        result = list(buffer)
        for i in range(start, end):
            if not self.slots[i].literal:
                result[i] = self.blank
        index = start
        rejected = False
        for char in text:
            pos = index
            while pos < len(self.slots):
                slot = self.slots[pos]
                if slot.literal and char == slot.code:
                    break
                if not slot.literal and (char == self.blank or _matches(slot.code, char)):
                    break
                pos += 1
            if pos == len(self.slots):
                rejected = True
                continue
            index = pos + 1
            if not slot.literal:
                mapped = char.upper() if slot.case == ">" else char.lower() if slot.case == "<" else char
                result[pos] = mapped if len(mapped) == 1 else char
        return "".join(result), self.next(index), rejected
