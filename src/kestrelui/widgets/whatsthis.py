"""Context help mode and its transient rich-text bubble."""

from kestrelui.core._dispatch import _class_method
from kestrelui.core import QEvent, QObject, QPoint, QRect, Qt
from kestrelui.gui import QCursor, QKeySequence
from kestrelui.gui.windowevents import QHelpEvent

from .action import QAction
from .application import QApplication
from .tooltip import _ToolTips
from .widget import QWidget


class _Help(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.active = False
        self.actions = []
        self.tips = _ToolTips(app, width=320)
        type(app).installEventFilter(app, self)

    def inspect(self, target, point):
        if isinstance(target, QWidget):
            for widget in target._ancestors():
                event = QHelpEvent(QEvent.WhatsThis, widget.mapFromGlobal(point), point)
                if type(self).parent(self).sendEvent(widget, event) and event.isAccepted():
                    return
                if widget.isWindow():
                    break

    def eventFilter(self, watched, event):
        """Open keyboard context help or inspect the next clicked widget."""
        kind = event.type()
        if kind == QEvent.ShortcutOverride and event.key() == Qt.Key_F1 and event.modifiers() == Qt.ShiftModifier:
            event.accept()
            return True
        if kind == QEvent.KeyPress:
            if event.key() == Qt.Key_F1 and event.modifiers() == Qt.ShiftModifier:
                if not event.isAutoRepeat():
                    target = QApplication.focusWidget()
                    if target is not None:
                        type(self).inspect(self, target, target.mapToGlobal(target.rect().bottomLeft()))
                event.accept()
                return True
            if self.active and event.key() == Qt.Key_Escape:
                QWhatsThis.leaveWhatsThisMode()
                event.accept()
                return True
            _class_method(self.tips, "hide")()
        elif kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            _class_method(self.tips, "hide")()
            if self.active and event.button() == Qt.LeftButton:
                QWhatsThis.leaveWhatsThisMode()
                type(self).inspect(self, watched, event.globalPos())
                event.accept()
                return True
        return False


def _help():
    app = QApplication.instance()
    helper = getattr(app, "_whats_this_help", None)
    if helper is None:
        helper = app._whats_this_help = _Help(app)
    return helper


class QWhatsThis:
    """Control context help and show rich help text for individual widgets."""

    @staticmethod
    def enterWhatsThisMode():
        """Start inspecting widgets with the context-help cursor."""
        helper = _help()
        if not helper.active:
            helper.active = True
            QApplication.setOverrideCursor(QCursor(Qt.WhatsThisCursor))
            for action in tuple(helper.actions):
                action.setChecked(True)

    @staticmethod
    def leaveWhatsThisMode():
        """End widget inspection and restore the regular cursor."""
        helper = _help()
        if helper.active:
            helper.active = False
            QApplication.restoreOverrideCursor()
            for action in tuple(helper.actions):
                action.setChecked(False)

    @staticmethod
    def inWhatsThisMode():
        """Return whether clicking currently inspects widgets."""
        app = QApplication.instance()
        helper = getattr(app, "_whats_this_help", None)
        return helper is not None and helper.active

    @staticmethod
    def showText(pos, text, w=None):
        """Show a rich-text help bubble near the given global position."""
        QWhatsThis.leaveWhatsThisMode()
        _help().tips.show(QPoint(pos), str(text), w, QRect(), 2**31 - 1)

    @staticmethod
    def hideText():
        """Dismiss the help bubble."""
        app = QApplication.instance()
        helper = getattr(app, "_whats_this_help", None)
        if helper is not None:
            helper.tips.hide()

    @staticmethod
    def createAction(parent=None):
        """Create a checkable action for inspecting widgets."""
        action = QAction("What's This?", parent)
        action.setCheckable(True)
        action.setShortcut(QKeySequence(QKeySequence.WhatsThis))
        action.triggered.connect(lambda checked: QWhatsThis.enterWhatsThisMode() if checked
                                 else QWhatsThis.leaveWhatsThisMode())
        helper = _help()
        helper.actions.append(action)
        action.setChecked(helper.active)
        action.destroyed.connect(lambda obj: helper.actions.remove(obj))
        return action
