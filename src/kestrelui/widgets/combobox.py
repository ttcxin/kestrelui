"""Item-backed selection with an optional inline editor and popup."""

from dataclasses import dataclass, field
from enum import IntEnum
from fnmatch import fnmatchcase
import re

from kestrelui.core import QAbstractListModel, QEvent, QModelIndex, QPersistentModelIndex as _QPersistentModelIndex, QSize, Qt, Signal
from kestrelui.gui import QIcon, QPainter, QStandardItem
from kestrelui.gui.accessible import QAccessible as _Accessible

from . import _accessible_notify as _a11y

from ._combo_popup import ComboPopup
from ._lineedit_keys import printable
from .layout import QSizePolicy
from .lineedit import QLineEdit
from .style import QStyle, QStyleOptionComboBox
from .style.kestrel._combo import ARROW_WIDTH
from .style.kestrel._inputs import CONTROL_HEIGHT
from .widget import QWidget

_EXACT = Qt.MatchExactly | Qt.MatchCaseSensitive


@dataclass
class _Item:
    text: str
    icon: QIcon = field(default_factory=QIcon)
    roles: dict = field(default_factory=dict)
    separator: bool = False
    flags: Qt.ItemFlag = Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsEditable
    model_item: object = None


class _ComboStandardItem(QStandardItem):
    """Expose item operations while keeping the combo's row as the source."""

    def __init__(self, model, item):
        super().__init__()
        self._combo_model_ref = model
        self._combo_item = item
        self._flags = item.flags

    def index(self):
        model = self._combo_model_ref
        combo = model.parent()
        if combo is not None:
            for row, item in enumerate(combo._combo_items):
                if item is self._combo_item:
                    return model.index(row, 0)
        return QModelIndex()

    def data(self, role=Qt.UserRole + 1):
        index = self.index()
        return index.data(role) if index.isValid() else super().data(role)

    def setData(self, value, role=Qt.UserRole + 1):
        index = self.index()
        if index.isValid():
            index.model().setData(index, value, role)
        else:
            super().setData(value, role)

    def flags(self):
        return self._combo_item.flags

    def setFlags(self, flags):
        item = self._combo_item
        self._flags = item.flags = Qt.ItemFlag(flags)
        index = self.index()
        if index.isValid():
            model = index.model()
            model.dataChanged.emit(index, index, [])
            model.parent()._request_update()


class _ComboItemModel(QAbstractListModel):
    """Expose the combo's items through the standard model protocol."""

    def item(self, row, column=0):
        """Return the standard-item interface for a row in the combo."""
        entry = self.parent()._item(row) if column == 0 else None
        if entry is None:
            return None
        if entry.model_item is None:
            entry.model_item = _ComboStandardItem(self, entry)
        return entry.model_item

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.parent()._combo_items)

    def data(self, index, role=Qt.DisplayRole):
        return self.parent().itemData(index.row(), role) if index.model() is self and index.isValid() else None

    def setData(self, index, value, role=Qt.EditRole):
        if not index.isValid() or index.model() is not self:
            return False
        self.parent().setItemData(index.row(), value, role)
        return True

    def flags(self, index):
        if not index.isValid() or index.model() is not self:
            return Qt.NoItemFlags
        entry = self.parent()._item(index.row())
        return Qt.NoItemFlags if entry is None or entry.separator else entry.flags

    def removeRows(self, row, count, parent=QModelIndex()):
        combo = self.parent()
        if parent.isValid() or count <= 0 or row < 0 or row + count > combo.count():
            return False
        combo._remove_items(row, count)
        return True


