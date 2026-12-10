"""Exercise Windows and Darwin path operations through the public APIs."""

import ntpath
import posixpath
from pathlib import PurePosixPath, PureWindowsPath
from types import SimpleNamespace

import pytest

from kestrelui.QtCore import QCoreApplication, QDir, QFileInfo, QStandardPaths, QUrl
from kestrelui.core import paths, settings, url
from kestrelui.widgets import filesystemmodel

# Synthetic native home directories used by the cross-platform fixtures.
MAC_USERS = PurePosixPath("/", "Users")
MAC_ADA = str(MAC_USERS / "Ada")
MAC_ADA_LOWER = str(MAC_USERS / "ada")
MAC_ELOISE = str(MAC_USERS / "Éloïse")
MAC_M = str(MAC_USERS / "m")
WIN_USERS = PureWindowsPath("C:/", "Users")
WIN_ADA = str(WIN_USERS / "Ada")
WIN_ADA_POSIX = (WIN_USERS / "Ada").as_posix()
WIN_USER = str(WIN_USERS / "User")
DRIVE_ROOT = str(PurePosixPath("/", "root"))


WINDOWS_PATHS = [
    (r"C:\work\..\Report.txt", "C:/Report.txt", "Report.txt", "C:/"),
    (r"d:\Program Files\Kestrel\notes.md", "d:/Program Files/Kestrel/notes.md", "notes.md",
     "d:/Program Files/Kestrel"),
    (r"Z:\a/b\c.tar.gz", "Z:/a/b/c.tar.gz", "c.tar.gz", "Z:/a/b"),
    (r"C:\a\日本語.txt", "C:/a/日本語.txt", "日本語.txt", "C:/a"),
    (r"\\NAS\share\a\..\a b.txt", "//NAS/share/a b.txt", "a b.txt", "//NAS/share/"),
    (r"\\nas\public\folder\上.txt", "//nas/public/folder/上.txt", "上.txt", "//nas/public/folder"),
    (r"\\?\D:\deep\a\..\item", "//?/D:/deep/item", "item", "//?/D:/deep"),
    (r"\\?\UNC\host\share\x\item", "//?/UNC/host/share/x/item", "item", "//?/UNC/host/share/x"),
    (r"C:relative\child", "C:relative/child", "child", "C:relative"),
    (r".\one\..\two", "two", "two", "."),
    (r"\root\thing", DRIVE_ROOT + "/thing", "thing", DRIVE_ROOT),
    (r"one\two\.hidden", "one/two/.hidden", ".hidden", "one/two"),
    ("C:/", "C:/", "", "C:/"),
    ("//NAS/share/", "//NAS/share/", "", "//NAS/share/"),
]
MAC_PATHS = [
    ("/Applications/Kestrel.app/Contents/Resources/../Info.plist",
     "/Applications/Kestrel.app/Contents/Info.plist", "Info.plist", "/Applications/Kestrel.app/Contents"),
    ("/Applications/Long Name.app/Contents/MacOS/kestrel", "/Applications/Long Name.app/Contents/MacOS/kestrel",
     "kestrel", "/Applications/Long Name.app/Contents/MacOS"),
    ("/Volumes/Work/Kestrel.app//Contents/Resources/a.txt", "/Volumes/Work/Kestrel.app/Contents/Resources/a.txt",
     "a.txt", "/Volumes/Work/Kestrel.app/Contents/Resources"),
    (MAC_ELOISE + "/Library/Preferences/com.kestrel.App.plist",
     MAC_ELOISE + "/Library/Preferences/com.kestrel.App.plist", "com.kestrel.App.plist",
     MAC_ELOISE + "/Library/Preferences"),
    (MAC_M + "/Library/Containers/id/Data/../Data/Library/Caches/kestrel",
     MAC_M + "/Library/Containers/id/Data/Library/Caches/kestrel", "kestrel",
     MAC_M + "/Library/Containers/id/Data/Library/Caches"),
    (MAC_M + "/Library/Application Support/KestrelUI/資料", MAC_M + "/Library/Application Support/KestrelUI/資料",
     "資料", MAC_M + "/Library/Application Support/KestrelUI"),
    (r"/Volumes/Case/dots\are-literal", r"/Volumes/Case/dots\are-literal",
     r"dots\are-literal", "/Volumes/Case"),
    (MAC_M + "/Documents/café.txt", MAC_M + "/Documents/café.txt", "café.txt", MAC_M + "/Documents"),
    ("//private/tmp/doc", "/private/tmp/doc", "doc", "/private/tmp"),
    ("./sub/../a", "a", "a", "."),
    ("/", "/", "", "/"),
    ("../a", "../a", "a", ".."),
]
PATH_CASES = [(module, *case) for module, cases in ((ntpath, WINDOWS_PATHS), (posixpath, MAC_PATHS))
              for case in cases]


