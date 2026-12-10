"""Typed editor factories and shared widget-property access."""

from datetime import date, datetime, time

from kestrelui.core import Property, QDate, QDateTime, QTime

from .checkbox import QCheckBox
from .combobox import QComboBox
from .datetimeedit import QDateEdit, QDateTimeEdit, QTimeEdit
from .lineedit import QLineEdit
from .plaintextedit import QPlainTextEdit
from .spinbox import QDoubleSpinBox, QSpinBox
from .textedit import QTextEdit


_USER_PROPERTIES = {
    QLineEdit: "text",
    QSpinBox: "value",
    QDoubleSpinBox: "value",
    QComboBox: "currentText",
    QCheckBox: "checked",
    QTextEdit: "html",
    QPlainTextEdit: "plainText",
}
_READERS = {"checked": "isChecked", "plainText": "toPlainText", "html": "toHtml"}


def _user_property(widget_type):
    explicit = getattr(widget_type, "_user_property_name", "")
    if explicit:
        return explicit
    return next((_USER_PROPERTIES[cls] for cls in widget_type.__mro__ if cls in _USER_PROPERTIES), "")


def _read_property(widget, name):
    if isinstance(getattr(type(widget), name, None), Property):
        return widget.property(name)
    reader = getattr(widget, _READERS.get(name, name), None)
    return reader() if callable(reader) else widget.property(name)


def _write_property(widget, name, value):
    if isinstance(getattr(type(widget), name, None), Property):
        widget.setProperty(name, value)
        return
    writer = getattr(widget, "set" + name[:1].upper() + name[1:], None)
    if callable(writer):
        writer(value)
    else:
        widget.setProperty(name, value)


class QItemEditorCreatorBase:
    """Create widgets representing one value type."""

    def createWidget(self, parent):
        """Create a new editor owned by the given parent."""
        raise NotImplementedError

    def valuePropertyName(self):
        """Return the name of the widget property edited by this creator."""
        raise NotImplementedError


class QStandardItemEditorCreator(QItemEditorCreatorBase):
    """Construct an editor class and expose its user property."""

    def __init__(self, widgetType, propertyName=None):
        self._widget_type = widgetType
        name = _user_property(widgetType) if propertyName is None else propertyName
        self._name = name.encode() if isinstance(name, str) else bytes(name)

    def createWidget(self, parent):
        """Return a new instance of the editor class."""
        return self._widget_type(parent)

    def valuePropertyName(self):
        """Return the configured property name as bytes."""
        return self._name


def _boolean_editor(parent):
    editor = QComboBox(parent)
    editor.addItems(["False", "True"])
    return editor


def _integer_editor(parent):
    editor = QSpinBox(parent)
    editor.setRange(-2147483648, 2147483647)
    return editor


def _float_editor(parent):
    editor = QDoubleSpinBox(parent)
    editor.setDecimals(12)
    editor.setRange(-1e100, 1e100)
    return editor


class QItemEditorFactory:
    """Map Python types or Qt metatype IDs to editor creators."""

    _default = None
    _types = {1: bool, 2: int, 3: int, 4: int, 5: int, 6: float, 10: str, 14: QDate, 15: QTime,
              16: QDateTime, 38: float, date: QDate, time: QTime, datetime: QDateTime}
    _builtins = {
        bool: (_boolean_editor, b"currentIndex"),
        int: (_integer_editor, b"value"),
        float: (_float_editor, b"value"),
        str: (QLineEdit, b"text"),
        QDate: (QDateEdit, b"date"),
        QTime: (QTimeEdit, b"time"),
        QDateTime: (QDateTimeEdit, b"dateTime"),
    }

    def __init__(self):
        self._creators = {}

    @classmethod
    def defaultFactory(cls):
        """Return the factory used by delegates without an explicit factory."""
        return cls._default if cls._default is not None else _BUILTIN_FACTORY

    @classmethod
    def setDefaultFactory(cls, factory):
        """Install a shared factory, or pass None to restore the built-in one."""
        cls._default = factory

    def registerEditor(self, userType, creator):
        """Register a creator for the given Python type or metatype ID."""
        self._creators[self._types.get(userType, userType)] = creator

    def createEditor(self, userType, parent):
        """Create an editor, falling back to the shared built-ins."""
        key = self._types.get(userType, userType)
        if key in self._creators:
            return self._creators[key].createWidget(parent)
        fallback = self.defaultFactory()
        if self is not _BUILTIN_FACTORY and self is not fallback:
            return fallback.createEditor(userType, parent)
        constructor, _ = self._builtins.get(key, self._builtins[str])
        editor = constructor(parent)
        # Retain support for model integers wider than the built-in 32-bit range.
        if key is int:
            editor._factory_builtin_integer = True
        return editor

    def valuePropertyName(self, userType):
        """Return the editor property name for a given type."""
        key = self._types.get(userType, userType)
        if key in self._creators:
            return self._creators[key].valuePropertyName()
        fallback = self.defaultFactory()
        if self is not _BUILTIN_FACTORY and self is not fallback:
            return fallback.valuePropertyName(userType)
        return self._builtins.get(key, self._builtins[str])[1]


_BUILTIN_FACTORY = QItemEditorFactory()
