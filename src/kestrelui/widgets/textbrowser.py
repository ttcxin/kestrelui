"""Read-only rich text navigation with local and registered sources."""

from pathlib import Path
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

from kestrelui.core import Qt, Signal
from kestrelui.gui import QTextDocument

from .textedit import QTextEdit


class QTextBrowser(QTextEdit):
    """Display rich text and follow links with back and forward history."""

    anchorClicked = Signal(str)
    sourceChanged = Signal(str)
    highlighted = Signal(str)
    backwardAvailable = Signal(bool)
    forwardAvailable = Signal(bool)
    historyChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self.setReadOnly(True)
        self.setUndoRedoEnabled(False)
        self._open_links = True
        self._open_external = False
        self._source = ""
        self._history = []
        self._history_index = -1
        self._highlight = ""
        self._search_paths = []

    def source(self):
        """Return the current source as a string."""
        return self._source

    def setSearchPaths(self, paths):
        """Set the list of directories searched for relative local resources."""
        self._search_paths = list(map(str, paths))

    def searchPaths(self):
        """Return a copy of the local source search paths."""
        return list(self._search_paths)

    def setSource(self, name, type=QTextDocument.UnknownResource):
        """Load a string or QUrl source and add it to navigation history."""
        source = name.toString() if hasattr(name, "toString") else str(name)
        if not source:
            return
        source = urljoin(self._source, source)
        if source == self._source:
            self.reload()
            return
        before = self.isBackwardAvailable(), self.isForwardAvailable()
        if not self._show_source(source, type):
            return
        del self._history[self._history_index + 1:]
        self._history.append((source, type))
        self._history_index = len(self._history) - 1
        self.sourceChanged.emit(source)
        self._history_changed(before)

    def _show_source(self, name, type):
        source, fragment = urldefrag(name)
        if type == QTextDocument.UnknownResource:
            type = QTextDocument.MarkdownResource if urlsplit(source).path.lower().endswith(
                (".md", ".markdown")) else QTextDocument.HtmlResource
        data = self.loadResource(type, source)
        if data is None:
            return False
        if isinstance(data, (bytes, bytearray)):
            data = bytes(data).decode("utf-8-sig", errors="replace")
        self.document().setBaseUrl(source)
        if type == QTextDocument.MarkdownResource:
            self.setMarkdown(str(data))
        else:
            self.setHtml(str(data))
        if fragment:
            self.scrollToAnchor(unquote(fragment))
        self._source = name
        return True

    def loadResource(self, type, name):
        """Load a registered document resource or a UTF-8 local source."""
        name = name.toString() if hasattr(name, "toString") else str(name)
        resource = super().loadResource(type, name)
        if resource is not None:
            return resource
        try:
            url = urlsplit(name)
        except ValueError:
            return None
        if url.scheme not in ("", "file") or url.netloc not in ("", "localhost"):
            return None
        path = Path(unquote(url.path))
        candidates = [path] if path.is_absolute() else [path, *(Path(base) / path for base in self._search_paths)]
        for candidate in candidates:
            try:
                return candidate.read_bytes()
            except (OSError, ValueError):
                continue
        return None

    def scrollToAnchor(self, name):
        """Scroll to the named anchor if the document contains it."""
        if not name:
            return
        from kestrelui.gui._textdoc_blocks import BLOCK_ANCHOR

        for record in self._doc._records:
            offset = None
            if record.data.block_format().property(BLOCK_ANCHOR) == name:
                offset = 0
            else:
                for run in record.data.runs:
                    if name in run.format.anchorNames():
                        offset = run.start
                        break
            if offset is not None:
                cursor = self.textCursor()
                cursor.setPosition(self._doc._positions.start(record.number) + offset)
                self.setTextCursor(cursor)
                return

    def openLinks(self):
        """Return whether a clicked anchor navigates automatically."""
        return self._open_links

    def setOpenLinks(self, open):
        """Enable or disable automatic navigation on anchor clicks."""
        self._open_links = bool(open)

    def openExternalLinks(self):
        """Return whether external links use desktop URL handling."""
        return self._open_external

    def setOpenExternalLinks(self, open):
        """Choose whether external links are passed to desktop URL handling."""
        self._open_external = bool(open)

    def createStandardContextMenu(self, position=None):
        """Add a clipboard command when the viewport position lies on a link."""
        menu = super().createStandardContextMenu(position)
        href = self.anchorAt(position) if position is not None else ""
        if href:
            location = urljoin(self._source, href)
            menu.addAction("Copy Link &Location", lambda: self._kestrel_app.clipboard().setText(location))
        return menu

    def _activate_link(self, href):
        source = self._source
        resolved = urljoin(source, href)
        if self._open_links and self._open_external and urlsplit(resolved).scheme not in ("", "file", "qrc"):
            from kestrelui.gui import QDesktopServices
            QDesktopServices.openUrl(resolved)
        else:
            self.anchorClicked.emit(resolved)
            if self._open_links and source == self._source:
                self.setSource(resolved)

    def _pointer_moved(self, href):
        resolved = urljoin(self._source, href) if href else ""
        if resolved != self._highlight:
            self._highlight = resolved
            self.viewport().setCursor(Qt.PointingHandCursor if href else Qt.IBeamCursor)
            self.highlighted.emit(resolved)

    def _history_changed(self, before):
        if before[0] != self.isBackwardAvailable():
            self.backwardAvailable.emit(self.isBackwardAvailable())
        if before[1] != self.isForwardAvailable():
            self.forwardAvailable.emit(self.isForwardAvailable())
        self.historyChanged.emit()

    def _navigate(self, index):
        if 0 <= index < len(self._history) and index != self._history_index:
            before = self.isBackwardAvailable(), self.isForwardAvailable()
            if self._show_source(*self._history[index]):
                self._history_index = index
                self.sourceChanged.emit(self._source)
                self._history_changed(before)

    def isBackwardAvailable(self):
        """Return whether a preceding source is available."""
        return self._history_index > 0

    def isForwardAvailable(self):
        """Return whether a following source is available."""
        return 0 <= self._history_index < len(self._history) - 1

    def backwardHistoryCount(self):
        """Return the number of sources behind the current one."""
        return max(0, self._history_index)

    def forwardHistoryCount(self):
        """Return the number of sources ahead of the current one."""
        return max(0, len(self._history) - self._history_index - 1)

    def historyUrl(self, offset):
        """Return a source at an offset relative to the current history entry."""
        index = self._history_index + offset
        return self._history[index][0] if 0 <= index < len(self._history) else ""

    def clearHistory(self):
        """Discard history entries except for the current source."""
        before = self.isBackwardAvailable(), self.isForwardAvailable()
        if self._history_index >= 0:
            self._history[:] = [self._history[self._history_index]]
            self._history_index = 0
        self._history_changed(before)

    def backward(self):
        """Display the preceding source in history."""
        self._navigate(self._history_index - 1)

    def forward(self):
        """Display the following source in history."""
        self._navigate(self._history_index + 1)

    def home(self):
        """Display the first source in history."""
        self._navigate(0)

    def reload(self):
        """Reload the current source without changing history."""
        if self._history_index >= 0:
            self._show_source(*self._history[self._history_index])

    def keyPressEvent(self, event):
        """Use Alt+Left and Alt+Right to navigate browser history."""
        if event.modifiers() == Qt.AltModifier and event.key() in (Qt.Key_Left, Qt.Key_Right):
            (self.backward if event.key() == Qt.Key_Left else self.forward)()
            event.accept()
        else:
            super().keyPressEvent(event)
