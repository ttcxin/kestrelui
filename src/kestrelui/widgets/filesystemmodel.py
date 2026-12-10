"""Synchronous, lazily populated local filesystem model."""

from dataclasses import dataclass, field
import os
from enum import IntEnum as _IntEnum
from os import path as _path
import sys

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QAbstractItemModel, QDir, QFileInfo, QFileSystemWatcher, QModelIndex, Qt, Signal
from kestrelui.core.paths import _entries, _matches, _same_path

from .fileiconprovider import QFileIconProvider


@dataclass(eq=False)
class _Entry:
    info: QFileInfo
    parent: object = None
    children: list | None = None
    row: int = 0
    enabled: bool = True
    directory: bool = field(init=False)

    def __post_init__(self):
        self.directory = self.info.isDir()


class QFileSystemModel(QAbstractItemModel):
    """Browse the current root directory with on-demand child listings.

    Directory reads are synchronous and loaded listings refresh on polling notifications.
    """

    directoryLoaded = Signal(str)
    rootPathChanged = Signal(str)
    class Roles(_IntEnum):
        """The icon and file metadata roles accepted by data()."""

        FileIconRole = Qt.DecorationRole
        FilePathRole = Qt.UserRole + 1
        FileNameRole = Qt.UserRole + 2
        FilePermissions = Qt.UserRole + 3

    locals().update(Roles.__members__)

    _headers = ("Name", "Size", "Type", "Date Modified")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path = ""
        self._root = None
        self._entries_by_path = {}
        self._filters = QDir.AllEntries | QDir.AllDirs | QDir.NoDotAndDotDot
        self._patterns = []
        self._disable_nonmatches = True
        self._sort_column = 0
        self._sort_order = Qt.AscendingOrder
        self._icon_provider = QFileIconProvider()
        self._watcher = QFileSystemWatcher(self)
        _signal(self._watcher, "directoryChanged").connect(self._refresh_directory)

    def _entry(self, index):
        return index.internalPointer() if index.model() is self else None

    def _index(self, entry, column=0):
        return type(self).createIndex(self, entry.row, column, entry) if entry is not None else QModelIndex()

    def setRootPath(self, newPath):
        """Set a directory root, load its direct children, and return its index."""
        path = QDir.cleanPath(os.path.abspath(os.path.expanduser(os.fspath(newPath) or ".")))
        if not os.path.isdir(path):
            return QModelIndex()
        if not _same_path(path, self._path, _path, sys.platform):
            self._path = path
            self._reset_tree()
            _signal(self, "rootPathChanged").emit(path)
            _virtual(self, "fetchMore")(self._index(self._root))
        return self._index(self._root)

    def _reset_tree(self):
        type(self._watcher).removePaths(self._watcher, type(self._watcher).directories(self._watcher))
        type(self).beginResetModel(self)
        if self._root is not None and self._root.info.filePath() == self._path:
            self._root.children = None
        else:
            self._root = _Entry(QFileInfo(self._path)) if self._path else None
        self._entries_by_path = {_path.normcase(self._path): self._root} if self._root is not None else {}
        type(self).endResetModel(self)

    def _refilter(self):
        self._reset_tree()
        if self._root:
            _virtual(self, "fetchMore")(self._index(self._root))

    def rootPath(self):
        """Return the current root directory path."""
        return self._path

    def rootDirectory(self):
        """Return the current root as a directory object."""
        return QDir(self._path)

    def index(self, row, column=0, parent=QModelIndex()):
        """Return a loaded child cell, or resolve a path beneath the current root."""
        if isinstance(row, (str, os.PathLike)):
            return self._path_index(row, column)
        if not type(self).hasIndex(self, row, column, parent):
            return QModelIndex()
        if not parent.isValid():
            return self._index(self._root, column)
        return self._index(self._entry(parent).children[row], column)

    def _path_index(self, path, column):
        if not self._root or not 0 <= column < len(self._headers):
            return QModelIndex()
        path = QDir.cleanPath(_path.abspath(_path.expanduser(os.fspath(path))))
        known = self._entries_by_path.get(_path.normcase(path))
        if known is not None:
            return self._index(known, column)
        if _same_path(path, self._path, _path, sys.platform):
            return self._index(self._root, column)
        try:
            relative = _path.relpath(path, self._path)
        except ValueError:
            return QModelIndex()
        # relpath is lexical on macOS, including on case-insensitive volumes.
        if sys.platform == "darwin" and relative.startswith("../"):
            depth = len(self._path.rstrip("/").split("/"))
            parts = path.split("/")
            if _same_path("/".join(parts[:depth]), self._path, _path, sys.platform):
                relative = "/".join(parts[depth:])
        parts = relative.split(_path.sep)
        if any(part in ("", ".", "..") for part in parts):
            return QModelIndex()
        current = self._root
        for part in parts:
            _virtual(self, "fetchMore")(self._index(current))
            siblings = current.children or ()
            child = QDir.cleanPath(_path.join(current.info.absoluteFilePath(), part))
            current = self._entries_by_path.get(_path.normcase(child))
            if current is None and sys.platform == "darwin":
                # Resolve the component's spelling only if the underlying
                # volume agrees. On case-sensitive volumes this stays missing.
                current = next((entry for entry in siblings
                                if _same_path(entry.info.absoluteFilePath(), child, _path, sys.platform)), None)
            if current is None:
                return QModelIndex()
        return self._index(current, column)

    def parent(self, index=None):
        """Return the parent directory index for a model cell."""
        if index is None:
            return super().parent()
        entry = self._entry(index)
        return self._index(entry.parent) if entry is not None else QModelIndex()

    def rowCount(self, parent=QModelIndex()):
        """Return the number of loaded child entries."""
        if not parent.isValid():
            return int(self._root is not None)
        entry = self._entry(parent)
        return len(entry.children or ()) if entry is not None and parent.column() == 0 else 0

    def columnCount(self, parent=QModelIndex()):
        """Return the four standard file detail columns."""
        return len(self._headers)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """Return column labels for a details view."""
        if orientation == Qt.Horizontal and role == Qt.DisplayRole and 0 <= section < len(self._headers):
            return self._headers[section]
        return None

    def canFetchMore(self, parent):
        """Return whether this directory's children have yet to be listed."""
        entry = self._entry(parent)
        return (entry is not None and parent.column() == 0 and entry.children is None
                and entry.info.fileName() not in (".", "..")
                and entry.info.isDir() and entry.enabled)

    def hasChildren(self, parent=QModelIndex()):
        """Report loaded rows or a directory whose listing can be fetched."""
        return bool(_virtual(self, "rowCount")(parent) or _virtual(self, "canFetchMore")(parent))

    def fetchMore(self, parent):
        """List a directory once and emit directoryLoaded when it is ready."""
        if not _virtual(self, "canFetchMore")(parent):
            return
        entry = self._entry(parent)
        path = entry.info.absoluteFilePath()
        type(self._watcher).addPath(self._watcher, path)
        children = self._list_children(entry)
        if children:
            type(self).beginInsertRows(self, parent, 0, len(children) - 1)
        entry.children = children
        self._register_entries(children)
        if children:
            type(self).endInsertRows(self)
        _signal(self, "directoryLoaded").emit(path)

    def _list_children(self, entry):
        children = []
        for name, info in _entries(entry.info.absoluteFilePath(), self._filters):
            matches = ((self._filters & QDir.AllDirs and info.isDir()) or
                       _matches(name, self._patterns, self._filters & QDir.CaseSensitive))
            if matches or self._disable_nonmatches:
                children.append(_Entry(info, entry, enabled=bool(matches)))
        self._order(children)
        return children

    def _register_entries(self, children):
        self._entries_by_path.update((_path.normcase(child.info.absoluteFilePath()), child) for child in children
                                     if child.info.fileName() not in (".", ".."))

    def _forget_entry(self, child):
        if child.info.fileName() not in (".", ".."):
            path = child.info.absoluteFilePath()
            self._entries_by_path.pop(_path.normcase(path), None)
            self._watcher.removePath(path)
            for descendant in child.children or ():
                self._forget_entry(descendant)

    def _refresh_directory(self, path):
        entry = self._entries_by_path.get(_path.normcase(path))
        if entry is None or entry.children is None:
            return
        parent = self._index(entry)
        new = {child.info.fileName(): child for child in self._list_children(entry)}
        children = entry.children
        for row in range(len(children) - 1, -1, -1):
            child = children[row]
            replacement = new.get(child.info.fileName())
            if (replacement is None or child.enabled != replacement.enabled
                    or child.directory != replacement.directory):
                type(self).beginRemoveRows(self, parent, row, row)
                self._forget_entry(children.pop(row))
                for index in range(row, len(children)):
                    children[index].row = index
                type(self).endRemoveRows(self)
            else:
                new.pop(child.info.fileName())
        for child in new.values():
            row = len(children)
            type(self).beginInsertRows(self, parent, row, row)
            child.row = row
            children.append(child)
            self._register_entries((child,))
            type(self).endInsertRows(self)
        _signal(self, "layoutAboutToBeChanged").emit([], self.VerticalSortHint)
        indexes = type(self).persistentIndexList(self)
        self._order(children)
        type(self).changePersistentIndexList(self, indexes, [self._index(self._entry(i), i.column()) for i in indexes])
        _signal(self, "layoutChanged").emit([], self.VerticalSortHint)
        if children:
            _signal(self, "dataChanged").emit(_virtual(self, "index")(0, 0, parent),
                                  _virtual(self, "index")(len(children) - 1, _virtual(self, "columnCount")() - 1, parent), [])

    def _order(self, entries):
        def key(entry):
            info = entry.info
            name = info.fileName().casefold()
            fields = (None, info.size, info.suffix, info._mtime)
            field = fields[self._sort_column]
            return (field(), name) if field else (name,)

        entries.sort(key=key, reverse=self._sort_order == Qt.DescendingOrder)
        entries.sort(key=lambda entry: not entry.info.isDir())
        for row, entry in enumerate(entries):
            entry.row = row

    def sort(self, column, order=Qt.AscendingOrder):
        """Sort loaded siblings by a detail column while keeping directories first."""
        if not 0 <= column < _virtual(self, "columnCount")() or (column, order) == (self._sort_column, self._sort_order):
            return
        self._sort_column, self._sort_order = column, order
        _signal(self, "layoutAboutToBeChanged").emit([], self.VerticalSortHint)
        indexes = type(self).persistentIndexList(self)
        for entry in self._entries_by_path.values():
            if entry.children:
                self._order(entry.children)
        type(self).changePersistentIndexList(self, indexes, [self._index(self._entry(i), i.column()) for i in indexes])
        _signal(self, "layoutChanged").emit([], self.VerticalSortHint)

    def supportedDropActions(self):
        """Return no drop actions for this read-only filesystem model."""
        return Qt.IgnoreAction

    def flags(self, index):
        """Return selectable flags for an entry, with nonmatching entries disabled."""
        entry = self._entry(index)
        if entry is None:
            return Qt.NoItemFlags
        return Qt.ItemIsSelectable | Qt.ItemIsEnabled if entry.enabled else Qt.ItemIsSelectable

    def fileInfo(self, index):
        """Return a filesystem information value for an index."""
        entry = self._entry(index)
        return QFileInfo(entry.info) if entry is not None else QFileInfo()

    def filePath(self, index):
        """Return the absolute entry path."""
        return type(self).fileInfo(self, index).absoluteFilePath()

    def fileName(self, index):
        """Return the entry's name, or the volume path at its root."""
        info = type(self).fileInfo(self, index)
        return info.fileName() or info.filePath()

    def isDir(self, index):
        """Test whether an entry is a directory."""
        return type(self).fileInfo(self, index).isDir()

    def size(self, index):
        """Return file size in bytes, or zero for a directory."""
        info = type(self).fileInfo(self, index)
        return 0 if info.isDir() else info.size()

    def type(self, index):
        """Describe an entry using the icon provider."""
        return self._icon_provider.type(type(self).fileInfo(self, index))

    def lastModified(self, index):
        """Return a local QDateTime for an entry's modification time."""
        return type(self).fileInfo(self, index).lastModified()

    def iconProvider(self):
        """Return the provider used for entry icons and descriptions."""
        return self._icon_provider

    def setIconProvider(self, provider):
        """Install a provider and refresh visible entry data."""
        if provider is not self._icon_provider:
            self._icon_provider = provider if provider is not None else QFileIconProvider()
            for parent in (QModelIndex(), *(self._index(e) for e in self._entries_by_path.values())):
                count = _virtual(self, "rowCount")(parent)
                if count:
                    _signal(self, "dataChanged").emit(_virtual(self, "index")(0, 0, parent), _virtual(self, "index")(count - 1, 3, parent),
                                          [Qt.DecorationRole, Qt.DisplayRole])

    def fileIcon(self, index):
        """Return the icon provided for an entry."""
        if not index.isValid() or index.model() is not self:
            return None
        return self._icon_provider.icon(type(self).fileInfo(self, index))

    def data(self, index, role=Qt.DisplayRole):
        """Return display data or file metadata for a cell."""
        if self._entry(index) is None:
            return None
        if role == self.FilePathRole:
            return type(self).filePath(self, index)
        if role == self.FileNameRole:
            return type(self).fileName(self, index)
        if role == Qt.DecorationRole:
            return type(self).fileIcon(self, index) if index.column() == 0 else None
        if role == Qt.TextAlignmentRole and index.column() == 1:
            return Qt.AlignRight | Qt.AlignVCenter
        if role not in (Qt.DisplayRole, Qt.EditRole):
            return None
        column = index.column()
        if column == 0:
            return type(self).fileName(self, index)
        if column == 1:
            return "" if type(self).isDir(self, index) else f"{type(self).size(self, index):,} B"
        if column == 2:
            return type(self).type(self, index)
        modified = type(self).lastModified(self, index)
        return modified.toString("yyyy-MM-dd HH:mm")

    def setNameFilters(self, filters):
        """Apply glob patterns to entry names."""
        filters = list(filters)
        if filters != self._patterns:
            self._patterns = filters
            self._refilter()

    def nameFilters(self):
        """Return a copy of the current glob patterns."""
        return self._patterns.copy()

    def setNameFilterDisables(self, enable):
        """Choose whether mismatches are disabled or hidden."""
        if bool(enable) != self._disable_nonmatches:
            self._disable_nonmatches = bool(enable)
            self._refilter()

    def nameFilterDisables(self):
        """Return whether mismatches remain visible in a disabled state."""
        return self._disable_nonmatches

    def setFilter(self, filters):
        """Set which entry types and attributes are listed."""
        filters = QDir.Filter(filters)
        if filters != self._filters:
            self._filters = filters
            self._refilter()

    def filter(self):
        """Return the listing flags."""
        return self._filters
