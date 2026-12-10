"""Page navigation, field binding, and dialog controls for guided workflows."""

from dataclasses import dataclass
from enum import IntEnum, IntFlag

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, Qt, Signal, delete
from kestrelui.gui import QFont, QPalette
from kestrelui.gui.keysequence import _platform

from ._buttons_properties import _ButtonProperties as _WidgetProperties
from .abstractbutton import QAbstractButton
from .abstractspinbox import QAbstractSpinBox
from .combobox import QComboBox
from .dialog import QDialog
from .label import QLabel
from .layout import QHBoxLayout, QVBoxLayout
from .lineedit import QLineEdit
from .pushbutton import QPushButton
from .stackedwidget import QStackedWidget
from .widget import QWidget

_DEFAULT_FIELDS = {
    QAbstractButton: ("checked", "toggled"),
    QAbstractSpinBox: ("value", "valueChanged"),
    QComboBox: ("currentIndex", "currentIndexChanged"),
    QLineEdit: ("text", "textChanged"),
}


def _name(value):
    return value.decode() if isinstance(value, bytes) else value


@dataclass
class _Field:
    widget: QWidget
    name: str
    mandatory: bool
    initial: object = None

    def read(self):
        getter = getattr(self.widget, self.name, None)
        return getter() if callable(getter) else self.widget.property(self.name)

    def write(self, value):
        setter = getattr(self.widget, "set" + self.name[:1].upper() + self.name[1:], None)
        if callable(setter):
            setter(value)
        else:
            self.widget.setProperty(self.name, value)

    def complete(self):
        acceptable = getattr(self.widget, "hasAcceptableInput", None)
        return self.read() != self.initial and (acceptable is None or acceptable())


class QWizardPage(_WidgetProperties, QWidget):
    """One page with optional fields, validation and navigation hooks."""

    _property_readers = {"title": None, "subTitle": None}
    completeChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._wizard = None
        self._title = self._subtitle = ""
        self._commit = self._final = False
        self._button_texts = {}
        self._registered_fields = {}
        self._last_complete = True

    def wizard(self):
        """Return the wizard that owns this page."""
        return self._wizard

    def title(self):
        """Return the title displayed above the page contents."""
        return self._title

    def setTitle(self, title):
        """Set the page's title."""
        self._title = str(title)
        self._refresh_wizard()

    def subTitle(self):
        """Return the optional description above the page contents."""
        return self._subtitle

    def setSubTitle(self, subTitle):
        """Set the page's description."""
        self._subtitle = str(subTitle)
        self._refresh_wizard()

    def _refresh_wizard(self):
        if self._wizard is not None:
            self._wizard._refresh()

    def registerField(self, name, widget, property=None, changedSignal=None):
        """Bind a field to a widget property, with a trailing asterisk marking it mandatory."""
        mandatory = name.endswith("*")
        name = name[:-1] if mandatory else name
        if name in self._registered_fields or (self._wizard is not None and self._wizard._lookup(name)):
            return
        default = next((spec for cls, spec in _DEFAULT_FIELDS.items() if isinstance(widget, cls)), (None, None))
        prop = _name(property) if property is not None else default[0]
        if not prop:
            raise ValueError("registerField requires a property name for this widget")
        signal = changedSignal
        if signal is None and prop == default[0]:
            signal = default[1]
        if isinstance(signal, (str, bytes)):
            signal = getattr(widget, _name(signal).lstrip("12").split("(", 1)[0])
        field = _Field(widget, prop, mandatory)
        field.initial = field.read()
        self._registered_fields[name] = field
        if signal is not None:
            signal.connect(self._field_changed)
        widget.destroyed.connect(self._field_destroyed)
        self._update_complete()

    def _field_changed(self):
        changed = self._update_complete()
        if not changed and self._wizard is not None and self._wizard.currentPage() is self:
            self._wizard._refresh()

    def _field_destroyed(self, widget):
        self._registered_fields = {name: field for name, field in self._registered_fields.items()
                                   if field.widget is not widget}
        if not self._destroying and (self._wizard is None or not self._wizard._destroying):
            self._field_changed()

    def _update_complete(self):
        complete = bool(_virtual(self, "isComplete")())
        if complete != self._last_complete:
            self._last_complete = complete
            _signal(self, "completeChanged").emit()
            return True
        return False

    def field(self, name):
        """Read a field by its registered name."""
        if self._wizard is not None:
            return self._wizard.field(name)
        field = self._registered_fields.get(name)
        return field.read() if field else None

    def setField(self, name, value):
        """Write a field by its registered name."""
        if self._wizard is not None:
            self._wizard.setField(name, value)
        elif name in self._registered_fields:
            self._registered_fields[name].write(value)
            self._update_complete()

    def initializePage(self):
        """Populate page defaults before the page is entered."""

    def cleanupPage(self):
        """Restore the field values recorded before page initialization."""
        for field in tuple(self._registered_fields.values()):
            field.write(field.initial)
        self._update_complete()

    def validatePage(self):
        """Return whether navigation or completion may proceed."""
        return True

    def isComplete(self):
        """Return whether every mandatory field differs from its initial value."""
        return all(field.complete() for field in self._registered_fields.values() if field.mandatory)

    def nextId(self):
        """Return the next higher page ID, or -1 at the end."""
        wizard = self._wizard
        if wizard is None:
            return -1
        current = next((i for i in wizard.pageIds() if wizard.page(i) is self), -1)
        return next((i for i in wizard.pageIds() if i > current), -1)

    def isCommitPage(self):
        """Return whether the page uses a Commit action."""
        return self._commit

    def setCommitPage(self, commitPage):
        """Choose whether advancing uses the Commit button."""
        self._commit = bool(commitPage)
        self._refresh_wizard()

    def isFinalPage(self):
        """Return whether the wizard may finish here."""
        return self._final or _virtual(self, "nextId")() == -1

    def setFinalPage(self, finalPage):
        """Allow finishing on this page even if more pages follow."""
        self._final = bool(finalPage)
        self._refresh_wizard()

    def buttonText(self, which):
        """Return the page's label override for a wizard button."""
        return self._button_texts.get(which, "")

    def setButtonText(self, which, text):
        """Set a page-specific wizard button label."""
        self._button_texts[which] = str(text)
        self._refresh_wizard()


