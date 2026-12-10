"""Exercise the item view stack through the offscreen event and paint paths."""

import pytest

from kestrelui.core import (
    QAbstractListModel, QAbstractTableModel, QModelIndex, QPoint, QRect, QSize,
    QStringListModel, Qt,
)
from kestrelui.gui import QColor, QStandardItem, QStandardItemModel
from kestrelui.gui.palette import kestrelDarkPalette, kestrelLightPalette
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QSignalSpy, QTest, offscreen
from kestrelui.widgets import (
    QComboBox, QCompleter, QDoubleSpinBox, QHeaderView, QLineEdit, QListView, QListWidget, QListWidgetItem,
    QSpinBox, QStyleOptionViewItem, QStyledItemDelegate, QTableView, QTableWidget, QTableWidgetItem,
    QTreeView, QTreeWidget, QTreeWidgetItem,
)


def _show(app, widget, size=(420, 260)):
    widget.resize(*size)
    widget.show()
    app.processEvents()
    widget.setFocus()
    app.processEvents()


def _coords(selection):
    return {(i.row(), i.column()) for i in selection.indexes()}


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("kind", [QListView, QTreeView, QTableView])
@pytest.mark.parametrize("mode,initial,expected", [
    ("NoSelection", 1, set()), ("SingleSelection", 1, {2}), ("MultiSelection", 1, {1, 2}),
    ("ExtendedSelection", 1, {2}), ("ContiguousSelection", 1, {2}),
])
def test_keyboard_moves_current_and_obeys_selection_mode(dpr, kind, mode, initial, expected):
    with offscreen(dpr) as app:
        view = kind()
        model = QStringListModel(["a", "b", "c", "d"])
        view.setModel(model)
        view.setSelectionMode(getattr(view, mode))
        _show(app, view)
        index = model.index(initial, 0)
        view.setCurrentIndex(index)
        QTest.keyClick(view, Qt.Key_Down)
        assert view.currentIndex().row() == 2
        if mode == "MultiSelection":
            QTest.keyClick(view, Qt.Key_Space)
        assert {index.row() for index in view.selectionModel().selectedIndexes()} == expected
        if mode in ("MultiSelection", "ExtendedSelection", "ContiguousSelection"):
            QTest.keyClick(view, Qt.Key_A, Qt.ControlModifier)
            assert len(view.selectionModel().selectedIndexes()) == 4


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("columns", [1, 2, 4])
def test_extended_row_clicks_and_exact_deltas(dpr, columns):
    with offscreen(dpr) as app:
        model = QStandardItemModel(7, columns)
        view = QTableView()
        view.setSelectionBehavior(view.SelectRows)
        view.setSelectionMode(view.ExtendedSelection)
        view.setModel(model)
        _show(app, view, (570, 290))
        changed = QSignalSpy(view.selectionModel().selectionChanged)
        view.setEditTriggers(view.NoEditTriggers)

        def click(row, modifiers=Qt.NoModifier):
            QTest.mouseClick(view.viewport(), modifier=modifiers, pos=view.visualRect(model.index(row, 0)).center())

        click(1)
        click(4, Qt.ShiftModifier)
        click(2, Qt.ControlModifier)
        QTest.keyClick(view, Qt.Key_Down, Qt.ShiftModifier)
        assert len(changed) == 4
        assert [{*selection} for selection in (
            {i.row() for i in changed[0][0].indexes()},
            {i.row() for i in changed[1][0].indexes()},
            {i.row() for i in changed[2][1].indexes()},
            {i.row() for i in changed[3][0].indexes()},
        )] == [{1}, {2, 3, 4}, {2}, {2}]
        assert _coords(changed[2][1]) == {(2, column) for column in range(columns)}
        assert [index.row() for index in view.selectionModel().selectedRows()] == [1, 3, 4, 2]


