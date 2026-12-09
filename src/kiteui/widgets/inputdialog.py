"""Single-value dialogs built from standard editors."""

from kiteui.core import QEvent, Qt

from .abstractspinbox import QAbstractSpinBox
from .combobox import QComboBox
from .dialog import QDialog
from .dialogbuttonbox import QDialogButtonBox
from .label import QLabel
from .layout import QVBoxLayout
from .lineedit import QLineEdit
from .spinbox import QDoubleSpinBox, QSpinBox


class QInputDialog(QDialog):
    """Prompt for a text, numeric, or list value using a standard editor."""

    def __init__(self, parent=None, flags=Qt.WindowType(0)):
        super().__init__(parent, flags)
        self._root = QVBoxLayout(self)
        self._label = QLabel(self)
        self._root.addWidget(self._label)
        self._editor = None
        self._buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        self._buttons.button(QDialogButtonBox.Ok).setDefault(True)
        self._root.addWidget(self._buttons)

    def setLabelText(self, text):
        """Set the prompt shown above the editor."""
        self._label.setText(text)

    def labelText(self):
        """Return the prompt displayed above the editor."""
        return self._label.text()

    def _set_editor(self, editor):
        self._editor = editor
        editor.setMinimumWidth(220)
        self._label.setBuddy(editor)
        self._root.insertWidget(1, editor)
        if isinstance(editor, QAbstractSpinBox):
            editor.lineEdit().installEventFilter(self)
        if isinstance(editor, QComboBox) and editor.isEditable():
            editor.lineEdit().installEventFilter(self)

    def showEvent(self, event):
        """Focus the editor and select an initial text or numeric value."""
        editor = self._editor
        if editor is not None:
            editor.setFocus()
            if hasattr(editor, "selectAll"):
                editor.selectAll()
            elif isinstance(editor, QComboBox) and editor.isEditable():
                editor.lineEdit().selectAll()

    def eventFilter(self, watched, event):
        """Confirm edited numeric and combo values on Enter."""
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Enter, Qt.Key_Return):
            self.accept()
            event.accept()
            return True
        return False

    def _run(self, title, label, editor, getter, original):
        self.setWindowTitle(title)
        self.setLabelText(label)
        self._set_editor(editor)
        try:
            ok = self.exec_() == self.Accepted
            return (getter() if ok else original), ok
        finally:
            self.deleteLater()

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
        """Prompt for plain text using the available text editor."""
        dialog = QInputDialog(parent, flags)
        try:
            from .plaintextedit import QPlainTextEdit
        except ModuleNotFoundError as error:
            if error.name != f"{__package__}.plaintextedit":
                raise
            editor = QLineEdit(text, dialog)
            getter = editor.text
        else:
            editor = QPlainTextEdit(dialog)
            editor.setPlainText(text)
            getter = editor.toPlainText
        editor.setInputMethodHints(inputMethodHints)
        return dialog._run(title, label, editor, getter, text)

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
        super().accept()