@pytest.mark.parametrize("module,raw,clean,name,parent", PATH_CASES)
def test_qdir_clean_path(monkeypatch, module, raw, clean, name, parent):
    monkeypatch.setattr(paths, "_path", module)
    assert QDir(raw).path() == QDir.cleanPath(raw) == clean
    assert QDir.separator() == module.sep


@pytest.mark.parametrize("module,raw,clean,name,parent", PATH_CASES)
def test_file_info_components(monkeypatch, module, raw, clean, name, parent):
    monkeypatch.setattr(paths, "_path", module)
    info = QFileInfo(clean)
    assert info.filePath() == clean
    assert info.fileName() == name
    assert info.dir().path() == info.path() == parent


@pytest.mark.parametrize("module,raw,clean,name,parent", [row for row in PATH_CASES if row[3]])
def test_dir_and_file_join(monkeypatch, module, raw, clean, name, parent):
    monkeypatch.setattr(paths, "_path", module)
    assert QDir(parent).filePath(name) == clean
    assert QFileInfo(QDir(parent), name).filePath() == clean


@pytest.mark.parametrize("platform,module,home,appdir", [
    ("win32", ntpath, WIN_ADA, r"C:\Kestrel Tools\kestrel.exe"),
    ("darwin", posixpath, MAC_ADA_LOWER, "/Applications/Kestrel.app/Contents/MacOS/kestrel"),
])
@pytest.mark.parametrize("location,win,mac", [
    ("HomeLocation", WIN_ADA_POSIX, MAC_ADA_LOWER),
    ("DesktopLocation", WIN_ADA_POSIX + "/Desktop", MAC_ADA_LOWER + "/Desktop"),
    ("DocumentsLocation", WIN_ADA_POSIX + "/Documents", MAC_ADA_LOWER + "/Documents"),
    ("MusicLocation", WIN_ADA_POSIX + "/Music", MAC_ADA_LOWER + "/Music"),
    ("MoviesLocation", WIN_ADA_POSIX + "/Videos", MAC_ADA_LOWER + "/Movies"),
    ("PicturesLocation", WIN_ADA_POSIX + "/Pictures", MAC_ADA_LOWER + "/Pictures"),
    ("DownloadLocation", WIN_ADA_POSIX + "/Downloads", MAC_ADA_LOWER + "/Downloads"),
    ("AppDataLocation", "R:/Roaming/Team/Kestrel", MAC_ADA_LOWER + "/Library/Application Support/Team/Kestrel"),
    ("AppLocalDataLocation", "L:/Local/Team/Kestrel", MAC_ADA_LOWER + "/Library/Application Support/Team/Kestrel"),
    ("AppConfigLocation", "L:/Local/Team/Kestrel", MAC_ADA_LOWER + "/Library/Preferences/Team/Kestrel"),
    ("ConfigLocation", "L:/Local/Team/Kestrel", MAC_ADA_LOWER + "/Library/Preferences"),
    ("GenericConfigLocation", "L:/Local", MAC_ADA_LOWER + "/Library/Preferences"),
    ("GenericDataLocation", "L:/Local", MAC_ADA_LOWER + "/Library/Application Support"),
    ("CacheLocation", "L:/Local/Team/Kestrel/cache", MAC_ADA_LOWER + "/Library/Caches/Team/Kestrel"),
    ("GenericCacheLocation", "L:/Local/cache", MAC_ADA_LOWER + "/Library/Caches"),
    ("RuntimeLocation", WIN_ADA_POSIX, MAC_ADA_LOWER + "/Library/Application Support"),
    ("TempLocation", "T:/Scratch", "/private/var/folders/ada/T"),
    ("FontsLocation", "", MAC_ADA_LOWER + "/Library/Fonts"),
    ("ApplicationsLocation", "R:/Roaming/Microsoft/Windows/Start Menu/Programs", MAC_ADA_LOWER + "/Applications"),
])
def test_writable_location(monkeypatch, platform, module, home, appdir, location, win, mac):
    monkeypatch.setattr(paths, "_path", module)
    monkeypatch.setattr(paths, "sys", SimpleNamespace(platform=platform, executable=appdir))
    for key, value in {"HOME": home, "USERPROFILE": home, "APPDATA": r"R:\Roaming",
                       "LOCALAPPDATA": r"L:\Local", "TEMP": r"T:\Scratch",
                       "XDG_CONFIG_HOME": "/ignored", "XDG_RUNTIME_DIR": "/ignored"}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(paths, "tempfile", SimpleNamespace(gettempdir=lambda: "/private/var/folders/ada/T"))
    monkeypatch.setattr(QCoreApplication, "_organization", "Team")
    monkeypatch.setattr(QCoreApplication, "_name", "Kestrel")
    loc = QStandardPaths.StandardLocation[location]
    expected = win if platform == "win32" else mac
    assert QStandardPaths.writableLocation(loc) == expected
    found = QStandardPaths.standardLocations(loc)
    assert len(set(found)) == len(found)
    assert found[0] == (expected or "C:/Windows/Fonts")


