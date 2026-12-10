"""Radio indicators for mutually exclusive choices."""

from kestrelui.core._dispatch import _virtual

from .abstractbutton import QAbstractButton
from .checkbox import _choice_hit, _choice_size, _paint_choice
from .sizepolicy import QSizePolicy
from .style import QStyle


class QRadioButton(QAbstractButton):
    """Select one option from an explicit group or a group of siblings."""

    _qss_background_mode = "auto"

    _kestrel_focus_indicator = QStyle.SE_RadioButtonIndicator, 8

    def __init__(self, text="", parent=None):
        if not isinstance(text, str):
            parent, text = text, ""
        super().__init__(parent)
        type(self).setSizePolicy(self, QSizePolicy.Minimum, QSizePolicy.Fixed, QSizePolicy.RadioButton)
        type(self).setCheckable(self, True)
        type(self).setAutoExclusive(self, True)
        type(self).setText(self, text)

    def initStyleOption(self, option):
        """Fill a style option with the radio's indicator and label state."""
        self._init_button_option(option)

    def sizeHint(self):
        """Return the preferred indicator and label size."""
        return _choice_size(self, QStyle.CT_RadioButton)

    def minimumSizeHint(self):
        """Return the preferred indicator and label size."""
        return _virtual(self, "sizeHint")()

    def hitButton(self, pos):
        """Hit-test the indicator and its content together."""
        return _choice_hit(self, QStyle.SE_RadioButtonClickRect, pos)

    def paintEvent(self, event):
        """Draw the indicator and label through the current style."""
        _paint_choice(self, QStyle.CE_RadioButton)
