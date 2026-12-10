"""Checkable indicators with an optional third state."""

from kestrelui.core._dispatch import _signal, _virtual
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
        type(self).setSizePolicy(self, QSizePolicy.Minimum, QSizePolicy.Fixed, QSizePolicy.CheckBox)
        type(self).setCheckable(self, True)
        type(self).setText(self, text)

    def isTristate(self):
        """Return whether clicks include a partially checked state."""
        return self._tristate

    def setTristate(self, enabled=True):
        """Choose whether clicks cycle through three states."""
        self._tristate = bool(enabled)
        if not self._tristate:
            _virtual(self, "checkStateSet")()

    def checkState(self):
        """Return the full check state."""
        if self._partial:
            return Qt.PartiallyChecked
        return Qt.Checked if type(self).isChecked(self) else Qt.Unchecked

    def setCheckState(self, state):
        """Assign a full check state without emitting clicked."""
        state = Qt.CheckState(state)
        if not type(self).isCheckable(self) or (state == Qt.Unchecked and type(self).isChecked(self) and self._is_exclusive()):
            return
        if state == Qt.PartiallyChecked:
            self._tristate = True
        self._partial = state == Qt.PartiallyChecked
        self._set_checked(state != Qt.Unchecked)
        if not self._deleted:
            self._publish_state()

    def _publish_state(self):
        state = type(self).checkState(self)
        self._request_update()
        if state != self._published_state:
            if _Accessible._active and Qt.PartiallyChecked in (state, self._published_state):
                self._published_state = state
                _a11y.state(self, checkStateMixed=True)
            self._published_state = state
            _signal(self, "stateChanged").emit(int(state))

    def checkStateSet(self):
        """Synchronize the full state with a boolean assignment."""
        self._partial = False
        self._publish_state()

    def nextCheckState(self):
        """Advance the full state when a click completes."""
        state = type(self).checkState(self)
        if self._tristate:
            type(self).setCheckState(self, (int(state) + 1) % 3)
        else:
            type(self).setCheckState(self, Qt.Unchecked if state == Qt.Checked else Qt.Checked)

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
        return _virtual(self, "sizeHint")()

    def hitButton(self, pos):
        """Hit-test the indicator and its content together."""
        return _choice_hit(self, QStyle.SE_CheckBoxClickRect, pos)

    def paintEvent(self, event):
        """Draw the indicator and label through the current style."""
        _paint_choice(self, QStyle.CE_CheckBox)


def _choice_hit(widget, element, pos):
    option = QStyleOptionButton()
    type(widget).initStyleOption(widget, option)
    return _virtual(type(widget).style(widget), "subElementRect")(element, option, widget).contains(pos)


def _choice_size(widget, kind):
    option = QStyleOptionButton()
    type(widget).initStyleOption(widget, option)
    return _virtual(type(widget).style(widget), "sizeFromContents")(kind, option, QSize(24, 32), widget)


def _paint_choice(widget, element):
    option = QStyleOptionButton()
    type(widget).initStyleOption(widget, option)
    with QStylePainter(widget) as painter:
        painter.drawControl(element, option)
