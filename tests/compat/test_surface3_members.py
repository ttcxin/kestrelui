"""Behavioral coverage for the third compatibility pass."""

import gc
from itertools import product

import pytest

from kestrelui.QtCore import (
    QBuffer, QByteArray, QDataStream, QDir, QEvent, QEventLoop, QIODevice, QMetaType,
    QModelIndex, QObject, QPoint, QRect, QSize, QSortFilterProxyModel, QUrl, QVariant, Qt, pyqtSignal,
)
from kestrelui.QtGui import (
    QColor, QFont, QIcon, QImage, QPixmap, QStandardItem, QStandardItemModel,
    QTextCursor, QTextDocument, QTextList, QTextListFormat,
)
from kestrelui.QtWidgets import (
    QAction, QComboBox, QFileDialog, QFormLayout, QGridLayout, QLabel, QListView, QMenu, QPlainTextEdit,
    QTableView, QWidget,
)
from kestrelui.test import QSignalSpy, QTest, offscreen


@pytest.fixture
def gui():
    with offscreen() as app:
        yield app


@pytest.mark.parametrize("kind", [int, str, float, bytes, bool])
@pytest.mark.parametrize("duplicates", [1, 2, 3, 5, 8, 13])
@pytest.mark.parametrize("queued", [False, True])
def test_connection_notifications_and_sender_index(gui, kind, duplicates, queued):
    class Emitter(QObject):
        sent = pyqtSignal(kind)

        def __init__(self):
            super().__init__()
            self.notifications = []

        def connectNotify(self, signal):
            self.notifications.append(("add", signal.methodSignature(), self.isSignalConnected(signal)))

        def disconnectNotify(self, signal):
            self.notifications.append(("remove", signal.methodSignature(), self.isSignalConnected(signal)))

    class Receiver(QObject):
        def __init__(self):
            super().__init__()
            self.calls = []

        def receive(self, value):
            self.calls.append((self.sender(), self.senderSignalIndex(), value))

    source, target = Emitter(), Receiver()
    mode = Qt.QueuedConnection if queued else Qt.DirectConnection
    handles = [source.sent.connect(target.receive, type=mode) for _ in range(duplicates)]
    assert source.receivers(source.sent) == duplicates
    _, signature, _ = source.notifications[0]
    method = source.metaObject().indexOfSignal(signature)
    assert method >= 0 and source.isSignalConnected(source.metaObject().method(method))
    value = kind(1)
    source.sent.emit(value)
    if queued:
        assert not target.calls
        gui.processEvents()
    assert target.calls == [(source, method, value)] * duplicates
    assert target.senderSignalIndex() == -1
    assert QObject.disconnect(handles[-1])
    assert not QObject.disconnect(handles[-1])
    assert source.notifications[-1] == ("remove", signature, duplicates > 1)
    source.disconnect()
    assert source.receivers(source.sent) == 0


@pytest.mark.parametrize("encoding", ["alpha", "notes space", "é", "目录", "#hash", "percent%"])
@pytest.mark.parametrize("mode", [QFileDialog.List, QFileDialog.Detail])
@pytest.mark.parametrize("folder_count", [1, 2, 3, 4, 5])
def test_file_urls_and_dialog_state_roundtrip(gui, tmp_path, encoding, mode, folder_count):
    sidebar = []
    for i in range(folder_count):
        directory = tmp_path / f"{encoding}-{i}"
        directory.mkdir()
        sidebar.append(QUrl.fromLocalFile(str(directory)))
    current = sidebar[-1]
    path = directory / f"{encoding}.txt"
    path.write_text("contents")
    dialog = QFileDialog(directory=str(tmp_path))
    dialog.setSidebarUrls(sidebar)
    dialog.setViewMode(mode)
    dialog.setDirectoryUrl(current)
    dialog.setSupportedSchemes(["file"])
    dialog.setHistory([str(tmp_path), str(directory)])
    assert dialog.directoryUrl() == current
    assert dialog.supportedSchemes() == ["file"]
    selection = QSignalSpy(dialog.urlsSelected)
    single = QSignalSpy(dialog.urlSelected)
    dialog.selectUrl(QUrl.fromLocalFile(str(path)))
    dialog.accept()
    assert single == [[QUrl.fromLocalFile(str(path))]]
    assert selection == [[[QUrl.fromLocalFile(str(path))]]]
    restored = QFileDialog(directory=str(tmp_path))
    assert restored.restoreState(dialog.saveState())
    assert restored.viewMode() == mode
    assert restored.history() == [str(tmp_path), str(directory)]
    assert restored.sidebarUrls() == sidebar
    assert restored.directoryUrl() == current
    assert not restored.restoreState(QByteArray(b"broken"))


