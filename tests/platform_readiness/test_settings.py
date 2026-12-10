"""Exercise native settings through a strict winreg double and real plist files."""

from dataclasses import dataclass
from datetime import date, datetime, time, timezone
import json
import plistlib
import sys
import ntpath
from types import SimpleNamespace

import pytest

from kestrelui.QtCore import (QBitArray, QByteArray, QCoreApplication, QDate, QDateTime, QPoint, QPointF, QRect,
                           QRectF, QSettings, QSize, QSizeF, QTime, QUrl, Qt)
from kestrelui.core import settings


@dataclass
class RegistryKey:
    hive: str
    path: str

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class FakeWinreg:
    """Keep registry paths and names case-insensitive and enforce missing-key errors."""

    HKEY_CURRENT_USER = "HKCU"
    HKEY_LOCAL_MACHINE = "HKLM"
    KEY_WRITE = 0x20006
    KEY_SET_VALUE = 2
    REG_SZ, REG_DWORD, REG_QWORD, REG_BINARY = 1, 4, 11, 3

    def __init__(self):
        self.keys = {(hive, "software"): {} for hive in (self.HKEY_CURRENT_USER, self.HKEY_LOCAL_MACHINE)}
        self.block_writes = False

    @staticmethod
    def _resolve(parent, path):
        if isinstance(parent, RegistryKey):
            return parent.hive, (parent.path + "\\" + path).casefold()
        return parent, path.casefold()

    def OpenKey(self, parent, path, reserved=0, access=0):
        hive, name = self._resolve(parent, path)
        if (hive, name) not in self.keys:
            raise FileNotFoundError(path)
        if self.block_writes and access:
            raise PermissionError(path)
        return RegistryKey(hive, name)

    def CreateKeyEx(self, parent, path, reserved=0, access=0):
        hive, name = self._resolve(parent, path)
        if self.block_writes:
            raise PermissionError(path)
        parts = name.split("\\")
        for depth in range(1, len(parts) + 1):
            self.keys.setdefault((hive, "\\".join(parts[:depth])), {})
        return RegistryKey(hive, name)

    @staticmethod
    def _item(entries, index):
        try:
            return entries[index]
        except IndexError:
            error = OSError("No more data is available")
            error.winerror = 259
            raise error from None

    def EnumKey(self, handle, index):
        prefix = handle.path + "\\"
        entries = [name[len(prefix):] for hive, name in self.keys
                   if hive == handle.hive and name.startswith(prefix) and "\\" not in name[len(prefix):]]
        return self._item(entries, index)

    def EnumValue(self, handle, index):
        return self._item(list(self.keys[handle.hive, handle.path].values()), index)

    def SetValueEx(self, handle, name, reserved, kind, value):
        self.keys[handle.hive, handle.path][name.casefold()] = name, value, kind

    def DeleteValue(self, handle, name):
        try:
            del self.keys[handle.hive, handle.path][name.casefold()]
        except KeyError:
            raise FileNotFoundError(name) from None


