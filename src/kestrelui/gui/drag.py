"""Drag and drop events and the source-side drag object."""

from kestrelui.core import QEvent, QObject, QPoint, QPointF, QRect, Qt, Signal

from .image import QPixmap


class QDropEvent(QEvent):
    """Describe the payload and actions offered at a drop position."""

    def __init__(self, pos, actions, data, buttons, modifiers, type=QEvent.Drop):
        super().__init__(type)
        self._pos = QPointF(pos)
        self._scene_pos = self._global_pos = self._pos
        self._actions = Qt.DropActions(actions)
        self._mime = data
        self._buttons = Qt.MouseButtons(buttons)
        self._modifiers = Qt.KeyboardModifiers(modifiers)
        self._proposed = next((a for a in (Qt.CopyAction, Qt.MoveAction, Qt.LinkAction)
                               if self._actions & a), Qt.IgnoreAction)
        self._action = self._proposed
        self._source = None
        self.ignore()

    def pos(self):
        """Return the rounded widget-local position."""
        return self._pos.toPoint()

    def posF(self):
        """Return the floating-point widget-local position."""
        return QPointF(self._pos)

    position = posF

    def scenePosition(self):
        """Return the position in the receiving window, when known."""
        return QPointF(self._scene_pos)

    def globalPosition(self):
        """Return the screen position, when known."""
        return QPointF(self._global_pos)

    def mimeData(self):
        """Return the drag's MIME payload."""
        return self._mime

    def possibleActions(self):
        """Return the actions offered by the source."""
        return self._actions

    def proposedAction(self):
        """Return the default action for the current modifiers."""
        return self._proposed

    def dropAction(self):
        """Return the action currently selected by the receiver."""
        return self._action

    def setDropAction(self, action):
        """Select an offered action, falling back to the proposal if unavailable."""
        action = Qt.DropAction(action)
        valid = action == Qt.IgnoreAction or action in (Qt.CopyAction, Qt.MoveAction,
                                                         Qt.LinkAction, Qt.TargetMoveAction)
        self._action = action if valid and action & self._actions == action else self._proposed

    def acceptProposedAction(self):
        """Select the proposed action and accept the event."""
        self._action = self._proposed
        self.accept()

    def source(self):
        """Return the source object for an in-process drag."""
        return self._source

    def keyboardModifiers(self):
        """Return the keyboard modifiers at the pointer."""
        return self._modifiers

    def mouseButtons(self):
        """Return the buttons held at the pointer."""
        return self._buttons


    buttons = mouseButtons
    modifiers = keyboardModifiers


class QDragMoveEvent(QDropEvent):
    """Describe a drag move and allow caching the response within a rectangle."""

    def __init__(self, pos, actions, data, buttons, modifiers, type=QEvent.DragMove):
        super().__init__(pos, actions, data, buttons, modifiers, type)
        self._answer = QRect(self.pos().x(), self.pos().y(), 1, 1)
        self._cache = False

    def answerRect(self):
        """Return the widget-local rectangle covered by the response."""
        return QRect(self._answer)

    def accept(self, rect=None):
        """Accept this move and optionally cache acceptance inside rect."""
        super().accept()
        self._set_answer(rect)

    def ignore(self, rect=None):
        """Ignore this move and optionally cache rejection inside rect."""
        super().ignore()
        self._set_answer(rect)

    def _set_answer(self, rect):
        if rect is not None:
            self._answer = QRect(rect)
        self._cache = rect is not None and self._answer.contains(self.pos())


class QDragEnterEvent(QDragMoveEvent):
    """Offer a payload as the pointer enters a drop target."""

    def __init__(self, pos, actions, data, buttons, modifiers):
        super().__init__(pos, actions, data, buttons, modifiers, QEvent.DragEnter)


class QDragLeaveEvent(QEvent):
    """Notify a target that its active drag has left or was canceled."""

    def __init__(self):
        super().__init__(QEvent.DragLeave)


class QDrag(QObject):
    """Run a drag from a source widget in the current application."""

    actionChanged = Signal(Qt.DropAction)
    targetChanged = Signal(QObject)

    def __init__(self, source):
        super().__init__(source)
        self._mime = None
        self._pixmap = QPixmap()
        self._hotspot = QPoint()
        self._cursors = {}
        self._target = None
        self._actions = self._default = Qt.IgnoreAction

    def source(self):
        """Return the object that started the drag."""
        return type(self).parent(self)

    def target(self):
        """Return the current target, or the target of the completed drop."""
        return self._target

    def setMimeData(self, data):
        """Attach the payload transferred by the drag."""
        self._mime = data

    def mimeData(self):
        """Return the payload attached to the drag."""
        return self._mime

    def setPixmap(self, pixmap):
        """Set the image drawn beside the pointer during the drag."""
        self._pixmap = QPixmap(pixmap)

    def pixmap(self):
        """Return the drag image."""
        return QPixmap(self._pixmap)

    def setHotSpot(self, hotspot):
        """Set the logical offset from the pixmap origin to the pointer."""
        self._hotspot = QPoint(hotspot)

    def hotSpot(self):
        """Return the pointer offset within the pixmap."""
        return QPoint(self._hotspot)

    def setDragCursor(self, pixmap, action):
        """Set the cursor image used for a given action during the drag."""
        self._cursors[Qt.DropAction(action)] = QPixmap(pixmap)

    def dragCursor(self, action):
        """Return the custom cursor image for an action, if set."""
        return QPixmap(self._cursors.get(Qt.DropAction(action), QPixmap()))

    def supportedActions(self):
        """Return the actions offered in the current or last drag."""
        return self._actions

    def defaultAction(self):
        """Return the preferred action of the current or last drag."""
        return self._default

    def exec(self, supportedActions=Qt.MoveAction, defaultAction=Qt.IgnoreAction):
        """Run a nested event loop until the user drops or cancels."""
        from kestrelui.widgets import QApplication

        app = QApplication.instance()
        if self._mime is None or type(self).source(self) is None or app is None or app._drag_session is not None:
            return Qt.IgnoreAction
        self._actions = Qt.DropActions(supportedActions)
        if not self._actions:
            return Qt.IgnoreAction
        self._default = (Qt.DropAction(defaultAction) if defaultAction and defaultAction & self._actions == defaultAction
                         else next((a for a in (Qt.MoveAction, Qt.CopyAction, Qt.LinkAction)
                                    if self._actions & a), Qt.IgnoreAction))
        return app._exec_drag(self)

    exec_ = exec

    @staticmethod
    def cancel():
        """Cancel an in-process drag if one is running."""
        from kestrelui.widgets import QApplication

        app = QApplication.instance()
        if app is not None and app._drag_session is not None:
            app._drag_session.finish()
