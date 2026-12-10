"""Application chrome, dock topology, and widget ownership checks."""

import itertools

import pytest

from kestrelui.core import QPoint, QSize, Qt
from kestrelui.test import QSignalSpy, QTest, offscreen
from kestrelui.widgets import (
    QAction, QDockWidget, QLabel, QLineEdit, QMainWindow, QMenu, QPushButton, QTabBar, QToolBar,
    QToolButton, QWidget, QWidgetAction,
)


_DOCK_EDGES = (Qt.LeftDockWidgetArea, Qt.RightDockWidgetArea, Qt.TopDockWidgetArea, Qt.BottomDockWidgetArea)


@pytest.mark.parametrize("edge", _DOCK_EDGES)
@pytest.mark.parametrize("split_toolbars", [False, True])
@pytest.mark.parametrize("size", [(288, 240), (600, 440), (920, 520)])
def test_regions_are_nonoverlapping(app, edge, split_toolbars, size):
    window = QMainWindow()
    central = QLabel("Central widget")
    window.setCentralWidget(central)
    menu = window.menuBar()
    menu.addMenu("File")
    status = window.statusBar()
    first = window.addToolBar("One")
    for i in range(8):
        first.addAction(f"First {i}")
    if split_toolbars:
        window.addToolBarBreak()
    second = window.addToolBar("Two")
    second.addAction("Second")
    dock = QDockWidget("Side")
    dock.setWidget(QLabel("Panel"))
    window.addDockWidget(edge, dock)
    window.resize(*size)
    window.show()
    app.processEvents()
    widgets = (menu, status, first, second, dock, central)
    for widget in widgets:
        assert widget.isVisible()
        assert window.rect().contains(widget.geometry())
        assert not widget.geometry().isEmpty()
    for left, right in itertools.combinations(widgets, 2):
        assert not left.geometry().intersects(right.geometry())
    assert menu.height() == 32
    assert status.height() == 26
    assert first.height() == second.height() == 40
    assert window.toolBarBreak(second) == split_toolbars
    assert window.dockWidgetArea(dock) == edge
    assert window.takeCentralWidget() is central
    assert central.parentWidget() is None


@pytest.mark.parametrize("edge", _DOCK_EDGES)
@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
def test_save_restore_split_and_tab_groups(app, edge, orientation):
    window = QMainWindow()
    window.resize(640, 480)
    toolbar = window.addToolBar("Tools")
    toolbar.setObjectName("tools")
    first, second, third = (QDockWidget(name) for name in ("One", "Two", "Three"))
    for dock in (first, second, third):
        dock.setObjectName(dock.windowTitle())
        dock.setWidget(QLabel("Dock contents"))
        window.addDockWidget(edge, dock)
    window.splitDockWidget(first, second, orientation)
    window.tabifyDockWidget(second, third)
    window.resizeDocks([first, second], [65, 95], orientation)
    window.show()
    app.processEvents()
    assert first.isVisible() and second.isVisible() and not third.isVisible()
    bar = next(widget for widget in window.findChildren(QTabBar) if widget.isVisible())
    QTest.mouseClick(bar, pos=bar.tabRect(1).center())
    assert third.isVisible()
    assert not second.isVisible()
    saved = window.saveState(7)
    assert not window.restoreState(saved, 6)
    assert not window.restoreState(saved[:-2], 7)
    window.addDockWidget(Qt.LeftDockWidgetArea if edge != Qt.LeftDockWidgetArea else Qt.RightDockWidgetArea, first)
    window.addToolBar(Qt.RightToolBarArea, toolbar)
    toolbar.hide()
    assert window.restoreState(saved, 7)
    assert first.isVisible() and third.isVisible() and not second.isVisible()
    assert window.dockWidgetArea(first) == edge
    assert window.toolBarArea(toolbar) == Qt.TopToolBarArea
    assert toolbar.isVisible()
    assert window.tabifiedDockWidgets(second) == [third]
    assert not first.geometry().intersects(third.geometry())


def test_status_message_timeout_and_tips():
    now = [77.0]
    with offscreen(clock=lambda: now[0]) as app:
        window = QMainWindow()
        status = window.statusBar()
        normal = QLabel("Normal")
        permanent = QLabel("Permanent")
        status.addWidget(normal)
        status.addPermanentWidget(permanent)
        toolbar = window.addToolBar("Commands")
        action = toolbar.addAction("Open")
        action.setStatusTip("Open a document")
        center = QLabel("Workspace")
        center.setStatusTip("Workspace tip")
        window.setCentralWidget(center)
        window.show()
        app.processEvents()
        spy = QSignalSpy(status.messageChanged)
        status.showMessage("A message", 1000)
        assert not normal.isVisible() and permanent.isVisible()
        now[0] += .999
        app.processEvents()
        assert status.currentMessage() == "A message"
        now[0] += .001
        app.processEvents()
        assert status.currentMessage() == ""
        assert normal.isVisible() and permanent.isVisible()
        button = toolbar.widgetForAction(action)
        QTest.mouseMove(button)
        assert status.currentMessage() == "Open a document"
        QTest.mouseMove(center)
        assert status.currentMessage() == "Workspace tip"
        assert spy[0:2] == [["A message"], [""]]


