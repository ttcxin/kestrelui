"""Scene item geometry, hierarchy, state, and default interaction."""

from enum import IntEnum, IntFlag

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QEvent, QObject, QPointF, QRectF, Qt, Signal, pyqtProperty
from kestrelui.gui import QCursor, QPainterPath, QPolygonF, QRegion as _QRegion, QTransform


_ZERO_POINT = QPointF()
_IDENTITY_TRANSFORM = QTransform()


def _enums(cls):
    for enum in tuple(vars(cls).values()):
        if isinstance(enum, type) and issubclass(enum, (IntEnum, IntFlag)):
            for name, value in enum.__members__.items():
                setattr(cls, name, value)
    return cls


def _rect_path(rect):
    path = QPainterPath()
    if not rect.isEmpty():
        path.addRect(rect)
    return path


def _mapped(transform, value, args=()):
    if args:
        value = QRectF(value, *args) if len(args) == 3 else QPointF(value, *args)
    if isinstance(value, QRectF):
        return QPolygonF(transform.map(point) for point in (
            value.topLeft(), value.topRight(), value.bottomRight(), value.bottomLeft()))
    return transform.map(value)


@_enums
class QGraphicsItem:
    """Base item with a local coordinate system and optional scene membership."""

    Type = 1
    UserType = 65536


    class PanelModality(IntEnum):
        """Determine which other items are blocked by this panel."""

        NonModal, PanelModal, SceneModal = range(3)

    class CacheMode(IntEnum):
        """Choose whether to cache item or device coordinate painting."""

        NoCache, ItemCoordinateCache, DeviceCoordinateCache = range(3)

    class GraphicsItemFlag(IntFlag):
        """Opt in to item interaction, clipping and geometry notifications."""

        ItemIsMovable = 0x1
        ItemIsSelectable = 0x2
        ItemIsFocusable = 0x4
        ItemClipsToShape = 0x8
        ItemClipsChildrenToShape = 0x10
        ItemIgnoresTransformations = 0x20
        ItemIgnoresParentOpacity = 0x40
        ItemDoesntPropagateOpacityToChildren = 0x80
        ItemStacksBehindParent = 0x100
        ItemUsesExtendedStyleOption = 0x200
        ItemHasNoContents = 0x400
        ItemSendsGeometryChanges = 0x800
        ItemAcceptsInputMethod = 0x1000
        ItemNegativeZStacksBehindParent = 0x2000
        ItemIsPanel = 0x4000
        ItemSendsScenePositionChanges = 0x10000
        ItemContainsChildrenInShape = 0x80000

    GraphicsItemFlags = GraphicsItemFlag

    class GraphicsItemChange(IntEnum):
        """Identify notifications before and after an item mutation."""

        (ItemPositionChange, ItemMatrixChange, ItemVisibleChange, ItemEnabledChange,
         ItemSelectedChange, ItemParentChange, ItemChildAddedChange, ItemChildRemovedChange,
         ItemTransformChange, ItemPositionHasChanged, ItemTransformHasChanged, ItemSceneChange,
         ItemVisibleHasChanged, ItemEnabledHasChanged, ItemSelectedHasChanged, ItemParentHasChanged,
         ItemSceneHasChanged, ItemCursorChange, ItemCursorHasChanged, ItemToolTipChange,
         ItemToolTipHasChanged, ItemFlagsChange, ItemFlagsHaveChanged, ItemZValueChange,
         ItemZValueHasChanged, ItemOpacityChange, ItemOpacityHasChanged, ItemScenePositionHasChanged,
         ItemRotationChange, ItemRotationHasChanged, ItemScaleChange, ItemScaleHasChanged,
         ItemTransformOriginPointChange, ItemTransformOriginPointHasChanged) = range(34)

    def __init__(self, parent=None):
        self._scene = self._parent_item = None
        self._focus_proxy = None
        self._panel_modality = self.NonModal
        self._region_granularity = 0.
        self._input_hints = Qt.ImhNone
        self._requested_active = False
        self._child_items = []
        self._flags = self.GraphicsItemFlag(0)
        self._pos = self._origin = _ZERO_POINT
        self._transform = _IDENTITY_TRANSFORM
        self._transformations = []
        self._gesture_grabs = {}
        self._z = self._rotation = 0.
        self._scale = self._opacity = 1.
        self._local_cache = self._scene_transform = self._inverse = None
        self._stack_cache = None
        self._index_order = 0
        self._bounds_cache = None
        self._visible_item = self._enabled_item = True
        self._selected = self._hover_events = self._touch_events = self._drop_events = False
        self._buttons = Qt.AllButtons
        self._cursor_item = None
        self._tooltip_item = ""
        self._item_data = {}
        self._filters = []
        self._filter_child_events = False
        self._effect = None
        self._cache_mode = self.NoCache
        self._cache_size = None
        self._cache_image = None
        if parent is not None:
            type(self).setParentItem(self, parent)

    def type(self):
        """Return the numeric runtime item type."""
        return self.Type

    def scene(self):
        """Return the item's containing scene."""
        return self._scene

    def window(self):
        """Return the nearest ancestor graphics widget with the Window flag."""
        from .layouts import QGraphicsWidget

        if isinstance(self, QObject):
            self._check_alive()
        item = self
        while item is not None:
            if isinstance(item, QGraphicsWidget) and type(item).windowFlags(item) & Qt.Window:
                return item
            item = QGraphicsItem.parentItem(item)
        return None


    def isWidget(self):
        """Return whether this item implements the graphics widget interface."""
        from .layouts import QGraphicsWidget

        return isinstance(self, QGraphicsWidget)

    def isWindow(self):
        """Return whether this graphics widget has window flags."""
        return type(self).isWidget(self) and bool(type(self).windowFlags(self) & Qt.Window)

    def toGraphicsObject(self):
        """Return this item as a QObject-backed graphics object, if applicable."""
        return self if isinstance(self, QGraphicsObject) else None

    def parentObject(self):
        """Return the direct parent if it is a graphics object."""
        parent = self._parent_item
        return parent if isinstance(parent, QGraphicsObject) else None

    def parentWidget(self):
        """Return the nearest ancestor graphics widget."""
        item = self._parent_item
        while item is not None and not item.isWidget():
            item = item._parent_item
        return item

    def topLevelItem(self):
        """Return the root of this item's hierarchy."""
        item = self
        while item._parent_item is not None:
            item = item._parent_item
        return item

    def topLevelWidget(self):
        """Return the outermost graphics widget in this item's hierarchy."""
        item = self if type(self).isWidget(self) else type(self).parentWidget(self)
        root = item
        while item is not None:
            root = item
            item = item.parentWidget()
        return root

    def commonAncestorItem(self, other):
        """Return the closest shared ancestor, counting both input items."""
        item = self
        while item is not None and other is not None:
            if item is other or item.isAncestorOf(other):
                return item
            item = item._parent_item
        return None

    def isPanel(self):
        """Return whether the item creates a separate activation scope."""
        return bool(self._flags & self.ItemIsPanel)

    def panel(self):
        """Return the closest containing panel, including this item."""
        item = self
        while item is not None and not item.isPanel():
            item = item._parent_item
        return item

    def panelModality(self):
        """Return this panel's interaction blocking policy."""
        return self._panel_modality

    def setPanelModality(self, modality):
        """Change the interaction blocking policy for this panel."""
        self._panel_modality = self.PanelModality(modality)
        if self._scene is not None:
            if self._panel_modality:
                self._scene._modal_panels.add(self)
            else:
                self._scene._modal_panels.discard(self)
            self._scene._enforce_modal_panel()

    def isBlockedByModalPanel(self):
        """Return whether a visible modal panel blocks this item and which one."""
        panel = self._scene._blocking_panel(self) if self._scene is not None else None
        return panel is not None, panel

    def isActive(self):
        """Return whether the scene and this item's panel are active."""
        return (self._scene is not None and self._scene.isActive()
                and type(self).panel(self) is self._scene.activePanel())

    def setActive(self, active):
        """Request activation or deactivation of the item's panel."""
        self._requested_active = bool(active)
        if self._scene is not None:
            panel = type(self).panel(self)
            if active:
                self._scene.setActivePanel(panel)
            elif self._scene._active_panel is panel:
                self._scene.setActivePanel(None)

    def focusItem(self):
        """Return the focused item in this subtree, when one exists."""
        item = self._scene.focusItem() if self._scene is not None else None
        return item if item is self or item is not None and type(self).isAncestorOf(self, item) else None

    def focusProxy(self):
        """Return the item that receives this item's focus requests."""
        return self._focus_proxy

    def setFocusProxy(self, item):
        """Redirect keyboard focus to another item without permitting cycles."""
        if item is not None and item._scene is not self._scene:
            return
        target = item
        while target is not None:
            if target is self:
                return
            target = target._focus_proxy
        focused = type(self).hasFocus(self)
        self._focus_proxy = item
        if focused and item is not None:
            type(self).setFocus(self)

    def inputMethodHints(self):
        """Return this item's input-method hints."""
        return self._input_hints

    def setInputMethodHints(self, hints):
        """Set input hints and refresh the active input method if focused."""
        self._input_hints = Qt.InputMethodHints(hints)
        if type(self).hasFocus(self):
            type(self).updateMicroFocus(self, Qt.ImHints)

    def inputMethodQuery(self, query):
        """Answer input method queries understood by the base item."""
        if query == Qt.ImHints:
            return type(self).inputMethodHints(self)
        if query == Qt.ImEnabled and self._flags & self.ItemAcceptsInputMethod:
            return True
        return None

    def updateMicroFocus(self, query=Qt.ImQueryAll):
        """Refresh input-method state for views showing this focused item."""
        if type(self).hasFocus(self):
            for view in self._scene.views():
                if view.hasFocus():
                    view._kestrel_app.inputMethod().update(query)

    def advance(self, phase):
        """Receive a scene animation phase and refresh painted state on phase one."""
        if phase == 1 and self._cache_image is not None:
            type(self).update(self)

    def ensureVisible(self, *args, **kwargs):
        """Scroll each observing view to the requested local rectangle."""
        if self._scene is None:
            return
        rect, margins = self._rect_and_margins(args, kwargs)
        for view in self._scene.views():
            view.ensureVisible(type(self).mapRectToScene(self, rect), *margins)

    def _rect_and_margins(self, args, kwargs):
        if len(args) >= 4 and not isinstance(args[0], QRectF):
            rect, margins = QRectF(*args[:4]), args[4:]
        else:
            rect, margins = (QRectF(args[0]), args[1:]) if args else (QRectF(kwargs.get("rect", QRectF())), ())
        if rect.isNull():
            rect = _virtual(self, "boundingRect")()
        return rect, tuple(margins) + tuple(kwargs.get(key, 50) for key in ("xmargin", "ymargin")[len(margins):])

    def boundingRegionGranularity(self):
        """Return the configured device-region detail between zero and one."""
        return self._region_granularity

    def setBoundingRegionGranularity(self, granularity):
        """Choose how closely boundingRegion follows the item's painted pixels."""
        if 0 <= granularity <= 1:
            self._region_granularity = float(granularity)

    def boundingRegion(self, itemToDeviceTransform):
        """Return device coverage, optionally using painted alpha at reduced scale."""
        from math import ceil
        from kestrelui.gui import QPainter, QPixmap
        from ..style import QStyleOptionGraphicsItem

        bounds = itemToDeviceTransform.mapRect(_virtual(self, "boundingRect")()).toAlignedRect()
        scale = self._region_granularity
        if not scale or bounds.isEmpty():
            return _QRegion(bounds)
        width, height = ceil(bounds.width() * scale), ceil(bounds.height() * scale)
        if width * height > 4_000_000:
            return _QRegion(bounds)
        image = QPixmap(width, height)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            painter.setWorldTransform(itemToDeviceTransform * QTransform.fromTranslate(-bounds.x(), -bounds.y())
                                      * QTransform.fromScale(scale, scale))
            _virtual(self, "paint")(painter, QStyleOptionGraphicsItem())
        raster = image.toImage()
        rects = []
        from kestrelui.core import QRect

        for y in range(height):
            start = None
            for x in range(width + 1):
                opaque = x < width and raster.pixelColor(x, y).alpha() > 0
                if opaque and start is None:
                    start = x
                elif not opaque and start is not None:
                    rects.append(QRect(start, y, x - start, 1))
                    start = None
        region = _QRegion()
        region.setRects(rects)
        if scale != 1:
            region = QTransform.fromScale(1 / scale, 1 / scale).map(region)
        region.translate(bounds.topLeft())
        return region

    def isClipped(self):
        """Return whether this item or an enclosing clipping item limits painting."""
        if self._flags & self.ItemClipsToShape:
            return True
        parent = self._parent_item
        while parent is not None:
            if parent._flags & parent.ItemClipsChildrenToShape:
                return True
            parent = parent._parent_item
        return False

    def clipPath(self):
        """Return the intersection of local and inherited item clipping paths."""
        if not type(self).isClipped(self):
            return QPainterPath()
        path = _virtual(self, "shape")() if self._flags & self.ItemClipsToShape else _rect_path(_virtual(self, "boundingRect")())
        parent = self._parent_item
        while parent is not None:
            if parent._flags & parent.ItemClipsChildrenToShape:
                path = path.intersected(type(parent).mapToItem(parent, self, _virtual(parent, "shape")()))
            parent = parent._parent_item
        return path

    def isObscured(self, *args):
        """Return whether opaque geometry above this item covers the specified area."""
        if self._scene is None:
            return False
        rect = QRectF(*args)
        path = type(self).mapToScene(self, _rect_path(_virtual(self, "boundingRect")() if rect.isNull() else rect))
        if path.isEmpty():
            return False
        for other in self._scene.items(path):
            if other is self:
                break
            if other.effectiveOpacity() == 1:
                opaque = other.opaqueArea()
                if other.isClipped():
                    opaque = opaque.intersected(other.clipPath())
                path = path.subtracted(other.mapToScene(opaque))
                if path.isEmpty():
                    return True
        return False

    def isUnderMouse(self):
        """Return whether the latest view pointer position intersects this item."""
        if self._scene is None:
            return False
        return any(view._last_pointer is not None and self in view.items(view._last_pointer)
                   for view in self._scene.views())

    def scroll(self, dx, dy, rect=QRectF()):
        """Invalidate the affected portion after the caller scrolls its content."""
        if dx or dy:
            type(self).update(self, rect)

    def parentItem(self):
        """Return the item that supplies the parent coordinate system."""
        return self._parent_item

    def childItems(self):
        """Return immediate children in insertion order."""
        return list(self._child_items)

    def _subtree(self):
        yield self
        for child in tuple(self._child_items):
            yield from child._subtree()

    def isAncestorOf(self, item):
        """Return whether this item is an ancestor of the given item."""
        while item._parent_item is not None:
            item = item._parent_item
            if item is self:
                return True
        return False

    def setParentItem(self, parent):
        """Reparent this item while keeping its local geometry."""
        if parent is self._parent_item:
            return
        parent = _virtual(self, "itemChange")(self.ItemParentChange, parent)
        old = self._parent_item
        if parent is old or parent is self or (parent is not None and type(self).isAncestorOf(self, parent)):
            return
        scene = self._scene
        destination = scene if parent is None else parent._scene
        if scene is not None and scene is not destination:
            scene._detach(self)
        if old is not None:
            old.itemChange(self.ItemChildRemovedChange, self)
            old._child_items.remove(self)
            if scene is not None and old._scene is scene:
                if isinstance(old, QGraphicsItemGroup) or old._effect is not None:
                    scene._geometry_dirty(old)
                else:
                    parent = old._parent_item
                    while parent is not None:
                        if isinstance(parent, QGraphicsItemGroup) or parent._effect is not None:
                            scene._geometry_dirty(parent)
                            break
                        parent = parent._parent_item
        self._parent_item = parent
        if parent is not None:
            parent._child_items.append(self)
            parent.itemChange(self.ItemChildAddedChange, self)
        self._invalidate_transform()
        self._invalidate_stacking()
        if destination is not None and destination is not scene:
            destination._attach(self, deferred=True)
        _virtual(self, "itemChange")(self.ItemParentHasChanged, parent)
        self._signal("parent")

    def _invalidate_stacking(self):
        for item in self._subtree():
            item._stack_cache = None

    def _stack_key(self):
        if self._stack_cache is None:
            parent = self._parent_item
            own = self._z, self._index_order
            if parent is None:
                self._stack_cache = (own,)
            else:
                tier = -1 if self._flags & self.ItemStacksBehindParent else 1
                self._stack_cache = (*parent._stack_key(), (tier, 0), own)
        return self._stack_cache

    def _order_key(self):
        return (*self._stack_key(), (0, 0))

    def stackBefore(self, sibling):
        """Move this item just before an equal-z sibling."""
        if (sibling is self or sibling._parent_item is not self._parent_item
                or sibling._scene is not self._scene or self._z != sibling._z):
            return
        parent = self._parent_item
        if parent is not None:
            siblings = parent._child_items
        elif self._scene is not None:
            siblings = [item for item in self._scene._members if item._parent_item is None]
        else:
            return
        ordered = sorted(siblings, key=lambda item: item._index_order)
        ordered.remove(self)
        ordered.insert(ordered.index(sibling), self)
        orders = sorted(item._index_order for item in ordered)
        for item, index in zip(ordered, orders):
            item._index_order = index
            item._invalidate_stacking()
        self._repaint_subtree()

    def _signal(self, name):
        signal = getattr(type(self), name + "Changed", None)
        if isinstance(signal, Signal):
            signal.__get__(self).emit()

    def itemChange(self, change, value):
        """Return the proposed value, or override to adjust it before assignment."""
        return value

    def _change(self, field, value, before, after, *, geometry=False):
        old = getattr(self, field)
        if value == old:
            return False
        notify = not geometry or bool(self._flags & self.ItemSendsGeometryChanges)
        if notify:
            value = _virtual(self, "itemChange")(before, value)
        if value == old:
            return False
        setattr(self, field, value)
        if geometry:
            self._invalidate_transform()
        if notify:
            _virtual(self, "itemChange")(after, value)
        return True

    def pos(self):
        """Return the position in parent coordinates."""
        return QPointF(self._pos)

    def x(self):
        """Return the horizontal parent-coordinate position."""
        return self._pos.x()

    def y(self):
        """Return the vertical parent-coordinate position."""
        return self._pos.y()

    def setX(self, x):
        """Move horizontally without changing the vertical position."""
        type(self).setPos(self, x, type(self).y(self))

    def setY(self, y):
        """Move vertically without changing the horizontal position."""
        type(self).setPos(self, type(self).x(self), y)

    def setPos(self, *args):
        """Move to a point in parent coordinates."""
        old = self._pos
        if self._change("_pos", QPointF(*args), self.ItemPositionChange,
                        self.ItemPositionHasChanged, geometry=True):
            if old.x() != type(self).x(self):
                self._signal("x")
            if old.y() != type(self).y(self):
                self._signal("y")

    def moveBy(self, dx, dy):
        """Move relative to the current position in parent coordinates."""
        type(self).setPos(self, self._pos + QPointF(dx, dy))

    def scenePos(self):
        """Return the position of the local origin in scene coordinates."""
        return self._scene_matrix().map(QPointF())

    def zValue(self):
        """Return this item's stacking priority among its siblings."""
        return self._z

    def setZValue(self, z):
        """Change this item's sibling stacking priority."""
        if self._change("_z", float(z), self.ItemZValueChange, self.ItemZValueHasChanged):
            if self._flags & self.ItemNegativeZStacksBehindParent:
                type(self).setFlag(self, self.ItemStacksBehindParent, self._z < 0)
            self._invalidate_stacking()
            self._repaint_subtree()
            self._signal("z")

    def rotation(self):
        """Return the clockwise rotation in degrees."""
        return self._rotation

    def setRotation(self, angle):
        """Rotate about the local transform origin."""
        if self._change("_rotation", float(angle), self.ItemRotationChange,
                        self.ItemRotationHasChanged, geometry=True):
            self._signal("rotation")

    def scale(self):
        """Return the uniform scale about the transform origin."""
        return self._scale

    def setScale(self, factor):
        """Set a uniform scale about the transform origin."""
        if self._change("_scale", float(factor), self.ItemScaleChange,
                        self.ItemScaleHasChanged, geometry=True):
            self._signal("scale")

    def transformOriginPoint(self):
        """Return the point around which rotation and scaling occur."""
        return QPointF(self._origin)

    def setTransformOriginPoint(self, *args):
        """Choose the local center for rotation and scaling."""
        self._change("_origin", QPointF(*args), self.ItemTransformOriginPointChange,
                     self.ItemTransformOriginPointHasChanged, geometry=True)

    def transform(self):
        """Return the explicit local base transform."""
        return QTransform(self._transform)

    def setTransform(self, transform, combine=False):
        """Replace the base transform or combine it with the existing one."""
        value = QTransform(transform) * self._transform if combine else QTransform(transform)
        self._change("_transform", value, self.ItemTransformChange,
                     self.ItemTransformHasChanged, geometry=True)

    def resetTransform(self):
        """Reset the explicit local base transform."""
        type(self).setTransform(self, QTransform())

    def transformations(self):
        """Return the list of transformations applied to the item."""
        return self._transformations.copy()

    def setTransformations(self, transformations):
        """Install a sequence of QGraphicsTransform operations."""
        from .transforms import QGraphicsTransform

        transforms = list(transformations)
        if any(not isinstance(transform, QGraphicsTransform) for transform in transforms):
            raise TypeError("expected QGraphicsTransform objects")
        if transforms == self._transformations:
            return
        for transform in self._transformations:
            transform._items.discard(self)
        self._transformations = transforms
        for transform in transforms:
            transform._items.add(self)
        self._invalidate_transform()
        type(self).update(self)

    def _invalidate_transform(self):
        self._local_cache = None
        subtree = tuple(self._subtree()) if self._child_items else (self,)
        for item in subtree:
            item._scene_transform = item._inverse = item._cache_image = None
            if item._scene is not None:
                item._scene._geometry_dirty(item)
        for item in subtree:
            if item._flags & self.ItemSendsScenePositionChanges:
                item.itemChange(self.ItemScenePositionHasChanged, item.scenePos())

    def _item_matrix(self):
        if self._local_cache is None:
            matrix = self._transform
            if self._transformations:
                from kestrelui.gui import QMatrix4x4

                combined = QMatrix4x4()
                for transform in self._transformations:
                    transform.applyTo(combined)
                matrix = matrix * combined.toTransform()
            if self._rotation or self._scale != 1:
                x, y = self._origin.x(), self._origin.y()
                matrix = (QTransform().translate(x, y).rotate(self._rotation)
                          .scale(self._scale, self._scale).translate(-x, -y) * matrix)
            self._local_cache = matrix
        return self._local_cache

    def _parent_matrix(self):
        matrix = self._item_matrix()
        if not self._pos.isNull():
            if matrix.isIdentity():
                return QTransform.fromTranslate(type(self).x(self), type(self).y(self))
            return matrix * QTransform.fromTranslate(type(self).x(self), type(self).y(self))
        return matrix

    def _scene_matrix(self):
        if self._scene_transform is None:
            matrix = self._parent_matrix()
            if self._parent_item is not None:
                matrix = matrix * self._parent_item._scene_matrix()
            self._scene_transform = matrix
        return self._scene_transform

    def _scene_inverse(self):
        if self._inverse is None:
            self._inverse = self._scene_matrix().inverted()
        return self._inverse

    def sceneTransform(self):
        """Return the full transform from this item's coordinates to the scene."""
        return QTransform(self._scene_matrix())

    def _ignores_transform(self):
        return bool(int(self._flags) & int(self.ItemIgnoresTransformations) or
                    self._parent_item is not None and self._parent_item._ignores_transform())

    def deviceTransform(self, viewportTransform):
        """Map local coordinates to the device, respecting fixed-size items."""
        parent = self._parent_item
        if self._flags & self.ItemIgnoresTransformations:
            anchor = (viewportTransform if parent is None else
                      parent.deviceTransform(viewportTransform)).map(self._pos)
            return self._item_matrix() * QTransform.fromTranslate(anchor.x(), anchor.y())
        if parent is not None and parent._ignores_transform():
            return self._parent_matrix() * parent.deviceTransform(viewportTransform)
        return self._scene_matrix() * viewportTransform

    def mapToParent(self, value, *args):
        """Map a point, rectangle, polygon or path to parent coordinates."""
        return _mapped(self._parent_matrix(), value, args)

    def mapFromParent(self, value, *args):
        """Map parent geometry into this item's coordinates."""
        return _mapped(self._parent_matrix().inverted()[0], value, args)

    def mapToScene(self, value, *args):
        """Map local geometry to scene coordinates."""
        return _mapped(self._scene_matrix(), value, args)

    def mapFromScene(self, value, *args):
        """Map scene geometry to local coordinates."""
        return _mapped(self._scene_inverse()[0], value, args)

    def _transform_to_item(self, other):
        # Work from the common ancestor when available. A temporary zero scale
        # there (for example during a layout resize) can be canceled without
        # trying to invert the singular scene scale.
        scene_inverse, invertible = other._scene_inverse()
        if invertible:
            return self._scene_matrix() * scene_inverse, True
        transforms = {}
        matrix = QTransform()
        current = self
        while current is not None:
            transforms[current] = matrix
            matrix = matrix * current._parent_matrix()
            current = current._parent_item
        scene_matrix = matrix
        matrix = QTransform()
        current = other
        while current is not None and current not in transforms:
            matrix = matrix * current._parent_matrix()
            current = current._parent_item
        inverse, ok = matrix.inverted()
        if not ok:
            return QTransform(), False
        return (scene_matrix if current is None else transforms[current]) * inverse, True

    def itemTransform(self, other):
        """Return the transform to another item and whether it is available."""
        if other is None:
            return QTransform(), False
        return self._transform_to_item(other)

    def mapToItem(self, item, value, *args):
        """Map local geometry to another item, or to the scene for None."""
        if item is None:
            return type(self).mapToScene(self, value, *args)
        matrix, ok = self._transform_to_item(item)
        if not ok:
            matrix = self._scene_matrix() * item._scene_inverse()[0]
        return _mapped(matrix, value, args)

    def mapFromItem(self, item, value, *args):
        """Map geometry from another item's coordinates into this item."""
        return type(self).mapFromScene(self, value, *args) if item is None else item.mapToItem(self, value, *args)

    def mapRectToParent(self, *args):
        """Return the bounding rectangle of local geometry in parent coordinates."""
        return self._parent_matrix().mapRect(QRectF(*args))

    def mapRectFromParent(self, *args):
        """Return local bounds of the given parent rectangle."""
        return self._parent_matrix().inverted()[0].mapRect(QRectF(*args))

    def mapRectToScene(self, *args):
        """Return scene bounds of the given local rectangle."""
        return self._scene_matrix().mapRect(QRectF(*args))

    def mapRectFromScene(self, *args):
        """Return local bounds of the given scene rectangle."""
        return self._scene_inverse()[0].mapRect(QRectF(*args))

    def mapRectToItem(self, item, *args):
        """Return bounds of the given rectangle in another item's coordinates."""
        return type(self).mapToItem(self, item, QRectF(*args)).boundingRect()

    def mapRectFromItem(self, item, *args):
        """Return local bounds of the rectangle in another item's coordinates."""
        return type(self).mapFromItem(self, item, QRectF(*args)).boundingRect()

    def sceneBoundingRect(self):
        """Return the bounding rectangle in scene coordinates."""
        return type(self).mapRectToScene(self, _virtual(self, "boundingRect")())

    def childrenBoundingRect(self):
        """Return the union of all descendants' bounds in local coordinates."""
        result = QRectF()
        for child in self._subtree():
            if child is not self:
                result = result.united(type(child).mapRectToItem(child, self, _virtual(child, "boundingRect")()))
        return result

    def boundingRect(self):
        """Return local paint bounds. Subclasses should override this method."""
        return QRectF()

    def shape(self):
        """Return the local hit shape, defaulting to the bounding rectangle."""
        return _rect_path(_virtual(self, "boundingRect")())

    def contains(self, point):
        """Test whether a point in item coordinates hits the item."""
        return _virtual(self, "shape")().contains(point)

    def collidesWithPath(self, path, mode=Qt.IntersectsItemShape):
        """Test whether the supplied local path meets this item under the mode."""
        shape = _rect_path(_virtual(self, "boundingRect")()) if mode & 2 else _virtual(self, "shape")()
        return path.intersects(shape) if mode & 1 else (
            not shape.isEmpty() and shape.subtracted(path).isEmpty())

    def collidesWithItem(self, other, mode=Qt.IntersectsItemShape):
        """Test this item against another item's locally transformed shape."""
        return _virtual(self, "collidesWithPath")(type(other).mapToItem(other, self, _virtual(other, "shape")()), mode)

    def collidingItems(self, mode=Qt.IntersectsItemShape):
        """Return other scene items intersecting or containing this item."""
        return [] if self._scene is None else self._scene.collidingItems(self, mode)

    def opaqueArea(self):
        """Return the known opaque portion of the item in local coordinates."""
        return QPainterPath()

    def isObscuredBy(self, item):
        """Test whether another item's opaque area covers this item."""
        return _virtual(self, "boundingRect")().isEmpty() or (
            item.effectiveOpacity() >= 1 and
            _virtual(self, "shape")().subtracted(item.mapToItem(self, item.opaqueArea())).isEmpty())

    def paint(self, painter, option, widget=None):
        """Draw this item in its local coordinate system."""

    def prepareGeometryChange(self):
        """Invalidate the previous bounds before changing boundingRect()."""
        self._cache_image = None
        if self._scene is not None:
            self._scene._geometry_dirty(self)

    def update(self, *args):
        """Request repaint of this item or a supplied local rectangle."""
        self._cache_image = None
        if self._effect is not None:
            self._effect.sourceChanged(self._effect.SourceInvalidated)
        if self._scene is not None:
            self._scene._item_update(self, QRectF(*args) if args else None)

    def flags(self):
        """Return the item's behavior flags."""
        return self._flags

    def setFlags(self, flags):
        """Replace the item's behavior flags."""
        old = self._flags
        if self._change("_flags", self.GraphicsItemFlag(flags), self.ItemFlagsChange, self.ItemFlagsHaveChanged):
            if self._flags & self.ItemNegativeZStacksBehindParent:
                if self._z < 0:
                    self._flags |= self.ItemStacksBehindParent
                else:
                    self._flags &= ~self.ItemStacksBehindParent
            if (old ^ self._flags) & self.ItemStacksBehindParent:
                self._invalidate_stacking()
            if (old ^ self._flags) & self.ItemIgnoresTransformations:
                self._invalidate_transform()
            if old & ~self._flags & self.ItemIsSelectable:
                type(self).setSelected(self, False)
            if old & ~self._flags & self.ItemIsFocusable:
                type(self).clearFocus(self)
            self._repaint_subtree()

    def setFlag(self, flag, enabled=True):
        """Enable or disable one item flag."""
        type(self).setFlags(self, self._flags | flag if enabled else self._flags & ~flag)

    def isVisible(self):
        """Return effective visibility through the item hierarchy."""
        return self._visible_item and (self._parent_item is None or self._parent_item.isVisible())

    def isVisibleTo(self, parent):
        """Return whether this item is visible up to the given ancestor."""
        item = self
        while item is not parent and item is not None:
            if not item._visible_item:
                return False
            item = item._parent_item
        return item is parent

    def _repaint_subtree(self):
        for item in self._subtree():
            type(item).update(item)

    def _lost_interaction(self, *, selection):
        for item in self._subtree():
            if selection:
                item.setSelected(False)
            item.clearFocus()
            item.ungrabMouse()
            item.ungrabKeyboard()

    def setVisible(self, visible):
        """Show or hide this item and its descendants."""
        if self._change("_visible_item", bool(visible), self.ItemVisibleChange, self.ItemVisibleHasChanged):
            if not type(self).isVisible(self):
                self._lost_interaction(selection=True)
            self._repaint_subtree()
            self._signal("visible")

    def show(self):
        """Make this item visible if its ancestors are visible."""
        type(self).setVisible(self, True)

    def hide(self):
        """Hide the item and its subtree."""
        type(self).setVisible(self, False)

    def isEnabled(self):
        """Return whether this item and its ancestors accept interaction."""
        return self._enabled_item and (self._parent_item is None or self._parent_item.isEnabled())

    def setEnabled(self, enabled):
        """Enable or disable user interaction."""
        if self._change("_enabled_item", bool(enabled), self.ItemEnabledChange, self.ItemEnabledHasChanged):
            if not type(self).isEnabled(self):
                self._lost_interaction(selection=True)
            self._repaint_subtree()
            self._signal("enabled")

    def isSelected(self):
        """Return whether this item or its enclosing group is selected."""
        group = type(self).group(self)
        return self._selected if group is None else group.isSelected()

    def setSelected(self, selected):
        """Select this item when it is selectable, enabled and visible."""
        group = type(self).group(self)
        if group is not None:
            group.setSelected(selected)
            return
        selected = bool(selected and self._flags & self.ItemIsSelectable
                        and type(self).isVisible(self) and type(self).isEnabled(self))
        if self._change("_selected", selected, self.ItemSelectedChange, self.ItemSelectedHasChanged):
            self._repaint_subtree()
            if self._scene is not None:
                self._scene._selection_changed(self)

    def opacity(self):
        """Return the item's own opacity."""
        return self._opacity

    def setOpacity(self, opacity):
        """Set opacity clamped to zero through one."""
        if self._change("_opacity", max(0., min(1., float(opacity))),
                        self.ItemOpacityChange, self.ItemOpacityHasChanged):
            self._repaint_subtree()
            self._signal("opacity")

    def effectiveOpacity(self):
        """Return the product of applicable item and ancestor opacities."""
        parent = self._parent_item
        if (parent is None or self._flags & self.ItemIgnoresParentOpacity
                or parent._flags & self.ItemDoesntPropagateOpacityToChildren):
            return self._opacity
        return self._opacity * parent.effectiveOpacity()

    def acceptsHoverEvents(self):
        """Return whether this item receives hover events."""
        return self._hover_events

    def acceptHoverEvents(self):
        """Return whether hover delivery is enabled."""
        return self._hover_events

    def setAcceptHoverEvents(self, enabled):
        """Enable hover delivery from attached views."""
        self._hover_events = bool(enabled)

    def acceptedMouseButtons(self):
        """Return the buttons that can initiate a press on this item."""
        return self._buttons

    def setAcceptedMouseButtons(self, buttons):
        """Choose the buttons that can start mouse interaction."""
        self._buttons = Qt.MouseButtons(buttons)
        if not self._buttons:
            type(self).ungrabMouse(self)

    def acceptTouchEvents(self):
        """Return the stored touch-event preference."""
        return self._touch_events

    def setAcceptTouchEvents(self, enabled):
        """Store whether touch events are requested."""
        self._touch_events = bool(enabled)

    def acceptDrops(self):
        """Return the stored drop preference."""
        return self._drop_events

    def setAcceptDrops(self, enabled):
        """Store whether this item requests drop events."""
        self._drop_events = bool(enabled)

    def cursor(self):
        """Return the item's cursor, defaulting to the arrow."""
        return QCursor() if self._cursor_item is None else QCursor(self._cursor_item)

    def hasCursor(self):
        """Return whether this item provides its own cursor."""
        return self._cursor_item is not None

    def setCursor(self, cursor):
        """Use the given cursor while the pointer is over this item."""
        self._change("_cursor_item", QCursor(cursor), self.ItemCursorChange, self.ItemCursorHasChanged)

    def unsetCursor(self):
        """Restore inherited cursor behavior."""
        self._change("_cursor_item", None, self.ItemCursorChange, self.ItemCursorHasChanged)

    def toolTip(self):
        """Return the item's tooltip."""
        return self._tooltip_item

    def setToolTip(self, text):
        """Set the tooltip displayed by the view."""
        self._change("_tooltip_item", str(text), self.ItemToolTipChange, self.ItemToolTipHasChanged)

    def data(self, key):
        """Return the user data associated with an integer key."""
        return self._item_data.get(int(key))

    def setData(self, key, value):
        """Associate a Python value with an integer key."""
        self._item_data[int(key)] = value

    def cacheMode(self):
        """Return the item raster cache mode."""
        return self._cache_mode

    def setCacheMode(self, mode, logicalCacheSize=None):
        """Enable or disable a raster cache for this item."""
        self._cache_mode = self.CacheMode(mode)
        self._cache_size = logicalCacheSize
        type(self).update(self)

    def graphicsEffect(self):
        """Return the attached graphics effect."""
        return self._effect

    def setGraphicsEffect(self, effect):
        """Install an effect and transfer it from any previous owner."""
        from .effects import _set_effect

        _set_effect(self, effect)

    def _effect_changed(self):
        type(self).prepareGeometryChange(self)

    def group(self):
        """Return the enclosing graphics group, if present."""
        parent = self._parent_item
        while parent is not None:
            if isinstance(parent, QGraphicsItemGroup):
                return parent
            parent = parent._parent_item
        return None

    def setGroup(self, group):
        """Add this item to a group or detach it from its current group."""
        current = type(self).group(self)
        if current is group:
            return
        if group is not None:
            group.addToGroup(self)
        elif current is not None:
            current.removeFromGroup(self)

    def hasFocus(self):
        """Return whether this is the scene's focus item."""
        return self._scene is not None and type(self._scene).focusItem(self._scene) in (self, self._resolved_focus_proxy())


    def _resolved_focus_proxy(self):
        item = self
        while item._focus_proxy is not None and item._focus_proxy._scene is item._scene:
            item = item._focus_proxy
        return item

    def setFocus(self, reason=Qt.OtherFocusReason):
        """Give this item keyboard focus in its scene."""
        if self._scene is not None:
            self._scene.setFocusItem(self._resolved_focus_proxy(), reason)

    def clearFocus(self):
        """Give up focus if this item currently has it."""
        if type(self).hasFocus(self):
            self._scene.setFocusItem(None)

    def grabMouse(self):
        """Take mouse delivery until ungrabbed or hidden."""
        if self._scene is not None and type(self).isVisible(self):
            self._scene._set_grabber("mouse", self, explicit=True)

    def ungrabMouse(self):
        """Release an explicit or implicit mouse grab held by this item."""
        if self._scene is not None:
            self._scene._remove_grabber("mouse", self)

    def grabKeyboard(self):
        """Take keyboard delivery until ungrabbed or hidden."""
        if self._scene is not None and type(self).isVisible(self):
            self._scene._set_grabber("keyboard", self)

    def ungrabKeyboard(self):
        """Release this item's keyboard grab."""
        if self._scene is not None:
            self._scene._remove_grabber("keyboard", self)

    def setFiltersChildEvents(self, enabled):
        """Set whether this item filters scene events sent to its descendants."""
        self._filter_child_events = bool(enabled)

    def filtersChildEvents(self):
        """Return whether this item filters its descendants' scene events."""
        return self._filter_child_events

    def installSceneEventFilter(self, item):
        """Ask another item in this scene to filter incoming events."""
        if self._scene is not None and item is not self and item._scene is self._scene:
            type(self).removeSceneEventFilter(self, item)
            self._filters.insert(0, item)

    def removeSceneEventFilter(self, item):
        """Remove a previously installed item event filter."""
        if item in self._filters:
            self._filters.remove(item)

    def sceneEventFilter(self, watched, event):
        """Return true to stop a watched item's event from reaching it."""
        return False

    def sceneEvent(self, event):
        """Route scene events to the corresponding virtual handler."""
        handler = _HANDLERS.get(event.type())
        if handler is None:
            return False
        _virtual(self, handler)(event)
        return True

    def dragEnterEvent(self, event):
        """Accept the drag on an item that has enabled drops."""
        event.accept()

    def dragMoveEvent(self, event):
        """Accept movement of a drag previously accepted on entry."""
        event.accept()

    def dragLeaveEvent(self, event):
        """Handle a drag leaving the item."""

    def dropEvent(self, event):
        """Handle a drop that was accepted while moving over the item."""

    def grabGesture(self, type, flags=Qt.GestureFlags(0)):
        """Subscribe to gestures starting over this graphics item."""
        self._gesture_grabs[Qt.GestureType(type)] = Qt.GestureFlags(flags)

    def ungrabGesture(self, type):
        """Remove a gesture subscription from this graphics item."""
        self._gesture_grabs.pop(type, None)

    def gestureEvent(self, event):
        """Handle a subscribed gesture. The default allows it to propagate."""
        event.ignore()

    def helpEvent(self, event):
        """Show the item's tooltip, if any, at the help position."""
        from ..tooltip import QToolTip

        if type(self).toolTip(self):
            QToolTip.showText(event.screenPos(), type(self).toolTip(self), event.widget())
            event.accept()
        else:
            event.ignore()

    def mousePressEvent(self, event):
        """Select an item and start drag tracking for movable items."""
        group = type(self).group(self)
        if group is not None:
            group.mousePressEvent(event)
            return
        if not self._flags & (self.ItemIsMovable | self.ItemIsSelectable) or event.button() != Qt.LeftButton:
            event.ignore()
            return
        if self._scene is not None:
            self._scene._begin_item_drag(self, event)
        event.accept()

    def mouseMoveEvent(self, event):
        """Move the clicked item and any applicable selected items."""
        if not event.buttons() & Qt.LeftButton or self._scene is None or not self._scene._drag_items:
            event.ignore()
            return
        self._scene._move_items(event.scenePos())

    def mouseReleaseEvent(self, event):
        """Finish default item movement and selection."""
        if self._scene is not None:
            self._scene._end_item_drag(event)

    def mouseDoubleClickEvent(self, event):
        """Start the same default interaction as a press."""
        _virtual(self, "mousePressEvent")(event)

    def hoverEnterEvent(self, event):
        """Repaint when the pointer enters the item."""
        type(self).update(self)

    def hoverMoveEvent(self, event):
        """Handle movement over the item."""

    def hoverLeaveEvent(self, event):
        """Repaint when the pointer leaves the item."""
        type(self).update(self)

    def wheelEvent(self, event):
        """Allow the view to scroll by default."""
        event.ignore()

    def contextMenuEvent(self, event):
        """Ignore the request by default so other targets can handle it."""
        event.ignore()

    def keyPressEvent(self, event):
        """Ignore unhandled key presses."""
        event.ignore()

    def keyReleaseEvent(self, event):
        """Ignore unhandled key releases."""
        event.ignore()

    def inputMethodEvent(self, event):
        """Ignore input-method events by default."""
        event.ignore()

    def focusInEvent(self, event):
        """Request repaint when keyboard focus arrives."""
        type(self).update(self)

    def focusOutEvent(self, event):
        """Request repaint when keyboard focus leaves."""
        type(self).update(self)

    def dragEnterEvent(self, event):
        """Receive the reserved drag-enter hook."""

    def dragMoveEvent(self, event):
        """Receive the reserved drag-move hook."""

    def dragLeaveEvent(self, event):
        """Receive the reserved drag-leave hook."""

    def dropEvent(self, event):
        """Receive the reserved drop hook."""


