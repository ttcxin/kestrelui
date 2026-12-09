"""Exercise Windows and Darwin path operations through the public APIs."""

import ntpath
import posixpath
from pathlib import PurePosixPath, PureWindowsPath
from types import SimpleNamespace

import pytest

from kiteui.QtCore import QCoreApplication, QDir, QFileInfo, QStandardPaths, QUrl
from kiteui.core import paths, settings, url
from kiteui.widgets import filesystemmodel


WINDOWS_PATHS = [
    (r"C:\work\..\Report.txt", "C:/Report.txt", "Report.txt", "C:/"),
    (r"d:\Program Files\Kite\notes.md", "d:/Program Files/Kite/notes.md", "notes.md",
     "d:/Program Files/Kite"),
    (r"Z:\a/b\c.tar.gz", "Z:/a/b/c.tar.gz", "c.tar.gz", "Z:/a/b"),
    (r"C:\a\日本語.txt", "C:/a/日本語.txt", "日本語.txt", "C:/a"),
    (r"\\NAS\share\a\..\a b.txt", "//NAS/share/a b.txt", "a b.txt", "//NAS/share/"),
    (r"\\nas\public\folder\上.txt", "//nas/public/folder/上.txt", "上.txt", "//nas/public/folder"),
    (r"\\?\D:\deep\a\..\item", "//?/D:/deep/item", "item", "//?/D:/deep"),
    (r"\\?\UNC\host\share\x\item", "//?/UNC/host/share/x/item", "item", "//?/UNC/host/share/x"),
    (r"C:relative\child", "C:relative/child", "child", "C:relative"),
    (r".\one\..\two", "two", "two", "."),
    (r"\root\thing", "/root/thing", "thing", "/root"),
    (r"one\two\.hidden", "one/two/.hidden", ".hidden", "one/two"),
    ("C:/", "C:/", "", "C:/"),
    ("//NAS/share/", "//NAS/share/", "", "//NAS/share/"),
]
MAC_PATHS = [
    ("/Applications/Kite.app/Contents/Resources/../Info.plist",
     "/Applications/Kite.app/Contents/Info.plist", "Info.plist", "/Applications/Kite.app/Contents"),
    ("/Applications/Long Name.app/Contents/MacOS/kite", "/Applications/Long Name.app/Contents/MacOS/kite",
     "kite", "/Applications/Long Name.app/Contents/MacOS"),
    ("/Volumes/Work/Kite.app//Contents/Resources/a.txt", "/Volumes/Work/Kite.app/Contents/Resources/a.txt",
     "a.txt", "/Volumes/Work/Kite.app/Contents/Resources"),
    ("/Users/Éloïse/Library/Preferences/com.kite.App.plist",
     "/Users/Éloïse/Library/Preferences/com.kite.App.plist", "com.kite.App.plist",
     "/Users/Éloïse/Library/Preferences"),
    ("/Users/m/Library/Containers/id/Data/../Data/Library/Caches/kite",
     "/Users/m/Library/Containers/id/Data/Library/Caches/kite", "kite",
     "/Users/m/Library/Containers/id/Data/Library/Caches"),
    ("/Users/m/Library/Application Support/KiteUI/資料", "/Users/m/Library/Application Support/KiteUI/資料",
     "資料", "/Users/m/Library/Application Support/KiteUI"),
    (r"/Volumes/Case/dots\are-literal", r"/Volumes/Case/dots\are-literal",
     r"dots\are-literal", "/Volumes/Case"),
    ("/Users/m/Documents/café.txt", "/Users/m/Documents/café.txt", "café.txt", "/Users/m/Documents"),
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
    ("win32", ntpath, r"C:\Users\Ada", r"C:\Kite Tools\kite.exe"),
    ("darwin", posixpath, "/Users/ada", "/Applications/Kite.app/Contents/MacOS/kite"),
])
@pytest.mark.parametrize("location,win,mac", [
    ("HomeLocation", "C:/Users/Ada", "/Users/ada"),
    ("DesktopLocation", "C:/Users/Ada/Desktop", "/Users/ada/Desktop"),
    ("DocumentsLocation", "C:/Users/Ada/Documents", "/Users/ada/Documents"),
    ("MusicLocation", "C:/Users/Ada/Music", "/Users/ada/Music"),
    ("MoviesLocation", "C:/Users/Ada/Videos", "/Users/ada/Movies"),
    ("PicturesLocation", "C:/Users/Ada/Pictures", "/Users/ada/Pictures"),
    ("DownloadLocation", "C:/Users/Ada/Downloads", "/Users/ada/Downloads"),
    ("AppDataLocation", "R:/Roaming/Team/Kite", "/Users/ada/Library/Application Support/Team/Kite"),
    ("AppLocalDataLocation", "L:/Local/Team/Kite", "/Users/ada/Library/Application Support/Team/Kite"),
    ("AppConfigLocation", "L:/Local/Team/Kite", "/Users/ada/Library/Preferences/Team/Kite"),
    ("ConfigLocation", "L:/Local/Team/Kite", "/Users/ada/Library/Preferences"),
    ("GenericConfigLocation", "L:/Local", "/Users/ada/Library/Preferences"),
    ("GenericDataLocation", "L:/Local", "/Users/ada/Library/Application Support"),
    ("CacheLocation", "L:/Local/Team/Kite/cache", "/Users/ada/Library/Caches/Team/Kite"),
    ("GenericCacheLocation", "L:/Local/cache", "/Users/ada/Library/Caches"),
    ("RuntimeLocation", "C:/Users/Ada", "/Users/ada/Library/Application Support"),
    ("TempLocation", "T:/Scratch", "/private/var/folders/ada/T"),
    ("FontsLocation", "", "/Users/ada/Library/Fonts"),
    ("ApplicationsLocation", "R:/Roaming/Microsoft/Windows/Start Menu/Programs", "/Users/ada/Applications"),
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
    monkeypatch.setattr(QCoreApplication, "_name", "Kite")
    loc = QStandardPaths.StandardLocation[location]
    expected = win if platform == "win32" else mac
    assert QStandardPaths.writableLocation(loc) == expected
    found = QStandardPaths.standardLocations(loc)
    assert len(set(found)) == len(found)
    assert found[0] == (expected or "C:/Windows/Fonts")


@pytest.mark.parametrize("loc,suffix", [
    ("AppDataLocation", "Resources"), ("AppLocalDataLocation", "Resources"),
    ("GenericDataLocation", "Application Support"), ("ConfigLocation", "Preferences"),
    ("AppConfigLocation", "Preferences/Team/Kite"), ("CacheLocation", "Caches/Team/Kite"),
    ("GenericCacheLocation", "Caches"), ("FontsLocation", "Fonts"),
])
def test_mac_shared_locations(monkeypatch, loc, suffix):
    monkeypatch.setenv("HOME", "/Users/ada")
    monkeypatch.setattr(paths, "_path", posixpath)
    monkeypatch.setattr(paths, "sys", SimpleNamespace(
        platform="darwin", executable="/Applications/Kite.app/Contents/MacOS/kite"))
    monkeypatch.setattr(QCoreApplication, "_organization", "Team")
    monkeypatch.setattr(QCoreApplication, "_name", "Kite")
    found = QStandardPaths.standardLocations(QStandardPaths.StandardLocation[loc])
    expected = ("/Applications/Kite.app/Contents/Resources" if suffix == "Resources" else "/Library/" + suffix)
    assert expected in found[1:]


@pytest.mark.parametrize("loc,suffix", [
    ("AppDataLocation", "/Team/Kite"), ("AppLocalDataLocation", "/Team/Kite"),
    ("GenericDataLocation", ""), ("ConfigLocation", "/Team/Kite"),
    ("AppConfigLocation", "/Team/Kite"), ("GenericConfigLocation", ""),
])
def test_windows_common_data_can_be_unc(monkeypatch, loc, suffix):
    monkeypatch.setattr(paths, "_path", ntpath)
    monkeypatch.setattr(paths, "sys", SimpleNamespace(platform="win32", executable=r"C:\kite\kite.exe"))
    monkeypatch.setenv("USERPROFILE", r"C:\Users\Ada")
    monkeypatch.setenv("PROGRAMDATA", r"\\filesrv\shared\ProgramData")
    monkeypatch.setattr(QCoreApplication, "_organization", "Team")
    monkeypatch.setattr(QCoreApplication, "_name", "Kite")
    assert "//filesrv/shared/ProgramData" + suffix in QStandardPaths.standardLocations(
        QStandardPaths.StandardLocation[loc])[1:]


@pytest.mark.parametrize("module,raw,local,encoded", [
    (ntpath, r"C:\work files\a#b.txt", "C:/work files/a#b.txt", b"file:///C:/work%20files/a%23b.txt"),
    (ntpath, r"\\NAS\share\one two", "//nas/share/one two", b"file://nas/share/one%20two"),
    (ntpath, r"\\?\UNC\NAS\share\work", "//nas/share/work", b"file://nas/share/work"),
    (ntpath, r"\\?\D:\deep\name", "D:/deep/name", b"file:///D:/deep/name"),
    (ntpath, r"\root\one", "/root/one", b"file:///root/one"),
    (ntpath, r"relative\one", "relative/one", b"file:relative/one"),
    (ntpath, "\\\\nas\\shared folder\\", "//nas/shared folder/", b"file://nas/shared%20folder/"),
    (posixpath, "/Volumes/Work/a%20", "/Volumes/Work/a%20", b"file:///Volumes/Work/a%2520"),
    (posixpath, "/Applications/Example.app/Contents/Info.plist", "/Applications/Example.app/Contents/Info.plist",
     b"file:///Applications/Example.app/Contents/Info.plist"),
    (posixpath, r"one\two", r"one\two", b"file:one%5Ctwo"),
    (posixpath, "/Users/ada/日本語", "/Users/ada/日本語", b"file:///Users/ada/%E6%97%A5%E6%9C%AC%E8%AA%9E"),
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
    ("win32", PureWindowsPath, r"C:\Users\User\Roaming", False, "APPDATA"),
    ("darwin", PurePosixPath, "/Users/Ada/Library/Preferences", False, "APPDATA"),
    ("darwin", PurePosixPath, "/Library/Preferences", True, "APPDATA"),
])
def test_settings_configuration_path(monkeypatch, platform, module, folder, system, variable):
    class NativePath(module):
        @classmethod
        def home(cls):
            return cls(r"C:\Users\User" if platform == "win32" else "/Users/Ada")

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

    from kiteui.QtCore import QFile, QFileSelector, QResource
    from kiteui.core import fileselector
    from kiteui.rcc import compileQrc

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
    (posixpath, "/Users/Ada", "/Applications/Kite.app/Contents/Info.plist",
     "/Applications/Kite.app/Contents/Info.plist"),
    (posixpath, "/Users/Ada/Documents", "../Library/Preferences", "/Users/Ada/Library/Preferences"),
])
def test_file_dialog_resolves_native_typed_paths(monkeypatch, module, root, entered, expected):
    from kiteui.widgets import filedialog

    monkeypatch.setattr(paths, "_path", module)
    monkeypatch.setattr(filedialog, "_path", module)
    dialog = SimpleNamespace(_model=SimpleNamespace(rootPath=lambda: root))
    assert filedialog.QFileDialog._resolve(dialog, entered) == expected
