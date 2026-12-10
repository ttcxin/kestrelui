"""Accessibility adapters for widgets and virtual controls."""

import re

from kestrelui._lazy import exports as _exports
from kestrelui.core import QCoreApplication, QRect, QRectF, Qt
from kestrelui.gui.accessible import (
    QAccessible as A, QAccessibleActionInterface, QAccessibleObject, QAccessibleValueInterface,
)

from .abstractbutton import QAbstractButton
from .application import QApplication
from .calendarwidget import QCalendarWidget
from .combobox import QComboBox
from ._combo_popup import ComboPopup
from .groupbox import QGroupBox
from .label import QLabel
from .menu import QMenu
from .menubar import QMenuBar
from .tabbar import QTabBar
from .tabwidget import QTabWidget
from .widget import QWidget

__getattr__, __dir__ = _exports(
    globals(), {
        "._accessible_text": ("_TextWidget",),
        "._accessible_items": ("_ItemView", "_TableView"),
    },
)


def _caption(text):
    return re.sub(r"&(.)", r"\1", text)


def _screen_rect(widget, rect=None):
    if rect is None:
        rect = type(widget).rect(widget)
    return QRect(type(widget).mapToGlobal(widget, rect.topLeft()), rect.size())


def _buddy_labels(w):
    labels = getattr(w, "_a11y_buddy_labels", ())
    return [label for label in w._kestrel_app._widgets if label in labels and not label._deleted] if labels else []


