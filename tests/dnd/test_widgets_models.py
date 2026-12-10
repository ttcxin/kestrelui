"""Text editors, item-model transfer, and item-view drag behavior."""

from itertools import product

import pytest

from kestrelui.core import QMimeData, QModelIndex, QPersistentModelIndex, QPoint, QStringListModel, QTimer, Qt
from kestrelui.core._model_mime import ITEM_DATA
from kestrelui.gui import QColor, QDrag, QStandardItem, QStandardItemModel, kestrelDarkPalette
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, grabWindow, offscreen_fixture as offscreen, simulateExternalDrop
from kestrelui.widgets import (
    QAbstractItemView, QFileSystemModel, QLineEdit, QListWidget, QPlainTextEdit, QTableWidget,
    QTableWidgetItem, QTextEdit, QTreeWidget, QTreeWidgetItem, QWidget,
)


def _gesture(source, start, target, end, mods=Qt.NoModifier, during=None):
    QTest.mousePress(source, pos=start)

    def complete():
        if source._kestrel_app._drag_session is None:
            return
        driver.stop()
        try:
            if during is not None:
                source._kestrel_app.processEvents()
                during()
        finally:
            QTest.mouseRelease(target, modifier=mods, pos=end)

    driver = QTimer()
    driver.setInterval(1)
    driver.timeout.connect(complete)
    driver.start()
    fallback = QTimer()
    fallback.setSingleShot(True)
    fallback.timeout.connect(QDrag.cancel)
    fallback.start(500)
    try:
        QTest.mouseMove(target, end, modifier=mods)
        source._kestrel_app.processEvents()
    finally:
        fallback.stop()
        driver.stop()


@pytest.mark.parametrize("model_type", [QStringListModel, QStandardItemModel])
@pytest.mark.parametrize("row", [0, 1, 2, -1])
@pytest.mark.parametrize("action", [Qt.CopyAction, Qt.MoveAction, Qt.IgnoreAction, Qt.LinkAction])
@pytest.mark.parametrize("wire", [False, True])
def test_model_mime_actions_and_insertion(model_type, row, action, wire):
    root = QModelIndex()

    def build(values):
        if model_type is QStringListModel:
            return QStringListModel(values)
        model = QStandardItemModel(0, 1)
        for value in values:
            model.appendRow(QStandardItem(value))
        return model

    origin = build(["a", "b", "c"])
    destination = build(["first", "last"])
    mime = origin.mimeData([origin.index(2, 0), origin.index(0, 0), origin.index(0, 0)])
    assert mime.formats() == [ITEM_DATA]
    if wire:
        transport = QMimeData()
        transport.setData(ITEM_DATA, mime.data(ITEM_DATA))
        mime = transport
    assert destination.canDropMimeData(mime, action, row, 0, root) == (action != Qt.LinkAction)
    assert destination.dropMimeData(mime, action, row, 0, root) == (action != Qt.LinkAction)
    expected = ["first", "last"]
    if action in (Qt.CopyAction, Qt.MoveAction):
        row = 2 if row < 0 else row
        expected[row:row] = ["a", "c"]
    assert [destination.index(i, 0).data() for i in range(destination.rowCount())] == expected
    assert origin.rowCount() == 3


@pytest.mark.parametrize("payload", [b"", b"\xff", b"null", b'{"version":2,"rows":[]}',
                                     b'{"version":1,"rows":[{"-2":{}}]}',
                                     b'{"version":1,"rows":[{"0":{"0":{"unknown":[]}}}]}',
                                     b'{"version":1,"rows":[{"0":null}]}'])
def test_model_invalid_mime_is_rejected_without_mutation(payload):
    model = QStringListModel(["unchanged"])
    mime = QMimeData()
    mime.setData(ITEM_DATA, payload)
    assert not model.canDropMimeData(mime, Qt.CopyAction, 0, 0, QModelIndex())
    assert not model.dropMimeData(mime, Qt.MoveAction, 0, 0, QModelIndex())
    assert model.stringList() == ["unchanged"]


def test_standard_model_wire_encodes_roles_and_local_copy_preserves_children():
    source = QStandardItemModel()
    item = QStandardItem("folder")
    item.setData({"attachment": (b"data", None)}, Qt.UserRole)
    item.setData(QColor("red"), Qt.UserRole + 1)
    item.appendRow(QStandardItem("nested"))
    source.appendRow(item)
    mime = source.mimeData([source.index(0, 0)])
    destination = QStandardItemModel(0, 1)
    assert destination.dropMimeData(mime, Qt.CopyAction, 0, 0, QModelIndex())
    assert destination.item(0).child(0).text() == "nested"
    assert destination.item(0).data(Qt.UserRole + 1) == QColor("red")
    wire = QMimeData()
    wire.setData(ITEM_DATA, mime.data(ITEM_DATA))
    assert destination.dropMimeData(wire, Qt.CopyAction, 1, 0, QModelIndex())
    assert destination.item(1).data(Qt.UserRole) == {"attachment": (b"data", None)}
    assert destination.item(1).data(Qt.UserRole + 1) is None