@pytest.fixture(params=["win32", "darwin", "linux"])
def native(request, monkeypatch, tmp_path):
    platform = request.param
    registry = FakeWinreg()
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(settings, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(settings, "_config_dir", lambda system=False: tmp_path / ("system" if system else "user"))
    monkeypatch.setattr(QSettings, "_paths", {})
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

    def create(scope=QSettings.UserScope):
        return QSettings(QSettings.NativeFormat, scope, "kestrel.example", "sample")

    return platform, registry, create


VALUES = [
    None, False, True, -2, 0, 1, 0xFFFFFFFF, 0x100000000, 2**63 + 1, -2**63,
    1.125, -7.875, "", "hello", "a\r\nb", "  spaced  ", "日本語", "a\0b", "@Json(1)",
    ntpath.join("C:\\", "Users", "Ada", "文件"), r"\\server\share\settings", "/Applications/Kestrel.app/Contents/Info.plist",
    b"", b"\x00\xff", QByteArray(b"kestrel"), bytearray(b"\x00key"),
    [], (), {}, [1, "one", False, None], ("a", 2, b"c"), {"payload": b"important"},
    {"@KestrelType": "tuple", "data": ["ordinary dictionary", 10]},
    {"some": {"nesting": [[], False, None]}}, ["é", ["é", [QByteArray(b"ok")]]],
    2**88, -2**88, date(2024, 2, 29), time(22, 4, 15, 1876),
    datetime(2024, 2, 29, 22, 3, tzinfo=timezone.utc), QDate(2024, 2, 29), QTime(22, 1, 2, 3),
    QDateTime(QDate(2024, 2, 29), QTime(10, 1), Qt.UTC),
    QBitArray(5, True), QPoint(3, 4), QPointF(-1.5, 2.5), QSize(20, 25), QSizeF(20.4, 25.6),
    QRect(3, 4, 20, 25), QRectF(3.5, 4.8, 20.4, 25.6), QUrl("https://example.test/a%20b"),
]


@pytest.mark.parametrize("value", VALUES)
def test_native_roundtrip(native, value):
    platform, registry, create = native
    store = create()
    store.beginGroup("outer")
    store.beginWriteArray("jobs")
    store.setArrayIndex(0)
    store.setValue("payload", value)
    store.setArrayIndex(2)
    store.setValue("payload", [value])
    store.endArray()
    store.endGroup()
    assert store.isWritable()
    store.sync()
    assert store.status() == QSettings.NoError
    saved = create()
    saved.beginGroup("outer")
    assert saved.beginReadArray("jobs") == 3
    saved.setArrayIndex(0)
    assert saved.contains("payload")
    assert type(saved.value("payload")) is type(value)
    assert saved.value("payload") == value
    saved.setArrayIndex(2)
    assert saved.value("payload") == [value]
    saved.endArray()
    assert saved.childGroups() == ["jobs"]


@pytest.mark.parametrize("scope", [QSettings.UserScope, QSettings.SystemScope])
def test_native_representation(native, scope):
    platform, registry, create = native
    store = create(scope)
    store.setValue("message", "hello")
    store.setValue("network/port", 12345)
    store.sync()
    if platform == "win32":
        hive_name = "HKEY_CURRENT_USER" if scope == QSettings.UserScope else "HKEY_LOCAL_MACHINE"
        assert store.fileName() == hive_name + r"\Software\kestrel.example\sample"
        base = r"software\kestrel.example\sample"
        hive = getattr(registry, hive_name)
        assert registry.keys[hive, base]["message"] == ("message", "hello", registry.REG_SZ)
        assert registry.keys[hive, base + r"\network"]["port"] == ("port", 12345, registry.REG_DWORD)
        assert QSettings(store.fileName(), QSettings.NativeFormat).value("NETWORK/PORT") == 12345
    elif platform == "darwin":
        assert store.fileName().endswith("/example.kestrel.sample.plist")
        with open(store.fileName(), "rb") as file:
            assert plistlib.load(file) == {"message": "hello", "network/port": 12345}
    else:
        assert store.fileName().endswith("/kestrel.example/sample.conf")
        with open(store.fileName(), encoding="utf-8") as file:
            assert file.read() == "[General]\nmessage=hello\n\n[network]\nport=@Json(12345)\n"


@pytest.mark.parametrize("value", [None, "original", {"old": [1]}, ["日本語"]])
def test_native_reads_legacy_and_clear_does_not_restore_it(native, tmp_path, value):
    _, _, create = native
    legacy = tmp_path / "user" / "kestrel.example" / "sample.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text(json.dumps({"legacy": value}), encoding="utf-8")
    store = create()
    assert store.contains("legacy")
    assert store.value("legacy") == value
    store.clear()
    store.sync()
    assert store.status() == QSettings.NoError
    assert create().allKeys() == []
    assert json.loads(legacy.read_text(encoding="utf-8")) == {"legacy": value}


def test_sync_merges_other_instances_and_removes_one_group(native):
    _, _, create = native
    first, second = create(), create()
    first.setValue("general", 123)
    first.setValue("general/child", "hello")
    first.sync()
    second.setValue("unrelated", 45)
    second.sync()
    assert create().allKeys() == ["general", "general/child", "unrelated"]
    first.remove("general")
    first.sync()
    assert create().allKeys() == ["unrelated"]


@pytest.mark.parametrize("key", ["General/Child", r"GROUP\CHILD", "first name", ".", "DEFAULT"])
def test_registry_lookup_is_case_insensitive(native, key, monkeypatch):
    _, registry, create = native
    monkeypatch.setattr(settings, "sys", SimpleNamespace(platform="win32"))
    store = create()
    store.setValue(key, "kept")
    store.sync()
    saved = create()
    assert saved.value(key.lower().replace("\\", "/")) == "kept"
    if key in (".", "DEFAULT"):
        assert saved.value(".") == saved.value("default") == "kept"


def test_registry_failed_sync_retries_pending_values(native, monkeypatch):
    _, registry, create = native
    monkeypatch.setattr(settings, "sys", SimpleNamespace(platform="win32"))
    store = create()
    store.setValue("setting", 5)
    registry.block_writes = True
    assert not store.isWritable()
    store.sync()
    assert store.status() == QSettings.AccessError
    registry.block_writes = False
    assert create().allKeys() == []
    store.sync()
    assert create().value("setting") == 5


def test_mac_application_domain_selects_plist(native, monkeypatch):
    monkeypatch.setattr(settings, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(QCoreApplication, "_organization", "Example")
    monkeypatch.setattr(QCoreApplication, "_organization_domain", "kestrel.example.org")
    monkeypatch.setattr(QCoreApplication, "_name", "Preferences")
    store = QSettings(QSettings.UserScope)
    store.setValue("received", True)
    store.sync()
    assert store.fileName().endswith("/org.example.kestrel.Preferences.plist")
    assert QSettings().value("received") is True
