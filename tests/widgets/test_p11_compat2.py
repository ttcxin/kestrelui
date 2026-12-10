"""Regression tests for framework subclass entry points used in PyQt5 ports."""

import pytest

from kestrelui.QtCore import QAbstractListModel, QMimeData, QModelIndex, QPoint, QTimer, Qt
from kestrelui.QtGui import QStandardItem, QStandardItemModel
from kestrelui.QtTest import QTest
from kestrelui.QtWidgets import (
    QAbstractItemView, QApplication, QCompleter, QFontDialog, QHeaderView,
    QInputDialog, QLayout, QListView, QPushButton,
    QSlider, QStyle, QStyleOptionHeader, QStyleOptionSlider, QTableView, QTextEdit,
    QTreeView, QWidget,
)
from kestrelui.test import offscreen


class ExternalStorageLayout(QLayout):
    """Keep layout items in a Python container of the subclass's choosing."""

    def __init__(self, parent=None):
        self.container = []
        super().__init__(parent)

    def addItem(self, item):
        self.container.append(item)
        self.invalidate()

    def count(self):
        return len(self.container)

    def itemAt(self, index):
        return self.container[index] if 0 <= index < self.count() else None

    def takeAt(self, index):
        return self.container.pop(index) if 0 <= index < self.count() else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return 80 if width < 120 else 48


@pytest.mark.parametrize("installed_first", [False, True])
def test_custom_layout_adopts_virtual_items(installed_first):
    with offscreen() as app:
        host = QWidget()
        layout = ExternalStorageLayout(host if installed_first else None)
        button = QPushButton("Read")
        layout.addWidget(button)
        if not installed_first:
            host.setLayout(layout)
        host.resize(100, 90)
        host.show()
        app.processEvents()
        assert button.parentWidget() is host
        assert button.isVisible()
        assert layout.indexOf(button) == 0
        assert layout.minimumHeightForWidth(100) == 80
        layout.removeWidget(button)
        assert layout.count() == 0
        assert button.parentWidget() is host


@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_header_calls_virtual_paint_section(orientation, direction):
    class Header(QHeaderView):
        def __init__(self):
            super().__init__(orientation)
            self.sections = {}

        def paintSection(self, painter, rect, logicalIndex):
            option = QStyleOptionHeader()
            self.initStyleOption(option)
            assert option.orientation == orientation
            assert option.direction == direction
            assert painter.isActive()
            self.sections[logicalIndex] = rect
            super().paintSection(painter, rect, logicalIndex)

    with offscreen() as app:
        table = QTableView()
        header = Header()
        table.setLayoutDirection(direction)
        if orientation == Qt.Horizontal:
            table.setHorizontalHeader(header)
        else:
            table.setVerticalHeader(header)
        table.setModel(QStandardItemModel(2, 2, table))
        table.resize(420, 280)
        table.show()
        app.processEvents()
        header.grab()
        assert set(header.sections) == {0, 1}
        assert not header.sections[0].intersects(header.sections[1])


@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_slider_handle_wins_overlap_with_groove(orientation, direction):
    with offscreen():
        slider = QSlider(orientation)
        slider.resize(180, 180)
        slider.setLayoutDirection(direction)
        slider.setValue(50)
        option = QStyleOptionSlider()
        slider.initStyleOption(option)
        style = slider.style()
        groove = style.subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderGroove, slider)
        handle = style.subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, slider)
        overlap = groove.intersected(handle)
        assert not overlap.isEmpty()
        assert style.hitTestComplexControl(QStyle.CC_Slider, option, overlap.center(), slider) == QStyle.SC_SliderHandle


@pytest.mark.parametrize("preselect", [False, True])
def test_custom_completer_only_inserts_at_editor_cursor(preselect):
    with offscreen() as app:
        editor = QTextEdit()
        editor.setPlainText("Visited ")
        editor.resize(350, 200)
        cursor = editor.textCursor()
        cursor.movePosition(cursor.End)
        editor.setTextCursor(cursor)
        editor.show()
        app.processEvents()

        completer = QCompleter(["Brno", "Cork"], editor)
        completer.setWidget(editor)
        completer.activated[str].connect(editor.insertPlainText)
        popup = completer.popup()
        if preselect:
            popup.setCurrentIndex(completer.completionModel().index(0, 0))
        completer.complete(editor.cursorRect())
        if not preselect:
            QTest.keyClick(editor, Qt.Key_Down)
        QTest.keyClick(editor, Qt.Key_Return)
        assert editor.toPlainText() == "Visited Brno"


