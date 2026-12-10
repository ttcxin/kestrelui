"""Regression tests for text editing, the shell, and tree indicators."""

import runpy
from pathlib import Path

import pytest

from kestrelui.core import QPoint, Qt, QTimer
from kestrelui.gui import QStandardItem, QStandardItemModel
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import (
    QDialogButtonBox, QFileDialog, QInputDialog, QLineEdit, QMenu, QMessageBox, QPlainTextEdit,
    QTextBrowser, QTextEdit, QTreeView,
)


def _actions(menu):
    return [("-" if action.isSeparator() else action.text().replace("&", ""), action.isEnabled())
            for action in menu.actions()]


@pytest.mark.parametrize("editor_type", (QPlainTextEdit, QTextEdit))
@pytest.mark.parametrize("selection", (False, True))
@pytest.mark.parametrize("clipboard", ("", "paste me"))
@pytest.mark.parametrize("read_only", (False, True))
def test_standard_editor_menu(app, editor_type, selection, clipboard, read_only):
    editor = editor_type()
    editor.show()
    editor.setFocus()
    QTest.keyClicks(editor, "words")
    if selection:
        editor.selectAll()
    editor.setReadOnly(read_only)
    app.clipboard().setText(clipboard)
    menu = editor.createStandardContextMenu()
    assert isinstance(menu, QMenu)
    if read_only:
        assert _actions(menu) == [("Copy", selection), ("Select All", True)]
    else:
        assert _actions(menu) == [
            ("Undo", True), ("Redo", False), ("-", True), ("Cut", selection),
            ("Copy", selection), ("Paste", bool(clipboard)), ("Delete", selection),
            ("-", True), ("Select All", True),
        ]
    QTest.mouseClick(editor.viewport(), Qt.RightButton)
    popup = app.activePopupWidget()
    assert isinstance(popup, QMenu)
    assert _actions(popup) == _actions(menu)
    QTest.keyClick(popup, Qt.Key_Escape)
    assert app.activePopupWidget() is None


@pytest.mark.parametrize("editor_type", (QPlainTextEdit, QTextEdit))
def test_menu_delete_undo_and_redo(app, editor_type):
    editor = editor_type()
    editor.setPlainText("a line")
    editor.selectAll()
    menu = editor.createStandardContextMenu()
    menu.actions()[6].trigger()
    assert editor.toPlainText() == ""
    menu = editor.createStandardContextMenu()
    assert not menu.actions()[-1].isEnabled()
    menu.actions()[0].trigger()
    assert editor.toPlainText() == "a line"
    menu = editor.createStandardContextMenu()
    assert menu.actions()[1].isEnabled()
    menu.actions()[1].trigger()
    assert editor.toPlainText() == ""


def test_browser_copies_link_location(app):
    browser = QTextBrowser()
    browser.setHtml('<a href="https://example.test/guide">The guide</a> with more text')
    browser.show()
    app.processEvents()
    point = next(QPoint(x, y) for y in range(26) for x in range(90)
                 if browser.anchorAt(QPoint(x, y)))
    assert len(browser.createStandardContextMenu().actions()) == 2
    QTest.mouseClick(browser.viewport(), Qt.RightButton, pos=point)
    popup = app.activePopupWidget()
    assert _actions(popup)[-1] == ("Copy Link Location", True)
    popup.actions()[-1].trigger()
    assert app.clipboard().text() == "https://example.test/guide"


@pytest.mark.parametrize("ending", (Qt.Key_Return, Qt.Key_Enter))
@pytest.mark.parametrize("initial", ("", "replace me", "replace\nme"))
def test_multiline_input_selects_initial_and_ctrl_return_accepts(app, ending, initial):
    observed = []

    def fill():
        modal = app.activeModalWidget()
        editor = modal.findChild(QPlainTextEdit)
        observed.append(editor.textCursor().selection().toPlainText())
        QTest.keyClicks(editor, "first")
        QTest.keyClick(editor, Qt.Key_Return)
        observed.append(modal.isVisible())
        QTest.keyClicks(editor, "second")
        QTest.keyClick(editor, ending, Qt.ControlModifier)
        if modal.isVisible():
            QTest.mouseClick(modal.findChild(QDialogButtonBox).button(QDialogButtonBox.Cancel))

    QTimer.singleShot(0, fill)
    assert QInputDialog.getMultiLineText(None, "Prompt", "Lines", initial) == ("first\nsecond", True)
    assert observed == [initial, True]