@pytest.mark.parametrize("start,editor,input_text,committed", [
    ("draft", QLineEdit, "revised", "revised"),
    (11, QSpinBox, "23", 23),
    (1.25, QDoubleSpinBox, "4.75", 4.75),
    (False, QComboBox, None, True),
])
@pytest.mark.parametrize("commit", [True, False])
@pytest.mark.parametrize("trigger", ["mouse", "keyboard"])
def test_delegate_editor_types_commit_and_cancel(start, editor, input_text, committed, commit, trigger):
    with offscreen() as app:
        view = QTableView()
        model = QStandardItemModel(3, 2)
        index = model.index(0, 0)
        model.setData(index, start)
        view.setModel(model)
        _show(app, view)
        view.setCurrentIndex(index)
        if trigger == "mouse":
            QTest.mouseDClick(view.viewport(), pos=view.visualRect(index).center())
        else:
            QTest.keyClick(view, Qt.Key_F2)
        entry = view._find_editor(index)
        assert entry is not None and isinstance(entry.widget, editor)
        assert entry.widget.geometry() == view.visualRect(index)
        if input_text is None:
            QTest.keyClick(view, Qt.Key_Down)
        else:
            QTest.keyClicks(view, input_text)
        QTest.keyClick(view, Qt.Key_Return if commit else Qt.Key_Escape)
        if editor == QComboBox and not commit:
            # The combo changes its editor value on Down but Escape discards it.
            assert index.data(Qt.EditRole) is False
        else:
            assert index.data(Qt.EditRole) == (committed if commit else start)
        assert view._find_editor(index) is None


@pytest.mark.parametrize("state", [Qt.Unchecked, Qt.Checked, Qt.PartiallyChecked])
@pytest.mark.parametrize("tristate", [False, True])
@pytest.mark.parametrize("use_mouse", [False, True])
def test_check_indicator_and_space_toggle(state, tristate, use_mouse):
    with offscreen() as app:
        view = QListView()
        model = QStandardItemModel()
        item = QStandardItem("check")
        item.setCheckable(True)
        item.setCheckState(state)
        if tristate:
            item.setFlags(item.flags() | Qt.ItemIsUserTristate)
        model.appendRow(item)
        view.setModel(model)
        _show(app, view)
        index = model.index(0, 0)
        view.setCurrentIndex(index)
        if use_mouse:
            QTest.mouseClick(view.viewport(), pos=view.visualRect(index).topLeft() + QPoint(16, 14))
        else:
            QTest.keyClick(view, Qt.Key_Space)
        expected = Qt.CheckState((state + 1) % 3) if tristate else (Qt.Unchecked if state == Qt.Checked else Qt.Checked)
        assert item.checkState() == expected


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_tree_expand_indentation_keyboard_and_sort_header(dpr, direction):
    with offscreen(dpr) as app:
        view = QTreeView()
        view.setLayoutDirection(direction)
        model = QStandardItemModel()
        parent = QStandardItem("Parent")
        child = QStandardItem("Child")
        parent.appendRow(child)
        model.appendRows([parent, QStandardItem("Before")])
        view.setModel(model)
        _show(app, view)
        rect = view.visualRect(parent.index())
        x = rect.left() - 10 if direction == Qt.LeftToRight else rect.right() + 10
        expanded, collapsed = QSignalSpy(view.expanded), QSignalSpy(view.collapsed)
        QTest.mouseClick(view.viewport(), pos=QPoint(x, rect.center().y()))
        assert view.isExpanded(parent.index()) and expanded == [[parent.index()]]
        child_rect = view.visualRect(child.index())
        if direction == Qt.LeftToRight:
            assert child_rect.left() - rect.left() == 20
        else:
            assert rect.right() - child_rect.right() == 20
        left, right = (Qt.Key_Left, Qt.Key_Right) if direction == Qt.LeftToRight else (Qt.Key_Right, Qt.Key_Left)
        view.setCurrentIndex(parent.index())
        QTest.keyClick(view, left)
        assert not view.isExpanded(parent.index()) and collapsed == [[parent.index()]]
        QTest.keyClick(view, right)
        QTest.keyClick(view, right)
        assert view.currentIndex() == child.index()
        QTest.keyClick(view, left)
        assert view.currentIndex() == parent.index()
        view.setSortingEnabled(True)
        header = view.header()
        start = header.sortIndicatorOrder()
        QTest.mouseClick(header.viewport(), pos=header.viewport().rect().center())
        assert header.isSortIndicatorShown() and header.sortIndicatorOrder() != start
        assert view.isExpanded(parent.index())