class QAccessibleWidget(QAccessibleObject, QAccessibleActionInterface):
    """Expose widget geometry, effective state, children, and default actions."""

    def __init__(self, widget, role=A.Client, name=""):
        super().__init__(widget)
        self._role, self._name = A.Role(role), name
        self._virtual = {}

    def widget(self):
        """Return the live widget."""
        return self.object()

    def window(self):
        """Return the native window containing this widget, if created."""
        w = self.widget()
        return type(w).window(w).windowHandle() if w is not None else None

    def role(self):
        """Return the configured semantic role."""
        w = self.widget()
        if w is not None and self._role == A.PushButton and callable(getattr(w, "menu", None)) and w.menu():
            return A.ButtonMenu
        return self._role

    def text(self, kind):
        """Read the explicit accessibility properties or inferred label."""
        w = self.widget()
        if w is None:
            return ""
        if kind == A.Name:
            if type(w).accessibleName(w):
                return type(w).accessibleName(w)
            if self._name:
                return self._name
            labels = _buddy_labels(w)
            if labels:
                label = _label_text(labels[0])
                if label:
                    return label
            if isinstance(w, QLabel):
                value = _label_text(w)
            elif isinstance(w, (QAbstractButton, QGroupBox, QMenu)):
                value = _caption(w.title() if hasattr(w, "title") else w.text())
            else:
                getter = getattr(w, "text", None)
                value = getter() if callable(getter) else ""
                if not isinstance(value, str):
                    value = ""
            return value or type(w).toolTip(w) or type(w).windowTitle(w)
        if kind == A.Description:
            return type(w).accessibleDescription(w)
        if kind == A.Help:
            return type(w).whatsThis(w)
        if kind == A.Accelerator:
            shortcut = getattr(w, "shortcut", None)
            return shortcut().toString() if callable(shortcut) else ""
        if kind == A.Value:
            if isinstance(w, QComboBox):
                return w.currentText()
            value = self.valueInterface()
            return str(value.currentValue()) if value is not None else ""
        return ""

    def setText(self, kind, text):
        """Write an explicit accessible name or description."""
        w = self.widget()
        if w is not None:
            if kind == A.Name:
                type(w).setAccessibleName(w, text)
            elif kind == A.Description:
                type(w).setAccessibleDescription(w, text)

    def rect(self):
        """Return the widget's bounds in logical screen coordinates."""
        w = self.widget()
        return _screen_rect(w) if w is not None else QRect()

    def state(self):
        """Return current enabled, visible, focus, edit, and interaction flags."""
        w = self.widget()
        if w is None:
            return A.State(invalid=True)
        state = A.State(disabled=not type(w).isEnabled(w), invisible=not type(w).isVisible(w),
                        focusable=type(w).focusPolicy(w) != Qt.NoFocus, focused=w._kestrel_app._focus is w)
        if type(w).isWindow(w):
            state.active = type(w).isActiveWindow(w)
            state.modal = type(w).isModal(w)
            state.sizeable = type(w).minimumSize(w) != type(w).maximumSize(w)
            state.movable = True
        if isinstance(w, (QAbstractButton, QGroupBox)):
            state.checkable = w.isCheckable()
            state.checked = w.isChecked()
            state.pressed = w.isDown() if isinstance(w, QAbstractButton) else False
            state.defaultButton = bool(getattr(w, "isDefault", lambda: False)())
            state.checkStateMixed = getattr(w, "checkState", lambda: None)() == Qt.PartiallyChecked
        if isinstance(w, QComboBox):
            state.hasPopup = state.expandable = True
            state.expanded = w._popup is not None and w._popup.isVisible()
            state.collapsed = not state.expanded
            state.editable = w.isEditable() and not w.lineEdit().isReadOnly()
        elif callable(getattr(w, "menu", None)):
            state.hasPopup = w.menu() is not None
        if hasattr(w, "isReadOnly"):
            state.readOnly = w.isReadOnly()
            state.editable = not state.readOnly
        if isinstance(w, QLabel):
            state.linked = w._rich() and bool(w._links())
            state.selectableText = bool(w.textInteractionFlags() &
                                        (Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard))
        return state

    def relations(self, match=A.AllRelations):
        """Return the label/buddy relationship in either direction."""
        w = self.widget()
        if w is None:
            return []
        result = [(A.queryAccessibleInterface(x), A.Label) for x in _buddy_labels(w) if match & A.Label]
        if match & A.Labelled and isinstance(w, QLabel) and w.buddy() is not None:
            result.append((A.queryAccessibleInterface(w.buddy()), A.Labelled))
        return result

    def parent(self):
        """Return the accessible parent widget or application root."""
        w = self.widget()
        if w is None or w is A._root_object():
            return None
        if isinstance(w, QMenu):
            for host in w.menuAction().associatedWidgets():
                if host is not w and isinstance(host, (QMenuBar, QMenu)):
                    iface = A.queryAccessibleInterface(host)
                    if isinstance(iface, _Composite):
                        return iface._virtual_child(_MenuItem, w.menuAction())
        return A.queryAccessibleInterface(type(w).parentWidget(w) or A._root_object())

    def _children(self):
        w = self.widget()
        if w is None:
            return []
        # Each entry is already parented to w, so only the flag distinguishes
        # native child windows here. Use the effective visibility stored by the kernel.
        window_flag = int(Qt.Window)
        return [child for child in w._children if isinstance(child, QWidget)
                and (not int(child._flags) & window_flag or child._visible)
                and not (isinstance(child, QMenu) and child.menuAction().associatedWidgets())]

    def childCount(self):
        """Count the direct accessible children."""
        return len(self._children())

    def child(self, index):
        """Return a child by accessibility index."""
        children = self._children()
        if 0 <= index < len(children):
            child = children[index]
            return child if isinstance(child, QAccessibleObject) else A.queryAccessibleInterface(child)
        return None

    def focusChild(self):
        """Return the actual keyboard focus descendant if present."""
        w = self.widget()
        focus = w._kestrel_app._focus if w is not None else None
        return A.queryAccessibleInterface(focus) if focus is not None and type(w).isAncestorOf(w, focus) else None

    def actionNames(self):
        """Return the actions appropriate to this kind of widget."""
        w = self.widget()
        if w is None:
            return []
        actions = []
        if isinstance(w, QAbstractButton):
            actions.append(self.pressAction())
        if isinstance(w, (QAbstractButton, QGroupBox)) and w.isCheckable():
            actions.append(self.toggleAction())
        if isinstance(w, QComboBox) or callable(getattr(w, "showMenu", None)) and w.menu():
            actions.append(self.showMenuAction())
        if type(w).focusPolicy(w) != Qt.NoFocus:
            actions.append(self.setFocusAction())
        return actions

    def doAction(self, name):
        """Perform an action through the widget's public methods."""
        w = self.widget()
        if w is None or not type(w).isEnabled(w) or name not in self.actionNames():
            return
        if name == self.pressAction():
            w.click()
        elif name == self.toggleAction():
            if isinstance(w, QAbstractButton):
                w.click()
            else:
                w.setChecked(not w.isChecked())
        elif name == self.setFocusAction():
            type(w).setFocus(w)
        elif name == self.showMenuAction():
            (w.showPopup if isinstance(w, QComboBox) else w.showMenu)()

    def keyBindingsForAction(self, name):
        """Return the widget accelerator when it applies to the action."""
        key = self.text(A.Accelerator)
        return [key] if key and name in (self.pressAction(), self.toggleAction()) else []


