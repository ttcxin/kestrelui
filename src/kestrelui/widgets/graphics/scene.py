"""Spatially indexed scene ownership, selection, painting, and dispatch."""

from collections import defaultdict
from contextlib import contextmanager
from copy import copy
from enum import IntEnum, IntFlag
from math import ceil, floor, isfinite
from weakref import WeakSet

import skia

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QObject, QEvent, QPoint, QPointF, QRect, QRectF, QTimer, Qt, Signal
from kestrelui.gui import QBrush, QFont as _QFont, QPalette as _QPalette, QPainter, QPainterPath, QPixmap, QPolygonF, QPrinter, QTransform
from kestrelui.gui.events import QFocusEvent

from ..application import QApplication
from ..style import QStyle, QStyleOptionGraphicsItem
from .effects import _layer
from .item import QGraphicsItem, QGraphicsItemGroup, QGraphicsObject, _enums, _rect_path
from .shapes import (
    QGraphicsEllipseItem, QGraphicsLineItem, QGraphicsPathItem, QGraphicsPixmapItem,
    QGraphicsPolygonItem, QGraphicsRectItem, QGraphicsSimpleTextItem,
)
from .text import QGraphicsTextItem

_RECT_PAINT = QGraphicsRectItem.paint
_RECT_BOUNDS = QGraphicsRectItem.boundingRect
_SCENE_HANDLERS = {

    QEvent.GraphicsSceneWheel: "wheelEvent",
    QEvent.GraphicsSceneContextMenu: "contextMenuEvent",
    QEvent.GraphicsSceneDragEnter: "dragEnterEvent",
    QEvent.GraphicsSceneDragMove: "dragMoveEvent",
    QEvent.GraphicsSceneDragLeave: "dragLeaveEvent",
    QEvent.GraphicsSceneDrop: "dropEvent",
    QEvent.GraphicsSceneHelp: "helpEvent",
    QEvent.FocusIn: "focusInEvent",
    QEvent.FocusOut: "focusOutEvent",
    QEvent.KeyPress: "keyPressEvent",
    QEvent.KeyRelease: "keyReleaseEvent",
    QEvent.InputMethod: "inputMethodEvent",

    QEvent.GraphicsSceneMousePress: "mousePressEvent",
    QEvent.GraphicsSceneMouseMove: "mouseMoveEvent",
    QEvent.GraphicsSceneMouseRelease: "mouseReleaseEvent",
    QEvent.GraphicsSceneMouseDoubleClick: "mouseDoubleClickEvent",
}


def _box(rect):
    x, y, width, height = rect.getRect()
    return x, y, x + width, y + height


def _overlaps(first, second):
    left, top, right, bottom = first
    return left < second[2] and top < second[3] and right > second[0] and bottom > second[1]


def _unite(first, second):
    if first is None:
        return second
    return min(first[0], second[0]), min(first[1], second[1]), max(first[2], second[2]), max(first[3], second[3])


def _rect(box):
    if box is None:
        return QRectF()
    x, y, r, b = box
    return QRectF(x, y, r - x, b - y)


def _cells(bounds):
    left, top, right, bottom = bounds
    x, y, r, b = floor(left / 64), floor(top / 64), floor(right / 64), floor(bottom / 64)
    if x == r and y == b:
        return ((x, y),)
    if (r - x + 1) * (b - y + 1) > 256:
        return None
    return tuple((i, j) for j in range(y, b + 1) for i in range(x, r + 1))


def _target_rect(painter):
    return QRectF(0, 0, _class_method(painter.viewport(), "width")(), _class_method(painter.viewport(), "height")())


def _fit_transform(source, target, mode):
    sx, sy = target.width() / source.width(), target.height() / source.height()
    if mode == Qt.KeepAspectRatio:
        sx = sy = min(sx, sy)
    elif mode == Qt.KeepAspectRatioByExpanding:
        sx = sy = max(sx, sy)
    return QTransform(sx, 0, 0, sy, target.x() - source.x() * sx, target.y() - source.y() * sy)


class _Grid:
    """Keep small entries in fixed cells and large entries in a separate set."""

    def __init__(self):
        self.entries = defaultdict(set)
        self.keys = {}
        self.large = set()

    def insert(self, item, box):
        keys = _cells(box)
        self.keys[item] = keys
        if keys is None:
            self.large.add(item)
        else:
            for key in keys:
                self.entries[key].add(item)

    def remove(self, item):
        if item not in self.keys:
            return
        keys = self.keys.pop(item)
        if keys is None:
            self.large.remove(item)
        else:
            for key in keys:
                cell = self.entries[key]
                cell.remove(item)
                if not cell:
                    del self.entries[key]

    def point(self, x, y):
        found = self.entries.get((floor(x / 64), floor(y / 64)), ())
        return self.large.union(found) if self.large else found

    def area(self, bounds):
        keys = _cells(bounds)
        if keys is None:
            return self.keys.keys()
        found = self.large.copy()
        for key in keys:
            found.update(self.entries.get(key, ()))
        return found


