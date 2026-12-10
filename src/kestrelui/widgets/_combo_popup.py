"""Virtualized, keyboard-accessible combo popup."""

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEasingCurve, QEvent, QRect, Qt, QVariantAnimation
from kestrelui.gui import QPainter

from ._lineedit_keys import printable
from .style import QStyle, QStyleOption, QStyleOptionViewItem
from .style.kestrel._combo import POPUP_PADDING, POPUP_PANEL, ROW_HEIGHT
from .widget import QWidget


class ComboPopup(QWidget):
    """Paint and hit-test the visible slice of a combo's items."""

    _qss_class_name = "QListView"
    _qss_type_aliases = ("QAbstractItemView",)
    _qss_background_mode = "auto"

    def __init__(self, combo):
        super().__init__(combo, Qt.Popup | Qt.FramelessWindowHint)
        self._combo = combo
        self._top = self._rows = 0
        self._highlight = -1
        self._pressed = -1
        self._wheel_delta = 0
        self._final_y = 0
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(100)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.valueChanged.connect(self._animate)
        type(self).setFocusPolicy(self, Qt.StrongFocus)
        type(self).setMouseTracking(self, True)

    def open(self):
        """Position the popup near the current row and show it."""
        combo = self._combo
        screen = combo.screen().availableGeometry()
        origin = combo.mapToGlobal(combo.rect().topLeft())
        top, right, bottom, left = self._popup_insets()
        row_height = self._row_height()
        popup_mode = combo.style().styleHint(QStyle.SH_ComboBox_Popup, None, combo)
        self._rows = min(combo.count(), max(1, combo.maxVisibleItems()),
                         max(1, (screen.height() - top - bottom) // row_height))
        row = max(0, combo.currentIndex())
        top_limit = combo.count() - self._rows
        self._top = min(max(0, row - self._rows // 2), top_limit)
        self._highlight = combo.currentIndex()
        self._pressed = -1
        self._wheel_delta = 0
        width = min(screen.width(), max(combo.width(), 80))
        height = min(screen.height(), self._rows * row_height + top + bottom)
        x = origin.x() if combo.layoutDirection() == Qt.LeftToRight else origin.x() + combo.width() - width
        x = min(max(x, screen.left()), screen.right() + 1 - width)
        row_origin = origin.y() + (combo.height() - row_height) // 2 - top
        max_y = screen.bottom() + 1 - height
        min_slot = max(0, row - top_limit, (row_origin - max_y + row_height - 1) // row_height)
        max_slot = min(self._rows - 1, row, (row_origin - screen.top()) // row_height)
        if popup_mode and min_slot <= max_slot:
            slot = min(max(row - self._top, min_slot), max_slot)
            self._top = row - slot
            y = row_origin - slot * row_height
        else:
            below = origin.y() + combo.height()
            above = origin.y() - height
            if below + height <= screen.bottom() + 1:
                y = below
            elif above >= screen.top():
                y = above
            else:
                ideal_y = row_origin - (row - self._top) * row_height
                y = min(max(ideal_y, screen.top()), max_y)
        self._final_y = y
        type(self).setGeometry(self, x, y, width, height)
        animate = self._kestrel_app.isEffectEnabled(Qt.UI_General)
        if animate:
            self._animate(0.0)
        type(self).show(self)
        if animate:
            self._fade.start()

    def _animate(self, fraction):
        type(self).setWindowOpacity(self, fraction)
        type(self).move(self, type(self).x(self), max(type(self).screen(self).availableGeometry().top(),
                                self._final_y - round(4 * (1 - fraction))))

    def hideEvent(self, event):
        """Restore normal opacity and clear the owner's popup state."""
        self._fade.stop()
        type(self).setWindowOpacity(self, 1.0)
        self._combo._popup_closed()

    def _index_at(self, point):
        top, right, bottom, left = self._popup_insets()
        if not type(self).rect(self).adjusted(left, top, -right, -bottom).contains(point):
            return -1
        row = self._top + (point.y() - top) // self._row_height()
        return row if row < self._top + self._rows and self._combo._selectable(row) else -1

    def _highlight_row(self, row):
        if row < 0:
            return
        if row < self._top:
            self._top = row
        elif row >= self._top + self._rows:
            self._top = row - self._rows + 1
        if row != self._highlight:
            self._highlight = row
            self._combo.highlighted[int].emit(row)
            text = self._combo.itemText(row)
            self._combo.highlighted[str].emit(text)
            _signal(self._combo, "textHighlighted").emit(text)
        self._request_update()

    def event(self, event):
        """Keep popup navigation keys ahead of application shortcuts."""
        if event.type() == QEvent.ShortcutOverride and (event.key() in _KEYS or printable(event)):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        """Move the highlight, commit a row, close, or search by typing."""
        key = event.key()
        if key == Qt.Key_Escape:
            type(self).hide(self)
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            row = self._highlight
            type(self).hide(self)
            if self._combo._selectable(row):
                self._combo._activate(row)
        elif key in _STEPS:
            delta = _STEPS[key]
            steps = self._rows if abs(delta) == 2 else 1
            row = self._highlight
            for _ in range(steps):
                next_row = self._combo._neighbor(row + (1 if delta > 0 else -1), delta)
                if next_row < 0:
                    break
                row = next_row
            self._highlight_row(row)
        elif key in (Qt.Key_Home, Qt.Key_End):
            forward = key == Qt.Key_Home
            self._highlight_row(self._combo._neighbor(0 if forward else self._combo.count() - 1,
                                                       1 if forward else -1))
        elif printable(event):
            self._highlight_row(self._combo._type_ahead(event.text(), self._highlight))
        else:
            event.ignore()
            return
        event.accept()

    def mouseMoveEvent(self, event):
        """Highlight the item under the pointer."""
        self._highlight_row(self._index_at(event.pos()))
        event.accept()

    def mousePressEvent(self, event):
        """Record the row pressed with the left mouse button."""
        if event.button() == Qt.LeftButton:
            self._pressed = self._index_at(event.pos())
            self._highlight_row(self._pressed)
            event.accept()
        else:
            event.ignore()

    def mouseDoubleClickEvent(self, event):
        """Apply the same selection rule to each press."""
        _virtual(self, "mousePressEvent")(event)

    def mouseReleaseEvent(self, event):
        """Activate a row when the left press ends on the same item."""
        if event.button() != Qt.LeftButton:
            event.ignore()
            return
        row = self._index_at(event.pos())
        if row >= 0 and row == self._pressed:
            type(self).hide(self)
            self._combo._activate(row)
        self._pressed = -1
        event.accept()

    def wheelEvent(self, event):
        """Scroll visible rows by whole wheel notches."""
        self._wheel_delta += event.angleDelta().y()
        steps = int(self._wheel_delta / 120)
        self._wheel_delta -= steps * 120
        if steps:
            self._top = max(0, min(self._combo.count() - self._rows, self._top - steps * 3))
            self._request_update()
        event.accept()

    def paintEvent(self, event):
        """Draw the popup and its visible rows through the style registry."""
        option = QStyleOption()
        option.initFrom(self)
        with QPainter(self) as painter:
            type(self).style(self).drawPrimitive(POPUP_PANEL, option, painter, self)

    def _paint_item_delegate(self, painter, row_rect, row, selected):
        combo = self._combo
        view = combo._item_view
        if view is None:
            return False
        index = combo._model_index(row)
        delegate = view.itemDelegate(index)
        if delegate is None or delegate is combo._default_item_delegate:
            return False
        option = QStyleOptionViewItem()
        option.initFrom(self)
        option.widget = view
        option.rect = row_rect
        option.decorationSize = combo.iconSize()
        if selected:
            option.state |= QStyle.State_Selected
        if not combo._selectable(row):
            option.state &= ~QStyle.State_Enabled
        painter.save()
        try:
            painter.setClipRect(row_rect, operation=Qt.IntersectClip)
            delegate.paint(painter, option, index)
        finally:
            painter.restore()
        return True

    def _popup_insets(self):
        rule = self._qss_rule()
        return rule.metrics(self).insets if rule.box else (POPUP_PADDING,) * 4

    def _row_height(self):
        rule = self._qss_rule("item")
        return rule.metrics(self).length("height", ROW_HEIGHT) or ROW_HEIGHT

    def _row_rect(self, row):
        top, right, _, left = self._popup_insets()
        height = self._row_height()
        return QRect(left, top + (row - self._top) * height,
                     max(0, type(self).width(self) - left - right), height)


_STEPS = {Qt.Key_Up: -1, Qt.Key_Down: 1, Qt.Key_PageUp: -2, Qt.Key_PageDown: 2}
_KEYS = (*_STEPS, Qt.Key_Home, Qt.Key_End, Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space)
