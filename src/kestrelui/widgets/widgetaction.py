"""Actions that embed application-owned controls."""

from kestrelui.core._dispatch import _virtual

from .action import QAction


class QWidgetAction(QAction):
    """Supply a default widget or create one widget per action container."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._default_widget = None
        self._created_widgets = []
        self._default_in_use = False

    def defaultWidget(self):
        """Return the default widget supplied to the action."""
        return self._default_widget

    def setDefaultWidget(self, widget):
        """Transfer ownership of an unassigned default widget to the action."""
        if self._default_in_use or widget is self._default_widget:
            return
        if self._default_widget is not None:
            self._default_widget.deleteLater()
        self._default_widget = widget
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            type(self).setVisible(self, True)
        self._notify()

    def createWidget(self, parent):
        """Return a custom widget for a container, if supplied by a subclass."""
        return None

    def deleteWidget(self, widget):
        """Schedule deletion of a custom widget after hiding it."""
        widget.hide()
        widget.deleteLater()

    def requestWidget(self, parent):
        """Acquire a presentation for an action container."""
        widget = _virtual(self, "createWidget")(parent)
        if widget is not None:
            self._created_widgets.append(widget)
        elif not self._default_in_use:
            widget = self._default_widget
            if widget is not None:
                self._default_in_use = True
        if widget is not None:
            widget.setParent(parent)
        return widget

    def releaseWidget(self, widget):
        """Release a widget previously acquired by a container."""
        if widget is self._default_widget:
            self._default_in_use = False
            widget.hide()
            widget.setParent(None)
        elif widget in self._created_widgets:
            self._created_widgets.remove(widget)
            _virtual(self, "deleteWidget")(widget)

    def createdWidgets(self):
        """Return the custom presentations created by the action."""
        return self._created_widgets.copy()

    def _destroy(self):
        super()._destroy()
        if self._default_widget is not None:
            self._default_widget._destroy()
