"""Model-backed popup and inline editor completion."""

from enum import IntEnum

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import (
    QEasingCurve, QEvent, QModelIndex, QObject, QPoint, QRect, QStringListModel, Qt, QVariantAnimation, Signal,
)

from ._views_properties import view_property
from .listview import QListView


class _CompletionPopup(QListView):
    def __init__(self, completer, widget):
        super().__init__(widget)
        self._completer = completer
        type(self).setWindowFlags(self, Qt.Popup | Qt.FramelessWindowHint)
        type(self).setAttribute(self, Qt.WA_InputMethodEnabled)
        type(self).setUniformItemSizes(self, True)
        type(self).setHorizontalScrollBarPolicy(self, Qt.ScrollBarAlwaysOff)
        type(self).setEditTriggers(self, self.NoEditTriggers)
        _virtual(self, "setModel")(completer.completionModel())
        _signal(self, "clicked").connect(self._accept_clicked)
        _signal(self, "entered").connect(self._highlight_hovered)
        type(self).setMouseTracking(self, True)
        self._target_y = 0
        self._fade = QVariantAnimation(self)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setDuration(100)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.valueChanged.connect(self._move_fade)

    def _accept_clicked(self, index):
        self._completer._accept_row(index.row())

    def _highlight_hovered(self, index):
        self._completer._highlight_row(index.row())

    def _move_fade(self, fraction):
        type(self).setWindowOpacity(self, fraction)
        type(self).move(self, type(self).x(self), max(type(self).screen(self).availableGeometry().top(),
                                self._target_y - round(4 * (1 - fraction))))

    def _open(self, rect):
        already = type(self).isVisible(self)
        self._target_y = rect.y()
        type(self).setGeometry(self, rect)
        if not already:
            self._move_fade(0)
            type(self).show(self)
            type(self).setFocus(self, Qt.PopupFocusReason)
            self._fade.start()

    def hideEvent(self, event):
        self._fade.stop()
        type(self).setWindowOpacity(self, 1.0)
        self._completer._highlight = -1
        super().hideEvent(event)

    def inputMethodEvent(self, event):
        editor = self._completer.widget()
        if editor is not None:
            self._kestrel_app.sendEvent(editor, event)

    def inputMethodQuery(self, query):
        editor = self._completer.widget()
        if editor is None:
            return super().inputMethodQuery(query)
        value = editor.inputMethodQuery(query)
        if query == Qt.ImCursorRectangle and isinstance(value, QRect):
            point = type(self).mapFromGlobal(self, editor.mapToGlobal(value.topLeft()))
            return QRect(point, value.size())
        return value

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride:
            event.accept()
            return True
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Tab, Qt.Key_Backtab):
            _virtual(self, "keyPressEvent")(event)
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        """Handle popup navigation and pass editing keys to the text field."""
        key = event.key()
        completer = self._completer
        editor = completer.widget()
        if key == Qt.Key_Escape:
            type(self).hide(self)
        elif key in (Qt.Key_Down, Qt.Key_Up, Qt.Key_PageDown, Qt.Key_PageUp):
            step = type(self).verticalScrollBar(self).pageStep()
            delta = {Qt.Key_Down: 1, Qt.Key_Up: -1, Qt.Key_PageDown: step, Qt.Key_PageUp: -step}[key]
            completer._step(delta)
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab, Qt.Key_Backtab):
            index = type(self).currentIndex(self)
            if index.isValid():
                completer._accept_row(index.row())
            else:
                type(self).hide(self)
                if editor is not None:
                    self._kestrel_app.sendEvent(editor, event)
        elif editor is not None:
            self._kestrel_app.sendEvent(editor, event)
        else:
            type(self).hide(self)
        event.accept()


