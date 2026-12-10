"""Tree, table, column, editor and record-mapping behavior."""

from itertools import product

import pytest

from kestrelui.QtCore import QFileInfo, QPoint, Qt
from kestrelui.QtGui import QIcon, QStandardItem, QStandardItemModel
from kestrelui.QtWidgets import (
    QCheckBox, QColumnView, QComboBox, QDataWidgetMapper, QDoubleSpinBox, QFileIconProvider,
    QFileSystemModel, QItemEditorFactory, QLabel, QLineEdit, QListView, QPlainTextEdit,
    QSpinBox, QStandardItemEditorCreator, QStyledItemDelegate, QTableWidget, QTableWidgetItem,
    QTableWidgetSelectionRange, QTextEdit, QTreeWidget, QTreeWidgetItem, QTreeWidgetItemIterator,
    QWidget,
)
from kestrelui.test import QSignalSpy, QTest, offscreen


Iterator = QTreeWidgetItemIterator


def sample_tree():
    tree = QTreeWidget()
    root = QTreeWidgetItem(tree, ["root"])
    child = QTreeWidgetItem(root, ["child"])
    grandchild = QTreeWidgetItem(child, ["grandchild"])
    sibling = QTreeWidgetItem(root, ["sibling"])
    other = QTreeWidgetItem(tree, ["other"])
    root.setExpanded(True)
    child.setExpanded(True)
    return tree, [root, child, grandchild, sibling, other]


@pytest.mark.parametrize("mask", range(32))
@pytest.mark.parametrize("flag,checked", [(Iterator.Checked, True), (Iterator.NotChecked, False)])
def test_checked_preorder(mask, flag, checked):
    with offscreen():
        tree, items = sample_tree()
        values = [(mask >> position) & 1 for position in range(len(items))]
        for item, value in zip(items, values):
            item.setCheckState(0, Qt.Checked if value else Qt.Unchecked)
        assert list(Iterator(tree, flag)) == [item for item, value in zip(items, values) if bool(value) == checked]


@pytest.mark.parametrize("name,exceptional_true", [
    ("Hidden", True), ("NotHidden", False), ("Selected", True), ("Unselected", False),
    ("Selectable", False), ("NotSelectable", True), ("DragEnabled", False), ("DragDisabled", True),
    ("DropEnabled", False), ("DropDisabled", True), ("Editable", True), ("NotEditable", False),
    ("Enabled", False), ("Disabled", True),
])
def test_tree_state_filters(name, exceptional_true):
    with offscreen():
        tree, items = sample_tree()
        sibling = items[3]
        tree.setSelectionMode(tree.MultiSelection)
        if name in ("Selected", "Unselected"):
            sibling.setSelected(True)
        else:
            sibling.setHidden(True)
            sibling.setDisabled(True)
            sibling.setFlags((sibling.flags() & ~(Qt.ItemIsSelectable | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled))
                             | Qt.ItemIsEditable)
        result = list(Iterator(tree, getattr(Iterator, name)))
        assert (sibling in result) == exceptional_true
        assert (items[0] in result) != exceptional_true


@pytest.mark.parametrize("start,step", list(product(range(5), range(-4, 5))))
def test_iterator_steps_from_item(start, step):
    with offscreen():
        _, items = sample_tree()
        iterator = Iterator(items[start])
        copy = Iterator(iterator)
        iterator += step
        position = start + step
        assert iterator.value() is (items[position] if 0 <= position < len(items) else None)
        assert copy.value() is items[start]


@pytest.mark.parametrize("bounds", [
    (0, 0, 0, 0), (0, 0, 1, 1), (0, 1, 2, 1), (1, 0, 1, 3), (2, 1, 3, 3), (0, 0, 3, 3),
])
@pytest.mark.parametrize("remove_center", [False, True])
def test_table_range(bounds, remove_center):
    with offscreen():
        table = QTableWidget(4, 4)
        for row, col in product(range(4), repeat=2):
            table.setItem(row, col, QTableWidgetItem(f"{row},{col}"))
        top, left, bottom, right = bounds
        selection = QTableWidgetSelectionRange(top, left, bottom, right)
        assert (selection.rowCount(), selection.columnCount()) == (bottom - top + 1, right - left + 1)
        table.setRangeSelected(selection, True)
        ideal = set(product(range(top, bottom + 1), range(left, right + 1)))
        if remove_center:
            table.setRangeSelected(QTableWidgetSelectionRange(1, 1, 1, 1), False)
            ideal.discard((1, 1))
        assert {(i.row(), i.column()) for i in table.selectedIndexes()} == ideal
        covered = set()
        for rect in table.selectedRanges():
            covered.update(product(range(rect.topRow(), rect.bottomRow() + 1),
                                   range(rect.leftColumn(), rect.rightColumn() + 1)))
        assert covered == ideal