@pytest.mark.parametrize("name, source, target", [
    ("NoDragDrop", False, False), ("DragOnly", True, False), ("DropOnly", False, True),
    ("DragDrop", True, True), ("InternalMove", True, True),
])
def test_view_drag_drop_modes_and_replacement_viewport(offscreen, name, source, target):
    view = QListWidget()
    view.setDragDropMode(getattr(QAbstractItemView.DragDropMode, name))
    assert view.dragEnabled() == source
    assert view.acceptDrops() == view.viewport().acceptDrops() == target
    view.setViewport(QWidget())
    assert view.viewport().acceptDrops() == target
    assert view.autoScrollMargin() == 16 and view.hasAutoScroll()
    view.setAutoScrollMargin(12)
    view.setDropIndicatorShown(False)
    view.setDragDropOverwriteMode(True)
    assert view.autoScrollMargin() == 12 and not view.showDropIndicator() and view.dragDropOverwriteMode()


@pytest.mark.parametrize("editor_type", [QLineEdit, QPlainTextEdit, QTextEdit])
@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("action", [Qt.CopyAction, Qt.MoveAction])
def test_editor_copy_or_move_between_positions(offscreen, editor_type, side, action):
    line = editor_type("before word after")
    line.setGeometry(20, 20, 280, 100)
    line.show()
    offscreen.processEvents()
    if editor_type is QLineEdit:
        assert not line.dragEnabled()
        line.setDragEnabled(True)
        line.setSelection(7, 4)
        widget = line
        _, _, x, y, _, _ = line._placement()
        press = QPoint(round(x + line.fontMetrics().horizontalAdvance("before w")), round(y + 5))
        contents = line.text
    else:
        widget = line.viewport()
        cursor = line.textCursor()
        cursor.setPosition(8)
        press = line.cursorRect(cursor).center()
        cursor.setPosition(7)
        cursor.setPosition(11, cursor.KeepAnchor)
        line.setTextCursor(cursor)
        contents = line.toPlainText
    mods = Qt.ControlModifier if action == Qt.CopyAction else Qt.NoModifier
    point = QPoint(1 if side == "left" else 220, press.y())
    _gesture(widget, press, widget, point, mods)
    remainder = "before word after" if action == Qt.CopyAction else "before  after"
    assert contents() == ("word" + remainder if side == "left" else remainder + "word")
    line.undo()
    assert contents() == "before word after"


@pytest.mark.parametrize("from_editor,to_editor", list(product([QLineEdit, QPlainTextEdit, QTextEdit], repeat=2)))
@pytest.mark.parametrize("copy", [False, True])
def test_cross_editor_drag(offscreen, from_editor, to_editor, copy):
    window = QWidget()
    window.setGeometry(20, 20, 520, 160)
    source, target = from_editor("word left", window), to_editor("right", window)
    source.setGeometry(0, 5, 220, 100)
    target.setGeometry(250, 5, 220, 100)
    window.show()
    offscreen.processEvents()
    if from_editor is QLineEdit:
        source.setDragEnabled(True)
        source.setSelection(0, 4)
    else:
        cursor = source.textCursor()
        cursor.setPosition(4, cursor.KeepAnchor)
        source.setTextCursor(cursor)
    source_widget = source if from_editor is QLineEdit else source.viewport()
    target_widget = target if to_editor is QLineEdit else target.viewport()
    mods = Qt.ControlModifier if copy else Qt.NoModifier
    _gesture(source_widget, QPoint(15, 50 if from_editor is QLineEdit else 10), target_widget,
             QPoint(160, 50 if to_editor is QLineEdit else 10), mods)
    assert (source.text() if from_editor is QLineEdit else source.toPlainText()) == ("word left" if copy else " left")
    assert (target.text() if to_editor is QLineEdit else target.toPlainText()) == "rightword"


@pytest.mark.parametrize("editable", [True, False])
@pytest.mark.parametrize("editor", [QLineEdit, QTextEdit, QPlainTextEdit])
def test_external_text_drop_honors_read_only(offscreen, editor, editable):
    widget = editor("original")
    widget.resize(250, 100)
    widget.setReadOnly(not editable)
    widget.show()
    point = QPoint(160, 50 if editor is QLineEdit else 12)
    mime = QMimeData()
    mime.setText(" dropped")
    simulateExternalDrop(widget, point, mime)
    assert (widget.text() if editor is QLineEdit else widget.toPlainText()) == (
        "original dropped" if editable else "original")


