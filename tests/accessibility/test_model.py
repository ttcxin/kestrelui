"""Coverage of the accessible object tree, Qt-style interfaces, and events."""

import pytest

from kestrelui import QtGui, QtWidgets
from kestrelui.core import QAbstractTableModel, QModelIndex, QPoint, QRect, Qt, QStringListModel, delete
from kestrelui.gui import QAccessible as A, QStandardItem, QStandardItemModel
from kestrelui.test import QTest, offscreen
from kestrelui.test.accessibility import AccessibilityObserver
from kestrelui.widgets import (
    QCalendarWidget, QCheckBox, QComboBox, QCommandLinkButton, QDial, QDialog, QDockWidget,
    QDoubleSpinBox, QFontComboBox, QFrame, QGraphicsView, QGroupBox, QLabel, QLineEdit, QListView,
    QListWidget, QMainWindow, QMenu, QMenuBar, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QRadioButton, QScrollArea, QScrollBar, QSlider, QSpinBox, QSplitter,
    QStackedWidget, QStatusBar, QTabBar, QTabWidget, QTableView, QTableWidget, QTextBrowser,
    QTextEdit, QToolBar, QToolBox, QToolButton, QTreeView, QTreeWidget, QWidget,
)


_FAMILIES = [
    (QWidget, A.Client), (QFrame, A.Client), (QPushButton, A.PushButton), (QCommandLinkButton, A.PushButton),
    (QCheckBox, A.CheckBox), (QRadioButton, A.RadioButton), (QToolButton, A.PushButton), (QLabel, A.StaticText),
    (QLineEdit, A.EditableText), (QTextEdit, A.EditableText), (QPlainTextEdit, A.EditableText),
    (QTextBrowser, A.EditableText), (QSpinBox, A.SpinBox), (QDoubleSpinBox, A.SpinBox),
    (QSlider, A.Slider), (QScrollBar, A.ScrollBar), (QProgressBar, A.ProgressBar), (QDial, A.Dial),
    (QComboBox, A.ComboBox), (QFontComboBox, A.ComboBox), (QTabBar, A.PageTabList), (QTabWidget, A.PageTabList),
    (QToolBox, A.PageTabList), (QGroupBox, A.Grouping), (QMenu, A.Menu), (QMenuBar, A.MenuBar),
    (QToolBar, A.ToolBar), (QStatusBar, A.StatusBar), (QDialog, A.Dialog), (QMessageBox, A.AlertMessage),
    (QMainWindow, A.Window), (QDockWidget, A.Pane), (QSplitter, A.Splitter), (QListView, A.List),
    (QListWidget, A.List), (QTreeView, A.Tree), (QTreeWidget, A.Tree), (QTableView, A.Table),
    (QTableWidget, A.Table), (QCalendarWidget, A.Table), (QGraphicsView, A.Graphic),
    (QScrollArea, A.Client), (QStackedWidget, A.Client),
]


@pytest.mark.parametrize("widget_type,role", _FAMILIES, ids=[cls.__name__ for cls, _ in _FAMILIES])
@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("visible,enabled", [(False, False), (False, True), (True, False), (True, True)])
@pytest.mark.parametrize("name,description", [("English name", "Description"), ("名称 العربية", "描述 الوصف")])
def test_widget_semantics(widget_type, role, dpr, visible, enabled, name, description):
    with offscreen(dpr) as app:
        window = QWidget()
        window.setGeometry(60, 46, 480, 360)
        widget = widget_type(parent=window)
        widget.setGeometry(83, 72, 350, 230)
        widget.setProperty("accessibleName", name)
        widget.setAccessibleDescription(description)
        widget.setEnabled(enabled)
        widget.setFocusPolicy(Qt.StrongFocus)
        window.show()
        widget.setVisible(visible)
        app.processEvents()
        iface = A.queryAccessibleInterface(widget)
        assert iface.role() == role
        assert iface.object() is widget and iface.isValid()
        assert iface.text(A.Name) == widget.property("accessibleName") == name
        assert iface.text(A.Description) == description
        pos = widget.pos() if widget.isWindow() else window.pos() + widget.pos()
        assert iface.rect() == QRect(pos, widget.size())
        state = iface.state()
        assert state.disabled == (not enabled)
        assert state.invisible == (not visible)
        assert state.focusable
        assert iface.parent().object() is window
        assert iface.child(-1) is None and iface.child(iface.childCount()) is None
        if iface.childCount():
            assert iface.child(0).isValid()