class QCompleter(QObject):
    """Offer prefix matches from a string list or any item model."""

    class CompletionMode(IntEnum):
        """Control how suggestions appear."""

        PopupCompletion, UnfilteredPopupCompletion, InlineCompletion = range(3)

    class ModelSorting(IntEnum):
        """Declare the ordering of a completion model."""

        UnsortedModel, CaseSensitivelySortedModel, CaseInsensitivelySortedModel = range(3)

    PopupCompletion, UnfilteredPopupCompletion, InlineCompletion = CompletionMode
    UnsortedModel, CaseSensitivelySortedModel, CaseInsensitivelySortedModel = ModelSorting

    activated = Signal([str], [QModelIndex])
    highlighted = Signal([str], [QModelIndex])

    def __init__(self, model=None, parent=None):
        if isinstance(model, QObject) and not hasattr(model, "rowCount"):
            parent, model = model, None
        super().__init__(parent)
        self._completion_model = QStringListModel(parent=self)
        self._source = None
        self._links = []
        self._widget = None
        self._widget_link = None
        self._popup = None
        self._popup_links = []
        self._mode = self.PopupCompletion
        self._case = Qt.CaseSensitive
        self._filter_mode = Qt.MatchStartsWith
        self._max_items = 7
        self._prefix = ""
        self._column = 0
        self._role = Qt.EditRole
        self._wrap = True
        self._model_sorting = self.UnsortedModel
        self._matching = []
        self._listed = []
        self._highlight = -1
        self._current_row = 0
        self._inline_prefix = None
        type(self).setModel(self, model)

    def model(self):
        """Return the source of completion candidates."""
        return self._source

    def setModel(self, model):
        """Set the source to an item model or a sequence of strings."""
        if model is self._source:
            return
        for signal, connection in self._links:
            signal.disconnect(connection)
        self._links.clear()
        if model is not None and not hasattr(model, "rowCount"):
            model = QStringListModel(model, self)
        previous, self._source = self._source, model
        if previous is not None and QObject.parent(previous) is self:
            previous.deleteLater()
        if model is not None:
            for name in ("dataChanged", "rowsInserted", "rowsRemoved", "rowsMoved", "columnsInserted",
                         "columnsRemoved", "layoutChanged", "modelReset"):
                signal = _signal(model, name)
                self._links.append((signal, signal.connect(self._source_changed)))
            self._links.append((_signal(model, "destroyed"), _signal(model, "destroyed").connect(self._source_destroyed)))
        self._source_changed()

    def _source_destroyed(self, *args):
        if not self._destroying:
            type(self).setModel(self, None)

    def _source_changed(self, *args):
        self._recompute()
        if self._popup is not None and self._popup.isVisible():
            type(self).complete(self)

    def widget(self):
        """Return the widget receiving completions."""
        return self._widget

    def setWidget(self, widget):
        """Associate completion with a widget."""
        if widget is self._widget:
            return
        if self._widget_link is not None:
            signal, connection = self._widget_link
            signal.disconnect(connection)
            self._widget_link = None
        if self._widget is not None and not self._widget._deleted:
            type(self._widget).removeEventFilter(self._widget, self)
        if self._popup is not None:
            self._popup.hide()
            self._popup.deleteLater()
            self._popup = None
            self._popup_links.clear()
        self._widget = widget
        self._inline_prefix = None
        if widget is not None:
            type(widget).installEventFilter(widget, self)
            self._widget_link = _signal(widget, "destroyed"), _signal(widget, "destroyed").connect(self._widget_destroyed)

    def _widget_destroyed(self, *args):
        type(self).setWidget(self, None)

    def popup(self):
        """Return the QListView used to present completion suggestions."""
        if self._popup is None and self._widget is not None:
            self._popup = _CompletionPopup(self, self._widget)
        return self._popup

    def setPopup(self, popup):
        """Install a custom item view for displaying completion choices."""
        if popup is self._popup:
            return
        if self._popup is not None:
            self._popup.hide()
            self._popup.deleteLater()
        self._popup = popup
        self._popup_links.clear()
        if popup is not None:
            popup.setParent(self._widget, Qt.Popup | Qt.FramelessWindowHint)
            popup.setModel(self._completion_model)
            popup.installEventFilter(self)
            self._popup_links = [popup.clicked.connect(self._popup_clicked)]

    def _popup_clicked(self, index):
        self._accept_row(index.row())

    def completionModel(self):
        """Return the model listing the current suggestions."""
        return self._completion_model

    completionMode, setCompletionMode = view_property(
        "completionMode", "_mode", CompletionMode, "_completion_mode_changed")
    caseSensitivity, setCaseSensitivity = view_property(
        "caseSensitivity", "_case", Qt.CaseSensitivity, "_source_changed")
    completionColumn, setCompletionColumn = view_property("completionColumn", "_column", int, "_source_changed")
    completionRole, setCompletionRole = view_property("completionRole", "_role", int, "_source_changed")
    maxVisibleItems, setMaxVisibleItems = view_property("maxVisibleItems", "_max_items", lambda n: max(1, int(n)))
    wrapAround, setWrapAround = view_property("wrapAround", "_wrap", bool)
    modelSorting, setModelSorting = view_property("modelSorting", "_model_sorting", ModelSorting)

    def _completion_mode_changed(self):
        self._inline_prefix = None
        if self._popup is not None:
            self._popup.hide()
        self._recompute()

    def filterMode(self):
        """Return the text match method."""
        return self._filter_mode

    def setFilterMode(self, mode):
        """Use prefix, substring or suffix matching."""
        if mode in (Qt.MatchStartsWith, Qt.MatchContains, Qt.MatchEndsWith):
            self._filter_mode = mode
            self._source_changed()

    def completionPrefix(self):
        """Return the string currently used to filter candidates."""
        return self._prefix

    def setCompletionPrefix(self, prefix):
        """Update the prefix and recompute matching rows."""
        prefix = str(prefix)
        if prefix != self._prefix:
            self._prefix = prefix
            self._recompute()

    def _recompute(self):
        source = self._source
        matches, candidates = [], []
        prefix = self._prefix
        insensitive = self._case == Qt.CaseInsensitive
        if insensitive:
            prefix = prefix.casefold()
        if source is not None:
            for row in range(_virtual(source, "rowCount")()):
                index = _virtual(source, "index")(row, self._column)
                if not index.isValid():
                    continue
                data = index.data(self._role)
                if data is None:
                    continue
                text = _virtual(self, "pathFromIndex")(index)
                value = text.casefold() if insensitive else text
                match = (prefix in value if self._filter_mode == Qt.MatchContains else
                         value.endswith(prefix) if self._filter_mode == Qt.MatchEndsWith else value.startswith(prefix))
                candidate = index, text
                candidates.append(candidate)
                if match:
                    matches.append(candidate)
        self._matching = matches
        self._listed = candidates if self._mode == self.UnfilteredPopupCompletion else matches
        self._highlight = -1
        self._current_row = 0
        values = [text for index, text in self._listed]
        if values != type(self._completion_model).stringList(self._completion_model):
            type(self._completion_model).setStringList(self._completion_model, values)

    def pathFromIndex(self, index):
        """Return the completion text derived from a model index."""
        value = index.data(self._role)
        return "" if value is None else str(value)

    def splitPath(self, path):
        """Split a plain completion prefix into one component."""
        return [path]

    def completionCount(self):
        """Return the number of matching candidates."""
        return len(self._matching)

    def setCurrentRow(self, row):
        """Set the active match row if it exists."""
        if not 0 <= row < len(self._matching):
            return False
        self._current_row = row
        return True

    def currentRow(self):
        """Return the active match row."""
        return self._current_row if self._matching else -1

    def currentIndex(self):
        """Return the active match in the suggestion model."""
        if not self._matching:
            return QModelIndex()
        row = self._listed.index(self._matching[self._current_row])
        return self._completion_model.index(row, 0)

    def currentCompletion(self):
        """Return the text of the active match."""
        return self._matching[self._current_row][1] if self._matching else ""

    def complete(self, rect=None):
        """Show a popup near the editor or apply the current inline suggestion."""
        editor = self._widget
        if editor is None:
            return
        if self._mode == self.InlineCompletion:
            self._inline_complete()
            return
        if not self._listed or not editor.isVisible():
            if self._popup is not None:
                self._popup.hide()
            return
        popup = type(self).popup(self)
        screen = editor.screen().availableGeometry()
        rect = editor.rect() if rect is None or rect.isEmpty() else rect
        origin = editor.mapToGlobal(QPoint(rect.x(), rect.bottom() + 1))
        height = min(self._max_items, len(self._listed), max(1, (screen.height() - 2) // 28)) * 28 + 2
        width = min(screen.width(), max(80, rect.width()))
        x = origin.x() if editor.layoutDirection() == Qt.LeftToRight else origin.x() + rect.width() - width
        x = max(screen.left(), min(x, screen.right() + 1 - width))
        y = origin.y()
        if y + height > screen.bottom() + 1:
            y = editor.mapToGlobal(rect.topLeft()).y() - height
        y = max(screen.top(), min(y, screen.bottom() + 1 - height))
        geometry = QRect(x, y, width, height)
        if isinstance(popup, _CompletionPopup):
            popup._open(geometry)
        else:
            popup.setGeometry(geometry)
            popup.show()
        self._highlight = popup.currentIndex().row()

    def _editor_edited(self, text):
        if self._widget is None or self._widget.isReadOnly() or self._widget.echoMode() != self._widget.Normal:
            return
        self._inline_prefix = None
        type(self).setCompletionPrefix(self, text)
        if text or self._mode == self.UnfilteredPopupCompletion:
            type(self).complete(self)
        elif self._popup is not None:
            self._popup.hide()

    def _inline_complete(self):
        editor = self._widget
        completion = type(self).currentCompletion(self)
        prefix = self._prefix
        if not prefix or not completion or not hasattr(editor, "_apply") or editor.inputMask():
            return
        if completion.casefold().startswith(prefix.casefold()) and len(completion) > len(prefix):
            text = prefix + completion[len(prefix):]
            if len(text) > editor.maxLength():
                return
            editor._apply(text, len(text), len(prefix), editor._snapshot())
            self._inline_prefix = prefix
            self._emit_highlight(type(self).currentIndex(self), completion)

    def _emit_highlight(self, index, text):
        _signal(self, 'highlighted')[str].emit(text)
        _signal(self, 'highlighted')[QModelIndex].emit(index)

    def _highlight_row(self, row):
        if not 0 <= row < len(self._listed) or row == self._highlight:
            return
        self._highlight = row
        index = self._completion_model.index(row, 0)
        self._popup.setCurrentIndex(index)
        self._emit_highlight(index, self._listed[row][1])

    def _step(self, delta):
        count = len(self._listed)
        if count:
            if self._highlight < 0:
                target = (self._listed.index(self._matching[0]) if self._matching else 0) if delta > 0 else count - 1
            else:
                target = self._highlight + delta
            target = target % count if self._wrap else max(0, min(count - 1, target))
            self._highlight_row(target)

    def _accept_row(self, row):
        if not 0 <= row < len(self._listed):
            return
        index = self._completion_model.index(row, 0)
        text = self._listed[row][1]
        if self._popup is not None:
            self._popup.hide()
        self._activate(index, text)

    def _activate(self, index, text):
        from .lineedit import QLineEdit

        editor = self._widget
        if isinstance(editor, QLineEdit):
            editor.setText(text)
        self._inline_prefix = None
        _signal(self, 'activated')[str].emit(text)
        _signal(self, 'activated')[QModelIndex].emit(index)

    def eventFilter(self, watched, event):
        """Commit inline suggestions and hide a popup when its owner hides."""
        kind = event.type()
        if watched is self._widget:
            if kind == QEvent.Hide and self._popup is not None:
                self._popup.hide()
            if kind == QEvent.KeyPress and self._inline_prefix is not None:
                if event.key() in (Qt.Key_Enter, Qt.Key_Return):
                    text = type(self).currentCompletion(self)
                    if watched._finish(True):
                        self._activate(type(self).currentIndex(self), text)
                    event.accept()
                    return True
                if event.key() == Qt.Key_Escape:
                    watched.setText(self._inline_prefix)
                    self._inline_prefix = None
                    event.accept()
                    return True
        return False
