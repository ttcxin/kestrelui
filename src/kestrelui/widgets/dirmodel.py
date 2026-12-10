"""Legacy synchronous directory model with local filesystem operations."""

import os

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QDir, QModelIndex, QObject, Qt

from .filesystemmodel import QFileSystemModel


class QDirModel(QFileSystemModel):
    """Browse local files synchronously using the legacy QDirModel interface."""

    def __init__(self, *args, parent=None):
        if args and (args[0] is None or isinstance(args[0], QObject)):
            if len(args) != 1:
                raise TypeError("expected a parent or name filters, filters, and sorting")
            parent, args = args[0], ()
        if len(args) == 4:
            parent, args = args[3], args[:3]
        super().__init__(parent)
        self._listing = set()
        self._disable_nonmatches = False
        self._sorting = QDir.Name | QDir.IgnoreCase | QDir.DirsFirst
        self._read_only = True
        if args:
            if len(args) != 3:
                raise TypeError("expected name filters, filters, and sorting")
            self._patterns, self._filters, self._sorting = list(args[0]), QDir.Filter(args[1]), QDir.SortFlag(args[2])
        drive = os.path.splitdrive(os.getcwd())[0]
        type(self).setRootPath(self, drive + os.sep)

    def rowCount(self, parent=QModelIndex()):
        """Return the number of children, listing directories on first access."""
        if parent.isValid() and _virtual(self, "canFetchMore")(parent):
            _virtual(self, "fetchMore")(parent)
        return super().rowCount(parent)

    def fetchMore(self, parent):
        """Populate a directory once, including during reentrant model callbacks."""
        entry = self._entry(parent)
        if entry is None or entry in self._listing:
            return
        self._listing.add(entry)
        try:
            super().fetchMore(parent)
        finally:
            self._listing.remove(entry)

    def _order(self, entries):
        flags = self._sorting
        name = str.casefold if flags & QDir.IgnoreCase else str
        mode = flags & 3
        def key(entry):
            info = entry.info
            label = name(info.fileName())
            if flags & QDir.Type:
                return name(info.suffix()), label
            if mode == QDir.Size:
                return -info.size(), label
            if mode == QDir.Time:
                return -info._mtime(), label
            return label

        if mode != QDir.Unsorted or flags & QDir.Type:
            entries.sort(key=key, reverse=bool(flags & QDir.Reversed))
        if flags & (QDir.DirsFirst | QDir.DirsLast):
            entries.sort(key=lambda entry: entry.directory == bool(flags & QDir.DirsLast))
        for row, entry in enumerate(entries):
            entry.row = row

    def sorting(self):
        """Return the current QDir sorting flags."""
        return self._sorting

    def setSorting(self, sort):
        """Change the ordering of directory entries."""
        flags = QDir.SortFlag(sort)
        if flags != self._sorting:
            self._sorting = flags
            self._resort()

    def _resort(self):
        _signal(self, "layoutAboutToBeChanged").emit([], self.VerticalSortHint)
        indexes = type(self).persistentIndexList(self)
        for entry in self._entries_by_path.values():
            if entry.children:
                self._order(entry.children)
        type(self).changePersistentIndexList(self, indexes, [self._index(self._entry(index), index.column()) for index in indexes])
        _signal(self, "layoutChanged").emit([], self.VerticalSortHint)

    def sort(self, column, order=Qt.AscendingOrder):
        """Sort by a detail column, keeping the directory grouping flags."""
        if not 0 <= column < _virtual(self, "columnCount")():
            return
        flags = self._sorting & ~(QDir.Unsorted | QDir.Type | QDir.Reversed)
        mode = (QDir.Name, QDir.Size, QDir.Type, QDir.Time)[column]
        # QDir sizes and dates are newest/largest first by default.
        reverse = (order == Qt.DescendingOrder) != (mode in (QDir.Size, QDir.Time))
        type(self).setSorting(self, flags | mode | (QDir.Reversed if reverse else 0))

    def refresh(self, parent=QModelIndex()):
        """Refresh a loaded directory or all currently loaded listings."""
        if parent.isValid():
            entry = self._entry(parent)
            if entry is not None:
                if entry.children is None:
                    _virtual(self, "fetchMore")(parent)
                else:
                    self._refresh_directory(entry.info.absoluteFilePath())
        else:
            for path in tuple(self._entries_by_path):
                self._refresh_directory(path)

    def isReadOnly(self):
        """Return whether direct model editing is enabled."""
        return self._read_only

    def setReadOnly(self, enable):
        """Set the read-only flag for direct model editing."""
        self._read_only = bool(enable)

    def _child_path(self, parent, name):
        if self._entry(parent) is None or not type(self).isDir(self, parent):
            return None
        name = os.fspath(name)
        if name in ("", ".", "..") or os.path.basename(name) != name:
            return None
        return os.path.join(type(self).filePath(self, parent), name)

    def mkdir(self, parent, name):
        """Create a child directory and return its model index."""
        path = self._child_path(parent, name)
        if path is None:
            return QModelIndex()
        try:
            os.mkdir(path)
        except OSError:
            return QModelIndex()
        type(self).refresh(self, parent)
        return _virtual(self, "index")(path)

    def _remove(self, index, directory_only):
        entry = self._entry(index)
        if entry is None or entry.parent is None or entry.info.fileName() in (".", ".."):
            return False
        path = type(self).filePath(self, index)
        try:
            if directory_only or entry.directory and not os.path.islink(path):
                os.rmdir(path)
            else:
                os.unlink(path)
        except OSError:
            return False
        type(self).refresh(self, self._index(entry.parent))
        return True

    def rmdir(self, index):
        """Remove an empty directory."""
        return self._remove(index, True)

    def remove(self, index):
        """Remove a local file, symlink, or empty directory."""
        return self._remove(index, False)
