"""Kite item drawing and built-in editors for common role values."""

from kiteui.core import QEvent, QSize, Qt
from kiteui.gui import QFont, QFontMetrics, QIcon, QPixmap

from .application import QApplication
from .combobox import QComboBox
from .itemdelegate import QAbstractItemDelegate
from .lineedit import QLineEdit
from .spinbox import QDoubleSpinBox, QSpinBox
from .style import QStyle, QStyleOptionViewItem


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
        if not flags & Qt.ItemIsEnabled:
            option.state &= ~QStyle.State_Enabled
        features = QStyleOptionViewItem.ViewItemFeature
        option.features &= features.WrapText | features.Alternate
        option.index = index
        display = index.data(Qt.DisplayRole)
        option.text = self.displayText(display, option.locale)
        if display is not None:
            option.features |= features.HasDisplay
        option.icon = index.data(Qt.DecorationRole)
        if isinstance(option.icon, (QIcon, QPixmap)):
            option.features |= features.HasDecoration
        check_state = index.data(Qt.CheckStateRole)
        if check_state is not None:
            option.features |= features.HasCheckIndicator
            option.checkState = Qt.CheckState(check_state)
        option.backgroundBrush = index.data(Qt.BackgroundRole)
        option.foregroundBrush = index.data(Qt.ForegroundRole)
        font = index.data(Qt.FontRole)
        base_font = getattr(option, "_base_item_font", option.font)
        base_metrics = getattr(option, "_base_item_metrics", option.fontMetrics)
        option.font = font if isinstance(font, QFont) else base_font
        option.fontMetrics = QFontMetrics(font) if isinstance(font, QFont) else base_metrics
        alignment = index.data(Qt.TextAlignmentRole)
        option.displayAlignment = Qt.AlignLeft if alignment is None else Qt.AlignmentFlag(alignment)

    def _prepare(self, option, index):
        if not getattr(option, "_view_reusable", False):
            option = QStyleOptionViewItem(option)
            option._base_item_font = option.widget.font() if option.widget is not None else option.font
            option._base_item_metrics = option.fontMetrics
        self.initStyleOption(option, index)
        return option

    def paint(self, painter, option, index):
        """Ask the widget style to paint an item."""
        option = self._prepare(option, index)
        style = option.widget.style() if option.widget is not None else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, option, painter, option.widget)

    def sizeHint(self, option, index):
        """Return the explicit size role or a measured Kite item size."""
        explicit = index.data(Qt.SizeHintRole)
        if isinstance(explicit, QSize):
            return QSize(explicit)
        option = self._prepare(option, index)
        features = QStyleOptionViewItem.ViewItemFeature
        width = 16 + option.fontMetrics.horizontalAdvance(option.text)
        if option.features & features.HasCheckIndicator:
            width += 24
        if option.features & features.HasDecoration:
            width += option.decorationSize.width() + 8
        return QSize(width, max(28, option.fontMetrics.height() + 8, option.decorationSize.height() + 8))

    def createEditor(self, parent, option, index):
        """Create an editor for a string, integer, float or Boolean."""
        value = index.data(Qt.EditRole)
        if isinstance(value, bool):
            editor = QComboBox(parent)
            editor.addItems(["False", "True"])
        elif isinstance(value, int):
            editor = QSpinBox(parent)
            editor.setRange(min(value, -2147483648), max(value, 2147483647))
        elif isinstance(value, float):
            editor = QDoubleSpinBox(parent)
            editor.setDecimals(12)
            editor.setRange(-1e100, 1e100)
        else:
            editor = QLineEdit(parent)
        if not isinstance(getattr(type(editor), "_focus_ring_for_text_input", None), property):
            # Text editors show their focused look for any focus reason; QComboBox decides by editability.
            editor._focus_ring_for_text_input = True
        return editor

    def setEditorData(self, editor, index):
        """Load EditRole into a compatible editor."""
        value = index.data(Qt.EditRole)
        if isinstance(editor, QComboBox):
            editor.setCurrentIndex(int(bool(value)))
        elif isinstance(editor, (QSpinBox, QDoubleSpinBox)):
            editor.setValue(value)
            editor.lineEdit().selectAll()
        elif isinstance(editor, QLineEdit):
            editor.setText(self.displayText(value))
            editor.selectAll()

    def setModelData(self, editor, model, index):
        """Commit an editor's typed value to EditRole."""
        if isinstance(editor, QComboBox):
            value = bool(editor.currentIndex())
        elif isinstance(editor, (QSpinBox, QDoubleSpinBox)):
            editor.interpretText()
            value = editor.value()
        elif isinstance(editor, QLineEdit):
            value = editor.text()
        else:
            return
        model.setData(index, value, Qt.EditRole)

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
            style = option.widget.style() if option.widget is not None else QApplication.style()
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
        return model.setData(index, state, Qt.CheckStateRole)


QItemDelegate = QStyledItemDelegate
