"""Application-level access to the platform text input service."""

from kestrelui.core import QObject, QRectF, Qt


class QInputMethod(QObject):
    """Control text input and report the focused editor's cursor area."""

    def __init__(self, parent):
        super().__init__(parent)
        self._visible = False

    def update(self, queries):
        """Refresh the platform cursor rectangle when requested."""
        app = self.parent()
        focus = getattr(app, "focusWidget", lambda: None)()
        if not queries & Qt.ImCursorRectangle or focus is None or not self._visible:
            return
        window = focus.window()
        if window._platform_window is not None:
            rect = self.cursorRectangle().toAlignedRect()
            app._platform.setTextInputRect(window.winId(), rect.x(), rect.y(),
                                          rect.width(), rect.height())

    def cursorRectangle(self):
        """Return the editor's cursor rectangle in window coordinates."""
        focus = getattr(self.parent(), "focusWidget", lambda: None)()
        if focus is None:
            return QRectF()
        rect = focus.inputMethodQuery(Qt.ImCursorRectangle)
        if rect is None:
            return QRectF()
        rect = QRectF(rect)
        offset = focus.mapTo(focus.window(), rect.topLeft())
        return QRectF(offset.x(), offset.y(), rect.width(), rect.height())

    def show(self):
        """Start platform text input."""
        if not self._visible:
            self.parent()._platform.startTextInput()
            self._visible = True
            self.update(Qt.ImCursorRectangle)

    def hide(self):
        """Stop platform text input."""
        if self._visible:
            self.parent()._platform.stopTextInput()
            self._visible = False

    def isVisible(self):
        """Return whether platform text input is running."""
        return self._visible

    def reset(self):
        """Restart text input to clear the platform composition."""
        if self._visible:
            self.hide()
            self.show()
