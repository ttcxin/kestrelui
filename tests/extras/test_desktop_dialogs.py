"""Exercise the desktop dialogs and filesystem model through public entry points."""

from pathlib import Path

import pytest

from kestrelui.core import QDateTime, QDir, QModelIndex, QPersistentModelIndex, QPoint, QSize, Qt, QTimer
from kestrelui.gui import QColor, QFont, QFontDatabase, QIcon
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import (
    QColorDialog, QComboBox, QDialogButtonBox, QFileDialog, QFileSystemModel, QFontDialog,
    QLineEdit, QListView, QListWidget, QMessageBox, QSlider, QSpinBox, QToolButton, QTreeView,
)


@pytest.fixture
def files(tmp_path):
    """Create a small file hierarchy used by model and dialog cases."""
    (tmp_path / "a.txt").write_text("1234567")
    (tmp_path / "b.png").write_bytes(b"PNG")
    (tmp_path / ".hidden").write_text("hidden")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "nested.txt").write_text("nested")
    return tmp_path


def _show(app, dialog):
    dialog.show()
    app.processEvents()


def _names(model, root):
    return [model.fileName(model.index(row, 0, root)) for row in range(model.rowCount(root))]


def _drive_modal(app, expected, script, delay=0):
    errors = []

    def drive():
        modal = app.activeModalWidget()
        try:
            assert isinstance(modal, expected)
            script(modal)
        except BaseException as error:
            errors.append(error)
            if modal is not None and modal.isVisible():
                modal.reject()

    QTimer.singleShot(delay, drive)
    return errors


@pytest.mark.parametrize("column", range(4))
@pytest.mark.parametrize("order", (Qt.AscendingOrder, Qt.DescendingOrder))
@pytest.mark.parametrize("filter_type", ("all", "hidden", "files", "dirs"))
def test_model_sorted_and_filtered(files, column, order, filter_type):
    model = QFileSystemModel()
    flags, expected = {
        "all": (QDir.Dirs | QDir.Files, {"sub", "a.txt", "b.png"}),
        "hidden": (QDir.Dirs | QDir.Files | QDir.Hidden, {"sub", "a.txt", "b.png", ".hidden"}),
        "files": (QDir.Files, {"a.txt", "b.png"}),
        "dirs": (QDir.Dirs, {"sub"}),
    }[filter_type]
    model.setFilter(flags | QDir.NoDotAndDotDot)
    root = model.setRootPath(files)
    assert root.isValid() and not root.parent().isValid()
    tracked = QPersistentModelIndex(model.index(files / "a.txt"))
    model.sort(column, order)
    names = _names(model, root)
    assert set(names) == expected
    if "sub" in expected:
        assert names[0] == "sub"
    if "a.txt" in expected:
        assert tracked.isValid()
        assert model.fileName(model.index(tracked.row(), 0, root)) == "a.txt"
    if column == 0:
        dirs = ["sub"] if "sub" in names else []
        assert names == dirs + sorted(expected - {"sub"}, reverse=order == Qt.DescendingOrder)


@pytest.mark.parametrize("case", (QDir.Filter(0), QDir.CaseSensitive))
@pytest.mark.parametrize("disable", (True, False))
@pytest.mark.parametrize("pattern", ("*.png", "*.PNG", "*.txt", "*.none"))
def test_model_name_filters(files, case, disable, pattern):
    model = QFileSystemModel()
    model.setFilter(model.filter() | case)
    root = model.setRootPath(files)
    model.setNameFilterDisables(disable)
    model.setNameFilters([pattern])
    assert model.nameFilters() == [pattern]
    assert model.nameFilterDisables() is disable
    expected = ["sub"]
    if pattern == "*.txt":
        expected.append("a.txt")
    if pattern == "*.png" or (pattern == "*.PNG" and not case):
        expected.append("b.png")
    names = _names(model, root)
    if disable:
        enabled = [name for name in names if model.index(files / name).flags() & Qt.ItemIsEnabled]
        assert names == ["sub", "a.txt", "b.png"]
        assert enabled == expected
    else:
        assert names == expected