@pytest.mark.parametrize("format", [QImage.Format_ARGB32, QImage.Format_ARGB32_Premultiplied,
                                   QImage.Format_RGB32, QImage.Format_RGBA8888, QImage.Format_RGB888,
                                   QImage.Format_RGBX8888, QImage.Format_Grayscale8, QImage.Format_Indexed8])
@pytest.mark.parametrize("size", [(1, 3), (5, 4), (8, 8), (19, 2), (2, 19), (16, 16)])
@pytest.mark.parametrize("write", ["fill", "bits", "metadata", "detach"])
def test_image_cache_identity_distinguishes_modified_copies(format, size, write):
    source = QImage(*size, format)
    assert source.isDetached()
    key = source.cacheKey()
    copy = QImage(source)
    assert not source.isDetached() and not copy.isDetached() and copy.cacheKey() == key
    if write == "fill":
        copy.fill(Qt.red)
    elif write == "bits":
        copy.bits()
    elif write == "metadata":
        copy.setText("title", "Copy")
    else:
        copy.detach()
    assert source.isDetached() and copy.isDetached()
    assert source.cacheKey() == key and copy.cacheKey() != key


@pytest.mark.parametrize("mode", [QIcon.Normal, QIcon.Disabled, QIcon.Active, QIcon.Selected])
@pytest.mark.parametrize("state", [QIcon.On, QIcon.Off])
@pytest.mark.parametrize("extent", [8, 11, 16, 20, 28, 32, 48])
def test_icon_mask_and_cache_identity_survive_swap(gui, extent, state, mode):
    image = QPixmap(extent, extent)
    image.fill(QColor("#247bc6"))
    icon = QIcon()
    icon.addPixmap(image, mode, state)
    initial = icon.cacheKey()
    clone = QIcon(icon)
    assert not icon.isDetached() and clone.cacheKey() == initial
    clone.setIsMask(True)
    mask_key = clone.cacheKey()
    assert clone.isMask() and not icon.isMask() and mask_key != initial
    icon.swap(clone)
    assert icon.isMask() and icon.cacheKey() == mask_key
    assert clone.cacheKey() == initial
    assert icon.pixmap(extent, mode, state).toImage().pixelColor(0, 0) == QColor("#247bc6")
    del clone
    gc.collect(0)
    assert icon.isDetached()


