"""Verify deferred dependencies in a clean interpreter."""

import os
import subprocess
import sys
from textwrap import dedent

import pytest


def _run(script):
    env = os.environ | {"KESTRELUI_PLATFORM": "offscreen", "SDL_VIDEODRIVER": "offscreen"}
    subprocess.run([sys.executable, "-c", dedent(script)], env=env, check=True, timeout=30)


@pytest.mark.parametrize("alias", [False, True])
def test_form_first_frame_needs_no_numpy_or_locale(alias):
    _run(f"""
        import sys

        if {alias!r}:
            from kestrelui.compat import install
            install(qtpy=False)
            from PyQt5 import QtWidgets
        else:
            from kestrelui import QtWidgets
        from tools.bench.vs_pyqt5._startup import first_frame

        app = QtWidgets.QApplication([])
        form = first_frame(app, QtWidgets)
        assert 'numpy' not in sys.modules
        assert 'kestrelui.core.locale' not in sys.modules
        assert form.locale() == QtWidgets.QLineEdit().locale()
        assert 'kestrelui.core.locale' in sys.modules
        assert 'numpy' not in sys.modules

        image = form.grab().toImage()
        assert image.pixelColor(0, 0) == form.palette().window().color()
        assert 'numpy' in sys.modules
    """)


@pytest.mark.parametrize("module,name,dependency", [
    ("kestrelui.gui.brush", "np", "numpy"),
    ("kestrelui.gui.colorspace", "np", "numpy"),
    ("kestrelui.gui.icon", "np", "numpy"),
    ("kestrelui.gui.image", "np", "numpy"),
    ("kestrelui.widgets.widget", "QLocale", "kestrelui.core.locale"),
])
def test_deferred_module_binding_survives_wildcard(module, name, dependency):
    _run(f"""
        import sys
        from importlib import import_module
        module = import_module({module!r})
        assert {name!r} in dir(module)
        assert {dependency!r} not in sys.modules
        namespace = {{}}
        exec("from " + {module!r} + " import *", namespace)
        assert namespace[{name!r}] is getattr(module, {name!r})
        assert {dependency!r} in sys.modules
    """)


@pytest.mark.parametrize("action", ["environment", "default", "equivalent"])
def test_first_locale_change_during_reparenting(action):
    _run(f"""
        import os
        import sys

        from kestrelui.QtCore import QEvent
        from kestrelui.QtWidgets import QApplication, QWidget

        class Child(QWidget):
            changes = []

            def event(self, event):
                if event.type() == QEvent.ParentChange:
                    if {action!r} == "default":
                        from kestrelui.QtCore import QLocale
                        QLocale.setDefault(QLocale("de_DE"))
                    else:
                        os.environ["LC_ALL"] = "C.UTF-8" if {action!r} == "equivalent" else "de_DE"
                elif event.type() == QEvent.LocaleChange:
                    self.changes.append(self.locale().name())
                return super().event(event)

        os.environ["LC_ALL"] = "C"
        app = QApplication([])
        parent, child = QWidget(), Child()
        assert "kestrelui.core.locale" not in sys.modules
        child.setParent(parent)
        assert child.changes == ([] if {action!r} == "equivalent" else ["de_DE"])
    """)
