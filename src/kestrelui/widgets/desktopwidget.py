"""Legacy widget API for querying desktop screens."""

from kestrelui.core._dispatch import _signal
from kestrelui.core import QPoint, QRect, Signal

from .widget import QWidget


class QDesktopWidget(QWidget):
    """Expose the application's screen geometry through the legacy widget API."""

    resized = Signal(int)
    workAreaResized = Signal(int)
    screenCountChanged = Signal(int)
    primaryScreenChanged = Signal()

    def __init__(self):
        super().__init__()
        self._screen_widgets = {}
        self._screen_state = self._snapshot()

    def _snapshot(self):
        return [(screen, type(screen).geometry(screen), type(screen).availableGeometry(screen)) for screen in type(self._kestrel_app).screens()]

    def _screens_changed(self):
        old, new = self._screen_state, self._snapshot()
        self._screen_state = new
        if len(old) != len(new):
            _signal(self, "screenCountChanged").emit(len(new))
        if (old[0][0] if old else None) is not (new[0][0] if new else None):
            _signal(self, "primaryScreenChanged").emit()
        previous = {screen: (rect, work) for screen, rect, work in old}
        for index, (screen, rect, work) in enumerate(new):
            if screen in self._screen_widgets:
                self._screen_widgets[screen].setGeometry(rect)
            prior = previous.pop(screen, None)
            if prior is not None:
                if prior[0] != rect:
                    _signal(self, "resized").emit(index)
                if prior[1] != work:
                    _signal(self, "workAreaResized").emit(index)
        for screen in previous:
            widget = self._screen_widgets.pop(screen, None)
            if widget is not None:
                widget.deleteLater()

    def isVirtualDesktop(self):
        """Return whether the screens share the platform's desktop coordinates."""
        return True

    def screenCount(self):
        """Return the number of connected screens."""
        return len(self._kestrel_app.screens())

    def numScreens(self):
        """Return the number of connected screens."""
        return type(self).screenCount(self)

    def primaryScreen(self):
        """Return the primary screen index."""
        return 0

    def screenNumber(self, widget=None):
        """Find the screen containing a point or the center of a widget's window."""
        screens = self._kestrel_app.screens()
        if isinstance(widget, QWidget):
            screen = widget.screen()
            return screens.index(screen) if screen in screens else type(self).primaryScreen(self)
        if isinstance(widget, QPoint):
            for i, screen in enumerate(screens):
                if screen.geometry().contains(widget):
                    return i
        return type(self).primaryScreen(self)

    def _screen(self, target):
        screens = type(self._kestrel_app).screens()
        index = target if isinstance(target, int) else type(self).screenNumber(self, target)
        if not 0 <= index < len(screens):
            index = type(self).primaryScreen(self)
        return screens[index] if screens else None

    def screen(self, screen=-1):
        """Return a hidden compatibility widget with the requested screen's geometry."""
        target = self._screen(screen)
        if target is None:
            return None
        if target not in self._screen_widgets:
            widget = QWidget(self)
            type(widget).setGeometry(widget, type(target).geometry(target))
            self._screen_widgets[target] = widget
        return self._screen_widgets[target]

    def screenGeometry(self, screen=-1):
        """Return the complete geometry of a screen."""
        target = self._screen(screen)
        return target.geometry() if target is not None else QRect()

    def availableGeometry(self, screen=-1):
        """Return the usable work area of a screen."""
        target = self._screen(screen)
        return target.availableGeometry() if target is not None else QRect()
