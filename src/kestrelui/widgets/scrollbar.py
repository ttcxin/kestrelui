"""An arrowless scroll bar with a page-proportional thumb."""

from kestrelui.core import QEvent, Qt

from ._ranges_track import _LinearSlider
from .style import QStyle


class QScrollBar(_LinearSlider):
    """Navigate a scroll range using a track and draggable thumb."""

    _qss_background_mode = "auto"

    _scrollbar = True
    _control = QStyle.CC_ScrollBar
    _handle = QStyle.SC_ScrollBarSlider

    def __init__(self, orientation=Qt.Vertical, parent=None):
        if orientation is None or not isinstance(orientation, int):
            if parent is not None:
                raise TypeError("parent supplied twice")
            orientation, parent = Qt.Vertical, orientation
        super().__init__(orientation, parent)
        type(self).setFocusPolicy(self, Qt.NoFocus)
        type(self).setInvertedControls(self, True)

    def _upside_down(self):
        return type(self).invertedAppearance(self) ^ (
            type(self).orientation(self) == Qt.Horizontal and type(self).layoutDirection(self) == Qt.RightToLeft)

    def initStyleOption(self, option):
        """Describe the scroll track and thumb to the style."""
        super().initStyleOption(option)
        option.subControls = QStyle.SC_ScrollBarGroove | QStyle.SC_ScrollBarSlider
        if self._qss_context is not None:
            option.subControls |= (QStyle.SC_ScrollBarAddLine | QStyle.SC_ScrollBarSubLine |
                                   QStyle.SC_ScrollBarAddPage | QStyle.SC_ScrollBarSubPage)
        if type(self).isSliderDown(self):
            option.activeSubControls = self._handle
        elif self._qss_context is not None:
            option.activeSubControls = self._hot_subcontrol
        if self._pressed_subcontrol:
            option.pressedSubControl = self._pressed_subcontrol
            option.state |= QStyle.State_Sunken

    def changeEvent(self, event):
        """Let a containing scroll area remeasure a newly styled extent."""
        if event.type() == QEvent.StyleChange:
            parent = type(self).parentWidget(self)
            if parent is not None and self in (getattr(parent, "_horizontal", None), getattr(parent, "_vertical", None)):
                parent._layout_viewport()
        super().changeEvent(event)

    def sizeHint(self):
        """Return the preferred length and the style's scroll-bar extent."""
        return self._axis_hint(100, type(self).style(self).pixelMetric(QStyle.PM_ScrollBarExtent, None, self))

    def minimumSizeHint(self):
        """Return room for the minimum thumb and movement along the track."""
        return self._axis_hint(48, type(self).style(self).pixelMetric(QStyle.PM_ScrollBarExtent, None, self))

    def contextMenuEvent(self, event):
        """Leave the context-menu event available for the P5 menu integration."""
        super().contextMenuEvent(event)
