"""Push button with a descriptive second line."""

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QSize

from .pushbutton import QPushButton
from .style import QStyleOptionButton, QStylePainter
from .style.kestrel._widgets_a import COMMAND_LINK


class QCommandLinkButton(QPushButton):
    """Offer an action together with a short explanation of its effect."""

    _property_readers = QPushButton._property_readers | {"description": None}

    def __init__(self, *args, text="", description="", parent=None):
        if args and isinstance(args[0], str):
            text, *args = args
        if args and isinstance(args[0], str):
            description, *args = args
        if args:
            if len(args) != 1:
                raise TypeError("expected optional text, description and parent")
            parent = args[0]
        self._description = str(description)
        super().__init__(text, parent)
        type(self).setFlat(self, True)

    def description(self):
        """Return the supporting text."""
        return self._description

    def setDescription(self, description):
        """Set supporting text below the action title."""
        self._description = str(description)
        self._content_changed()

    def sizeHint(self):
        """Return the preferred size of the arrow and both text lines."""
        metrics = type(self).fontMetrics(self)
        width = max(super().sizeHint().width() + 12,
                    metrics.horizontalAdvance(self._description) + 56)
        return QSize(width, max(48 if self._description else 32,
                                metrics.height() * (2 if self._description else 1) + 12))

    def minimumSizeHint(self):
        """Allow both text lines to elide at narrow widths."""
        return QSize(88, _virtual(self, "sizeHint")().height())

    def paintEvent(self, event):
        """Draw the command using the current style."""
        option = QStyleOptionButton()
        type(self).initStyleOption(self, option)
        with QStylePainter(self) as painter:
            painter.drawControl(COMMAND_LINK, option)
