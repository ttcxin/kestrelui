"""Resource compilation, mount lifetimes, and Designer resource imports."""

from importlib import import_module, util
from io import StringIO
import json
import subprocess
import sys
from zipfile import ZipFile

import pytest

from kestrelui import QtCore as C, QtGui as G, QtWidgets as W, rcc, uic


_SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="17" height="13"><rect width="17" height="13" fill="red"/></svg>'
_JSON = json.dumps({"text": "resource data " * 128}).encode()


def _qrc(directory, stem="resources"):
    directory.mkdir(exist_ok=True)
    (directory / "symbol.svg").write_bytes(_SVG)
    (directory / "payload.json").write_bytes(_JSON)
    (directory / "empty.bin").write_bytes(b"")
    path = directory / f"{stem}.qrc"
    path.write_text('<RCC><qresource prefix="/icons/"><file alias="open.svg">symbol.svg</file>'
                    '</qresource><qresource prefix="/data"><file alias="x.json">payload.json</file>'
                    '<file alias="empty">empty.bin</file></qresource></RCC>')
    return path


def _resource_ui(include="resources.qrc"):
    return ('<ui version="4.0"><class>ResourcePanel</class>'
            '<widget class="QWidget" name="ResourcePanel">'
            '<widget class="QPushButton" name="button"><property name="icon">'
            '<iconset><normaloff>:/icons/open.svg</normaloff></iconset></property>'
            '</widget><widget class="QLabel" name="picture"><property name="pixmap">'
            '<pixmap>:/icons/open.svg</pixmap></property></widget></widget>'
            f'<resources><include location="{include}"/></resources></ui>')


def _assert_readable(prefix=""):
    name = f":{prefix}/data/x.json"
    device = C.QFile(name)
    assert device.open(C.QIODevice.ReadOnly)
    assert bytes(device.readAll()) == _JSON
    device.close()
    assert C.QResource(f":{prefix}/data/empty").data() == b""
    assert C.QResource(name).size() == len(_JSON)
    icon = G.QIcon(f":{prefix}/icons/open.svg")
    assert icon.availableSizes() == [C.QSize(17, 13)]
    assert not icon.pixmap(17, 13).isNull()


@pytest.mark.parametrize("level", [0, 1, 6, 9])
def test_embedded_resource_module_lifetime(tmp_path, level):
    path = _qrc(tmp_path)
    result = StringIO()
    rcc.compileQrc(path, result, compress_level=level)
    text = result.getvalue()
    namespace = {}
    exec(compile(text, "embedded_rc.py", "exec"), namespace)
    try:
        _assert_readable()
        assert namespace["_DATA"]["data/x.json"][1] == bool(level)
        assert namespace["qInitResources"]()
        assert namespace["qInitResources"]()
        assert namespace["qCleanupResources"]()
        assert not C.QResource(":/data/x.json").isValid()
        assert not namespace["qCleanupResources"]()
        assert namespace["qInitResources"]()
        _assert_readable()
    finally:
        namespace["qCleanupResources"]()


@pytest.mark.parametrize("level", [0, 6, 9])
@pytest.mark.parametrize("prefix", ["", "/subdir"])
def test_binary_bundle_round_trip(tmp_path, level, prefix):
    path = _qrc(tmp_path)
    result = tmp_path / "resources.rcc"
    rcc.compileQrc(path, result, binary=True, compress_level=level)
    with ZipFile(result) as archive:
        assert archive.namelist() == ["icons/open.svg", "data/x.json", "data/empty"]
        assert archive.read("data/x.json") == _JSON
        entry = archive.getinfo("data/x.json")
        assert (entry.compress_size < entry.file_size) == bool(level)
    assert C.QResource.registerResource(result, prefix)
    try:
        _assert_readable(prefix)
    finally:
        assert C.QResource.unregisterResource(result, prefix)
    assert not C.QResource(f":{prefix}/data/x.json").isValid()


