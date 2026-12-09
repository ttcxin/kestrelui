"""Random-access devices, stream encodings and filesystem transaction tests."""

import gc
import os
from pathlib import Path
import stat
from zipfile import ZipFile

import pytest

from kiteui.QtCore import (
    QBuffer, QDir, QDirIterator, QFile, QIODevice, QLockFile, QResource, QSaveFile,
    QStorageInfo, QTemporaryDir, QTemporaryFile, QTextStream, dec, delete, endl,
    fixed, flush, hex, scientific,
)


@pytest.mark.parametrize("payload", [b"", b"a", b"a\n", b"a\nb", b"\n\nb", b"a\x00b",
                                     "α中".encode(), bytes(range(255))])
@pytest.mark.parametrize("length", [0, 1, 2, 5, 128, 500])
@pytest.mark.parametrize("file_device", [False, True])
def test_peek_then_read(tmp_path, payload, length, file_device):
    if file_device:
        target = tmp_path / "a"
        target.write_bytes(payload)
        device = QFile(target)
    else:
        device = QBuffer(bytearray(payload))
    assert device.open(QIODevice.ReadOnly)
    assert bytes(device.peek(length)) == payload[:length]
    assert device.pos() == 0
    assert device.bytesAvailable() == len(payload)
    assert bytes(device.read(length)) == payload[:length]
    assert device.pos() == min(length, len(payload))
    assert bytes(device.readAll()) == payload[length:]
    assert device.atEnd()
    device.close()


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("mode,on_missing,on_existing,final", [
    (QFile.ReadOnly, False, True, b"old"),
    (QFile.WriteOnly, True, True, b"new"),
    (QFile.ReadWrite, True, True, b"new"),
    (QFile.Append, True, True, b"oldnew"),
    (QFile.ReadWrite | QFile.Truncate, True, True, b"new"),
    (QFile.WriteOnly | QFile.NewOnly, True, False, b"old"),
    (QFile.WriteOnly | QFile.ExistingOnly, False, True, b"new"),
    (QFile.ReadWrite | QFile.ExistingOnly, False, True, b"new"),
    (QFile.ReadWrite | QFile.NewOnly | QFile.ExistingOnly, False, False, b"old"),
])
def test_file_open_modes(tmp_path, existing, mode, on_missing, on_existing, final):
    path = tmp_path / "target"
    if existing:
        path.write_bytes(b"old")
    file = QFile(path)
    expected = on_existing if existing else on_missing
    assert file.open(mode) == expected
    if expected and file.isWritable():
        assert file.write(b"new") == 3
    file.close()
    if existing:
        assert path.read_bytes() == final
    elif expected:
        assert path.read_bytes() == b"new"
    else:
        assert not path.exists()


@pytest.mark.parametrize("text", ["", "a", "é", "Åßÿ", "a\nb", "a\n\nb", "ÿ\n", "a\x00b"])
@pytest.mark.parametrize("codec", ["UTF-8", "Latin-1", "UTF-16"])
@pytest.mark.parametrize("target", ["array", "buffer", "file"])
def test_stream_codec_round_trip(tmp_path, text, codec, target):
    if target == "file":
        device = QFile(tmp_path / "stream")
        assert device.open(QIODevice.ReadWrite)
        stream = QTextStream(device)
    elif target == "buffer":
        device = QBuffer()
        assert device.open(QIODevice.ReadWrite)
        stream = QTextStream(device)
    else:
        output = bytearray()
        stream = QTextStream(output)
        device = stream.device()
    stream.setCodec(codec)
    assert (stream << text << flush) is stream
    assert stream.seek(0)
    assert stream.readAll() == text
    assert stream.atEnd()
    assert stream.seek(0)
    assert stream.readLine() == text.partition("\n")[0]
    device.close()


@pytest.mark.parametrize("alignment,expected", [
    (QTextStream.AlignLeft, "-7...."),
    (QTextStream.AlignRight, "....-7"),
    (QTextStream.AlignCenter, "..-7.."),
    (QTextStream.AlignAccountingStyle, "-....7"),
])
@pytest.mark.parametrize("pad", [".", "0", " ", "_"])
def test_stream_field_padding(alignment, expected, pad):
    output = bytearray()
    stream = QTextStream(output)
    stream.setFieldAlignment(alignment)
    stream.setFieldWidth(6)
    stream.setPadChar(pad)
    stream << -7 << endl
    assert output.decode() == expected.replace(".", pad) + "\n"