@_enums
class QGraphicsScene(QObject):
    """Own graphics items and coordinate their queries, drawing, and events."""

    changed = Signal(list)
    sceneRectChanged = Signal(QRectF)
    selectionChanged = Signal()
    focusItemChanged = Signal(QGraphicsItem, QGraphicsItem, Qt.FocusReason)

    class ItemIndexMethod(IntEnum):
        """Choose spatial grid lookups or a linear scan."""

        BspTreeIndex = 0
        NoIndex = -1

    class SceneLayer(IntFlag):
        """Identify which portions of the scene to invalidate."""

        ItemLayer = 1
        BackgroundLayer = 2
        ForegroundLayer = 4
        AllLayers = 0xFFFF

    SceneLayers = SceneLayer

    def __init__(self, *args, parent=None):
        if args and (isinstance(args[-1], QObject) or args[-1] is None):
            args, parent = args[:-1], args[-1]
        super().__init__(parent)
        self._explicit_rect = QRectF(*args)
        self._growing_bounds = self._emitted_bounds = None
        self._members = {}
        self._needs_index = {}
        self._unscaled = set()
        self._next_order = 0
        self._grid = _Grid()
        self._index_method = self.BspTreeIndex
        self._depth = 0
        self._views = WeakSet()
        self._background, self._foreground = QBrush(), QBrush()
        self._damage = []
        self._dirty_bounds = None
        self._change_posted = False
        self._scene_selected = {}
        self._selection_area = QPainterPath()
        self._selection_depth = 0
        self._selection_pending = False
        self._focus_item = self._last_focus_item = None
        self._has_scene_focus = False
        self._active_views = WeakSet()
        self._active_panel = None
        self._focus_on_touch = True
        self._minimum_render_size = 0.
        self._scene_font = self._scene_palette = self._scene_style = None
        self._drop_target = None
        self._shortcut_items = {}
        self._action_widgets = {}
        self._modal_panels = set()
        self._sticky_focus = False
        self._grabs = {"mouse": [], "keyboard": []}
        self._drag_items = {}
        self._drag_click = None
        self._drag_origin = QPointF()
        self._drag_moved = False
        self._hover_item = None

    def _destroy(self):
        if not self._deleted and not self._destroying:
            from .view import QGraphicsView

            for view in type(self).views(self):
                QGraphicsView.setScene(view, None)
            type(self).clear(self)
        super()._destroy()


    def advance(self):
        """Run the prepare and commit phases for every item in the scene."""
        members = tuple(self._members)
        for phase in (0, 1):
            for item in members:
                if item._scene is self:
                    type(item).advance(item, phase)

    def font(self):
        """Return the scene's explicit font or the current application font."""
        return _QFont(self._scene_font or (QApplication.font() if QApplication.instance() else _QFont()))

    def setFont(self, font):
        """Set the inherited graphics-widget font and notify affected items."""
        self._scene_font = _QFont(font)
        self._notify_widgets(QEvent.FontChange)

    def palette(self):
        """Return the scene's explicit palette or the current application palette."""
        return _QPalette(self._scene_palette or (QApplication.palette() if QApplication.instance() else _QPalette()))

    def setPalette(self, palette):
        """Set the inherited graphics-widget palette and request repainting."""
        self._scene_palette = _QPalette(palette)
        self._notify_widgets(QEvent.PaletteChange)

    def style(self):
        """Return the scene's style or the application style."""
        return self._scene_style or (QApplication.style() if QApplication.instance() else None)

    def setStyle(self, style):
        """Choose the style used by unstyled graphics widgets."""
        self._scene_style = style
        self._notify_widgets(QEvent.StyleChange)

    def _notify_widgets(self, kind):
        for item in tuple(self._members):
            if item._scene is self and type(item).isWidget(item):
                _virtual(item, "sceneEvent")(QEvent(kind))
        type(self).update(self)

    def minimumRenderSize(self):
        """Return the minimum projected width or height required for drawing."""
        return self._minimum_render_size

    def setMinimumRenderSize(self, size):
        """Skip items that project smaller than this pixel threshold."""
        self._minimum_render_size = float(size)
        type(self).update(self)

    def focusOnTouch(self):
        """Return whether a touch-generated pointer press may change focus."""
        return self._focus_on_touch

    def setFocusOnTouch(self, enabled):
        """Choose whether a touch-generated pointer press may change focus."""
        self._focus_on_touch = bool(enabled)

    def isActive(self):
        """Return whether an observing view currently activates this scene."""
        return bool(self._active_views)

    def activePanel(self):
        """Return the scene's current activation panel when a view is active."""
        return self._active_panel if type(self).isActive(self) else None

    def setActivePanel(self, item):
        """Change which panel receives window activation and focus."""
        if item is not None and (item._scene is not self or not type(item).isPanel(item) or not type(item).isVisible(item)):
            return
        old = self._active_panel
        if old is item:
            return
        self._active_panel = item
        if old is not None:
            type(self).sendEvent(self, old, QEvent(QEvent.WindowDeactivate))
        if item is not None:
            type(self).sendEvent(self, item, QEvent(QEvent.WindowActivate))
        if self._focus_item is not None and self._focus_item.panel() is not item:
            type(self).setFocusItem(self, None)
        type(self).update(self)

    def activeWindow(self):
        """Return the active panel if it is a graphics window."""
        panel = type(self).activePanel(self)
        return panel if panel is not None and panel.isWindow() else None

    def setActiveWindow(self, widget):
        """Activate a graphics window belonging to this scene."""
        if widget is None or widget.isWindow():
            type(self).setActivePanel(self, widget)

    def _blocking_panel(self, item):
        for panel in sorted(self._modal_panels, key=QGraphicsItem._order_key, reverse=True):
            modality = panel._panel_modality
            if not modality or not panel.isPanel() or not panel.isVisible() or not panel.isEnabled():
                continue
            if item is panel or panel.isAncestorOf(item):
                continue
            enclosing = panel._parent_item
            if modality == panel.SceneModal or enclosing is not None and (
                    enclosing is item or enclosing.isAncestorOf(item)):
                return panel
        return None

    def _enforce_modal_panel(self):
        if self._focus_item is not None and self._blocking_panel(self._focus_item) is not None:
            type(self).setFocusItem(self, None)
        for kind in self._grabs:
            for item, _ in tuple(self._grabs[kind]):
                if self._blocking_panel(item) is not None:
                    self._remove_grabber(kind, item)

    def hasFocus(self):
        """Return whether the scene currently owns keyboard focus."""
        return self._has_scene_focus

    def setFocus(self, focusReason=Qt.OtherFocusReason):
        """Give the scene keyboard focus and restore its last eligible item."""
        if not self._has_scene_focus:
            QApplication.sendEvent(self, QFocusEvent(QEvent.FocusIn, focusReason))

    def clearFocus(self):
        """Clear scene focus while remembering the last focused item."""
        if self._has_scene_focus or self._focus_item is not None:
            QApplication.sendEvent(self, QFocusEvent(QEvent.FocusOut, Qt.OtherFocusReason))

    def focusInEvent(self, event):
        """Restore focused-item delivery when entering the scene."""
        self._has_scene_focus = True
        if self._focus_item is None:
            type(self).setFocusItem(self, self._last_focus_item, event.reason())
        if self._focus_item is None and event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason):
            _virtual(self, "focusNextPrevChild")(event.reason() == Qt.TabFocusReason)
        event.accept()

    def focusOutEvent(self, event):
        """Remember and release the focused item when leaving the scene."""
        self._has_scene_focus = False
        if self._focus_item is not None:
            self._last_focus_item = self._focus_item
        type(self).setFocusItem(self, None, event.reason())
        event.accept()

    def focusNextPrevChild(self, next):
        """Move focus among eligible graphics widgets in scene tab order."""
        from .layouts import QGraphicsWidget

        widgets = [item for item in self._members if isinstance(item, QGraphicsWidget)
                   and item.focusPolicy() & Qt.TabFocus and type(item).isVisible(item) and type(item).isEnabled(item)
                   and self._blocking_panel(item) is None]
        if not widgets:
            return False
        for item in tuple(widgets):
            successor = item._tab_next
            if successor in widgets and successor is not item:
                widgets.remove(successor)
                widgets.insert(widgets.index(item) + 1, successor)
        focus = self._focus_item
        step = 1 if next else -1
        index = widgets.index(focus) + step if focus in widgets else (0 if next else -1)
        widget = widgets[index % len(widgets)]
        type(self).setFocusItem(self, widget, Qt.TabFocusReason if next else Qt.BacktabFocusReason)
        return True

    def _send_keyboard_event(self, event):
        item = self._grabber("keyboard") or self._focus_item
        event.setAccepted(item is not None)
        if item is not None and not type(self).sendEvent(self, item, event):
            event.ignore()

    def keyPressEvent(self, event):
        """Send keys to the grabber or focus item and handle unclaimed Tab."""
        if self._activate_shortcut(event):
            return
        self._send_keyboard_event(event)
        if not event.isAccepted() and event.key() in (Qt.Key_Tab, Qt.Key_Backtab):
            event.setAccepted(_virtual(self, "focusNextPrevChild")(event.key() == Qt.Key_Tab
                                                      and not event.modifiers() & Qt.ShiftModifier))

    def _activate_shortcut(self, event):
        from kestrelui.gui import QKeySequence

        pressed = event.key() | int(event.modifiers())
        matches = []
        actions = []
        for widget in tuple(self._action_widgets):
            if not widget.isVisible() or not widget.isEnabled():
                continue
            if self._blocking_panel(widget) is not None:
                continue
            for action in widget._graphics_actions:
                if (action not in actions and action.isEnabled() and action.isVisible()
                        and (not event.isAutoRepeat() or action.autoRepeat())
                        and widget._matches_shortcut_context(action.shortcutContext())
                        and any(key.count() == 1 and int(key[0]) == pressed for key in action.shortcuts())):
                    actions.append(action)
        for shortcut_id, entry in tuple(self._shortcut_items.items()):
            widget, key, context, enabled, repeat = entry
            if (enabled and (repeat or not event.isAutoRepeat()) and widget.isVisible() and widget.isEnabled()
                    and self._blocking_panel(widget) is None and widget._matches_shortcut_context(context)
                    and key.count() == 1 and int(key[0]) == pressed):
                matches.append((widget, key, shortcut_id))
        if not matches and not actions:
            return False
        if len(actions) == 1 and not matches:
            actions[0].trigger()
        if matches:
            widget, key, shortcut_id = matches[0]
            from kestrelui.gui.events import QShortcutEvent

            type(self).sendEvent(self, widget, QShortcutEvent(QKeySequence(key), shortcut_id, len(matches) + len(actions) > 1))
        event.accept()
        return True

    def keyReleaseEvent(self, event):
        """Send key release to the grabber or focus item."""
        self._send_keyboard_event(event)

    def inputMethodEvent(self, event):
        """Send committed and preedit text to the focus item."""
        item = self._focus_item
        event.setAccepted(item is not None and bool(item._flags & item.ItemAcceptsInputMethod))
        if event.isAccepted() and not type(self).sendEvent(self, item, event):
            event.ignore()

    def inputMethodQuery(self, query):
        """Query input-method state, mapping item rectangles into scene coordinates."""
        item = self._focus_item
        if item is None:
            return None
        result = _virtual(item, "inputMethodQuery")(query)
        return type(item).mapRectToScene(item, QRectF(result)) if isinstance(result, (QRect, QRectF)) else result

    def _positioned_event(self, event, targets):
        viewport = event.widget()
        view = viewport.parentWidget() if viewport is not None else None
        for item in targets:
            if item is None or not type(item).isEnabled(item) or self._blocking_panel(item) is not None:
                continue
            if view in self._views:
                mapping = view.viewportTransform()
                position = type(item).deviceTransform(item, mapping).inverted()[0].map(mapping.map(event.scenePos()))
            else:
                position = type(item).mapFromScene(item, event.scenePos())
            event.setPos(position)
            event.accept()
            try:
                if type(self).sendEvent(self, item, event) and event.isAccepted():
                    return item
            finally:
                event.setPos(event.scenePos())
        event.ignore()
        return None

    def _event_items(self, event):
        viewport = event.widget()
        view = viewport.parentWidget() if viewport is not None else None
        if view in self._views:
            return view.items(view.viewportTransform().map(event.scenePos()))
        return type(self).items(self, event.scenePos())

    def wheelEvent(self, event):
        """Offer scrolling to the topmost eligible item under the pointer."""
        self._positioned_event(event, self._event_items(event))

    def contextMenuEvent(self, event):
        """Offer a context request to hit items or the keyboard focus item."""
        targets = [self._focus_item] if event.reason() == event.Keyboard else self._event_items(event)
        self._positioned_event(event, targets)

    def dragEnterEvent(self, event):
        """Begin a scene drag and allow movement between items."""
        if getattr(event, "_view_dispatch", None) is not None:
            self._dispatch_view_pointer(event)
        else:
            self._drop_target = None
            event.accept()

    def dragMoveEvent(self, event):
        """Retarget the drag as it crosses items accepting drops."""
        from .events import QGraphicsSceneDragDropEvent

        if getattr(event, "_view_dispatch", None) is not None:
            self._dispatch_view_pointer(event)
            return
        previous = self._drop_target
        target = None
        for item in self._event_items(event):
            if not type(item).acceptDrops(item):
                continue
            if item is previous:
                target = item
                break
            enter = QGraphicsSceneDragDropEvent(QEvent.GraphicsSceneDragEnter)
            enter.__dict__.update(event.__dict__)
            enter._type = QEvent.GraphicsSceneDragEnter
            if self._positioned_event(enter, (item,)) is not None:
                target = item
                event.setDropAction(enter.dropAction())
                break
        if target is not previous and previous is not None:
            leave = QGraphicsSceneDragDropEvent(QEvent.GraphicsSceneDragLeave)
            type(self).sendEvent(self, previous, leave)
        self._drop_target = target
        self._positioned_event(event, (target,))

    def dragLeaveEvent(self, event):
        """Notify the current target that the drag left the scene."""
        if getattr(event, "_view_dispatch", None) is not None:
            self._dispatch_view_pointer(event)
            return
        target, self._drop_target = self._drop_target, None
        self._positioned_event(event, (target,))

    def dropEvent(self, event):
        """Deliver the drop to the current accepting target."""
        if getattr(event, "_view_dispatch", None) is not None:
            self._dispatch_view_pointer(event)
            return
        target, self._drop_target = self._drop_target, None
        self._positioned_event(event, (target,))

    def sceneRect(self):
        """Return the explicit scene rect or the accumulated item extent."""
        if not self._explicit_rect.isNull():
            return QRectF(self._explicit_rect)
        self._sync_index()
        return _rect(self._growing_bounds)

    def setSceneRect(self, *args):
        """Set the scene's logical boundary, or a null rectangle for automatic bounds."""
        previous = type(self).sceneRect(self)
        self._explicit_rect = QRectF(*args)
        rect = type(self).sceneRect(self)
        if rect != previous:
            self._emitted_bounds = self._growing_bounds
            _signal(self, "sceneRectChanged").emit(rect)
        type(self).update(self)

    def width(self):
        """Return the scene rectangle's width."""
        return type(self).sceneRect(self).width()

    def height(self):
        """Return the scene rectangle's height."""
        return type(self).sceneRect(self).height()

    def itemsBoundingRect(self):
        """Return the union of current item bounds in scene coordinates."""
        self._sync_index()
        bounds = None
        for item in self._members:
            if item._bounds_cache is not None:
                bounds = _unite(bounds, item._bounds_cache[0])
        return _rect(bounds)

    def views(self):
        """Return the views currently observing this scene."""
        return list(self._views)

    def itemIndexMethod(self):
        """Return the configured item lookup method."""
        return self._index_method

    def setItemIndexMethod(self, method):
        """Switch between the spatial grid and linear lookup."""
        method = self.ItemIndexMethod(method)
        if method == self._index_method:
            return
        self._index_method = method
        self._grid = _Grid()
        if method == self.BspTreeIndex:
            for item in self._members:
                if item._bounds_cache is not None:
                    self._grid.insert(item, item._bounds_cache[1])

    def bspTreeDepth(self):
        """Return the stored BSP depth hint."""
        return self._depth

    def setBspTreeDepth(self, depth):
        """Store a depth hint for compatibility with BSP-based clients."""
        self._depth = max(0, int(depth))

    def _attach(self, item, *, deferred=False, checked=False):
        if not checked:
            destination = _virtual(item, "itemChange")(item.ItemSceneChange, self)
            if destination is not self:
                if destination is not None:
                    destination.addItem(item)
                return
        members = (item,) if type(item) is QGraphicsRectItem and not item._child_items else item._subtree()
        for member in members:
            if member in self._members:
                continue
            if member is not item:
                member.itemChange(member.ItemSceneChange, self)
            member._scene = self
            self._next_order += 1
            member._index_order = self._next_order
            member._stack_cache = None
            self._members[member] = None
            if member._panel_modality:
                self._modal_panels.add(member)
            if deferred:
                self._needs_index[member] = None
            else:
                self._index_item(member)
            if member._selected:
                self._selection_changed(member)
            _virtual(member, "itemChange")(member.ItemSceneHasChanged, self)
            if type(member).isWidget(member):
                self._shortcut_items.update(member._pending_shortcuts)
                member._pending_shortcuts.clear()
                if member._graphics_actions:
                    self._action_widgets[member] = None
            if member._requested_active or (type(member).isPanel(member) and self._active_panel is None):
                type(self).setActivePanel(self, member.panel())
        self._schedule_change()

    def addItem(self, item):
        """Add an item and its descendants, transferring scene ownership."""
        if item._scene is self:
            return
        destination = _virtual(item, "itemChange")(item.ItemSceneChange, self)
        if destination is not self:
            if destination is not None:
                destination.addItem(item)
            return
        if item._scene is not None:
            item._scene.removeItem(item)
        if item._parent_item is not None and item._parent_item._scene is not self:
            type(item).setParentItem(item, None)
        with self._selection_batch():
            self._attach(item, checked=True)

    def _detach(self, item):
        for member in tuple(item._subtree()):
            if member not in self._members:
                continue
            member.clearFocus()
            if self._last_focus_item is member:
                self._last_focus_item = None
            if self._active_panel is member:
                type(self).setActivePanel(self, None)
            if self._drop_target is member:
                self._drop_target = None
            if member.isWidget():
                self._action_widgets.pop(member, None)
                member._pending_shortcuts.clear()
                for shortcut_id, entry in tuple(self._shortcut_items.items()):
                    if entry[0] is member:
                        member._pending_shortcuts[shortcut_id] = self._shortcut_items.pop(shortcut_id)
            member.ungrabMouse()
            member.ungrabKeyboard()
            if self._hover_item is member:
                self._hover_item = None
            if member._bounds_cache is not None:
                self._queue_box(member._bounds_cache[1])
            self._grid.remove(member)
            self._needs_index.pop(member, None)
            self._unscaled.discard(member)
            del self._members[member]
            self._modal_panels.discard(member)
            if member in self._scene_selected:
                self._scene_selected.pop(member)
                self._selection_pending = True
            member.itemChange(member.ItemSceneChange, None)
            member._scene = member._bounds_cache = None
            member.itemChange(member.ItemSceneHasChanged, None)

    def removeItem(self, item):
        """Remove an item and its descendants without deleting the item."""
        if item._scene is self:
            with self._selection_batch():
                self._detach(item)
                if item._parent_item is not None:
                    type(item).setParentItem(item, None)

    def clear(self):
        """Delete all items owned by the scene and keep the scene itself."""
        with self._selection_batch():
            members = list(self._members)
            for item in members:
                if item._scene is self and item._parent_item is None:
                    self._detach(item)
            for item in reversed(members):
                if isinstance(item, QGraphicsObject):
                    item._destroy()
                else:
                    if item._effect is not None:
                        item._effect._destroy()
                    if item._parent_item is not None:
                        type(item).setParentItem(item, None)

    @staticmethod
    def _pen_brush(item, rest, pen, brush):
        if rest:
            pen = rest[0]
        if len(rest) > 1:
            brush = rest[1]
        if pen is not None:
            item.setPen(pen)
        if brush is not None:
            item.setBrush(brush)
        return item

    def _add_shape(self, cls, args, pen=None, brush=None):
        count = 4 if args and isinstance(args[0], (int, float)) else 1
        item = cls(*args[:count])
        type(self).addItem(self, self._pen_brush(item, args[count:], pen, brush))
        return item

    def addRect(self, *args, pen=None, brush=None):
        """Create and add a rectangle from coordinates or a QRectF."""
        return self._add_shape(QGraphicsRectItem, args, pen, brush)

    def addEllipse(self, *args, pen=None, brush=None):
        """Create and add an ellipse bounded by the given rectangle."""
        return self._add_shape(QGraphicsEllipseItem, args, pen, brush)

    def addLine(self, *args, pen=None):
        """Create and add a line from a segment or four coordinates."""
        return self._add_shape(QGraphicsLineItem, args, pen)

    def addPath(self, path, pen=None, brush=None):
        """Create and add a painter path."""
        return self._add_shape(QGraphicsPathItem, (path,), pen, brush)

    def addPolygon(self, polygon, pen=None, brush=None):
        """Create and add a polygon."""
        return self._add_shape(QGraphicsPolygonItem, (polygon,), pen, brush)

    def addPixmap(self, pixmap):
        """Create and add a pixmap item."""
        item = QGraphicsPixmapItem(pixmap)
        type(self).addItem(self, item)
        return item

    def addSimpleText(self, text, font=None):
        """Create and add a small plain text item."""
        item = QGraphicsSimpleTextItem(text)
        if font is not None:
            item.setFont(font)
        type(self).addItem(self, item)
        return item

    def addText(self, text, font=None):
        """Create and add a document-backed text item."""
        item = QGraphicsTextItem(text)
        if font is not None:
            item.setFont(font)
        type(self).addItem(self, item)
        return item

    def addWidget(self, widget, flags=Qt.Widget):
        """Embed a widget in a newly added graphics proxy."""
        from .layouts import QGraphicsProxyWidget

        proxy = QGraphicsProxyWidget(wFlags=flags)
        proxy.setWidget(widget)
        type(self).addItem(self, proxy)
        return proxy

    def createItemGroup(self, items):
        """Group the items under their deepest shared ancestor."""
        items = list(items)
        parent = items[0].parentItem() if items else None
        while parent is not None and any(not parent.isAncestorOf(item) for item in items):
            parent = parent.parentItem()
        group = QGraphicsItemGroup(parent)
        type(self).addItem(self, group)
        for item in items:
            group.addToGroup(item)
        return group

    def destroyItemGroup(self, group):
        """Ungroup children, preserving their transforms and the scene."""
        for item in group.childItems():
            group.removeFromGroup(item)
        type(self).removeItem(self, group)

    def _schedule_change(self):
        if not self._change_posted:
            self._change_posted = True
            QTimer.singleShot(0, self._flush_changes)

    def _queue_box(self, box):
        if box is not None:
            if self._dirty_bounds is None and len(self._damage) < 128:
                self._damage.append(box)
            else:
                if self._dirty_bounds is None:
                    for entry in self._damage:
                        self._dirty_bounds = _unite(self._dirty_bounds, entry)
                    self._damage.clear()
                self._dirty_bounds = _unite(self._dirty_bounds, box)
            self._schedule_change()

    def _flush_changes(self):
        if self._deleted:
            return
        self._sync_index()
        self._change_posted = False
        if self._growing_bounds != self._emitted_bounds:
            self._emitted_bounds = self._growing_bounds
            if self._explicit_rect.isNull():
                _signal(self, "sceneRectChanged").emit(_rect(self._growing_bounds))
        boxes = self._damage if self._dirty_bounds is None else [self._dirty_bounds]
        self._damage, self._dirty_bounds = [], None
        if boxes:
            _signal(self, "changed").emit([_rect(box) for box in boxes])

    def _geometry_dirty(self, item):
        if item not in self._needs_index:
            self._needs_index[item] = None
            if item._bounds_cache is not None:
                self._queue_box(item._bounds_cache[1])
            self._schedule_change()
        if item in self._unscaled or item._ignores_transform():
            for view in self._views:
                view.updateScene([])
        parent = item._parent_item
        while parent is not None:
            if isinstance(parent, QGraphicsItemGroup) or parent._effect is not None:
                if parent._bounds_cache is not None and parent not in self._needs_index:
                    self._queue_box(parent._bounds_cache[1])
                self._needs_index[parent] = None
            parent = parent._parent_item

    def _sync_index(self):
        if not self._needs_index:
            return
        dirty, self._needs_index = self._needs_index, {}
        for item in dirty:
            if item._scene is self:
                self._index_item(item)

    def _index_item(self, item):
        if item._bounds_cache is not None:
            self._grid.remove(item)
        rect_item = type(item) is QGraphicsRectItem
        bound = _virtual(item, 'boundingRect')
        if rect_item and getattr(bound, "__func__", None) is _RECT_BOUNDS:
            # Rectangle bounds are replaced on mutation and the scene reads
            # them without changing the public value returned by the item.
            bounds = item._bounds()
        else:
            bounds = bound()
        if bounds.isEmpty():
            item._bounds_cache = None
            self._unscaled.discard(item)
            return
        matrix = item._scene_matrix()
        local_box = _box(bounds)
        translated = matrix.type() <= QTransform.TxTranslate
        if translated:
            x, y = matrix.dx(), matrix.dy()
            l, t, r, b = local_box
            scene_box = (l + x, t + y, r + x, b + y) if x or y else local_box
        else:
            scene_box = _box(matrix.mapRect(bounds))
        effect = item._effect
        if effect is not None and effect.isEnabled():
            effect_bounds = bounds.united(type(item).childrenBoundingRect(item)) if item._child_items else bounds
            paint_box = _box(matrix.mapRect(effect.boundingRectFor(effect_bounds)))
        else:
            paint_box = scene_box
        if not (isfinite(paint_box[0]) and isfinite(paint_box[1])
                and isfinite(paint_box[2]) and isfinite(paint_box[3])):
            item._bounds_cache = None
            self._unscaled.discard(item)
            return
        item._bounds_cache = scene_box, paint_box, bounds
        item._option_rect = None
        if rect_item or isinstance(item, QGraphicsRectItem):
            item._scene_rect_path = None
            # Keep the indexed geometry for this paint pass even if another
            # item's paint callback changes the rectangle before it is drawn.
            item._indexed_rect = (item._rect, x, y) if translated and not item._rect.isEmpty() else None
        self._growing_bounds = _unite(self._growing_bounds, scene_box)
        if item._ignores_transform():
            self._unscaled.add(item)
        else:
            self._unscaled.discard(item)
        if self._index_method == self.BspTreeIndex:
            self._grid.insert(item, paint_box)
        self._queue_box(paint_box)

    def _item_update(self, item, rect):
        if item._bounds_cache is not None:
            box = (item._bounds_cache[1] if rect is None or item._effect is not None
                   else _box(item._scene_matrix().mapRect(rect)))
            self._queue_box(box)
        for view in self._views if item._ignores_transform() else ():
            view.updateScene([])
        parent = item._parent_item
        while parent is not None:
            if parent._effect is not None and parent._effect.isEnabled() and parent._bounds_cache is not None:
                self._queue_box(parent._bounds_cache[1])
            parent = parent._parent_item

    def _point_candidates(self, point):
        if self._index_method == self.NoIndex:
            return self._members
        found = self._grid.point(point.x(), point.y())
        return self._unscaled.union(found) if self._unscaled else found

    def _area_candidates(self, bounds):
        if self._index_method == self.NoIndex:
            return self._members
        found = self._grid.area(bounds)
        return self._unscaled.union(found) if self._unscaled else found

    @staticmethod
    def _hit_enabled(item):
        return item._bounds_cache is not None and type(item).isVisible(item) and type(item).effectiveOpacity(item) > 0

    @staticmethod
    def _local_point(item, point, transform, device):
        if device is not None and item._ignores_transform():
            inverse, ok = type(item).deviceTransform(item, transform).inverted()
            return inverse.map(device) if ok else None
        matrix = item._scene_matrix()
        if matrix.type() <= QTransform.TxTranslate:
            return QPointF(point.x() - matrix.dx(), point.y() - matrix.dy())
        inverse, ok = item._scene_inverse()
        return inverse.map(point) if ok else None

    @classmethod
    def _passes_clip(cls, item, point, transform, device):
        parent = item._parent_item
        while parent is not None:
            if parent._flags & parent.ItemClipsChildrenToShape:
                local = cls._local_point(parent, point, transform, device)
                if local is None or not parent.contains(local):
                    return False
            parent = parent._parent_item
        return True

    def _point_hits(self, point, mode, transform=None):
        self._sync_index()
        px, py = point.x(), point.y()
        device = transform.map(point) if transform is not None and self._unscaled else None
        for item in self._point_candidates(point):
            cache = item._bounds_cache
            if cache is None:
                continue
            l, t, r, b = cache[0]
            if not (l <= px <= r and t <= py <= b or device is not None and item in self._unscaled):
                continue
            if not item._visible_item or not item._opacity:
                continue
            if item._parent_item is not None and not self._hit_enabled(item):
                continue
            local = self._local_point(item, point, transform, device)
            if local is None or not (cache[2].contains(local) if mode & 2 else _virtual(item, "contains")(local)):
                continue
            if item._parent_item is None or self._passes_clip(item, point, transform, device):
                yield item

    def _area_hits(self, query, mode, transform):
        bounds = _box(query.controlPointRect())
        for item in self._area_candidates(bounds):
            if not self._hit_enabled(item):
                continue
            unscaled = transform is not None and item in self._unscaled
            if not unscaled and not _overlaps(item._bounds_cache[0], bounds):
                continue
            matrix = (type(item).deviceTransform(item, transform) * transform.inverted()[0]
                      if unscaled else item._scene_matrix())
            inverse, ok = matrix.inverted()
            if not ok:
                continue
            local_query = inverse.map(query)
            parent = item._parent_item
            while parent is not None:
                if parent._flags & parent.ItemClipsChildrenToShape:
                    local_query = local_query.intersected(type(parent).mapToItem(parent, item, _virtual(parent, "shape")()))
                parent = parent._parent_item
            if _virtual(item, "collidesWithPath")(local_query, mode):
                yield item

    def items(self, *args, mode=Qt.IntersectsItemShape, order=Qt.DescendingOrder, deviceTransform=None):
        """Return items in stacking order, optionally filtered by a point or area."""
        self._sync_index()
        if not args or isinstance(args[0], Qt.SortOrder):
            hits = self._members
            if args:
                order = args[0]
        else:
            if isinstance(args[0], (int, float)) and len(args) >= 4:
                geometry, rest = QRectF(*args[:4]), args[4:]
            else:
                geometry, *rest = args
            if rest:
                mode = rest[0]
            if len(rest) > 1:
                order = rest[1]
            if len(rest) > 2:
                deviceTransform = rest[2]
            if isinstance(geometry, (QPoint, QPointF)):
                hits = self._point_hits(geometry, mode, deviceTransform)
            else:
                if isinstance(geometry, (QRect, QRectF)):
                    geometry = _rect_path(QRectF(geometry).normalized())
                elif not isinstance(geometry, QPainterPath):
                    polygon = QPolygonF(geometry)
                    geometry = QPainterPath()
                    geometry.addPolygon(polygon)
                    geometry.closeSubpath()
                hits = self._area_hits(geometry, mode, deviceTransform)
        return sorted(hits, key=QGraphicsItem._order_key, reverse=order == Qt.DescendingOrder)

    def itemAt(self, *args):
        """Return the topmost item at a scene point for the given view transform."""
        if len(args) == 3:
            point, transform = QPointF(*args[:2]), args[2]
        else:
            point, transform = args[0], args[1] if len(args) == 2 else None
        return max(self._point_hits(point, Qt.IntersectsItemShape, transform),
                   default=None, key=QGraphicsItem._order_key)

    def collidingItems(self, item, mode=Qt.IntersectsItemShape):
        """Return visible candidates that collide with an item in stacking order."""
        self._sync_index()
        if item._bounds_cache is None:
            return []
        candidates = self._area_candidates(item._bounds_cache[0])
        hits = (other for other in candidates if other is not item and self._hit_enabled(other)
                and _overlaps(other._bounds_cache[0], item._bounds_cache[0])
                and _virtual(item, "collidesWithItem")(other, mode))
        return sorted(hits, key=QGraphicsItem._order_key, reverse=True)

    @contextmanager
    def _selection_batch(self):
        self._selection_depth += 1
        try:
            yield
        finally:
            self._selection_depth -= 1
            if self._selection_depth == 0 and self._selection_pending:
                self._selection_pending = False
                _signal(self, "selectionChanged").emit()

    def _selection_changed(self, item):
        if item._selected:
            self._scene_selected[item] = None
        else:
            self._scene_selected.pop(item, None)
        if self._selection_depth:
            self._selection_pending = True
        else:
            _signal(self, "selectionChanged").emit()

    def selectedItems(self):
        """Return the scene's currently selected top-level selections."""
        return list(self._scene_selected)

    def clearSelection(self):
        """Deselect every selected item in a single notification."""
        with self._selection_batch():
            for item in type(self).selectedItems(self):
                type(item).setSelected(item, False)

    def selectionArea(self):
        """Return a copy of the latest selection path."""
        return QPainterPath(self._selection_area)

    def setSelectionArea(self, path, *args, selectionOperation=Qt.ReplaceSelection,
                         mode=Qt.IntersectsItemShape, deviceTransform=None):
        """Select items matching an area, with optional additive selection."""
        for arg in args:
            if isinstance(arg, QTransform):
                deviceTransform = arg
            elif isinstance(arg, Qt.ItemSelectionOperation):
                selectionOperation = arg
            else:
                mode = arg
        self._select_area(path, selectionOperation, mode, deviceTransform)

    def _select_area(self, path, operation, mode, transform, keep=()):
        self._selection_area = QPainterPath(path)
        hits = {type(item).group(item) or item for item in type(self).items(self, path, mode, Qt.DescendingOrder, transform)}
        hits.update(item for item in keep if type(item).scene(item) is self)
        with self._selection_batch():
            if operation == Qt.ReplaceSelection:
                for item in type(self).selectedItems(self):
                    if item not in hits:
                        type(item).setSelected(item, False)
            for item in hits:
                type(item).setSelected(item, True)

    def setStickyFocus(self, enabled):
        """Choose whether background clicks retain the focus item."""
        self._sticky_focus = bool(enabled)

    def stickyFocus(self):
        """Return whether background clicks keep item focus."""
        return self._sticky_focus

    def focusItem(self):
        """Return the item receiving key events in this scene."""
        return self._focus_item

    def setFocusItem(self, item, reason=Qt.OtherFocusReason):
        """Move keyboard focus to a visible and focusable scene item."""
        if item is not None:
            item = item._resolved_focus_proxy()
        if item is not None and (item._scene is not self or not item._flags & item.ItemIsFocusable
                                 or not type(item).isEnabled(item) or not type(item).isVisible(item)
                                 or self._blocking_panel(item) is not None):
            return
        old = self._focus_item
        if item is old:
            return
        self._focus_item = item
        if old is not None:
            type(self).sendEvent(self, old, QFocusEvent(QEvent.FocusOut, reason))
        if item is not None:
            type(self).sendEvent(self, item, QFocusEvent(QEvent.FocusIn, reason))
        for view in self._views:
            view._sync_input_method()
        _signal(self, "focusItemChanged").emit(item, old, reason)

    def mouseGrabberItem(self):
        """Return the item at the top of the mouse grab stack."""
        return self._grabber("mouse")

    def _grabber(self, kind):
        stack = self._grabs[kind]
        return stack[-1][0] if stack else None

    def _set_grabber(self, kind, item, explicit=True):
        stack = self._grabs[kind]
        old = self._grabber(kind)
        if item is old:
            if explicit:
                stack[-1] = item, True
            return
        if stack and not stack[-1][1]:
            stack.pop()
        if old is not None:
            type(self).sendEvent(self, old, QEvent(QEvent.UngrabMouse if kind == "mouse" else QEvent.UngrabKeyboard))
        stack[:] = [(grabbing, manual) for grabbing, manual in stack if grabbing is not item]
        stack.append((item, explicit))
        type(self).sendEvent(self, item, QEvent(QEvent.GrabMouse if kind == "mouse" else QEvent.GrabKeyboard))

    def _remove_grabber(self, kind, item):
        stack = self._grabs[kind]
        old = self._grabber(kind)
        stack[:] = [(grabbing, manual) for grabbing, manual in stack if grabbing is not item]
        if old is item:
            type(self).sendEvent(self, old, QEvent(QEvent.UngrabMouse if kind == "mouse" else QEvent.UngrabKeyboard))
            if stack:
                type(self).sendEvent(self, stack[-1][0], QEvent(QEvent.GrabMouse if kind == "mouse" else QEvent.GrabKeyboard))

    def helpEvent(self, event):
        """Ask the topmost hit item for help at the current position."""
        viewport = event.widget()
        view = viewport.parentWidget() if viewport is not None else None
        if view is not None and getattr(view, "_graphics_scene", None) is self:
            hits = view.items(view.viewportTransform().map(event.scenePos()).toPoint())
        else:
            hits = type(self).items(self, event.scenePos())
        for item in hits:
            event.ignore()
            if type(self).sendEvent(self, item, event) and event.isAccepted():
                return
        event.ignore()

    def event(self, event):
        """Dispatch scene input and focus events to the corresponding virtual handler."""
        handler = _SCENE_HANDLERS.get(event.type())
        if event.type() == QEvent.InputMethodQuery:
            for query in Qt.InputMethodQuery:
                if query.value > 0 and query.value.bit_count() == 1 and event.queries() & query:
                    event.setValue(query, _virtual(self, "inputMethodQuery")(query))
            event.accept()
            return True
        if handler is None:
            return super().event(event)
        _virtual(self, handler)(event)
        return event.isAccepted()

    def _dispatch_view_pointer(self, event):
        dispatch = getattr(event, "_view_dispatch", None)
        if dispatch is None:
            event.ignore()
        else:
            dispatch()

    def mousePressEvent(self, event):
        """Dispatch the press to scene items using the originating view."""
        self._dispatch_view_pointer(event)

    def mouseMoveEvent(self, event):
        """Dispatch motion using the originating view."""
        self._dispatch_view_pointer(event)

    def mouseReleaseEvent(self, event):
        """End a pointer interaction using the originating view."""
        self._dispatch_view_pointer(event)

    def mouseDoubleClickEvent(self, event):
        """Dispatch a double click using the originating view."""
        self._dispatch_view_pointer(event)

    def sendEvent(self, item, event):
        """Run installed scene filters, then deliver the event to an item."""
        if item._scene is not self or (
                not type(item).isEnabled(item) and event.type() not in (
                    QEvent.FocusOut, QEvent.UngrabMouse, QEvent.UngrabKeyboard)):
            return False
        for receiver in _ancestors(item):
            if receiver._filter_child_events and receiver.sceneEventFilter(item, event):
                return True
        for receiver in tuple(item._filters):
            if receiver._scene is self and receiver.isEnabled() and receiver.sceneEventFilter(item, event):
                return True
        return _virtual(item, "sceneEvent")(event)

    def _begin_item_drag(self, item, event):
        control = bool(event.modifiers() & Qt.ControlModifier)
        self._drag_click = (item, control, type(item).isSelected(item))
        self._drag_moved = False
        with self._selection_batch():
            if item._flags & item.ItemIsSelectable and not type(item).isSelected(item):
                if not control:
                    type(self).clearSelection(self)
                type(item).setSelected(item, True)
        self._drag_origin = event.scenePos()
        if item._flags & item.ItemIsMovable:
            movable = {candidate for candidate in (*type(self).selectedItems(self), item)
                       if candidate._flags & candidate.ItemIsMovable}
            self._drag_items = {candidate: candidate.pos() for candidate in movable
                                if not any(ancestor in movable for ancestor in _ancestors(candidate))}

    def _move_items(self, point):
        self._drag_moved = self._drag_moved or point != self._drag_origin
        if not self._drag_moved:
            return
        for item, position in tuple(self._drag_items.items()):
            if item._scene is not self:
                continue
            parent = item._parent_item
            delta = point - self._drag_origin if parent is None else (
                parent.mapFromScene(point) - parent.mapFromScene(self._drag_origin))
            type(item).setPos(item, position + delta)

    def _end_item_drag(self, event):
        if self._drag_click is not None and not self._drag_moved:
            item, control, already = self._drag_click
            if item._scene is self and item._flags & item.ItemIsSelectable:
                with self._selection_batch():
                    if control and already:
                        type(item).setSelected(item, False)
                    elif not control:
                        for selected in type(self).selectedItems(self):
                            if selected is not item:
                                selected.setSelected(False)
        self._drag_click = None
        self._drag_items.clear()

    def backgroundBrush(self):
        """Return the scene background brush."""
        return QBrush(self._background)

    def setBackgroundBrush(self, brush):
        """Set a new scene background brush."""
        self._background = QBrush(brush)
        type(self).invalidate(self, layers=self.BackgroundLayer)

    def foregroundBrush(self):
        """Return the scene foreground brush."""
        return QBrush(self._foreground)

    def setForegroundBrush(self, brush):
        """Set a new scene foreground brush."""
        self._foreground = QBrush(brush)
        type(self).invalidate(self, layers=self.ForegroundLayer)

    def drawBackground(self, painter, rect):
        """Paint the scene background under the items."""
        if self._background.style() != Qt.NoBrush:
            painter.fillRect(rect, self._background)

    def drawForeground(self, painter, rect):
        """Paint the scene foreground over the items."""
        if self._foreground.style() != Qt.NoBrush:
            painter.fillRect(rect, self._foreground)

    def invalidate(self, *args, layers=SceneLayer.AllLayers):
        """Invalidate cached scene layers and request a repaint."""
        if args and isinstance(args[-1], self.SceneLayer):
            args, layers = args[:-1], args[-1]
        rect = QRectF(*args)
        for view in self._views:
            view._scene_invalidated(rect, layers)
        type(self).update(self, rect)

    def update(self, *args):
        """Queue changed notifications for a scene rectangle or the whole scene."""
        rect = QRectF(*args)
        if rect.isNull():
            rect = type(self).sceneRect(self)
            for view in self._views:
                _class_method(view.viewport(), "update")()
        self._queue_box(_box(rect))

    def render(self, painter, target=None, source=None, mode=Qt.KeepAspectRatio):
        """Render the scene to a painter or open printer using fitted source geometry."""
        if isinstance(painter, QPrinter):
            with QPainter(painter) as output:
                if output.isActive():
                    type(self).render(self, output, target, source, mode)
            return
        source = type(self).sceneRect(self) if source is None or source.isNull() else QRectF(source)
        target = _target_rect(painter) if target is None or target.isNull() else QRectF(target)
        if source.isEmpty() or target.isEmpty():
            return
        mapping = _fit_transform(source, target, mode)
        painter.save()
        try:
            painter.setClipRect(target.intersected(mapping.mapRect(source)), Qt.IntersectClip)
            self._draw(painter, mapping, source, None, _virtual(self, "drawBackground"), _virtual(self, "drawForeground"))
        finally:
            painter.restore()

    def _visible_items(self, mapping, exposed, device_exposed=None):
        self._sync_index()
        box = _box(exposed)
        # Selection outlines are device-sized and can extend beyond geometry.
        pad = mapping.inverted()[0].mapRect(QRectF(0, 0, 3, 3))
        extra_x, extra_y = pad.width(), pad.height()
        query = box[0] - extra_x, box[1] - extra_y, box[2] + extra_x, box[3] + extra_y
        output = _box(mapping.mapRect(exposed) if device_exposed is None else device_exposed)
        rotated = device_exposed is not None and mapping.type() > QTransform.TxScale
        hits = []
        for item in self._area_candidates(query):
            cache = item._bounds_cache
            if cache is None or not item._visible_item or not item._opacity:
                continue
            bounds = cache[1]
            if item in self._unscaled:
                bounds = _box(type(item).deviceTransform(item, mapping).mapRect(cache[2]))
                if not _overlaps(bounds, output):
                    continue
            elif not _overlaps(bounds, box) and not (item._selected and _overlaps(bounds, query)):
                continue
            elif rotated and not item._selected:
                projected = (mapping.mapRect(_rect(bounds)) if item._effect is not None
                             else type(item).deviceTransform(item, mapping).mapRect(cache[2]))
                if not _overlaps(_box(projected), output):
                    continue
            if item._parent_item is not None and not self._hit_enabled(item):
                continue
            if self._minimum_render_size > 0:
                projected = type(item).deviceTransform(item, mapping).mapRect(cache[2])
                if min(projected.width(), projected.height()) < self._minimum_render_size:
                    continue
            hits.append(item)
        return sorted(hits, key=QGraphicsItem._order_key)

    def _draw(self, painter, mapping, exposed, viewport, background, foreground, device_exposed=None,
              *, frame_style_widget=None):
        base = painter.worldTransform()
        initial_opacity = painter.opacity()
        painter.save()
        try:
            painter.setWorldTransform(mapping * base)
            background(painter, exposed)
        finally:
            painter.restore()
        option = QStyleOptionGraphicsItem()
        if frame_style_widget is not None:
            option._frame_style_widget = frame_style_widget
        app = QApplication.instance()
        if self._scene_palette is not None:
            option.palette = type(self).palette(self)
        elif viewport is not None:
            option.palette = type(viewport).palette(viewport)
        elif app is not None:
            option.palette = app.palette()
        items = self._visible_items(mapping, exposed, device_exposed)
        item_set = set(items)
        scene_world = mapping * base
        fast = _RectanglePainter(painter, scene_world, initial_opacity)
        effect_children = defaultdict(list)
        effect_parent = {}
        for item in items:
            for parent in _ancestors(item):
                if parent._effect is not None and parent._effect.isEnabled() and parent in item_set:
                    effect_parent[item] = parent
                    effect_children[parent].append(item)
                    break
        painter.save()
        try:
            painter.setWorldTransform(scene_world)
            for item in items:
                if item in effect_parent:
                    continue
                if fast.can_draw(item):
                    fast.draw(item)
                else:
                    self._paint_item(painter, item, option, viewport, exposed, mapping, base,
                                     initial_opacity, effect_children, scene_world=scene_world, rectangles=fast)
        finally:
            painter.restore()
        painter.save()
        try:
            painter.setWorldTransform(mapping * base)
            foreground(painter, exposed)
        finally:
            painter.restore()

    def _paint_item(self, painter, item, option, viewport, exposed, mapping, base, opacity, effect_children,
                    *, scene_world=None, rectangles=None):
        cache = item._bounds_cache
        if cache is None or item._scene is not self:
            return
        effect = item._effect
        use_effect = effect is not None and effect.isEnabled()
        if item._flags & item.ItemHasNoContents and not use_effect:
            return
        uses_scene_world = (scene_world is not None and item._scene_matrix().isIdentity()
                            and not item._ignores_transform())
        transform = mapping if uses_scene_world else type(item).deviceTransform(item, mapping)
        painter.save()
        try:
            for parent in _ancestors(item):
                if parent._flags & parent.ItemClipsChildrenToShape:
                    painter.setWorldTransform(parent.deviceTransform(mapping) * base)
                    painter.setClipPath(_virtual(parent, "shape")(), Qt.IntersectClip)
            if not uses_scene_world or item._parent_item is not None:
                painter.setWorldTransform(transform * base)
            alpha = opacity * type(item).effectiveOpacity(item)
            if alpha != painter.opacity():
                painter.setOpacity(alpha)
            if item._flags & item.ItemClipsToShape:
                painter.setClipPath(_virtual(item, "shape")(), Qt.IntersectClip)
            if use_effect:
                inverse = transform.inverted()[0]
                descendants = effect_children.get(item, ())
                bounds = cache[2].united(type(item).childrenBoundingRect(item)) if descendants else cache[2]

                def source(target):
                    for child in descendants:
                        if child._order_key() < item._order_key():
                            self._paint_item(target, child, option, viewport, exposed, mapping, inverse, opacity,
                                             effect_children)
                    if not item._flags & item.ItemHasNoContents:
                        target.setOpacity(opacity * type(item).effectiveOpacity(item))
                        self._paint_content(target, item, option, viewport, exposed, transform)
                    for child in descendants:
                        if child._order_key() >= item._order_key():
                            self._paint_item(target, child, option, viewport, exposed, mapping, inverse, opacity,
                                             effect_children)

                _layer(painter, effect, bounds, source)
            else:
                self._paint_content(painter, item, option, viewport, exposed, transform,
                                    rectangles if uses_scene_world else None)
        finally:
            painter.restore()

    def _paint_content(self, painter, item, option, viewport, exposed, transform, rectangles=None):
        # Copy special state for each callback so changes by a subclass stay local.
        option = copy(option)
        option.state = QStyle.State_Enabled if type(item).isEnabled(item) else QStyle.State_None
        if type(item).isSelected(item):
            option.state |= QStyle.State_Selected
        if self._focus_item is item:
            option.state |= QStyle.State_HasFocus
        if self._hover_item is item:
            option.state |= QStyle.State_MouseOver
        bounds = item._bounds_cache[2]
        if item._option_rect is None:
            item._option_rect = bounds.toAlignedRect()
        option.rect = QRect(item._option_rect)
        if rectangles is not None and isinstance(item, QGraphicsRectItem) and rectangles.supports(item):
            option._rectangle_painter = rectangles
        option.exposedRect = QRectF(bounds)
        if item._flags & item.ItemUsesExtendedStyleOption:
            option.exposedRect = bounds.intersected(type(item).mapRectFromScene(item, exposed))
        if type(item).isWidget(item):
            _virtual(item, "initStyleOption")(option)
            if type(item).isWindow(item):
                _virtual(item, "paintWindowFrame")(painter, option, viewport)
        if item._cache_mode == item.NoCache or type(item).isSelected(item):
            _virtual(item, "paint")(painter, option, viewport)
            return
        self._draw_cached(painter, item, option, viewport, transform, bounds)

    @staticmethod
    def _draw_cached(painter, item, option, viewport, transform, bounds):
        hints = painter.renderHints()
        device = item._cache_mode == item.DeviceCoordinateCache
        # A device cache follows integer translations without re-rasterizing.
        matrix = painter.deviceTransform() if device else QTransform()
        matrix = matrix * QTransform.fromTranslate(-floor(matrix.dx()), -floor(matrix.dy()))
        ratio = painter._dpr if not device else 1.
        if item._cache_size is not None and not device:
            size = item._cache_size
            if size.width() > 0 and size.height() > 0:
                matrix = QTransform.fromScale(size.width() / bounds.width(), size.height() / bounds.height())
        rect = matrix.mapRect(bounds).toAlignedRect()
        key = (matrix, ratio, hints, option.state, rect)
        cache = item._cache_image
        if cache is None or cache[0] != key:
            width, height = ceil(rect.width() * ratio), ceil(rect.height() * ratio)
            if width <= 0 or height <= 0 or width * height > 16_000_000:
                _virtual(item, "paint")(painter, option, viewport)
                return
            pixmap = QPixmap(width, height)
            pixmap.setDevicePixelRatio(ratio)
            pixmap.fill(Qt.transparent)
            with QPainter(pixmap) as cached:
                cached.setRenderHints(QPainter.TextAntialiasing, False)
                cached.setRenderHints(hints)
                cached.setWorldTransform(matrix * QTransform.fromTranslate(-rect.x(), -rect.y()))
                _virtual(item, "paint")(cached, option, None)
            item._cache_image = cache = key, pixmap
        inverse, ok = matrix.inverted()
        if not ok:
            return
        painter.setWorldTransform(inverse, combine=True)
        painter.drawPixmap(QPointF(rect.topLeft()), cache[1])