@pytest.mark.parametrize("loc,suffix", [
    ("AppDataLocation", "Resources"), ("AppLocalDataLocation", "Resources"),
    ("GenericDataLocation", "Application Support"), ("ConfigLocation", "Preferences"),
    ("AppConfigLocation", "Preferences/Team/Kestrel"), ("CacheLocation", "Caches/Team/Kestrel"),
    ("GenericCacheLocation", "Caches"), ("FontsLocation", "Fonts"),
])
def test_mac_shared_locations(monkeypatch, loc, suffix):
    monkeypatch.setenv("HOME", MAC_ADA_LOWER)
    monkeypatch.setattr(paths, "_path", posixpath)
    monkeypatch.setattr(paths, "sys", SimpleNamespace(
        platform="darwin", executable="/Applications/Kestrel.app/Contents/MacOS/kestrel"))
    monkeypatch.setattr(QCoreApplication, "_organization", "Team")
    monkeypatch.setattr(QCoreApplication, "_name", "Kestrel")
    found = QStandardPaths.standardLocations(QStandardPaths.StandardLocation[loc])
    expected = ("/Applications/Kestrel.app/Contents/Resources" if suffix == "Resources" else "/Library/" + suffix)
    assert expected in found[1:]


@pytest.mark.parametrize("loc,suffix", [
    ("AppDataLocation", "/Team/Kestrel"), ("AppLocalDataLocation", "/Team/Kestrel"),
    ("GenericDataLocation", ""), ("ConfigLocation", "/Team/Kestrel"),
    ("AppConfigLocation", "/Team/Kestrel"), ("GenericConfigLocation", ""),
])
def test_windows_common_data_can_be_unc(monkeypatch, loc, suffix):
    monkeypatch.setattr(paths, "_path", ntpath)
    monkeypatch.setattr(paths, "sys", SimpleNamespace(platform="win32", executable=r"C:\kestrel\kestrel.exe"))
    monkeypatch.setenv("USERPROFILE", WIN_ADA)
    monkeypatch.setenv("PROGRAMDATA", r"\\filesrv\shared\ProgramData")
    monkeypatch.setattr(QCoreApplication, "_organization", "Team")
    monkeypatch.setattr(QCoreApplication, "_name", "Kestrel")
    assert "//filesrv/shared/ProgramData" + suffix in QStandardPaths.standardLocations(
        QStandardPaths.StandardLocation[loc])[1:]


