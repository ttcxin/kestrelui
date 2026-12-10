"""Delayed, cancelable progress feedback for application tasks."""

from time import monotonic

from kestrelui.core._dispatch import _signal
from kestrelui.core import QTimer, Qt, Signal, delete

from ._buttons_properties import _ButtonProperties as _WidgetProperties
from .dialog import QDialog
from .label import QLabel
from .layout import QHBoxLayout, QLayout, QVBoxLayout
from .progressbar import QProgressBar
from .pushbutton import QPushButton


class QProgressDialog(_WidgetProperties, QDialog):
    """Show progress if an operation outlasts the configured delay."""

    _property_readers = dict.fromkeys((
        "labelText", "minimum", "maximum", "value", "minimumDuration",
        "wasCanceled", "autoReset", "autoClose",
    ))

    canceled = Signal()

    def __init__(self, *args, labelText="", cancelButtonText="Cancel", minimum=0,
                 maximum=100, parent=None, flags=Qt.WindowType(0)):
        if args and isinstance(args[0], str):
            if len(args) < 4:
                raise TypeError("expected label, cancel text, minimum and maximum")
            labelText, cancelButtonText, minimum, maximum, *args = args
        if len(args) > 2:
            raise TypeError("expected optional parent and window flags")
        if args:
            parent = args[0]
        if len(args) == 2:
            flags = args[1]
        super().__init__(parent, flags)
        self._auto_reset = self._auto_close = True
        self._canceled = self._pumping = False
        self._duration = 4000
        self._started = None
        self._cancel_connection = None
        self._timer = QTimer(self)
        type(self._timer).setSingleShot(self._timer, True)
        _signal(self._timer, "timeout").connect(self._show_progress)
        self._column = QVBoxLayout()
        QDialog.setLayout(self, self._column)
        self._label = QLabel(labelText, self)
        type(self._label).setWordWrap(self._label, True)
        type(self._column).addWidget(self._column, self._label)
        self._bar = QProgressBar(self)
        type(self._bar).setRange(self._bar, minimum, maximum)
        type(self._column).addWidget(self._column, self._bar)
        self._buttons = QHBoxLayout()
        type(self._buttons).addStretch(self._buttons)
        type(self._column).addLayout(self._column, self._buttons)
        self._cancel = None
        type(self).setCancelButtonText(self, cancelButtonText)
        _signal(self, "canceled").connect(self._mark_canceled)

    def layout(self):
        """Return the caller's layout, if one was installed."""
        return self._layout if self._layout is not self._column else None

    def setLayout(self, layout):
        """Let a caller manage the dialog's child widgets with its own layout."""
        if layout is None or layout is self._layout:
            return
        if self._column is not None and self._layout is self._column and isinstance(layout, QLayout):
            if isinstance(layout.parent(), QLayout):
                raise ValueError("cannot install a nested layout")
            # Remove the default layout while retaining its child widgets.
            delete(self._column)
            self._column = self._buttons = None
        super().setLayout(layout)

    def _show_progress(self):
        if self._started is not None and not self._canceled and not type(self).isVisible(self):
            type(self).show(self)

    def _stop_progress(self, hide):
        self._timer.stop()
        self._started = None
        self._bar.reset()
        if hide:
            type(self).hide(self)

    def _disconnect_open(self):
        connection, self._cancel_connection = self._cancel_connection, None
        if connection:
            _signal(self, "canceled").disconnect(connection)

    def reset(self):
        """Reset progress and clear cancellation, hiding if auto-close is enabled."""
        self._canceled = False
        self._stop_progress(self._auto_close)
        self._disconnect_open()

    def cancel(self):
        """Reset and hide the dialog and mark the operation as canceled."""
        self._mark_canceled()
        self._disconnect_open()

    def _mark_canceled(self):
        self._canceled = True
        self._stop_progress(True)

    def _request_cancel(self):
        connection = self._cancel_connection
        _signal(self, "canceled").emit()
        if not self._deleted and self._cancel_connection is connection:
            self._disconnect_open()

    def reject(self):
        """Handle cancellation by keyboard or window close."""
        self._request_cancel()

    def showEvent(self, event):
        """Retire the delay timer when shown explicitly."""
        type(self._timer).stop(self._timer)
        super().showEvent(event)

    def open(self, receiver=None, member=None):
        """Show asynchronously and optionally connect the cancellation callback."""
        self._disconnect_open()
        if member is not None:
            if isinstance(member, (str, bytes)):
                name = member.decode() if isinstance(member, bytes) else member
                member = getattr(receiver, name.lstrip("12").split("(", 1)[0])
            self._cancel_connection = _signal(self, "canceled").connect(member)
        elif callable(receiver):
            self._cancel_connection = _signal(self, "canceled").connect(receiver)
        super().open()

    def wasCanceled(self):
        """Return whether the operation was canceled since its last reset."""
        return self._canceled

    def minimumDuration(self):
        """Return the delay before automatic display, in milliseconds."""
        return self._duration

    def setMinimumDuration(self, ms):
        """Set the delay before automatic display."""
        self._duration = max(0, int(ms))
        if self._started is not None and not type(self).isVisible(self):
            self._timer.start(max(0, self._duration - int((monotonic() - self._started) * 1000)))

    def autoClose(self):
        """Return whether resetting also hides the dialog."""
        return self._auto_close

    def setAutoClose(self, close):
        """Choose whether resetting also hides the dialog."""
        self._auto_close = bool(close)

    def autoReset(self):
        """Return whether reaching the maximum resets progress."""
        return self._auto_reset

    def setAutoReset(self, reset):
        """Choose whether reaching the maximum resets progress."""
        self._auto_reset = bool(reset)

    def labelText(self):
        """Return the task description."""
        return self._label.text() if self._label else ""

    def setLabelText(self, text):
        """Set the task description."""
        if self._label is None:
            type(self).setLabel(self, QLabel(text))
        else:
            self._label.setText(text)

    def setLabel(self, label):
        """Replace the description label, transferring ownership."""
        if label is self._label:
            return
        if self._label is not None:
            delete(self._label)
        self._label = label
        if label is not None:
            if self._column is not None:
                self._column.insertWidget(0, label)
            else:
                label.setParent(self)

    def setBar(self, bar):
        """Replace the progress bar, transferring ownership."""
        if bar is not None and bar is not self._bar:
            delete(self._bar)
            self._bar = bar
            if self._column is not None:
                self._column.insertWidget(int(self._label is not None), bar)
            else:
                bar.setParent(self)

    def setCancelButton(self, button):
        """Replace the cancel button or remove it with None."""
        if button is self._cancel:
            return
        if self._cancel is not None:
            delete(self._cancel)
        self._cancel = button
        if button is not None:
            type(button).setAutoDefault(button, False)
            if self._buttons is not None:
                type(self._buttons).addWidget(self._buttons, button)
            else:
                button.setParent(self)
            _signal(button, "clicked").connect(self._request_cancel)

    def setCancelButtonText(self, text):
        """Set the cancellation label, or remove an empty button."""
        if not text:
            type(self).setCancelButton(self, None)
        elif self._cancel is None:
            type(self).setCancelButton(self, QPushButton(text, self))
        else:
            self._cancel.setText(text)

    def minimum(self):
        """Return the lower progress bound."""
        return self._bar.minimum()

    def maximum(self):
        """Return the upper progress bound."""
        return self._bar.maximum()

    def setMinimum(self, minimum):
        """Set the lower progress bound."""
        type(self).setRange(self, minimum, type(self).maximum(self))

    def setMaximum(self, maximum):
        """Set the upper progress bound."""
        type(self).setRange(self, min(type(self).minimum(self), maximum), maximum)

    def setRange(self, minimum, maximum):
        """Set both progress bounds and reset out-of-range progress."""
        had_progress = not self._bar._reset
        self._bar.setRange(minimum, maximum)
        if had_progress and self._bar._reset:
            type(self).reset(self)

    def value(self):
        """Return the progress bar's value."""
        return self._bar.value()

    def setValue(self, progress):
        """Update progress, pumping pending events for a visible modal dialog."""
        if self._canceled:
            return
        progress = int(progress)
        busy = type(self).minimum(self) == type(self).maximum(self) == 0
        if not busy and not type(self).minimum(self) <= progress <= type(self).maximum(self):
            return
        self._bar.setValue(progress)
        if self._deleted or self._canceled:
            return
        complete = not busy and progress == type(self).maximum(self)
        if not type(self).isVisible(self) and not complete:
            if self._started is None:
                self._started = monotonic()
                self._timer.start(self._duration)
            if (monotonic() - self._started) * 1000 >= self._duration:
                self._show_progress()
        if type(self).isVisible(self) and type(self).isModal(self) and not self._pumping:
            self._pumping = True
            try:
                self._kestrel_app.processEvents()
            finally:
                self._pumping = False
        if complete and not self._deleted and not self._canceled and type(self).value(self) == progress:
            self._timer.stop()
            if self._auto_reset:
                type(self).reset(self)