def test_rich_editor_hooks_drive_copy_paste_and_drop(offscreen):
    calls = []

    class Rich(QTextEdit):
        def createMimeDataFromSelection(self):
            calls.append("create")
            return super().createMimeDataFromSelection()

        def canInsertFromMimeData(self, data):
            calls.append("check")
            return super().canInsertFromMimeData(data)

        def insertFromMimeData(self, data):
            calls.append("insert")
            super().insertFromMimeData(data)

    source = Rich()
    source.setHtml("<b>bold</b>")
    source.selectAll()
    source.copy()
    mime = offscreen.clipboard().mimeData()
    assert isinstance(mime, QMimeData) and mime.hasHtml()
    target = Rich()
    target.resize(240, 100)
    target.show()
    simulateExternalDrop(target, QPoint(20, 10), mime)
    assert target.toPlainText() == "bold"
    cursor = target.textCursor()
    cursor.setPosition(2)
    assert cursor.charFormat().fontWeight() > 50
    assert calls == ["create", "check", "check", "insert"]


@pytest.mark.parametrize("kind", ["list", "table", "tree"])
@pytest.mark.parametrize("source_row,target_row", [(0, 2), (1, 3), (3, 0), (2, 1)])
@pytest.mark.parametrize("below", [False, True])
def test_item_widgets_reorder_with_persistent_identity(offscreen, kind, source_row, target_row, below):
    text = ["a", "b", "c", "d"]
    if kind == "tree":
        view = QTreeWidget()
        for label in text:
            QTreeWidgetItem(view, [label])
        get = view.topLevelItem
        label = lambda item: item.text(0)
    elif kind == "table":
        view = QTableWidget(4, 2)
        for row, value in enumerate(text):
            view.setItem(row, 0, QTableWidgetItem(value))
            view.setItem(row, 1, QTableWidgetItem(value.upper()))
        get = lambda row: view.item(row, 0)
        label = lambda item: item.text()
    else:
        view = QListWidget()
        view.addItems(text)
        get = view.item
        label = lambda item: item.text()
    view.setDragDropMode(view.InternalMove)
    view.resize(300, 230)
    view.show()
    offscreen.processEvents()
    model = view.model()
    item = get(source_row)
    index = QPersistentModelIndex(model.index(source_row, 0))
    start = view.visualRect(index).center()
    rect = view.visualRect(model.index(target_row, 0))
    point = QPoint(rect.center().x(), rect.bottom() - 1 if below else rect.top() + 1)
    _gesture(view.viewport(), start, view.viewport(), point)
    destination = target_row + below - (source_row < target_row + below)
    text.insert(destination, text.pop(source_row))
    assert [label(get(row)) for row in range(4)] == text
    assert index.row() == destination and get(destination) is item
    if kind == "table":
        assert view.item(destination, 1).text() == label(item).upper()


@pytest.mark.parametrize("copy", [False, True])
@pytest.mark.parametrize("row", [0, 1, 2])
def test_exchange_list_items(offscreen, copy, row):
    root = QWidget()
    root.setGeometry(60, 60, 450, 220)
    source, target = QListWidget(root), QListWidget(root)
    source.setGeometry(0, 0, 200, 180)
    target.setGeometry(220, 0, 200, 180)
    source.addItems(["moving", "stays"])
    target.addItems(["first", "second"])
    for view in (source, target):
        view.setDragDropMode(view.DragDrop)
        view.setDefaultDropAction(Qt.MoveAction)
    root.show()
    offscreen.processEvents()
    point = (QPoint(20, target.visualItemRect(target.item(row)).top() + 1) if row < 2
             else QPoint(20, 140))
    _gesture(source.viewport(), source.visualItemRect(source.item(0)).center(), target.viewport(),
             point, Qt.ControlModifier if copy else Qt.NoModifier)
    expected = ["first", "second"]
    expected.insert(row, "moving")
    assert [target.item(i).text() for i in range(target.count())] == expected
    assert [source.item(i).text() for i in range(source.count())] == (["moving", "stays"] if copy else ["stays"])


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("position", ["above", "on", "below"])
def test_drop_indicator_accent_pixels(offscreen, dark, position):
    view = QListWidget()
    if dark:
        view.setPalette(kestrelDarkPalette())
    view.setDragDropMode(view.InternalMove)
    item_flags = Qt.ItemIsDropEnabled | Qt.ItemIsEnabled | Qt.ItemIsDragEnabled | Qt.ItemIsSelectable
    view.addItems(["source", "destination", "other"])
    view.item(1).setFlags(item_flags)
    view.setDragDropOverwriteMode(True)
    view.resize(210, 140)
    view.show()
    offscreen.processEvents()
    target = view.visualItemRect(view.item(1))
    y = {"above": target.top() + 1, "on": target.center().y(), "below": target.bottom() - 1}[position]
    point = QPoint(120, y)
    captures = []

    def inspect():
        captures.append((view.dropIndicatorPosition(), grabWindow(view)))

    _gesture(view.viewport(), view.visualItemRect(view.item(0)).center(), view.viewport(), point, during=inspect)
    state, frame = captures[0]
    assert state == {"above": view.AboveItem, "on": view.OnItem, "below": view.BelowItem}[position]
    scale = int(view.devicePixelRatioF())
    origin = view.viewport().pos()
    accent = tokenColor("accent", dark)
    x = (origin.x() + target.left() + 70) * scale
    y = (origin.y() + (target.bottom() + 1 if position == "below" else target.top())) * scale
    assert frame.pixelColor(x, y) == accent
    if position != "on":
        assert frame.pixelColor(x, y - 1) == accent
        circle = (origin.x() + target.left() + 4) * scale
        assert frame.pixelColor(circle, y - scale - 1) != frame.pixelColor(x, y - scale - 1)