def test_model_details_and_lazy_children(app, files):
    model = QFileSystemModel()
    loaded = QSignalSpy(model.directoryLoaded)
    inserted = QSignalSpy(model.rowsInserted)
    root = model.setRootPath(files)
    assert loaded == [[files.as_posix()]]
    assert inserted == [[root, 0, 2]]
    sub = model.index(files / "sub")
    assert model.rowCount(sub) == 0
    assert model.hasChildren(sub) and model.canFetchMore(sub)
    model.fetchMore(sub)
    assert loaded[-1] == [(files / "sub").as_posix()]
    assert inserted[-1] == [sub, 0, 0]
    assert not model.canFetchMore(sub)
    nested = model.index(files / "sub" / "nested.txt")
    assert nested.parent() == sub
    assert nested.column() == 0
    assert model.index(files / "a.txt", 2).data() == "TXT File"
    assert model.index(files / "b.png", 1).data() == "3 B"
    assert model.columnCount() == 4
    assert [model.headerData(i, Qt.Horizontal) for i in range(4)] == ["Name", "Size", "Type", "Date Modified"]
    assert model.fileInfo(nested).fileName() == "nested.txt"
    assert model.size(nested) == 6
    assert model.size(sub) == 0
    assert isinstance(model.lastModified(nested), QDateTime)
    assert model.lastModified(nested).isValid()
    assert nested.data(model.FilePathRole) == (files / "sub" / "nested.txt").as_posix()
    for index in (sub, nested):
        icon = index.data(Qt.DecorationRole)
        assert isinstance(icon, QIcon)
        assert not icon.isNull()
        assert icon.pixmap(QSize(24, 24), devicePixelRatio=2).size() == QSize(48, 48)
    assert not model.index(files / "missing").isValid()
    assert not model.index(files.parent).isValid()
    assert model.rowCount(QModelIndex()) == 1


@pytest.mark.parametrize("mode", (QFileDialog.List, QFileDialog.Detail))
def test_select_file_and_enter_folder(app, files, mode):
    dialog = QFileDialog(directory=files, filter="Images (*.png);;Text files (*.txt)")
    dialog.setFileMode(dialog.ExistingFile)
    dialog.setViewMode(mode)
    _show(app, dialog)
    view = dialog.findChild(QListView, "listView") if mode == dialog.List else dialog.findChild(QTreeView, "treeView")
    assert dialog.size() == QSize(640, 420)
    assert _names(view.model(), view.rootIndex()) == ["sub", "b.png"]
    entered = QSignalSpy(dialog.directoryEntered)
    sub = view.model().index(files / "sub")
    QTest.mouseDClick(view.viewport(), pos=view.visualRect(sub).center())
    assert entered == [[(files / "sub").as_posix()]]
    assert dialog.directory().absolutePath() == (files / "sub").as_posix()
    view.setFocus()
    QTest.keyClick(view, Qt.Key_Backspace)
    assert entered == [[(files / "sub").as_posix()], [files.as_posix()]]
    assert dialog.directory().absolutePath() == files.as_posix()
    QTest.mouseClick(dialog.findChild(QToolButton, "backButton"))
    assert dialog.directory().absolutePath() == (files / "sub").as_posix()
    QTest.mouseClick(dialog.findChild(QToolButton, "forwardButton"))
    assert dialog.directory().absolutePath() == files.as_posix()


@pytest.mark.parametrize("name,filter,initial", [
    ("b.png", "Images (*.png)", ""),
    ("a.txt", "Images (*.png);;Text (*.txt)", "Text (*.txt)"),
    ("a.txt", "All files (*)", ""),
])
def test_open_static_with_timer(app, files, name, filter, initial):
    def type_name(dialog):
        field = dialog.findChild(QLineEdit, "fileNameEdit")
        QTest.keyClicks(field, name)
        QTest.keyClick(field, Qt.Key_Return)
        if dialog.isVisible():
            dialog.reject()
    errors = _drive_modal(app, QFileDialog, type_name)
    result = QFileDialog.getOpenFileName(None, "Open Image", files.as_posix(), filter, initial)
    assert not errors
    assert result == ((files / name).as_posix(), initial or filter)


