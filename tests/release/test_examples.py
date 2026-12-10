"""Run the six independent examples and drive representative user workflows."""

import ast
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import subprocess
import sys

import pytest

from kestrelui.QtCore import QPoint, QSettings, Qt, QTimer
from kestrelui.QtWidgets import QDialog, QDialogButtonBox, QLineEdit, QMessageBox
from kestrelui.test import QTest, grabWindow, offscreen

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "pyqt5_style"
SOURCE = EXAMPLES.parents[1] / "src"
PROGRAMS = ["todo", "calculator", "log_viewer", "table_editor", "settings_dialog", "painter_demo"]


def _example(program):
    spec = spec_from_file_location(program, EXAMPLES / f"{program}.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("program", PROGRAMS)
def test_example_runs_for_thirty_frames(program, tmp_path):
    path = EXAMPLES / f"{program}.py"
    allowed = {"kestrelui.QtCore", "kestrelui.QtGui", "kestrelui.QtWidgets"}
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            assert all(not alias.name.startswith("kestrelui") for alias in node.names)
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("kestrelui"):
            assert node.module in allowed and node.level == 0
    env = dict(os.environ, KESTRELUI_PLATFORM="offscreen", KESTRELUI_ANIMATIONS="0",
               XDG_CONFIG_HOME=str(tmp_path), PYTHONPATH=str(SOURCE))
    result = subprocess.run(
        [sys.executable, str(path), "--frames", "30"],
        cwd=tmp_path, capture_output=True, text=True, env=env, timeout=15,
    )
    assert result.returncode == 0 and "Traceback" not in result.stderr, result.stderr


def test_opengl_cube_runs_for_thirty_frames_without_gl(tmp_path):
    env = dict(os.environ, KESTRELUI_PLATFORM="offscreen", KESTRELUI_OPENGL="0",
               KESTRELUI_ANIMATIONS="0", XDG_CONFIG_HOME=str(tmp_path), PYTHONPATH=str(SOURCE))
    result = subprocess.run(
        [sys.executable, str(EXAMPLES.parent / "opengl_cube.py"), "--frames", "30"],
        cwd=tmp_path, capture_output=True, text=True, env=env, timeout=15,
    )
    assert result.returncode == 0 and "Traceback" not in result.stderr, result.stderr
    assert "OpenGL unavailable: disabled by KESTRELUI_OPENGL" in result.stderr


def test_add_todo_and_reopen_settings(tmp_path):
    filename = str(tmp_path / "todo.ini")
    example = _example("todo")
    with offscreen() as app:
        window = example.TodoList(QSettings(filename, QSettings.IniFormat))
        window.show()
        app.processEvents()
        QTest.mouseClick(window.entry)
        QTest.keyClicks(window.entry, "Buy bread")
        QTest.keyClick(window.entry, Qt.Key_Return)
        assert window.tasks.count() == 1
        assert window.tasks.item(0).text() == "Buy bread"
        reopened = example.TodoList(QSettings(filename, QSettings.IniFormat))
        assert reopened.tasks.item(0).text() == "Buy bread"
        QTest.mouseClick(window.remove)
        assert window.tasks.count() == 0


def test_enter_calculation_using_keyboard_and_button():
    with offscreen() as app:
        window = _example("calculator").Calculator()
        window.show()
        app.processEvents()
        QTest.keyClicks(window, "12")
        QTest.mouseClick(window.buttons["×"])
        QTest.keyClick(window, Qt.Key_3)
        QTest.keyClick(window, Qt.Key_Return)
        assert window.display.text() == "36"


def test_filter_and_open_table_context_menu():
    with offscreen() as app:
        window = _example("table_editor").TableEditor()
        window.show()
        app.processEvents()
        QTest.mouseClick(window.search)
        QTest.keyClicks(window.search, "lamp")
        assert window.proxy.rowCount() == 2
        index = window.proxy.index(0, 0)
        assert index.data() == "Desk lamp"
        pos = window.table.visualRect(index).center()
        QTest.mouseClick(window.table.viewport(), Qt.RightButton, pos=pos)
        assert window.menu.isVisible() and window.remove_row.isEnabled()
        QTest.keyClick(window.menu, Qt.Key_Escape)
        assert not window.menu.isVisible()


def test_log_viewer_opens_file_and_tails_new_output(tmp_path):
    filename = tmp_path / "example.log"
    filename.write_text("Starting up\n", encoding="utf-8")
    with offscreen() as app:
        window = _example("log_viewer").LogViewer()
        window.show()
        app.processEvents()

        def select_file():
            chooser = app.activeModalWidget()
            try:
                field = chooser.findChild(QLineEdit, "fileNameEdit")
                field.setText(str(filename))
                QTest.keyClick(field, Qt.Key_Return)
            finally:
                if chooser.isVisible():
                    chooser.reject()

        QTimer.singleShot(15, select_file)
        QTest.keyClick(window, Qt.Key_O, Qt.ControlModifier)
        assert window.editor.toPlainText() == "Starting up"
        with filename.open("a", encoding="utf-8") as stream:
            stream.write("Tail entry\n")
        QTest.qWait(window.tail.interval() + 40)
        assert "Tail entry" in window.editor.toPlainText()
        assert window.statusBar().currentMessage().startswith("Following example.log")


def test_preferences_validation_tabs_and_accept():
    with offscreen() as app:
        window = _example("settings_dialog").Preferences()
        window.show()
        app.processEvents()
        observed = []

        def dismiss_warning():
            message = app.activeModalWidget()
            try:
                observed.append(message.windowTitle())
                QTest.mouseClick(message.button(QMessageBox.Ok))
            finally:
                if message.isVisible():
                    message.reject()

        QTimer.singleShot(15, dismiss_warning)
        QTest.mouseClick(window.buttons.button(QDialogButtonBox.Ok))
        assert observed == ["Display name required"] and window.isVisible()
        QTest.mouseClick(window.name)
        QTest.keyClicks(window.name, "Pat")
        tab = window.tabs.tabBar()
        QTest.mouseClick(tab, pos=tab.tabRect(1).center())
        QTest.mouseClick(window.digest, pos=QPoint(8, window.digest.height() // 2))
        assert not window.hour.isEnabled()
        QTest.mouseClick(window.buttons.button(QDialogButtonBox.Ok))
        assert window.result() == QDialog.Accepted
        assert window.values == {"name": "Pat", "language": "English", "digest_hour": None}


def test_draw_and_clear_using_real_mouse_events():
    with offscreen() as app:
        window = _example("painter_demo").SketchPad()
        window.show()
        app.processEvents()
        point = QPoint(110, 100)
        before = grabWindow(window).pixelColor(point)
        QTest.mousePress(window, pos=QPoint(60, 100))
        QTest.mouseMove(window, point)
        QTest.mouseRelease(window, pos=QPoint(160, 100))
        assert window.strokes[0].elementCount() == 3
        assert grabWindow(window).pixelColor(point) != before
        QTest.mouseClick(window, Qt.RightButton, pos=point)
        assert window.strokes == []
        assert grabWindow(window).pixelColor(point) == before
