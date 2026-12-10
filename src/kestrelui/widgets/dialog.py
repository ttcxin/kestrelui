"""Modal and modeless dialog windows."""

from enum import IntEnum

from kestrelui.core import QEventLoop, QRect, Qt, Signal

from .pushbutton import QPushButton
from .sizegrip import QSizeGrip
from .style import QStyle
from .widget import QWidget


class QDialog(QWidget):
    """A window that can return a result through a nested event loop."""

    _qss_background_mode = "auto"

    class DialogCode(IntEnum):
        """Conventional completion results."""
        Rejected = 0
        Accepted = 1

    _is_dialog_window = True
    Rejected, Accepted = DialogCode
    finished = Signal(int)
    accepted = Signal()
    rejected = Signal()

    def __init__(self, parent=None, flags=Qt.WindowType(0)):
        super().__init__(parent, flags | Qt.Dialog)
        self._result = 0
        self._loop = None
        self._previous_modality = None
        self._main_default = None
        self._grip = None
        self._completing = False
        self._kestrel_app.focusChanged.connect(self._focus_changed)

    def result(self):
        """Return the current dialog result."""
        return self._result

    def setResult(self, result):
        """Store a result without closing the dialog."""
        self._result = int(result)

    def setModal(self, modal):
        """Choose whether a normal show blocks the application."""
        self.setWindowModality(Qt.ApplicationModal if modal else Qt.NonModal)

    def open(self):
        """Show the dialog asynchronously with window modality."""
        if not self.isVisible():
            self._result = 0
            self._set_temporary_modality(Qt.WindowModal)
            type(self).show(self)

    def _set_temporary_modality(self, modality):
        old = self.windowModality()
        if old != modality and self._previous_modality is None:
            self._previous_modality = old
            self.setWindowModality(modality)

    def exec_(self):
        """Show the modal dialog and wait for its result."""
        if self._loop is not None:
            return self.Rejected
        self._result = 0
        loop = self._loop = QEventLoop()
        if self.windowModality() == Qt.NonModal:
            self._set_temporary_modality(Qt.ApplicationModal)
        delete_on_close = self.testAttribute(Qt.WA_DeleteOnClose)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        try:
            type(self).show(self)
            if self.isVisible():
                loop.exec_(QEventLoop.DialogExec)
            return self.result()
        finally:
            self._loop = None
            if not self._deleted:
                self._restore_modality()
                if delete_on_close:
                    self.setAttribute(Qt.WA_DeleteOnClose)
                    self.deleteLater()

    exec = exec_

    def _restore_modality(self):
        if self._previous_modality is not None:
            modality, self._previous_modality = self._previous_modality, None
            self.setWindowModality(modality)

    def accept(self):
        """Close the dialog with the Accepted result."""
        self.done(self.Accepted)

    def reject(self):
        """Close the dialog with the Rejected result."""
        self.done(self.Rejected)

    def done(self, result):
        """Hide the dialog, return its result, and emit completion signals."""
        if self._completing:
            return
        self._completing = True
        try:
            self._result = int(result)
            type(self).hide(self)
            if self._loop is not None:
                self._loop.exit(self._result)
            if self._result == self.Accepted:
                self._emit_accepted()
            elif self._result == self.Rejected:
                self.rejected.emit()
            if not self._deleted:
                self.finished.emit(self._result)
            if not self._deleted and self.testAttribute(Qt.WA_DeleteOnClose):
                self.deleteLater()
        finally:
            self._completing = False

    def _emit_accepted(self):
        self.accepted.emit()

    def hideEvent(self, event):
        """Wake a nested dialog loop when hidden directly."""
        if self._loop is not None:
            self._loop.exit(self._result)

    def _window_hidden(self):
        super()._window_hidden()
        self._restore_modality()

    def closeEvent(self, event):
        """Reject a visible dialog when its window is closed."""
        if self.isVisible() and not self._completing:
            self.reject()
            if self.isVisible():
                event.ignore()
                return
        event.accept()

    def isSizeGripEnabled(self):
        """Return whether an integral resize grip is enabled."""
        return self._grip is not None and not self._grip.isHidden()

    def setSizeGripEnabled(self, enabled):
        """Enable or disable a grip at the trailing lower corner."""
        if enabled and self._grip is None:
            self._grip = QSizeGrip(self)
        if self._grip is not None:
            self._grip.setVisible(enabled)
            if enabled:
                self._position_grip()

    def _position_grip(self):
        if self.isSizeGripEnabled():
            rect = QRect(max(0, self.width() - 24), max(0, self.height() - 24), 24, 24)
            self._grip.setGeometry(QStyle.visualRect(self.layoutDirection(), self.rect(), rect))
            self._grip.raise_()

    def resizeEvent(self, event):
        """Keep the grip anchored to the window corner."""
        self._position_grip()

    def _set_main_default(self, button, enabled):
        old = self._main_default
        if enabled:
            self._main_default = button
        elif old is button:
            self._main_default = None
        if old is not None and old is not button and not old._deleted:
            old._default = False
            old._request_update()
        button._request_update()

    def _default_button(self):
        focus = self.focusWidget()
        if isinstance(focus, QPushButton) and focus.window() is self and focus.autoDefault() and focus.isEnabled():
            return focus
        default = self._main_default
        if default is not None and not default._deleted and default.window() is self:
            return default
        return None

    def _focus_changed(self, old, new):
        for button in (old, new, self._main_default):
            if isinstance(button, QPushButton) and not button._deleted and button.window() is self:
                button._request_update()

    def keyPressEvent(self, event):
        """Reject on Escape or click the current default on Enter."""
        if event.key() == Qt.Key_Escape:
            self.reject()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers() & (
                Qt.AltModifier | Qt.ControlModifier | Qt.MetaModifier):
            button = self._default_button()
            if button is None or not button.isVisible() or not button.isEnabled():
                event.ignore()
                return
            button.click()
        else:
            event.ignore()
            return
        event.accept()