@pytest.mark.parametrize("expanded", (False, True))
@pytest.mark.parametrize("direction", (Qt.LeftToRight, Qt.RightToLeft))
def test_tree_double_click_on_indicator_only_toggles(app, expanded, direction):
    model = QStandardItemModel(0, 1)
    parent = QStandardItem("Parent")
    parent.appendRow(QStandardItem("Child"))
    model.appendRow(parent)
    tree = QTreeView()
    tree.setLayoutDirection(direction)
    tree.setModel(model)
    tree.setEditTriggers(tree.DoubleClicked | tree.SelectedClicked)
    tree.setHeaderHidden(True)
    tree.resize(300, 180)
    tree.show()
    app.processEvents()
    index = model.index(0, 0)
    tree.setExpanded(index, expanded)
    app.processEvents()
    text = tree.visualRect(index)
    x = text.left() - 10 if direction == Qt.LeftToRight else text.right() + 10
    point = QPoint(x, text.center().y())
    double_clicked = QSignalSpy(tree.doubleClicked)
    toggled = QSignalSpy(tree.collapsed if expanded else tree.expanded)
    QTest.mouseDClick(tree.viewport(), pos=point)
    assert tree.isExpanded(index) is not expanded
    assert toggled == [[index]]
    assert not double_clicked
    assert not tree.viewport().findChildren(QLineEdit)
    assert tree.hasFocus()


@pytest.fixture
def editor_shell(app):
    """Load and show the public text editor example."""
    path = Path(__file__).resolve().parents[2] / "examples" / "text_editor_shell.py"
    window = runpy.run_path(str(path))["build_window"]()
    window.show()
    app.processEvents()
    window.centralWidget().setFocus()
    return window


def test_shell_edit_and_save_as(app, editor_shell, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    window = editor_shell
    editor = window.centralWidget()
    assert isinstance(editor, QPlainTextEdit)
    QTest.keyClicks(editor, "first")
    QTest.keyClick(editor, Qt.Key_Return)
    QTest.keyClicks(editor, "second")
    assert "*" in window.windowTitle()
    assert window.statusBar().currentMessage() == "2:7"
    calls = []

    def save():
        modal = app.activeModalWidget()
        calls.append(isinstance(modal, QFileDialog))
        field = modal.findChild(QLineEdit, "fileNameEdit")
        QTest.keyClicks(field, "notes.txt")
        QTest.keyClick(field, Qt.Key_Return)
        if modal.isVisible():
            modal.reject()

    QTimer.singleShot(10, save)
    QTest.keyClick(editor, Qt.Key_S, Qt.ControlModifier | Qt.ShiftModifier)
    QTest.qWait(0)
    assert calls == [True]
    assert (tmp_path / "notes.txt").read_text() == "first\nsecond"
    assert "*" not in window.windowTitle()
    assert "notes.txt" in window.windowTitle()
    assert not editor.document().isModified()


@pytest.mark.parametrize("choice", (QMessageBox.Cancel, QMessageBox.Discard, QMessageBox.Save))
def test_shell_modified_close_decisions(app, editor_shell, choice, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    window = editor_shell
    editor = window.centralWidget()
    QTest.keyClicks(editor, "work")
    seen = []

    def choose():
        question = app.activeModalWidget()
        seen.append(isinstance(question, QMessageBox))
        if choice == QMessageBox.Save:
            def choose_path():
                dialog = app.activeModalWidget()
                seen.append(isinstance(dialog, QFileDialog))
                entry = dialog.findChild(QLineEdit, "fileNameEdit")
                QTest.keyClicks(entry, "saved.txt")
                QTest.keyClick(entry, Qt.Key_Return)
                if dialog.isVisible():
                    dialog.reject()
            QTimer.singleShot(10, choose_path)
        QTest.mouseClick(question.button(choice))

    QTimer.singleShot(0, choose)
    assert window.close() == (choice != QMessageBox.Cancel)
    assert window.isVisible() == (choice == QMessageBox.Cancel)
    assert seen == ([True, True] if choice == QMessageBox.Save else [True])
    if choice == QMessageBox.Save:
        assert (tmp_path / "saved.txt").read_text() == "work"
