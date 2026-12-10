"""Shared state and input handling for clickable widgets."""

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QSize, QTimer, Qt, Signal, delete
from kestrelui.gui import QIcon, QKeySequence
from kestrelui.gui.accessible import QAccessible as _Accessible

from . import _accessible_notify as _a11y

from ._buttons_properties import _ButtonProperties
from .shortcut import QShortcut
from .sizepolicy import QSizePolicy
from .style import QStyle
from .widget import QWidget


class QAbstractButton(_ButtonProperties, QWidget):
    """Provide press, click, and check behavior for button controls."""

    _property_readers = dict.fromkeys(("text", "icon", "iconSize", "shortcut", "autoRepeat",
                                   "autoRepeatDelay", "autoRepeatInterval", "autoExclusive")) | {
        "checkable": "isCheckable", "checked": "isChecked", "down": "isDown",
    }

    pressed = Signal()
    released = Signal()
    clicked = Signal(bool)
    toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._text = ""
        self._icon = QIcon()
        self._icon_size = QSize()
        self._shortcut = None
        self._checkable = self._checked = self._down = False
        self._exclusive = self._repeat = False
        self._repeat_delay, self._repeat_interval = 300, 100
        self._repeat_deadline = None
        self._group = None
        self._press_source = None
        self._repeat_timer = self._animate_timer = None
        type(self).setFocusPolicy(self, Qt.StrongFocus)
        type(self).setSizePolicy(self, QSizePolicy.Minimum, QSizePolicy.Fixed)

    def text(self):
        """Return the original label, including mnemonic markers."""
        return self._text

    def setText(self, text):
        """Set the label and replace its shortcut with the label mnemonic."""
        text = str(text)
        if text != self._text:
            self._text = text
            type(self).setShortcut(self, QKeySequence.mnemonic(text))
            self._content_changed()
            if _Accessible._active and not type(self).accessibleName(self):
                _a11y.event(self, _Accessible.NameChanged)

    def icon(self):
        """Return a copy of the button's icon."""
        return QIcon(self._icon)

    def setIcon(self, icon):
        """Set the button's icon."""
        self._icon = QIcon(icon)
        self._content_changed()

    def iconSize(self):
        """Return the maximum size at which to draw the icon."""
        if self._icon_size.isValid():
            return QSize(self._icon_size)
        side = _virtual(type(self).style(self), "pixelMetric")(QStyle.PM_ButtonIconSize, widget=self)
        return QSize(side, side)

    def setIconSize(self, size):
        """Set the icon size or restore the style size with an invalid size."""
        self._icon_size = QSize(size)
        self._content_changed()

    def shortcut(self):
        """Return the key sequence that activates this button."""
        return self._shortcut.key() if self._shortcut is not None else QKeySequence()

    def setShortcut(self, key):
        """Replace the key sequence that activates this button."""
        key = QKeySequence(key)
        if key.isEmpty():
            if self._shortcut is not None:
                delete(self._shortcut)
                self._shortcut = None
        elif self._shortcut is None:
            self._shortcut = QShortcut(key, self, _class_method(self, "click"))
        else:
            self._shortcut.setKey(key)

    def isCheckable(self):
        """Return whether activation can change the checked state."""
        return self._checkable

    def setCheckable(self, checkable):
        """Enable or disable the checked state."""
        checkable = bool(checkable)
        if self._checkable != checkable:
            self._checkable = checkable
            if not checkable and self._checked:
                self._checked = False
                if self._group is not None:
                    self._group._record_checked(self)
                _virtual(self, "checkStateSet")()
            self._request_update()

    def isChecked(self):
        """Return the boolean checked state."""
        return self._checked

    def setChecked(self, checked):
        """Change the checked state without generating a click."""
        self._set_checked(bool(checked), call_hook=True)

    def _set_checked(self, checked, *, call_hook=False, force=False):
        if not self._checkable:
            return
        if self._checked == checked:
            if call_hook:
                _virtual(self, "checkStateSet")()
            return
        if not checked and self._is_exclusive() and not force:
            return
        self._checked = checked
        if self._group is not None:
            self._group._record_checked(self)
        if checked and self._is_exclusive():
            for peer in self._peers():
                if peer is not self and peer._checked and not peer._deleted:
                    peer._set_checked(False, call_hook=True, force=True)
        if self._deleted:
            return
        if call_hook:
            _virtual(self, "checkStateSet")()
        self._request_update()
        if not self._deleted and self._checked == checked:
            if _Accessible._active:
                _a11y.state(self, checked=True)
            self._emit_button_signal("toggled", checked)

    def toggle(self):
        """Invert the checked state when permitted."""
        type(self).setChecked(self, not self._checked)

    def autoExclusive(self):
        """Return whether the button is exclusive with qualifying siblings."""
        return self._exclusive

    def setAutoExclusive(self, enabled):
        """Enable or disable sibling exclusivity outside explicit groups."""
        self._exclusive = bool(enabled)

    def group(self):
        """Return the explicit button group, if any."""
        return self._group

    def _is_exclusive(self):
        if self._group is not None:
            return self._group.exclusive()
        return self._exclusive and type(self).parentWidget(self) is not None

    def _peers(self):
        if self._group is not None:
            return self._group.buttons()
        parent = type(self).parentWidget(self)
        return ([] if parent is None else
                [button for button in type(parent).children(parent)
                 if isinstance(button, QAbstractButton) and button._exclusive and button._group is None])

    def isDown(self):
        """Return whether the button is visually pressed."""
        return self._down

    def setDown(self, down):
        """Set the pressed appearance without emitting button signals."""
        self._set_down(bool(down), repeat=True)

    def _set_down(self, down, *, repeat=False):
        if self._down == down:
            return
        self._down = down
        if _Accessible._active:
            _a11y.state(self, pressed=True)
        if down and repeat and self._repeat:
            self._begin_repeat()
        elif not down:
            self._stop_repeat()
        self._request_update()

    def autoRepeat(self):
        """Return whether holding a press emits repeated clicks."""
        return self._repeat

    def setAutoRepeat(self, enabled):
        """Set whether holding a press emits repeated clicks."""
        self._repeat = bool(enabled)
        if self._repeat and self._down:
            self._begin_repeat()
        elif not self._repeat:
            self._stop_repeat()

    def autoRepeatDelay(self):
        """Return the initial repeat delay in milliseconds."""
        return self._repeat_delay

    def setAutoRepeatDelay(self, delay):
        """Set the initial repeat delay in milliseconds."""
        self._repeat_delay = max(0, int(delay))

    def autoRepeatInterval(self):
        """Return the time between repeats in milliseconds."""
        return self._repeat_interval

    def setAutoRepeatInterval(self, interval):
        """Set the time between repeats in milliseconds."""
        self._repeat_interval = max(1, int(interval))

    def _now_ms(self):
        return round(self._kestrel_app._clock() * 1000)

    def _begin_repeat(self):
        if not type(self).isEnabled(self):
            return
        if self._repeat_timer is None:
            self._repeat_timer = QTimer(self)
            self._repeat_timer.setSingleShot(True)
            self._repeat_timer.timeout.connect(self._repeat_click)
        self._repeat_deadline = self._now_ms() + self._repeat_delay
        self._repeat_timer.start(self._repeat_delay)

    def _stop_repeat(self):
        self._repeat_deadline = None
        if self._repeat_timer is not None:
            self._repeat_timer.stop()

    def _repeat_click(self):
        now = self._now_ms()
        while (not self._deleted and type(self).isEnabled(self) and self._down
               and self._repeat_deadline is not None and self._repeat_deadline <= now):
            self._repeat_deadline += self._repeat_interval
            self._complete_click(repeat=True)
            if not self._deleted and self._down:
                self._emit_button_signal("pressed")
        if not self._deleted and self._repeat_deadline is not None:
            self._repeat_timer.start(max(1, self._repeat_deadline - self._now_ms()))

    def _emit_button_signal(self, name, *args):
        _signal(self, name).emit(*args)
        if not self._deleted and self._group is not None:
            self._group._emit_button_signal(name, self, *args)

    def _begin_press(self, source):
        self._cancel_press()
        self._press_source = source
        self._set_down(True, repeat=source in ("mouse", "space"))
        self._emit_button_signal("pressed")

    def _cancel_press(self):
        self._press_source = None
        if self._animate_timer is not None:
            self._animate_timer.stop()
        self._set_down(False)

    def _complete_click(self, *, repeat=False):
        if not repeat:
            self._cancel_press()
        self._emit_button_signal("released")
        if not self._deleted and type(self).isEnabled(self):
            _virtual(self, "nextCheckState")()
            if not self._deleted:
                self._emit_button_signal("clicked", self._checked)

    def click(self):
        """Press and release the button immediately if enabled."""
        if type(self).isEnabled(self):
            self._begin_press("click")
            if not self._deleted and self._press_source == "click":
                self._complete_click()

    def animateClick(self, msec=100):
        """Press now and schedule the release and click after msec."""
        if not type(self).isEnabled(self):
            return
        if self._animate_timer is None:
            self._animate_timer = QTimer(self)
            self._animate_timer.setSingleShot(True)
            self._animate_timer.timeout.connect(self._finish_animation)
        if self._press_source != "animated":
            self._begin_press("animated")
        if not self._deleted and self._press_source == "animated":
            self._animate_timer.start(max(0, int(msec)))

    def _finish_animation(self):
        if self._press_source == "animated" and self._down and type(self).isEnabled(self):
            self._complete_click()
        else:
            self._cancel_press()

    def hitButton(self, pos):
        """Return whether a widget-local point hits the clickable area."""
        return type(self).rect(self).contains(pos)

    def checkStateSet(self):
        """Update subclass state after an explicit checked-state assignment."""

    def nextCheckState(self):
        """Advance the checked state when a click completes."""
        self._set_checked(not self._checked)

    def mousePressEvent(self, event):
        """Begin a left-button press inside the hit area."""
        if event.button() == Qt.LeftButton and _virtual(self, "hitButton")(event.pos()):
            event.accept()
            self._begin_press("mouse")
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        """Depress the button only while a held pointer remains inside."""
        if self._press_source != "mouse":
            event.ignore()
            return
        event.accept()
        inside = _virtual(self, "hitButton")(event.pos())
        if inside != self._down:
            self._set_down(inside, repeat=True)
            self._emit_button_signal("pressed" if inside else "released")

    def mouseReleaseEvent(self, event):
        """Complete a click when a held left button is released inside."""
        if event.button() != Qt.LeftButton or self._press_source != "mouse":
            event.ignore()
            return
        event.accept()
        if self._down and _virtual(self, "hitButton")(event.pos()):
            self._complete_click()
        else:
            was_down = self._down
            self._cancel_press()
            if was_down:
                self._emit_button_signal("released")

    def keyPressEvent(self, event):
        """Depress on Space and move between exclusive choices with arrows."""
        if event.key() == Qt.Key_Space and type(self).hasFocus(self):
            event.accept()
            if not event.isAutoRepeat() and self._press_source != "space":
                self._begin_press("space")
        elif event.key() == Qt.Key_Escape and self._press_source is not None:
            event.accept()
            was_down = self._down
            self._cancel_press()
            if was_down:
                self._emit_button_signal("released")
        elif (event.key() in (Qt.Key_Left, Qt.Key_Up, Qt.Key_Right, Qt.Key_Down)
              and self._is_exclusive() and self._move_choice(event.key())):
            event.accept()
        else:
            event.ignore()

    def _move_choice(self, key):
        peers = [peer for peer in self._peers() if peer.isVisible() and peer.isEnabled()
                 and peer.isCheckable() and peer.window() is type(self).window(self)]
        if self not in peers or len(peers) < 2:
            return False
        step = -1 if key in (Qt.Key_Left, Qt.Key_Up) else 1
        if key in (Qt.Key_Left, Qt.Key_Right) and type(self).layoutDirection(self) == Qt.RightToLeft:
            step = -step
        target = peers[(peers.index(self) + step) % len(peers)]
        target.setFocus(Qt.TabFocusReason if step == 1 else Qt.BacktabFocusReason)
        target.click()
        return True

    def keyReleaseEvent(self, event):
        """Activate on the matching Space release."""
        if event.key() == Qt.Key_Space and self._press_source == "space":
            event.accept()
            if not event.isAutoRepeat():
                if self._down:
                    self._complete_click()
                else:
                    self._cancel_press()
        else:
            event.ignore()

    def event(self, event):
        """Cancel interrupted presses and keep focus painting current."""
        kind = event.type()
        if kind in (QEvent.Hide, QEvent.FocusOut, QEvent.UngrabMouse) or (
                kind == QEvent.EnabledChange and not type(self).isEnabled(self)):
            self._cancel_press()
        if kind in (QEvent.FocusIn, QEvent.FocusOut):
            self._request_update()
        return super().event(event)

    def _content_changed(self):
        type(self).updateGeometry(self)
        self._request_update()

    def _init_button_option(self, option):
        option.initFrom(self)
        option.text, option.icon, option.iconSize = self._text, self._icon, type(self).iconSize(self)
        if self._down:
            option.state |= QStyle.State_Sunken
        option.state |= QStyle.State_On if self._checked else QStyle.State_Off

    def _destroy(self):
        if self._group is not None:
            self._group.removeButton(self)
        super()._destroy()
