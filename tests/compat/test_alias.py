"""Exercise direct, dynamic and inherited import bindings in the alias layer."""

import importlib
import os
from pathlib import Path
import subprocess
import sys
from types import ModuleType

import pytest

from kestrelui import QtCore, __version__, compat


@pytest.fixture
def alias_cleanup():
    yield
    compat.uninstall()


@pytest.mark.usefixtures("alias_cleanup")
@pytest.mark.parametrize("root", ["PyQt5", "PySide2", "qtpy"])
@pytest.mark.parametrize("module", ["Qt", "QtCore", "QtGui", "QtWidgets", "QtTest", "QtPrintSupport", "QtSvg", "QtNetwork", "QtSql", "sip"])
@pytest.mark.parametrize("form", ["ordinary", "as", "from", "dynamic"])
def test_module_identity_and_spec(root, module, form):
    canonical = importlib.import_module(f"kestrelui.{module}")
    spec = canonical.__spec__
    compat.install(names=() if root == "qtpy" else (root,), qtpy=root == "qtpy")
    namespace = {}
    if form == "dynamic":
        loaded = importlib.import_module(f"{root}.{module}")
    elif form == "ordinary":
        exec(f"import {root}.{module}; imported = {root}.{module}", namespace)
        loaded = namespace["imported"]
    else:
        statement = (f"import {root}.{module} as imported" if form == "as"
                     else f"from {root} import {module} as imported")
        exec(statement, namespace)
        loaded = namespace["imported"]
    assert loaded is canonical
    assert sys.modules[f"{root}.{module}"] is canonical
    assert getattr(sys.modules[root], module) is canonical
    assert canonical.__spec__ is spec
    assert canonical.__name__ == f"kestrelui.{module}"


@pytest.mark.usefixtures("alias_cleanup")
@pytest.mark.parametrize("blocked", ["PyQt5", "PyQt5.QtCore", "PySide2", "qtpy"])
def test_refuses_real_binding_atomically(blocked, monkeypatch):
    before = list(sys.meta_path)
    fake = ModuleType(blocked)
    monkeypatch.setitem(sys.modules, blocked, fake)
    with pytest.raises(RuntimeError, match=f"{blocked} is already imported"):
        compat.install(("PyQt5", "PySide2"), qtpy=True)
    assert sys.meta_path == before
    assert sys.modules[blocked] is fake
    assert QtCore.QT_VERSION_STR == __version__


@pytest.mark.usefixtures("alias_cleanup")
def test_restore_path_modules_attributes_and_versions():
    from kestrelui import Qt

    original = list(sys.meta_path)
    original_version = QtCore.QT_VERSION
    compat.install()
    compat.install(("PySide2",))
    compat.install()
    assert sys.meta_path[1:] == original
    assert importlib.import_module("PyQt5.Qt").QT_VERSION_STR == "5.15.2"
    for name in ("PyQt5", "PySide2", "qtpy"):
        package = importlib.import_module(name)
        assert importlib.import_module(f"{name}.QtCore") is QtCore
        assert package.QtCore.QT_VERSION == 0x050F02
    assert QtCore.QT_VERSION_STR == QtCore.qVersion() == "5.15.2"
    assert QtCore.PYQT_VERSION_STR == __version__
    compat.uninstall()
    compat.uninstall()
    assert Qt.QT_VERSION_STR == QtCore.qVersion() == __version__
    assert QtCore.QT_VERSION == original_version
    assert sys.meta_path == original
    assert not any(name.partition(".")[0] in {"PyQt5", "PySide2", "qtpy"} for name in sys.modules)


@pytest.mark.usefixtures("alias_cleanup")
def test_pyside_aliases_and_opt_in():
    compat.install(("PySide2",), qtpy=False)
    from PySide2.QtCore import Property, Signal, Slot, qVersion
    assert (Property, Signal, Slot) == (QtCore.pyqtProperty, QtCore.pyqtSignal, QtCore.pyqtSlot)
    assert qVersion() == "5.15.2"
    assert "qtpy" not in sys.modules and "PyQt5" not in sys.modules


@pytest.mark.usefixtures("alias_cleanup")
def test_uninstall_leaves_replacement_registration(monkeypatch):
    compat.install()
    importlib.import_module("PyQt5.QtCore")
    fake = ModuleType("PyQt5.QtCore")
    monkeypatch.setitem(sys.modules, "PyQt5.QtCore", fake)
    compat.uninstall()
    assert sys.modules["PyQt5.QtCore"] is fake
    # monkeypatch would otherwise restore the original, now uninstalled alias.
    monkeypatch.undo()
    sys.modules.pop("PyQt5.QtCore", None)


def test_alias_is_absent_in_plain_process():
    result = subprocess.run([sys.executable, "-c",
                             "import kestrelui, kestrelui.compat, sys; "
                             "assert all(x not in sys.modules for x in ('PyQt5','PySide2','qtpy')); "
                             "assert not any(type(x).__module__ == 'kestrelui.compat' for x in sys.meta_path)"],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("status", [0, 7, 42])
@pytest.mark.parametrize("path_style", ["relative", "absolute"])
def test_run_script_main_argv_sibling_and_exit(tmp_path, status, path_style):
    script = tmp_path / "my app.py"
    (tmp_path / "local_settings.py").write_text(f"EXIT_STATUS = {status}\n")
    script.write_text(
        "import sys\nfrom local_settings import EXIT_STATUS\n"
        "from PyQt5.QtWidgets import QApplication\nfrom kestrelui import QtWidgets\n"
        "assert QApplication is QtWidgets.QApplication\n"
        "assert __name__ == '__main__'\nassert __package__ == ''\n"
        "print(repr(sys.argv))\nraise SystemExit(EXIT_STATUS)\n"
    )
    path = f"./{script.name}" if path_style == "relative" else str(script)
    # Other tests pass PYTHONPATH relative to the checkout. This process changes cwd.
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")}
    result = subprocess.run(
        [sys.executable, "-m", "kestrelui.run", path, "--mode", "two words"],
        cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == status, result.stderr
    assert result.stdout == repr([path, "--mode", "two words"]) + "\n"


@pytest.mark.usefixtures("alias_cleanup")
def test_pyqt5_toolbar_module_for_backend_detection():
    from kestrelui.widgets import QToolBar

    native_module = QToolBar.__module__
    compat.install(qtpy=False)
    from PyQt5.QtWidgets import QToolBar as AliasedToolBar

    class BackendToolbar(AliasedToolBar):
        pass

    assert AliasedToolBar is QToolBar
    assert BackendToolbar.__mro__[1].__module__ == "PyQt5.QtWidgets"
    compat.uninstall()
    assert QToolBar.__module__ == native_module
