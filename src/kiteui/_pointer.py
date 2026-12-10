"""SIP-style byte buffers for pixel and geometry interoperability."""

import ctypes
import operator

import numpy as np


class voidptr(np.ndarray):
    """Expose a contiguous Python buffer or borrow an explicitly sized address."""

    def __new__(cls, source=None, size=-1, writeable=-1):
        size = operator.index(size)
        if size < -1:
            raise ValueError("invalid pointer size")
        if source is None or isinstance(source, int):
            address = source or 0
            if address < 0 or address > ctypes.c_size_t(-1).value:
                raise OverflowError("address is outside the native pointer range")
            if size > 0 and not address:
                raise ValueError("a null pointer cannot expose bytes")
            storage = (ctypes.c_ubyte * size).from_address(address) if size > 0 else b""
            view = np.frombuffer(storage, dtype=np.uint8)
        else:
            view = np.frombuffer(source, dtype=np.uint8, count=size)
            address = int(source) if isinstance(source, cls) else view.ctypes.data
        result = view.view(cls)
        result._address = address
        if writeable == 0:
            result.setflags(write=False)
        return result

    def __array_finalize__(self, source):
        self._address = getattr(source, "_address", None)

    def __int__(self):
        """Return the native address for use by a borrowing consumer."""
        return self.ctypes.data if self.size or self._address is None else self._address

    def __bool__(self):
        """Return whether this pointer is non-null."""
        return bool(int(self))

    def asstring(self, size=-1):
        """Copy up to the specified number of exposed bytes."""
        return self.tobytes() if size == -1 else self[:size].tobytes()

    def getsize(self):
        """Return the number of bytes exposed by the pointer."""
        return self.nbytes

    def setsize(self, size):
        """Validate the size of this bounded view."""
        if operator.index(size) != self.nbytes:
            raise ValueError("a bounded pointer view cannot change size")

    def getwriteable(self):
        """Return whether the underlying buffer allows writes."""
        return self.flags.writeable


class _ConstImageBytes(voidptr):
    """A read-only pixel view with whole-buffer comparisons."""

    @property
    def readonly(self):
        return not self.getwriteable()

    def __eq__(self, other):
        return memoryview(self) == other

    def __ne__(self, other):
        return not self == other
