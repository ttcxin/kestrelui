"""Track the color transition amounts used by Kite controls."""

from weakref import WeakKeyDictionary

from kiteui.core import QEasingCurve, QEvent, QObject, QPropertyAnimation, Property, Qt, delete


class _Transitions(QObject):
    def __init__(self, widget):
        super().__init__(widget)
        self._hover = float(widget.underMouse())
        self._press = 0.0
        self._animations = {}

    @Property(float)
    def hover(self):
        return self._hover

    @hover.setter
    def hover(self, amount):
        self._hover = amount
        self.parent().update()

    @Property(float)
    def press(self):
        return self._press

    @press.setter
    def press(self, amount):
        self._press = amount
        self.parent().update()

    def _change(self, name, end):
        if not self.parent()._app.isEffectEnabled(Qt.UI_General):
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
        elif kind == QEvent.Hide or (kind == QEvent.EnabledChange and not widget.isEnabled()):
            self._change("press", 0.0)
            self._change("hover", 0.0)
        return False


def polish(style, target):
    """Attach one motion observer to a widget."""
    from ...widget import QWidget
    if isinstance(target, QWidget):
        states = getattr(style, "_motion_states", None)
        if states is None:
            states = style._motion_states = WeakKeyDictionary()
        if target not in states:
            state = _Transitions(target)
            target.installEventFilter(state)
            states[target] = state


def unpolish(style, target):
    """Detach the motion observer if the style had installed one."""
    states = getattr(style, "_motion_states", None)
    state = states.pop(target, None) if isinstance(target, QObject) and states is not None else None
    if state is not None and not state._deleted:
        target.removeEventFilter(state)
        delete(state)


def progress(style, widget, name):
    """Return the current value of one style transition."""
    states = getattr(style, "_motion_states", None)
    state = states.get(widget) if states is not None else None
    return getattr(state, name) if state is not None else 0.0