def test_names_buddy_relations_and_window_root():
    with offscreen() as app:
        window = QWidget()
        label = QLabel("&User && editor", window)
        edit = QLineEdit("typed", window)
        edit.setToolTip("tip")
        iface = A.queryAccessibleInterface(edit)
        assert iface.text(A.Name) == "typed"
        edit.clear()
        assert iface.text(A.Name) == "tip"
        edit.setText("typed")
        label.setBuddy(edit)
        assert iface.text(A.Name) == "User & editor"
        assert iface.relations(A.Label) == [(A.queryAccessibleInterface(label), A.Label)]
        assert A.queryAccessibleInterface(label).relations(A.Labelled) == [(iface, A.Labelled)]
        iface.setText(A.Name, "explicit")
        assert iface.text(A.Name) == "explicit"
        window.show()
        root = A.queryAccessibleInterface(app)
        assert root.role() == A.Application and root.child(0).object() is window
        A.setRootObject(window)
        try:
            assert iface.parent().parent() is None
            assert next(AccessibilityObserver().walk()) is iface.parent()
        finally:
            A.setRootObject(None)


def test_roles_virtual_children_actions_and_relations():
    with offscreen() as app:
        window = QWidget()
        window.resize(850, 560)
        bar = QTabBar(window)
        bar.addTab("&One")
        bar.addTab("Two")
        combos = QComboBox(window)
        combos.addItems(["A", "B"])
        combos.move(130, 40)
        toolbar_button = QToolButton(window)
        menu = QMenu("Menu")
        action = menu.addAction("&Enabled")
        action.setCheckable(True)
        disabled = menu.addAction("Disabled")
        disabled.setEnabled(False)
        toolbar_button.setMenu(menu)
        label = QLabel('<a href="https://example.org">Help</a>', window)
        label.move(35, 75)
        calendar = QCalendarWidget(window)
        calendar.setGeometry(40, 110, 400, 365)
        window.show()
        app.processEvents()
        iface = A.queryAccessibleInterface(bar)
        first, second = iface.child(0), iface.child(1)
        assert first.role() == A.PageTab and first.text(A.Name) == "One" and first.state().selected
        second.actionInterface().doAction(second.pressAction())
        assert second.state().selected and not first.state().selected
        assert A.queryAccessibleInterface(toolbar_button).role() == A.ButtonMenu
        assert A.queryAccessibleInterface(menu).child(0).state().checkable
        assert A.queryAccessibleInterface(menu).child(1).state().disabled
        link = A.queryAccessibleInterface(label).child(0)
        assert link.role() == A.Link and link.text(A.Name) == "Help" and link.rect().isValid()
        cal = A.queryAccessibleInterface(calendar)
        days = [cal.child(i) for i in range(42)]
        assert sum(day.state().selected for day in days) == 1
        assert all(day.rect().isValid() for day in days)
        combos.showPopup()
        combo = A.queryAccessibleInterface(combos)
        assert combo.state().expanded
        popup = next(combo.child(i) for i in range(combo.childCount()) if combo.child(i).role() == A.List)
        assert popup.child(1).text(A.Name) == "B"
        popup.child(1).doAction(popup.child(1).pressAction())
        assert combos.currentIndex() == 1 and combo.state().collapsed


