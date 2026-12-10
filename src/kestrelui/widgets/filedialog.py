"""Kestrel file and directory chooser built from standard item views."""

from enum import IntEnum, IntFlag
import json as _json
import os
from os import path as _path
import sys
import re

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import (
    QByteArray as _QByteArray, QDir, QEvent, QFileInfo, QMimeDatabase as _QMimeDatabase, QSaveFile as _QSaveFile, QStandardPaths,
    QStorageInfo, QStringListModel, QUrl as _QUrl, Qt, QIODevice as _QIODevice, Signal,
)

from kestrelui.core.paths import _same_path

from .combobox import QComboBox
from .completer import QCompleter
from .dialog import QDialog
from .dialogbuttonbox import QDialogButtonBox
from .filesystemmodel import QFileSystemModel
from .inputdialog import QInputDialog
from .label import QLabel
from .layout import QGridLayout, QHBoxLayout, QVBoxLayout
from .lineedit import QLineEdit
from .listview import QListView
from .listwidget import QListWidget, QListWidgetItem
from .messagebox import QMessageBox
from .stackedwidget import QStackedWidget
from .style.kestrel._extras import file_glyph_icon
from .toolbutton import QToolButton
from .treeview import QTreeView


def _name_filter(text):
    label, opening, patterns = text.rpartition("(")
    if opening and patterns.endswith(")"):
        return label.strip(), patterns[:-1].split()
    return text, []