@pytest.mark.parametrize("corner", [Qt.TopLeftCorner, Qt.TopRightCorner, Qt.BottomLeftCorner, Qt.BottomRightCorner])
@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("stride,count", [(1, 3), (2, 3), (3, 4), (3, 8), (4, 7), (5, 12)])
def test_grid_origin_and_default_positioning(gui, corner, orientation, stride, count):
    host = QWidget()
    layout = QGridLayout(host)
    layout.setOriginCorner(corner)
    layout.setDefaultPositioning(stride, orientation)
    for i in range(count):
        layout.addWidget(QLabel(str(i), host))
    host.resize(360, 280)
    host.show()
    gui.processEvents()
    positions = [(i // stride, i % stride) for i in range(count)]
    if orientation == Qt.Vertical:
        positions = [(column, row) for row, column in positions]
    for index, (row, col) in enumerate(positions):
        item = layout.itemAtPosition(row, col)
        assert item.widget().text() == str(index)
        assert layout.cellRect(row, col).contains(item.geometry().center())
    first = layout.cellRect(0, 0).center()
    if layout.columnCount() > 1:
        last_column = layout.cellRect(0, layout.columnCount() - 1).center()
        assert (first.x() < last_column.x()) == (corner in (Qt.TopLeftCorner, Qt.BottomLeftCorner))
    if layout.rowCount() > 1:
        last_row = layout.cellRect(layout.rowCount() - 1, 0).center()
        assert (first.y() < last_row.y()) == (corner in (Qt.TopLeftCorner, Qt.TopRightCorner))
    assert layout.originCorner() == corner


@pytest.mark.parametrize("count,columns", list(product([1, 2, 4, 7, 12], [1, 2, 3, 4, 5])))
@pytest.mark.parametrize("branch", [False, True])
def test_combo_external_model_tracks_root_column_and_role_changes(gui, count, columns, branch):
    model = QStandardItemModel()
    if branch:
        holder = QStandardItem("Root")
        model.appendRow(holder)
    else:
        holder = model.invisibleRootItem()
    for row in range(count):
        holder.appendRow([QStandardItem(f"{row}/{column}") for column in range(columns)])
    combo = QComboBox()
    combo.setPlaceholderText("Choose")
    combo.setModel(model)
    combo.setView(QListView())
    combo.setRootModelIndex(holder.index())
    combo.setModelColumn(columns - 1)
    assert combo.model() is model and combo.view().model() is model
    assert combo.rootModelIndex() == holder.index()
    assert combo.placeholderText() == "Choose" and combo.currentIndex() == -1
    assert combo.count() == count
    combo.setCurrentIndex(count - 1)
    assert combo.currentText() == f"{count - 1}/{columns - 1}"
    changed = QSignalSpy(combo.currentTextChanged)
    combo.setItemText(count - 1, "Updated")
    assert holder.child(count - 1, columns - 1).text() == "Updated"
    assert changed == [["Updated"]]


@pytest.mark.parametrize("text,direction", [("left to right", Qt.LeftToRight), ("  שלום", Qt.RightToLeft),
                                            ("123 😀", Qt.LeftToRight), ("٢ عربي", Qt.RightToLeft),
                                            ("", Qt.LeftToRight), ("汉字", Qt.LeftToRight)])
@pytest.mark.parametrize("number", range(8))
def test_text_block_format_ranges_metadata_and_revision(text, direction, number):
    document = QTextDocument("intro\n" + text + "\noutro")
    block = document.findBlockByNumber(1)
    assert block.textDirection() == direction
    assert block.contains(block.position())
    assert not block.contains(block.position() + block.length())
    block.setRevision(10 + number)
    block.setLineCount(number)
    assert block.revision() == 10 + number and block.lineCount() == number
    block.clearLayout()
    assert block.lineCount() == 1
    assert document.allFormats()[block.blockFormatIndex()] == block.blockFormat()
    assert document.allFormats()[block.charFormatIndex()] == block.charFormat()
    assert sum(fmt.length for fmt in block.textFormats()) == len(text)
    cursor = QTextCursor(block)
    duplicate = QTextCursor(cursor)
    assert cursor.isCopyOf(duplicate)
    duplicate.setVisualNavigation(True)
    assert not cursor.isCopyOf(duplicate)
    previous = document.revision()
    duplicate.insertText("new")
    assert document.revision() > previous
    assert document.availableUndoSteps() >= 1
    document.undo()
    assert document.availableRedoSteps() >= 1


@pytest.mark.parametrize("width,maximum", list(product([12, 36, 80, 150, 240, 500], [20, 40, 100, 250, 600])))
def test_header_maximum_section_size_limits_geometry(gui, width, maximum):
    model = QStandardItemModel(3, 3)
    table = QTableView()
    table.setModel(model)
    header = table.horizontalHeader()
    header.setMinimumSectionSize(1)
    header.setMaximumSectionSize(maximum)
    header.resizeSection(1, width)
    assert header.maximumSectionSize() == maximum
    assert header.sectionSize(1) == min(width, maximum)
    assert header.sectionPosition(2) == header.sectionSize(0) + header.sectionSize(1)


@pytest.mark.parametrize("name", ["QWidget", "QObject", "QLabel", "object", "QWindow"])
@pytest.mark.parametrize("size", [1, 2, 4, 6, 9])
def test_qobject_type_and_dump_preserve_tree_names(gui, capsys, name, size):
    label = QLabel()
    label.pyqtConfigure(objectName="Text label")
    for index in range(size):
        child = QObject(label)
        child.pyqtConfigure(objectName=f"child {index}")
    assert label.inherits(name) == (name in {"QWidget", "QObject", "QLabel"})
    assert label.isWidgetType() and not label.isWindowType()
    label.dumpObjectTree()
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == size + 1 and lines[0].endswith("Text label")
    assert lines[-1].endswith(f"child {size - 1}")


def test_text_object_creation_and_group_hooks_are_virtual():
    observed = []

    class List(QTextList):
        def blockInserted(self, block):
            observed.append(("insert", block.text()))
            super().blockInserted(block)

        def blockRemoved(self, block):
            observed.append(("remove", block.text()))
            super().blockRemoved(block)

    class Document(QTextDocument):
        def createObject(self, format):
            observed.append(("create", format.isListFormat()))
            return List(self, self._creating_text_object) if format.isListFormat() else super().createObject(format)

    document = Document("task")
    cursor = QTextCursor(document)
    group = cursor.createList(QTextListFormat.ListDisc)
    assert isinstance(group, List)
    group.remove(cursor.block())
    assert observed == [("create", True), ("insert", "task"), ("remove", "task")]


def test_file_dialog_mime_and_proxy_drives_real_listing(gui, tmp_path):
    opened = tmp_path / "notes.txt"
    opened.write_text("hello")
    (tmp_path / "photo.png").write_bytes(b"png")
    dialog = QFileDialog(directory=str(tmp_path))
    dialog.setMimeTypeFilters(["text/plain", "image/png"])
    dialog.selectMimeTypeFilter("text/plain")
    assert dialog.selectedMimeTypeFilter() == "text/plain"
    proxy = QSortFilterProxyModel()
    dialog.setProxyModel(proxy)
    assert dialog.proxyModel() is proxy
    dialog.selectUrl(QUrl.fromLocalFile(str(opened)))
    assert dialog.selectedFiles() == [str(opened)]
    dialog.setFilter(QDir.Dirs | QDir.AllDirs | QDir.NoDotAndDotDot)
    assert not dialog.filter() & QDir.Files


def test_variant_metatype_and_model_data_roundtrip():
    buffer = QBuffer()
    buffer.open(QIODevice.ReadWrite)
    stream = QDataStream(buffer)
    value = QVariant("notes")
    value.save(stream)
    assert buffer.seek(0)
    clone = QVariant()
    clone.load(stream)
    assert clone.value() == "notes"
    assert bytes(QMetaType(QMetaType.QString).name()) == b"QString"
    assert QMetaType.typeFlags(QMetaType.QString) & QMetaType.NeedsConstruction
    assert QVariant.typeToName(QVariant.nameToType("QString")) == "QString"


def test_menu_and_plain_editor_new_members_render_and_notify(gui):
    editor = QPlainTextEdit()
    editor.setDocumentTitle("Draft")
    editor.appendHtml("<b>release notes</b>")
    assert editor.documentTitle() == "Draft" and editor.toPlainText() == "release notes"
    editor.setTextInteractionFlags(Qt.NoTextInteraction)
    assert editor.isReadOnly()
    menu = QMenu("Documents")
    action = menu.addAction("Open")
    section = menu.insertSection(action, "Files")
    assert menu.actions()[:2] == [section, action]
    menu.showTearOffMenu(QPoint(15, 20))
    assert menu.isTearOffMenuVisible()
    menu.hideTearOffMenu()
    assert not menu.isTearOffMenuVisible()


def test_layout_take_row_keeps_widgets_and_layout_menu_bar(gui):
    host = QWidget()
    layout = QFormLayout(host)
    menu = QLabel("Menu")
    layout.setMenuBar(menu)
    label, field = QLabel("Name"), QLabel("Ada")
    layout.addRow(label, field)
    host.resize(180, 120)
    host.show()
    gui.processEvents()
    assert menu.isVisible() and menu.geometry().bottom() < field.geometry().top()
    result = layout.takeRow(field)
    assert layout.rowCount() == 0
    assert result.labelItem.widget() is label and result.fieldItem.widget() is field


def test_event_loop_qobject_parent_and_dispatch(gui):
    owner = QObject()
    loop = QEventLoop(owner)
    assert owner.children() == [loop]
    gui.postEvent(loop, QEvent(QEvent.User))
    assert loop.processEvents()