@pytest.mark.parametrize("base,expected", [(0, "35"), (2, "100011"), (3, "1022"), (8, "43"),
                                          (10, "35"), (16, "23"), (36, "z")])
@pytest.mark.parametrize("number_sign", [1, -1])
def test_stream_integer_bases(base, expected, number_sign):
    output = bytearray()
    stream = QTextStream(output)
    stream.setIntegerBase(base)
    stream << 35 * number_sign
    assert output.decode() == ("-" if number_sign < 0 else "") + expected


def test_stream_manipulator_chaining():
    output = bytearray()
    stream = QTextStream(output)
    stream.setRealNumberPrecision(2)
    stream << hex << 31 << " " << dec << 31 << " " << fixed << 1.25 << " " << scientific << 12.5 << endl
    assert output == b"1f 31 1.25 1.25e+01\n"


@pytest.mark.parametrize("device_factory", [QBuffer, QFile])
def test_text_mode_line_and_char_api(tmp_path, device_factory):
    device = device_factory(tmp_path / "text") if device_factory is QFile else device_factory()
    assert device.open(QIODevice.ReadWrite | QIODevice.Text)
    assert device.putChar(b"a")
    assert device.write(b"\nb") == 2
    assert device.seek(0)
    assert device.canReadLine()
    assert bytes(device.readLine()) == b"a\n"
    assert not device.canReadLine()
    assert device.getChar() == (True, b"b")
    device.ungetChar(b"B")
    assert bytes(device.readAll()) == b"B"
    assert not device.getChar()[0]
    device.close()
    if device_factory is QFile:
        assert (tmp_path / "text").read_bytes() == b"a" + os.linesep.encode() + b"b"


@pytest.mark.parametrize("mode", [0o000, 0o111, 0o222, 0o444, 0o640, 0o711, 0o735, 0o777])
@pytest.mark.parametrize("instance", [True, False])
@pytest.mark.skipif(os.name == "nt", reason="Windows chmod exposes only its read-only bit")
def test_permission_round_trip(tmp_path, mode, instance):
    path = tmp_path / "file"
    path.touch()
    permissions = ((mode & 0o700) << 6) | ((mode & 0o700) << 2) | ((mode & 0o70) << 1) | (mode & 7)
    if instance:
        file = QFile(path)
        assert file.setPermissions(QFile.Permission(permissions))
        assert file.permissions() == permissions
    else:
        assert QFile.setPermissions(path, QFile.Permission(permissions))
        assert QFile.permissions(path) == permissions
    assert stat.S_IMODE(path.stat().st_mode) == mode


def test_file_path_operations(tmp_path):
    path, copied, moved, linked = (tmp_path / name for name in ("Ġ", "copy", "moved", "link"))
    assert QFile.decodeName(QFile.encodeName(path)) == str(path)
    path.write_bytes(b"012345")
    file = QFile(path)
    assert file.exists()
    assert file.open(QFile.ReadWrite)
    assert file.handle() >= 0
    assert file.resize(3)
    assert file.size() == 3
    file.close()
    assert file.copy(copied)
    assert not file.copy(copied)
    assert file.rename(moved)
    assert file.fileName() == str(moved)
    assert not QFile.exists(path)
    if os.name != "nt":
        assert QFile.link(moved, linked)
        assert linked.read_bytes() == b"012"
        assert QFile.remove(linked)
    assert file.remove()
    assert copied.read_bytes() == b"012"
    assert not file.remove()
    assert file.error() == QFile.RemoveError


@pytest.mark.parametrize("existing", [True, False])
@pytest.mark.parametrize("action", ["cancel", "commit", "close", "delete"])
def test_atomic_save(tmp_path, existing, action):
    target = tmp_path / "save"
    if existing:
        target.write_bytes(b"original")
    file = QSaveFile(target)
    assert file.open(QSaveFile.WriteOnly)
    assert file.write(b"replacement") == 11
    assert target.exists() == existing
    if action == "cancel":
        file.cancelWriting()
        assert file.write(b"ignored") == -1
        assert not file.commit()
    elif action == "commit":
        assert file.commit()
    elif action == "close":
        file.close()
    else:
        delete(file)
    if action == "commit":
        assert target.read_bytes() == b"replacement"
    elif existing:
        assert target.read_bytes() == b"original"
    else:
        assert not target.exists()
    assert set(tmp_path.iterdir()) <= {target}