@pytest.mark.parametrize("choice", ("open", "open-many", "save", "directory", "color", "font"))
def test_static_cancellation(app, files, choice):
    initial_font = QFont("Kestrel Test Family", 14)
    functions = {
        "open": (QFileDialog, lambda: QFileDialog.getOpenFileName(directory=files), ("", "")),
        "open-many": (QFileDialog, lambda: QFileDialog.getOpenFileNames(directory=files), ([], "")),
        "save": (QFileDialog, lambda: QFileDialog.getSaveFileName(directory=files), ("", "")),
        "directory": (QFileDialog, lambda: QFileDialog.getExistingDirectory(directory=files), ""),
        "color": (QColorDialog, lambda: QColorDialog.getColor(QColor("blue")), QColor()),
        "font": (QFontDialog, lambda: QFontDialog.getFont(initial_font), (initial_font, False)),
    }
    dialog_type, call, expected = functions[choice]

    def cancel(dialog):
        buttons = dialog.findChild(QDialogButtonBox)
        QTest.mouseClick(buttons.button(QDialogButtonBox.Cancel))

    errors = _drive_modal(app, dialog_type, cancel)
    assert call() == expected
    assert not errors


@pytest.mark.parametrize("yes", (False, True))
def test_existing_save_overwrite(app, files, yes):
    def fill(dialog):
        def answer(question):
            button = QMessageBox.Yes if yes else QMessageBox.No
            QTest.mouseClick(question.button(button))

        field = dialog.findChild(QLineEdit, "fileNameEdit")
        QTest.keyClicks(field, "a.txt")
        errors = _drive_modal(app, QMessageBox, answer, delay=10)
        QTest.keyClick(field, Qt.Key_Return)
        assert not errors
        assert dialog.isVisible() is not yes
        if dialog.isVisible():
            QTest.keyClick(field, Qt.Key_Escape)

    errors = _drive_modal(app, QFileDialog, fill)
    result = QFileDialog.getSaveFileName(None, "Save As", files, "Text (*.txt)")
    assert not errors
    assert result == (((files / "a.txt").as_posix(), "Text (*.txt)") if yes else ("", ""))


@pytest.mark.parametrize("filename,suffix,expected", [
    ("draft", "txt", "draft.txt"), ("draft", ".md", "draft.md"),
    ("draft.log", ".md", "draft.log"), ("draft.", ".md", "draft."), ("draft", "", "draft"),
])
def test_default_suffix_and_selection_signals(app, files, filename, suffix, expected):
    dialog = QFileDialog(directory=files)
    dialog.setAcceptMode(dialog.AcceptSave)
    dialog.setDefaultSuffix(suffix)
    dialog.setOption(dialog.DontConfirmOverwrite)
    _show(app, dialog)
    single, several = QSignalSpy(dialog.fileSelected), QSignalSpy(dialog.filesSelected)
    dialog.selectFile(filename)
    assert dialog.selectedFiles() == [(files / expected).as_posix()]
    QTest.mouseClick(dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Save))
    assert single == [[(files / expected).as_posix()]]
    assert several == [[[(files / expected).as_posix()]]]
    assert dialog.result() == dialog.Accepted


@pytest.mark.parametrize("keyboard", (False, True))
def test_get_existing_directory(app, files, keyboard):
    def choose(dialog):
        view = dialog.findChild(QListView, "listView")
        assert _names(view.model(), view.rootIndex()) == ["sub"]
        if keyboard:
            view.setFocus()
            QTest.keyClick(view, Qt.Key_Down)
        else:
            index = view.model().index(files / "sub")
            QTest.mouseClick(view.viewport(), pos=view.visualRect(index).center())
        QTest.mouseClick(dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Open))
    errors = _drive_modal(app, QFileDialog, choose)
    assert QFileDialog.getExistingDirectory(directory=files) == (files / "sub").as_posix()
    assert not errors


