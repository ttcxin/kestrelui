"""Event translation for widget mutation paths."""

from weakref import ref

from kestrelui.core import QEvent, QTimer, Qt
from kestrelui.gui.accessible import (
    QAccessible as A, QAccessibleEvent, QAccessibleStateChangeEvent, QAccessibleTableModelChangeEvent,
    QAccessibleTextInsertEvent, QAccessibleTextRemoveEvent, QAccessibleTextUpdateEvent,
    QAccessibleValueChangeEvent,
)


def event(widget, kind):
    A.updateAccessibility(QAccessibleEvent(widget, kind))


def state(widget, **flags):
    A.updateAccessibility(QAccessibleStateChangeEvent(widget, A.State(**flags)))


def value(widget, new):
    A.updateAccessibility(QAccessibleValueChangeEvent(widget, new))


def created_later(widget):
    pointer = ref(widget)

    def publish():
        widget = pointer()
        if widget is not None and not widget._deleted and A.isActive():
            created(widget)

    QTimer.singleShot(0, publish)


def created(widget):
    if not getattr(widget, "_a11y_created", False):
        widget._a11y_created = True
        event(widget, A.ObjectCreated)


_WIDGET_EVENTS = {
    QEvent.Show: A.ObjectShow, QEvent.Hide: A.ObjectHide, QEvent.ParentChange: A.ParentChanged,
    QEvent.WindowTitleChange: A.NameChanged, QEvent.ToolTipChange: A.NameChanged,
}


def widget_event(widget, kind):
    if kind == QEvent.FocusIn:
        state(widget, focused=True)
        event(widget, A.Focus)
    elif kind == QEvent.FocusOut:
        state(widget, focused=True)
    elif kind == QEvent.EnabledChange:
        state(widget, disabled=True)
    elif kind in _WIDGET_EVENTS:
        if kind == QEvent.Show:
            created(widget)
        event(widget, _WIDGET_EVENTS[kind])


def window_visibility(window, showing):
    from .dialog import QDialog
    from .menu import QMenu

    if isinstance(window, QMenu) and window.windowType() == Qt.Popup:
        event(window, A.PopupMenuStart if showing else A.PopupMenuEnd)
    elif isinstance(window, QDialog):
        event(window, A.DialogStart if showing else A.DialogEnd)


def text_change(widget, offset, removed, inserted, cursor=None):
    if removed == inserted:
        return
    if not removed:
        change = QAccessibleTextInsertEvent(widget, offset, inserted)
    elif not inserted:
        change = QAccessibleTextRemoveEvent(widget, offset, removed)
    else:
        change = QAccessibleTextUpdateEvent(widget, offset, removed, inserted)
    if cursor is not None:
        change.setCursorPosition(cursor)
    A.updateAccessibility(change)


def text_diff(widget, old, new, cursor=None, start=None):
    if old == new:
        return
    if start is None:
        start = 0
        while start < min(len(old), len(new)) and old[start] == new[start]:
            start += 1
    end_old, end_new = len(old), len(new)
    while end_old > start and end_new > start and old[end_old - 1] == new[end_new - 1]:
        end_old -= 1
        end_new -= 1
    text_change(widget, start, old[start:end_old], new[start:end_new], cursor)


def table_event(view, kind, first=None, last=None, *, axis=None):
    change = QAccessibleTableModelChangeEvent(view, kind)
    if axis == "rows":
        change.setFirstRow(first)
        change.setLastRow(last)
    elif axis == "columns":
        change.setFirstColumn(first)
        change.setLastColumn(last)
    elif first is not None:
        change.setFirstRow(first.row())
        change.setLastRow(last.row())
        change.setFirstColumn(first.column())
        change.setLastColumn(last.column())
    A.updateAccessibility(change)
