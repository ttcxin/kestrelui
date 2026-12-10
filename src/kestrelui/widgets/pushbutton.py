"""Push buttons with optional primary and menu presentation."""

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QPoint, QSize
from kestrelui.gui import QIcon

from .abstractbutton import QAbstractButton
from .sizepolicy import QSizePolicy
from .style import KestrelStyle, QStyle, QStyleOptionButton, QStylePainter


class QPushButton(QAbstractButton):
    """A conventional action button, optionally displaying an icon and a menu."""

    _qss_background_mode = "control"

    _property_readers = QAbstractButton._property_readers | {
        "default": "isDefault", "autoDefault": None, "flat": "isFlat",
    }

    def __init__(self, *args, text="", parent=None, icon=None):
        if args and isinstance(args[0], QIcon):
            icon, *args = args
        if args and isinstance(args[0], str):
            text, *args = args
        if len(args) > 1:
            raise TypeError("expected optional icon, text, and parent")
        if args:
            parent = args[0]
        super().__init__(parent)
        self._flat = self._default = False
        self._auto_default = None
        self._menu = None
        self._preferred_size = None
        type(self).setSizePolicy(self, QSizePolicy.Minimum, QSizePolicy.Fixed, QSizePolicy.PushButton)
        type(self).setText(self, text)
        if icon is not None:
            type(self).setIcon(self, icon)
        _signal(self, "clicked").connect(self._show_assigned_menu)

    def isDefault(self):
        """Return whether the button has primary presentation."""
        dialog = self._dialog()
        if dialog is not None:
            return dialog._default_button() is self
        return self._default

    def setDefault(self, enabled):
        """Set the button's primary presentation and Enter-key behavior."""
        self._default = bool(enabled)
        dialog = self._dialog()
        if dialog is not None:
            dialog._set_main_default(self, enabled)
        self._request_update()

    def _dialog(self):
        window = type(self).window(self)
        return window if getattr(window, "_is_dialog_window", False) else None

    def autoDefault(self):
        """Return whether focus can make this button the dialog default."""
        return self._dialog() is not None if self._auto_default is None else self._auto_default

    def setAutoDefault(self, enabled):
        """Set whether focus can make this button the dialog default."""
        self._auto_default = bool(enabled)
        dialog = self._dialog()
        if dialog is not None:
            dialog._focus_changed(self, self)
        self._request_update()

    def showEvent(self, event):
        """Register an explicitly default button when it enters a dialog."""
        dialog = self._dialog()
        if self._default and dialog is not None and dialog._main_default is not self:
            dialog._set_main_default(self, True)

    def isFlat(self):
        """Return whether the button has quiet chrome at rest."""
        return self._flat

    def setFlat(self, flat):
        """Choose quiet chrome at rest."""
        self._flat = bool(flat)
        self._content_changed()

    def menu(self):
        """Return the attached menu object."""
        return self._menu

    def setMenu(self, menu):
        """Attach a menu object or clear the association with None."""
        if self._menu is not None and hasattr(self._menu, "menuAction"):
            type(self).removeAction(self, self._menu.menuAction())
        self._menu = menu
        if menu is not None and hasattr(menu, "menuAction"):
            type(self).addAction(self, menu.menuAction())
        self._content_changed()

    def _show_assigned_menu(self):
        if self._menu is not None and type(self).isVisible(self):
            type(self).showMenu(self)

    def showMenu(self):
        """Open the menu through its P5 popup(globalPosition) hook, if available."""
        popup = getattr(self._menu, "popup", None)
        if callable(popup):
            rect = type(self).rect(self)
            rect.moveTopLeft(type(self).mapToGlobal(self, rect.topLeft()))
            pos = rect.bottomLeft() + QPoint(0, 1)
            if hasattr(self._menu, "_popup_at"):
                self._menu._popup_at(pos, anchor=rect)
            else:
                popup(pos)

    def initStyleOption(self, option):
        """Fill a style option with this push button's current state."""
        self._init_button_option(option)
        features = QStyleOptionButton
        option.features = features.None_
        for active, feature in (
            (self._flat, features.Flat), (self._menu is not None, features.HasMenu),
            (type(self).isDefault(self), features.DefaultButton),
            (type(self).autoDefault(self), features.AutoDefaultButton),
        ):
            if active:
                option.features |= feature

    def _content_changed(self):
        self._preferred_size = None
        super()._content_changed()

    def changeEvent(self, event):
        """Forget cached measurements when font or style changes."""
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            self._preferred_size = None
        super().changeEvent(event)

    def sizeHint(self):
        """Return the style's preferred button size."""
        if self._preferred_size is not None:
            return QSize(self._preferred_size)
        style = type(self).style(self)
        option = QStyleOptionButton()
        type(self).initStyleOption(self, option)
        size = _virtual(style, "sizeFromContents")(QStyle.CT_PushButton, option,
                                      QSize(64 if self._text else 32, 32), self)
        if type(style) is KestrelStyle:
            self._preferred_size = QSize(size)
        return size

    def minimumSizeHint(self):
        """Return the preferred height and minimum usable text or icon width."""
        return _virtual(self, "sizeHint")()

    def paintEvent(self, event):
        """Draw the button through the widget's current style."""
        option = QStyleOptionButton()
        type(self).initStyleOption(self, option)
        with QStylePainter(self) as painter:
            painter.drawControl(QStyle.CE_PushButton, option)