@pytest.mark.parametrize("editor", [QLineEdit, QTextEdit, QPlainTextEdit])
@pytest.mark.parametrize("sample,letter,word,sentence", [
    ("Hello world. Next!", "H", "Hello", "Hello world. "),
    ("你好。世界！", "你", "你", "你好。"),
    ("مرحبا بالعالم. أهلا!", "م", "مرحبا", "مرحبا بالعالم. "),
])
def test_text_boundaries_caret_selection_and_attributes(editor, sample, letter, word, sentence):
    with offscreen():
        widget = editor(sample)
        widget.resize(550, 135)
        iface = A.queryAccessibleInterface(widget).textInterface()
        assert iface.text(0, -1) == sample
        for mode, expected in [(A.CharBoundary, letter), (A.WordBoundary, word),
                               (A.SentenceBoundary, sentence), (A.LineBoundary, sample)]:
            assert iface.textAtOffset(0, mode) == (expected, 0, len(expected))
        assert iface.textBeforeOffset(1, A.CharBoundary) == (letter, 0, 1)
        iface.setSelection(0, 1, 3)
        assert iface.selection(0) == (1, 3)
        assert iface.selectionCount() == 1
        assert iface.cursorPosition() == 3
        attrs, start, end = iface.attributes(1)
        assert "font-family:" in attrs and (start, end) == (0, len(sample))
        assert iface.characterRect(0).isValid()
        iface.removeSelection(0)
        assert iface.selectionCount() == 0
        iface.setCursorPosition(2)
        assert iface.cursorPosition() == 2


@pytest.mark.parametrize("editor", [QLineEdit, QTextEdit, QPlainTextEdit])
@pytest.mark.parametrize("start", [0, 2, 4])
def test_text_insert_remove_and_undo_offsets(editor, start):
    with offscreen() as app, AccessibilityObserver() as observer:
        widget = editor("aaaa")
        widget.show()
        app.processEvents()
        iface = A.queryAccessibleInterface(widget).textInterface()
        iface.setCursorPosition(start)
        observer.clear()
        QTest.keyClicks(widget, "a")
        widget.undo()
        edits = [event for event in observer.events if event.type() in (A.TextInserted, A.TextRemoved)]
        assert [(e.type(), e.changePosition()) for e in edits] == [(A.TextInserted, start), (A.TextRemoved, start)]
        assert edits[0].textInserted() == edits[1].textRemoved() == "a"
        assert iface.text(0, -1) == "aaaa"


def test_rich_text_attribute_runs_and_wrapped_lines():
    with offscreen() as app:
        edit = QTextEdit()
        edit.resize(116, 130)
        edit.setHtml("alpha <b>bold</b> words that wrap<br>and a second line")
        edit.show()
        app.processEvents()
        iface = A.queryAccessibleInterface(edit).textInterface()
        assert iface.attributes(6)[1:] == (6, 10)
        assert "font-weight:bold;" in iface.attributes(6)[0]
        line, start, end = iface.textAtOffset(0, A.LineBoundary)
        assert line == iface.text(start, end) and end < iface.characterCount()
        assert iface.textAfterOffset(0, A.LineBoundary)[1] == end


def test_password_never_leaks_into_text_or_notifications():
    with offscreen() as app, AccessibilityObserver() as observer:
        edit = QLineEdit()
        edit.setEchoMode(edit.PasswordEchoOnEdit)
        edit.show()
        app.processEvents()
        QTest.keyClicks(edit, "secret")
        iface = A.queryAccessibleInterface(edit)
        assert iface.text(A.Name) == "" and iface.text(A.Value) == "••••••"
        assert iface.state().passwordEdit
        assert all(e.textInserted() == "•" for e in observer.events if e.type() == A.TextInserted)
        edit.setEchoMode(edit.NoEcho)
        assert iface.textInterface().characterCount() == 0
        assert iface.textInterface().cursorPosition() == 0


def test_inactive_hooks_do_not_query_or_deliver():
    with offscreen() as app:
        calls = []
        factory = lambda kind, obj: calls.append((kind, obj))
        A.installFactory(factory)
        try:
            button = QCheckBox("Inactive")
            assert not A.isActive()
            button.show()
            QTest.mouseClick(button)
            button.setAccessibleName("Renamed")
            app.processEvents()
            assert calls == [] and button not in A._interfaces
        finally:
            A.removeFactory(factory)