def _label_text(widget):
    if widget._rich():
        return widget._text_document().toPlainText()
    return _caption(widget.text()) if widget.buddy() is not None else widget.text()


class _Application(QAccessibleObject):
    def role(self):
        return A.Application

    def text(self, kind):
        return (self.object().applicationDisplayName() or self.object().applicationName()
                if kind == A.Name and self.isValid() else "")

    def _children(self):
        app = self.object()
        if app is None:
            return []
        return [w for w in app._shown_windows if type(w).parentWidget(w) is None
                and not (isinstance(w, QMenu) and w.menuAction().associatedWidgets())]

    def childCount(self):
        return len(self._children())

    def child(self, index):
        children = self._children()
        return A.queryAccessibleInterface(children[index]) if 0 <= index < len(children) else None

    def focusChild(self):
        return A.queryAccessibleInterface(self.object()._focus) if self.isValid() else None


class _ValueWidget(QAccessibleWidget, QAccessibleValueInterface):
    def currentValue(self):
        return self.widget().value()

    def setCurrentValue(self, value):
        w = self.widget()
        if type(w).isEnabled(w) and self.role() != A.ProgressBar and not getattr(w, "isReadOnly", lambda: False)():
            w.setValue(value)

    def maximumValue(self):
        return self.widget().maximum()

    def minimumValue(self):
        return self.widget().minimum()

    def minimumStepSize(self):
        return getattr(self.widget(), "singleStep", lambda: 0)()

    def state(self):
        state = super().state()
        if self.isValid() and self.role() == A.ProgressBar:
            state.readOnly = True
            state.busy = self.minimumValue() == self.maximumValue() == 0
        return state

    def actionNames(self):
        actions = super().actionNames()
        if self.isValid() and self.role() != A.ProgressBar:
            actions.extend((self.increaseAction(), self.decreaseAction()))
        return actions

    def doAction(self, name):
        if name in (self.increaseAction(), self.decreaseAction()) and name in self.actionNames():
            w = self.widget()
            if hasattr(w, "stepBy") and type(w).isEnabled(w) and not w.isReadOnly():
                w.stepBy(1 if name == self.increaseAction() else -1)
            else:
                step = self.minimumStepSize() * (1 if name == self.increaseAction() else -1)
                self.setCurrentValue(self.currentValue() + step)
        else:
            super().doAction(name)


class _Virtual(QAccessibleObject, QAccessibleActionInterface):
    def __init__(self, owner, key):
        super().__init__(owner.widget())
        self.owner, self.key = owner, key

    def parent(self):
        return self.owner if self.isValid() else None

    def window(self):
        return self.owner.window()

    def state(self):
        return A.State(disabled=self.owner.state().disabled, invisible=self.owner.state().invisible,
                       invalid=not self.isValid())

    def actionNames(self):
        return [self.pressAction()] if self.isValid() and not self.state().disabled else []

    def doAction(self, name):
        if name == self.pressAction() and name in self.actionNames():
            self._activate()

    def _activate(self):
        pass


class _Choice(_Virtual):
    def _host(self):
        w = self.object()
        return w.tabBar() if isinstance(w, QTabWidget) else w

    def isValid(self):
        w = self._host()
        return w is not None and 0 <= self.key < (w._combo.count() if isinstance(w, ComboPopup) else w.count())

    def role(self):
        return A.ListItem if isinstance(self._host(), ComboPopup) else A.PageTab

    def text(self, kind):
        if kind != A.Name or not self.isValid():
            return ""
        w = self._host()
        return w._combo.itemText(self.key) if isinstance(w, ComboPopup) else _caption(w.tabText(self.key))

    def rect(self):
        if not self.isValid():
            return QRect()
        w = self._host()
        rect = w._row_rect(self.key) if isinstance(w, ComboPopup) else w.tabRect(self.key)
        return _screen_rect(w, rect)

    def state(self):
        state = super().state()
        if not self.isValid():
            return state
        w = self._host()
        state.selectable = state.focusable = True
        if isinstance(w, ComboPopup):
            state.selected = self.key == w._combo.currentIndex()
            state.focused = type(w).hasFocus(w) and self.key == w._highlight
            state.offscreen = not w._top <= self.key < w._top + w._rows
            state.disabled |= not w._combo._selectable(self.key)
        else:
            state.selected = self.key == w.currentIndex()
            state.focused = state.selected and type(w).hasFocus(w)
            state.disabled |= not w.isTabEnabled(self.key)
            state.invisible |= not w.isTabVisible(self.key)
        return state

    def _activate(self):
        w = self._host()
        if isinstance(w, ComboPopup):
            type(w).hide(w)
            w._combo._activate(self.key)
        else:
            w.setCurrentIndex(self.key)


