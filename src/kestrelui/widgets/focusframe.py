"""A tracking overlay for the Kestrel focus-ring shape."""

from kestrelui.core import QEvent, Qt
from kestrelui.gui import QPainter

from .style import QStyle
from .style.kestrel._base import CONTROL_RADIUS, FOCUS_OFFSET, FOCUS_WIDTH, focus_ring_path
from .widget import QWidget

_MARGIN = FOCUS_OFFSET + FOCUS_WIDTH


class QFocusFrame(QWidget):
    """Draw the style's focus ring around an explicitly tracked widget."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._target = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_QuitOnClose, False)
        self.hide()

    def widget(self):
        """Return the tracked widget."""
        return self._target

    def setWidget(self, widget):
        """Track a widget's geometry and visibility, or clear the frame."""
        if widget is self or (widget is not None and self.isAncestorOf(widget)):
            raise ValueError("a focus frame cannot track itself or a descendant")
        if widget is self._target:
            return
        if self._target is not None and not self._target._deleted:
            self._target.removeEventFilter(self)
            self._target.destroyed.disconnect(self._target_destroyed)
        self._target = widget
        if widget is not None:
            widget.installEventFilter(self)
            widget.destroyed.connect(self._target_destroyed)
        self._sync_target()

    def _target_destroyed(self):
        self._target = None
        self.hide()

    def _sync_target(self):
        target = self._target
        if target is None:
            self.hide()
            return
        parent = target if target.isWindow() else target.parentWidget()
        if parent is not self.parentWidget():
            self.setParent(parent)
        rect = target.rect() if target is parent else target.geometry()
        self.setGeometry(rect.adjusted(-_MARGIN, -_MARGIN, _MARGIN, _MARGIN))
        self.setVisible(not target.isHidden())
        self.raise_()
        self._request_update()

    def eventFilter(self, watched, event):
        """Track geometry, stacking, and visibility changes."""
        if watched is self._target:
            kind = event.type()
            if kind == QEvent.Hide:
                self.hide()
            elif kind in (QEvent.Show, QEvent.Move, QEvent.Resize, QEvent.ParentChange,
                          QEvent.ZOrderChange, QEvent.StyleChange, QEvent.PaletteChange):
                self._sync_target()
        return False

    def paintEvent(self, event):
        """Draw the same outline used by the keyboard focus overlay."""
        target = self._target
        if target is None:
            return
        window = target.window()
        if window._focus_ring(target, onscreen=False) is not None:
            return
        option = target._focus_ring_option()
        option.state |= QStyle.State_HasFocus | QStyle.State_KeyboardFocusChange
        style = target.style()
        path = style.focusRingPath(option, target)
        if path.isEmpty():
            path = focus_ring_path(option.rect, CONTROL_RADIUS)
        with QPainter(self) as painter:
            painter.translate(_MARGIN, _MARGIN)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.fillPath(path, style.focusRingColor(option))