@pytest.mark.parametrize("kind", [QTemporaryFile, QTemporaryDir])
@pytest.mark.parametrize("suffix", ["XXXXXX.txt", "no-placeholder", "XXXXXXXXX.log"])
@pytest.mark.parametrize("auto_remove", [True, False])
def test_temporary_paths(tmp_path, kind, suffix, auto_remove):
    template = tmp_path / ("prefix-" + suffix)
    resource = kind(template)
    resource.setAutoRemove(auto_remove)
    assert resource.autoRemove() == auto_remove
    if kind is QTemporaryFile:
        assert not resource.fileName()
        assert resource.open()
        name = Path(resource.fileName())
        assert name.exists()
        assert resource.write(b"stays") == 5
        resource.close()
        assert resource.open()
        assert bytes(resource.readAll()) == b"stays"
        resource.close()
    else:
        assert resource.isValid()
        name = Path(resource.path())
        Path(resource.filePath("inside")).touch()
    assert name.parent == tmp_path
    assert name.name.startswith("prefix-")
    assert name.name.endswith(Path(suffix).suffix) if "XXXXXX" in suffix else "." in name.name
    del resource
    gc.collect()
    assert name.exists() != auto_remove


@pytest.mark.parametrize("compressed", [False, True])
@pytest.mark.parametrize("prefix", ["", "/nested", ":/deep/assets"])
def test_resources_from_directory_or_zip(tmp_path, compressed, prefix):
    from kiteui.QtGui import QColor, QIcon, QImage, QPixmap

    image = QImage(3, 2, QImage.Format_ARGB32)
    image.fill(QColor("red"))
    image_path = tmp_path / "image.png"
    assert image.save(str(image_path))
    asset = tmp_path
    if compressed:
        asset = tmp_path / "assets.zip"
        with ZipFile(asset, "w") as archive:
            archive.write(image_path, image_path.name)
    name = ":/" + "/".join(part for part in (prefix.lstrip(":/"), "image.png") if part)
    assert QResource.registerResource(asset, prefix)
    try:
        assert QFile.exists(name)
        file = QFile(name)
        assert file.open(QIODevice.ReadOnly)
        assert bytes(file.readAll()) == image_path.read_bytes()
        assert file.handle() == -1
        file.close()
        assert not file.open(QIODevice.WriteOnly)
        assert QPixmap(name).width() == 3
        assert not QIcon(name).isNull()
        assert not QFile.exists(":/../image.png")
    finally:
        assert QResource.unregisterResource(asset, prefix)
    assert not QFile.exists(name)


@pytest.mark.parametrize("recursive", [False, True])
@pytest.mark.parametrize("name_filter", ["*.txt", "*.log", "*.TXT", "*"])
@pytest.mark.parametrize("sensitive", [True, False])
def test_dir_iterator_filters(tmp_path, recursive, name_filter, sensitive):
    (tmp_path / "dir").mkdir()
    for relative in ["a.txt", "b.log", "dir/c.TXT"]:
        (tmp_path / relative).touch()
    flags = QDirIterator.Subdirectories if recursive else QDirIterator.NoIteratorFlags
    filters = QDir.Files | QDir.NoDotAndDotDot
    if sensitive:
        filters |= QDir.CaseSensitive
    iterator = QDirIterator(str(tmp_path), [name_filter], filters, flags)
    results = set()
    while iterator.hasNext():
        path = iterator.next()
        assert iterator.fileInfo().filePath() == path
        results.add(iterator.fileName())
    from fnmatch import fnmatchcase

    candidates = ["a.txt", "b.log", "c.TXT"] if recursive else ["a.txt", "b.log"]
    assert results == {name for name in candidates if fnmatchcase(
        name if sensitive else name.casefold(), name_filter if sensitive else name_filter.casefold())}
    assert iterator.next() == ""


def test_symlink_cycle_is_finite(tmp_path):
    if os.name == "nt":
        pytest.skip("requires symlink privileges")
    (tmp_path / "root.txt").touch()
    (tmp_path / "loop").symlink_to(tmp_path, target_is_directory=True)
    iterator = QDirIterator(tmp_path, ["*.txt"], QDir.Files,
                            QDirIterator.Subdirectories | QDirIterator.FollowSymlinks)
    assert iterator.hasNext()
    assert iterator.next().endswith("/root.txt")
    assert not iterator.hasNext()