@pytest.mark.parametrize("typed", (False, True))
def test_get_open_files(app, files, typed):
    def choose(dialog):
        view = dialog.findChild(QListView, "listView")
        field = dialog.findChild(QLineEdit, "fileNameEdit")
        if typed:
            QTest.keyClicks(field, '"a.txt" "b.png"')
            QTest.keyClick(field, Qt.Key_Return)
        else:
            for name, modifiers in (("a.txt", Qt.NoModifier), ("b.png", Qt.ControlModifier)):
                index = view.model().index(files / name)
                QTest.mouseClick(view.viewport(), modifier=modifiers, pos=view.visualRect(index).center())
            QTest.mouseClick(dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Open))
        if dialog.isVisible():
            dialog.reject()
    errors = _drive_modal(app, QFileDialog, choose)
    paths, selected = QFileDialog.getOpenFileNames(directory=files, filter="All files (*)")
    assert not errors
    assert paths == [(files / "a.txt").as_posix(), (files / "b.png").as_posix()]
    assert selected == "All files (*)"


def test_file_dialog_completion_typeahead_and_filter_signal(app, files):
    dialog = QFileDialog(directory=files, filter="Images (*.png);;Text (*.txt)")
    dialog.setOptions(dialog.HideNameFilterDetails | dialog.ReadOnly | dialog.DontUseNativeDialog)
    _show(app, dialog)
    assert not dialog.findChild(QToolButton, "newFolderButton").isEnabled()
    combo = dialog.findChild(QComboBox, "fileTypeCombo")
    assert combo.currentText() == "Images"
    assert dialog.selectedNameFilter() == "Images (*.png)"
    changed = QSignalSpy(dialog.filterSelected)
    combo.setFocus()
    QTest.keyClick(combo, Qt.Key_Down)
    assert changed == [["Text (*.txt)"]]
    view = dialog.findChild(QListView, "listView")
    current = QSignalSpy(dialog.currentChanged)
    view.setFocus()
    QTest.keyClicks(view, "a")
    assert view.currentIndex().data() == "a.txt"
    assert current[-1] == [(files / "a.txt").as_posix()]
    location = dialog.findChild(QLineEdit, "lookInEdit")
    location.setFocus()
    location.selectAll()
    QTest.keyClicks(location, "su")
    assert location.text() == "sub"
    QTest.keyClick(location, Qt.Key_Return)
    assert dialog.directory().absolutePath() == (files / "sub").as_posix()


@pytest.mark.parametrize("initial,typed,options,expected", [
    ("#112233", "#336699", 0, "#ff336699"), ("#112233", "336699", 0, "#ff336699"),
    ("#000000", "#80449922", QColorDialog.ShowAlphaChannel, "#80449922"),
    ("#112233", "#FFFFFF", 0, "#ffffffff"), ("#123456", "#000000", 0, "#ff000000"),
])
def test_color_static_hex(app, initial, typed, options, expected):
    def choose(dialog):
        field = dialog.findChild(QLineEdit, "hexEdit")
        QTest.keyClicks(field, typed)
        QTest.keyClick(field, Qt.Key_Return)
        if dialog.isVisible():
            dialog.reject()
    errors = _drive_modal(app, QColorDialog, choose)
    color = QColorDialog.getColor(QColor(initial), options=options)
    assert not errors
    assert color.name(QColor.HexArgb) == expected