_HANDLERS = {
    QEvent.GraphicsSceneDragEnter: "dragEnterEvent", QEvent.GraphicsSceneDragMove: "dragMoveEvent",
    QEvent.GraphicsSceneDragLeave: "dragLeaveEvent", QEvent.GraphicsSceneDrop: "dropEvent",
    QEvent.GraphicsSceneHelp: "helpEvent", QEvent.Gesture: "gestureEvent",
    QEvent.GraphicsSceneMousePress: "mousePressEvent",
    QEvent.GraphicsSceneMouseMove: "mouseMoveEvent",
    QEvent.GraphicsSceneMouseRelease: "mouseReleaseEvent",
    QEvent.GraphicsSceneMouseDoubleClick: "mouseDoubleClickEvent",
    QEvent.GraphicsSceneHoverEnter: "hoverEnterEvent",
    QEvent.GraphicsSceneHoverMove: "hoverMoveEvent",
    QEvent.GraphicsSceneHoverLeave: "hoverLeaveEvent",
    QEvent.GraphicsSceneWheel: "wheelEvent",
    QEvent.GraphicsSceneContextMenu: "contextMenuEvent",
    QEvent.KeyPress: "keyPressEvent",
    QEvent.KeyRelease: "keyReleaseEvent",
    QEvent.FocusIn: "focusInEvent",
    QEvent.FocusOut: "focusOutEvent",
    QEvent.InputMethod: "inputMethodEvent",
    QEvent.DragEnter: "dragEnterEvent",
    QEvent.DragMove: "dragMoveEvent",
    QEvent.DragLeave: "dragLeaveEvent",
    QEvent.Drop: "dropEvent",
}


