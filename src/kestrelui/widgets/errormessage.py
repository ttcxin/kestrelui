"""Queued error messages with per-message and per-type suppression."""

from collections import deque

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import Qt, Signal

from .application import QApplication
from .checkbox import QCheckBox
from .dialog import QDialog
from .dialogbuttonbox import QDialogButtonBox
from .label import QLabel
from .layout import QVBoxLayout


class QErrorMessage(QDialog):
    """Display queued messages and remember choices to suppress them."""

    _logged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = deque()
        self._suppressed = set()
        self._current = None
        column = QVBoxLayout(self)
        self._label = QLabel("", self)
        type(self._label).setWordWrap(self._label, True)
        type(self._label).setMinimumWidth(self._label, 280)
        type(column).addWidget(column, self._label, 1)
        self._again = QCheckBox("Show this message again", self)
        type(self._again).setChecked(self._again, True)
        type(column).addWidget(column, self._again)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok, parent=self)
        _class_method(type(buttons).button(buttons, QDialogButtonBox.Ok), "setDefault")(True)
        _signal(buttons, "accepted").connect(_virtual(self, "accept"))
        type(column).addWidget(column, buttons)
        self._logged.connect(_class_method(self, "showMessage"))

    def showMessage(self, message, type=None):
        """Show or queue a message unless its text or supplied category is suppressed."""
        message = str(message)
        category = "" if type is None else str(type)
        key = (bool(category), category or message)
        if message and key not in self._suppressed:
            self._queue.append((message, key))
            if self._current is None:
                self._show_next()

    def _show_next(self):
        while self._queue:
            message, key = self._queue.popleft()
            if key not in self._suppressed:
                self._current = key
                self._again.setChecked(True)
                self._label.setText(message)
                type(self).show(self)
                return True
        return False

    def done(self, result):
        """Apply the suppression choice and advance through any queued messages."""
        if self._current is not None and not self._again.isChecked():
            self._suppressed.add(self._current)
        self._current = None
        if not self._show_next():
            super().done(result)

    @staticmethod
    def qtHandler():
        """Return the shared error dialog and install the core logging hook if available."""
        from kestrelui import core

        app = QApplication.instance()
        handler = getattr(app, "_qt_error_message", None)
        if handler is None or handler._deleted:
            handler = app._qt_error_message = QErrorMessage()
            handler.setWindowTitle(app.applicationName())
        install = getattr(core, "qInstallMessageHandler", None)
        # TODO: Install this when the core logging module exports its message hook.
        if install is not None and not getattr(handler, "_handler_installed", False):
            install(lambda level, context, message: handler._logged.emit(str(message))
                    if not handler._deleted else None)
            handler._handler_installed = True
        return handler