@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
def test_toolbar_overflow_triggers_original_action(app, orientation):
    bar = QToolBar("Tools")
    bar.setOrientation(orientation)
    bar.setToolButtonStyle(Qt.ToolButtonTextOnly)
    actions = [bar.addAction(f"Command {i}") for i in range(10)]
    bar.resize(*((200, 40) if orientation == Qt.Horizontal else (100, 118)))
    bar.show()
    app.processEvents()
    extension = bar.findChild(QToolButton, "qt_toolbar_ext_button")
    assert extension.isVisible()
    signals = QSignalSpy(bar.actionTriggered)
    QTest.mouseClick(extension)
    menu = app.activePopupWidget()
    assert isinstance(menu, QMenu)
    assert actions[-1] in menu.actions()
    QTest.mouseClick(menu, pos=menu.actionGeometry(actions[-1]).center())
    assert signals == [[actions[-1]]]
    assert app.activePopupWidget() is None


@pytest.mark.parametrize("container", [QToolBar, QMenu])
@pytest.mark.parametrize("custom", [False, True])
def test_widget_action_acquire_release(app, container, custom):
    class EditAction(QWidgetAction):
        def createWidget(self, parent):
            return QLineEdit("Created", parent)

    owner = container()
    action = EditAction(owner) if custom else QWidgetAction(owner)
    if not custom:
        action.setDefaultWidget(QLineEdit("Default"))
    owner.addAction(action)
    if isinstance(owner, QMenu):
        owner.popup(QPoint(10, 10))
    else:
        owner.resize(320, 60)
        owner.show()
    app.processEvents()
    editor = owner.findChild(QLineEdit)
    assert editor.isVisible()
    assert editor.text() == ("Created" if custom else "Default")
    owner.removeAction(action)
    assert not editor.isVisible()
    assert editor not in action.createdWidgets()
    if not custom:
        assert editor.parentWidget() is None
        assert action.defaultWidget() is editor


@pytest.mark.parametrize("kind", [QPushButton, QToolButton])
def test_buttons_popup_assigned_menu(app, kind):
    button = kind()
    menu = QMenu()
    menu.addAction("Entry")
    button.setMenu(menu)
    if isinstance(button, QToolButton):
        button.setPopupMode(button.InstantPopup)
    button.show()
    app.processEvents()
    QTest.mouseClick(button)
    assert app.activePopupWidget() is menu


@pytest.mark.parametrize("mode", [QToolButton.DelayedPopup, QToolButton.MenuButtonPopup, QToolButton.InstantPopup])
def test_toolbutton_popup_modes(mode):
    now = [80.0]
    with offscreen(clock=lambda: now[0]) as app:
        button = QToolButton()
        button.setPopupMode(mode)
        action = QAction("Tool", button)
        action.setCheckable(True)
        menu = QMenu(button)
        menu.addAction("Other")
        action.setMenu(menu)
        button.setDefaultAction(action)
        button.resize(70, 32)
        button.show()
        app.processEvents()
        triggered = QSignalSpy(action.triggered)
        if mode == button.DelayedPopup:
            QTest.mouseClick(button, pos=QPoint(8, 15))
            assert triggered == [[True]]
            QTest.mousePress(button, pos=QPoint(8, 15))
            now[0] += .61
            app.processEvents()
            QTest.mouseRelease(button, pos=QPoint(8, 15))
        elif mode == button.MenuButtonPopup:
            QTest.mouseClick(button, pos=QPoint(8, 15))
            assert triggered == [[True]]
            QTest.mouseClick(button, pos=QPoint(66, 15))
        else:
            QTest.mouseClick(button, pos=QPoint(8, 15))
            assert triggered == []
        assert app.activePopupWidget() is menu


def test_sizegrip_drag(app):
    window = QMainWindow()
    window.setGeometry(50, 50, 420, 320)
    grip = window.statusBar()._grip
    window.show()
    app.processEvents()
    start = grip.rect().center()
    QTest.mousePress(grip, pos=start)
    QTest.mouseMove(grip, pos=start + QPoint(25, 18))
    QTest.mouseRelease(grip, pos=start)
    assert window.size() == QSize(445, 338)


def test_default_widget_moves_through_overflow(app):
    toolbar = QToolBar("Tools")
    toolbar.setToolButtonStyle(Qt.ToolButtonTextOnly)
    toolbar.addAction("First command")
    editor = QLineEdit("In overflow")
    editor.setMinimumWidth(100)
    action = toolbar.addWidget(editor)
    toolbar.resize(152, 40)
    toolbar.show()
    app.processEvents()
    assert not editor.isVisible()
    QTest.mouseClick(toolbar._extension)
    popup = app.activePopupWidget()
    assert isinstance(popup, QMenu)
    assert editor.parentWidget() is popup
    assert editor.isVisible()
    QTest.keyClick(popup, Qt.Key_Escape)
    assert editor.parentWidget() is toolbar
    assert toolbar.widgetForAction(action) is editor
    assert not editor.isVisible()
    toolbar.resize(450, 40)
    assert editor.isVisible()


def test_explicit_reparenting_removes_managed_window_parts(app):
    window = QMainWindow()
    target = QWidget()
    center = QLabel("Center")
    dock = QDockWidget("Dock")
    toolbar = window.addToolBar("Toolbar")
    window.setCentralWidget(center)
    window.addDockWidget(Qt.LeftDockWidgetArea, dock)
    window.show()
    app.processEvents()
    center.setParent(target)
    toolbar.setParent(target)
    dock.setParent(target)
    window.resize(400, 300)
    assert window.centralWidget() is None
    assert window.toolBarArea(toolbar) == Qt.NoToolBarArea
    assert window.dockWidgetArea(dock) == Qt.NoDockWidgetArea
    assert window.createPopupMenu() is None
