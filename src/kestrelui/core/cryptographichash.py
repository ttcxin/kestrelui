"""Incremental digest and HMAC values with a standard-library backend."""

import hashlib
import hmac
from enum import IntEnum
from functools import partial

from ._compat_bytes import _bytearray
from .iodevice import QIODevice

_MASK = (1 << 64) - 1
_ROTATIONS = (0, 1, 62, 28, 27, 36, 44, 6, 55, 20, 3, 10, 43, 25, 39,
              41, 45, 15, 21, 8, 18, 2, 61, 56, 14)
_ROUND_CONSTANTS = (
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
)


def _rotate(value, bits):
    return ((value << bits) | (value >> (64 - bits))) & _MASK


def _keccak_f(state):
    for constant in _ROUND_CONSTANTS:
        columns = [state[x] ^ state[x + 5] ^ state[x + 10] ^ state[x + 15] ^ state[x + 20]
                   for x in range(5)]
        delta = [columns[(x - 1) % 5] ^ _rotate(columns[(x + 1) % 5], 1) for x in range(5)]
        lanes = [0] * 25
        for index, rotation in enumerate(_ROTATIONS):
            y, x = divmod(index, 5)
            lanes[y + 5 * ((2 * x + 3 * y) % 5)] = _rotate(state[index] ^ delta[x], rotation)
        for row in range(0, 25, 5):
            for x in range(5):
                state[row + x] = lanes[row + x] ^ (~lanes[row + (x + 1) % 5] & lanes[row + (x + 2) % 5])
        state[0] ^= constant


class _Keccak:
    def __init__(self, data=b"", *, size):
        self.digest_size = size
        self.block_size = 200 - 2 * size
        self.name = f"keccak_{size * 8}"
        self._state = [0] * 25
        self._tail = b""
        self.update(data)

    def _absorb(self, block):
        for offset in range(0, self.block_size, 8):
            self._state[offset // 8] ^= int.from_bytes(block[offset:offset + 8], "little")
        _keccak_f(self._state)

    def update(self, data):
        data = self._tail + bytes(data)
        full = len(data) - len(data) % self.block_size
        for offset in range(0, full, self.block_size):
            self._absorb(data[offset:offset + self.block_size])
        self._tail = data[full:]

    def copy(self):
        result = _Keccak(size=self.digest_size)
        result._state = self._state.copy()
        result._tail = self._tail
        return result

    def digest(self):
        snapshot = self.copy()
        block = bytearray(self.block_size)
        block[:len(self._tail)] = self._tail
        block[len(self._tail)] = 0x01
        block[-1] |= 0x80
        snapshot._absorb(block)
        return b"".join(lane.to_bytes(8, "little") for lane in snapshot._state)[:self.digest_size]


class QCryptographicHash:
    """Compute reusable, incremental cryptographic digests."""

    class Algorithm(IntEnum):
        """Qt identifiers for available digest algorithms."""

        Md4 = 0
        Md5 = 1
        Sha1 = 2
        Sha224 = 3
        Sha256 = 4
        Sha384 = 5
        Sha512 = 6
        Keccak_224 = 7
        Keccak_256 = 8
        Keccak_384 = 9
        Keccak_512 = 10
        Sha3_224 = RealSha3_224 = 11
        Sha3_256 = RealSha3_256 = 12
        Sha3_384 = RealSha3_384 = 13
        Sha3_512 = RealSha3_512 = 14
        Blake2b_160 = 15
        Blake2b_256 = 16
        Blake2b_384 = 17
        Blake2b_512 = 18
        Blake2s_128 = 19
        Blake2s_160 = 20
        Blake2s_224 = 21
        Blake2s_256 = 22

    locals().update(Algorithm.__members__)

    def __init__(self, method):
        self._factory = _digest_factory(method)
        self.reset()

    def reset(self):
        """Discard data added since construction or the previous reset."""
        self._digest = self._factory()

    def addData(self, data, length=None):
        """Add bytes or consume a readable QIODevice from its current position."""
        return _add_data(self._digest, data, length)

    def result(self):
        """Return a digest snapshot without consuming the hash state."""
        return _bytearray(self._digest.digest())

    @staticmethod
    def hash(data, method):
        """Hash a complete byte array in one operation."""
        return _bytearray(_digest_factory(method)(bytes(data)).digest())

    @staticmethod
    def hashLength(method):
        """Return the digest length in bytes for the given algorithm."""
        algorithm = QCryptographicHash.Algorithm(method)
        return 16 if algorithm == algorithm.Md4 else _digest_factory(algorithm)().digest_size


def _digest_factory(method):
    name = QCryptographicHash.Algorithm(method).name.lower()
    if name == "md4":
        raise ValueError("MD4 is unsupported")
    if name.startswith("keccak_"):
        return partial(_Keccak, size=int(name.split("_")[1]) // 8)
    if name.startswith("blake2"):
        kind, bits = name.split("_")
        return partial(getattr(hashlib, kind), digest_size=int(bits) // 8)
    return getattr(hashlib, name)


def _add_data(digest, data, length):
    if isinstance(data, QIODevice):
        if not data.isReadable():
            return False
        while not data.atEnd():
            chunk = bytes(data.read(65536))
            if not chunk:
                return data.atEnd()
            digest.update(chunk)
        return True
    chunk = bytes(data)
    digest.update(chunk if length is None else chunk[:length])
    return None


class QMessageAuthenticationCode:
    """Compute and incrementally update an HMAC with the selected hash."""

    def __init__(self, method, key=b""):
        self._factory = _digest_factory(method)
        self.setKey(key)

    def setKey(self, key):
        """Set the key and discard the accumulated message."""
        self._key = bytes(key)
        self.reset()

    def reset(self):
        """Start a new message with the current key."""
        self._digest = hmac.new(self._key, digestmod=self._factory)

    def addData(self, data, length=None):
        """Add bytes or consume data from a readable QIODevice."""
        return _add_data(self._digest, data, length)

    def result(self):
        """Return the authentication code for the current message."""
        return _bytearray(self._digest.digest())

    @staticmethod
    def hash(message, key, method):
        """Return the HMAC of a complete message."""
        return _bytearray(hmac.new(bytes(key), bytes(message), _digest_factory(method)).digest())