def records():
    model = QStandardItemModel(3, 2)
    for row in range(3):
        model.setData(model.index(row, 0), f"Record {row}")
        model.setData(model.index(row, 1), row + 10)
    return model


@pytest.mark.parametrize("policy", [QDataWidgetMapper.AutoSubmit, QDataWidgetMapper.ManualSubmit])
@pytest.mark.parametrize("section", [0, 1, 2])
def test_mapper_keyboard_and_submission(policy, section):
    with offscreen() as app:
        host = QWidget()
        host.resize(260, 120)
        line, number = QLineEdit(host), QSpinBox(host)
        line.setGeometry(10, 10, 210, 32)
        number.setGeometry(10, 54, 210, 32)
        model = records()
        mapper = QDataWidgetMapper()
        mapper.setModel(model)
        mapper.setSubmitPolicy(policy)
        mapper.addMapping(line, 0)
        mapper.addMapping(number, 1)
        indices = QSignalSpy(mapper.currentIndexChanged)
        mapper.setCurrentIndex(section)
        assert indices == [[section]]
        assert line.text() == f"Record {section}" and number.value() == section + 10
        host.show()
        app.processEvents()
        QTest.mouseClick(line, Qt.LeftButton)
        line.selectAll()
        QTest.keyClicks(line, "Updated")
        QTest.mouseClick(number.lineEdit(), Qt.LeftButton)
        QTest.keyClick(number, Qt.Key_Up)
        QTest.mouseClick(line, Qt.LeftButton)
        if policy == mapper.ManualSubmit:
            assert model.index(section, 0).data() == f"Record {section}"
            assert mapper.submit()
        assert model.index(section, 0).data() == "Updated"
        assert model.index(section, 1).data() == section + 11
        if section < 2:
            mapper.toNext()
            assert line.text() == f"Record {section + 1}"
            assert number.value() == section + 11
        else:
            mapper.toFirst()
            assert line.text() == "Record 0"


@pytest.mark.parametrize("widget_type,name,value", [
    (QLineEdit, b"text", "Edited"), (QSpinBox, b"value", 27), (QDoubleSpinBox, b"value", 0.25),
    (QComboBox, b"currentText", "Two"), (QCheckBox, b"checked", True),
    (QTextEdit, b"html", "<p>Ready</p>"), (QPlainTextEdit, b"plainText", "Line\nBreak"),
])
def test_mapper_default_properties(widget_type, name, value):
    with offscreen():
        model = QStandardItemModel(1, 1)
        model.setData(model.index(0, 0), value)
        editor = widget_type()
        if widget_type is QComboBox:
            editor.addItems(["One", "Two"])
        mapper = QDataWidgetMapper()
        mapper.setModel(model)
        mapper.addMapping(editor, 0)
        mapper.toFirst()
        assert mapper.mappedPropertyName(editor) == name
        assert mapper.mappedSection(editor) == 0
        assert mapper.mappedWidgetAt(0) is editor
        if widget_type is QTextEdit:
            assert editor.toPlainText() == "Ready"
        else:
            assert mapper.submit()
            assert model.index(0, 0).data() == value


def test_mapper_vertical_root_delegate_and_revert():
    class Delegate(QStyledItemDelegate):
        def setEditorData(self, editor, index):
            editor.setText("Field " + index.data())

        def setModelData(self, editor, model, index):
            model.setData(index, editor.text().removeprefix("Field "))

    with offscreen():
        model = QStandardItemModel()
        folder = QStandardItem("root")
        folder.appendRow([QStandardItem("A"), QStandardItem("B")])
        model.appendRow(folder)
        mapper = QDataWidgetMapper()
        mapper.setModel(model)
        mapper.setOrientation(Qt.Vertical)
        mapper.setRootIndex(folder.index())
        mapper.setItemDelegate(Delegate(mapper))
        edit = QLineEdit()
        mapper.addMapping(edit, 0)
        mapper.toLast()
        assert edit.text() == "Field B"
        edit.setText("Field C")
        assert mapper.submit()
        edit.setText("Field D")
        mapper.revert()
        assert edit.text() == "Field C"
        mapper.toPrevious()
        assert edit.text() == "Field A"


@pytest.mark.parametrize("index,id,value,editor_type", [
    (str, 10, "x", QLineEdit), (int, 2, 17, QSpinBox), (float, 6, 0.25, QDoubleSpinBox),
    (bool, 1, True, QComboBox),
])
def test_factory_defaults(index, id, value, editor_type):
    with offscreen():
        model = QStandardItemModel(1, 1)
        model.setData(model.index(0, 0), value)
        delegate = QStyledItemDelegate()
        parent = QWidget()
        editor = delegate.createEditor(parent, None, model.index(0, 0))
        assert isinstance(editor, editor_type)
        delegate.setEditorData(editor, model.index(0, 0))
        delegate.setModelData(editor, model, model.index(0, 0))
        assert model.index(0, 0).data(Qt.EditRole) == value
        factory = QItemEditorFactory.defaultFactory()
        assert factory.valuePropertyName(index) == factory.valuePropertyName(id)