def test_resource_module_registered_on_ui_setup_in_a_different_output_directory(tmp_path, app):
    source_dir = tmp_path / "ui"
    qrc = _qrc(source_dir)
    with (source_dir / "resources_assets.py").open("w", encoding="utf-8") as output:
        rcc.compileQrc(qrc, output)
    form_path = source_dir / "resource_panel.ui"
    form_path.write_text(_resource_ui())
    destination = tmp_path / "python"
    destination.mkdir()
    target = destination / "resource_panel.py"
    with target.open("w", encoding="utf-8") as stream:
        uic.compileUi(form_path, stream, resource_suffix="_assets")
    spec = util.spec_from_file_location("resource_panel", target)
    module = util.module_from_spec(spec)
    resource_key = f"_kestrelui_resource_{source_dir / 'resources_assets.py'}"
    try:
        spec.loader.exec_module(module)
        _assert_readable()
        form, root = module.Ui_ResourcePanel(), W.QWidget()
        form.setupUi(root)
        assert form.button.icon().availableSizes() == [C.QSize(17, 13)]
        assert form.picture.pixmap().size() == C.QSize(17, 13)
        direct = uic.loadUi(form_path, resource_suffix="_assets")
        assert direct.button.icon().availableSizes() == [C.QSize(17, 13)]
    finally:
        resource = sys.modules.pop(resource_key, None)
        if resource is not None:
            resource.qCleanupResources()


@pytest.mark.parametrize("mode", ["load-package", "load-type", "compile-package", "compile-relative"])
def test_resource_package_import(tmp_path, monkeypatch, app, mode):
    name = "designer_assets_" + mode.replace("-", "_")
    package = tmp_path / name
    qrc = _qrc(package)
    (package / "__init__.py").touch()
    source = tmp_path / "panel.ui"
    source.write_text(_resource_ui())
    with (package / "resources_rc.py").open("w", encoding="utf-8") as output:
        rcc.compileQrc(qrc, output)
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        if mode == "load-package":
            form = uic.loadUi(source, package=name)
        elif mode == "load-type":
            form_type, base = uic.loadUiType(source, from_imports=True, import_from=name)
            form = form_type()
            form.setupUi(base())
        else:
            with (package / "generated.py").open("w", encoding="utf-8") as stream:
                uic.compileUi(source, stream, from_imports=True,
                              import_from=name if mode == "compile-package" else ".")
            form = import_module(f"{name}.generated").Ui_ResourcePanel()
            form.setupUi(W.QWidget())
        assert form.button.icon().availableSizes() == [C.QSize(17, 13)]
        _assert_readable()
    finally:
        module = sys.modules.get(f"{name}.resources_rc")
        if module is not None:
            module.qCleanupResources()


@pytest.mark.parametrize("binary", [False, True])
def test_rcc_cli_flags(tmp_path, binary):
    qrc = _qrc(tmp_path)
    target = tmp_path / ("compiled.rcc" if binary else "compiled_rc.py")
    args = [sys.executable, "-m", "kestrelui.rcc", str(qrc), "-o", str(target),
            "-name", "demo", "-compress-level", "6", "--vendor-flag"]
    if binary:
        args.append("--binary")
    result = subprocess.run(args, capture_output=True, text=True, check=True)
    assert "ignoring unsupported arguments --vendor-flag" in result.stderr
    if binary:
        assert C.QResource.registerResource(target)
        try:
            _assert_readable()
        finally:
            C.QResource.unregisterResource(target)
    else:
        namespace = {}
        exec(target.read_text(), namespace)
        try:
            _assert_readable()
        finally:
            namespace["qCleanupResources"]()


def test_resource_error_has_compiler_hint(app):
    with pytest.raises(ImportError, match=r"nonexistent_asset_rc.*python -m kestrelui.rcc"):
        uic.loadUi(StringIO(_resource_ui("nonexistent_asset.qrc")))


def test_qrc_rejects_resource_parent_traversal(tmp_path):
    qrc = _qrc(tmp_path)
    qrc.write_text('<RCC><qresource><file alias="../hidden">payload.json</file></qresource></RCC>')
    with pytest.raises(ValueError, match="invalid resource alias"):
        rcc.compileQrc(qrc, StringIO())


def test_reject_qt_binary_magic_without_touching_mounts(tmp_path):
    path = tmp_path / "qt-format.rcc"
    path.write_bytes(b"qres" + bytes(20))
    assert not C.QResource.registerResource(path)


def test_embedded_mount_is_usable_as_stylesheet_cache_key(tmp_path, app):
    from kestrelui.widgets._qss.render import pixmap

    stream = StringIO()
    rcc.compileQrc(_qrc(tmp_path), stream)
    namespace = {}
    exec(stream.getvalue(), namespace)
    try:
        assert pixmap(":/icons/open.svg").size() == C.QSize(17, 13)
    finally:
        namespace["qCleanupResources"]()
    assert pixmap(":/icons/open.svg").isNull()


def test_designer_example_discovery_sees_the_app_only():
    from tools.docs.build import example_sources

    assert [entry.name for entry in example_sources() if entry.parent.name == "designer_app"] == ["app.py"]
