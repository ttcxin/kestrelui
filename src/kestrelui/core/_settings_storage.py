"""Typed value encoding and Win32 registry storage for QSettings."""

from base64 import b64decode, b64encode
from contextlib import suppress
from datetime import date, datetime, time
import json

from .bitarray import QBitArray
from .bytearray import QByteArray
from .datetime import QDate, QDateTime, QTime
from .geometry import QPoint, QPointF, QRect, QRectF, QSize, QSizeF
from .url import QUrl

_TAG = "@KestrelType"
_PYTHON_DATES = {kind.__name__: kind for kind in (date, datetime, time)}
_STREAM_TYPES = (QDate, QDateTime, QTime, QBitArray, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, QUrl)


def encode(value):
    """Encode values that have no direct JSON representation."""
    if isinstance(value, (QByteArray, bytes, bytearray)):
        return {_TAG: type(value).__name__, "data": b64encode(bytes(value)).decode("ascii")}
    if type(value) in _PYTHON_DATES.values():
        return {_TAG: type(value).__name__, "data": value.isoformat()}
    if type(value) is int and not -(2 ** 63) <= value < 2 ** 64:
        return {_TAG: "int", "data": str(value)}
    if isinstance(value, _STREAM_TYPES):
        from .datastream import QDataStream
        from .iodevice import QIODevice

        data = QByteArray()
        stream = QDataStream(data, QIODevice.WriteOnly)
        stream.writeQVariant(value)
        if stream.status() != QDataStream.Ok:
            raise ValueError("Could not encode settings value")
        return {_TAG: "variant", "data": b64encode(bytes(data)).decode("ascii")}
    if isinstance(value, list):
        return [encode(item) for item in value]
    if isinstance(value, tuple):
        return {_TAG: "tuple", "data": [encode(item) for item in value]}
    if isinstance(value, dict):
        items = {key: encode(item) for key, item in value.items()}
        return {_TAG: "dict", "data": items} if _TAG in items else items
    return value


def decode(value):
    """Restore typed settings values, including nested containers."""
    if isinstance(value, list):
        return [decode(item) for item in value]
    if isinstance(value, dict):
        kind = value.get(_TAG)
        if isinstance(kind, str) and value.keys() == {_TAG, "data"}:
            data = value["data"]
            if kind == "dict":
                return {key: decode(item) for key, item in data.items()}
            if kind == "tuple":
                return tuple(decode(item) for item in data)
            if kind in _PYTHON_DATES:
                return _PYTHON_DATES[kind].fromisoformat(data)
            if kind == "int":
                return int(data)
            if kind == "variant":
                from .datastream import QDataStream

                stream = QDataStream(QByteArray(b64decode(data, validate=True)))
                item = stream.readQVariant()
                if stream.status() != QDataStream.Ok or not isinstance(item, _STREAM_TYPES):
                    raise ValueError("Invalid settings value")
                return item
            factory = {"QByteArray": QByteArray, "bytes": bytes, "bytearray": bytearray}.get(kind)
            if factory:
                return factory(b64decode(data, validate=True))
        return {key: decode(item) for key, item in value.items()}
    return value


_PREFIX = b"KestrelUI settings\x00"


class RegistrySettings:
    """A registry tree with one value per setting and subkeys for groups."""

    def __init__(self, module, hive, path):
        self.module = module
        self.hive = getattr(module, hive)
        self.path = path
        self.name = hive + "\\" + path

    @staticmethod
    def _entries(enum, handle):
        index = 0
        while True:
            try:
                yield enum(handle, index)
            except OSError as error:
                if getattr(error, "winerror", None) != 259:  # ERROR_NO_MORE_ITEMS
                    raise
                return
            index += 1

    def _read_tree(self, handle, prefix, result):
        reg = self.module
        for name, value, kind in self._entries(reg.EnumValue, handle):
            if "/" in name or "\\" in name:
                continue
            key = prefix + (name or "Default")
            if kind == reg.REG_BINARY and value.startswith(_PREFIX):
                value = decode(json.loads(value[len(_PREFIX):]))
            result[key.casefold()] = value
        for child in self._entries(reg.EnumKey, handle):
            if "/" not in child:
                with reg.OpenKey(handle, child) as group:
                    self._read_tree(group, prefix + child + "/", result)

    def read(self):
        """Read a snapshot of settings under this key."""
        values = {}
        try:
            handle = self.module.OpenKey(self.hive, self.path)
        except FileNotFoundError:
            return None
        with handle:
            self._read_tree(handle, "", values)
        return values

    def is_writable(self):
        """Check write access on this key or its nearest existing parent."""
        reg = self.module
        path = self.path
        while path:
            try:
                with reg.OpenKey(self.hive, path, 0, reg.KEY_WRITE):
                    return True
            except FileNotFoundError:
                path = path.rpartition("\\")[0]
            except OSError:
                return False
        return False

    def write(self, values, previous):
        """Apply changes while preserving unrelated registry values."""
        reg = self.module
        changes = {}
        for key, value in values.items():
            if isinstance(value, str) and "\0" not in value:
                changes[key] = (reg.REG_SZ, value)
            elif type(value) is int and 0 <= value <= 0xFFFFFFFF:
                changes[key] = (reg.REG_DWORD, value)
            elif type(value) is int and 0 <= value <= 0xFFFFFFFFFFFFFFFF:
                changes[key] = (reg.REG_QWORD, value)
            else:
                changes[key] = (reg.REG_BINARY, _PREFIX + json.dumps(encode(value)).encode("utf-8"))

        def split(key):
            group, _, name = key.rpartition("/")
            path = self.path + "\\" + group.replace("/", "\\") if group else self.path
            return path, "" if name == "default" else name

        if not previous and not values:
            with reg.CreateKeyEx(self.hive, self.path, 0, reg.KEY_SET_VALUE):
                return
        for key, (kind, value) in changes.items():
            if key in previous and type(values[key]) is type(previous[key]) and values[key] == previous[key]:
                continue
            path, name = split(key)
            with reg.CreateKeyEx(self.hive, path, 0, reg.KEY_SET_VALUE) as handle:
                reg.SetValueEx(handle, name, 0, kind, value)
        for key in previous.keys() - values.keys():
            path, name = split(key)
            with suppress(FileNotFoundError), reg.OpenKey(self.hive, path, 0, reg.KEY_SET_VALUE) as handle:
                reg.DeleteValue(handle, name)