@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("dpr", [1, 2])
def test_header_interactive_resize_movement_and_state(orientation, dpr):
    with offscreen(dpr) as app:
        model = QStandardItemModel(4, 4)
        header = QHeaderView(orientation)
        header.setModel(model)
        header.setDefaultSectionSize(60)
        _show(app, header, (330, 32) if orientation == Qt.Horizontal else (44, 320))
        point = (lambda a, b: QPoint(a, b)) if orientation == Qt.Horizontal else (lambda a, b: QPoint(b, a))
        resized, moved = QSignalSpy(header.sectionResized), QSignalSpy(header.sectionMoved)
        QTest.mousePress(header.viewport(), pos=point(59, 10))
        QTest.mouseMove(header.viewport(), point(89, 10))
        QTest.mouseRelease(header.viewport(), pos=point(89, 10))
        assert resized == [[0, 60, 90]]
        header.setSectionsMovable(True)
        QTest.mousePress(header.viewport(), pos=point(25, 10))
        QTest.mouseMove(header.viewport(), point(180, 10))
        QTest.mouseRelease(header.viewport(), pos=point(180, 10))
        assert moved == [[0, 0, 2]]
        assert header.visualIndex(0) == 2 and header.logicalIndex(2) == 0
        header.setSectionResizeMode(QHeaderView.Stretch)
        assert header.length() == (header.viewport().width() if orientation == Qt.Horizontal else header.viewport().height())
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setSortIndicator(1, Qt.AscendingOrder)
        header.setSortIndicatorShown(True)
        state = header.saveState()
        header.moveSection(2, 0)
        header.resizeSection(0, 140)
        header.setSortIndicator(3, Qt.DescendingOrder)
        assert not header.restoreState(state[:12])
        assert header.sectionSize(0) == 140
        assert header.restoreState(state)
        assert header.visualIndex(0) == 2 and header.sectionSize(0) == 90
        assert header.sortIndicatorSection() == 1 and header.sortIndicatorOrder() == Qt.AscendingOrder


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("mode,prefix,expected", [
    (QCompleter.PopupCompletion, "al", ["alpha", "alps"]),
    (QCompleter.UnfilteredPopupCompletion, "al", ["alpha", "alps", "beta"]),
    (QCompleter.InlineCompletion, "al", ["alpha", "alps"]),
])
def test_completion_modes_and_user_input(dpr, mode, prefix, expected):
    with offscreen(dpr) as app:
        line = QLineEdit()
        completer = QCompleter(["alpha", "alps", "beta"])
        completer.setCompletionMode(mode)
        line.setCompleter(completer)
        _show(app, line, (210, 32))
        activated, highlighted = QSignalSpy(completer.activated), QSignalSpy(completer.highlighted)
        QTest.keyClicks(line, prefix)
        assert completer.completionModel().stringList() == expected
        if mode == completer.InlineCompletion:
            assert line.text() == "alpha" and line.selectedText() == "pha"
        else:
            assert completer.popup().isVisible()
            QTest.keyClick(line, Qt.Key_Down)
            assert highlighted == [["alpha"]]
        QTest.keyClick(line, Qt.Key_Return)
        assert line.text() == "alpha" and activated == [["alpha"]]
        if mode != completer.InlineCompletion:
            assert not completer.popup().isVisible()


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("dpr", [1, 2])
def test_selected_hover_grid_header_and_focus_colors(dark, dpr):
    with offscreen(dpr) as app:
        app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
        model = QStandardItemModel(5, 3)
        view = QTableView()
        view.setModel(model)
        view.setSelectionBehavior(view.SelectRows)
        _show(app, view)
        root = view.viewport()
        view.setCurrentIndex(model.index(0, 0))
        QTest.mouseMove(root, QPoint(150, 41))
        image = root.grab().toImage()
        viewport_geometry = root.geometry()
        assert viewport_geometry.width() > 150

        def pixel(x, y):
            return image.pixelColor(x * dpr, y * dpr)

        # Compose the translucent selection token on Base using painter rounding.
        base, accent = tokenColor("surface", dark), tokenColor("accent-soft", dark)
        expected = [round(b * (1 - accent.alphaF()) + a * accent.alphaF())
                    for b, a in zip(base.getRgb()[:3], accent.getRgb()[:3])]
        assert max(abs(a - b) for a, b in zip(pixel(50, 13).getRgb()[:3], expected)) <= 1
        assert pixel(0, 13) == tokenColor("accent", dark)
        assert pixel(50, 41) == tokenColor("hover", dark)
        assert pixel(99, 41) == tokenColor("divider", dark)
        image = view.horizontalHeader().viewport().grab().toImage()
        assert pixel(50, 29) == tokenColor("divider", dark)


