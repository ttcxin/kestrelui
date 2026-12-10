"""Single-value dialogs built from standard editors."""

from enum import IntEnum

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QSignalBlocker, Qt, Signal

from .abstractspinbox import QAbstractSpinBox
from .combobox import QComboBox
from .dialog import QDialog
from .dialogbuttonbox import QDialogButtonBox
from .label import QLabel
from .layout import QVBoxLayout
from .lineedit import QLineEdit
from .plaintextedit import QPlainTextEdit
from .spinbox import QDoubleSpinBox, QSpinBox


class QInputDialog(QDialog):
    """Prompt for a text, numeric, or list value using a standard editor."""

    class InputMode(IntEnum):
        """Select the type of value to collect."""

        TextInput, IntInput, DoubleInput = range(3)

    TextInput, IntInput, DoubleInput = InputMode
    textValueChanged = Signal(str)
    textValueSelected = Signal(str)
    intValueChanged = Signal(int)
    intValueSelected = Signal(int)
    doubleValueChanged = Signal(float)
    doubleValueSelected = Signal(float)

    def __init__(self, parent=None, flags=Qt.WindowType(0)):
        super().__init__(parent, flags)
        self._root = QVBoxLayout(self)
        self._label = QLabel(self)
        type(self._root).addWidget(self._root, self._label)
        self._editor = None
        self._mode = self.TextInput
        self._mode_editors = {}
        self._combo = None
        self._buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        _signal(self._buttons, "accepted").connect(_virtual(self, "accept"))
        _signal(self._buttons, "rejected").connect(_virtual(self, "reject"))
        _class_method(type(self._buttons).button(self._buttons, QDialogButtonBox.Ok), "setDefault")(True)
        type(self._root).addWidget(self._root, self._buttons)

    def setLabelText(self, text):
        """Set the prompt shown above the editor."""
        self._label.setText(text)

    def labelText(self):
        """Return the prompt displayed above the editor."""
        return self._label.text()

    def inputMode(self):
        """Return the type of input currently displayed."""
        return self._mode

    def setInputMode(self, mode):
        """Switch editors while retaining the value previously entered in each."""
        self._activate_mode(mode)

    def _activate_mode(self, mode):
        self._mode = self.InputMode(mode)
        editor = self._editor_for(self._mode)
        self._set_editor(editor)
        return editor

    def _editor_for(self, mode):
        if mode == self.TextInput and self._combo is not None and self._combo.count():
            return self._combo
        if mode not in self._mode_editors:
            editor_type, signal, changed = {
                self.TextInput: (QLineEdit, "textChanged", _signal(self, "textValueChanged")),
                self.IntInput: (QSpinBox, "valueChanged", _signal(self, "intValueChanged")),
                self.DoubleInput: (QDoubleSpinBox, "valueChanged", _signal(self, "doubleValueChanged")),
            }[mode]
            editor = self._mode_editors[mode] = editor_type(self)
            type(editor).hide(editor)
            getattr(editor, signal).connect(changed)
        return self._mode_editors[mode]

    def textValue(self):
        """Return the retained text entry."""
        editor = self._editor_for(self.TextInput)
        return editor.currentText() if editor is self._combo else editor.text()

    def setTextValue(self, text):
        """Switch to text input and set the entry."""
        editor = self._activate_mode(self.TextInput)
        if editor is self._combo:
            editor.setCurrentText(text)
        else:
            editor.setText(text)

    def setTextEchoMode(self, mode):
        """Switch to text input and configure how the line edit displays text."""
        self._activate_mode(self.TextInput)
        self._mode_editors[self.TextInput].setEchoMode(mode)

    def setComboBoxItems(self, items):
        """Switch to text input and offer the given choices in a combo box."""
        previous_text = QInputDialog.textValue(self)
        if self._combo is None:
            self._combo = QComboBox(self)
            self._combo.hide()
            self._combo.currentTextChanged.connect(_signal(self, "textValueChanged"))
        combo = self._combo
        with QSignalBlocker(combo):
            combo.clear()
            combo.addItems(items)
            combo.setCurrentText(previous_text)
        editor = self._activate_mode(self.TextInput)
        if editor is not combo:
            with QSignalBlocker(editor):
                editor.setText(previous_text)
        elif combo.currentText() != previous_text:
            _signal(self, "textValueChanged").emit(combo.currentText())

    def intValue(self):
        """Return the retained integer entry."""
        return self._editor_for(self.IntInput).value()

    def setIntValue(self, value):
        """Switch to integer input and set the value within its range."""
        self._activate_mode(self.IntInput).setValue(value)

    def setIntRange(self, minimum, maximum):
        """Switch to integer input and set both bounds."""
        self._activate_mode(self.IntInput).setRange(minimum, maximum)

    def setIntMinimum(self, minimum):
        """Switch to integer input and set the lower bound."""
        self._activate_mode(self.IntInput).setMinimum(minimum)

    def setIntMaximum(self, maximum):
        """Switch to integer input and set the upper bound."""
        self._activate_mode(self.IntInput).setMaximum(maximum)

    def setIntStep(self, step):
        """Switch to integer input and set the increment."""
        self._activate_mode(self.IntInput).setSingleStep(step)

    def doubleValue(self):
        """Return the retained decimal entry."""
        return self._editor_for(self.DoubleInput).value()

    def setDoubleValue(self, value):
        """Switch to decimal input and set the value within its range."""
        self._activate_mode(self.DoubleInput).setValue(value)

    def setDoubleRange(self, minimum, maximum):
        """Switch to decimal input and set both bounds."""
        self._activate_mode(self.DoubleInput).setRange(minimum, maximum)

    def setDoubleMinimum(self, minimum):
        """Switch to decimal input and set the lower bound."""
        self._activate_mode(self.DoubleInput).setMinimum(minimum)

    def setDoubleMaximum(self, maximum):
        """Switch to decimal input and set the upper bound."""
        self._activate_mode(self.DoubleInput).setMaximum(maximum)

    def setDoubleDecimals(self, decimals):
        """Switch to decimal input and set the number of fractional digits."""
        self._activate_mode(self.DoubleInput).setDecimals(decimals)

    def setDoubleStep(self, step):
        """Switch to decimal input and set the increment."""
        self._activate_mode(self.DoubleInput).setSingleStep(step)

    def _set_editor(self, editor):
        if editor is self._editor:
            return
        transfer_focus = self._editor is not None and self._editor.hasFocus()
        if self._editor is not None:
            self._root.removeWidget(self._editor)
            self._editor.hide()
        self._editor = editor
        type(editor).setMinimumWidth(editor, 220)
        type(self._label).setBuddy(self._label, editor)
        type(self._root).insertWidget(self._root, 1, editor)
        type(editor).show(editor)
        if isinstance(editor, QPlainTextEdit):
            editor.installEventFilter(self)
        if isinstance(editor, QAbstractSpinBox):
            editor.lineEdit().installEventFilter(self)
        if isinstance(editor, QComboBox) and editor.isEditable():
            editor.lineEdit().installEventFilter(self)
        if transfer_focus:
            editor.setFocus()

    def showEvent(self, event):
        """Focus the editor and select an initial text or numeric value."""
        if self._editor is None:
            type(self).setInputMode(self, self._mode)
        editor = self._editor
        if editor is not None:
            type(editor).setFocus(editor)
            if hasattr(editor, "selectAll"):
                type(editor).selectAll(editor)
            elif isinstance(editor, QComboBox) and editor.isEditable():
                editor.lineEdit().selectAll()

    def eventFilter(self, watched, event):
        """Confirm single-line input on Enter and multiline input on Ctrl+Enter."""
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Enter, Qt.Key_Return):
            if isinstance(watched, QPlainTextEdit) and not event.modifiers() & Qt.ControlModifier:
                return False
            _virtual(self, "accept")()
            event.accept()
            return True
        return False

    def _run(self, title, label, editor, getter, original):
        type(self).setWindowTitle(self, title)
        type(self).setLabelText(self, label)
        self._set_editor(editor)
        try:
            ok = type(self).exec_(self) == self.Accepted
            return (getter() if ok else original), ok
        finally:
            type(self).deleteLater(self)

    @staticmethod
    def getText(parent, title, label, echo=QLineEdit.Normal, text="", flags=Qt.WindowType(0),
                inputMethodHints=Qt.ImhNone):
        """Prompt for text with the supplied echo mode."""
        dialog = QInputDialog(parent, flags)
        editor = QLineEdit(text, dialog)
        editor.setEchoMode(echo)
        editor.setInputMethodHints(inputMethodHints)
        return dialog._run(title, label, editor, editor.text, text)

    @staticmethod
    def getMultiLineText(parent, title, label, text="", flags=Qt.WindowType(0), inputMethodHints=Qt.ImhNone):
        """Prompt for plain text. Return adds a line and Ctrl+Return accepts."""
        dialog = QInputDialog(parent, flags)
        editor = QPlainTextEdit(dialog)
        editor.setPlainText(text)
        editor.setInputMethodHints(inputMethodHints)
        return dialog._run(title, label, editor, editor.toPlainText, text)

    @staticmethod
    def getInt(parent, title, label, value=0, min=-2147483647, max=2147483647, step=1,
               flags=Qt.WindowType(0)):
        """Prompt for an integer within the supplied bounds."""
        dialog = QInputDialog(parent, flags)
        spin = QSpinBox(dialog)
        spin.setRange(min, max)
        spin.setSingleStep(step)
        spin.setValue(value)
        return dialog._run(title, label, spin, spin.value, spin.value())

    @staticmethod
    def getDouble(parent, title, label, value=0.0, min=-2147483647.0, max=2147483647.0, decimals=1,
                  flags=Qt.WindowType(0), step=1.0):
        """Prompt for a decimal value within the supplied bounds."""
        dialog = QInputDialog(parent, flags)
        spin = QDoubleSpinBox(dialog)
        spin.setDecimals(decimals)
        spin.setRange(min, max)
        spin.setSingleStep(step)
        spin.setValue(value)
        return dialog._run(title, label, spin, spin.value, spin.value())

    @staticmethod
    def getItem(parent, title, label, items, current=0, editable=True, flags=Qt.WindowType(0),
                inputMethodHints=Qt.ImhNone):
        """Prompt for a list entry or a user-entered value."""
        dialog = QInputDialog(parent, flags)
        combo = QComboBox(dialog)
        combo.addItems(items)
        combo.setCurrentIndex(current)
        combo.setEditable(editable)
        if editable:
            combo.lineEdit().setInputMethodHints(inputMethodHints)
        return dialog._run(title, label, combo, combo.currentText, combo.currentText())

    def accept(self):
        """Commit a numeric editor's pending value before finishing."""
        if isinstance(self._editor, QAbstractSpinBox):
            self._editor.interpretText()
        if self._editor is not None and (
            self._editor is self._combo or self._editor is self._mode_editors.get(self._mode)
        ):
            getter, selected = {
                self.TextInput: (QInputDialog.textValue, _signal(self, "textValueSelected")),
                self.IntInput: (QInputDialog.intValue, _signal(self, "intValueSelected")),
                self.DoubleInput: (QInputDialog.doubleValue, _signal(self, "doubleValueSelected")),
            }[self._mode]
            selected.emit(getter(self))
        super().accept()
