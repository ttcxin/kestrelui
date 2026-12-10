"""Regression tests for the Qt 6 module layouts and shared implementations."""

import importlib
import os
from pathlib import Path
import subprocess
import sys

import pytest

from kestrelui import QtCore, QtGui, QtSvg, QtWidgets, compat
from kestrelui._port_rewrite import rewrite
from kestrelui.qt6._views import BINDING_MODULES
from kestrelui.test import QTest, offscreen


@pytest.fixture
def aliases():
    compat.install(compat.BINDINGS)
    yield
    compat.uninstall()


@pytest.mark.parametrize("binding", BINDING_MODULES)
def test_layout_and_public_exports(aliases, binding):
    for name in BINDING_MODULES[binding]:
        module = importlib.import_module(f"{binding}.{name}")
        for export in module.__all__:
            assert hasattr(module, export), (name, export)

    def moved(name, original, destination, expected):
        old = importlib.import_module(f"{binding}.{original}")
        new = importlib.import_module(f"{binding}.{destination}")
        assert getattr(new, name) is expected
        namespace = {}
        with pytest.raises(ImportError):
            exec(f"from {old.__name__} import {name}", namespace)

    for name in ("QAction", "QActionGroup", "QShortcut", "QUndoCommand", "QUndoStack", "QUndoGroup"):
        moved(name, "QtWidgets", "QtGui", getattr(QtWidgets, name))
    if binding == "PyQt6":
        moved("QFileSystemModel", "QtWidgets", "QtGui", QtWidgets.QFileSystemModel)
    else:
        from PySide6.QtWidgets import QFileSystemModel
        assert QFileSystemModel is QtWidgets.QFileSystemModel

    moved("QOpenGLWidget", "QtWidgets", "QtOpenGLWidgets", QtWidgets.QOpenGLWidget)
    moved("QOpenGLShader", "QtGui", "QtOpenGL", QtGui.QOpenGLShader)
    moved("QOpenGLFramebufferObject", "QtGui", "QtOpenGL", QtGui.QOpenGLFramebufferObject)
    for name in ("QSvgWidget", "QGraphicsSvgItem"):
        moved(name, "QtSvg", "QtSvgWidgets", getattr(QtSvg, name))
    moved("QState", "QtCore", "QtStateMachine", QtCore.QState)
    moved("QStateMachine", "QtCore", "QtStateMachine", QtCore.QStateMachine)
    for module, name in (("QtCore", "QRegExp"), ("QtCore", "QTextCodec"),
                         ("QtGui", "QRegExpValidator"), ("QtGui", "QTouchDevice"),
                         ("QtWidgets", "QDesktopWidget"), ("QtWidgets", "QDirModel")):
        with pytest.raises(ImportError):
            exec(f"from {binding}.{module} import {name}", {})


@pytest.mark.parametrize(("api", "version"), [("pyqt6", "6.8.2"), ("pyside6", "6.8.3")])
def test_builtin_qtpy(monkeypatch, aliases, api, version):
    monkeypatch.setenv("QT_API", api)
    import qtpy
    from qtpy import QtCore as Core, QtGui as Gui, QtWidgets as Widgets

    assert qtpy.API_NAME.lower() == api
    assert qtpy.QT6 and not qtpy.QT5
    assert qtpy.QT_VERSION == Core.__version__ == Core.qVersion() == version
    assert Core.Signal is QtCore.Signal
    assert Gui.QAction is Widgets.QAction is QtWidgets.QAction


def test_versions_and_feature_import(aliases):
    from PyQt5 import QtCore as V5
    from PyQt6 import QtCore as V6
    from PySide6 import QtCore as Side, __version__

    assert V5.QT_VERSION_STR == V5.qVersion() == "5.15.2"
    assert V6.QT_VERSION_STR == V6.qVersion() == V6.__version__ == "6.8.2"
    assert V6.PYQT_VERSION_STR == "6.8.1"
    assert Side.__version__ == __version__ == Side.qVersion() == "6.8.3"
    with pytest.raises(ImportError, match="does not support PySide6 __feature__"):
        exec("from __feature__ import snake_case, true_property", {})


def test_shiboken_validity_and_pointer_limits(aliases):
    import shiboken6

    obj = QtCore.QObject()
    assert shiboken6.isValid(obj)
    shiboken6.delete(obj)
    assert not shiboken6.isValid(obj)
    for call in (lambda: shiboken6.getCppPointer(obj),
                 lambda: shiboken6.wrapInstance(0, QtCore.QObject),
                 lambda: shiboken6.dump(obj)):
        with pytest.raises(NotImplementedError, match="KestrelUI"):
            call()