class QFileDialog(QDialog):
    """Choose local files or directories in a Kestrel list or detail view."""

    class FileMode(IntEnum):
        """Choose the kind and number of paths the dialog accepts."""

        AnyFile, ExistingFile, Directory, ExistingFiles, DirectoryOnly = range(5)

    class AcceptMode(IntEnum):
        """Choose the primary action."""

        AcceptOpen, AcceptSave = range(2)

    class ViewMode(IntEnum):
        """Choose between directory listing layouts."""

        Detail, List = range(2)

    class DialogLabel(IntEnum):
        """Identify the standard labels in the chooser."""

        LookIn, FileName, FileType, Accept, Reject = range(5)

    locals().update(DialogLabel.__members__)

    class Option(IntFlag):
        """Control directory filtering and overwrite confirmation."""

        ShowDirsOnly = 1
        DontResolveSymlinks = 2
        DontConfirmOverwrite = 4
        DontUseNativeDialog = 16
        ReadOnly = 32
        HideNameFilterDetails = 64
        DontUseCustomDirectoryIcons = 128
        DontUseSheet = 8

    Options = Option
    locals().update(FileMode.__members__)
    locals().update(AcceptMode.__members__)
    locals().update(ViewMode.__members__)
    locals().update(Option.__members__)

    fileSelected = Signal(str)
    filesSelected = Signal(list)
    currentChanged = Signal(str)
    directoryEntered = Signal(str)
    filterSelected = Signal(str)
    currentUrlChanged = Signal(_QUrl)
    directoryUrlEntered = Signal(_QUrl)
    urlSelected = Signal(_QUrl)
    urlsSelected = Signal(list)

    def __init__(self, parent=None, caption="", directory="", filter=""):
        super().__init__(parent)
        type(self).setWindowTitle(self, caption or "Open")
        self._file_mode = self.AnyFile
        self._accept_mode = self.AcceptOpen
        self._options = self.Option(0)
        self._view_mode = self.List
        self._suffix = ""
        self._name_filters = []
        self._mime_filters = {}
        self._proxy = None
        self._supported_schemes = []
        self._sidebar_urls = []
        self._label_overrides = {}
        self._accepted_paths = []
        self._history = []
        self._history_index = -1
        self._current = ""
        self._changing_directory = False

        self._model = QFileSystemModel(self)
        type(self._model).setNameFilterDisables(self._model, False)
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        type(layout).addLayout(layout, toolbar)
        self._back = self._tool(toolbar, "Back", _class_method(self, "back"), Qt.LeftArrow)
        self._forward = self._tool(toolbar, "Forward", _class_method(self, "forward"), Qt.RightArrow)
        self._up = self._tool(toolbar, "Up", self._go_up, Qt.UpArrow)
        self._location = QLineEdit(self)
        type(self._location).setObjectName(self._location, "lookInEdit")
        type(self._location).setPlaceholderText(self._location, "Directory path")
        type(toolbar).addWidget(toolbar, self._location, 1)
        type(self._location).installEventFilter(self._location, self)
        self._completion_source = QStringListModel([], self)
        self._completer = QCompleter(self._completion_source, self)
        type(self._completer).setCompletionMode(self._completer, QCompleter.InlineCompletion)
        _signal(self._completer, 'activated')[str].connect(self._location_entered)
        type(self._location).setCompleter(self._location, self._completer)
        _signal(self._location, "textEdited").connect(self._update_completion)
        self._new_folder = self._tool(toolbar, "New Folder", self._make_directory)
        self._list_button = self._tool(toolbar, "List", lambda: type(self).setViewMode(self, self.List))
        self._detail_button = self._tool(toolbar, "Details", lambda: type(self).setViewMode(self, self.Detail))
        for button in (self._list_button, self._detail_button):
            type(button).setCheckable(button, True)

        center = QHBoxLayout()
        type(layout).addLayout(layout, center, 1)
        self._places = QListWidget(self)
        type(self._places).setObjectName(self._places, "sidebar")
        type(self._places).setFixedWidth(self._places, 122)
        type(self._places).setHorizontalScrollBarPolicy(self._places, Qt.ScrollBarAlwaysOff)
        type(center).addWidget(center, self._places)
        self._add_places()
        self._stack = QStackedWidget(self)
        type(center).addWidget(center, self._stack, 1)
        self._list = QListView(self)
        type(self._list).setObjectName(self._list, "listView")
        self._details = QTreeView(self)
        type(self._details).setObjectName(self._details, "treeView")
        type(self._details).setRootIsDecorated(self._details, False)
        type(self._details).setItemsExpandable(self._details, False)
        for view in (self._list, self._details):
            type(self._stack).addWidget(self._stack, view)
            type(view).setEditTriggers(view, view.NoEditTriggers)
            type(view).setSelectionBehavior(view, view.SelectRows)
            _virtual(view, "setModel")(self._model)
            _signal(view, "activated").connect(self._activate_index)
            _signal(type(view).selectionModel(view), "currentChanged").connect(
                lambda index, previous, view=view: self._current_changed(view, index))
            type(view).installEventFilter(view, self)
        type(self._details).setSortingEnabled(self._details, True)
        type(self._details).sortByColumn(self._details, 0, Qt.AscendingOrder)
        for column, width in enumerate((156, 72, 92, 128)):
            type(self._details).setColumnWidth(self._details, column, width)
        _class_method(type(self._details).header(self._details), "setSectionResizeMode")(0, type(self._details).header(self._details).Stretch)

        fields = QGridLayout()
        type(layout).addLayout(layout, fields)
        name_label = QLabel("File &name", self)
        self._filename = QLineEdit(self)
        type(self._filename).setObjectName(self._filename, "fileNameEdit")
        type(self._filename).installEventFilter(self._filename, self)
        type(name_label).setBuddy(name_label, self._filename)
        type_label = QLabel("Files of &type", self)
        self._types = QComboBox(self)
        type(self._types).setObjectName(self._types, "fileTypeCombo")
        type(self._types).setMinimumWidth(self._types, 0)
        self._dialog_labels = {self.LookIn: self._location, self.FileName: name_label, self.FileType: type_label}
        _signal(self._types, 'currentIndexChanged')[int].connect(self._filter_changed)
        type(type_label).setBuddy(type_label, self._types)
        type(fields).addWidget(fields, name_label, 0, 0)
        type(fields).addWidget(fields, self._filename, 0, 1)
        type(fields).addWidget(fields, type_label, 1, 0)
        type(fields).addWidget(fields, self._types, 1, 1)
        type(fields).setColumnStretch(fields, 1, 1)

        self._buttons = QDialogButtonBox(QDialogButtonBox.Open | QDialogButtonBox.Cancel, self)
        type(self._buttons).setObjectName(self._buttons, "buttonBox")
        _signal(self._buttons, "accepted").connect(_virtual(self, "accept"))
        _signal(self._buttons, "rejected").connect(_virtual(self, "reject"))
        type(layout).addWidget(layout, self._buttons)
        type(self).setAcceptMode(self, self.AcceptOpen)
        type(self).setFileMode(self, self.AnyFile)
        type(self).setViewMode(self, self.List)
        type(self).setNameFilter(self, filter or "All Files (*)")
        start = os.path.abspath(os.path.expanduser(os.fspath(directory or os.getcwd())))
        if os.path.isdir(start):
            type(self).setDirectory(self, start)
        else:
            base, filename = os.path.split(start)
            type(self).setDirectory(self, base if os.path.isdir(base) else os.getcwd())
            type(self).selectFile(self, filename)
        type(self).resize(self, 640, 420)

    def _tool(self, layout, title, operation, arrow=None):
        button = QToolButton(self)
        type(button).setText(button, title)
        type(button).setToolTip(button, title)
        type(button).setObjectName(button, {"New Folder": "newFolderButton"}.get(title, title.lower() + "Button"))
        if arrow is not None:
            type(button).setArrowType(button, arrow)
        else:
            type(button).setToolButtonStyle(button, Qt.ToolButtonTextOnly)
        _signal(button, "clicked").connect(lambda checked: operation())
        type(layout).addWidget(layout, button)
        return button

    def _add_places(self):
        locations = (
            ("Home", QStandardPaths.HomeLocation, "home"),
            ("Desktop", QStandardPaths.DesktopLocation, "folder"),
            ("Documents", QStandardPaths.DocumentsLocation, "folder"),
            ("Downloads", QStandardPaths.DownloadLocation, "folder"),
        )
        places = [(label, QStandardPaths.writableLocation(location), glyph)
                  for label, location, glyph in locations]
        drives = QStorageInfo.mountedVolumes() if sys.platform == "win32" else []
        if drives:
            for drive in drives:
                path = QDir.cleanPath(drive.rootPath())
                places.append((path, path, "computer"))
        else:
            places.append(("Computer", os.path.abspath(os.sep), "computer"))
        for label, path, glyph in places:
            if os.path.isdir(path):
                item = QListWidgetItem(file_glyph_icon(glyph, type(self).palette(self)), label, self._places)
                _virtual(item, "setData")(Qt.UserRole, path)
                self._sidebar_urls.append(_QUrl.fromLocalFile(path))
        _signal(self._places, "itemClicked").connect(lambda item: self._enter(item.data(Qt.UserRole)))
        _signal(self._places, "itemActivated").connect(lambda item: self._enter(item.data(Qt.UserRole)))

    def _view(self):
        return type(self._stack).currentWidget(self._stack)

    def _set_roots(self):
        index = self._display_index(_virtual(self._model, "index")(type(self._model).rootPath(self._model)))
        for view in (self._list, self._details):
            _virtual(view, "setRootIndex")(index)


    def directoryUrl(self):
        """Return the currently displayed directory as a local file URL."""
        return _QUrl.fromLocalFile(self._model.rootPath())

    def setDirectoryUrl(self, directory):
        """Display the local directory identified by a URL."""
        path = _QUrl(directory).toLocalFile()
        if path:
            type(self).setDirectory(self, path)

    def selectedUrls(self):
        """Return the current selection as local file URLs."""
        return [_QUrl.fromLocalFile(path) for path in type(self).selectedFiles(self)]

    def selectUrl(self, url):
        """Select the local file identified by a URL."""
        path = _QUrl(url).toLocalFile()
        if path:
            type(self).selectFile(self, path)

    def supportedSchemes(self):
        """Return the requested URL scheme allowlist."""
        return self._supported_schemes.copy()

    def setSupportedSchemes(self, schemes):
        """Record allowed URL schemes, with local file access always available."""
        self._supported_schemes = [str(scheme) for scheme in schemes]

    def history(self):
        """Return the directory navigation history."""
        return self._history.copy()

    def setHistory(self, paths):
        """Replace the directory history and position navigation at its end."""
        self._history = [os.fspath(path) for path in paths]
        self._history_index = len(self._history) - 1
        self._back.setEnabled(self._history_index > 0)
        self._forward.setEnabled(False)

    def sidebarUrls(self):
        """Return the sidebar directory URLs."""
        return [_QUrl(url) for url in self._sidebar_urls]

    def setSidebarUrls(self, urls):
        """Replace the sidebar with shortcuts to local directories."""
        self._sidebar_urls = [_QUrl(url) for url in urls if _QUrl(url).isLocalFile()]
        self._places.clear()
        for url in self._sidebar_urls:
            path = url.toLocalFile()
            item = QListWidgetItem(file_glyph_icon("folder", type(self).palette(self)), os.path.basename(path) or path, self._places)
            item.setData(Qt.UserRole, path)

    def filter(self):
        """Return the current directory entry filter flags."""
        return self._model.filter()

    def setFilter(self, filters):
        """Choose which directory entries are shown."""
        self._changing_directory = True
        try:
            self._model.setFilter(filters)
            self._set_roots()
        finally:
            self._changing_directory = False

    def iconProvider(self):
        """Return the provider used by the filesystem model."""
        return self._model.iconProvider()

    def setIconProvider(self, provider):
        """Use a different filesystem icon provider."""
        self._model.setIconProvider(provider)

    def itemDelegate(self):
        """Return the delegate used by the currently displayed view."""
        return self._view().itemDelegate()

    def setItemDelegate(self, delegate):
        """Install an item delegate on both directory listing views."""
        for view in (self._list, self._details):
            view.setItemDelegate(delegate)

    def proxyModel(self):
        """Return the proxy used to present the filesystem model, if present."""
        return self._proxy

    def setProxyModel(self, proxyModel):
        """Install an optional proxy on both directory listing views."""
        if proxyModel is self._proxy:
            return
        self._changing_directory = True
        try:
            self._proxy = proxyModel
            if proxyModel is not None:
                proxyModel.setSourceModel(self._model)
            for view in (self._list, self._details):
                view.setModel(proxyModel if proxyModel is not None else self._model)
                view.selectionModel().currentChanged.connect(
                    lambda index, previous, view=view: self._current_changed(view, index))
            self._set_roots()
        finally:
            self._changing_directory = False

    def _source_index(self, index):
        return self._proxy.mapToSource(index) if self._proxy is not None else index

    def _display_index(self, index):
        return self._proxy.mapFromSource(index) if self._proxy is not None else index

    def labelText(self, label):
        """Return the text currently associated with a standard dialog label."""
        label = self.DialogLabel(label)
        if label in self._label_overrides:
            return self._label_overrides[label]
        if label == self.LookIn:
            return "Look in:"
        if label in self._dialog_labels:
            return self._dialog_labels[label].text()
        button = self._buttons.button(self._accept_button() if label == self.Accept else QDialogButtonBox.Cancel)
        return button.text() if button is not None else ""

    def setLabelText(self, label, text):
        """Rename a standard field or dialog button."""
        label = self.DialogLabel(label)
        self._label_overrides[label] = text = str(text)
        if label == self.LookIn:
            self._location.setPlaceholderText(text)
            self._location.setAccessibleName(text)
        elif label in self._dialog_labels:
            self._dialog_labels[label].setText(text)
        else:
            button = self._buttons.button(self._accept_button() if label == self.Accept else QDialogButtonBox.Cancel)
            if button is not None:
                button.setText(text)

    def _accept_button(self):
        return QDialogButtonBox.Save if self._accept_mode == self.AcceptSave else QDialogButtonBox.Open

    def mimeTypeFilters(self):
        """Return the canonical MIME names used to construct the file filters."""
        return list(self._mime_filters)

    def setMimeTypeFilters(self, filters):
        """Apply file glob filters described by known MIME types."""
        database = _QMimeDatabase()
        mime_filters = {}
        for name in filters:
            mime = database.mimeTypeForName(name)
            if mime.isValid() and mime.globPatterns():
                patterns = " ".join(mime.globPatterns())
                mime_filters[mime.name()] = f"{mime.comment()} ({patterns})"
        type(self).setNameFilters(self, mime_filters.values())
        self._mime_filters = mime_filters

    def selectedMimeTypeFilter(self):
        """Return the MIME name associated with the active filter."""
        selected = type(self).selectedNameFilter(self)
        return next((name for name, name_filter in self._mime_filters.items() if name_filter == selected), "")

    def selectMimeTypeFilter(self, filter):
        """Activate the named MIME filter if it is available."""
        name = _QMimeDatabase().mimeTypeForName(filter).name()
        type(self).selectNameFilter(self, self._mime_filters.get(name, ""))

    def saveState(self):
        """Serialize directory, history, sidebar, view mode and header sizes."""
        value = [
            self._model.rootPath(), type(self).history(self), [url.toString() for url in type(self).sidebarUrls(self)],
            int(type(self).viewMode(self)), bytes(self._details.header().saveState()).hex(),
        ]
        return _QByteArray(b"KestrelFileDialog1\0" + _json.dumps(value, ensure_ascii=True).encode())

    def restoreState(self, state):
        """Restore a Kestrel file-dialog state, returning false for invalid data."""
        prefix = b"KestrelFileDialog1\0"
        try:
            raw = bytes(state)
            if not raw.startswith(prefix):
                return False
            directory, history, urls, view_mode, header = _json.loads(raw[len(prefix):])
            mode = self.ViewMode(view_mode)
            if not isinstance(directory, str) or not isinstance(history, list) or not isinstance(urls, list):
                return False
            if not all(isinstance(value, str) for value in (*history, *urls)):
                return False
            sidebar = [_QUrl(url) for url in urls]
            if not self._details.header().restoreState(bytes.fromhex(header)):
                return False
        except (ValueError, TypeError):
            return False
        type(self).setDirectory(self, directory)
        type(self).setHistory(self, history)
        type(self).setSidebarUrls(self, sidebar)
        type(self).setViewMode(self, mode)
        return True

    def directory(self):
        """Return the current directory as a QDir."""
        return self._model.rootDirectory()

    def setDirectory(self, directory):
        """Display a directory, resolving relative paths from the working directory."""
        path = directory.absolutePath() if isinstance(directory, QDir) else os.path.expanduser(os.fspath(directory))
        self._navigate(path)

    def _resolve(self, path):
        path = _path.expanduser(os.fspath(path))
        return QDir.cleanPath(_path.abspath(_path.join(self._model.rootPath() or os.getcwd(), path)))

    def _enter(self, path):
        if self._navigate(path):
            _signal(self, "directoryUrlEntered").emit(type(self).directoryUrl(self))
            _signal(self, "directoryEntered").emit(self._model.rootPath())

    def _navigate(self, path, remember=True):
        path = QDir.cleanPath(os.path.abspath(path))
        if not os.path.isdir(path):
            return False
        if _same_path(path, type(self._model).rootPath(self._model), _path, sys.platform):
            self._location.setText(self._model.rootPath())
            self._location.setProperty("invalid", False)
            return False
        self._changing_directory = True
        try:
            type(self._model).setRootPath(self._model, path)
            self._set_roots()
            type(self._location).setText(self._location, path)
            type(self._location).setProperty(self._location, "invalid", False)
            type(self._filename).setProperty(self._filename, "invalid", False)
            if self._accept_mode != self.AcceptSave:
                type(self._filename).clear(self._filename)
            self._current = ""
        finally:
            self._changing_directory = False
        if remember:
            del self._history[self._history_index + 1:]
            self._history.append(path)
            self._history_index = len(self._history) - 1
        type(self._back).setEnabled(self._back, self._history_index > 0)
        type(self._forward).setEnabled(self._forward, self._history_index < len(self._history) - 1)
        type(self._up).setEnabled(self._up, os.path.dirname(path) != path)
        for row in range(type(self._places).count(self._places)):
            item = type(self._places).item(self._places, row)
            if _same_path(_virtual(item, "data")(Qt.UserRole), path, _path, sys.platform):
                self._places.setCurrentItem(item)
                break
        else:
            type(self._places).clearSelection(self._places)
        return True

    def back(self):
        """Navigate to the preceding directory in the history."""
        self._history_move(-1)

    def forward(self):
        """Navigate to the next directory in the history."""
        self._history_move(1)

    def _history_move(self, amount):
        index = self._history_index + amount
        if 0 <= index < len(self._history) and os.path.isdir(self._history[index]):
            self._history_index = index
            if self._navigate(self._history[index], remember=False):
                _signal(self, "directoryUrlEntered").emit(type(self).directoryUrl(self))
            _signal(self, "directoryEntered").emit(self._model.rootPath())

    def _go_up(self):
        self._enter(os.path.dirname(self._model.rootPath()))

    def _make_directory(self):
        name, ok = QInputDialog.getText(self, "New Folder", "Folder &name")
        if not ok or not name.strip():
            return
        name = name.strip()
        if name in (".", "..") or os.path.basename(name) != name or not type(self).directory(self).mkdir(name):
            QMessageBox.warning(self, "Could Not Create Folder", f"Could not create “{name}”.")
            return
        self._model._refilter()
        self._set_roots()

    def _update_completion(self, text):
        path = self._resolve(text)
        parent = path if text.endswith(("/", _path.sep)) else _path.dirname(path)
        raw_prefix = text[:max(text.rfind("/"), text.rfind(_path.sep)) + 1]
        dirs = QDir(parent).entryList([], QDir.Dirs | QDir.NoDotAndDotDot)
        self._completion_source.setStringList([raw_prefix + name for name in dirs])

    def _location_entered(self):
        path = self._resolve(self._location.text())
        if os.path.isdir(path):
            self._enter(path)
        elif self._file_mode not in (self.Directory, self.DirectoryOnly):
            type(self).selectFile(self, path)
            _virtual(self, "accept")()
        else:
            self._location.setProperty("invalid", True)

    def eventFilter(self, watched, event):
        """Consume chooser shortcuts before they reach the default button."""
        if event.type() == QEvent.KeyPress:
            if watched in (self._list, self._details) and event.key() == Qt.Key_Backspace and not event.modifiers():
                self._go_up()
                return True
            if watched in (self._location, self._filename) and event.key() in (Qt.Key_Return, Qt.Key_Enter):
                handler = self._location_entered if watched is self._location else _virtual(self, 'accept')
                handler()
                return True
        return super().eventFilter(watched, event)

    def _current_changed(self, view, index):
        if self._changing_directory or view is not self._view():
            return
        index = self._source_index(index)
        path = self._model.filePath(index)
        if path and (not self._model.isDir(index) or self._file_mode in (self.Directory, self.DirectoryOnly)):
            if self._file_mode != self.ExistingFiles:
                self._filename.setText(self._model.fileName(index))
        if path != self._current:
            self._current = path
            _signal(self, "currentUrlChanged").emit(_QUrl.fromLocalFile(path) if path else _QUrl())
            _signal(self, "currentChanged").emit(path)

    def _activate_index(self, index):
        index = self._source_index(index)
        path = self._model.filePath(index)
        if self._model.isDir(index):
            self._enter(path)
        elif path:
            if self._file_mode != self.ExistingFiles:
                type(self).selectFile(self, path)
            _virtual(self, "accept")()

    def setViewMode(self, mode):
        """Show the list or detail view and retain the highlighted entry."""
        mode = self.ViewMode(mode)
        current_view = self._view()
        index = type(current_view).currentIndex(current_view) if current_view else None
        selected = _class_method(type(current_view).selectionModel(current_view), "selectedRows")() if current_view else []
        self._view_mode = mode
        view = self._details if mode == self.Detail else self._list
        type(self._stack).setCurrentWidget(self._stack, view)
        type(self._list_button).setChecked(self._list_button, mode == self.List)
        type(self._detail_button).setChecked(self._detail_button, mode == self.Detail)
        if current_view is not view and index is not None and index.isValid():
            selection = view.selectionModel()
            selection.clear()
            self._changing_directory = True
            try:
                selection.setCurrentIndex(index.siblingAtColumn(0), selection.NoUpdate)
                for item in selected:
                    selection.select(item, selection.Select | selection.Rows)
            finally:
                self._changing_directory = False

    def viewMode(self):
        """Return the displayed listing mode."""
        return self._view_mode

    def setAcceptMode(self, mode):
        """Set whether the primary action is Open or Save."""
        self._accept_mode = self.AcceptMode(mode)
        standard = QDialogButtonBox.Save if self._accept_mode == self.AcceptSave else QDialogButtonBox.Open
        type(self._buttons).setStandardButtons(self._buttons, standard | QDialogButtonBox.Cancel)
        button = type(self._buttons).button(self._buttons, standard)
        type(button).setDefault(button, True)
        _class_method(type(self._buttons).button(self._buttons, QDialogButtonBox.Cancel), "setAutoDefault")(False)
        for label in (self.Accept, self.Reject):
            if label in self._label_overrides:
                type(self).setLabelText(self, label, self._label_overrides[label])

    def acceptMode(self):
        """Return the dialog's primary action mode."""
        return self._accept_mode

    def setFileMode(self, mode):
        """Set the kind of selection accepted by the dialog."""
        self._file_mode = self.FileMode(mode)
        for view in (self._list, self._details):
            type(view).setSelectionMode(view, view.ExtendedSelection if mode == self.ExistingFiles else view.SingleSelection)
        self._update_listing_filter()

    def fileMode(self):
        """Return the kind of selection accepted by the dialog."""
        return self._file_mode

    def setOptions(self, options):
        """Set options controlling filtering and confirmation."""
        options = self.Option(options)
        changed = self._options ^ options
        self._options = options
        if changed & self.HideNameFilterDetails:
            self._fill_filters(type(self).selectedNameFilter(self))
        if changed & self.ReadOnly:
            self._new_folder.setEnabled(not type(self).testOption(self, self.ReadOnly))
        if changed & self.ShowDirsOnly:
            self._update_listing_filter()

    def options(self):
        """Return the enabled options."""
        return self._options

    def setOption(self, option, on=True):
        """Enable or disable a single option."""
        type(self).setOptions(self, self._options | option if on else self._options & ~option)

    def testOption(self, option):
        """Return whether an option is set."""
        return bool(self._options & option)

    def setDefaultSuffix(self, suffix):
        """Set the extension added to save names without a suffix."""
        self._suffix = str(suffix).removeprefix(".")

    def defaultSuffix(self):
        """Return the extension used for save names without a suffix."""
        return self._suffix

    def setNameFilter(self, filter):
        """Set the available filters from a double-semicolon-delimited string."""
        type(self).setNameFilters(self, str(filter).split(";;"))

    def setNameFilters(self, filters):
        """Set the available display labels and wildcard patterns."""
        self._mime_filters.clear()
        self._name_filters = list(filters) or ["All Files (*)"]
        self._fill_filters(self._name_filters[0])
        self._update_listing_filter()

    def nameFilters(self):
        """Return the dialog's file type filters."""
        return self._name_filters.copy()

    def _fill_filters(self, current):
        old = type(self._types).blockSignals(self._types, True)
        type(self._types).clear(self._types)
        for filter in self._name_filters:
            label, _ = _name_filter(filter)
            type(self._types).addItem(self._types, label if type(self).testOption(self, self.HideNameFilterDetails) else filter, filter)
        type(self._types).setCurrentIndex(self._types, self._name_filters.index(current) if current in self._name_filters else 0)
        type(self._types).blockSignals(self._types, old)

    def selectNameFilter(self, filter):
        """Select the specified file type filter if available."""
        if filter in self._name_filters:
            old = self._types.blockSignals(True)
            self._types.setCurrentIndex(self._name_filters.index(filter))
            self._types.blockSignals(old)
            self._update_listing_filter()

    def selectedNameFilter(self):
        """Return the full selected file type filter."""
        return type(self._types).currentData(self._types) or ""

    def _filter_changed(self, index):
        self._update_listing_filter()
        if index >= 0:
            _signal(self, "filterSelected").emit(type(self).selectedNameFilter(self))

    def _update_listing_filter(self):
        flags = QDir.Dirs | QDir.AllDirs | QDir.NoDotAndDotDot
        if self._file_mode != self.DirectoryOnly and not type(self).testOption(self, self.ShowDirsOnly):
            flags |= QDir.Files
        _, patterns = _name_filter(type(self).selectedNameFilter(self))
        self._changing_directory = True
        try:
            type(self._model).setFilter(self._model, flags)
            type(self._model).setNameFilters(self._model, patterns)
            self._set_roots()
        finally:
            self._changing_directory = False

    def selectFile(self, filename):
        """Enter a file name, changing the displayed directory for an absolute path."""
        filename = os.fspath(filename)
        self._accepted_paths = []
        if os.path.isabs(filename):
            directory, name = os.path.split(filename)
            if os.path.isdir(directory):
                type(self).setDirectory(self, directory)
                filename = name
        self._filename.setText(filename)
        self._filename.setProperty("invalid", False)
        if filename:
            index = self._display_index(_virtual(self._model, "index")(self._resolve(filename)))
            if index.isValid() and index.parent() == self._view().rootIndex():
                self._view().setCurrentIndex(index)

    def selectedFiles(self):
        """Return absolute paths chosen by the current selection or the file name field."""
        if self._accepted_paths:
            return self._accepted_paths.copy()
        text = self._filename.text()
        if text:
            names = re.findall(r'"([^"]*)"', text) if self._file_mode == self.ExistingFiles and text.startswith('"') else [text]
            return [self._with_suffix(self._resolve(name)) for name in names if name]
        indexes = self._view().selectionModel().selectedRows()
        paths = [self._model.filePath(self._source_index(index)) for index in indexes]
        if self._file_mode in (self.Directory, self.DirectoryOnly):
            return [path for path in paths if os.path.isdir(path)] or [self._model.rootPath()]
        return paths

    def _with_suffix(self, path):
        if (self._accept_mode == self.AcceptSave and self._suffix and not os.path.isdir(path)
                and not QFileInfo(path).suffix() and not path.endswith(".")):
            return f"{path}.{self._suffix}"
        return path

    def showEvent(self, event):
        """Focus the file name when the chooser opens."""
        super().showEvent(event)
        self._accepted_paths = []
        type(self._filename).setFocus(self._filename)
        type(self._filename).selectAll(self._filename)

    def accept(self):
        """Validate the selection, confirm overwrites, and emit the accepted paths."""
        paths = type(self).selectedFiles(self)
        directories = self._file_mode in (self.Directory, self.DirectoryOnly)
        if len(paths) == 1 and not directories and os.path.isdir(paths[0]):
            self._enter(paths[0])
            return
        if directories:
            valid = len(paths) == 1 and os.path.isdir(paths[0])
        elif self._file_mode == self.AnyFile:
            valid = len(paths) == 1 and os.path.isdir(os.path.dirname(paths[0]))
        else:
            valid = bool(paths) and all(os.path.isfile(path) for path in paths)
        if not valid:
            self._filename.setProperty("invalid", True)
            return
        if self._accept_mode == self.AcceptSave and os.path.exists(paths[0]) and not type(self).testOption(self, self.DontConfirmOverwrite):
            answer = QMessageBox.question(self, "Confirm Save",
                                          f"Replace “{os.path.basename(paths[0])}”?",
                                          QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
        self._accepted_paths = paths
        urls = type(self).selectedUrls(self)
        _signal(self, "urlsSelected").emit(urls)
        _signal(self, "filesSelected").emit(paths.copy())
        if len(paths) == 1:
            _signal(self, "urlSelected").emit(urls[0])
            _signal(self, "fileSelected").emit(paths[0])
        super().accept()


    @classmethod
    def _choose_urls(cls, parent, caption, directory, filter, initialFilter, options, file_mode, save, schemes):
        path = _QUrl(directory).toLocalFile()
        dialog = cls(parent, caption or ("Save As" if save else "Open"), path, filter)
        dialog.setFileMode(file_mode)
        dialog.setAcceptMode(dialog.AcceptSave if save else dialog.AcceptOpen)
        dialog.setOptions(options)
        dialog.selectNameFilter(initialFilter)
        dialog.setSupportedSchemes(schemes or ())
        try:
            if dialog.exec_() == dialog.Accepted:
                return dialog.selectedUrls(), dialog.selectedNameFilter()
            return [], ""
        finally:
            dialog.deleteLater()

    @classmethod
    def getOpenFileUrl(cls, parent=None, caption="", directory=_QUrl(), filter="", initialFilter="",
                       options=Option(0), supportedSchemes=()):
        """Choose a single existing file and return its URL and filter."""
        urls, selected = cls._choose_urls(parent, caption, directory, filter, initialFilter, options,
                                          cls.ExistingFile, False, supportedSchemes)
        return urls[0] if urls else _QUrl(), selected

    @classmethod
    def getOpenFileUrls(cls, parent=None, caption="", directory=_QUrl(), filter="", initialFilter="",
                        options=Option(0), supportedSchemes=()):
        """Choose existing files and return their URLs and selected filter."""
        return cls._choose_urls(parent, caption, directory, filter, initialFilter, options,
                                cls.ExistingFiles, False, supportedSchemes)

    @classmethod
    def getSaveFileUrl(cls, parent=None, caption="", directory=_QUrl(), filter="", initialFilter="",
                       options=Option(0), supportedSchemes=()):
        """Choose a save destination and return its URL and filter."""
        urls, selected = cls._choose_urls(parent, caption, directory, filter, initialFilter, options,
                                          cls.AnyFile, True, supportedSchemes)
        return urls[0] if urls else _QUrl(), selected

    @classmethod
    def getExistingDirectoryUrl(cls, parent=None, caption="", directory=_QUrl(), options=ShowDirsOnly,
                                supportedSchemes=()):
        """Choose an existing directory and return its local URL."""
        urls, _ = cls._choose_urls(parent, caption or "Choose Directory", directory, "", "", options,
                                   cls.Directory, False, supportedSchemes)
        return urls[0] if urls else _QUrl()

    @classmethod
    def saveFileContent(cls, fileContent, fileNameHint=""):
        """Open a save chooser and atomically write the supplied bytes if accepted."""
        filename, _ = cls.getSaveFileName(caption="Save As", directory=fileNameHint)
        if filename:
            content = bytes(fileContent)
            file = _QSaveFile(filename)
            if not file.open(_QIODevice.WriteOnly) or file.write(content) != len(content) or not file.commit():
                QMessageBox.warning(None, "Save As", file.errorString())

    @staticmethod
    def _choose(parent, caption, directory, filter, initialFilter, options, file_mode, save=False):
        dialog = QFileDialog(parent, caption or ("Save As" if save else "Open"), directory, filter)
        dialog.setFileMode(file_mode)
        dialog.setAcceptMode(dialog.AcceptSave if save else dialog.AcceptOpen)
        dialog.setOptions(options)
        dialog.selectNameFilter(initialFilter)
        try:
            if dialog.exec_() == dialog.Accepted:
                return dialog.selectedFiles(), dialog.selectedNameFilter()
            return [], ""
        finally:
            dialog.deleteLater()

    @classmethod
    def getOpenFileName(cls, parent=None, caption="", directory="", filter="", initialFilter="", options=Option(0)):
        """Return the chosen existing path and filter, or two empty strings."""
        paths, selected = cls._choose(parent, caption, directory, filter, initialFilter, options, cls.ExistingFile)
        return (paths[0] if paths else ""), selected

    @classmethod
    def getOpenFileNames(cls, parent=None, caption="", directory="", filter="", initialFilter="", options=Option(0)):
        """Return the chosen existing paths and the selected filter."""
        return cls._choose(parent, caption, directory, filter, initialFilter, options, cls.ExistingFiles)

    @classmethod
    def getSaveFileName(cls, parent=None, caption="", directory="", filter="", initialFilter="", options=Option(0)):
        """Return the chosen save path and filter, or two empty strings."""
        paths, selected = cls._choose(parent, caption, directory, filter, initialFilter, options, cls.AnyFile, save=True)
        return (paths[0] if paths else ""), selected

    @classmethod
    def getExistingDirectory(cls, parent=None, caption="", directory="", options=ShowDirsOnly):
        """Return the chosen directory path, or an empty string on cancellation."""
        paths, _ = cls._choose(parent, caption or "Choose Directory", directory, "", "", options, cls.Directory)
        return paths[0] if paths else ""
