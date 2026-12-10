"""Exercise the hook against the project layout without invoking PyInstaller."""

import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import warnings

import pytest

from kestrelui import compat
from kestrelui._pyinstaller import DEFAULT_ALIASES, QT_BINDINGS, analysis_options, get_hook_dirs, parse_config


def test_alias_defaults_match_runtime_install():
    from inspect import signature

    params = signature(compat.install).parameters
    names = params["names"].default
    qtpy = params["qtpy"].default
    assert DEFAULT_ALIASES == (*names, *(("qtpy",) if qtpy else ()))


@pytest.mark.parametrize("section", [[], {"sdl2": "offscreen"}, {"aliases": "PyQt5"},
                                     {"aliases": ["PyQt7"]}, {"aliases": None}])
def test_invalid_hooksconfig_raises(section):
    with pytest.raises(ValueError):
        parse_config({"kestrelui": section})


@pytest.mark.parametrize(("platform", "default"), [
    ("linux", "system"), ("win32", "bundle"), ("darwin", "bundle"), ("freebsd", "system"),
])
def test_sdl2_defaults_and_overrides_by_platform(platform, default, monkeypatch):
    monkeypatch.setattr(sys, "platform", platform)
    assert parse_config({}) == (default, None)
    for override in ("bundle", "system"):
        assert parse_config({"kestrelui": {"sdl2": override}}) == (override, None)


def test_alias_spec_options_keep_caller_configuration(tmp_path):
    config = {"kestrelui": {"sdl2": "system", "aliases": ["qtpy", "PySide2", "qtpy"]}}
    assert parse_config(config) == ("system", ("qtpy", "PySide2"))
    options = analysis_options(
        config, hook_dir=tmp_path, hiddenimports=["other"], excludes=["unsafe"],
        runtime_hooks=["app_hook.py"],
    )
    assert options["hooksconfig"] is config
    assert options["hiddenimports"] == ["other", "kestrelui"]
    assert set(options["excludes"]) == {"unsafe", "qtpy", *QT_BINDINGS}
    assert options["runtime_hooks"][1:] == ["app_hook.py"]
    assert "_install(names=('PySide2',), qtpy=True)" in Path(options["runtime_hooks"][0]).read_text()

    config = {"kestrelui": {"sdl2": "system"}}
    assert analysis_options(config, hook_dir=tmp_path, excludes=["user"])["excludes"] == ["user"]


@pytest.fixture
def collected_hook(monkeypatch):
    paths = []

    def submodules(package, *, filter):
        import kestrelui

        assert package == "kestrelui"
        root = Path(kestrelui.__file__).parent
        for path in sorted(root.rglob("*.py")):
            components = ("kestrelui", *path.relative_to(root).with_suffix("").parts)
            if components[-1].isidentifier():
                name = ".".join(components[:-1] if components[-1] == "__init__" else components)
                if name not in paths and filter(name):
                    paths.append(name)
        return paths

    bindepend = ModuleType("PyInstaller.depend.bindepend")
    bindepend.binary_dependency_analysis = list
    monkeypatch.setitem(sys.modules, bindepend.__name__, bindepend)
    utils = ModuleType("PyInstaller.utils.hooks")
    utils.collect_submodules = submodules
    utils.collect_data_files = lambda package, **kw: [("LICENSE", package)]
    utils.copy_metadata = lambda distribution: [(distribution, distribution)]
    monkeypatch.setitem(sys.modules, utils.__name__, utils)
    path = Path(get_hook_dirs()[0]) / "hook-kestrelui.py"
    spec = importlib.util.spec_from_file_location("test_kestrelui_hook", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("sdl2", ["bundle", "system"])
def test_hook_collects_lazy_targets_and_data(collected_hook, sdl2, monkeypatch, tmp_path):
    libraries, imports, datas = [], [], []
    source = tmp_path / "user-selected-sdl.so"
    source.touch()

    def load_sdl():
        assert sdl2 == "bundle"
        return source, (2, 32, 10)

    monkeypatch.setattr(collected_hook, "load_sdl", load_sdl)
    monkeypatch.setattr(collected_hook, "_library_path", str)
    api = SimpleNamespace(
        analysis=SimpleNamespace(hooksconfig={"kestrelui": {"sdl2": sdl2}}, excludes=[]),
        add_imports=lambda *names: imports.extend(names),
        add_datas=datas.extend,
        add_binaries=libraries.extend,
    )
    collected_hook.hook(api)

    assert {
        "kestrelui.QtCore", "kestrelui.QtGui", "kestrelui.QtWidgets", "kestrelui.QtOpenGL",
        "kestrelui.widgets.toolbar", "kestrelui.gui.text._data.bidi",
        "kestrelui.platform.sdl2.backend", "kestrelui.compat",
    }.issubset(imports)
    assert ("LICENSE", "kestrelui") in datas
    if sdl2 == "system":
        assert not libraries
    else:
        target, original, kind = libraries[0]
        assert target == "kestrelui/platform/sdl2/lib/" + collected_hook._bundled_path().name
        assert original == str(source)
        assert kind == "BINARY"
        assert any(Path(file).name == "LICENSE-SDL2.txt" for file, _ in datas)


@pytest.mark.parametrize("disallowed", [(), ("libasound.so.2", "libpulse.so.0")])
def test_bundled_sdl2_warns_about_disallowed_dependencies(
    collected_hook, disallowed, monkeypatch, tmp_path,
):
    source = tmp_path / "synthetic-sdl.so"
    source.touch()
    monkeypatch.setattr(collected_hook, "load_sdl", lambda: (source, (2, 32, 10)))
    monkeypatch.setattr(collected_hook, "_library_path", str)

    def analyze(binaries):
        assert len(binaries) == 1
        assert binaries[0][1:] == (str(source), "BINARY")
        dependencies = [
            (name, f"/lib/{name}", "BINARY") for name in ("libX11.so.6", *disallowed)
        ]
        return binaries + dependencies

    monkeypatch.setattr(collected_hook, "binary_dependency_analysis", analyze)
    api = SimpleNamespace(
        analysis=SimpleNamespace(hooksconfig={"kestrelui": {"sdl2": "bundle"}}, excludes=[]),
        add_imports=lambda *names: None,
        add_datas=lambda files: None,
        add_binaries=lambda binaries: None,
    )
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        collected_hook.hook(api)
    if disallowed:
        warning, = captured
        message = str(warning.message)
        assert "docs/PACKAGING.md" in message
        assert "LGPL" in message
        assert all(name in message for name in disallowed)
        assert "libX11.so.6" not in message
    else:
        assert not captured