def test_qt6_input_uses_fractional_coordinates(aliases):
    from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
    from PyQt6.QtGui import QEnterEvent, QHoverEvent, QMouseEvent, QPointerEvent, QSinglePointEvent, QWheelEvent

    local = QPointF(2.25, 3.75)
    scene = QPointF(12.25, 13.75)
    screen = QPointF(22.25, 23.75)
    mouse = QMouseEvent(QEvent.Type.MouseMove, local, scene, screen,
                        Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    enter = QEnterEvent(local, scene, screen)
    hover = QHoverEvent(QEvent.Type.HoverMove, local, screen, QPointF())
    wheel = QWheelEvent(local, screen, QPoint(), QPoint(), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    for event in (mouse, enter, hover, wheel):
        assert isinstance(event, (QSinglePointEvent, QPointerEvent))
        assert event.position() == local and event.globalPosition() == screen
        event.position().setX(99)
        assert event.position() == local
    assert mouse.scenePosition() == enter.scenePosition() == scene


def test_key_combination_and_shortcut_dispatch(aliases):
    from PyQt6.QtCore import QKeyCombination, Qt
    from PyQt6.QtGui import QKeySequence, QShortcut

    key, modifier = Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier
    combination = modifier | key
    assert isinstance(combination, QKeyCombination)
    assert combination == key | modifier == Qt.Modifier.CTRL | key
    assert combination.key() == key and combination.keyboardModifiers() == modifier
    assert QKeyCombination.fromCombined(combination.toCombined()) == combination
    assert Qt.MouseButton.MiddleButton.value == 4
    with offscreen() as app:
        window = QtWidgets.QWidget()
        activations = []
        shortcut = QShortcut(QKeySequence(combination), window, lambda: activations.append(True),
                             Qt.ShortcutContext.WidgetShortcut)
        assert shortcut.context() == Qt.ShortcutContext.WidgetShortcut
        window.show()
        window.setFocus()
        app.processEvents()
        QTest.keyClick(window, key, modifier)
        assert activations == [True]


@pytest.mark.parametrize(("before", "after"), [
    ("import PyQt6.QtGui", "import kestrelui.qt6.QtGui, kestrelui.qt6 as PyQt6"),
    ("from PyQt6.QtGui import QAction", "from kestrelui.qt6.QtGui import QAction"),
    ("from PySide6.QtUiTools import QUiLoader", "from kestrelui.qt6.pyside.QtUiTools import QUiLoader"),
    ("from PySide2.QtCore import Signal", "from kestrelui.QtCore import Signal"),
    ("import shiboken6", "import kestrelui.shiboken6 as shiboken6"),
    ("from shiboken6 import isValid", "from kestrelui.shiboken6 import isValid"),
    ("loader = importlib.import_module('PySide6.QtUiTools')",
     "loader = importlib.import_module('kestrelui.qt6.pyside.QtUiTools')"),
])
def test_port_import_rewrites(before, after):
    result, _, _ = rewrite((before + "  # retain\n").encode(), "app.py")
    assert result == (after + "  # retain\n").encode()
    assert rewrite(result, "app.py")[0] == result


def test_port_check_detects_all_bindings(tmp_path):
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")}
    script = tmp_path / "app.py"
    command = [sys.executable, "-m", "kestrelui.port", "--check", str(script)]
    for name in ("PyQt5", "PyQt6", "PySide2", "PySide6", "shiboken6"):
        script.write_text(f"import {name}\n", encoding="utf-8")
        assert subprocess.run(command, env=env, capture_output=True).returncode == 1


def test_quiloader_reuses_designer_builder_for_paths_and_devices(aliases, tmp_path):
    from PySide6.QtCore import QBuffer, QDir, QIODevice
    from PySide6.QtUiTools import QUiLoader, loadUiType

    form = b'<ui version="4.0"><class>Form</class><widget class="QWidget" name="form"/></ui>'
    (tmp_path / "form.ui").write_bytes(form)
    with offscreen():
        parent = QtWidgets.QWidget()
        loader = QUiLoader()
        loader.setWorkingDirectory(QDir(str(tmp_path)))
        widget = loader.load("form.ui", parent)
        assert widget.parent() is parent
        assert widget.objectName() == "form"
        buffer = QBuffer()
        buffer.setData(form)
        assert buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        assert loader.load(buffer).objectName() == "form"
        ui, base = loadUiType(tmp_path / "form.ui")
        assert base is QtWidgets.QWidget
        compiled = base()
        ui().setupUi(compiled)
        assert compiled.objectName() == widget.objectName()


def test_color_scheme_follows_palette_and_restores_default(aliases):
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor, QGuiApplication, QPalette
    from kestrelui.test import QSignalSpy

    assert {scheme.name: scheme.value for scheme in Qt.ColorScheme} == {
        "Unknown": 0, "Light": 1, "Dark": 2}
    with offscreen():
        hints = QGuiApplication.styleHints()
        changes = QSignalSpy(hints.colorSchemeChanged)
        assert hints.colorScheme() == Qt.ColorScheme.Light
        hints.setColorScheme(Qt.ColorScheme.Dark)
        assert hints.colorScheme() == Qt.ColorScheme.Dark
        palette = QGuiApplication.palette()
        assert palette.color(QPalette.ColorRole.Window).lightness() < 128
        hints.setColorScheme(Qt.ColorScheme.Dark)
        assert changes == [[Qt.ColorScheme.Dark]]
        palette.setColor(QPalette.ColorRole.Window, QColor("#f0f0f0"))
        QGuiApplication.setPalette(palette)
        assert hints.colorScheme() == Qt.ColorScheme.Light
        hints.setColorScheme(Qt.ColorScheme.Dark)
        hints.unsetColorScheme()
        assert hints.colorScheme() == Qt.ColorScheme.Light
        assert changes == [[Qt.ColorScheme.Dark], [Qt.ColorScheme.Light],
                           [Qt.ColorScheme.Dark], [Qt.ColorScheme.Light]]


def test_pyqt6_color_scheme_demo_paints_both_schemes(aliases, monkeypatch):
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor
    from PyQt6.QtWidgets import QApplication, QLabel, QPushButton

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "examples/qt6_style"))
    from color_scheme import create_window

    with offscreen():
        app = QApplication.instance()
        for scheme, text, color in ((Qt.ColorScheme.Light, "Light scheme", "#e1f5f1"),
                                    (Qt.ColorScheme.Dark, "Dark scheme", "#183944")):
            app.styleHints().setColorScheme(scheme)
            window = create_window(app)
            window.resize(300, 140)
            window.show()
            app.processEvents()
            label = window.findChild(QLabel)
            assert label.text() == text
            assert label.grab().toImage().pixelColor(8, 8) == QColor(color)
            QTest.mouseClick(window.findChild(QPushButton))
            assert label.text() != text
            assert label.grab().toImage().pixelColor(8, 8) != QColor(color)
            window.close()