class _ItemProperty(pyqtProperty):
    """Publish Qt metadata while preserving PyQt's callable item getters."""

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return instance.__dict__.get(self.fget.__name__, self.fget.__get__(instance, owner))

    def __set__(self, instance, value):
        instance.__dict__[self.fget.__name__] = value


class QGraphicsObject(QObject, QGraphicsItem):
    """Graphics item with QObject signals and animatable properties."""

    xChanged = Signal()
    yChanged = Signal()
    zChanged = Signal()
    rotationChanged = Signal()
    scaleChanged = Signal()
    opacityChanged = Signal()
    visibleChanged = Signal()
    enabledChanged = Signal()
    parentChanged = Signal()

    pos = _ItemProperty(QPointF, QGraphicsItem.pos, QGraphicsItem.setPos)
    opacity = _ItemProperty(float, QGraphicsItem.opacity, QGraphicsItem.setOpacity, notify=opacityChanged)
    rotation = _ItemProperty(float, QGraphicsItem.rotation, QGraphicsItem.setRotation, notify=rotationChanged)
    scale = _ItemProperty(float, QGraphicsItem.scale, QGraphicsItem.setScale, notify=scaleChanged)

    def __init__(self, parent=None):
        QObject.__init__(self)
        QGraphicsItem.__init__(self, parent)

    def property(self, name):
        """Read a declared graphics item property or a QObject property."""
        name = name.decode() if isinstance(name, bytes) else name
        descriptor = getattr(type(self), name, None)
        if isinstance(descriptor, _ItemProperty):
            self._check_alive()
            return descriptor.fget(self)
        return super().property(name)

    def setProperty(self, name, value):
        """Write item metadata without replacing a Python instance attribute."""
        name = name.decode() if isinstance(name, bytes) else name
        descriptor = getattr(type(self), name, None)
        if isinstance(descriptor, _ItemProperty):
            self._check_alive()
            descriptor.fset(self, value)
            return True
        return super().setProperty(name, value)

    def _destroy(self):
        if self._deleted or self._destroying:
            return
        if self._effect is not None:
            self._effect._destroy()
        if self._scene is not None:
            self._scene.removeItem(self)
        elif self._parent_item is not None:
            type(self).setParentItem(self, None)
        for item in type(self).childItems(self):
            if isinstance(item, QGraphicsObject):
                item._destroy()
            else:
                item.setParentItem(None)
        super()._destroy()