def test_auto_scroll_while_drag_is_held_and_file_model_is_read_only(offscreen):
    view = QListWidget()
    view.setDragDropMode(view.InternalMove)
    view.addItems([str(i) for i in range(40)])
    view.resize(190, 115)
    view.show()
    offscreen.processEvents()
    values = []

    def inspect():
        QTest.qWait(100)
        values.append(view.verticalScrollBar().value())
        QDrag.cancel()

    _gesture(view.viewport(), view.visualItemRect(view.item(0)).center(), view.viewport(),
             QPoint(35, view.viewport().height() - 3), during=inspect)
    assert values[0] >= 2
    assert not view._drop_scroll.isActive()
    assert not QFileSystemModel().supportedDropActions()


@pytest.mark.parametrize("wire", [False, True])
def test_standard_model_drop_into_columnless_root(wire):
    origin = QStandardItemModel()
    origin.appendRow([QStandardItem("first"), QStandardItem("second")])
    mime = origin.mimeData([origin.index(0, 0), origin.index(0, 1)])
    if wire:
        transported = QMimeData()
        transported.setData(ITEM_DATA, mime.data(ITEM_DATA))
        mime = transported
    destination = QStandardItemModel()
    assert destination.canDropMimeData(mime, Qt.CopyAction, -1, -1, QModelIndex())
    assert destination.dropMimeData(mime, Qt.CopyAction, -1, -1, QModelIndex())
    assert destination.columnCount() == 2
    assert [destination.item(0, column).text() for column in range(2)] == ["first", "second"]


def test_table_overwrite_move_retains_other_source_columns(offscreen):
    root = QWidget()
    root.setGeometry(100, 100, 560, 185)
    source, target = QTableWidget(2, 2, root), QTableWidget(2, 2, root)
    for view, x, prefix in ((source, 0, "a"), (target, 280, "b")):
        view.setGeometry(x, 0, 260, 160)
        view.setDragDropMode(view.DragDrop)
        view.setDefaultDropAction(Qt.MoveAction)
        for row in range(2):
            for column in range(2):
                view.setItem(row, column, QTableWidgetItem(f"{prefix}{row}{column}"))
    root.show()
    offscreen.processEvents()
    _gesture(source.viewport(), source.visualRect(source.model().index(0, 0)).center(),
             target.viewport(), target.visualRect(target.model().index(0, 0)).center())
    assert source.rowCount() == target.rowCount() == 2
    assert source.item(0, 0).text() == ""
    assert source.item(0, 1).text() == "a01"
    assert target.item(0, 0).text() == "a00"
    assert target.item(0, 1).text() == "b01"


@pytest.mark.parametrize("action", [Qt.CopyAction, Qt.MoveAction])
def test_tree_drop_transfers_a_branch_and_its_columns(offscreen, action):
    root = QWidget()
    root.setGeometry(100, 100, 550, 220)
    left, right = QTreeWidget(root), QTreeWidget(root)
    for x, view in ((0, left), (270, right)):
        view.setGeometry(x, 0, 255, 200)
        view.setHeaderLabels(["Name", "Kind"])
        view.setDragDropMode(view.DragDrop)
        view.setSelectionBehavior(view.SelectRows)
        view.setDefaultDropAction(action)
    parent = QTreeWidgetItem(left, ["Folder", "Group"])
    QTreeWidgetItem(parent, ["Child", "Text"])
    root.show()
    offscreen.processEvents()
    _gesture(left.viewport(), left.visualItemRect(parent).center(), right.viewport(), QPoint(30, 30))
    assert right.topLevelItemCount() == 1
    copied = right.topLevelItem(0)
    assert (copied.text(0), copied.text(1), copied.child(0).text(0)) == ("Folder", "Group", "Child")
    assert right.itemFromIndex(right.model().index(0, 1)) is copied
    assert left.topLevelItemCount() == (1 if action == Qt.CopyAction else 0)
