"""Kestrel item drawing and built-in editors for common role values."""

from math import ceil

from kestrelui.core._dispatch import _class_method, _virtual
from kestrelui.core import QEvent, QSize, Qt
from kestrelui.core.variant import _unwrap_variant
from kestrelui.gui import QFont, QFontMetrics, QFontMetricsF, QIcon, QPixmap

from .application import QApplication
from .itemdelegate import QAbstractItemDelegate
from .itemeditorfactory import QItemEditorFactory, _read_property, _user_property, _write_property
from .lineedit import QLineEdit
from .spinbox import QDoubleSpinBox, QSpinBox
from .style import QStyle, QStyleOptionViewItem


_ITEM_LAYOUT_FLAGS = int(QStyleOptionViewItem.WrapText | QStyleOptionViewItem.Alternate)


def _empty_role(index, role):
    return None


class QStyledItemDelegate(QAbstractItemDelegate):
    """Paint role data and choose an editor based on the edit value.

    | Edit value | Editor |
    | --- | --- |
    | str or None | QLineEdit |
    | int | QSpinBox |
    | float | QDoubleSpinBox |
    | bool | QComboBox with False and True |
    """

    def initStyleOption(self, option, index):
        """Populate a style option from model roles."""
        flags = index.flags()
        if not int(flags) & int(Qt.ItemIsEnabled):
            option.state &= ~QStyle.State_Enabled
        features = QStyleOptionViewItem.ViewItemFeature
        feature_bits = int(option.features) & _ITEM_LAYOUT_FLAGS
        option.index = index
        # Resolve the model hook once for the roles in this style option.
        read_role = _virtual(index.model(), "data") if index.isValid() else _empty_role
        display = _unwrap_variant(read_role(index, Qt.DisplayRole))
        option.text = _virtual(self, "displayText")(display, option.locale)
        if display is not None:
            feature_bits |= int(features.HasDisplay)
        option.icon = _unwrap_variant(read_role(index, Qt.DecorationRole))
        if isinstance(option.icon, (QIcon, QPixmap)):
            feature_bits |= int(features.HasDecoration)
        check_state = _unwrap_variant(read_role(index, Qt.CheckStateRole))
        if check_state is not None:
            feature_bits |= int(features.HasCheckIndicator)
            option.checkState = Qt.CheckState(check_state)
        option.features = features(feature_bits)
        option.backgroundBrush = _unwrap_variant(read_role(index, Qt.BackgroundRole))
        option.foregroundBrush = _unwrap_variant(read_role(index, Qt.ForegroundRole))
        font = _unwrap_variant(read_role(index, Qt.FontRole))
        base_font = getattr(option, "_base_item_font", option.font)
        base_metrics = getattr(option, "_base_item_metrics", option.fontMetrics)
        option.font = font if isinstance(font, QFont) else base_font
        option.fontMetrics = QFontMetrics(font) if isinstance(font, QFont) else base_metrics
        alignment = _unwrap_variant(read_role(index, Qt.TextAlignmentRole))
        option.displayAlignment = Qt.AlignLeft if alignment is None else Qt.AlignmentFlag(alignment)

    def _prepare(self, option, index):
        if not getattr(option, "_view_reusable", False):
            option = QStyleOptionViewItem(option)
            option._base_item_font = _class_method(option.widget, "font")() if option.widget is not None else option.font
            option._base_item_metrics = option.fontMetrics
        _virtual(self, "initStyleOption")(option, index)
        return option

    def paint(self, painter, option, index):
        """Ask the widget style to paint an item."""
        option = self._prepare(option, index)
        style = _class_method(option.widget, "style")() if option.widget is not None else QApplication.style()
        _virtual(style, "drawControl")(QStyle.CE_ItemViewItem, option, painter, option.widget)

    def sizeHint(self, option, index):
        """Return the explicit size role or a measured Kestrel item size."""
        explicit = index.data(Qt.SizeHintRole)
        if isinstance(explicit, QSize):
            return QSize(explicit)
        option = self._prepare(option, index)
        features = QStyleOptionViewItem.ViewItemFeature
        width = 16 + ceil(QFontMetricsF(option.font).horizontalAdvance(option.text))
        if option.features & features.HasCheckIndicator:
            width += 24
        if option.features & features.HasDecoration:
            width += option.decorationSize.width() + 8
        natural = QSize(width, max(28, option.fontMetrics.height() + 8, option.decorationSize.height() + 8))
        widget = option.widget
        if widget is not None and widget._qss_context is not None:
            from .style.kestrel._qss_parts import dimensions
            from .style.kestrel._qss_views import item_rule

            return dimensions(widget, item_rule(widget, option), natural)
        return natural

    def itemEditorFactory(self):
        """Return the explicitly assigned editor factory, if any."""
        return getattr(self, "_editor_factory", None)

    def setItemEditorFactory(self, factory):
        """Set the factory used to construct editors."""
        self._editor_factory = factory

    def _factory(self):
        return type(self).itemEditorFactory(self) or QItemEditorFactory.defaultFactory()

    def _property_name(self, editor, value):
        name = self._factory().valuePropertyName(type(value))
        return (name.decode() if isinstance(name, bytes) else name) or _user_property(type(editor))

    def createEditor(self, parent, option, index):
        """Create a widget for the model's EditRole value type."""
        value = index.data(Qt.EditRole)
        editor = self._factory().createEditor(type(value), parent)
        if editor is None:
            return None
        if getattr(editor, "_factory_builtin_integer", False):
            editor.setRange(min(value, -2147483648), max(value, 2147483647))
        if not isinstance(getattr(type(editor), "_focus_ring_for_text_input", None), property):
            editor._focus_ring_for_text_input = True
        return editor

    def setEditorData(self, editor, index):
        """Load EditRole into the editor's value property."""
        value = index.data(Qt.EditRole)
        name = self._property_name(editor, value)
        if name:
            _write_property(editor, name, _virtual(self, "displayText")(value) if isinstance(editor, QLineEdit) and name == "text" else value)
        if isinstance(editor, (QSpinBox, QDoubleSpinBox)):
            editor.lineEdit().selectAll()
        elif isinstance(editor, QLineEdit):
            editor.selectAll()

    def setModelData(self, editor, model, index):
        """Commit the editor's value property to EditRole."""
        old = index.data(Qt.EditRole)
        name = self._property_name(editor, old)
        if name:
            interpret = getattr(editor, "interpretText", None)
            if interpret is not None:
                interpret()
            value = _read_property(editor, name)
            _virtual(model, "setData")(index, bool(value) if isinstance(old, bool) and name == "currentIndex" else value, Qt.EditRole)

    def displayText(self, value, locale=None):
        """Format a role value without locale-dependent separators."""
        if value is None:
            return ""
        if isinstance(value, bool):
            return "true" if value else "false"
        return str(value)

    def editorEvent(self, event, model, option, index):
        """Activate item checks with a pointer release or Space."""
        flags = index.flags()
        if flags & (Qt.ItemIsUserCheckable | Qt.ItemIsEnabled) != (Qt.ItemIsUserCheckable | Qt.ItemIsEnabled):
            return False
        state = index.data(Qt.CheckStateRole)
        if state is None:
            return False
        event_type = event.type()
        if event_type in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick):
            option = self._prepare(option, index)
            style = _class_method(option.widget, "style")() if option.widget is not None else QApplication.style()
            indicator = style.subElementRect(QStyle.SE_ItemViewItemCheckIndicator, option, option.widget)
            if event.button() != Qt.LeftButton or not indicator.contains(event.pos()):
                return False
            if event_type != QEvent.MouseButtonRelease:
                return True
        elif event_type != QEvent.KeyPress or event.key() not in (Qt.Key_Space, Qt.Key_Select):
            return False
        if flags & Qt.ItemIsUserTristate:
            state = Qt.CheckState((state + 1) % 3)
        else:
            state = Qt.Unchecked if state == Qt.Checked else Qt.Checked
        return _virtual(model, "setData")(index, state, Qt.CheckStateRole)


QItemDelegate = QStyledItemDelegate