class _MenuItem(_Virtual):
    def isValid(self):
        w = self.object()
        return w is not None and not self.key._deleted and self.key in type(w).actions(w)

    def role(self):
        return A.Separator if self.key.isSeparator() else A.MenuItem

    def text(self, kind):
        if not self.isValid():
            return ""
        if kind == A.Name:
            return _caption(self.key.text())
        if kind == A.Accelerator:
            return self.key.shortcut().toString()
        return ""

    def rect(self):
        return _screen_rect(self.object(), self.object().actionGeometry(self.key)) if self.isValid() else QRect()

    def state(self):
        state = super().state()
        if self.isValid():
            action = self.key
            state.disabled |= not action.isEnabled()
            state.invisible |= not action.isVisible()
            state.checkable = action.isCheckable()
            state.checked = action.isChecked()
            state.hasPopup = state.expandable = action.menu() is not None
            state.expanded = state.hasPopup and action.menu().isVisible()
            state.collapsed = state.hasPopup and not state.expanded
            state.selected = self.object().activeAction() is action
            state.selectable = state.focusable = not action.isSeparator()
        return state

    def childCount(self):
        return int(self.isValid() and self.key.menu() is not None)

    def child(self, index):
        return A.queryAccessibleInterface(self.key.menu()) if index == 0 and self.childCount() else None

    def actionNames(self):
        if self.role() == A.Separator:
            return []
        actions = super().actionNames()
        if actions and self.key.menu() is not None:
            actions.append(self.showMenuAction())
        if actions and self.key.isCheckable():
            actions.append(self.toggleAction())
        return actions

    def doAction(self, name):
        if name in self.actionNames():
            self._activate()

    def _activate(self):
        w = self.object()
        if isinstance(w, QMenuBar):
            w._select(self.key, opening=True) if self.key.menu() else self.key.trigger()
        else:
            w.setActiveAction(self.key)
            w._activate(self.key)


class _Link(_Virtual):
    def _run(self):
        label = self.object()
        runs = label._links() if label is not None and label._rich() else ()
        return runs[self.key] if self.key < len(runs) else None

    def isValid(self):
        return self._run() is not None

    def role(self):
        return A.Link

    def text(self, kind):
        run = self._run()
        if run is None:
            return ""
        if kind == A.Name:
            return self.object()._text_document().toPlainText()[run.start:run.end]
        return run.href if kind == A.Value else ""

    def rect(self):
        label, run = self.object(), self._run()
        if run is None:
            return QRect()
        area = label._content_rect()
        layout = label._layout_for(area.width())
        origin = label._text_position(area, layout)
        bounds = QRect()
        for x, y, width, height in layout.selectionRects(run.start, run.end):
            bounds = bounds.united(QRectF(x + origin.x(), y + origin.y(), width, height).toAlignedRect())
        return _screen_rect(label, bounds)

    def _activate(self):
        self.object()._activate_link(self._run().href)


class _CalendarDay(_Virtual):
    def isValid(self):
        w = self.object()
        return w is not None and 0 <= w._first_visible().daysTo(self.key) < 42

    def role(self):
        return A.Cell

    def text(self, kind):
        return self.key.toString(Qt.ISODate) if kind == A.Name else ""

    def rect(self):
        return _screen_rect(self.object(), self.object()._day_rect(self.key)) if self.isValid() else QRect()

    def state(self):
        state = super().state()
        if self.isValid():
            w = self.object()
            state.selectable = w._selectable(self.key)
            state.disabled |= not state.selectable
            state.selected = w.selectedDate() == self.key
        return state

    def _activate(self):
        self.object().setSelectedDate(self.key)