class QComboBox(QWidget):
    """Select one item from a drop-down or enter text in an editable field."""

    _qss_background_mode = "auto"

    class InsertPolicy(IntEnum):
        """Choose where newly entered text is inserted."""

        NoInsert = 0
        InsertAtTop = 1
        InsertAtCurrent = 2
        InsertAtBottom = 3
        InsertAfterCurrent = 4
        InsertBeforeCurrent = 5
        InsertAlphabetically = 6

    NoInsert, InsertAtTop, InsertAtCurrent, InsertAtBottom, InsertAfterCurrent, InsertBeforeCurrent, InsertAlphabetically = InsertPolicy

    class SizeAdjustPolicy(IntEnum):
        """Choose which item text contributes to the preferred width."""

        AdjustToContents = 0
        AdjustToContentsOnFirstShow = 1
        AdjustToMinimumContentsLength = 2
        AdjustToMinimumContentsLengthWithIcon = 3

    AdjustToContents, AdjustToContentsOnFirstShow, AdjustToMinimumContentsLength, AdjustToMinimumContentsLengthWithIcon = SizeAdjustPolicy

    activated = Signal([int], [str])
    textActivated = Signal(str)
    currentIndexChanged = Signal([int], [str])
    currentTextChanged = Signal(str)
    highlighted = Signal([int], [str])
    textHighlighted = Signal(str)
    editTextChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._combo_items = []
        self._combo_model = None
        self._external_model = None
        self._external_links = []
        self._external_root = _QPersistentModelIndex()
        self._external_current = _QPersistentModelIndex()
        self._model_column = 0
        self._placeholder_text = ""
        self._item_view = None
        self._current = -1
        self._editor = self._popup = None
        self._editor_sync = False
        self._default_completer = None
        self._visible_items = 10
        self._max_count = 2**31 - 1
        self._insert_policy = self.InsertAtBottom
        self._size_policy_combo = self.AdjustToContentsOnFirstShow
        self._cached_width = None
        self._minimum_contents = 0
        self._icon_size = None
        self._duplicates = False
        self._combo_frame = True
        self._wheel_delta = 0
        self._search = ""
        self._search_time = float("-inf")
        self.setFocusPolicy(Qt.WheelFocus)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def model(self):
        """Return the owned, single-column item model used by this combo."""
        if self._external_model is not None:
            return self._external_model
        if self._combo_model is None:
            self._combo_model = _ComboItemModel(self)
        return self._combo_model


    def setModel(self, model):
        """Use an external model as the source of selectable rows."""
        if model is None or model is self._external_model or model is self._combo_model:
            return
        old = self._snapshot()
        for signal, connection in self._external_links:
            signal.disconnect(connection)
        self._external_links.clear()
        self._external_model = model
        self._external_root = _QPersistentModelIndex()
        self._external_current = _QPersistentModelIndex()
        for name in ("dataChanged", "layoutChanged", "modelReset", "rowsInserted", "rowsRemoved",
                     "rowsMoved", "columnsInserted", "columnsRemoved"):
            signal = getattr(model, name)
            self._external_links.append((signal, signal.connect(self._external_model_changed)))
        if self._item_view is not None:
            self._item_view.setModel(model)
        self._refresh_model_items(old, initial=True)

    def modelColumn(self):
        """Return the column used for item labels and values."""
        return self._model_column

    def setModelColumn(self, visibleColumn):
        """Show another column of the combo model."""
        column = int(visibleColumn)
        if self._model_column != column:
            self._model_column = column
            if self._item_view is not None and hasattr(self._item_view, "setModelColumn"):
                self._item_view.setModelColumn(column)
            self._refresh_model_items(self._snapshot(), initial=True)

    def rootModelIndex(self):
        """Return the model parent whose children fill the combo."""
        return QModelIndex(self._external_root)

    def setRootModelIndex(self, index):
        """Select a model subtree for the combo's items."""
        if index.isValid() and index.model() is not self._external_model:
            return
        if index == self._external_root:
            return
        old = self._snapshot()
        self._external_root = _QPersistentModelIndex(index)
        if self._item_view is not None:
            self._item_view.setRootIndex(index)
        self._refresh_model_items(old, initial=True)

    def _model_index(self, row):
        return type(self).model(self).index(row, self._model_column, self.rootModelIndex())

    def _external_model_changed(self, *args):
        self._refresh_model_items(self._snapshot())

    def _refresh_model_items(self, old, *, initial=False):
        model = self._external_model
        if model is None:
            return
        items = []
        for row in range(min(self._max_count, model.rowCount(self.rootModelIndex()))):
            index = self._model_index(row)
            text, icon = index.data(), index.data(Qt.DecorationRole)
            items.append(_Item("" if text is None else str(text), QIcon(icon) if isinstance(icon, QIcon) else QIcon(),
                               separator=index.data(Qt.AccessibleDescriptionRole) == "separator", flags=index.flags()))
        self._combo_items = items
        row = self._external_current.row()
        if initial and old[0] < 0 and self._placeholder_text:
            row = -1
        elif initial or old[0] >= 0 and not self._selectable(row) or old[0] < 0 and not self._placeholder_text:
            row = self._replacement(max(0, min(len(items) - 1, old[0])))
        self._select(row)
        self._items_changed(old)

    def setView(self, itemView):
        """Replace the view supplying popup delegates and model selection."""
        from .abstractitemview import QAbstractItemView

        if not isinstance(itemView, QAbstractItemView):
            raise TypeError("expected a QAbstractItemView")
        if itemView is self._item_view:
            return
        if self._item_view is not None:
            self._item_view.deleteLater()
        self._item_view = itemView
        self._default_item_delegate = None
        itemView.setParent(self)
        itemView.hide()
        itemView.setModel(type(self).model(self))
        itemView.setRootIndex(self.rootModelIndex())
        if hasattr(itemView, "setModelColumn"):
            itemView.setModelColumn(self._model_column)
        if self._popup is not None:
            self._popup._request_update()

    def placeholderText(self):
        """Return the text shown when no row is selected."""
        return self._placeholder_text

    def setPlaceholderText(self, placeholderText):
        """Set the placeholder and propagate it to an editable combo's line edit."""
        text = str(placeholderText)
        previously_empty = not self._placeholder_text
        self._placeholder_text = text
        if self._editor is not None:
            self._editor.setPlaceholderText(text)
        elif previously_empty and text:
            self.setCurrentIndex(-1)
        elif not text and self._current < 0:
            self.setCurrentIndex(self._neighbor(0, 1))
        self.updateGeometry()
        self._request_update()

    def view(self):
        """Return the list view that supplies the combo's model and item delegate."""
        if self._item_view is None:
            from .listview import QListView

            view = QListView(self)
            view.hide()
            view.setModel(QComboBox.model(self))
            view.setRootIndex(self.rootModelIndex())
            view.setModelColumn(self._model_column)
            self._item_view = view
            self._default_item_delegate = view.itemDelegate()
        return self._item_view

    def itemDelegate(self):
        """Return the popup's active item delegate."""
        return QComboBox.view(self).itemDelegate()

    def setItemDelegate(self, delegate):
        """Use the given delegate to paint popup items."""
        QComboBox.view(self).setItemDelegate(delegate)
        if self._popup is not None:
            self._popup._request_update()

    def count(self):
        """Return the number of rows, including separators."""
        return len(self._combo_items)

    def addItem(self, *args, userData=None):
        """Append a text item, optionally with an icon and user data."""
        QComboBox.insertItem(self, self.count(), *args, userData=userData)

    def addItems(self, texts):
        """Append a sequence of text items."""
        QComboBox.insertItems(self, self.count(), texts)

    def insertItem(self, index, *args, userData=None):
        """Insert an item using the text or icon-and-text overload."""
        icon = QIcon()
        if args and isinstance(args[0], QIcon):
            icon, *args = args
        if len(args) == 2:
            text, userData = args
        elif len(args) == 1:
            text = args[0]
        else:
            raise TypeError("insertItem expects text, optionally preceded by a QIcon and followed by user data")
        self._insert(index, [_Item(str(text), QIcon(icon), {Qt.UserRole: userData})])

    def insertItems(self, index, texts):
        """Insert a sequence of text items in order."""
        self._insert(index, [_Item(str(text)) for text in texts])

    def insertSeparator(self, index):
        """Insert a nonselectable separator row."""
        self._insert(index, [_Item("", separator=True)])

    def _snapshot(self):
        return self._current, self.currentText()

    def _insert(self, index, items):
        index = max(0, min(index, self.count()))
        room = self._max_count - index
        items = items[:room]
        if not items:
            return
        if self._external_model is not None:
            model, root = self._external_model, self.rootModelIndex()
            if model.insertRows(index, len(items), root):
                for offset, item in enumerate(items):
                    target = self._model_index(index + offset)
                    roles = {Qt.EditRole: item.text, Qt.DecorationRole: item.icon, **item.roles}
                    if item.separator:
                        roles[Qt.AccessibleDescriptionRole] = "separator"
                    model.setItemData(target, roles)
                self._external_model_changed()
            return
        old = self._snapshot()
        current_item = self._item(self._current)
        model = self._combo_model
        overflow = max(0, self.count() + len(items) - self._max_count)
        if overflow and model is not None:
            start = self.count() - overflow
            model.beginRemoveRows(QModelIndex(), start, self.count() - 1)
            del self._combo_items[start:]
            model.endRemoveRows()
        if model is not None:
            model.beginInsertRows(QModelIndex(), index, index + len(items) - 1)
        self._combo_items[index:index] = items
        del self._combo_items[self._max_count:]
        if model is not None:
            model.endInsertRows()
        if current_item is None and not self._placeholder_text:
            index = self._neighbor(0, 1)
            self._select(index)
        elif self._current >= index:
            target = self._current + len(items)
            if target < self.count():
                self._current = target
            else:
                self._select(self._replacement(self.count() - 1))
        self._items_changed(old)

    def clear(self):
        """Remove all rows and clear the current entry."""
        if self._combo_items:
            self._remove_items(0, len(self._combo_items))
        else:
            self.setCurrentIndex(-1)
            self.clearEditText()

    def removeItem(self, index):
        """Remove a row and choose its nearest neighbor when needed."""
        if self._item(index) is not None:
            self._remove_items(index, 1)

    def _remove_items(self, index, count):
        if self._external_model is not None:
            self._external_model.removeRows(index, count, self.rootModelIndex())
            return
        old = self._snapshot()
        model = self._combo_model
        if model is not None:
            model.beginRemoveRows(QModelIndex(), index, index + count - 1)
        del self._combo_items[index:index + count]
        if self._current >= index + count:
            self._current -= count
        elif self._current >= index or not self._combo_items:
            self._select(self._replacement(min(index, self.count() - 1)))
        if model is not None:
            model.endRemoveRows()
        self._items_changed(old)

    def _replacement(self, index):
        row = self._neighbor(index, 1)
        return row if row >= 0 else self._neighbor(index, -1)

    def _items_changed(self, old):
        self.hidePopup()
        self._refresh_completions()
        if self._size_policy_combo != self.AdjustToContentsOnFirstShow or self._cached_width is None:
            self.updateGeometry()
        self._notify(old)

    def _item(self, index):
        return self._combo_items[index] if 0 <= index < self.count() else None

    def _selectable(self, index):
        item = self._item(index)
        selectable = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        return item is not None and not item.separator and item.flags & selectable == selectable

    def itemText(self, index):
        """Return the display text of a row."""
        item = self._item(index)
        return item.text if item is not None else ""

    def setItemText(self, index, text):
        """Set a row's display and edit text."""
        self.setItemData(index, str(text), Qt.DisplayRole)

    def itemIcon(self, index):
        """Return a copy of the row's icon."""
        item = self._item(index)
        return QIcon(item.icon) if item is not None else QIcon()

    def setItemIcon(self, index, icon):
        """Set a row's icon."""
        self.setItemData(index, icon, Qt.DecorationRole)

    def itemData(self, index, role=Qt.UserRole):
        """Return the data for the requested item role."""
        if self._external_model is not None:
            return self._model_index(index).data(role)
        item = self._item(index)
        if item is None:
            return None
        if role in (Qt.DisplayRole, Qt.EditRole):
            return item.text
        if role == Qt.DecorationRole:
            return QIcon(item.icon)
        return item.roles.get(role)

    def setItemData(self, index, value, role=Qt.UserRole):
        """Write the supplied role for an existing row."""
        if self._external_model is not None:
            self._external_model.setData(self._model_index(index), value, Qt.EditRole if role == Qt.DisplayRole else role)
            return
        item = self._item(index)
        if item is None:
            return
        old = self._snapshot()
        if role in (Qt.DisplayRole, Qt.EditRole):
            item.text = str(value)
            if index == self._current:
                self._select(index)
        elif role == Qt.DecorationRole:
            item.icon = QIcon(value)
        else:
            item.roles[role] = value
        model = self._combo_model
        if model is not None:
            changed = model.index(index, 0)
            roles = [Qt.DisplayRole, Qt.EditRole] if role in (Qt.DisplayRole, Qt.EditRole) else [role]
            model.dataChanged.emit(changed, changed, roles)
        self._items_changed(old)

    def currentIndex(self):
        """Return the selected row index or -1."""
        return self._current

    def setCurrentIndex(self, index):
        """Select a row programmatically without activation signals."""
        if not 0 <= index < self.count():
            index = -1
        if index == self._current:
            return
        if self._selectable(index) or index == -1:
            old = self._snapshot()
            self._select(index)
            self._notify(old)

    def _select(self, index):
        self._current = index
        if self._external_model is not None:
            self._external_current = _QPersistentModelIndex(self._model_index(index))
        if self._editor is not None:
            self._editor_sync = True
            try:
                self._editor.setText(self.itemText(index))
            finally:
                self._editor_sync = False

    def _notify(self, old):
        index, text = self._snapshot()
        old_index, old_text = old
        if text != old_text and self._editor is not None:
            self.editTextChanged.emit(text)
        if index != old_index:
            self.currentIndexChanged[int].emit(index)
            self.currentIndexChanged[str].emit(text)
        if text != old_text:
            if _Accessible._active:
                _a11y.value(self, text)
            self.currentTextChanged.emit(text)
        self._position_editor()
        self._request_update()

    def currentText(self):
        """Return the inline text or the selected row's display text."""
        return self._editor.text() if self._editor is not None else self.itemText(self._current)

    def setCurrentText(self, text):
        """Set editable text or select an exact matching item."""
        if self._editor is not None:
            self.setEditText(text)
        else:
            index = self.findText(text)
            if index >= 0:
                self.setCurrentIndex(index)

    def currentData(self, role=Qt.UserRole):
        """Return the current item's data for the given role."""
        return self.itemData(self._current, role)

    def findText(self, text, flags=_EXACT):
        """Find the first item whose text matches the requested flags."""
        return self.findData(str(text), Qt.DisplayRole, flags)

    def findData(self, data, role=Qt.UserRole, flags=_EXACT):
        """Find the first item with matching data for the requested role."""
        if not isinstance(data, str):
            return next((i for i in range(self.count()) if self.itemData(i, role) == data), -1)
        mode = int(flags) & 15
        case = bool(flags & Qt.MatchCaseSensitive)
        needle = data if case else data.casefold()
        if mode in (Qt.MatchRegExp, Qt.MatchRegularExpression):
            try:
                pattern = re.compile(data, 0 if case else re.IGNORECASE)
            except re.error:
                return -1

        def matches(value):
            if not isinstance(value, str):
                return False
            if mode in (Qt.MatchRegExp, Qt.MatchRegularExpression):
                return bool(pattern.fullmatch(value))
            haystack = value if case else value.casefold()
            if mode == Qt.MatchContains:
                return needle in haystack
            if mode == Qt.MatchStartsWith:
                return haystack.startswith(needle)
            if mode == Qt.MatchEndsWith:
                return haystack.endswith(needle)
            if mode == Qt.MatchWildcard:
                return fnmatchcase(haystack, needle)
            return haystack == needle

        return next((i for i in range(self.count()) if matches(self.itemData(i, role))), -1)

    def maxVisibleItems(self):
        """Return the popup's maximum row count."""
        return self._visible_items

    def setMaxVisibleItems(self, maxItems):
        """Cap the number of visible popup rows."""
        self._visible_items = max(1, int(maxItems))
        self.hidePopup()

    def maxCount(self):
        """Return the maximum number of stored rows."""
        return self._max_count

    def setMaxCount(self, maxItems):
        """Limit the number of rows and trim any items past the bound."""
        self._max_count = max(0, int(maxItems))
        if self.count() > self._max_count:
            self._remove_items(self._max_count, self.count() - self._max_count)

    def insertPolicy(self):
        """Return the policy for committing newly typed text."""
        return self._insert_policy

    def setInsertPolicy(self, policy):
        """Set the placement policy for newly entered text."""
        self._insert_policy = self.InsertPolicy(policy)

    def duplicatesEnabled(self):
        """Return whether user entry may insert duplicate item text."""
        return self._duplicates

    def setDuplicatesEnabled(self, enable):
        """Allow or prevent duplicates inserted through the editor."""
        self._duplicates = bool(enable)

    def sizeAdjustPolicy(self):
        """Return the width adjustment policy."""
        return self._size_policy_combo

    def setSizeAdjustPolicy(self, policy):
        """Choose when the preferred width is recalculated."""
        self._size_policy_combo = self.SizeAdjustPolicy(policy)
        self._cached_width = None
        self.updateGeometry()

    def minimumContentsLength(self):
        """Return the minimum number of character advances reserved."""
        return self._minimum_contents

    def setMinimumContentsLength(self, characters):
        """Set the minimum text content width in approximate characters."""
        self._minimum_contents = max(0, int(characters))
        self._cached_width = None
        self.updateGeometry()

    def iconSize(self):
        """Return the requested icon size for items and the popup."""
        if self._icon_size is not None:
            return QSize(self._icon_size)
        size = self.style().pixelMetric(QStyle.PM_SmallIconSize, widget=self)
        return QSize(size, size)

    def setIconSize(self, size):
        """Set the size allocated to item icons."""
        self._icon_size = QSize(size) if size.isValid() else None
        self._cached_width = None
        self._position_editor()
        self.updateGeometry()
        self._request_update()

    def hasFrame(self):
        """Return whether combo chrome is drawn."""
        return self._combo_frame

    def setFrame(self, frame):
        """Show or hide the combo chrome."""
        self._combo_frame = bool(frame)
        self._request_update()

    def isEditable(self):
        """Return whether this combo accepts free-form text."""
        return self._editor is not None

    def setEditable(self, editable):
        """Create or remove the inline editor."""
        if editable and self._editor is None:
            self.setLineEdit(QLineEdit(self))
        elif not editable and self._editor is not None:
            old = self._snapshot()
            refocus = self.hasFocus()
            self._retire_editor()
            if refocus:
                self.setFocus()
            self._notify(old)
            self.updateGeometry()

    def lineEdit(self):
        """Return the inline editor when editable."""
        return self._editor

    def _retire_editor(self):
        editor = self._editor
        self.setFocusProxy(None)
        editor.removeEventFilter(self)
        editor.textChanged.disconnect(self._edit_changed)
        editor.setCompleter(None)
        if self._default_completer is not None:
            self._default_completer.deleteLater()
            self._default_completer = None
        self._editor = None
        editor.hide()
        editor.deleteLater()

    def setLineEdit(self, editor):
        """Adopt an editor and make the combo editable."""
        if not isinstance(editor, QLineEdit):
            raise TypeError("setLineEdit expects a QLineEdit")
        if editor is self._editor:
            return
        old = self._snapshot()
        refocus = self.hasFocus()
        if self._editor is not None:
            self._retire_editor()
        self._editor = editor
        editor._embedded = True
        editor.setPlaceholderText(self._placeholder_text)
        QLineEdit.setFrame(editor, False)
        editor.setParent(self)
        self._select(self._current)
        editor.textChanged.connect(self._edit_changed)
        editor.installEventFilter(self)
        if editor.completer() is None:
            from .completer import QCompleter

            self._default_completer = QCompleter([], editor)
            self._default_completer.setCompletionMode(QCompleter.InlineCompletion)
            self._default_completer.setCaseSensitivity(Qt.CaseInsensitive)
            self._refresh_completions()
            self.setCompleter(self._default_completer)
        else:
            self.setCompleter(editor.completer())
        self.setFocusProxy(editor)
        self._position_editor()
        editor.show()
        if refocus:
            editor.setFocus()
        self._notify(old)
        self.updateGeometry()

    def completer(self):
        """Return the completer of an editable combo."""
        return self._editor.completer() if self._editor is not None else None

    def setCompleter(self, completer):
        """Set the completer used by the inline editor."""
        if self._editor is None:
            return
        previous = self._editor.completer()
        if previous is not None:
            try:
                previous.activated[str].disconnect(self._completion_activated)
            except TypeError:
                pass
        self._editor.setCompleter(completer)
        if completer is not None:
            completer.activated[str].connect(self._completion_activated)

    def _refresh_completions(self):
        if self._default_completer is not None:
            self._default_completer.model().setStringList(item.text for item in self._combo_items if not item.separator)

    def _completion_activated(self, text):
        index = self.findText(text, Qt.MatchFixedString)
        if index >= 0:
            self._activate(index)

    def setValidator(self, validator):
        """Install a validator on the editable field."""
        if self._editor is not None:
            self._editor.setValidator(validator)

    def validator(self):
        """Return the editable field's validator."""
        return self._editor.validator() if self._editor is not None else None

    def setEditText(self, text):
        """Set the inline text without altering the selected row."""
        if self._editor is not None:
            self._editor.setText(str(text))

    def clearEditText(self):
        """Clear the inline text without altering the selected row."""
        self.setEditText("")

    def _edit_changed(self, text):
        if not self._editor_sync:
            self.editTextChanged.emit(text)
            self.currentTextChanged.emit(text)
            self._request_update()

    def _commit_edit(self):
        text = self.currentText()
        if not text:
            return
        current = self._current
        duplicate = self.findText(text)
        if not self._duplicates and self._selectable(duplicate):
            self._activate(duplicate)
            return
        policy = self._insert_policy
        if policy == self.NoInsert:
            return
        if policy == self.InsertAtCurrent and self._selectable(current):
            self.setItemText(current, text)
            self._activate(current)
            return
        if policy == self.InsertAlphabetically:
            index = next((i for i, item in enumerate(self._combo_items)
                          if not item.separator and item.text.casefold() > text.casefold()), self.count())
        else:
            index = {
                self.InsertAtTop: 0, self.InsertAtCurrent: 0, self.InsertAtBottom: self.count(),
                self.InsertAfterCurrent: current + 1, self.InsertBeforeCurrent: max(0, current),
            }[policy]
        if index < self._max_count:
            self.insertItem(index, text)
            self._activate(index)

    def _neighbor(self, index, direction):
        increment = 1 if direction > 0 else -1
        while 0 <= index < self.count():
            if self._selectable(index):
                return index
            index += increment
        return -1

    def _activate(self, index):
        old = self._snapshot()
        if index != self._current or self.currentText() != self.itemText(index):
            self._select(index)
            self._notify(old)
        text = self.itemText(index)
        self.activated[int].emit(index)
        self.activated[str].emit(text)
        self.textActivated.emit(text)

    def _reset_search(self):
        self._search = ""
        self._search_time = float("-inf")

    def _type_ahead(self, characters, index):
        stamp = self._kestrel_app._clock()
        characters = characters.casefold()
        if stamp - self._search_time > self._kestrel_app.keyboardInputInterval() / 1000:
            self._search = ""
        self._search_time = stamp
        search = self._search + characters
        if self._search == characters:
            search = characters
        start = index if len(search) > len(characters) else index + 1
        for offset in range(self.count()):
            row = (start + offset) % self.count()
            if self._selectable(row) and self.itemText(row).casefold().startswith(search):
                self._search = search
                return row
        self._search = search
        return -1

    def showPopup(self):
        """Show the drop-down positioned near the current item."""
        if not self.count() or not self.isVisible() or not self.isEnabled():
            return
        if self._popup is None:
            self._popup = ComboPopup(self)
        if self._popup.isVisible():
            return
        self._reset_search()
        self._popup.open()
        if _Accessible._active:
            _a11y.state(self, expanded=True, collapsed=True)
        self._request_update()

    def hidePopup(self):
        """Close the drop-down and restore the combo's focus."""
        if self._popup is not None and self._popup.isVisible():
            self._popup.hide()

    def _popup_closed(self):
        if _Accessible._active:
            _a11y.state(self, expanded=True, collapsed=True)
        self._reset_search()
        self._request_update()

    def _open_key(self, event):
        return (event.key() == Qt.Key_F4 or event.key() == Qt.Key_Down and event.modifiers() & Qt.AltModifier
                or event.key() == Qt.Key_Space and not self.isEditable())

    def _handle_key(self, event, *, override=False):
        if self._open_key(event):
            if not override:
                self.showPopup()
        elif event.key() in (Qt.Key_Up, Qt.Key_Down):
            if not override:
                self._reset_search()
                self._navigate(1 if event.key() == Qt.Key_Down else -1)
        elif not self.isEditable() and printable(event):
            if not override:
                row = self._type_ahead(event.text(), self._current)
                if row >= 0:
                    self._activate(row)
        else:
            return False
        event.accept()
        return True

    def _navigate(self, direction):
        start = self._current + direction
        if self._current < 0:
            start = 0 if direction > 0 else self.count() - 1
        row = self._neighbor(start, direction)
        if row >= 0:
            self._activate(row)

    def event(self, event):
        """Reserve combo keys before shortcut dispatch and update dynamic styling."""
        if event.type() == QEvent.ShortcutOverride and self._handle_key(event, override=True):
            return True
        if event.type() == QEvent.DynamicPropertyChange:
            self._request_update()
        return super().event(event)

    def eventFilter(self, watched, event):
        """Handle combo navigation and commits originating in the editor."""
        if watched is self._editor:
            kind = event.type()
            if kind in (QEvent.KeyPress, QEvent.ShortcutOverride):
                if self._handle_key(event, override=kind == QEvent.ShortcutOverride):
                    return True
                if kind == QEvent.KeyPress and event.key() in (Qt.Key_Enter, Qt.Key_Return):
                    if watched._finish(True) and self._editor is watched:
                        self._commit_edit()
                    event.accept()
                    return True
            if kind in (QEvent.FocusIn, QEvent.FocusOut, QEvent.Enter, QEvent.Leave, QEvent.DynamicPropertyChange):
                self._request_update()
        return False

    def keyPressEvent(self, event):
        """Handle closed-combo navigation and type-ahead."""
        if not self._handle_key(event):
            event.ignore()

    def mousePressEvent(self, event):
        """Open the drop-down on a left press in the combo chrome."""
        if event.button() == Qt.LeftButton:
            self.showPopup()
            event.accept()
        else:
            event.ignore()

    def mouseDoubleClickEvent(self, event):
        """Treat a double click on the chrome as a popup request."""
        self.mousePressEvent(event)

    def wheelEvent(self, event):
        """Select the adjacent item for each wheel notch."""
        delta = event.angleDelta().y()
        if not delta:
            event.ignore()
            return
        self._wheel_delta += delta
        steps = int(self._wheel_delta / 120)
        self._wheel_delta -= steps * 120
        for _ in range(abs(steps)):
            self._navigate(-1 if steps > 0 else 1)
        event.accept()

    def _position_editor(self):
        if self._editor is not None:
            field = self.style().subControlRect(QStyle.CC_ComboBox, self._style_option(),
                                                QStyle.SC_ComboBoxEditField, self)
            self._editor.setGeometry(field)
            # In an editable combo the selected item's icon sits beside the field.
            margin = 0 if self.itemIcon(self._current).isNull() else self.iconSize().width() + 6
            if self.layoutDirection() == Qt.RightToLeft:
                self._editor.setContentsMargins(0, 0, margin, 0)
            else:
                self._editor.setContentsMargins(margin, 0, 0, 0)

    def resizeEvent(self, event):
        """Resize the inline editor with the control."""
        self._position_editor()

    def showEvent(self, event):
        """Cache the first-show width when requested."""
        if self._size_policy_combo == self.AdjustToContentsOnFirstShow and self._cached_width is None:
            self._cached_width = self.sizeHint().width()

    def hideEvent(self, event):
        """Hide an open drop-down when its combo hides."""
        self.hidePopup()

    def changeEvent(self, event):
        """Refresh geometry and paint state after widget changes."""
        if event.type() in (QEvent.LayoutDirectionChange, QEvent.StyleChange, QEvent.FontChange):
            self._cached_width = None
            self._position_editor()
            self.updateGeometry()
        if not self.isEnabled():
            self.hidePopup()
        self._request_update()

    def initStyleOption(self, option):
        """Populate a combo style option from the current item and editor."""
        option.initFrom(self)
        option.frame = self._combo_frame
        option.editable = self.isEditable()
        option.currentText = self.currentText() if self._current >= 0 else self._placeholder_text
        if self._current < 0 and self._placeholder_text:
            from kestrelui.gui import QPalette

            option.palette.setBrush(QPalette.ButtonText, option.palette.brush(QPalette.PlaceholderText))
        option.currentIcon = self.itemIcon(self._current)
        option.iconSize = self.iconSize()
        option.popupOpen = self._popup is not None and self._popup.isVisible()
        if option.popupOpen:
            option.popupRect = self._popup.geometry()
            option.popupRect.moveTopLeft(self.mapFromGlobal(option.popupRect.topLeft()))
        option.invalid = bool(self.property("invalid"))
        if self._editor is not None:
            option.invalid |= bool(self._editor.property("invalid") or self._editor._invalid)
            if self._editor.isReadOnly():
                option.state |= QStyle.State_ReadOnly

    def _style_option(self):
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        return option

    @property
    def _focus_ring_for_text_input(self):
        return self.isEditable()

    _focus_ring_option = _style_option

    def paintEvent(self, event):
        """Draw the current item and popup arrow using the combo style."""
        with QPainter(self) as painter:
            self.style().drawComplexControl(QStyle.CC_ComboBox, self._style_option(), painter, self)

    def minimumSizeHint(self):
        """Return a compact size for the arrow and minimum text width."""
        metrics = self.fontMetrics()
        minimum = metrics.horizontalAdvance("M" * self._minimum_contents)
        return QSize(max(54, minimum + ARROW_WIDTH + 16), max(CONTROL_HEIGHT, metrics.height() + 10))

    def sizeHint(self):
        """Return the preferred size following the configured width policy."""
        hint = self.minimumSizeHint()
        if self._cached_width is not None:
            return QSize(max(hint.width(), self._cached_width), hint.height())
        width = max(90, hint.width())
        if self._size_policy_combo == self.AdjustToMinimumContentsLengthWithIcon:
            width += self.iconSize().width() + 6
        elif self._size_policy_combo != self.AdjustToMinimumContentsLength:
            metrics = self.fontMetrics()
            icon = self.iconSize().width() + 6
            content = max((metrics.horizontalAdvance(item.text) + (0 if item.icon.isNull() else icon)
                           for item in self._combo_items), default=0)
            width = max(width, content + ARROW_WIDTH + 16)
        return QSize(width, max(hint.height(), self.iconSize().height() + 8))