@pytest.mark.parametrize("module,raw,local,encoded", [
    (ntpath, r"C:\work files\a#b.txt", "C:/work files/a#b.txt", b"file:///C:/work%20files/a%23b.txt"),
    (ntpath, r"\\NAS\share\one two", "//nas/share/one two", b"file://nas/share/one%20two"),
    (ntpath, r"\\?\UNC\NAS\share\work", "//nas/share/work", b"file://nas/share/work"),
    (ntpath, r"\\?\D:\deep\name", "D:/deep/name", b"file:///D:/deep/name"),
    (ntpath, r"\root\one", DRIVE_ROOT + "/one", b"file://" + DRIVE_ROOT.encode() + b"/one"),
    (ntpath, r"relative\one", "relative/one", b"file:relative/one"),
    (ntpath, "\\\\nas\\shared folder\\", "//nas/shared folder/", b"file://nas/shared%20folder/"),
    (posixpath, "/Volumes/Work/a%20", "/Volumes/Work/a%20", b"file:///Volumes/Work/a%2520"),
    (posixpath, "/Applications/Example.app/Contents/Info.plist", "/Applications/Example.app/Contents/Info.plist",
     b"file:///Applications/Example.app/Contents/Info.plist"),
    (posixpath, r"one\two", r"one\two", b"file:one%5Ctwo"),
    (posixpath, MAC_ADA_LOWER + "/日本語", MAC_ADA_LOWER + "/日本語", b"file://" + MAC_ADA_LOWER.encode() + b"/%E6%97%A5%E6%9C%AC%E8%AA%9E"),
    (posixpath, "/Volumes/Café/a?b", "/Volumes/Café/a?b", b"file:///Volumes/Caf%C3%A9/a%3Fb"),
])
def test_local_url_roundtrip(monkeypatch, module, raw, local, encoded):
    monkeypatch.setattr(url, "_path", module)
    address = QUrl.fromLocalFile(raw)
    assert address.isLocalFile()
    assert bytes(address.toEncoded()) == encoded
    assert QUrl.fromEncoded(encoded).toLocalFile() == address.toLocalFile() == local


