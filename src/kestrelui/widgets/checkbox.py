"""Checkable indicators with an optional third state."""

from kestrelui.core import QSize, Qt, Signal
from kestrelui.gui.accessible import QAccessible as _Accessible

from . import _accessible_notify as _a11y

from .abstractbutton import QAbstractButton
from .sizepolicy import QSizePolicy
from .style import QStyle, QStyleOptionButton, QStylePainter


class QCheckBox(QAbstractButton):
    """Select an independent option or cycle through three check states."""

    _qss_background_mode = "auto"

    _property_readers = QAbstractButton._property_readers | {"tristate": "isTristate"}
    _kestrel_focus_indicator = QStyle.SE_CheckBoxIndicator, 4

    stateChanged = Signal(int)

    def __init__(self, text="", parent=None):
        if not isinstance(text, str):
            parent, text = text, ""
        super().__init__(parent)
        self._tristate = self._partial = False
        self._published_state = Qt.Unchecked
        self.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed, QSizePolicy.CheckBox)
        self.setCheckable(True)
        self.setText(text)

    def isTristate(self):
        """Return whether clicks include a partially checked state."""
        return self._tristate

    def setTristate(self, enabled=True):
        """Choose whether clicks cycle through three states."""
        self._tristate = bool(enabled)
        if not self._tristate:
            self.checkStateSet()

    def checkState(self):
        """Return the full check state."""
        if self._partial:
            return Qt.PartiallyChecked
        return Qt.Checked if self.isChecked() else Qt.Unchecked

    def setCheckState(self, state):
        """Assign a full check state without emitting clicked."""
        state = Qt.CheckState(state)
        if not self.isCheckable() or (state == Qt.Unchecked and self.isChecked() and self._is_exclusive()):
            return
        if state == Qt.PartiallyChecked:
            self._tristate = True
        self._partial = state == Qt.PartiallyChecked
        self._set_checked(state != Qt.Unchecked)
        if not self._deleted:
            self._publish_state()

    def _publish_state(self):
        state = self.checkState()
        self._request_update()
        if state != self._published_state:
            if _Accessible._active and Qt.PartiallyChecked in (state, self._published_state):
                self._published_state = state
                _a11y.state(self, checkStateMixed=True)
            self._published_state = state
            self.stateChanged.emit(int(state))

    def checkStateSet(self):
        """Synchronize the full state with a boolean assignment."""
        self._partial = False
        self._publish_state()

    def nextCheckState(self):
        """Advance the full state when a click completes."""
        state = self.checkState()
        if self._tristate:
            self.setCheckState((int(state) + 1) % 3)
        else:
            self.setCheckState(Qt.Unchecked if state == Qt.Checked else Qt.Checked)

    def initStyleOption(self, option):
        """Fill a style option with the checkbox's indicator and label state."""
        self._init_button_option(option)
        if self._partial:
            option.state &= ~QStyle.State_On
            option.state |= QStyle.State_NoChange

    def sizeHint(self):
        """Return the preferred indicator and label size."""
        return _choice_size(self, QStyle.CT_CheckBox)

    def minimumSizeHint(self):
        """Return the preferred indicator and label size."""
        return self.sizeHint()

    def hitButton(self, pos):
        """Hit-test the indicator and its content together."""
        return _choice_hit(self, QStyle.SE_CheckBoxClickRect, pos)

    def paintEvent(self, event):
        """Draw the indicator and label through the current style."""
        _paint_choice(self, QStyle.CE_CheckBox)


def _choice_hit(widget, element, pos):
    option = QStyleOptionButton()
    widget.initStyleOption(option)
    return widget.style().subElementRect(element, option, widget).contains(pos)


def _choice_size(widget, kind):
    option = QStyleOptionButton()
    widget.initStyleOption(option)
    return widget.style().sizeFromContents(kind, option, QSize(24, 32), widget)


def _paint_choice(widget, element):
    option = QStyleOptionButton()
    widget.initStyleOption(option)
    with QStylePainter(widget) as painter:
        painter.drawControl(element, option)