def test_font_dialog_options_can_be_set_before_showing():
    with offscreen() as app:
        dialog = QFontDialog()
        dialog.setOptions(QFontDialog.NoButtons | QFontDialog.DontUseNativeDialog)
        dialog.show()
        app.processEvents()
        assert dialog.testOption(QFontDialog.DontUseNativeDialog)
        dialog.setOption(QFontDialog.NoButtons, False)
        assert dialog.options() == QFontDialog.DontUseNativeDialog


@pytest.mark.parametrize("mode,value", [("Text", "entry"), ("Int", 42), ("Double", 3.25)])
@pytest.mark.parametrize("accept", [False, True])
def test_reusable_input_dialog_signals_follow_active_mode(mode, value, accept):
    with offscreen() as app:
        dialog = QInputDialog()
        signal = getattr(dialog, mode.lower() + "ValueSelected")
        values = []
        signal.connect(values.append)
        getattr(dialog, f"set{mode}Value")(value)
        assert dialog.inputMode() == getattr(QInputDialog, f"{mode}Input")
        dialog.show()
        app.processEvents()
        (dialog.accept if accept else dialog.reject)()
        assert values == ([value] if accept else [])
        dialog.setInputMode(QInputDialog.TextInput)
        assert getattr(dialog, mode.lower() + "Value")() == value


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_tree_plus_and_minus_toggle_lazy_branch(direction):
    class Lazy(QStandardItemModel):
        def canFetchMore(self, parent):
            return parent.isValid() and parent.parent() == QModelIndex() and not self.rowCount(parent)

        def fetchMore(self, parent):
            self.itemFromIndex(parent).appendRow(QStandardItem("sample"))

        def hasChildren(self, parent=QModelIndex()):
            return self.canFetchMore(parent) or super().hasChildren(parent)

    with offscreen() as app:
        tree = QTreeView()
        tree.setLayoutDirection(direction)
        model = Lazy(tree)
        model.appendRow(QStandardItem("crate"))
        tree.setModel(model)
        tree.show()
        app.processEvents()
        branch = model.index(0, 0)
        tree.setCurrentIndex(branch)
        QTest.keyClick(tree, Qt.Key_Plus)
        assert tree.isExpanded(branch)
        assert model.rowCount(branch) == 1
        QTest.keyClick(tree, Qt.Key_Minus)
        assert not tree.isExpanded(branch)


def test_internal_drag_can_be_implemented_using_only_model_mime_methods():
    class MoveByMime(QAbstractListModel):
        def __init__(self, parent):
            super().__init__(parent)
            self.rows = ["first", "last"]
            self.drop_count = 0
            self.remove_count = 0

        def rowCount(self, parent=QModelIndex()):
            return 0 if parent.isValid() else len(self.rows)

        def data(self, index, role=Qt.DisplayRole):
            return self.rows[index.row()] if index.isValid() and role == Qt.DisplayRole else None

        def flags(self, index):
            if index.isValid():
                return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled
            return Qt.ItemIsDropEnabled

        def supportedDropActions(self):
            return Qt.MoveAction

        def mimeTypes(self):
            return ["application/x-test-order"]

        def mimeData(self, indexes):
            payload = QMimeData()
            payload.setData(self.mimeTypes()[0], indexes[0].data().encode())
            return payload

        def removeRows(self, row, count, parent=QModelIndex()):
            self.remove_count += 1
            return False

        def dropMimeData(self, data, action, row, column, parent):
            assert bytes(data.data(self.mimeTypes()[0])) == b"first"
            if not self.beginMoveRows(QModelIndex(), 0, 0, parent, row):
                return False
            self.rows.append(self.rows.pop(0))
            self.endMoveRows()
            self.drop_count += 1
            return True

    with offscreen() as app:
        view = QListView()
        model = MoveByMime(view)
        view.setModel(model)
        view.setDragDropMode(QAbstractItemView.InternalMove)
        view.resize(220, 200)
        view.show()
        app.processEvents()
        viewport = view.viewport()
        start = view.visualRect(model.index(0, 0)).center()
        destination = QPoint(start.x(), viewport.height() - 24)

        def drop():
            QTest.mouseMove(viewport, destination)
            QTest.mouseRelease(viewport, Qt.LeftButton, pos=destination)

        QTest.mousePress(viewport, Qt.LeftButton, pos=start)
        QTimer.singleShot(30, drop)
        QTest.mouseMove(viewport, start + QPoint(QApplication.startDragDistance() + 5, 0))
        QTest.qWait(60)
        assert model.drop_count == 1
        assert model.remove_count == 0
        assert model.rows == ["last", "first"]
