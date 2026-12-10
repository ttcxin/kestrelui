"""Modal questions, notifications, and expandable message details."""

from enum import IntEnum

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QSize, Qt, Signal
from kestrelui.gui import QFont, QPainter, QPixmap

from .dialog import QDialog
from .dialogbuttonbox import QDialogButtonBox
from .label import QLabel
from .layout import QHBoxLayout, QVBoxLayout
from .pushbutton import QPushButton
from .scrollarea import QScrollArea
from .style import QStyleOption
from .style.kestrel._dialogs import MESSAGE_ICON
from .widget import QWidget


class _MessageIcon(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self._appearance = (None, None)
        self._pixmap = None
        type(self).setFixedSize(self, 32, 32)

    def sizeHint(self):
        """Return the standard large glyph size."""
        return QSize(32, 32)

    def paintEvent(self, event):
        """Draw the standard glyph or the supplied pixmap."""
        option = QStyleOption()
        option.initFrom(self)
        with QPainter(self) as painter:
            if self._pixmap is not None:
                painter.drawPixmap(type(self).rect(self), self._pixmap)
            else:
                type(self).style(self).drawPrimitive(MESSAGE_ICON, option, painter, self)


class QMessageBox(QDialog):
    """Display a message and return the chosen command."""

    class Icon(IntEnum):
        """Standard message symbology."""
        NoIcon = 0
        Information = 1
        Warning = 2
        Critical = 3
        Question = 4

    NoIcon, Information, Warning, Critical, Question = Icon
    StandardButton = QDialogButtonBox.StandardButton
    StandardButtons = StandardButton
    ButtonRole = QDialogButtonBox.ButtonRole
    NoButton = StandardButton.NoButton
    locals().update(StandardButton.__members__)
    (InvalidRole, AcceptRole, RejectRole, DestructiveRole, ActionRole, HelpRole,
     YesRole, NoRole, ResetRole, ApplyRole) = ButtonRole
    buttonClicked = Signal(object)

    def __init__(self, *args, icon=NoIcon, title="", text="", buttons=NoButton, parent=None,
                 flags=Qt.WindowType(0)):
        if args and (isinstance(args[0], QWidget) or args[0] is None):
            parent = args[0]
            if len(args) > 1:
                flags = args[1]
        elif args:
            values = [icon, title, text, buttons, parent, flags]
            if len(args) > len(values):
                raise TypeError("invalid message box constructor")
            values[:len(args)] = args
            icon, title, text, buttons, parent, flags = values
        super().__init__(parent, flags)
        self._clicked = self._escape = self._default = self._checkbox = None
        self._auto_ok = True
        type(self).setWindowTitle(self, title)
        type(self).setModal(self, True)
        self._root = QVBoxLayout(self)
        row = QHBoxLayout()
        type(self._root).addLayout(self._root, row)
        self._image = _MessageIcon(self)
        type(row).addWidget(row, self._image, 0, Qt.AlignTop)
        texts = QVBoxLayout()
        type(row).addLayout(row, texts, 1)
        self._text = QLabel(self)
        heading = type(self._text).font(self._text)
        heading.setPixelSize(15)
        heading.setWeight(QFont.DemiBold)
        type(self._text).setFont(self._text, heading)
        type(self._text).setWordWrap(self._text, True)
        type(self._text).setMinimumWidth(self._text, 200)
        self._information = QLabel(self)
        type(self._information).setWordWrap(self._information, True)
        type(texts).addWidget(texts, self._text)
        type(texts).addWidget(texts, self._information)
        self._details = QLabel(self)
        type(self._details).setTextFormat(self._details, Qt.PlainText)
        type(self._details).setTextInteractionFlags(self._details, Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        type(self._details).setWordWrap(self._details, True)
        type(self._details).setAlignment(self._details, Qt.AlignLeading | Qt.AlignTop)
        type(self._details).setMargin(self._details, 8)
        self._detail_area = QScrollArea(self)
        type(self._detail_area).setWidget(self._detail_area, self._details)
        type(self._detail_area).setWidgetResizable(self._detail_area, True)
        type(self._detail_area).setFixedHeight(self._detail_area, 128)
        type(self._root).addWidget(self._root, self._detail_area)
        type(self._detail_area).hide(self._detail_area)
        self._buttons = QDialogButtonBox(self)
        _signal(self._buttons, "clicked").connect(self._button_clicked)
        type(self._root).addWidget(self._root, self._buttons)
        self._details_button = QPushButton("Show Details…", self._buttons)
        type(self._details_button).setAutoDefault(self._details_button, False)
        _signal(self._details_button, "clicked").connect(self._toggle_details)
        type(self).setDetailedText(self, "")
        type(self).setText(self, text)
        type(self).setInformativeText(self, "")
        type(self).setIcon(self, icon)
        type(self).setStandardButtons(self, buttons)

    def text(self):
        """Return the headline message."""
        return self._text.text()

    def setText(self, text):
        """Set the headline message."""
        type(self._text).setText(self._text, text)

    def informativeText(self):
        """Return the supplementary message."""
        return self._information.text()

    def setInformativeText(self, text):
        """Set the supplementary message."""
        type(self._information).setText(self._information, text)
        _virtual(self._information, "setVisible")(bool(text))

    def detailedText(self):
        """Return the plain-text details."""
        return self._details.text()

    def setDetailedText(self, text):
        """Set the details and enable the toggle when details are present."""
        type(self._details).setText(self._details, text)
        has_button = self._details_button in type(self._buttons).buttons(self._buttons)
        if text and not has_button:
            self._buttons.addButton(self._details_button, self.ActionRole)
        elif not text and has_button:
            self._buttons.removeButton(self._details_button)
            self._details_button.setParent(self._buttons)
        _virtual(self._details_button, "setVisible")(bool(text))
        if not text:
            type(self._detail_area).hide(self._detail_area)
            type(self._details_button).setText(self._details_button, "Show Details…")

    def _toggle_details(self):
        visible = self._detail_area.isHidden()
        self._detail_area.setVisible(visible)
        self._details_button.setText("Hide Details…" if visible else "Show Details…")
        self._root.activate()
        type(self).adjustSize(self)

    def textFormat(self):
        """Return the headline's text format."""
        return self._text.textFormat()

    def setTextFormat(self, format):
        """Choose plain, rich, or autodetected formatting for the headline."""
        self._text.setTextFormat(format)

    def textInteractionFlags(self):
        """Return the headline's text interaction options."""
        return self._text.textInteractionFlags()

    def setTextInteractionFlags(self, flags):
        """Set the headline's text interaction options."""
        self._text.setTextInteractionFlags(flags)

    def icon(self):
        """Return the selected standard message icon."""
        return self._icon

    def setIcon(self, icon):
        """Choose the standard message glyph."""
        self._icon = self.Icon(icon)
        self._image._appearance = ((None, None), ("info", "accent"), ("warning", "warning"),
                                   ("critical", "danger"), ("question", "accent"))[self._icon]
        self._image._pixmap = None
        _virtual(self._image, "setVisible")(self._icon != self.NoIcon)
        type(self._image).update(self._image)

    def iconPixmap(self):
        """Return the custom icon or render the standard icon."""
        if self._image._pixmap is not None:
            return QPixmap(self._image._pixmap)
        return self._image.grab() if self._icon != self.NoIcon else QPixmap()

    def setIconPixmap(self, pixmap):
        """Replace the standard glyph with a custom pixmap."""
        self._icon = self.NoIcon
        self._image._pixmap = QPixmap(pixmap)
        self._image.setVisible(not pixmap.isNull())
        self._image.update()

    def standardButtons(self):
        """Return the flags identifying standard buttons."""
        return self._buttons.standardButtons()

    def setStandardButtons(self, buttons):
        """Replace the standard buttons."""
        type(self._buttons).setStandardButtons(self._buttons, buttons)
        if buttons:
            self._auto_ok = False
        for button in type(self).buttons(self):
            if isinstance(button, QPushButton):
                button.setAutoDefault(False)
        if self._default not in type(self).buttons(self):
            self._default = None
        if self._escape not in type(self).buttons(self):
            self._escape = None

    def addButton(self, button, role=None):
        """Add a standard, labelled, or custom button."""
        actual = type(self._buttons).addButton(self._buttons, button, role)
        presented = actual if actual is not None else button
        if isinstance(presented, QPushButton):
            type(presented).setAutoDefault(presented, False)
        self._auto_ok = False
        return actual

    def removeButton(self, button):
        """Remove the specified button."""
        self._buttons.removeButton(button)
        if self._default is button:
            self._default = None
        if self._escape is button:
            self._escape = None

    def button(self, button):
        """Return the push button for a standard command."""
        return self._buttons.button(button)

    def buttons(self):
        """Return the buttons, excluding the internal details toggle."""
        return [button for button in type(self._buttons).buttons(self._buttons) if button is not self._details_button]

    def standardButton(self, button):
        """Return the standard identity of a button."""
        return self._buttons.standardButton(button)

    def buttonRole(self, button):
        """Return the semantic role of a button."""
        return self._buttons.buttonRole(button)

    def clickedButton(self):
        """Return the command button that closed the box."""
        return self._clicked

    def defaultButton(self):
        """Return the explicitly chosen default button."""
        return self._default

    def setDefaultButton(self, button):
        """Choose the button activated by Enter."""
        button = type(self).button(self, button) if isinstance(button, (int, self.StandardButton)) else button
        if button is None or button in type(self).buttons(self):
            old = self._default
            self._default = button
            if old is not None and old is not button and not old._deleted:
                old.setDefault(False)
            if button is not None:
                button.setDefault(True)
                button.setFocus()

    def escapeButton(self):
        """Return the explicitly chosen escape button."""
        return self._escape

    def setEscapeButton(self, button):
        """Choose the button activated by Escape."""
        button = type(self).button(self, button) if isinstance(button, (int, self.StandardButton)) else button
        if button is None or button in type(self).buttons(self):
            self._escape = button

    def checkBox(self):
        """Return the optional check box."""
        return self._checkbox

    def setCheckBox(self, checkbox):
        """Place a check box below the message."""
        if checkbox is self._checkbox:
            return
        if self._checkbox is not None:
            self._root.removeWidget(self._checkbox)
            self._checkbox.hide()
            self._checkbox.setParent(None)
        self._checkbox = checkbox
        if checkbox is not None:
            self._root.insertWidget(1, checkbox)
            checkbox.show()

    def _button_clicked(self, button):
        if button is self._details_button:
            return
        self._clicked = button
        standard = type(self).standardButton(self, button)
        _signal(self, "buttonClicked").emit(button)
        if not self._deleted:
            _virtual(self, "done")(standard or type(self).buttons(self).index(button))

    def _detected_escape(self):
        if self._escape is not None:
            return self._escape
        buttons = type(self).buttons(self)
        if len(buttons) == 1:
            return buttons[0]
        cancel = type(self).button(self, self.Cancel)
        if cancel is not None:
            return cancel
        for role in (self.RejectRole, self.NoRole):
            matching = [button for button in buttons if type(self).buttonRole(self, button) == role]
            if len(matching) == 1:
                return matching[0]
        return None

    def reject(self):
        """Activate the inferred escape command when one is available."""
        escape = self._detected_escape()
        if escape is not None:
            escape.click()
        elif not type(self).buttons(self):
            super().reject()

    def showEvent(self, event):
        """Prepare the automatic OK and default choices before showing."""
        self._clicked = None
        if self._auto_ok and not type(self).buttons(self):
            type(self).addButton(self, self.Ok)
        default = self._default or next((button for button in self._buttons._ordered()
                                         if button is not self._details_button and isinstance(button, QPushButton)), None)
        if default is not None:
            type(default).setDefault(default, True)
            type(default).setFocus(default)

    @classmethod
    def _standard(cls, icon, parent, title, text, buttons, defaultButton):
        box = cls(icon, title, text, buttons, parent)
        try:
            box.setDefaultButton(defaultButton)
            return cls.StandardButton(box.exec_())
        finally:
            box.deleteLater()

    @staticmethod
    def information(parent, title, text, buttons=Ok, defaultButton=NoButton):
        """Show an informational message and return the selected flag."""
        return QMessageBox._standard(QMessageBox.Information, parent, title, text, buttons, defaultButton)

    @staticmethod
    def warning(parent, title, text, buttons=Ok, defaultButton=NoButton):
        """Show a warning and return the selected flag."""
        return QMessageBox._standard(QMessageBox.Warning, parent, title, text, buttons, defaultButton)

    @staticmethod
    def critical(parent, title, text, buttons=Ok, defaultButton=NoButton):
        """Show an error and return the selected flag."""
        return QMessageBox._standard(QMessageBox.Critical, parent, title, text, buttons, defaultButton)

    @staticmethod
    def question(parent, title, text, buttons=Yes | No, defaultButton=NoButton):
        """Ask a question and return the selected flag."""
        return QMessageBox._standard(QMessageBox.Question, parent, title, text, buttons, defaultButton)

    @staticmethod
    def about(parent, title, text):
        """Show an informational about dialog."""
        QMessageBox.information(parent, title, text)

    @staticmethod
    def aboutQt(parent, title="About KestrelUI"):
        """Display an about dialog for the KestrelUI toolkit."""
        QMessageBox.about(parent, title or "About KestrelUI", "About KestrelUI\nA Python GUI toolkit.")