@pytest.mark.parametrize("key", (Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End))
def test_hue_updates_preview_through_input(app, key):
    dialog = QColorDialog(QColor("#336699"))
    _show(app, dialog)
    hue = dialog.findChild(QSlider, "hueSlider")
    preview = dialog.findChild(type(dialog._preview), "currentColorPreview")
    before = preview.grab().toImage().pixelColor(14, 14)
    changes = QSignalSpy(dialog.currentColorChanged)
    hue.setFocus()
    QTest.keyClick(hue, key)
    assert changes == [[dialog.currentColor()]]
    assert preview.grab().toImage().pixelColor(14, 14) != before


def test_color_square_alpha_and_invalid_hex(app):
    dialog = QColorDialog(QColor("#336699"))
    dialog.setOption(dialog.ShowAlphaChannel)
    _show(app, dialog)
    square = dialog._square
    QTest.mouseClick(square, pos=QPoint(square.width() - 2, 3))
    assert dialog.currentColor().saturation() > 245
    alpha = dialog.findChild(QSlider, "alphaSlider")
    alpha.setFocus()
    QTest.keyClick(alpha, Qt.Key_Home)
    assert dialog.currentColor().alpha() == 0
    field = dialog.findChild(QLineEdit, "hexEdit")
    field.setFocus()
    field.selectAll()
    QTest.keyClicks(field, "invalid")
    QTest.keyClick(field, Qt.Key_Return)
    assert dialog.isVisible()
    assert field.property("invalid")
    assert not dialog.selectedColor().isValid()


@pytest.mark.parametrize("size", (9, 12, 18, 32, 47))
@pytest.mark.parametrize("source", ("spin", "list"))
def test_font_static_selection(app, size, source):
    if size == 47 and source == "list":
        size = 48
    families = QFontDatabase.families()
    assert families
    chosen = families[min(1, len(families) - 1)]

    def choose(dialog):
        entries = dialog.findChild(QListWidget, "familyList")
        item = next(entries.item(row) for row in range(entries.count()) if entries.item(row).text() == chosen)
        entries.scrollTo(entries.indexFromItem(item))
        QTest.mouseClick(entries.viewport(), pos=entries.visualRect(entries.indexFromItem(item)).center())
        if source == "spin":
            spin = dialog.findChild(QSpinBox, "sizeSpinBox")
            editor = spin.lineEdit()
            editor.setFocus()
            editor.selectAll()
            QTest.keyClicks(editor, str(size))
        else:
            sizes = dialog.findChild(QListWidget, "sizeList")
            index = next(sizes.indexFromItem(sizes.item(row)) for row in range(sizes.count())
                         if sizes.item(row).text() == str(size))
            sizes.scrollTo(index)
            QTest.mouseClick(sizes.viewport(), pos=sizes.visualRect(index).center())
        QTest.mouseClick(dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok))

    errors = _drive_modal(app, QFontDialog, choose)
    font, ok = QFontDialog.getFont(QFont(families[0], 11), title="Sample Font")
    assert not errors
    assert ok
    assert (font.family(), font.pointSize()) == (chosen, size)


def test_file_dialog_creates_folder_and_refreshes(app, files):
    dialog = QFileDialog(directory=files)
    _show(app, dialog)
    from kestrelui.widgets import QInputDialog

    def name(prompt):
        entry = prompt.findChild(QLineEdit)
        QTest.keyClicks(entry, "Created")
        QTest.keyClick(entry, Qt.Key_Return)

    errors = _drive_modal(app, QInputDialog, name, delay=10)
    QTest.mouseClick(dialog.findChild(QToolButton, "newFolderButton"))
    assert not errors
    assert (files / "Created").is_dir()
    view = dialog.findChild(QListView, "listView")
    assert _names(view.model(), view.rootIndex()) == ["Created", "sub", "a.txt", "b.png"]


def test_model_dot_entries_can_be_enabled(files):
    model = QFileSystemModel()
    model.setFilter(QDir.Dirs | QDir.NoDotDot)
    root = model.setRootPath(files)
    assert _names(model, root) == [".", "sub"]
    dot = model.index(0, 0, root)
    assert not model.canFetchMore(dot)
    assert model.filePath(dot) == files.as_posix()
    assert model.index(files) == root
