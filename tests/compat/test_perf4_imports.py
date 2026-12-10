"""Cold imports and public identity for the deferred packages."""

import importlib
import inspect
import os
import pickle
import subprocess
import sys
from textwrap import dedent

import pytest


@pytest.mark.parametrize("namespace,owner", [
    ("QtWidgets", "widgets"), ("QtGui", "gui"),
])
def test_deferred_exports_keep_public_identity(namespace, owner):
    compat = importlib.import_module("kestrelui." + namespace)
    native = importlib.import_module("kestrelui." + owner)
    assert set(compat.__all__) <= set(dir(compat))
    for name in set(compat.__all__).intersection(dir(native)):
        assert getattr(compat, name) is getattr(native, name), name


@pytest.mark.parametrize("name", [
    "QApplication", "QFormLayout", "QLabel", "QLineEdit", "QTableView", "QHeaderView",
    "QListView", "QTreeView", "QStyledItemDelegate", "QToolBar", "QFileDialog", "QFontDialog",
    "QGraphicsScene", "QGraphicsView", "QOpenGLWidget", "QStyleOptionViewItem", "QWizard",
    "QPlainTextDocumentLayout", "QCalendarWidget", "QAccessibleWidget",
])
def test_widget_class_inspection_and_pickle(name):
    from kestrelui import QtWidgets, widgets

    cls = getattr(QtWidgets, name)
    assert inspect.isclass(cls)
    assert getattr(widgets, name) is cls
    assert getattr(importlib.import_module(cls.__module__), cls.__name__) is cls
    assert pickle.loads(pickle.dumps(cls)) is cls


@pytest.mark.parametrize("package,unloaded,loaded", [
    ("kestrelui.QtWidgets", "kestrelui.widgets", "QWidget"),
    ("kestrelui.widgets", "kestrelui.widgets.graphics", "QGraphicsScene"),
    ("kestrelui.widgets", "kestrelui.widgets.opengl", "QOpenGLWidget"),
    ("kestrelui.widgets", "kestrelui.widgets.filedialog", "QFileDialog"),
    ("kestrelui.widgets", "kestrelui.widgets.calendarwidget", "QCalendarWidget"),
    ("kestrelui.widgets", "kestrelui.widgets.textedit", "QTextEdit"),
    ("kestrelui.gui", "kestrelui.gui.opengl", "QOpenGLContext"),
    ("kestrelui.gui", "kestrelui.gui.fontdatabase", "QFontDatabase"),
    ("kestrelui.gui", "kestrelui.gui.textdocument", "QTextDocument"),
    ("kestrelui.gui", "kestrelui.gui.movie", "QMovie"),
    ("kestrelui.gui.text", "kestrelui.gui.text.layout", "TextLayout"),
    ("kestrelui.core", "kestrelui.core.settings", "QSettings"),
])
def test_directory_lists_deferred_exports_without_loading(package, unloaded, loaded):
    subprocess.run([sys.executable, "-c", dedent(f"""
        import importlib
        import sys
        package = importlib.import_module({package!r})
        assert {unloaded!r} not in sys.modules
        assert {loaded!r} in dir(package)
        assert {unloaded!r} not in sys.modules
        value = getattr(package, {loaded!r})
        assert {unloaded!r} in sys.modules
        assert value is getattr(package, {loaded!r})
    """)], check=True, timeout=15)


@pytest.mark.parametrize("preloaded", [False, True])
def test_alias_activation_and_restore_before_optional_imports(preloaded):
    subprocess.run([sys.executable, "-c", dedent(f"""
        import pickle
        import sys
        from kestrelui import compat

        if {preloaded!r}:
            from kestrelui import QtCore
            from kestrelui.widgets.toolbar import QToolBar
        compat.install(qtpy=False)
        if not {preloaded!r}:
            assert 'kestrelui.core' not in sys.modules
            assert 'kestrelui.QtCore' not in sys.modules
        from PyQt5 import QtCore, QtWidgets
        if not {preloaded!r}:
            assert 'kestrelui.widgets.toolbar' not in sys.modules
        from kestrelui.widgets.toolbar import QToolBar
        assert QtCore.qVersion() == compat.QT_COMPAT_VERSION
        assert QtCore.QLibraryInfo.version().toString() == compat.QT_COMPAT_VERSION
        assert QToolBar is QtWidgets.QToolBar
        assert QToolBar.__module__ == 'PyQt5.QtWidgets'
        assert pickle.loads(pickle.dumps(QToolBar)) is QToolBar
        compat.uninstall()
        assert QtCore.QT_VERSION == QtCore.PYQT_VERSION == 0x000100
        assert QtCore.QLibraryInfo.version().toString() == '0.1.0'
        assert QToolBar.__module__ == 'kestrelui.widgets.toolbar'
    """)], check=True, timeout=15)


def test_application_construction_defers_font_discovery_and_unicode_tables():
    subprocess.run([sys.executable, "-c", dedent("""
        import sys

        from kestrelui.QtWidgets import QApplication
        from kestrelui.gui.text.fonts import FontResolver, FontSpec

        app = QApplication([])
        resolver = FontResolver()
        assert resolver._font_manager is None
        for module in ('segmentation', 'linebreak', 'bidi'):
            assert 'kestrelui.gui.text._data.' + module not in sys.modules
        assert 'kestrelui.widgets.tableview' not in sys.modules
        resolver.primary(FontSpec())
        assert resolver._font_manager is not None
        from kestrelui.gui.text.graphemes import grapheme_boundaries
        assert grapheme_boundaries('a\u0301') == (0, 2)
        assert 'kestrelui.gui.text._data.segmentation' in sys.modules
    """)], check=True, timeout=15, env=os.environ | {"KESTRELUI_PLATFORM": "offscreen"})


def test_widget_wildcard_keeps_implicit_exports():
    subprocess.run([sys.executable, "-c", dedent("""
        import sys
        import kestrelui.widgets as widgets

        assert not hasattr(widgets, '__all__')
        assert 'kestrelui.widgets.tableview' not in sys.modules
        from kestrelui.widgets import *
        assert globals()['QTableView'] is widgets.QTableView
        assert vars(widgets)['QTableView'] is QTableView
        assert not hasattr(widgets, '__all__')
    """)], check=True, timeout=15)
