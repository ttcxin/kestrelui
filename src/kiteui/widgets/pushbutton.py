"""Push buttons with optional primary and menu presentation."""

from kiteui.core import QEvent, QPoint, QSize
from kiteui.gui import QIcon

from .abstractbutton import QAbstractButton
from .sizepolicy import QSizePolicy
from .style import KiteStyle, QStyle, QStyleOptionButton, QStylePainter


class QPushButton(QAbstractButton):
    """A conventional action button, optionally displaying an icon and a menu."""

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
        self._flat = self._default = self._auto_default = False
        self._menu = None
        self._preferred_size = None
        self.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed, QSizePolicy.PushButton)
        self.setText(text)
        if icon is not None:
            self.setIcon(icon)
        self.clicked.connect(self._show_assigned_menu)

    def isDefault(self):
        """Return whether the button has primary presentation."""
        return self._default

    def setDefault(self, enabled):
        """Mark this button as primary. Dialogs may manage this flag in P5."""
        self._default = bool(enabled)
        self.update()

    def _is_dialog_default(self):
        """P5 dialog hook for an auto-default button in its parent dialog."""
        return False

    def autoDefault(self):
        """Return whether a dialog may make this button its default."""
        return self._auto_default

    def setAutoDefault(self, enabled):
        """Set the default-button eligibility used by dialogs."""
        self._auto_default = bool(enabled)
        self.update()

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
        self._menu = menu
        self._content_changed()

    def _show_assigned_menu(self):
        if self._menu is not None and self.isVisible():
            self.showMenu()

    def showMenu(self):
        """Open the menu through its P5 popup(globalPosition) hook, if available."""
        popup = getattr(self._menu, "popup", None)
        if callable(popup):
            popup(self.mapToGlobal(self.rect().bottomLeft()) + QPoint(0, 1))

    def initStyleOption(self, option):
        """Fill a style option with this push button's current state."""
        self._init_button_option(option)
        features = QStyleOptionButton
        option.features = features.None_
        for active, feature in (
            (self._flat, features.Flat), (self._menu is not None, features.HasMenu),
            (self._default or (self._auto_default and self._is_dialog_default()), features.DefaultButton),
            (self._auto_default, features.AutoDefaultButton),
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
        style = self.style()
        option = QStyleOptionButton()
        self.initStyleOption(option)
        size = style.sizeFromContents(QStyle.CT_PushButton, option,
                                      QSize(64 if self._text else 32, 32), self)
        if type(style) is KiteStyle:
            self._preferred_size = QSize(size)
        return size

    def minimumSizeHint(self):
        """Return the preferred height and minimum usable text or icon width."""
        return self.sizeHint()

    def paintEvent(self, event):
        """Draw the button through the widget's current style."""
        option = QStyleOptionButton()
        self.initStyleOption(option)
        with QStylePainter(self) as painter:
            painter.drawControl(QStyle.CE_PushButton, option)