class QWizard(_WidgetProperties, QDialog):
    """Run a sequence of pages with shared fields and platform-ordered buttons."""

    _property_readers = dict.fromkeys((
        "currentId", "startId", "options", "wizardStyle", "titleFormat",
        "subTitleFormat",
    ))

    class WizardStyle(IntEnum):
        """Accepted navigation appearance preferences."""
        ClassicStyle = 0
        ModernStyle = 1
        MacStyle = 2
        AeroStyle = 3

    class WizardButton(IntEnum):
        """Roles for wizard footer buttons."""
        BackButton = 0
        NextButton = 1
        CommitButton = 2
        FinishButton = 3
        CancelButton = 4
        HelpButton = 5
        CustomButton1 = 6
        CustomButton2 = 7
        CustomButton3 = 8
        Stretch = 9
        NoButton = 10

    class WizardOption(IntFlag):
        """Control navigation and footer button availability."""
        IndependentPages = 0x000001
        IgnoreSubTitles = 0x000002
        ExtendedWatermarkPixmap = 0x000004
        NoDefaultButton = 0x000008
        NoBackButtonOnStartPage = 0x000010
        NoBackButtonOnLastPage = 0x000020
        DisabledBackButtonOnLastPage = 0x000040
        HaveNextButtonOnLastPage = 0x000080
        HaveFinishButtonOnEarlyPages = 0x000100
        NoCancelButton = 0x000200
        CancelButtonOnLeft = 0x000400
        HaveHelpButton = 0x000800
        HelpButtonOnRight = 0x001000
        HaveCustomButton1 = 0x002000
        HaveCustomButton2 = 0x004000
        HaveCustomButton3 = 0x008000
        NoCancelButtonOnLastPage = 0x010000
        StretchBanner = 0x020000

    WizardOptions = WizardOption
    currentIdChanged = Signal(int)
    pageAdded = Signal(int)
    pageRemoved = Signal(int)
    helpRequested = Signal()
    customButtonClicked = Signal(int)

    def __init__(self, parent=None, flags=Qt.WindowType(0)):
        super().__init__(parent, flags)
        self._pages = {}
        self._history = []
        self._initialized = set()
        self._start = None
        self._button_texts = {}
        self._platform_name = _platform()
        styles = {"windows": self.ModernStyle, "mac": self.MacStyle}
        self._wizard_style = styles.get(self._platform_name, self.ClassicStyle)
        self._options = self.WizardOptions(0)
        self._side_widget = None
        self._steps = False
        self._step_labels = {}
        type(self).setMinimumSize(self, 440, 280)
        column = QVBoxLayout(self)
        self._heading = QLabel("", self)
        font = QFont(type(self).font(self))
        font.setPixelSize(15)
        font.setWeight(QFont.DemiBold)
        type(self._heading).setFont(self._heading, font)
        type(self._heading).setWordWrap(self._heading, True)
        self._subheading = QLabel("", self)
        type(self._subheading).setForegroundRole(self._subheading, QPalette.PlaceholderText)
        type(self._subheading).setWordWrap(self._subheading, True)
        type(column).addWidget(column, self._heading)
        type(column).addWidget(column, self._subheading)
        self._body = QHBoxLayout()
        type(column).addLayout(column, self._body, 1)
        self._step_panel = QWidget(self)
        type(self._step_panel).setMinimumWidth(self._step_panel, 112)
        self._step_layout = QVBoxLayout(self._step_panel)
        type(self._step_layout).setContentsMargins(self._step_layout, 0, 4, 12, 0)
        type(self._body).addWidget(self._body, self._step_panel)
        self._stack = QStackedWidget(self)
        type(self._body).addWidget(self._body, self._stack, 1)
        self._footer = QHBoxLayout()
        type(column).addLayout(column, self._footer)
        self._buttons = {}
        self._button_layout = None
        actions = {
            self.BackButton: _class_method(self, "back"), self.NextButton: _class_method(self, "next"), self.CommitButton: _class_method(self, "next"),
            self.FinishButton: _virtual(self, "accept"), self.CancelButton: _virtual(self, "reject"), self.HelpButton: self._request_help,
        }
        for role in self.WizardButton:
            if role in (self.Stretch, self.NoButton):
                continue
            button = QPushButton(self)
            type(button).setAutoDefault(button, False)
            self._buttons[role] = button
            if role in actions:
                _signal(button, "clicked").connect(actions[role])
            else:
                _signal(button, "clicked").connect(lambda checked=False, which=role: _signal(self, "customButtonClicked").emit(which))
        self._arrange_buttons()
        self._refresh()

    def _request_help(self):
        _signal(self, "helpRequested").emit()

    def changeEvent(self, event):
        """Mirror the side panel and navigation footer when direction changes."""
        if event.type() == QEvent.LayoutDirectionChange and hasattr(self, "_footer"):
            direction = QHBoxLayout.RightToLeft if type(self).layoutDirection(self) == Qt.RightToLeft else QHBoxLayout.LeftToRight
            self._body.setDirection(direction)
            self._footer.setDirection(direction)
        super().changeEvent(event)

    def _arrange_buttons(self):
        while _virtual(self._footer, "count")():
            self._footer.takeAt(0)
        order = self._button_layout
        if order is None:
            order = [self.HelpButton, self.Stretch, self.BackButton, self.NextButton,
                     self.CommitButton, self.FinishButton, self.CancelButton]
            if type(self).testOption(self, self.CancelButtonOnLeft) or self._platform_name == "mac":
                order.remove(self.CancelButton)
                order.insert(2, self.CancelButton)
            if type(self).testOption(self, self.HelpButtonOnRight):
                order.remove(self.HelpButton)
                order.append(self.HelpButton)
            order[2:2] = [self.CustomButton1, self.CustomButton2, self.CustomButton3]
        previous = None
        for role in order:
            if role == self.Stretch:
                type(self._footer).addStretch(self._footer)
            elif role in self._buttons:
                button = self._buttons[role]
                type(self._footer).addWidget(self._footer, button)
                if previous is not None:
                    type(self).setTabOrder(previous, button)
                previous = button
        self._displayed_roles = set(order)

    def _refresh(self):
        page = type(self).currentPage(self)
        title = page.title() if page is not None else ""
        subtitle = page.subTitle() if page is not None and not type(self).testOption(self, self.IgnoreSubTitles) else ""
        type(self._heading).setText(self._heading, title)
        _virtual(self._heading, "setVisible")(bool(title))
        type(self._subheading).setText(self._subheading, subtitle)
        _virtual(self._subheading, "setVisible")(bool(subtitle))
        self._refresh_steps()
        next_page = _virtual(self, "nextId")() if page is not None else -1
        has_next = next_page in self._pages
        final = page is not None and page.isFinalPage()
        commit = has_next and page.isCommitPage()
        complete = page is not None and page.isComplete()
        can_back = len(self._history) > 1 and not self._pages[self._history[-2]].isCommitPage()
        visible = {
            self.BackButton: page is not None and not (
                (not can_back and len(self._history) == 1 and type(self).testOption(self, self.NoBackButtonOnStartPage))
                or (not has_next and type(self).testOption(self, self.NoBackButtonOnLastPage))),
            self.NextButton: (has_next and not commit) or (page is not None and type(self).testOption(self, self.HaveNextButtonOnLastPage)),
            self.CommitButton: commit,
            self.FinishButton: final or (page is not None and type(self).testOption(self, self.HaveFinishButtonOnEarlyPages)),
            self.CancelButton: not (type(self).testOption(self, self.NoCancelButton) or
                                    (final and type(self).testOption(self, self.NoCancelButtonOnLastPage))),
            self.HelpButton: type(self).testOption(self, self.HaveHelpButton),
            self.CustomButton1: type(self).testOption(self, self.HaveCustomButton1),
            self.CustomButton2: type(self).testOption(self, self.HaveCustomButton2),
            self.CustomButton3: type(self).testOption(self, self.HaveCustomButton3),
        }
        enabled = {
            self.BackButton: can_back and (has_next or not type(self).testOption(self, self.DisabledBackButtonOnLastPage)),
            self.NextButton: complete and has_next and not commit,
            self.CommitButton: complete and commit,
            self.FinishButton: complete and final,
        }
        default = (self.CommitButton if commit else self.NextButton) if has_next else self.FinishButton
        for role, button in self._buttons.items():
            text = page.buttonText(role) if page is not None and role in page._button_texts else type(self).buttonText(self, role)
            if type(button).text(button) != text:
                type(button).setText(button, text)
            showing = bool(visible.get(role) and role in self._displayed_roles)
            _virtual(button, "setVisible")(showing)
            type(button).setEnabled(button, enabled.get(role, True))
            type(button).setDefault(button, showing and role == default and not type(self).testOption(self, self.NoDefaultButton))
        if type(self).isVisible(self):
            type(self).layout(self).activate()

    def _refresh_steps(self):
        _virtual(self._step_panel, "setVisible")(self._steps and bool(self._pages) and self._side_widget is None)
        if not self._steps:
            return
        ids = type(self).pageIds(self)
        if ids != list(self._step_labels):
            while self._step_layout.count():
                item = self._step_layout.takeAt(0)
                if item.widget() is not None:
                    delete(item.widget())
            self._step_labels = {}
            for id in ids:
                label = QLabel("", self._step_panel)
                self._step_labels[id] = label
                self._step_layout.addWidget(label)
            self._step_layout.addStretch()
        for id, label in self._step_labels.items():
            current = id == type(self).currentId(self)
            label.setText(self._pages[id].title())
            label.setForegroundRole(QPalette.Highlight if current else QPalette.PlaceholderText)
            font = QFont(type(self).font(self))
            font.setWeight(QFont.DemiBold if current else QFont.Normal)
            label.setFont(font)

    def setStepPanelVisible(self, visible):
        """Toggle Kestrel's built-in list of page titles."""
        self._steps = bool(visible)
        self._refresh_steps()

    def sideWidget(self):
        """Return the optional custom side widget."""
        return self._side_widget

    def setSideWidget(self, widget):
        """Show a custom side widget beside the page contents."""
        if widget is self._side_widget:
            return
        if self._side_widget is not None:
            self._body.removeWidget(self._side_widget)
            self._side_widget.hide()
        self._side_widget = widget
        if widget is not None:
            self._body.insertWidget(0, widget)
            type(widget).show(widget)
        self._refresh_steps()

    def page(self, id):
        """Return a page by ID, or None."""
        return self._pages.get(id)

    def pageIds(self):
        """Return the registered page IDs in ascending order."""
        return sorted(self._pages)

    def addPage(self, page):
        """Add a page under the next available ID."""
        id = max(self._pages, default=-1) + 1
        type(self).setPage(self, id, page)
        return id

    def setPage(self, id, page):
        """Register a page with a specific ID and take ownership of it."""
        id = int(id)
        if id == -1 or id in self._pages or page is None or page.wizard() is not None:
            return
        self._pages[id] = page
        page._wizard = self
        self._stack.addWidget(page)
        if page is not type(self).currentPage(self):
            page.hide()
        page.completeChanged.connect(self._refresh)
        self._refresh()
        _signal(self, "pageAdded").emit(id)
        if type(self).isVisible(self) and type(self).currentId(self) == -1:
            type(self).restart(self)

    def removePage(self, id):
        """Remove a page and update navigation history."""
        page = type(self).page(self, id)
        if page is None:
            return
        was_current = id == type(self).currentId(self)
        if id in self._initialized:
            page.cleanupPage()
            self._initialized.discard(id)
        self._pages.pop(id)
        self._history = [entry for entry in self._history if entry != id]
        if self._start == id:
            self._start = None
        page.completeChanged.disconnect(self._refresh)
        self._stack.removeWidget(page)
        page._wizard = None
        if was_current:
            if self._history:
                self._show_page(type(self).currentId(self))
            elif type(self).isVisible(self) and self._pages:
                type(self).restart(self)
            else:
                _signal(self, "currentIdChanged").emit(-1)
        if type(self).currentPage(self) is None:
            for candidate in self._pages.values():
                candidate.hide()
        self._refresh()
        _signal(self, "pageRemoved").emit(id)

    def currentId(self):
        """Return the current page ID or -1."""
        return self._history[-1] if self._history else -1

    def currentPage(self):
        """Return the currently displayed page."""
        return type(self).page(self, type(self).currentId(self))

    def startId(self):
        """Return the explicitly selected or lowest page ID."""
        return self._start if self._start is not None else min(self._pages, default=-1)

    def setStartId(self, id):
        """Set the first page or use the default with -1."""
        if id == -1 or id in self._pages:
            self._start = None if id == -1 else id

    def visitedIds(self):
        """Return the page IDs on the current navigation path."""
        return list(self._history)

    def visitedPages(self):
        """Return the page IDs on the current navigation path."""
        return type(self).visitedIds(self)

    def hasVisitedPage(self, id):
        """Return whether an ID is on the current path."""
        return id in self._history

    def _lookup(self, name):
        for page in self._pages.values():
            field = page._registered_fields.get(name)
            if field is not None:
                return page, field
        return None

    def field(self, name):
        """Read a field registered on any page."""
        result = self._lookup(name)
        return result[1].read() if result is not None else None

    def setField(self, name, value):
        """Update a field registered on any page."""
        result = self._lookup(name)
        if result is not None:
            page, field = result
            field.write(value)
            page._update_complete()
            self._refresh()

    def nextId(self):
        """Return the next page ID proposed by the current page."""
        page = type(self).currentPage(self)
        return page.nextId() if page is not None else -1

    def validateCurrentPage(self):
        """Run the current page's forward-navigation validation."""
        page = type(self).currentPage(self)
        return page is None or page.validatePage()

    def initializePage(self, id):
        """Call the page's initialization hook."""
        self._pages[id].initializePage()

    def cleanupPage(self, id):
        """Call the page's cleanup hook."""
        self._pages[id].cleanupPage()

    def _show_page(self, id):
        page = self._pages[id]
        if id not in self._initialized:
            for field in page._registered_fields.values():
                field.initial = field.read()
            self._initialized.add(id)
            _virtual(self, "initializePage")(id)
        self._stack.setCurrentWidget(page)
        for other in self._pages.values():
            other.setVisible(other is page)
        self._refresh()
        focus = next((child for child in type(self).window(self)._focus_chain
                      if page.isAncestorOf(child) and child.isVisibleTo(page)
                      and child.isEnabled() and child.focusPolicy() & Qt.TabFocus), None)
        if focus is not None:
            focus.setFocus()
        _signal(self, "currentIdChanged").emit(id)

    def next(self):
        """Validate the current page and advance to the proposed ID."""
        page = type(self).currentPage(self)
        if page is None or not page.isComplete() or not _virtual(self, "validateCurrentPage")():
            return
        id = _virtual(self, "nextId")()
        if id in self._pages and id not in self._history:
            self._history.append(id)
            self._show_page(id)

    def back(self):
        """Return to the previous page without validating the current page."""
        if len(self._history) < 2 or self._pages[self._history[-2]].isCommitPage():
            return
        id = self._history.pop()
        if not type(self).testOption(self, self.IndependentPages):
            _virtual(self, "cleanupPage")(id)
            self._initialized.discard(id)
        self._show_page(type(self).currentId(self))

    def restart(self):
        """Clear the navigation path, clean up initialized pages, and open the start page."""
        for id in reversed(type(self).pageIds(self)):
            if id in self._initialized:
                _virtual(self, "cleanupPage")(id)
        self._initialized.clear()
        self._history.clear()
        id = type(self).startId(self)
        if id in self._pages:
            self._history.append(id)
            self._show_page(id)
        else:
            self._refresh()
            _signal(self, "currentIdChanged").emit(-1)

    def showEvent(self, event):
        """Initialize the start page when the dialog is first shown."""
        if type(self).currentPage(self) is None and self._pages:
            type(self).restart(self)
        super().showEvent(event)

    def accept(self):
        """Validate a complete final page before accepting the wizard."""
        page = type(self).currentPage(self)
        if page is None or (page.isFinalPage() and page.isComplete() and _virtual(self, "validateCurrentPage")()):
            super().accept()

    def options(self):
        """Return the active option flags."""
        return self._options

    def setOptions(self, options):
        """Replace the active option flags."""
        options = self.WizardOptions(options)
        if options != self._options:
            self._options = options
            self._arrange_buttons()
            self._refresh()

    def setOption(self, option, on=True):
        """Set or clear an option flag."""
        type(self).setOptions(self, self._options | option if on else self._options & ~option)

    def testOption(self, option):
        """Return whether an option flag is active."""
        return bool(self._options & option)

    def wizardStyle(self):
        """Return the requested appearance preference."""
        return self._wizard_style

    def setWizardStyle(self, style):
        """Store a Qt style preference while using Kestrel's visual treatment."""
        self._wizard_style = self.WizardStyle(style)

    def titleFormat(self):
        """Return the title text format."""
        return self._heading.textFormat()

    def setTitleFormat(self, format):
        """Choose plain or rich page titles."""
        self._heading.setTextFormat(format)

    def subTitleFormat(self):
        """Return the subtitle text format."""
        return self._subheading.textFormat()

    def setSubTitleFormat(self, format):
        """Choose plain or rich page subtitles."""
        self._subheading.setTextFormat(format)

    def button(self, which):
        """Return a footer button by role."""
        return self._buttons.get(which)

    def buttonText(self, which):
        """Return a wizard-level label override or the platform label."""
        if which in self._button_texts:
            return self._button_texts[which]
        names = {self.BackButton: "Back", self.NextButton: "Next", self.CommitButton: "Commit",
                 self.FinishButton: "Finish", self.CancelButton: "Cancel", self.HelpButton: "Help"}
        if self._platform_name == "mac":
            names.update({self.BackButton: "Go Back", self.NextButton: "Continue", self.FinishButton: "Done"})
        return names.get(which, "")

    def setButtonText(self, which, text):
        """Override the wizard-level button label."""
        self._button_texts[self.WizardButton(which)] = str(text)
        self._refresh()

    def setButtonLayout(self, layout):
        """Set an explicit order of footer button roles and stretches."""
        self._button_layout = [self.WizardButton(role) for role in layout]
        self._arrange_buttons()
        self._refresh()


for _enum in (QWizard.WizardStyle, QWizard.WizardButton, QWizard.WizardOption):
    for _member in _enum:
        setattr(QWizard, _member.name, _member)
