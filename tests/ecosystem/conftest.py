"""Use the original ecosystem packages with KestrelUI as the PyQt5 binding."""

import importlib
import importlib.util

import pytest


@pytest.fixture(scope="session")
def library():
    """Skip absent distributions while surfacing compatibility import failures."""
    from kestrelui import compat

    available = {
        name for name in ("guietta", "magicgui", "matplotlib", "pyqt5_math_widget", "pyqtgraph",
                     "qdarkstyle", "qdarktheme", "qtawesome", "qtconsole", "qtpy",
                     "qtpynodeeditor", "superqt")
        if importlib.util.find_spec(name) is not None
    }
    with pytest.MonkeyPatch.context() as env:
        env.setenv("QT_API", "pyqt5")
        env.setenv("PYQTGRAPH_QT_LIB", "PyQt5")

        def load(name):
            if name not in available:
                pytest.skip(f"{name} is absent from the ecosystem environment")
            compat.install(qtpy=False)
            return importlib.import_module(name)

        yield load
    if available:
        compat.uninstall()


@pytest.fixture(scope="module", autouse=True)
def check_gui_callbacks():
    """Surface exceptions dispatched asynchronously by the GUI event loop."""
    import sys
    import traceback

    errors = []

    def record(*error):
        errors.append("".join(traceback.format_exception(*error)))

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "excepthook", record)
        yield
    assert not errors, "\n".join(errors)