def test_svg_option_namespace_has_qt6_scoped_flags(aliases):
    from PyQt6.QtSvg import QtSvg
    from PySide6.QtSvg import QtSvg as SideSvg

    assert SideSvg is QtSvg
    assert QtSvg.Option.NoOption.value == 0
    assert (QtSvg.Option.Tiny12FeaturesOnly | QtSvg.Option.AssumeTrustedSource).value == 3


def test_theme_icon_enum_uses_existing_icon_lookup(aliases, monkeypatch):
    from PySide6.QtGui import QColor, QIcon, QPixmap

    pixmap = QPixmap(12, 12)
    pixmap.fill(QColor("red"))
    monkeypatch.setattr(QIcon, "_themes", {"document-properties": QIcon(pixmap)})
    assert QIcon.ThemeIcon.DocumentProperties.value == 12
    assert QIcon.hasThemeIcon(QIcon.ThemeIcon.DocumentProperties)
    icon = QIcon.fromTheme(QIcon.ThemeIcon.DocumentProperties)
    assert icon.name() == "document-properties"
    assert icon.pixmap(12, 12).toImage().pixelColor(5, 5) == QColor("red")


def test_pyside6_line_edit_echo_mode_constructor(aliases):
    from PySide6.QtWidgets import QLineEdit

    with offscreen():
        edit = QLineEdit("secret", echoMode=QLineEdit.EchoMode.Password)
        assert edit.echoMode() == QLineEdit.EchoMode.Password
        assert edit.text() == "secret"
        assert "secret" not in edit.displayText()