def test_item_widgets_keep_items_current_across_changes():
    with offscreen() as app:
        listing = QListWidget()
        a = QListWidgetItem("first", listing)
        b = QListWidgetItem("second", listing)
        listing.setCurrentItem(b)
        assert listing.takeItem(0) is a and listing.currentItem() is b and listing.currentRow() == 0
        listing.insertItem(0, a)
        assert listing.currentRow() == 1 and listing.currentItem() is b

        tree = QTreeWidget()
        tree.setHeaderLabels(["A", "B"])
        a = QTreeWidgetItem(tree, ["alpha", "old"])
        b = QTreeWidgetItem(tree, ["beta", "two"])
        tree.setEditTriggers(tree.EditKeyPressed)
        a.setFlags(a.flags() | Qt.ItemIsEditable)
        _show(app, tree)
        changes = QSignalSpy(tree.itemChanged)
        current = QSignalSpy(tree.currentItemChanged)
        tree.setCurrentItem(b, 0)
        tree.setCurrentItem(a, 1)
        assert current[-1] == [a, b]
        QTest.keyClick(tree, Qt.Key_F2)
        QTest.keyClicks(tree, "new")
        QTest.keyClick(tree, Qt.Key_Return)
        assert a.text(1) == "new" and changes == [[a, 1]]

        table = QTableWidget(2, 2)
        z, a = QTableWidgetItem("z"), QTableWidgetItem("a")
        table.setItem(0, 0, z)
        table.setItem(0, 1, QTableWidgetItem("partner"))
        table.setItem(1, 0, a)
        table.sortItems(0)
        assert table.item(0, 0) is a and table.item(1, 0) is z
        assert table.item(1, 1).text() == "partner"


def test_combo_completion_is_attached_to_the_inline_editor():
    with offscreen() as app:
        combo = QComboBox()
        combo.addItems(["alpha", "alps", "beta"])
        combo.setEditable(True)
        default = combo.completer()
        assert default is combo.lineEdit().completer()
        assert default.model().stringList() == ["alpha", "alps", "beta"]
        combo.setItemText(1, "alpine")
        assert default.model().stringList() == ["alpha", "alpine", "beta"]
        completer = QCompleter(["alpha", "alpine", "beta"])
        combo.setCompleter(completer)
        _show(app, combo, (210, 32))
        combo.lineEdit().selectAll()
        QTest.keyClicks(combo, "bet")
        assert completer.popup().isVisible()
        signals = QSignalSpy(combo.activated)
        QTest.keyClick(combo, Qt.Key_Down)
        QTest.keyClick(combo, Qt.Key_Return)
        assert combo.currentIndex() == 2 and combo.currentText() == "beta" and signals == [[2]]