@pytest.mark.parametrize("shared", [False, True])
def test_delegate_uses_registered_creator(shared):
    with offscreen():
        factory = QItemEditorFactory()
        factory.registerEditor(int, QStandardItemEditorCreator(QLineEdit, b"text"))
        delegate = QStyledItemDelegate()
        model = QStandardItemModel(1, 1)
        model.setData(model.index(0, 0), 12)
        try:
            if shared:
                QItemEditorFactory.setDefaultFactory(factory)
            else:
                delegate.setItemEditorFactory(factory)
            editor = delegate.createEditor(QWidget(), None, model.index(0, 0))
            assert isinstance(editor, QLineEdit)
            delegate.setEditorData(editor, model.index(0, 0))
            assert editor.text() == "12"
            editor.setText("42")
            delegate.setModelData(editor, model, model.index(0, 0))
            assert model.index(0, 0).data() == "42"
        finally:
            QItemEditorFactory.setDefaultFactory(None)


@pytest.mark.parametrize("icon_type", list(QFileIconProvider.IconType))
def test_file_icons_are_copyable(icon_type):
    with offscreen():
        provider = QFileIconProvider()
        icon = provider.icon(icon_type)
        assert isinstance(icon, QIcon) and not icon.isNull()
        assert not icon.pixmap(16, 16).isNull()


def test_filesystem_provider_hooks(tmp_path):
    class Provider(QFileIconProvider):
        def icon(self, info):
            assert isinstance(info, QFileInfo)
            return super().icon(self.Desktop)

        def type(self, info):
            return "Provider label"

    file = tmp_path / "test.doc"
    file.touch()
    with offscreen():
        model = QFileSystemModel()
        root = model.setRootPath(str(tmp_path))
        if model.canFetchMore(root):
            model.fetchMore(root)
        item = model.index(str(file))
        default = model.iconProvider()
        assert default.type(QFileInfo(str(file))) == "DOC File"
        provider = Provider()
        provider.setOptions(provider.DontUseCustomDirectoryIcons)
        model.setIconProvider(provider)
        assert model.iconProvider() is provider
        assert model.type(item) == "Provider label"
        assert not model.fileIcon(item).isNull()


@pytest.mark.parametrize("rtl", [False, True])
@pytest.mark.parametrize("widths", [[200, 200, 200], [160, 90, 220], [241, 180, 128]])
def test_column_navigation(rtl, widths):
    with offscreen() as app:
        model = QStandardItemModel()
        folder = QStandardItem("Folder")
        child = QStandardItem("Child folder")
        leaf = QStandardItem("Leaf")
        child.appendRow(leaf)
        folder.appendRow(child)
        model.appendRow(folder)
        view = QColumnView()
        view.setColumnWidths(widths)
        if rtl:
            view.setLayoutDirection(Qt.RightToLeft)
        view.resize(400, 240)
        view.setModel(model)
        preview = QLabel("Preview")
        view.setPreviewWidget(preview)
        spy = QSignalSpy(view.updatePreviewWidget)
        view.show()
        app.processEvents()
        first = view.findChildren(QListView)[0]
        QTest.mouseClick(first.viewport(), Qt.LeftButton, pos=QPoint(48, 14))
        assert view.currentIndex() == folder.index()
        assert view.columnWidths() == widths[:2]
        forward, back = (Qt.Key_Left, Qt.Key_Right) if rtl else (Qt.Key_Right, Qt.Key_Left)
        QTest.keyClick(view, forward)
        assert view.currentIndex() == child.index()
        QTest.keyClick(view, forward)
        assert view.currentIndex() == leaf.index()
        assert spy == [[leaf.index()]]
        assert preview.isVisible()
        assert view.horizontalScrollBar().maximum() > 0
        QTest.keyClick(view, back)
        assert view.currentIndex() == child.index()
        assert not preview.isVisible()


@pytest.mark.parametrize("rtl", [False, True])
def test_column_grip_resizes_with_pointer(rtl):
    with offscreen() as app:
        model = QStandardItemModel()
        model.appendRow(QStandardItem("Document"))
        view = QColumnView()
        if rtl:
            view.setLayoutDirection(Qt.RightToLeft)
        view.resize(480, 220)
        view.setModel(model)
        view.show()
        app.processEvents()
        start = QPoint(view.viewport().width() - 198 if rtl else 198, 40)
        target = start + QPoint(-25 if rtl else 25, 0)
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=start)
        QTest.mouseMove(view.viewport(), target)
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=target)
        assert view.columnWidths() == [225]
