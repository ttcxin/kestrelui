"""Packed bits and reusable byte substring patterns."""

import operator


class QBitArray:
    """A mutable packed bit sequence with value-copy construction."""

    def __init__(self, size=None, value=False):
        if isinstance(size, QBitArray):
            self._size, self._bits, self._null = size._size, size._bits, size._null
        else:
            self._size = 0 if size is None else operator.index(size)
            if self._size < 0:
                raise ValueError("a bit array cannot have negative size")
            self._bits = (1 << self._size) - 1 if value else 0
            self._null = size is None

    def size(self):
        """Return the number of bits."""
        return self._size

    __len__ = size

    def isEmpty(self):
        """Return whether the array contains no bits."""
        return self._size == 0

    def isNull(self):
        """Return whether the array is in its default null state."""
        return self._null

    def clear(self):
        """Clear the array to its null state."""
        self._size, self._bits, self._null = 0, 0, True

    def count(self, on=None):
        """Return the size, or count bits equal to the given value."""
        if on is None:
            return self._size
        count = self._bits.bit_count()
        return count if on else self._size - count

    def _index(self, index):
        index = operator.index(index)
        if not 0 <= index < self._size:
            raise IndexError("bit index out of range")
        return index

    def testBit(self, index):
        """Return the bit at the given index."""
        return bool(self._bits & (1 << self._index(index)))

    at = __getitem__ = testBit

    def setBit(self, index, value=True):
        """Set the bit at the given index to the chosen value."""
        mask = 1 << self._index(index)
        self._bits = (self._bits | mask) if value else (self._bits & ~mask)

    __setitem__ = setBit

    def clearBit(self, index):
        """Set the bit at the given index to zero."""
        self.setBit(index, False)

    def toggleBit(self, index):
        """Invert one bit and return its previous value."""
        mask = 1 << self._index(index)
        previous = bool(self._bits & mask)
        self._bits ^= mask
        return previous

    def resize(self, size):
        """Change the length, initializing any newly added bits to zero."""
        size = operator.index(size)
        if size < 0:
            raise ValueError("a bit array cannot have negative size")
        if size < self._size:
            self._bits &= (1 << size) - 1
        self._size, self._null = size, False

    def truncate(self, position):
        """Shorten the array if the position is below its current length."""
        if position < self._size:
            self.resize(position)

    def fill(self, value, *args):
        """Fill all bits, change the length, or fill the range [begin, end)."""
        if len(args) == 2:
            begin, end = map(operator.index, args)
            if not 0 <= begin <= end <= self._size:
                raise IndexError("bit range out of bounds")
            mask = ((1 << (end - begin)) - 1) << begin
            self._bits = self._bits | mask if value else self._bits & ~mask
            return None
        if len(args) > 2:
            raise TypeError("fill expects a value, optional size, or begin and end")
        if args and args[0] >= 0:
            self.resize(args[0])
        self._bits = (1 << self._size) - 1 if value else 0
        return True

    def swap(self, other):
        """Exchange this array's contents with another array."""
        self._size, other._size = other._size, self._size
        self._bits, other._bits = other._bits, self._bits
        self._null, other._null = other._null, self._null

    def _operate(self, other, operation):
        if not isinstance(other, QBitArray):
            return NotImplemented
        self.resize(max(self._size, other._size))
        self._bits = operation(self._bits, other._bits)
        return self

    def __and__(self, other):
        return QBitArray(self)._operate(other, operator.and_)

    def __or__(self, other):
        return QBitArray(self)._operate(other, operator.or_)

    def __xor__(self, other):
        return QBitArray(self)._operate(other, operator.xor)

    def __iand__(self, other):
        return self._operate(other, operator.and_)

    def __ior__(self, other):
        return self._operate(other, operator.or_)

    def __ixor__(self, other):
        return self._operate(other, operator.xor)

    def __invert__(self):
        result = QBitArray(self)
        result._bits ^= (1 << self._size) - 1
        return result

    def __eq__(self, other):
        if not isinstance(other, QBitArray):
            return NotImplemented
        return (self._size, self._bits) == (other._size, other._bits)


class QByteArrayMatcher:
    """Store a byte pattern for repeated searches in byte arrays."""

    def __init__(self, pattern=b"", length=None):
        if isinstance(pattern, QByteArrayMatcher):
            pattern = pattern._pattern
        self.setPattern(bytes(pattern) if length is None else bytes(pattern)[:length])

    def setPattern(self, pattern):
        """Replace the pattern with a snapshot of the given bytes."""
        self._pattern = bytes(pattern)

    def pattern(self):
        """Return a byte array containing the pattern."""
        from ._compat_bytes import _bytearray

        return _bytearray(self._pattern)

    def indexIn(self, data, *args):
        """Find the pattern, optionally limiting the byte count and start index."""
        if len(args) > 2:
            raise TypeError("indexIn expects data, optional length, and start")
        start = args[-1] if args else 0
        end = args[0] if len(args) == 2 else len(data)
        return bytes(data).find(self._pattern, max(0, start), end)
