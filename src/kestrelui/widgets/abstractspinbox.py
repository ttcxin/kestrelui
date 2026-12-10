"""Editor, focus handling, and step controls shared by spin boxes."""

from enum import IntEnum, IntFlag

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QSize, QTimer, Qt, Signal
from kestrelui.gui import QPainter, QValidator

from .layout import QSizePolicy
from .lineedit import QLineEdit
from .style import QStyle, QStyleOptionSpinBox
from .widget import QWidget


class _EditorValidator(QValidator):
    def validate(self, input, pos):
        """Delegate validation to the control's virtual method."""
        return _virtual(type(self).parent(self), "validate")(input, pos)

    def fixup(self, input):
        """Delegate correction to the control's virtual method."""
        return type(self).parent(self).fixup(input)


class QAbstractSpinBox(QWidget):
    """Provide an editable field with keyboard, wheel and button stepping."""

    _qss_background_mode = "auto"

    class ButtonSymbols(IntEnum):
        """Select the appearance of the spin buttons."""

        UpDownArrows = 0
        PlusMinus = 1
        NoButtons = 2

    UpDownArrows, PlusMinus, NoButtons = ButtonSymbols

    class CorrectionMode(IntEnum):
        """Choose how intermediate text is corrected when editing ends."""

        CorrectToPreviousValue = 0
        CorrectToNearestValue = 1

    CorrectToPreviousValue, CorrectToNearestValue = CorrectionMode

    class StepEnabled(IntFlag):
        """Report which directions can step from the current value."""

        StepNone = 0
        StepUpEnabled = 1
        StepDownEnabled = 2

    StepEnabledFlag = StepEnabled
    StepNone, StepUpEnabled, StepDownEnabled = (StepEnabled.StepNone, *StepEnabled)

    class StepType(IntEnum):
        """Choose a constant or magnitude-dependent step."""

        DefaultStepType = 0
        AdaptiveDecimalStepType = 1

    DefaultStepType, AdaptiveDecimalStepType = StepType

    editingFinished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._editor = None
        self._validator_adapter = _EditorValidator(self)
        self._wrapping = self._read_only = self._accelerated = False
        self._keyboard_tracking = self._spin_frame = True
        self._group_separator_visible = False
        self._button_symbols = self.UpDownArrows
        self._correction_mode = self.CorrectToPreviousValue
        self._special_text = ""
        self._wheel_delta = 0
        self._held_step = self._repeat_count = 0
        self._hover_part = self._pressed_part = QStyle.SC_None
        self._repeat = QTimer(self)
        _signal(self._repeat, "timeout").connect(self._repeat_step)
        type(self).setFocusPolicy(self, Qt.WheelFocus)
        type(self).setMouseTracking(self, True)
        type(self).setSizePolicy(self, QSizePolicy.Minimum, QSizePolicy.Fixed)
        self._install_editor(QLineEdit(self))

    def isGroupSeparatorShown(self):
        """Return whether formatted values show digit grouping."""
        return self._group_separator_visible

    def setGroupSeparatorShown(self, shown):
        """Set whether formatted values show digit grouping."""
        shown = bool(shown)
        if shown != self._group_separator_visible:
            self._group_separator_visible = shown
            self._sync_editor()
            type(self).updateGeometry(self)

    def lineEdit(self):
        """Return the owned text editor."""
        return self._editor

    def alignment(self):
        """Return the alignment of the embedded text editor."""
        return type(self._editor).alignment(self._editor)

    def setAlignment(self, alignment):
        """Set the alignment of the embedded text editor."""
        type(self._editor).setAlignment(self._editor, alignment)

    def setLineEdit(self, edit):
        """Install a replacement editor and let it receive focus."""
        if self._install_editor(edit):
            self._position_editor()
            self._sync_editor()

    def _install_editor(self, edit):
        if not isinstance(edit, QLineEdit):
            raise TypeError("setLineEdit expects a QLineEdit")
        old = self._editor
        if old is edit:
            return
        if old is not None:
            old.removeEventFilter(self)
            old.textEdited.disconnect(self._editor_edited)
            old.hide()
            old.deleteLater()
        self._editor = edit
        edit._embedded = edit._tabular = True
        QLineEdit.setFrame(edit, False)
        type(edit).setParent(edit, self)
        type(edit).setReadOnly(edit, self._read_only)
        type(edit).setValidator(edit, self._validator_adapter)
        type(edit).setContextMenuPolicy(edit, Qt.NoContextMenu)
        type(edit).installEventFilter(edit, self)
        _signal(edit, "textEdited").connect(self._editor_edited)
        type(self).setFocusProxy(self, edit)
        type(edit).show(edit)
        return True

    def text(self):
        """Return the currently displayed field text."""
        return type(self._editor).text(self._editor)

    def selectAll(self):
        """Select the editable part of the field."""
        self._editor.selectAll()

    def clear(self):
        """Clear the field for a new entry."""
        self._editor.setText("")

    def wrapping(self):
        """Return whether stepping wraps at the ends of the range."""
        return self._wrapping

    def setWrapping(self, wrapping):
        """Enable or disable wrapping."""
        self._wrapping = bool(wrapping)
        self._request_update()

    def isReadOnly(self):
        """Return whether editing and stepping are disabled."""
        return self._read_only

    def setReadOnly(self, readOnly):
        """Enable or disable editing and stepping."""
        self._read_only = bool(readOnly)
        self._editor.setReadOnly(readOnly)
        if readOnly:
            self._stop_repeat()
        self._request_update()

    def buttonSymbols(self):
        """Return the current spin-button presentation."""
        return self._button_symbols

    def setButtonSymbols(self, symbols):
        """Select arrows, the plus/minus alias, or hidden buttons."""
        self._button_symbols = self.ButtonSymbols(symbols)
        self._stop_repeat()
        self._position_editor()
        type(self).updateGeometry(self)
        self._request_update()

    def isAccelerated(self):
        """Return whether a held button speeds up."""
        return self._accelerated

    def setAccelerated(self, accelerated):
        """Allow press auto-repeat to accelerate."""
        self._accelerated = bool(accelerated)

    def keyboardTracking(self):
        """Return whether complete typed values apply immediately."""
        return self._keyboard_tracking

    def setKeyboardTracking(self, enable):
        """Choose whether typing updates the value before finishing."""
        self._keyboard_tracking = bool(enable)

    def correctionMode(self):
        """Return the pending-text correction mode."""
        return self._correction_mode

    def setCorrectionMode(self, mode):
        """Choose how to recover from an incomplete entry."""
        self._correction_mode = self.CorrectionMode(mode)

    def specialValueText(self):
        """Return the alternative display text for the minimum value."""
        return self._special_text

    def setSpecialValueText(self, text):
        """Set or remove an alternative display for the minimum value."""
        self._special_text = str(text)
        self._sync_editor()
        type(self).updateGeometry(self)

    def hasFrame(self):
        """Return whether the spin frame is drawn."""
        return self._spin_frame

    def setFrame(self, frame):
        """Show or hide the spin frame."""
        self._spin_frame = bool(frame)
        self._request_update()

    def hasAcceptableInput(self):
        """Return whether the field currently validates."""
        return self._editor.hasAcceptableInput()

    def validate(self, input, pos):
        """Classify the field text and optionally normalize it."""
        return QValidator.Acceptable, input, pos

    def fixup(self, input):
        """Return corrected text when a pending entry needs repair."""
        return input

    def interpretText(self):
        """Apply the current entry using this control's correction mode."""
        self._interpret_spinbox_text()

    def stepEnabled(self):
        """Return the directions this control can step."""
        return self.StepNone

    def stepBy(self, steps):
        """Apply signed steps to the current value in a subclass."""

    def stepUp(self):
        """Advance one step."""
        _virtual(self, "stepBy")(1)

    def stepDown(self):
        """Retreat one step."""
        _virtual(self, "stepBy")(-1)

    def _sync_editor(self):
        pass

    def _interpret_spinbox_text(self):
        pass

    def _editor_edited(self, text):
        self._request_update()

    def _finish_editor(self):
        self._interpret_spinbox_text()
        _signal(self, "editingFinished").emit()

    def _handle_key(self, event, override=False):
        direction = {Qt.Key_Up: 1, Qt.Key_Down: -1, Qt.Key_PageUp: 10, Qt.Key_PageDown: -10}.get(event.key())
        if direction is None and event.key() not in (Qt.Key_Return, Qt.Key_Enter):
            return False
        if not override:
            if direction is None:
                self._finish_editor()
            elif not self._read_only:
                _virtual(self, "stepBy")(direction)
        event.accept()
        return True

    def eventFilter(self, watched, event):
        """Route finishing and step keys from the owned editor."""
        if watched is self._editor:
            kind = event.type()
            if kind in (QEvent.ShortcutOverride, QEvent.KeyPress):
                return self._handle_key(event, kind == QEvent.ShortcutOverride)
            if kind == QEvent.FocusOut and event.reason() != Qt.PopupFocusReason:
                self._finish_editor()
            if kind in (QEvent.FocusIn, QEvent.FocusOut, QEvent.Enter, QEvent.Leave, QEvent.DynamicPropertyChange):
                self._request_update()
        return False

    def event(self, event):
        """Refresh the frame when its validation property changes."""
        if event.type() == QEvent.DynamicPropertyChange:
            self._request_update()
        return super().event(event)

    def keyPressEvent(self, event):
        """Handle step keys delivered directly to the spin box."""
        if not self._handle_key(event):
            event.ignore()

    def contextMenuEvent(self, event):
        """Show the editor's commands with numeric step actions."""
        menu = self._editor.createStandardContextMenu()
        menu.addSeparator()
        enabled = _virtual(self, "stepEnabled")()
        menu.addAction("Step &Up", _class_method(self, "stepUp")).setEnabled(bool(enabled & self.StepUpEnabled))
        menu.addAction("Step &Down", _class_method(self, "stepDown")).setEnabled(bool(enabled & self.StepDownEnabled))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(event.globalPos())
        event.accept()

    def wheelEvent(self, event):
        """Accumulate wheel notches and step, with Ctrl for ten steps."""
        delta = event.angleDelta().y()
        if self._read_only or not delta:
            event.ignore()
            return
        self._wheel_delta += delta
        steps = int(self._wheel_delta / 120)
        self._wheel_delta -= 120 * steps
        if steps:
            _virtual(self, "stepBy")(steps * (10 if event.modifiers() & Qt.ControlModifier else 1))
        event.accept()

    def initStyleOption(self, option):
        """Populate a spin style option from the field and step state."""
        option.initFrom(self)
        option.frame = self._spin_frame
        option.buttonSymbols = self._button_symbols
        option.stepEnabled = _virtual(self, "stepEnabled")()
        option.activeSubControls = self._hover_part
        option.pressedSubControl = self._pressed_part
        option.invalid = bool(type(self).property(self, "invalid") or type(self._editor).property(self._editor, "invalid") or self._editor._invalid)
        if type(self).isReadOnly(self):
            option.state |= QStyle.State_ReadOnly

    def _style_option(self):
        option = QStyleOptionSpinBox()
        type(self).initStyleOption(self, option)
        return option

    _focus_ring_for_text_input = True
    _focus_ring_option = _style_option

    def _part_at(self, point):
        option = self._style_option()
        for part in (QStyle.SC_SpinBoxUp, QStyle.SC_SpinBoxDown):
            if _virtual(type(self).style(self), "subControlRect")(QStyle.CC_SpinBox, option, part, self).contains(point):
                return part
        return QStyle.SC_None

    def _position_editor(self):
        edit_field = _virtual(type(self).style(self), "subControlRect")(QStyle.CC_SpinBox, self._style_option(),
                                                 QStyle.SC_SpinBoxEditField, self)
        type(self._editor).setGeometry(self._editor, edit_field)

    def mousePressEvent(self, event):
        """Step once on press and arm press auto-repeat."""
        part = self._part_at(event.pos())
        if event.button() != Qt.LeftButton or not part:
            event.ignore()
            return
        self._hover_part = self._pressed_part = part
        if _virtual(self, "stepEnabled")() & int(part) and not self._read_only:
            self._held_step = 1 if part == QStyle.SC_SpinBoxUp else -1
            self._repeat_count = 0
            _virtual(self, "stepBy")(self._held_step)
            self._repeat.start(300)
        self._request_update()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        """Treat a second button click as another spin press."""
        _virtual(self, "mousePressEvent")(event)

    def mouseMoveEvent(self, event):
        """Track the active step button while the pointer moves."""
        part = self._part_at(event.pos())
        if part != self._hover_part:
            self._hover_part = part
            self._request_update()
        if self._held_step:
            expected = QStyle.SC_SpinBoxUp if self._held_step > 0 else QStyle.SC_SpinBoxDown
            if part == expected and not self._repeat.isActive():
                self._repeat.start(300)
            elif part != expected:
                self._repeat.stop()
        event.accept()

    def _repeat_step(self):
        if not type(self).isEnabled(self) or not self._held_step:
            self._stop_repeat()
            return
        _virtual(self, "stepBy")(self._held_step)
        self._repeat_count += 1
        self._repeat.start(max(30, 100 - self._repeat_count * 5) if self._accelerated else 100)

    def _stop_repeat(self):
        type(self._repeat).stop(self._repeat)
        self._held_step = 0

    def mouseReleaseEvent(self, event):
        """Stop step auto-repeat on release."""
        if event.button() == Qt.LeftButton:
            self._stop_repeat()
            self._request_update()
            event.accept()
        else:
            event.ignore()

    def leaveEvent(self, event):
        """Clear the spin-button hover state."""
        self._hover_part = QStyle.SC_None
        self._request_update()

    def hideEvent(self, event):
        """Stop any repeat when the control hides."""
        self._stop_repeat()

    def resizeEvent(self, event):
        """Fit the editor beside the step buttons."""
        self._position_editor()

    def changeEvent(self, event):
        """Update field geometry when the style or layout direction changes."""
        if event.type() in (QEvent.LayoutDirectionChange, QEvent.StyleChange):
            self._position_editor()
        if not type(self).isEnabled(self):
            self._stop_repeat()
        self._request_update()

    def paintEvent(self, event):
        """Draw the spin panel and step buttons."""
        with QPainter(self) as painter:
            _virtual(type(self).style(self), "drawComplexControl")(QStyle.CC_SpinBox, self._style_option(), painter, self)

    def minimumSizeHint(self):
        """Return the minimum useful field and button size."""
        editor = _virtual(self._editor, "minimumSizeHint")()
        return QSize(editor.width() + self._button_width(), editor.height())

    def sizeHint(self):
        """Return a comfortable size for the editable value."""
        hint = _virtual(self, "minimumSizeHint")()
        return QSize(max(hint.width(), 80), hint.height())

    def _button_width(self):
        option = self._style_option()
        field = _virtual(type(self).style(self), "subControlRect")(QStyle.CC_SpinBox, option, QStyle.SC_SpinBoxEditField, self)
        return max(0, type(self).width(self) - field.width())