class _RectanglePainter:
    """Paint ordinary translated rectangles using the frame's shared Skia state."""

    def __init__(self, painter, world, opacity):
        self.painter = painter
        self.canvas = painter._canvas
        self.world = world
        self.opacity = opacity
        self.hints = painter.renderHints()
        self.composition = painter.compositionMode()
        self.paints = {}

    @staticmethod
    def can_draw(item):
        return (type(item) is QGraphicsRectItem and type(item).paint is _RECT_PAINT
                and not callable(item.__dict__.get("paint"))
                and _RectanglePainter.supports(item))

    @staticmethod
    def supports(item):
        if (item._parent_item is not None or item._flags or item._selected or item._effect is not None
                or item._opacity != 1 or item._cache_mode != item.NoCache or item._indexed_rect is None):
            return False
        pen, brush = item._pen, item._brush
        return (brush._style in (Qt.NoBrush, Qt.SolidPattern)
                and (pen._style == Qt.NoPen or pen._style == Qt.SolidLine
                     and pen._brush._style == Qt.SolidPattern and not pen.isCosmetic()))

    def draw_default(self, painter, item):
        # Subclasses still get their paint callback. Only reuse the shared
        # paints if the subclass has left the relevant painter state intact.
        state = painter._state
        if (painter is not self.painter or state.world != self.world or not state.world_enabled
                or state.opacity != self.opacity or state.hints != self.hints
                or state.blend != self.composition or state.view_enabled):
            return False
        state.pen, state.brush = item._pen, item._brush
        painter._stroke_cache = None
        self.draw(item)
        return True

    def draw(self, item):
        painter, canvas = self.painter, self.canvas
        pen, brush = item._pen, item._brush
        path = item._scene_rect_path
        if path is None:
            rect, dx, dy = item._indexed_rect
            x, y, w, h = rect.getRect()
            path = item._scene_rect_path = skia.Path.Rect(skia.Rect.MakeXYWH(x + dx, y + dy, w, h))
        if brush._style == Qt.SolidPattern:
            canvas.drawPath(path, painter._solid_fill_paint(brush._color._skia()))
        if pen._style == Qt.NoPen:
            return
        key = (pen._brush._color._skia(), pen._width, pen._cap, pen._join, pen._miter)
        stored = self.paints.get(key)
        if stored is None:
            paint = painter._pen_paint(pen=pen)
            offset = painter._stroke_offset(pen)
            adjusted = skia.Matrix.Concat(skia.Matrix.Translate(offset, offset), painter._matrix) if offset else None
            stored = self.paints[key] = paint, adjusted
        paint, adjusted = stored
        if adjusted is not None:
            canvas.setMatrix(adjusted)
        canvas.drawPath(path, paint)
        if adjusted is not None:
            canvas.setMatrix(painter._matrix)


def _ancestors(item):
    parent = item._parent_item
    while parent is not None:
        yield parent
        parent = parent._parent_item