def test_storage_reports_real_capacity(tmp_path):
    volume = QStorageInfo(tmp_path)
    assert volume.isValid() and volume.isReady()
    assert volume.rootPath() and volume.displayName()
    assert volume.bytesTotal() >= volume.bytesFree() >= volume.bytesAvailable() >= 0
    assert QStorageInfo.root().isRoot()
    assert volume.rootPath() in {item.rootPath() for item in QStorageInfo.mountedVolumes()}
    assert not QStorageInfo(tmp_path / "missing").isValid()


def test_lock_conflict_timeout_and_cleanup(tmp_path):
    lock_path = tmp_path / "lock"
    first, second = QLockFile(lock_path), QLockFile(lock_path)
    assert first.lock()
    assert not second.tryLock(10)
    assert second.error() == second.LockFailedError
    ok, pid, host, _ = second.getLockInfo()
    assert ok and pid == os.getpid() and host
    assert not first.removeStaleLockFile()
    first.unlock()
    assert second.tryLock()
    second.unlock()
    assert not lock_path.exists()


def test_stale_lock_age(tmp_path):
    lock_path = tmp_path / "lock"
    lock_path.write_text("99999999\nother\nremote-host\n")
    os.utime(lock_path, (1, 1))
    lock = QLockFile(lock_path)
    lock.setStaleLockTime(0)
    assert not lock.tryLock()
    lock.setStaleLockTime(1)
    assert lock.tryLock()
    lock.unlock()


def test_buffer_coalesces_write_signals(app):
    data = bytearray()
    buffer = QBuffer(data)
    calls = []
    buffer.bytesWritten.connect(lambda count: calls.append(("bytesWritten", count)))
    buffer.readyRead.connect(lambda: calls.append(("readyRead",)))
    assert buffer.open(QBuffer.ReadWrite)
    buffer.write(b"a")
    buffer.write(b"bc")
    assert calls == []
    app.processEvents()
    assert calls == [("bytesWritten", 3), ("readyRead",)]
    assert data == b"abc"


def test_temporary_file_destruction_while_open(tmp_path):
    file = QTemporaryFile(tmp_path / "file.XXXXXX")
    assert file.open()
    path = Path(file.fileName())
    assert path.exists()
    del file
    gc.collect()
    assert not path.exists()


def test_windows_text_positions_follow_raw_file_offsets(tmp_path, monkeypatch):
    from kiteui.core import iodevice

    monkeypatch.setattr(iodevice, "_WINDOWS_NEWLINES", True)
    file = QFile(tmp_path / "text")
    assert file.open(QIODevice.ReadWrite | QIODevice.Text)
    assert file.write(b"a\nb\n") == 4
    assert file.size() == 6
    assert file.seek(0)
    assert bytes(file.peek(3)) == b"a\nb"
    assert file.pos() == 0
    assert bytes(file.readLine()) == b"a\n"
    assert file.pos() == 3
    assert bytes(file.read(1)) == b"b"
    assert file.pos() == 4
    assert bytes(file.readAll()) == b"\n"
    assert file.pos() == 6
    file.close()


def test_byte_array_provider_is_shared_by_devices_and_process(monkeypatch):
    from kiteui import core
    from kiteui.QtCore import QProcess

    class ByteArray(bytes):
        pass

    monkeypatch.setattr(core, "QByteArray", ByteArray, raising=False)
    assert isinstance(QBuffer().data(), ByteArray)
    assert isinstance(QBuffer().readAll(), ByteArray)
    assert isinstance(QProcess().readAllStandardOutput(), ByteArray)
    assert isinstance(QFile.encodeName("name"), ByteArray)


def test_text_stream_writes_qbytearray_like_storage():
    class Array:
        """A mutable byte array exposing index/length replacement."""

        def __init__(self):
            self.value = b""

        def __len__(self):
            return len(self.value)

        def __getitem__(self, index):
            return self.value[index]

        def replace(self, index, length, data):
            self.value = self.value[:index] + data + self.value[index + length:]

    backing = Array()
    stream = QTextStream(backing)
    stream << "catalog" << endl
    assert backing.value == b"catalog\n"
    assert stream.seek(0)
    assert stream.readAll() == "catalog\n"