@pytest.mark.parametrize("platform,module,folder,system,variable", [
    ("win32", PureWindowsPath, r"\\server\share\Roaming", False, "APPDATA"),
    ("win32", PureWindowsPath, r"D:\Machine Data", True, "PROGRAMDATA"),
    ("win32", PureWindowsPath, WIN_USER + r"\Roaming", False, "APPDATA"),
    ("darwin", PurePosixPath, MAC_ADA + "/Library/Preferences", False, "APPDATA"),
    ("darwin", PurePosixPath, "/Library/Preferences", True, "APPDATA"),
])
def test_settings_configuration_path(monkeypatch, platform, module, folder, system, variable):
    class NativePath(module):
        @classmethod
        def home(cls):
            return cls(WIN_USER if platform == "win32" else MAC_ADA)

    monkeypatch.setattr(settings, "Path", NativePath)
    monkeypatch.setattr(settings, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setenv(variable, folder if platform == "win32" else "/ignored")
    assert settings._config_dir(system) == NativePath(folder)


@pytest.mark.parametrize("left,right,equal", [
    ("c:/work/Folder", r"C:\WORK\folder", True),
    ("//Server/Share/Folder", r"\\server\share\FOLDER", True),
    ("D:/work", "E:/work", False),
    ("//server/share-a/folder", "//server/share-b/folder", False),
])
def test_windows_path_comparison(left, right, equal):
    assert paths._same_path(left, right, ntpath, "win32") is equal


@pytest.mark.parametrize("same", [False, True])
def test_mac_path_comparison_respects_volume(same):
    module = SimpleNamespace(normcase=posixpath.normcase, samefile=lambda *_: same)
    assert paths._same_path("/Volumes/Work/One", "/Volumes/Work/one", module, "darwin") is same


@pytest.mark.parametrize("root,requested,valid", [
    ("C:/Files", "c:/FILES/sub/thing.txt", True),
    ("C:/Files", r"C:\FILES\SUB\THING.txt", True),
    ("C:/Files", "D:/Files/sub/thing.txt", False),
    ("C:/Files", "C:/Other/sub/thing.txt", False),
    ("C:/Files", "C:/Files-other/sub/thing.txt", False),
    ("//Share/Root/Files", "//share/root/FILES/sub/THING.TXT", True),
    ("//Share/Root/Files", "//share/other/Files/sub/thing.txt", False),
])
def test_windows_filesystem_model_path_lookup(monkeypatch, root, requested, valid):
    monkeypatch.setattr(paths, "_path", ntpath)
    monkeypatch.setattr(filesystemmodel, "_path", ntpath)
    monkeypatch.setattr(filesystemmodel, "sys", SimpleNamespace(platform="win32"))
    model = filesystemmodel.QFileSystemModel()
    model._path = root
    model._root = filesystemmodel._Entry(QFileInfo(root))
    first = filesystemmodel._Entry(QFileInfo(root + "/Sub"), model._root)
    last = filesystemmodel._Entry(QFileInfo(root + "/Sub/thing.txt"), first)
    model._root.children, first.children = [first], [last]
    model._register_entries([model._root, first, last])
    assert model.index(requested).isValid() is valid


@pytest.mark.parametrize("platform,token", [("win32", "windows"), ("darwin", "macos"), ("linux", "linux")])
@pytest.mark.parametrize("spelling", [":/menu.xml", r":\menu.xml", "qrc:/menu.xml"])
def test_embedded_resources_follow_platform_selector(tmp_path, monkeypatch, platform, token, spelling):
    from io import StringIO

    from kestrelui.QtCore import QFile, QFileSelector, QResource
    from kestrelui.core import fileselector
    from kestrelui.rcc import compileQrc

    monkeypatch.delenv("QT_NO_BUILTIN_SELECTORS", raising=False)
    monkeypatch.setattr(fileselector, "_environment_selectors", lambda: ())
    monkeypatch.setattr(fileselector, "sys", SimpleNamespace(platform=platform))
    source = tmp_path / "ui" / "+native"
    source.mkdir(parents=True)
    (source / "menu.xml").write_bytes(b"native")
    (source.parent / "menu.xml").write_bytes(b"default")
    qrc = tmp_path / "resources.qrc"
    qrc.write_text(
        '<RCC><qresource><file alias="menu.xml">ui\\menu.xml</file>'
        f'<file alias="+{token}\\menu.xml">ui\\+native\\menu.xml</file></qresource></RCC>', encoding="utf-8")
    module = StringIO()
    compileQrc(qrc, module)
    namespace = {}
    exec(module.getvalue(), namespace)
    try:
        arg = QUrl(spelling) if spelling.startswith("qrc:") else spelling
        selected = QFileSelector().select(arg)
        resource = ":" + selected.path() if isinstance(selected, QUrl) else selected
        assert resource == f":/+{token}/menu.xml"
        assert QResource(resource).data() == b"native"
        file = QFile(resource.replace("/", "\\"))
        assert file.open(QFile.ReadOnly)
        assert bytes(file.readAll()) == b"native"
        file.close()
    finally:
        namespace["qCleanupResources"]()


@pytest.mark.parametrize("module,root,entered,expected", [
    (ntpath, "C:/Home", r"Documents\x.txt", "C:/Home/Documents/x.txt"),
    (ntpath, "C:/Home", r"\Downloads\x.txt", "C:/Downloads/x.txt"),
    (ntpath, "C:/Home", r"\\server\share\x.txt", "//server/share/x.txt"),
    (ntpath, "C:/Home", r"D:\File Box\x.txt", "D:/File Box/x.txt"),
    (posixpath, MAC_ADA, "/Applications/Kestrel.app/Contents/Info.plist",
     "/Applications/Kestrel.app/Contents/Info.plist"),
    (posixpath, MAC_ADA + "/Documents", "../Library/Preferences", MAC_ADA + "/Library/Preferences"),
])
def test_file_dialog_resolves_native_typed_paths(monkeypatch, module, root, entered, expected):
    from kestrelui.widgets import filedialog

    monkeypatch.setattr(paths, "_path", module)
    monkeypatch.setattr(filedialog, "_path", module)
    dialog = SimpleNamespace(_model=SimpleNamespace(rootPath=lambda: root))
    assert filedialog.QFileDialog._resolve(dialog, entered) == expected