def test_alternate_grid_span_and_visible_only_data():
    class CountingModel(QAbstractTableModel):
        def __init__(self):
            super().__init__()
            self.calls = []

        def rowCount(self, parent=QModelIndex()):
            return 0 if parent.isValid() else 1_000_000

        def columnCount(self, parent=QModelIndex()):
            return 0 if parent.isValid() else 10

        def data(self, index, role=Qt.DisplayRole):
            self.calls.append((index.row(), index.column(), role))
            return f"{index.row()}/{index.column()}" if role == Qt.DisplayRole else None

    with offscreen() as app:
        model = CountingModel()
        table = QTableView()
        table.setAlternatingRowColors(True)
        table.setModel(model)
        _show(app, table, (500, 340))
        assert model.calls and all(row < 12 and column < 5 for row, column, role in model.calls)
        assert len(model.calls) <= 12 * 5 * 7 * 1.5
        table.setSpan(0, 0, 2, 2)
        assert table.rowSpan(1, 1) == table.columnSpan(1, 1) == 2
        assert table.visualRect(model.index(1, 1)).size() == QSize(200, 56)
        assert table.indexAt(QPoint(155, 35)) == model.index(0, 0)
        table.clearSpans()
        assert table.indexAt(QPoint(155, 35)) == model.index(1, 1)


def test_view_style_option_can_be_initialized_externally():
    item = QStandardItem("role text")
    item.setCheckState(Qt.PartiallyChecked)
    item.setData(QColor("red"), Qt.ForegroundRole)
    model = QStandardItemModel()
    model.appendRow(item)
    option = QStyleOptionViewItem()
    QStyledItemDelegate().initStyleOption(option, item.index())
    assert option.text == "role text" and option.checkState == Qt.PartiallyChecked


def test_default_combo_inline_completion_activates_once():
    with offscreen() as app:
        combo = QComboBox()
        combo.addItems(["alpha", "beta"])
        combo.setEditable(True)
        _show(app, combo)
        combo.lineEdit().selectAll()
        activated = QSignalSpy(combo.activated)
        QTest.keyClicks(combo, "be")
        assert combo.lineEdit().selectedText() == "ta"
        QTest.keyClick(combo, Qt.Key_Return)
        assert combo.currentIndex() == 1 and activated == [[1]]


def test_hidden_list_rows_follow_model_moves_and_layout():
    with offscreen() as app:
        model = QStringListModel(["z", "x", "y"])
        view = QListView()
        view.setModel(model)
        view.setRowHidden(1, True)
        model.insertRow(0)
        assert not view.isRowHidden(1) and view.isRowHidden(2)
        model.sort(0)
        assert model.index(1, 0).data() == "x" and view.isRowHidden(1)


def test_single_selection_ctrl_click_can_deselect():
    with offscreen() as app:
        view = QListView()
        model = QStringListModel(["a", "b", "c"])
        view.setModel(model)
        _show(app, view)
        view.setCurrentIndex(model.index(1, 0))
        QTest.mouseClick(view.viewport(), modifier=Qt.ControlModifier,
                         pos=view.visualRect(model.index(1, 0)).center())
        assert view.currentIndex().row() == 1 and not view.selectionModel().hasSelection()


def test_header_sections_follow_direct_model_structure():
    with offscreen() as app:
        model = QStandardItemModel(5, 4)
        table = QTableView()
        table.setModel(model)
        _show(app, table)
        header = table.horizontalHeader()
        header.resizeSection(1, 133)
        header.hideSection(3)
        header.moveSection(1, 0)
        assert model.insertColumn(0)
        assert header.sectionSize(2) == 133
        assert header.visualIndex(2) == 0
        assert header.isSectionHidden(4)
        assert model.removeColumn(1)
        assert header.sectionSize(1) == 133 and header.isSectionHidden(3)
        header.hide()
        assert table.viewportMargins().top() == 0
        header.show()
        assert table.viewportMargins().top() == 30
        table.setLayoutDirection(Qt.RightToLeft)
        assert table.viewportMargins().right() == table.verticalHeader().width()


def test_resize_rows_to_contents_uses_wrapping_width():
    with offscreen() as app:
        table = QTableView()
        model = QStandardItemModel(2, 1)
        model.setData(model.index(0, 0), "A sequence of words that wraps into several lines")
        table.setModel(model)
        _show(app, table)
        table.setColumnWidth(0, 78)
        table.resizeRowToContents(0)
        assert table.rowHeight(0) > 28
        table.setWordWrap(False)
        table.resizeRowToContents(0)
        assert table.rowHeight(0) == 28
