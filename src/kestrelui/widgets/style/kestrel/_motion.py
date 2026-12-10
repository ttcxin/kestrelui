"""Track the color transition amounts used by Kestrel controls."""

from weakref import WeakKeyDictionary

from kestrelui.core import QEasingCurve, QEvent, QObject, QPropertyAnimation, Property, Qt, delete
from kestrelui.core import animation as _animation


class _Transitions(QObject):
    def __init__(self, widget, repaint):
        super().__init__(widget)
        self._hover = float(type(widget).underMouse(widget))
        self._press = 0.0
        self._animations = {}
        self._repaint = repaint

    @Property(float)
    def hover(self):
        return self._hover

    @hover.setter
    def hover(self, amount):
        self._hover = amount
        if self._repaint:
            type(self).parent(self)._request_update()

    @Property(float)
    def press(self):
        return self._press

    @press.setter
    def press(self, amount):
        self._press = amount
        if self._repaint:
            type(self).parent(self)._request_update()

    def _change(self, name, end):
        if (not self._repaint or not _animation._animations_enabled
                or not type(self).parent(self)._kestrel_app.isEffectEnabled(Qt.UI_General)):
            if getattr(self, name) != end:
                setattr(self, name, end)
            return
        animation = self._animations.get(name)
        if animation is None:
            if getattr(self, name) == end:
                return
            animation = QPropertyAnimation(self, name, self)
            animation.setDuration(120)
            animation.setEasingCurve(QEasingCurve.OutCubic)
            self._animations[name] = animation
        animation.stop()
        if getattr(self, name) != end:
            animation.setStartValue(getattr(self, name))
            animation.setEndValue(end)
            animation.start()

    def eventFilter(self, widget, event):
        """Observe interaction without consuming the widget's events."""
        kind = event.type()
        if kind == QEvent.Enter:
            self._change("hover", 1.0)
        elif kind == QEvent.Leave:
            self._change("hover", 0.0)
        elif kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) and event.button() == Qt.LeftButton:
            self._change("press", 1.0)
        elif kind in (QEvent.MouseButtonRelease, QEvent.UngrabMouse):
            self._change("press", 0.0)
        elif kind == QEvent.Hide or (kind == QEvent.EnabledChange and not type(widget).isEnabled(widget)):
            self._change("press", 0.0)
            self._change("hover", 0.0)
        return False


def polish(style, target):
    """Attach one motion observer to a widget."""
    from ...widget import QWidget
    from . import KestrelStyle
    if isinstance(target, QWidget):
        states = getattr(style, "_motion_states", None)
        if states is None:
            states = style._motion_states = WeakKeyDictionary()
        if target not in states:
            state = _Transitions(target, repaint=type(target) is not QWidget or type(style) is not KestrelStyle)
            type(target).installEventFilter(target, state)
            states[target] = state


def unpolish(style, target):
    """Detach the motion observer if the style had installed one."""
    states = getattr(style, "_motion_states", None)
    state = states.pop(target, None) if isinstance(target, QObject) and states is not None else None
    if state is not None and not state._deleted:
        type(target).removeEventFilter(target, state)
        delete(state)


def progress(style, widget, name):
    """Return the current value of one style transition."""
    states = getattr(style, "_motion_states", None)
    state = states.get(widget) if states is not None else None
    return getattr(state, name) if state is not None else 0.0