def test_lifecycle_events_in_order_and_factory_override():
    with offscreen() as app, AccessibilityObserver() as observer:
        window = QWidget()
        button = QCheckBox("Toggle", window)
        slider = QSlider(parent=window)
        slider.move(0, 35)
        view = QListView(window)
        view.setModel(QStringListModel(["One", "Two"]))
        view.setGeometry(130, 0, 170, 140)
        menu = QMenu(window)
        menu.addAction("Choice")
        window.show()
        app.processEvents()
        button.setFocus()
        observer.clear()
        QTest.mouseClick(button)
        slider.setValue(27)
        view.setCurrentIndex(view.model().index(0, 0))
        menu.popup(QPoint(50, 50))
        menu.hide()
        button.setAccessibleName("New")
        button.setAccessibleDescription("Details")
        relevant = [
            (event.object(), event.type()) for event in observer.events
            if (event.type() in (A.ValueChanged, A.Selection, A.PopupMenuStart, A.PopupMenuEnd,
                                 A.NameChanged, A.DescriptionChanged)
                or event.type() == A.StateChanged and event.changedStates().checked)
        ]
        assert relevant == [(button, A.StateChanged), (slider, A.ValueChanged), (view, A.Selection),
                            (menu, A.PopupMenuStart), (menu, A.PopupMenuEnd),
                            (button, A.NameChanged), (button, A.DescriptionChanged)]
        assert any(event.type() == A.Focus for event in observer.events)
        observer.clear()
        button.hide()
        delete(button)
        assert [e.type() for e in observer.events if e.object() is button and
                e.type() in (A.ObjectHide, A.ObjectDestroyed)] == [A.ObjectHide, A.ObjectDestroyed]
        factory = lambda name, obj: QtWidgets.QAccessibleWidget(obj, A.Link) if name == "QLabel" else None
        A.installFactory(factory)
        try:
            label = QLabel("Override", window)
            iface = A.queryAccessibleInterface(label)
            assert iface.role() == A.Link and A.queryAccessibleInterface(label) is iface
        finally:
            A.removeFactory(factory)


class LargeModel(QAbstractTableModel):
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 100_000

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 12

    def data(self, index, role=Qt.DisplayRole):
        return f"{index.row()}:{index.column()}" if index.isValid() and role == Qt.DisplayRole else None


@pytest.mark.parametrize("dpr", [1, 2])
def test_table_is_lazy_and_cache_invalidates_after_reset(dpr):
    with offscreen(dpr) as app, AccessibilityObserver() as observer:
        model = LargeModel()
        view = QTableView()
        view.resize(460, 280)
        view.setModel(model)
        view.show()
        app.processEvents()
        iface = A.queryAccessibleInterface(view).tableInterface()
        assert (iface.rowCount(), iface.columnCount()) == (100_000, 12)
        assert len(iface._items) == 0
        visible = list(observer.walk(view))[1:]
        cells = [cell for cell in visible if cell.role() == A.Cell]
        assert 0 < len(cells) <= len({c.rowIndex() for c in cells}) * 12
        assert len(iface._items) == len(cells)
        for cell in cells:
            assert iface.cellAt(cell.rowIndex(), cell.columnIndex()) is cell
            assert cell.tableCellInterface() is cell and cell.table() is iface
            assert cell.rect().intersects(iface.rect()) and cell.columnHeaderCells()
        distant = iface.cellAt(99_999, 11)
        assert distant.text(A.Name) == "99999:11" and distant.state().offscreen
        model.beginResetModel()
        model.endResetModel()
        assert not cells[0].isValid() and not distant.isValid()
        assert iface.cellAt(0, 0) is not cells[0]
        assert any(e.type() == A.TableModelChanged and e.modelChangeType() == e.ModelReset for e in observer.events)


