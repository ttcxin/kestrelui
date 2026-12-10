"""Menu input and layout through native event injection."""

import itertools

import pytest

from kestrelui.core import QPoint, Qt, QTimer
from kestrelui.test import QSignalSpy, QTest, offscreen
from kestrelui.widgets import QAction, QLineEdit, QMainWindow, QMenu, QPushButton, QSpinBox, QWidget


@pytest.mark.parametrize("initial", [None, 0, 1, 2])
@pytest.mark.parametrize("direction", [-1, 1])
@pytest.mark.parametrize("steps", [1, 2, 3, 4])
def test_keyboard_wraps_past_disabled_rows(app, initial, direction, steps):
    owner = QWidget()
    owner.show()
    menu = QMenu(owner)
    first = menu.addAction("First")
    menu.addSeparator()
    menu.addAction("Disabled").setEnabled(False)
    second = menu.addAction("Second")
    menu.addAction("Invisible").setVisible(False)
    third = menu.addAction("Third")
    actions = [first, second, third]
    picked = QSignalSpy(menu.triggered)
    hidden = QSignalSpy(menu.aboutToHide)
    menu.popup(QPoint(10, 10), actions[initial] if initial is not None else None)
    start = initial if initial is not None else (-1 if direction > 0 else 0)
    assert menu.windowType() == Qt.Popup
    for step in range(1, steps + 1):
        QTest.keyClick(menu, Qt.Key_Down if direction > 0 else Qt.Key_Up)
        assert menu.activeAction() is actions[(start + direction * step) % len(actions)]
    expected = menu.activeAction()
    QTest.keyClick(menu, Qt.Key_Enter)
    assert picked == [[expected]]
    assert hidden == [[]]
    assert app.activePopupWidget() is None