class _Composite(QAccessibleWidget):
    def _child_keys(self, w):
        if isinstance(w, (QTabBar, QTabWidget)):
            return _Choice, [i for i in range(w.count()) if w.isTabVisible(i)]
        if isinstance(w, ComboPopup):
            return _Choice, range(w._top, min(w._top + w._rows, w._combo.count()))
        if isinstance(w, (QMenu, QMenuBar)):
            return _MenuItem, [action for action in type(w).actions(w) if action.isVisible()]
        if isinstance(w, QCalendarWidget):
            first = w._first_visible()
            return _CalendarDay, [first.addDays(i) for i in range(42)]
        if isinstance(w, QLabel) and w._rich():
            return _Link, range(len(w._links()))
        return None, ()

    def _base_children(self, w):
        children = super()._children()
        if isinstance(w, QTabWidget):
            return [child for child in children if child is not w.tabBar()]
        if isinstance(w, (QTabBar, QMenu, QMenuBar, ComboPopup)):
            return []
        return children

    def childCount(self):
        w = self.widget()
        return len(self._child_keys(w)[1]) + len(self._base_children(w)) if w is not None else 0

    def _virtual_child(self, cls, key):
        cache_key = cls, key
        if cache_key not in self._virtual:
            self._virtual[cache_key] = cls(self, key)
        return self._virtual[cache_key]

    def child(self, index):
        w = self.widget()
        if w is None or index < 0:
            return None
        cls, keys = self._child_keys(w)
        if index < len(keys):
            return self._virtual_child(cls, keys[index])
        children = self._base_children(w)
        index -= len(keys)
        return A.queryAccessibleInterface(children[index]) if index < len(children) else None

    def focusChild(self):
        return super().focusChild() or next(
            (node for i in range(self.childCount()) if (node := self.child(i)).state().focused), None)


def create_interface(obj):
    if isinstance(obj, QApplication):
        return _Application(obj)
    if not isinstance(obj, QWidget):
        return QAccessibleObject(obj) if isinstance(obj, QCoreApplication) or obj is A._root_object() else None

    for cls in type(obj).__mro__:
        spec = _WIDGETS.get(cls.__name__)
        if spec is not None:
            adapter, role = spec
            if isinstance(adapter, str):
                adapter = globals().get(adapter) or __getattr__(adapter)
            return adapter(obj, role)
    return QAccessibleWidget(obj, A.Window if obj.isWindow() else A.Client)


_WIDGETS = {
    "QAbstractButton": (QAccessibleWidget, A.PushButton),
    "QCheckBox": (QAccessibleWidget, A.CheckBox),
    "QRadioButton": (QAccessibleWidget, A.RadioButton),
    "QLabel": (_Composite, A.StaticText),
    "QLineEdit": ("_TextWidget", A.EditableText),
    "QPlainTextEdit": ("_TextWidget", A.EditableText),
    "QTextEdit": ("_TextWidget", A.EditableText),
    "QLCDNumber": (QAccessibleWidget, A.StaticText),
    "QSpinBox": (_ValueWidget, A.SpinBox), "QDoubleSpinBox": (_ValueWidget, A.SpinBox),
    "QAbstractSpinBox": (QAccessibleWidget, A.SpinBox),
    "QSlider": (_ValueWidget, A.Slider), "QDial": (_ValueWidget, A.Dial),
    "QScrollBar": (_ValueWidget, A.ScrollBar), "QProgressBar": (_ValueWidget, A.ProgressBar),
    "QComboBox": (QAccessibleWidget, A.ComboBox), "ComboPopup": (_Composite, A.List),
    "QTabBar": (_Composite, A.PageTabList), "QTabWidget": (_Composite, A.PageTabList),
    "QToolBox": (QAccessibleWidget, A.PageTabList), "QGroupBox": (QAccessibleWidget, A.Grouping),
    "QMenu": (_Composite, A.Menu), "QMenuBar": (_Composite, A.MenuBar),
    "QToolBar": (QAccessibleWidget, A.ToolBar), "QStatusBar": (QAccessibleWidget, A.StatusBar),
    "QDialog": (QAccessibleWidget, A.Dialog), "QMessageBox": (QAccessibleWidget, A.AlertMessage),
    "QMainWindow": (QAccessibleWidget, A.Window), "QDockWidget": (QAccessibleWidget, A.Pane),
    "QSplitter": (QAccessibleWidget, A.Splitter), "QSplitterHandle": (QAccessibleWidget, A.Grip),
    "QAbstractItemView": ("_ItemView", A.List), "QTreeView": ("_ItemView", A.Tree),
    "QTableView": ("_TableView", A.Table), "QHeaderView": (QAccessibleWidget, A.ColumnHeader),
    "QCalendarWidget": (_Composite, A.Table), "QGraphicsView": (QAccessibleWidget, A.Graphic),
}