def test_tree_level_and_expansion():
    with offscreen() as app, AccessibilityObserver() as observer:
        model = QStandardItemModel()
        parent = QStandardItem("Parent")
        parent.appendRow(QStandardItem("Child"))
        model.appendRow(parent)
        tree = QTreeView()
        tree.setModel(model)
        tree.show()
        app.processEvents()
        iface = A.queryAccessibleInterface(tree)
        first = iface.child(0)
        assert first.state().collapsed and first._attributes() == {"level": "1"}
        first.doAction(first.toggleAction())
        assert first.state().expanded
        assert iface.child(1)._attributes() == {"level": "2"}
        assert any(e.type() == A.StateChanged and e.changedStates().expanded for e in observer.events)


def test_compatibility_classes_and_state_mapping():
    assert QtGui.QAccessible is A
    state = A.State(checked=True)
    assert state.checked and state["checked"] and not state["focused"]
    state["focused"] = True
    assert A.State(dict(state)) == state
    event = QtGui.QAccessibleStateChangeEvent(None, state)
    state.focused = False
    assert event.changedStates().focused and event.type() == A.Event.StateChanged


def test_forward_delete_undo_reports_exact_offset_in_repeated_text():
    with offscreen() as app, AccessibilityObserver() as observer:
        edit = QLineEdit("aaaa")
        edit.show()
        app.processEvents()
        edit.setCursorPosition(2)
        observer.clear()
        QTest.keyClick(edit, Qt.Key_Delete)
        edit.undo()
        edit.redo()
        changes = [e for e in observer.events if e.type() in (A.TextInserted, A.TextRemoved)]
        assert [(e.type(), e.changePosition()) for e in changes] == [
            (A.TextRemoved, 2), (A.TextInserted, 2), (A.TextRemoved, 2),
        ]


def test_forced_accessibility_without_a_session_bus(monkeypatch):
    monkeypatch.setenv("KESTRELUI_ACCESSIBILITY", "1")
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    monkeypatch.delenv("AT_SPI_BUS_ADDRESS", raising=False)
    with offscreen():
        assert not A.isActive()


def test_persistent_cell_survives_row_insertion():
    with offscreen() as app:
        view = QTableView()
        model = QStandardItemModel(2, 1)
        model.setItem(0, 0, QStandardItem("Original"))
        view.setModel(model)
        view.show()
        app.processEvents()
        table = A.queryAccessibleInterface(view).tableInterface()
        cell = table.cellAt(0, 0)
        model.insertRow(0, QStandardItem("Inserted"))
        assert cell.isValid() and cell.rowIndex() == 1
        assert table.cellAt(1, 0) is cell and table.cellAt(0, 0).text(A.Name) == "Inserted"


def test_tab_widget_exposes_tabs_and_keyboard_selected_page():
    with offscreen() as app:
        tabs = QTabWidget()
        tabs.addTab(QWidget(), "First")
        tabs.addTab(QWidget(), "Second")
        tabs.show()
        app.processEvents()
        iface = A.queryAccessibleInterface(tabs)
        tab = iface.child(1)
        assert tab.role() == A.PageTab and tab.parent() is iface
        assert tab.text(A.Name) == "Second" and not tab.state().selected
        tab.doAction(tab.pressAction())
        assert tabs.currentIndex() == 1 and tab.state().selected


def test_table_layout_change_notifies_and_keeps_persistent_cell():
    with offscreen() as app, AccessibilityObserver() as observer:
        view = QTableView()
        model = QStandardItemModel()
        model.appendRow(QStandardItem("Zulu"))
        model.appendRow(QStandardItem("Alpha"))
        view.setModel(model)
        view.show()
        app.processEvents()
        iface = A.queryAccessibleInterface(view)
        previous_first = iface.cellAt(0, 0)
        observer.clear()
        model.sort(0)
        assert iface.cellAt(1, 0) is previous_first
        assert iface.cellAt(0, 0).text(A.Name) == "Alpha"
        assert any(e.object() is view and e.type() == A.ObjectReorder for e in observer.events)