@pytest.mark.parametrize("layout", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("method", ["arrow", "enter", "hover"])
@pytest.mark.parametrize("closing", ["side", "escape", "outside"])
def test_submenu_chain(layout, method, closing):
    time = [10.0]
    with offscreen(screen_size=(800, 600), clock=lambda: time[0]) as app:
        owner = QPushButton("Outside")
        owner.setGeometry(30, 30, 160, 40)
        clicked = QSignalSpy(owner.clicked)
        owner.show()
        menu = QMenu(owner)
        menu.setLayoutDirection(layout)
        submenu = menu.addMenu("Nested")
        submenu.addAction("Item")
        menu.addAction("Other")
        root_hidden, nested_hidden = QSignalSpy(menu.aboutToHide), QSignalSpy(submenu.aboutToHide)
        menu.popup(QPoint(300, 170))
        forward = Qt.Key_Right if layout == Qt.LeftToRight else Qt.Key_Left
        backward = Qt.Key_Left if layout == Qt.LeftToRight else Qt.Key_Right
        if method == "hover":
            QTest.mouseMove(menu, menu.actionGeometry(submenu.menuAction()).center())
            time[0] += .19
            app.processEvents()
        else:
            QTest.keyClick(menu, Qt.Key_Down)
            QTest.keyClick(menu, forward if method == "arrow" else Qt.Key_Return)
        assert app.activePopupWidget() is submenu
        if closing == "outside":
            QTest.mouseClick(owner)
            assert app.activePopupWidget() is None
            assert clicked == []
            assert root_hidden == [[]]
        else:
            QTest.keyClick(submenu, backward if closing == "side" else Qt.Key_Escape)
            assert app.activePopupWidget() is menu
            assert root_hidden == []
            QTest.keyClick(menu, Qt.Key_Escape)
            assert root_hidden == [[]]
        assert nested_hidden == [[]]


@pytest.mark.parametrize("x,y", list(itertools.product((0, 400, 799), (0, 300, 599))))
@pytest.mark.parametrize("items", [1, 9, 200])
def test_popup_stays_inside_screen(app, x, y, items):
    menu = QMenu()
    for index in range(items):
        menu.addAction(f"Action {index + 1}")
    menu.popup(QPoint(x, y))
    screen = menu.screen().availableGeometry()
    assert screen.contains(menu.geometry())
    assert menu.width() >= 180
    assert menu.actionAt(QPoint(10, 12)) is menu.actions()[0]
    if items == 200:
        QTest.keyClick(menu, Qt.Key_Up)
        last = menu.actions()[-1]
        assert menu.activeAction() is last
        assert menu.rect().contains(menu.actionGeometry(last))


@pytest.mark.parametrize("static", [False, True])
@pytest.mark.parametrize("choice", [0, 1, None])
def test_nested_menu_loop(app, static, choice):
    window = QWidget()
    window.show()
    menu = QMenu(window)
    actions = [menu.addAction(label) for label in ("&Open", "&Save")]

    def choose():
        popup = app.activePopupWidget()
        assert isinstance(popup, QMenu)
        if choice is None:
            QTest.keyClick(popup, Qt.Key_Escape)
        else:
            QTest.keyClick(popup, "OS"[choice])

    QTimer.singleShot(0, choose)
    position = QPoint(300, 200)
    selected = QMenu.exec_(actions, position) if static else menu.exec_(position)
    assert selected is (None if choice is None else actions[choice])


@pytest.mark.parametrize("read_only", [False, True])
@pytest.mark.parametrize("selected", [False, True])
@pytest.mark.parametrize("clipboard", ["", "Clipboard"])
@pytest.mark.parametrize("password", [False, True])
def test_lineedit_context_menu(app, read_only, selected, clipboard, password):
    editor = QLineEdit("Sample")
    editor.setReadOnly(read_only)
    if password:
        editor.setEchoMode(editor.Password)
    if selected:
        editor.selectAll()
    editor.show()
    app.clipboard().setText(clipboard)
    QTest.mouseClick(editor, Qt.RightButton)
    menu = app.activePopupWidget()
    assert isinstance(menu, QMenu)
    states = {action.text().replace("&", ""): action.isEnabled() for action in menu.actions()
              if not action.isSeparator()}
    assert states == {"Undo": False, "Redo": False, "Cut": selected and not read_only and not password,
                      "Copy": selected and not password, "Paste": not read_only and bool(clipboard),
                      "Delete": selected and not read_only, "Select All": not selected}


@pytest.mark.parametrize("policy", [Qt.ActionsContextMenu, Qt.CustomContextMenu, Qt.NoContextMenu,
                                    Qt.PreventContextMenu])
@pytest.mark.parametrize("by_key", [False, True])
def test_widget_context_policies(app, policy, by_key):
    window = QWidget()
    editor = QWidget(window)
    editor.setGeometry(20, 20, 40, 40)
    editor.setFocusPolicy(Qt.StrongFocus)
    editor.setContextMenuPolicy(policy)
    action = QAction("Item", editor)
    editor.addAction(action)
    requested = QSignalSpy(editor.customContextMenuRequested)
    window.show()
    app.processEvents()
    editor.setFocus()
    point = editor.rect().center() if by_key else QPoint(5, 5)
    if by_key:
        QTest.keyClick(editor, Qt.Key_Menu)
    else:
        QTest.mouseClick(editor, Qt.RightButton, pos=point)
    if policy == Qt.ActionsContextMenu:
        assert app.activePopupWidget().actions() == [action]
    else:
        assert app.activePopupWidget() is None
    assert requested == ([[point]] if policy == Qt.CustomContextMenu else [])


def test_menu_bar_alt_and_hover(app):
    window = QMainWindow()
    bar = window.menuBar()
    file = bar.addMenu("&File")
    edit = bar.addMenu("&Edit")
    tools = bar.addMenu("&Tools")
    for menu in (file, edit, tools):
        menu.addAction("Entry")
    window.show()
    app.processEvents()
    QTest.keyClick(window, Qt.Key_Alt)
    assert bar.activeAction() is file.menuAction()
    assert app.activePopupWidget() is None
    QTest.keyClick(window, Qt.Key_F, Qt.AltModifier)
    assert app.activePopupWidget() is file
    QTest.keyClick(file, Qt.Key_Right)
    assert app.activePopupWidget() is edit
    QTest.mouseMove(bar, bar.actionGeometry(tools.menuAction()).center())
    assert app.activePopupWidget() is tools
    assert bar.activeAction() is tools.menuAction()


def test_spin_menu_step_enabled(app):
    spin = QSpinBox()
    spin.setRange(0, 10)
    spin.show()
    QTest.mouseClick(spin.lineEdit(), Qt.RightButton)
    menu = app.activePopupWidget()
    assert isinstance(menu, QMenu)
    up, down = menu.actions()[-2:]
    assert up.isEnabled()
    assert not down.isEnabled()
    QTest.mouseClick(menu, pos=menu.actionGeometry(up).center())
    assert spin.value() == 1
