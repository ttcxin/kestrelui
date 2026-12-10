"""Persistence contracts and filesystem helper behavior."""

import os
import shutil
import sys
from pathlib import Path

import pytest

from kestrelui.core import QCoreApplication, QDateTime, QDir, QFileInfo, QSettings, QStandardPaths


FORMATS = (QSettings.NativeFormat, QSettings.IniFormat)


@pytest.fixture(autouse=True)
def config(monkeypatch, tmp_path):
    """Apply isolated configuration metadata and format defaults."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "config"))
    monkeypatch.setattr(QCoreApplication, "_organization", "Kestrel Tests")
    monkeypatch.setattr(QCoreApplication, "_name", "Preferences")
    monkeypatch.setattr(QSettings, "_paths", {})
    monkeypatch.setattr(QSettings, "_default_format", QSettings.NativeFormat)
    for format in FORMATS:
        QSettings.setPath(format, QSettings.UserScope, tmp_path / "config")


@pytest.mark.parametrize("format", FORMATS)
@pytest.mark.parametrize("constructor", ("file", "organization", "scope", "app-defaults"))
@pytest.mark.parametrize("value", (
    -17, 0, 2**62, 3.125, -1.5, True, False, "", "true", "hello world",
    "  edge spaces  ", "line 1\nline 2\t#;=[]", "@Json([1])", "日本語", "space , percent %",
    [], ["first", "second"], ["one", 2, True, None], None,
))
def test_roundtrip(tmp_path, format, constructor, value):
    QSettings.setDefaultFormat(format)
    constructors = {
        "file": lambda: QSettings(tmp_path / "explicit", format),
        "organization": lambda: QSettings("Kestrel Tests", application="Preferences"),
        "scope": lambda: QSettings(format, QSettings.UserScope, "Kestrel Tests", "Preferences"),
        "app-defaults": QSettings,
    }
    make = constructors[constructor]
    settings = make()
    settings.beginGroup("région/General")
    key = "special key #;=[] % / child"
    settings.setValue(key, value)
    assert settings.isWritable()
    settings.sync()
    assert settings.status() == QSettings.NoError
    saved = make()
    assert saved.contains("région/General/" + key)
    assert saved.value("région/General/" + key) == value
    assert type(saved.value("région/General/" + key)) is type(value)
    assert Path(saved.fileName()).is_file()


@pytest.mark.parametrize("format", FORMATS)
@pytest.mark.parametrize("explicit,count,positions", [
    (-1, 0, ()), (-1, 1, (0,)), (-1, 3, (0, 1, 2)), (-1, 6, (0, 5)),
    (-1, 4, (3, 1)), (0, 0, (0,)), (2, 2, (0, 1)), (6, 6, (1, 2)),
])
def test_arrays_and_nested_groups(tmp_path, format, explicit, count, positions):
    settings = QSettings(tmp_path / "array", format)
    settings.beginGroup("/outer//")
    settings.setValue("local", "value")
    settings.beginWriteArray("items", explicit)
    for index in positions:
        settings.setArrayIndex(index)
        assert settings.group() == f"outer/items/{index + 1}"
        settings.setValue("name", str(index))
        settings.beginGroup("nested")
        settings.setValue("x", index)
        settings.endGroup()
    settings.endArray()
    assert settings.childKeys() == ["local"]
    assert settings.childGroups() == ["items"]
    settings.endGroup()
    settings.sync()

    saved = QSettings(settings.fileName(), format)
    assert saved.value("outer/items/size", type=int) == count
    saved.beginGroup("outer")
    assert saved.beginReadArray("items") == count
    for index in positions:
        saved.setArrayIndex(index)
        assert saved.childKeys() == ["name"]
        assert saved.childGroups() == ["nested"]
        assert saved.value("name") == str(index)
        assert saved.value("nested/x") == index
    saved.endArray()
    saved.remove("items")
    assert saved.allKeys() == ["local"]
    saved.clear()
    saved.sync()
    assert QSettings(settings.fileName(), format).allKeys() == []


@pytest.mark.parametrize("format", FORMATS)
@pytest.mark.parametrize("value,conversion,expected", [
    ("true", bool, True), ("false", bool, False), ("TRUE", bool, True), ("0", bool, False),
    ("", bool, False), ("1", bool, True), ("-5", int, -5), (5.9, int, 5),
    ("5.25", float, 5.25), (False, str, "false"), (True, str, "true"),
    (99, str, "99"), ("item", list, ["item"]), (["one", "two"], list, ["one", "two"]),
])
def test_type_conversion(tmp_path, format, value, conversion, expected):
    filename = tmp_path / "types"
    settings = QSettings(filename, format)
    settings.setValue("setting", value)
    settings.sync()
    saved = QSettings(filename, format)
    assert saved.value("missing", 5, type=int) == 5
    assert saved.value("missing", type=conversion) is None
    assert saved.value("setting", type=conversion) == expected


@pytest.mark.parametrize("format", FORMATS)
@pytest.mark.parametrize("scope", (QSettings.UserScope, QSettings.SystemScope))
def test_path_override_and_concurrent_instances(tmp_path, format, scope):
    QSettings.setPath(format, scope, tmp_path / "custom")
    first = QSettings(format, scope, "org", "app")
    second = QSettings(format, scope, "org", "app")
    assert first.fileName() == second.fileName()
    parent = tmp_path / "custom"
    if sys.platform != "darwin" or format == QSettings.IniFormat:
        parent = parent / "org"
    assert Path(first.fileName()).parent == parent
    assert first.organizationName() == "org"
    assert first.applicationName() == "app"
    first.setValue("first", "value")
    first.sync()
    second.setValue("second", [1])
    second.sync()
    first.sync()
    assert first.allKeys() == ["first", "second"]
    assert not list(Path(first.fileName()).parent.glob(".*"))


@pytest.mark.parametrize("format", FORMATS)
def test_errors_leave_storage_intact(tmp_path, format, monkeypatch):
    path = tmp_path / "settings"
    path.write_text("invalid config data")
    invalid = QSettings(path, format)
    assert invalid.status() == QSettings.FormatError
    invalid.setValue("key", True)
    invalid.sync()
    assert path.read_text() == "invalid config data"
    path.unlink()
    invalid.sync()
    assert QSettings(path, format).value("key") is True

    def failed_rename(src, dest):
        raise OSError("simulated rename failure")

    other = QSettings(path, format)
    other.setValue("new", 4)
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", failed_rename)
        other.sync()
    assert other.status() == QSettings.AccessError
    assert sorted(tmp_path.iterdir()) == [path]
    assert QSettings(path, format).allKeys() == ["key"]
    other.sync()
    assert QSettings(path, format).value("new") == 4


def test_ini_sections_and_at_escape(tmp_path):
    path = tmp_path / "sample.ini"
    settings = QSettings(path, QSettings.IniFormat)
    settings.setValue("root", "@work")
    settings.setValue("General/nested/path", "hello")
    settings.setValue("preferences/line\nbreak", "value")
    settings.sync()
    text = path.read_text()
    assert "[General]\nroot=@@work" in text
    assert "[%General]\nnested/path=hello" in text
    assert "[preferences]\nline%0Abreak=value" in text
    assert QSettings(path, QSettings.IniFormat).value("General/nested/path") == "hello"


@pytest.fixture
def contents(tmp_path):
    """Create files of different names and sizes plus one subdirectory."""
    for name, value in (("alpha.txt", "a"), ("B.PNG", "bmp"), ("multi.tar.gz", "gzip"), (".secret", "secret")):
        (tmp_path / name).write_text(value)
    (tmp_path / "sub").mkdir()
    return tmp_path


@pytest.mark.parametrize("name,base,suffix,complete,size", [
    ("alpha.txt", "alpha", "txt", "txt", 1),
    ("B.PNG", "B", "PNG", "PNG", 3),
    ("multi.tar.gz", "multi", "gz", "tar.gz", 4),
    (".secret", "", "secret", "secret", 6),
    ("sub", "sub", "", "", None),
    ("missing", "missing", "", "", 0),
])
def test_file_info(contents, name, base, suffix, complete, size):
    info = QFileInfo(QDir(contents), name)
    assert info.fileName() == name
    assert info.baseName() == base
    assert info.suffix() == suffix
    assert info.completeSuffix() == complete
    assert info.absoluteFilePath() == (contents / name).as_posix()
    assert info.path() == info.dir().path() == str(contents)
    assert info.isDir() == (size is None)
    assert info.isFile() == bool(size)
    assert info.exists() == (size != 0)
    if size is not None:
        assert info.size() == size
    assert isinstance(info.lastModified(), QDateTime)
    assert info.lastModified().isValid() == info.exists()


_NO_DOTS = QDir.NoDotAndDotDot
@pytest.mark.parametrize("flags,patterns,expected", [
    (QDir.Dirs, [], ["sub"]), (QDir.Files, [], ["alpha.txt", "B.PNG", "multi.tar.gz"]),
    (QDir.AllEntries, ["*.png"], ["B.PNG"]), (QDir.AllEntries | QDir.AllDirs, ["*.png"], ["B.PNG", "sub"]),
    (QDir.Files | QDir.CaseSensitive, ["*.png"], []),
    (QDir.Files | QDir.Hidden, [".*"], [".secret"]), (QDir.AllEntries, ["*a*"], ["alpha.txt", "multi.tar.gz"]),
    (QDir.Files | QDir.Readable, ["*.gz"], ["multi.tar.gz"]),
])
@pytest.mark.parametrize("descending", (False, True))
def test_qdir_entry_filters(contents, flags, patterns, expected, descending):
    sort = QDir.Name | QDir.IgnoreCase
    if descending:
        sort |= QDir.Reversed
    assert QDir(contents).entryList(patterns, flags | _NO_DOTS, sort) == (
        list(reversed(expected)) if descending else expected)


@pytest.mark.parametrize("sort,expected", [
    (QDir.Name | QDir.IgnoreCase, ["alpha.txt", "B.PNG", "multi.tar.gz", "sub"]),
    (QDir.Name | QDir.IgnoreCase | QDir.DirsFirst, ["sub", "alpha.txt", "B.PNG", "multi.tar.gz"]),
    (QDir.Size | QDir.DirsLast, ["multi.tar.gz", "B.PNG", "alpha.txt", "sub"]),
    (QDir.Type | QDir.IgnoreCase | QDir.DirsLast, ["multi.tar.gz", "B.PNG", "alpha.txt", "sub"]),
])
def test_qdir_sort(contents, sort, expected):
    assert QDir(contents).entryList(QDir.AllEntries | _NO_DOTS, sort) == expected


def test_qdir_manipulation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = QDir(".")
    assert directory.exists()
    assert directory.absolutePath() == Path.cwd().as_posix()
    assert directory.mkdir("a")
    assert not directory.mkdir("a")
    assert not directory.mkdir("b/c")
    assert directory.mkpath("b/c")
    assert directory.exists("b/c")
    assert QDir.cleanPath("a//b/../c/.") == "a/c"
    assert QDir.home().absolutePath() == QDir.homePath()
    assert QDir.separator() == os.sep


@pytest.mark.parametrize("location", list(QStandardPaths.StandardLocation))
def test_standard_paths_are_absolute(location):
    path = QStandardPaths.writableLocation(location)
    paths = QStandardPaths.standardLocations(location)
    if sys.platform == "win32" and location == QStandardPaths.FontsLocation:
        assert path == "" and paths[0].lower().endswith("/windows/fonts")
    else:
        assert os.path.isabs(path)
        assert paths[0] == path
    assert len(paths) == len(set(paths))


@pytest.mark.parametrize("location,env", [
    (QStandardPaths.ConfigLocation, "XDG_CONFIG_HOME"),
    (QStandardPaths.GenericDataLocation, "XDG_DATA_HOME"),
    (QStandardPaths.GenericCacheLocation, "XDG_CACHE_HOME"),
])
def test_standard_paths_lookup(tmp_path, monkeypatch, location, env):
    if sys.platform == "win32":
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    elif sys.platform == "darwin":
        monkeypatch.setenv("HOME", str(tmp_path))
    else:
        monkeypatch.setenv(env, str(tmp_path))
    root = Path(QStandardPaths.writableLocation(location))
    assert root.is_relative_to(tmp_path)
    root.mkdir(parents=True, exist_ok=True)
    target = root / "target"
    target.write_text("a")
    (root / "folder").mkdir()
    assert QStandardPaths.locate(location, "target") == target.as_posix()
    assert QStandardPaths.locate(location, "folder") == ""
    assert QStandardPaths.locate(location, "folder", QStandardPaths.LocateDirectory) == (root / "folder").as_posix()
    assert QStandardPaths.locateAll(location, "missing") == []


def test_find_executable_uses_explicit_search_path(tmp_path):
    command = tmp_path / ("command.exe" if os.name == "nt" else "command")
    shutil.copyfile(sys.executable, command)
    command.chmod(0o755)
    assert QStandardPaths.findExecutable("command", [tmp_path]) == command.as_posix()
    assert QStandardPaths.findExecutable("command", [tmp_path / "other"]) == ""


@pytest.mark.parametrize("format", FORMATS)
def test_settings_copies_mutable_lists(tmp_path, format):
    path = tmp_path / "settings"
    settings = QSettings(path, format)
    source = ["kept"]
    settings.setValue("key", source)
    source.append("outside")
    settings.value("key").append("read")
    settings.sync()
    assert QSettings(path, format).value("key", type=list) == ["kept"]


def test_ini_default_section_is_an_ordinary_group(tmp_path):
    path = tmp_path / "settings.ini"
    settings = QSettings(path, QSettings.IniFormat)
    settings.setValue("DEFAULT/key", "value")
    settings.setValue("Other/key", "test")
    settings.sync()
    assert QSettings(path, QSettings.IniFormat).allKeys() == ["DEFAULT/key", "Other/key"]
