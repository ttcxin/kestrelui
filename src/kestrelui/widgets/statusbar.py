"""Transient messages and persistent indicators at the foot of a window."""

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QRect, QSize, Qt, QTimer, Signal
from kestrelui.gui import QPainter

from .sizegrip import QSizeGrip
from .style import QStyle, QStyleOption
from .style.kestrel._mainwindow import STATUS_PANEL
from .widget import QWidget


class QStatusBar(QWidget):
    """Display temporary messages alongside optional permanent widgets."""

    _qss_background_mode = "auto"

    messageChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._message = ""
        self._timer = QTimer(self)
        type(self._timer).setSingleShot(self._timer, True)
        _signal(self._timer, "timeout").connect(_class_method(self, "clearMessage"))
        self._items = []
        self._grip = QSizeGrip(self)
        self._message_rect = QRect()

    def showMessage(self, text, timeout=0):
        """Show a message and optionally clear it after a delay in milliseconds."""
        self._timer.stop()
        text = str(text)
        if text and timeout > 0:
            self._timer.start(timeout)
        if text != self._message:
            self._message = text
            self._arrange()
            self._request_update()
            _signal(self, "messageChanged").emit(text)

    def clearMessage(self):
        """Clear the temporary message and reveal the normal items."""
        type(self).showMessage(self, "")

    def currentMessage(self):
        """Return the currently displayed temporary message."""
        return self._message

    def addWidget(self, widget, stretch=0):
        """Append a normal indicator before permanent indicators."""
        type(self).insertWidget(self, self._normal_count(), widget, stretch)

    def addPermanentWidget(self, widget, stretch=0):
        """Append an indicator that remains visible during messages."""
        type(self).insertPermanentWidget(self, len(self._items), widget, stretch)

    def _normal_count(self):
        return sum(not item[2] for item in self._items)

    def insertWidget(self, index, widget, stretch=0):
        """Insert a normal indicator and return its actual index."""
        return self._insert(index, widget, stretch, False)

    def insertPermanentWidget(self, index, widget, stretch=0):
        """Insert a permanent indicator and return its actual index."""
        return self._insert(index, widget, stretch, True)

    def _insert(self, index, widget, stretch, permanent):
        self._items = [item for item in self._items if item[0] is not widget]
        normal = self._normal_count()
        if not ((normal if permanent else 0) <= index <= (len(self._items) if permanent else normal)):
            index = len(self._items) if permanent else normal
        self._items.insert(index, (widget, max(0, int(stretch)), permanent))
        widget.setParent(self)
        self._arrange()
        type(self).updateGeometry(self)
        return index

    def removeWidget(self, widget):
        """Hide and cease managing an indicator."""
        if any(item[0] is widget for item in self._items):
            self._items = [item for item in self._items if item[0] is not widget]
            widget.hide()
            self._arrange()
            type(self).updateGeometry(self)

    def isSizeGripEnabled(self):
        """Return whether the lower-corner resize grip is enabled."""
        return not type(self._grip).isHidden(self._grip)

    def setSizeGripEnabled(self, enabled):
        """Show or hide the lower-corner resize grip."""
        self._grip.setVisible(enabled)
        self._arrange()
        type(self).updateGeometry(self)

    def sizeHint(self):
        """Return the preferred status strip dimensions."""
        heights = [widget.sizeHint().expandedTo(widget.minimumSize()).height() + 2 for widget, _, _ in self._items]
        return self._qss_size(QSize(160, max([26, *heights])), add=True)

    def minimumSizeHint(self):
        """Return the minimum strip height."""
        return self._qss_size(QSize(0, _virtual(self, "sizeHint")().height()))

    def _arrange(self):
        grip = 24 if type(self).isSizeGripEnabled(self) else 0
        area = type(self).contentsRect(self) if self._qss_context is not None else type(self).rect(self)
        width, height = area.width(), area.height()
        limit = max(0, width - grip - 4)
        self._put(self._grip, QRect(max(0, width - grip), height - 24, grip, 24), area)
        active = []
        for widget, stretch, permanent in self._items:
            show = permanent or not self._message
            if widget.isHidden() == show:
                widget.setVisible(show)
            if show:
                hint = widget.sizeHint().expandedTo(widget.minimumSize())
                active.append((widget, stretch, permanent, max(0, hint.width()), max(0, hint.height())))
        surplus = max(0, limit - 8 - sum(length + 4 for _, _, _, length, _ in active))
        weight = sum(stretch for _, stretch, _, _, _ in active)
        trailing = limit
        for widget, stretch, permanent, length, child_height in reversed(active):
            if permanent:
                length += surplus * stretch // weight if weight else 0
                length = min(length, max(0, trailing - 4))
                trailing -= length
                self._put(widget, QRect(trailing, max(1, (height - child_height) // 2), length, child_height), area)
                trailing -= 4
        x = 8
        for widget, stretch, permanent, length, child_height in active:
            if not permanent:
                length += surplus * stretch // weight if weight else 0
                length = min(length, max(0, trailing - x))
                self._put(widget, QRect(x, max(1, (height - child_height) // 2), length, child_height), area)
                x += length + 4
        message = QRect(8, 1, max(0, trailing - 8), max(0, height - 1)).translated(area.topLeft())
        self._message_rect = QStyle.visualRect(type(self).layoutDirection(self), area, message)

    def _put(self, widget, rect, area):
        type(widget).setGeometry(widget, QStyle.visualRect(type(self).layoutDirection(self), area, rect.translated(area.topLeft())))

    def resizeEvent(self, event):
        """Fit the grip, indicators, and message to the new width."""
        self._arrange()

    def event(self, event):
        """Display status-tip events delivered directly to this bar."""
        if event.type() == QEvent.StatusTip:
            type(self).showMessage(self, event.tip())
            event.accept()
            return True
        result = super().event(event)
        if event.type() == QEvent.StyleChange and hasattr(self, "_grip"):
            self._arrange()
        return result

    def paintEvent(self, event):
        """Draw the strip, top divider, and optional message."""
        option = QStyleOption()
        option.initFrom(self)
        with QPainter(self) as painter:
            _virtual(type(self).style(self), "drawPrimitive")(STATUS_PANEL, option, painter, self)
