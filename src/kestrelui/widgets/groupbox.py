"""Titled grouping with an optional check indicator."""

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QMargins, QRect, QSize, Qt, Signal
from kestrelui.gui import QFont, QFontMetrics, QKeySequence
from kestrelui.gui.accessible import QAccessible as _Accessible

from . import _accessible_notify as _a11y

from .shortcut import QShortcut
from .style import QStyle, QStyleOptionFrame, QStyleOptionGroupBox, QStylePainter
from .widget import QWidget


class QGroupBox(QWidget):
    """Group child widgets under a title and optionally enable them together."""

    _qss_background_mode = "control"

    toggled = Signal(bool)
    clicked = Signal(bool)
    _kestrel_focus_control = QStyle.CC_GroupBox

    def __init__(self, title="", parent=None):
        if title is None or isinstance(title, QWidget):
            if parent is not None:
                raise TypeError("parent supplied twice")
            title, parent = "", title
        self._group_title = str(title)
        self._alignment = Qt.AlignLeft
        self._flat = self._checkable = False
        self._checked = False
        self._pressed = False
        self._title_hovered = False
        self._disabled_children = set()
        super().__init__(parent)
        type(self).setAttribute(self, Qt.WA_Hover)
        self._mnemonic = QShortcut(QKeySequence.mnemonic(self._group_title), self, self._activate_mnemonic)

    def title(self):
        """Return the title including any mnemonic marker."""
        return self._group_title

    def setTitle(self, title):
        """Change the title and update its mnemonic."""
        old = self._group_title
        self._group_title = str(title)
        self._mnemonic.setKey(QKeySequence.mnemonic(self._group_title))
        self._update_title_geometry()
        if _Accessible._active and old != self._group_title and not type(self).accessibleName(self):
            _a11y.event(self, _Accessible.NameChanged)

    def alignment(self):
        """Return the horizontal title alignment."""
        return self._alignment

    def setAlignment(self, alignment):
        """Align the title along the top edge."""
        self._alignment = Qt.AlignmentFlag(alignment)
        self._request_update()

    def isFlat(self):
        """Return whether the frame is reduced to a top divider."""
        return self._flat

    def setFlat(self, flat):
        """Choose a flat divider or a full frame."""
        self._flat = bool(flat)
        self._request_update()

    def isCheckable(self):
        """Return whether the title has a checkbox."""
        return self._checkable

    def setCheckable(self, checkable):
        """Add or remove a checkbox that controls child availability."""
        checkable = bool(checkable)
        if checkable == self._checkable:
            return
        self._checkable = self._checked = checkable
        self._pressed = False
        type(self).setFocusPolicy(self, Qt.StrongFocus if checkable else Qt.NoFocus)
        self._sync_children()
        self._update_title_geometry()

    def isChecked(self):
        """Return whether the checkable box is checked."""
        return self._checked

    def setChecked(self, checked):
        """Change the check state and synchronize the children."""
        checked = bool(checked)
        if not self._checkable or checked == self._checked:
            return
        self._checked = checked
        self._sync_children()
        self._request_update()
        if _Accessible._active:
            _a11y.state(self, checked=True)
        _signal(self, "toggled").emit(checked)

    def _sync_children(self):
        if self._checkable and not self._checked:
            for child in self._widget_children():
                self._disable_child(child)
        else:
            for child in tuple(self._disabled_children):
                self._disabled_children.remove(child)
                child.setEnabled(True)

    def _disable_child(self, child):
        if child.isEnabledTo(self):
            self._disabled_children.add(child)
            child.setEnabled(False)

    def childEvent(self, event):
        """Apply the gate to newly added children and release detached children."""
        child = event.child()
        if isinstance(child, QWidget):
            if event.added() and self._checkable and not self._checked and not child.isWindow():
                self._disable_child(child)
            elif event.removed() and child in self._disabled_children:
                self._disabled_children.remove(child)
                if not child._deleted and not self._destroying:
                    child.setEnabled(True)
        super().childEvent(event)

    def _activate_mnemonic(self):
        if not type(self).isEnabled(self):
            return
        child = type(self).nextInFocusChain(self)
        while child is not self and child is not None:
            if (type(self).isAncestorOf(self, child) and child.focusPolicy() != Qt.NoFocus
                    and child.isVisible() and child.isEnabled()):
                child.setFocus(Qt.ShortcutFocusReason)
                return
            child = child.nextInFocusChain()
        if self._checkable:
            type(self).setFocus(self, Qt.ShortcutFocusReason)

    def _title_font(self):
        font = QFont(type(self).font(self))
        rule = self._qss_rule() if self._qss_context is not None else None
        if rule is None or rule.get("font-weight") is None:
            font.setWeight(QFont.DemiBold)
        if self._qss_context is not None:
            title = self._qss_rule("title")
            if title.font:
                font = title.apply_font(font)
        return font

    def _title_size(self):
        metrics = QFontMetrics(self._title_font())
        text_width = metrics.size(Qt.TextShowMnemonic, self._group_title).width() if self._group_title else 0
        indicator = 16 + (8 if self._group_title else 0) if self._checkable else 0
        height = max(16 if self._checkable else 0, metrics.height() if self._group_title else 0)
        size = QSize(text_width + indicator, height)
        if self._qss_context is not None:
            title = self._qss_rule("title")
            if title.box:
                size = title.metrics(self).size(size, add=True)
        return size

    def _frame_top(self):
        height = self._title_size().height()
        return height + 6 if height else 0

    def _title_rect(self):
        size = self._title_size()
        room = QRect(12, 0, max(0, type(self).width(self) - 24), size.height())
        size.setWidth(min(size.width(), room.width()))
        rect = type(type(self).style(self)).alignedRect(type(self).layoutDirection(self), self._alignment | Qt.AlignTop, size, room)
        if self._qss_context is not None:
            from ._qss.render import part_rect

            title = self._qss_rule("title")
            if title.values:
                return part_rect(self, self._qss_rule(), title, rect, origin="margin",
                                 position=self._alignment | Qt.AlignTop)
        return rect

    def _update_title_geometry(self):
        type(self).updateGeometry(self)
        self._activate_layout()
        self._request_update()

    def contentsMargins(self):
        """Return user margins plus the frame padding and title space."""
        base = super().contentsMargins()
        if self._qss_context is not None and self._qss_rule().box:
            base.setTop(max(base.top(), self._frame_top()))
            return base
        return base + QMargins(12, 12 + self._frame_top(), 12, 12)

    def minimumSizeHint(self):
        """Reserve space for the title and the child layout."""
        title = self._title_size()
        return self._qss_size(super().minimumSizeHint().expandedTo(QSize(title.width() + 24, self._frame_top() + 24)))

    def sizeHint(self):
        """Return the preferred size including the title and frame."""
        return super().sizeHint().expandedTo(_virtual(self, "minimumSizeHint")())

    def _activate(self):
        type(self).setChecked(self, not self._checked)
        _signal(self, "clicked").emit(self._checked)

    def _update_title_hover(self, pos):
        hovered = pos is not None and self._title_rect().contains(pos)
        if self._title_hovered != hovered:
            self._title_hovered = hovered
            self._request_update()

    def mousePressEvent(self, event):
        """Start a click on the title or indicator."""
        if self._checkable and event.button() == Qt.LeftButton and self._title_rect().contains(event.pos()):
            self._pressed = True
            self._request_update()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        """Accept the second press of a double click on the indicator."""
        _virtual(self, "mousePressEvent")(event)

    def mouseReleaseEvent(self, event):
        """Toggle after a completed click within the title area."""
        if self._pressed and event.button() == Qt.LeftButton:
            self._pressed = False
            if self._title_rect().contains(event.pos()):
                self._activate()
            self._request_update()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        """Arm the checkbox on Space."""
        if self._checkable and event.key() == Qt.Key_Space:
            self._pressed = True
            self._request_update()
            event.accept()
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        """Activate the armed checkbox on Space release."""
        if self._pressed and self._checkable and event.key() == Qt.Key_Space:
            self._pressed = False
            self._activate()
            event.accept()
        else:
            super().keyReleaseEvent(event)

    def event(self, event):
        """Track title hover and reset a pending click when input stops."""
        kind = event.type()
        if kind in (QEvent.HoverEnter, QEvent.HoverMove):
            self._update_title_hover(event.pos())
        elif kind in (QEvent.HoverLeave, QEvent.Hide):
            self._update_title_hover(None)
        if kind in (QEvent.Hide, QEvent.UngrabMouse, QEvent.FocusOut) or (
                kind == QEvent.EnabledChange and not type(self).isEnabled(self)):
            self._pressed = False
            self._request_update()
        return super().event(event)

    def initStyleOption(self, option):
        """Prepare frame, title and check-state details for the style."""
        option.initFrom(self)
        option.text = self._group_title
        option.textAlignment = self._alignment
        option.fontMetrics = QFontMetrics(self._title_font())
        option.lineWidth = 1
        option.features = QStyleOptionFrame.Flat if self._flat else QStyleOptionFrame.None_
        option.subControls = QStyle.SC_GroupBoxFrame | QStyle.SC_GroupBoxContents
        if self._group_title:
            option.subControls |= QStyle.SC_GroupBoxLabel
        if self._checkable:
            option.subControls |= QStyle.SC_GroupBoxCheckBox
            option.state |= QStyle.State_On if self._checked else QStyle.State_Off
            if not self._title_hovered:
                option.state &= ~QStyle.State_MouseOver
        if self._pressed:
            option.state |= QStyle.State_Sunken
        option.titleRect = self._title_rect()
        option.frameTop = self._frame_top()
        option.contentRect = type(self).contentsRect(self)

    def paintEvent(self, event):
        """Draw the styled frame, title and optional indicator."""
        option = QStyleOptionGroupBox()
        type(self).initStyleOption(self, option)
        with QStylePainter(self) as painter:
            painter.setFont(self._title_font())
            painter.drawComplexControl(QStyle.CC_GroupBox, option)