class QGraphicsItemGroup(QGraphicsItem):
    """Collect items while keeping their scene coordinates when regrouped."""

    Type = 10

    def __init__(self, parent=None):
        super().__init__(parent)
        type(self).setFlag(self, self.ItemHasNoContents)

    @staticmethod
    def _reparent(item, parent):
        scene_matrix = item.sceneTransform()
        inverse, ok = (QTransform(), True) if parent is None else parent._scene_inverse()
        if not ok:
            return
        target = scene_matrix * inverse
        origin = target.map(QPointF())
        item.setParentItem(parent)
        item.setPos(origin)
        # Preserve the separate rotation and scale by factoring them out.
        x, y = item._origin.x(), item._origin.y()
        spin = (QTransform().translate(x, y).rotate(item._rotation)
                .scale(item._scale, item._scale).translate(-x, -y))
        inverse_spin, ok = spin.inverted()
        if ok:
            item.setTransform(inverse_spin * target * QTransform.fromTranslate(-origin.x(), -origin.y()))

    def addToGroup(self, item):
        """Add a member while preserving its scene transform."""
        type(self).prepareGeometryChange(self)
        self._reparent(item, self)

    def removeFromGroup(self, item):
        """Remove a member while preserving its scene transform."""
        if item.parentItem() is self:
            type(self).prepareGeometryChange(self)
            self._reparent(item, type(self).parentItem(self))

    def boundingRect(self):
        """Return the aggregate local bounds of members."""
        return type(self).childrenBoundingRect(self)
