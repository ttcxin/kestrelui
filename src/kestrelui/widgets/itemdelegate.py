"""Editor and painting protocols for model cells."""

from enum import IntEnum

from kestrelui.core import QObject, QSize, Qt, Signal


class QAbstractItemDelegate(QObject):
    """Describe how a view paints an item and edits its model data."""

    class EndEditHint(IntEnum):
        """Guide a view after an editor closes."""

        NoHint, EditNextItem, EditPreviousItem, SubmitModelCache, RevertModelCache = range(5)

    NoHint, EditNextItem, EditPreviousItem, SubmitModelCache, RevertModelCache = EndEditHint

    commitData = Signal(object)
    closeEditor = Signal(object, EndEditHint)
    sizeHintChanged = Signal(object)

    def paint(self, painter, option, index):
        """Paint an item in its visual rectangle."""

    def sizeHint(self, option, index):
        """Return the preferred size of an item."""
        return QSize()

    def createEditor(self, parent, option, index):
        """Return a widget for editing the item, if supported."""
        return None

    def destroyEditor(self, editor, index):
        """Release the editor once the view closes it."""
        editor.deleteLater()

    def setEditorData(self, editor, index):
        """Load model data into an editor."""

    def setModelData(self, editor, model, index):
        """Save the editor value to the model."""

    def updateEditorGeometry(self, editor, option, index):
        """Place the editor inside the item's rectangle."""
        editor.setGeometry(option.rect)

    def editorEvent(self, event, model, option, index):
        """Handle input directly on the item."""
        return False

    def helpEvent(self, event, view, option, index):
        """Show an item's tooltip when it provides one."""
        tip = index.data(Qt.ToolTipRole)
        if not tip:
            return False
        from .tooltip import QToolTip

        QToolTip.showText(event.globalPos(), str(tip), view.viewport(), option.rect)
        return True


def __getattr__(name):
    if name == "QItemDelegate":
        from .styleditemdelegate import QStyledItemDelegate

        return QStyledItemDelegate
    raise AttributeError(name)
