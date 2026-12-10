"""Legacy widget API for querying desktop screens."""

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
        return [(screen, screen.geometry(), screen.availableGeometry()) for screen in self._kestrel_app.screens()]

    def _screens_changed(self):
        old, new = self._screen_state, self._snapshot()
        self._screen_state = new
        if len(old) != len(new):
            self.screenCountChanged.emit(len(new))
        if (old[0][0] if old else None) is not (new[0][0] if new else None):
            self.primaryScreenChanged.emit()
        previous = {screen: (rect, work) for screen, rect, work in old}
        for index, (screen, rect, work) in enumerate(new):
            if screen in self._screen_widgets:
                self._screen_widgets[screen].setGeometry(rect)
            prior = previous.pop(screen, None)
            if prior is not None:
                if prior[0] != rect:
                    self.resized.emit(index)
                if prior[1] != work:
                    self.workAreaResized.emit(index)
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
        return self.screenCount()

    def primaryScreen(self):
        """Return the primary screen index."""
        return 0

    def screenNumber(self, widget=None):
        """Find the screen containing a point or the center of a widget's window."""
        screens = self._kestrel_app.screens()
        if isinstance(widget, QWidget):
            screen = widget.screen()
            return screens.index(screen) if screen in screens else self.primaryScreen()
        if isinstance(widget, QPoint):
            for i, screen in enumerate(screens):
                if screen.geometry().contains(widget):
                    return i
        return self.primaryScreen()

    def _screen(self, target):
        screens = self._kestrel_app.screens()
        index = target if isinstance(target, int) else self.screenNumber(target)
        if not 0 <= index < len(screens):
            index = self.primaryScreen()
        return screens[index] if screens else None

    def screen(self, screen=-1):
        """Return a hidden compatibility widget with the requested screen's geometry."""
        target = self._screen(screen)
        if target is None:
            return None
        if target not in self._screen_widgets:
            widget = QWidget(self)
            widget.setGeometry(target.geometry())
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
