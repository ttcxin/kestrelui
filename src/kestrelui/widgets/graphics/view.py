"""Scrollable Graphics View projection, rendering, and pointer interaction."""

from enum import IntEnum, IntFlag
from math import ceil, floor

from kestrelui.core import QEvent, QPoint, QPointF, QRect, QRectF, Qt, Signal
from kestrelui.gui.events import QFocusEvent as _QFocusEvent
from kestrelui.gui import QBrush, QPainter, QPixmap, QPolygon, QPolygonF, QPrinter, QRegion, QTransform

from ..abstractscrollarea import QAbstractScrollArea
from ..style import QStyle, QStyleOptionRubberBand
from .events import QGraphicsSceneDragDropEvent, QGraphicsSceneHelpEvent
from .events import (
    QGraphicsSceneContextMenuEvent, QGraphicsSceneHoverEvent, QGraphicsSceneMouseEvent,
    QGraphicsSceneWheelEvent,
)
from .item import _enums, _rect_path
from .scene import QGraphicsScene, _fit_transform, _target_rect


_MOUSE_TYPES = {
    QEvent.MouseButtonPress: QEvent.GraphicsSceneMousePress,
    QEvent.MouseButtonRelease: QEvent.GraphicsSceneMouseRelease,
    QEvent.MouseButtonDblClick: QEvent.GraphicsSceneMouseDoubleClick,
    QEvent.MouseMove: QEvent.GraphicsSceneMouseMove,
}


def _corners(rect):
    return rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft()


class _ItemGestureTarget:
    """Retain the viewport mapping for the item that began a gesture."""

    def __init__(self, view, item):
        self.view, self.item = view, item
        self.widget, self.scene = view.viewport(), view._graphics_scene
        self._gesture_grabs = item._gesture_grabs

    @property
    def _deleted(self):
        return (self.view._deleted or self.item.scene() is not self.scene
                or self.view._graphics_scene is not self.scene or self.widget._deleted)

    def mapFromGlobal(self, point):
        local = self.widget.mapFromGlobal(point)
        inverse = self.item.deviceTransform(self.view.viewportTransform()).inverted()[0]
        return inverse.map(local)

    def _ancestors(self):
        yield self
        yield from self.widget._ancestors()

    def isWindow(self):
        return False

    def isVisible(self):
        return not self._deleted and self.widget.isVisible() and self.item.isVisible()

    def _dispatch_gesture(self, event):
        event.setWidget(self.widget)
        return self.scene.sendEvent(self.item, event)


@_enums
class QGraphicsView(QAbstractScrollArea):
    """Display a scrollable, transformable projection of a graphics scene."""

    rubberBandChanged = Signal(QRect, QPointF, QPointF)

    class DragMode(IntEnum):
        """Choose the default action when dragging empty viewport space."""

        NoDrag, ScrollHandDrag, RubberBandDrag = range(3)

    class ViewportAnchor(IntEnum):
        """Choose the scene position to preserve across viewport changes."""

        NoAnchor, AnchorViewCenter, AnchorUnderMouse = range(3)

    class ViewportUpdateMode(IntEnum):
        """Choose how scene damage becomes a viewport repaint."""

        FullViewportUpdate, MinimalViewportUpdate, SmartViewportUpdate = range(3)
        NoViewportUpdate = 3
        BoundingRectViewportUpdate = 4

    class CacheModeFlag(IntFlag):
        """Choose whether to reuse the viewport background image."""

        CacheNone = 0
        CacheBackground = 1

    CacheMode = CacheModeFlag

    class OptimizationFlag(IntFlag):
        """Store optional painting optimization hints."""

        DontClipPainter = 1
        DontSavePainterState = 2
        DontAdjustForAntialiasing = 4
        IndirectPainting = 8

    OptimizationFlags = OptimizationFlag

    def __init__(self, *args, parent=None, scene=None):
        if args:
            if isinstance(args[0], QGraphicsScene):
                scene, *rest = args
                if rest:
                    parent = rest[0]
            else:
                parent = args[0]
        self._graphics_scene = None
        self._scene_rect = QRectF()
        self._projected = QRectF()
        self._transform = QTransform()
        self._alignment = Qt.AlignCenter
        self._hints = QPainter.TextAntialiasing
        self._drag_mode = self.NoDrag
        self._rubber_mode = Qt.IntersectsItemShape
        self._transformation_anchor = self.AnchorViewCenter
        self._resize_anchor = self.NoAnchor
        self._update_mode = self.MinimalViewportUpdate
        self._cache_mode = self.CacheNone
        self._background_cache = None
        self._optimization = self.OptimizationFlag(0)
        self._interactive = True
        self._background = QBrush()
        self._foreground = QBrush()
        self._rubber = QRect()
        self._rubber_selection = ()
        self._gesture = None
        self._gesture_origin = QPointF()
        self._gesture_scene = QPointF()
        self._last_pointer = None
        self._last_screen = None
        self._downs = {}
        self._drop_item = None
        self._last_drop = None
        super().__init__(parent)
        self.setupViewport(self.viewport())
        QGraphicsView.setScene(self, scene)

    def _destroy(self):
        if not self._deleted and not self._destroying:
            self._set_visible(False, explicit=False)
            QGraphicsView.setScene(self, None)
        super()._destroy()

    def setupViewport(self, viewport):
        """Enable pointer tracking on each installed graphics viewport."""
        viewport.setMouseTracking(True)
        viewport.setAcceptDrops(True)

    def scene(self):
        """Return the scene displayed by this view."""
        return self._graphics_scene

    def setScene(self, scene):
        """Detach from the old scene and begin displaying the new one."""
        old = self._graphics_scene
        if scene is old:
            return
        if old is not None:
            self._leave_scene()
            self._leave_item_drag()
            old._views.discard(self)
            old._active_views.discard(self)
            if self.hasFocus() and not old._active_views:
                old.clearFocus()
            old.changed.disconnect(self.updateScene)
            old.sceneRectChanged.disconnect(self.updateSceneRect)
        self._graphics_scene = scene
        if scene is not None:
            scene._views.add(self)
            if self.hasFocus():
                scene._active_views.add(self)
                scene.setFocus()
            scene.changed.connect(self.updateScene)
            scene.sceneRectChanged.connect(self.updateSceneRect)
        self._refresh_ranges()
        self.centerOn(self.sceneRect().center())
        self._sync_input_method()
        self.resetCachedContent()

    def sceneRect(self):
        """Return the view override or the underlying scene rectangle."""
        if not self._scene_rect.isNull():
            return QRectF(self._scene_rect)
        return self._graphics_scene.sceneRect() if self._graphics_scene is not None else QRectF()

    def setSceneRect(self, *args):
        """Set scrollable scene bounds for this view independently of the scene."""
        self._scene_rect = QRectF(*args)
        self._refresh_ranges()
        self.resetCachedContent()

    def _refresh_ranges(self):
        self._projected = self._transform.mapRect(self.sceneRect())
        self._layout_viewport()

    def _content_ranges(self, size):
        x, y, w, h = self._projected.getRect()
        x0, y0 = floor(x), floor(y)
        return ((x0, max(x0, ceil(x + w) - size.width())),
                (y0, max(y0, ceil(y + h) - size.height())))

    def _apply_viewport_size(self, size):
        self._horizontal.setPageStep(size.width())
        self._vertical.setPageStep(size.height())
        self._horizontal.setSingleStep(max(1, size.width() // 20))
        self._vertical.setSingleStep(max(1, size.height() // 20))

    def _offset(self):
        x, y, w, h = self._projected.getRect()
        vw, vh = self.viewport().width(), self.viewport().height()
        if w >= vw:
            dx = -self._horizontal.value()
        elif self._alignment & Qt.AlignLeft:
            dx = -x
        elif self._alignment & Qt.AlignRight:
            dx = vw - x - w
        else:
            dx = (vw - w) / 2 - x
        if h >= vh:
            dy = -self._vertical.value()
        elif self._alignment & Qt.AlignTop:
            dy = -y
        elif self._alignment & Qt.AlignBottom:
            dy = vh - y - h
        else:
            dy = (vh - h) / 2 - y
        return dx, dy

    def viewportTransform(self):
        """Return the mapping from scene to viewport coordinates."""
        return self._transform * QTransform.fromTranslate(*self._offset())

    def alignment(self):
        """Return the alignment used for content smaller than its viewport."""
        return self._alignment

    def setAlignment(self, alignment):
        """Align the scene when it fits within the viewport."""
        self._alignment = Qt.Alignment(alignment)
        self.resetCachedContent()

    def transform(self):
        """Return the view's scene transform before scroll offsets."""
        return QTransform(self._transform)

    def setTransform(self, matrix, combine=False):
        """Replace or prepend to the view transform while preserving its anchor."""
        anchor = self._anchor_point(self._transformation_anchor)
        position = self.mapToScene(anchor) if anchor is not None else None
        self._transform = matrix * self._transform if combine else QTransform(matrix)
        self._refresh_ranges()
        if position is not None:
            self._anchor_at(position, self._anchor_point(self._transformation_anchor))
        self.resetCachedContent()

    def _anchor_point(self, mode):
        if mode == self.NoAnchor:
            return None
        if mode == self.AnchorUnderMouse and self._last_pointer is not None:
            return self._last_pointer
        return QPointF(self.viewport().width() / 2, self.viewport().height() / 2)

    def _anchor_at(self, scene_point, viewport_point):
        projected = self._transform.map(scene_point)
        self._horizontal.setValue(round(projected.x() - viewport_point.x()))
        self._vertical.setValue(round(projected.y() - viewport_point.y()))

    def resetTransform(self):
        """Restore an identity view transform."""
        self.setTransform(QTransform())

    def scale(self, sx, sy):
        """Prepend horizontal and vertical scale factors."""
        self.setTransform(QTransform.fromScale(sx, sy), True)

    def rotate(self, angle):
        """Prepend a clockwise rotation in degrees."""
        self.setTransform(QTransform().rotate(angle), True)

    def translate(self, dx, dy):
        """Prepend a scene translation."""
        self.setTransform(QTransform.fromTranslate(dx, dy), True)

    def shear(self, sh, sv):
        """Prepend horizontal and vertical shear."""
        self.setTransform(QTransform().shear(sh, sv), True)

    def isTransformed(self):
        """Return whether scene and viewport coordinates differ."""
        return not self.viewportTransform().isIdentity()

    def centerOn(self, *args):
        """Scroll toward a scene position or the center of a graphics item."""
        value = args[0]
        point = value.sceneBoundingRect().center() if hasattr(value, "sceneBoundingRect") else QPointF(*args)
        self._anchor_at(point, self._anchor_point(self.AnchorViewCenter))

    def ensureVisible(self, *args, xmargin=50, ymargin=50):
        """Scroll a scene rectangle or item into view with the given pixel margins."""
        first = args[0]
        if isinstance(first, (int, float)):
            rect, rest = QRectF(*args[:4]), args[4:]
        else:
            rect = first.sceneBoundingRect() if hasattr(first, "sceneBoundingRect") else QRectF(first)
            rest = args[1:]
        if rest:
            xmargin = rest[0]
        if len(rest) > 1:
            ymargin = rest[1]
        projected = self._transform.mapRect(rect)
        for bar, start, end, margin, extent in (
            (self._horizontal, projected.left(), projected.right(), xmargin, self.viewport().width()),
            (self._vertical, projected.top(), projected.bottom(), ymargin, self.viewport().height()),
        ):
            current = bar.value()
            margin = min(margin, extent / 2)
            if end - start >= extent - 2 * margin:
                bar.setValue(round((start + end - extent) / 2))
            elif start < current + margin:
                bar.setValue(floor(start - margin))
            elif end > current + extent - margin:
                bar.setValue(ceil(end + margin - extent))

    def fitInView(self, *args, mode=Qt.IgnoreAspectRatio):
        """Scale the view to fit a scene rectangle or item without discarding rotation."""
        first = args[0]
        if isinstance(first, (int, float)):
            rect, rest = QRectF(*args[:4]), args[4:]
        else:
            rect = first.sceneBoundingRect() if hasattr(first, "sceneBoundingRect") else QRectF(first)
            rest = args[1:]
        mode = rest[0] if rest else mode
        size = self.maximumViewportSize()
        target = QRectF(2, 2, size.width() - 4, size.height() - 4)
        bounds = self._transform.mapRect(rect)
        if bounds.isEmpty() or target.isEmpty():
            return
        fitted = _fit_transform(bounds, target, mode)
        self.setTransform(self._transform * QTransform.fromScale(fitted.m11(), fitted.m22()))
        self.centerOn(rect.center())

    def mapToScene(self, value, *args):
        """Map viewport points, rectangles, polygons, or paths to the scene."""
        if args:
            value = QRect(*((value,) + args)) if len(args) == 3 else QPointF(value, *args)
        inverse = self.viewportTransform().inverted()[0]
        if isinstance(value, (QRect, QRectF)):
            return QPolygonF(inverse.map(point) for point in _corners(QRectF(value)))
        if isinstance(value, QPolygon):
            value = QPolygonF(value)
        if isinstance(value, QPoint):
            value = QPointF(value)
        return inverse.map(value)

    def mapFromScene(self, value, *args):
        """Map scene geometry to the viewport, preserving precision for floating points."""
        if args:
            value = QRectF(value, *args) if len(args) == 3 else QPointF(value, *args)
        transform = self.viewportTransform()
        if isinstance(value, (QRect, QRectF)):
            return QPolygon(transform.map(point).toPoint() for point in _corners(QRectF(value)))
        if isinstance(value, QPolygonF):
            return QPolygon(transform.map(point).toPoint() for point in value)
        return transform.map(value)

    def items(self, *args, mode=Qt.IntersectsItemShape):
        """Return scene items in descending stacking order, optionally over viewport geometry."""
        scene = self._graphics_scene
        if scene is None:
            return []
        if not args:
            return scene.items()
        if len(args) >= 4 and isinstance(args[0], (int, float)):
            geometry, rest = QRect(*args[:4]), args[4:]
        elif len(args) >= 2 and isinstance(args[0], (int, float)):
            geometry, rest = QPointF(*args[:2]), args[2:]
        else:
            geometry, *rest = args
        mode = rest[0] if rest else mode
        mapping = self.viewportTransform()
        return scene.items(self.mapToScene(geometry), mode, Qt.DescendingOrder, mapping)

    def itemAt(self, *args):
        """Find the topmost item at a point in the viewport."""
        scene = self._graphics_scene
        if scene is None:
            return None
        transform = self.viewportTransform()
        return scene.itemAt(transform.inverted()[0].map(QPointF(*args)), transform)

    def renderHints(self):
        """Return the painter render hints used for the scene."""
        return self._hints

    def setRenderHints(self, hints):
        """Replace the scene painter's render hints."""
        self._hints = QPainter.RenderHints(hints)
        self.resetCachedContent()

    def setRenderHint(self, hint, enabled=True):
        """Enable or disable one painter render hint."""
        self.setRenderHints(self._hints | hint if enabled else self._hints & ~hint)

    def dragMode(self):
        """Return the interaction used for dragging empty viewport space."""
        return self._drag_mode

    def setDragMode(self, mode):
        """Choose default, hand scrolling, or rubber-band dragging."""
        self._drag_mode = self.DragMode(mode)
        if self._drag_mode == self.ScrollHandDrag:
            self.viewport().setCursor(Qt.OpenHandCursor)
        else:
            self.viewport().unsetCursor()

    def rubberBandSelectionMode(self):
        """Return the scene query used while moving the marquee."""
        return self._rubber_mode

    def setRubberBandSelectionMode(self, mode):
        """Choose how item geometry is matched by the selection marquee."""
        self._rubber_mode = Qt.ItemSelectionMode(mode)

    def rubberBandRect(self):
        """Return the current selection marquee in viewport coordinates."""
        return QRect(self._rubber)

    def transformationAnchor(self):
        """Return the anchor used when changing the view transform."""
        return self._transformation_anchor

    def setTransformationAnchor(self, anchor):
        """Choose what location to preserve when changing the transform."""
        self._transformation_anchor = self.ViewportAnchor(anchor)

    def resizeAnchor(self):
        """Return what point is preserved when resizing this view."""
        return self._resize_anchor

    def setResizeAnchor(self, anchor):
        """Choose whether resizing preserves the center or pointer location."""
        self._resize_anchor = self.ViewportAnchor(anchor)

    def resizeEvent(self, event):
        """Lay out the viewport and restore the selected resize anchor."""
        anchor = self._anchor_point(self._resize_anchor)
        position = self.mapToScene(anchor) if anchor is not None else None
        super().resizeEvent(event)
        if position is not None:
            self._anchor_at(position, self._anchor_point(self._resize_anchor))
        self._background_cache = None

    def viewportUpdateMode(self):
        """Return how changed scene areas are repainted."""
        return self._update_mode

    def setViewport(self, widget):
        """Install the viewport, using a raster QWidget when OpenGL is unavailable."""
        from ..opengl import QOpenGLWidget

        if isinstance(widget, QOpenGLWidget) and not widget._ensure_gl():
            type(widget).hide(widget)
            widget.deleteLater()
            widget = None
        super().setViewport(widget)

    def setViewportUpdateMode(self, mode):
        """Set the viewport damage strategy."""
        self._update_mode = self.ViewportUpdateMode(mode)

    def optimizationFlags(self):
        """Return the stored optimization flags."""
        return self._optimization

    def setOptimizationFlags(self, flags):
        """Store the view's optional optimization flags."""
        self._optimization = self.OptimizationFlags(flags)

    def setOptimizationFlag(self, flag, enabled=True):
        """Enable or disable a stored optimization flag."""
        self.setOptimizationFlags(self._optimization | flag if enabled else self._optimization & ~flag)

    def cacheMode(self):
        """Return which parts of the view are cached."""
        return self._cache_mode

    def setCacheMode(self, mode):
        """Enable or disable a raster cache for the background."""
        self._cache_mode = self.CacheMode(mode)
        self.resetCachedContent()

    def resetCachedContent(self):
        """Discard the background image and schedule a viewport repaint."""
        self._background_cache = None
        if self._update_mode != self.NoViewportUpdate:
            self.viewport().update()

    def scrollContentsBy(self, dx, dy):
        """Repaint the scene at its new scroll offset."""
        self.resetCachedContent()

    def isInteractive(self):
        """Return whether pointer and keyboard input is sent to scene items."""
        return self._interactive

    def setInteractive(self, enabled):
        """Enable or disable scene item interaction."""
        self._interactive = bool(enabled)
        if not self._interactive:
            self._leave_scene()
            scene = self._graphics_scene
            if scene is not None and scene.mouseGrabberItem() is not None:
                scene.mouseGrabberItem().ungrabMouse()
        self._sync_input_method()

    def backgroundBrush(self):
        """Return the brush overriding the scene background."""
        return QBrush(self._background)

    def setBackgroundBrush(self, brush):
        """Override the scene background with a view-specific brush."""
        self._background = QBrush(brush)
        self.resetCachedContent()

    def foregroundBrush(self):
        """Return the brush overriding the scene foreground."""
        return QBrush(self._foreground)

    def setForegroundBrush(self, brush):
        """Override the scene foreground with a view-specific brush."""
        self._foreground = QBrush(brush)
        self.viewport().update()

    def drawBackground(self, painter, rect):
        """Draw the view background or defer to the scene."""
        if self._background.style() != Qt.NoBrush:
            painter.fillRect(rect, self._background)
        elif self._graphics_scene is not None:
            self._graphics_scene.drawBackground(painter, rect)

    def drawForeground(self, painter, rect):
        """Draw the view foreground or defer to the scene."""
        if self._foreground.style() != Qt.NoBrush:
            painter.fillRect(rect, self._foreground)
        elif self._graphics_scene is not None:
            self._graphics_scene.drawForeground(painter, rect)

    def invalidateScene(self, rect=None, layers=QGraphicsScene.AllLayers):
        """Invalidate the specified cached scene layers and repaint them."""
        self._scene_invalidated(QRectF() if rect is None else QRectF(rect), layers)

    def _scene_invalidated(self, rect, layers):
        if layers & QGraphicsScene.BackgroundLayer:
            self._background_cache = None
        self.updateScene([rect] if not rect.isNull() else [])

    def updateSceneRect(self, rect):
        """Recalculate the scroll ranges after the scene extents change."""
        if self._scene_rect.isNull():
            projected = self._transform.mapRect(rect)
            if projected != self._projected:
                self._projected = projected
                self._layout_viewport()
                self.resetCachedContent()

    def updateScene(self, rects):
        """Map changed scene rectangles to the viewport damage region."""
        mode = self._update_mode
        if mode == self.NoViewportUpdate:
            return
        if mode == self.FullViewportUpdate or not rects:
            self.viewport().update()
            return
        transform = self.viewportTransform()
        visible = self.viewport().rect()
        pad = 3
        if self._optimization & self.DontAdjustForAntialiasing:
            pad = 0
        region = QRegion()
        for rect in rects:
            damage = transform.mapRect(rect).toAlignedRect().adjusted(-pad, -pad, pad, pad)
            if visible.intersects(damage):
                region = region.united(damage.intersected(visible))
        if region:
            if mode == self.BoundingRectViewportUpdate or mode == self.SmartViewportUpdate and region.rectCount() > 16:
                self.viewport().update(region.boundingRect())
            else:
                self.viewport().update(region)

    def _ensure_background_cache(self, painter, mapping):
        dpr = self.viewport().devicePixelRatio()
        w, h = self.viewport().width(), self.viewport().height()
        key = mapping, w, h, dpr
        if self._background_cache is None or self._background_cache[0] != key:
            pixmap = QPixmap(ceil(w * dpr), ceil(h * dpr))
            pixmap.setDevicePixelRatio(dpr)
            pixmap.fill(Qt.transparent)
            with QPainter(pixmap) as cached:
                _set_hints(cached, self._hints)
                cached.setWorldTransform(mapping)
                self.drawBackground(cached, mapping.inverted()[0].mapRect(QRectF(0, 0, w, h)))
            self._background_cache = key, pixmap
        painter.drawPixmap(QPoint(), self._background_cache[1])

    def paintEvent(self, event):
        """Paint only scene items intersecting the viewport's exposed region."""
        viewport = self.viewport()
        # The frame also receives a paint event from QWidget.
        if viewport._paint_canvas is None:
            return super().paintEvent(event)
        scene = self._graphics_scene
        with QPainter(viewport) as painter:
            mapping = self.viewportTransform()
            inverse, ok = mapping.inverted()
            if not ok:
                return
            _set_hints(painter, self._hints)
            background = self.drawBackground
            if self._cache_mode & self.CacheBackground:
                self._ensure_background_cache(painter, mapping)
                background = _empty_background
            rects = event.region().rects()
            for rect in rects:
                painter.save()
                try:
                    if len(rects) > 1:
                        painter.setClipRect(rect, Qt.IntersectClip)
                    exposed = inverse.mapRect(QRectF(rect))
                    if scene is None:
                        painter.setWorldTransform(mapping)
                        background(painter, exposed)
                        self.drawForeground(painter, exposed)
                    else:
                        scene._draw(painter, mapping, exposed, viewport, background, self.drawForeground,
                                    QRectF(rect), frame_style_widget=self)
                finally:
                    painter.restore()
            if self._rubber.isValid():
                option = QStyleOptionRubberBand()
                option.rect, option.palette = self.rubberBandRect(), self.palette()
                self.style().drawControl(QStyle.CE_RubberBand, option, painter, self)

    def render(self, painter, target=None, source=None, mode=Qt.KeepAspectRatio):
        """Render view content to a painter or printer without scroll bars or marquee."""
        if isinstance(painter, QPrinter) and not isinstance(target, QPoint):
            with QPainter(painter) as output:
                if output.isActive():
                    self.render(output, target, source, mode)
            return
        if not isinstance(painter, QPainter) or isinstance(target, QPoint):
            return super().render(painter, target, source, mode if isinstance(mode, self.RenderFlag)
                                  else self.DrawWindowBackground | self.DrawChildren)
        source = QRectF(self.viewport().rect() if source is None or source.isNull() else source)
        target = _target_rect(painter) if target is None or target.isNull() else QRectF(target)
        if source.isEmpty() or target.isEmpty():
            return
        projection = self.viewportTransform()
        mapping = projection * _fit_transform(source, target, mode)
        exposed = projection.inverted()[0].mapRect(source)
        painter.save()
        try:
            painter.setClipRect(target.intersected(mapping.mapRect(exposed)), Qt.IntersectClip)
            _set_hints(painter, self._hints)
            if self._graphics_scene is not None:
                self._graphics_scene._draw(painter, mapping, exposed, None, self.drawBackground, self.drawForeground,
                                           frame_style_widget=self)
            else:
                painter.setWorldTransform(mapping, True)
                self.drawBackground(painter, exposed)
                self.drawForeground(painter, exposed)
        finally:
            painter.restore()

    def viewportEvent(self, event):
        """Translate viewport events into graphics view handlers."""
        kind = event.type()
        if kind == QEvent.Paint:
            self.paintEvent(event)
            return True
        if kind in _MOUSE_TYPES:
            handler = {
                QEvent.MouseButtonPress: self.mousePressEvent,
                QEvent.MouseButtonRelease: self.mouseReleaseEvent,
                QEvent.MouseButtonDblClick: self.mouseDoubleClickEvent,
                QEvent.MouseMove: self.mouseMoveEvent,
            }[kind]
            handler(event)
            return True
        if kind == QEvent.ContextMenu:
            self.contextMenuEvent(event)
            return True
        if kind == QEvent.ToolTip and self._graphics_scene is not None:
            event_help = QGraphicsSceneHelpEvent()
            event_help.setWidget(self.viewport())
            event_help.setScreenPos(event.globalPos())
            event_help.setScenePos(self.mapToScene(QPointF(event.pos())))
            event_help.ignore()
            self._kestrel_app.sendEvent(self._graphics_scene, event_help)
            if event_help.isAccepted():
                event.accept()
                return True
        if kind == QEvent.Leave:
            self._leave_scene()
        return super().viewportEvent(event)

    def _item_gesture_targets(self, viewport, point):
        if viewport is not self.viewport() or not self._interactive:
            return
        seen = set()
        for hit in self.items(viewport.mapFromGlobal(point)):
            item = hit
            while item is not None and item not in seen:
                seen.add(item)
                if item._gesture_grabs and item.isEnabled():
                    target = _ItemGestureTarget(self, item)
                    for type, flags in item._gesture_grabs.items():
                        if item is hit or not flags & Qt.DontStartGestureOnChildren:
                            yield type, target
                item = item.parentItem()

    def _position_event(self, event, point, screen, modifiers, item=None):
        mapping = self.viewportTransform()
        scene_pos = mapping.inverted()[0].map(point)
        event.setWidget(self.viewport())
        event.setScenePos(scene_pos)
        event.setScreenPos(screen)
        event.setModifiers(modifiers)
        event.setPos(scene_pos if item is None else item.deviceTransform(mapping).inverted()[0].map(point))

    def _mouse_event(self, raw, item):
        point = raw.localPos()
        event = QGraphicsSceneMouseEvent(_MOUSE_TYPES[raw.type()])
        self._position_event(event, point, raw.globalPos(), raw.modifiers(), item)
        transform = self.viewportTransform()
        if item is not None:
            transform = item.deviceTransform(transform)
        inverse = transform.inverted()[0]
        previous = self._last_pointer if self._last_pointer is not None else point
        event.setLastPos(inverse.map(previous))
        event.setLastScenePos(self.mapToScene(previous))
        event.setLastScreenPos(self._last_screen if self._last_screen is not None else raw.globalPos())
        event.setButton(raw.button())
        event.setButtons(raw.buttons())
        event.setSource(raw.source())
        event.setFlags(raw.flags())
        event.setTimestamp(raw.timestamp())
        for button, (down, scene_pos, screen_pos) in self._downs.items():
            local_down = scene_pos
            if item is not None:
                local_down = inverse.map(down) if item._ignores_transform() else item.mapFromScene(scene_pos)
            event.setButtonDownPos(button, local_down)
            event.setButtonDownScenePos(button, scene_pos)
            event.setButtonDownScreenPos(button, screen_pos)
        return event

    def _send_mouse(self, event, item):
        translated = self._mouse_event(event, item)
        return self._graphics_scene.sendEvent(item, translated) and translated.isAccepted()

    def _remember_pointer(self, event):
        self._last_pointer = event.localPos()
        self._last_screen = event.globalPos()

    def _dispatch_scene_mouse(self, raw, fallback):
        scene = self._graphics_scene
        if scene is None or not self._interactive:
            fallback(raw)
            return
        event = self._mouse_event(raw, None)
        event.ignore()

        def dispatch():
            fallback(raw)
            event.setAccepted(raw.isAccepted())

        event._view_dispatch = dispatch
        try:
            self._kestrel_app.sendEvent(scene, event)
            raw.setAccepted(event.isAccepted())
        finally:
            event._view_dispatch = None

    def mousePressEvent(self, event):
        """Deliver a pointer press through the scene's virtual dispatcher."""
        self._dispatch_scene_mouse(event, self._press_items)

    def _press_items(self, event):
        point = event.localPos()
        scene_pos = self.mapToScene(point)
        self._downs[event.button()] = point, scene_pos, event.globalPos()
        scene = self._graphics_scene
        if scene is not None and self._interactive:
            grabber = scene.mouseGrabberItem()
            if grabber is not None:
                self._send_mouse(event, grabber)
                event.accept()
                self._remember_pointer(event)
                return
            items = [item for item in self.items(point) if scene._blocking_panel(item) is None]
            if items and items[0].panel() is not None:
                scene.setActivePanel(items[0].panel())
            focus = next((item for item in items if item.isEnabled() and item._flags & item.ItemIsFocusable), None)
            if (scene.focusOnTouch() or event.source() == Qt.MouseEventNotSynthesized) and (
                    focus is not None or not scene.stickyFocus()):
                scene.setFocusItem(focus, Qt.MouseFocusReason)
            for item in items:
                if item.acceptedMouseButtons() & event.button() and item.isEnabled():
                    if self._send_mouse(event, item):
                        if item._scene is scene and scene.mouseGrabberItem() is None:
                            scene._set_grabber("mouse", item, explicit=False)
                        event.accept()
                        self._remember_pointer(event)
                        return
            if event.button() == Qt.LeftButton and not event.modifiers() & Qt.ControlModifier:
                scene.clearSelection()
        if event.button() == Qt.LeftButton and (
            self._drag_mode == self.ScrollHandDrag or self._interactive and self._drag_mode == self.RubberBandDrag
        ):
            self._gesture = self._drag_mode
            self._gesture_origin, self._gesture_scene = point, scene_pos
            if self._gesture == self.ScrollHandDrag:
                self.viewport().setCursor(Qt.ClosedHandCursor)
            elif scene is not None and event.modifiers() & Qt.ControlModifier:
                self._rubber_selection = tuple(scene.selectedItems())
            event.accept()
        else:
            event.ignore()
        self._remember_pointer(event)

    def mouseDoubleClickEvent(self, event):
        """Send a double click to the items at the pointer."""
        self._dispatch_scene_mouse(event, self._press_items)

    def mouseMoveEvent(self, event):
        """Deliver pointer motion through the scene's virtual dispatcher."""
        self._dispatch_scene_mouse(event, self._move_items)

    def _move_items(self, event):
        point = event.localPos()
        scene = self._graphics_scene
        grabber = scene.mouseGrabberItem() if scene is not None and self._interactive else None
        if grabber is not None:
            self._send_mouse(event, grabber)
        elif self._gesture == self.ScrollHandDrag:
            delta = point - self._last_pointer
            self._horizontal.setValue(self._horizontal.value() - round(delta.x()))
            self._vertical.setValue(self._vertical.value() - round(delta.y()))
        elif self._gesture == self.RubberBandDrag:
            previous = self._rubber
            self._rubber = QRect(self._gesture_origin.toPoint(), point.toPoint()).normalized()
            self.viewport().update(previous.united(self._rubber).adjusted(-2, -2, 2, 2))
            if scene is not None:
                path = self.mapToScene(_rect_path(QRectF(self._rubber)))
                scene._select_area(path, Qt.ReplaceSelection, self._rubber_mode, self.viewportTransform(),
                                   self._rubber_selection)
            if previous != self._rubber:
                self.rubberBandChanged.emit(self.rubberBandRect(), self._gesture_scene, self.mapToScene(point))
        elif scene is not None and self._interactive:
            self._hover_at(point, event.globalPos(), event.modifiers())
        self._remember_pointer(event)
        event.accept()

    def mouseReleaseEvent(self, event):
        """Deliver pointer release through the scene's virtual dispatcher."""
        self._dispatch_scene_mouse(event, self._release_items)

    def _release_items(self, event):
        scene = self._graphics_scene
        grabber = scene.mouseGrabberItem() if scene is not None and self._interactive else None
        if grabber is not None:
            self._send_mouse(event, grabber)
            stack = scene._grabs["mouse"]
            if not event.buttons() and stack and stack[-1] == (grabber, False):
                scene._remove_grabber("mouse", grabber)
        if event.button() == Qt.LeftButton and self._gesture is not None:
            if self._gesture == self.RubberBandDrag and self._rubber.isValid():
                dirty, self._rubber = self._rubber, QRect()
                self.viewport().update(dirty.adjusted(-2, -2, 2, 2))
                self.rubberBandChanged.emit(QRect(), QPointF(), QPointF())
            self._gesture = None
            self._rubber_selection = ()
        self._downs.pop(event.button(), None)
        if not event.buttons() and scene is not None and self._interactive:
            self._hover_at(event.localPos(), event.globalPos(), event.modifiers())
        elif self._drag_mode == self.ScrollHandDrag:
            self.viewport().setCursor(Qt.OpenHandCursor)
        self._remember_pointer(event)
        event.setAccepted(grabber is not None or event.button() == Qt.LeftButton)

    def _hover_event(self, kind, item, point, screen, modifiers):
        event = QGraphicsSceneHoverEvent(kind)
        self._position_event(event, point, screen, modifiers, item)
        previous = self._last_pointer if self._last_pointer is not None else point
        event.setLastScenePos(self.mapToScene(previous))
        event.setLastPos(item.deviceTransform(self.viewportTransform()).inverted()[0].map(previous))
        event.setLastScreenPos(self._last_screen if self._last_screen is not None else screen)
        self._graphics_scene.sendEvent(item, event)

    def _hover_at(self, point, screen, modifiers):
        scene = self._graphics_scene
        hits = self.items(point)
        hovered = next((item for item in hits if item.acceptHoverEvents() and item.isEnabled()), None)
        old, scene._hover_item = scene._hover_item, hovered
        if old is not hovered:
            if old is not None:
                self._hover_event(QEvent.GraphicsSceneHoverLeave, old, point, screen, modifiers)
            if hovered is not None:
                self._hover_event(QEvent.GraphicsSceneHoverEnter, hovered, point, screen, modifiers)
        if hovered is not None:
            self._hover_event(QEvent.GraphicsSceneHoverMove, hovered, point, screen, modifiers)
        cursor = next((item.cursor() for item in hits if item.hasCursor()), None)
        if cursor is not None:
            self.viewport().setCursor(cursor)
        elif self._drag_mode == self.ScrollHandDrag:
            self.viewport().setCursor(Qt.OpenHandCursor)
        elif self.viewport().testAttribute(Qt.WA_SetCursor):
            self.viewport().unsetCursor()

    def _leave_scene(self):
        scene = self._graphics_scene
        if scene is not None and scene._hover_item is not None:
            item, scene._hover_item = scene._hover_item, None
            self._hover_event(QEvent.GraphicsSceneHoverLeave, item, self._last_pointer or QPointF(),
                              self._last_screen or QPoint(), Qt.NoModifier)

    def _item_drag_event(self, type, event, item):
        scene_event = QGraphicsSceneDragDropEvent(type)
        point = event.posF()
        screen = self.viewport().mapToGlobal(point).toPoint()
        self._position_event(scene_event, point, screen, event.keyboardModifiers(), item)
        scene_event.setButtons(event.mouseButtons())
        scene_event.setMimeData(event.mimeData())
        scene_event.setSource(event.source())
        scene_event.setPossibleActions(event.possibleActions())
        scene_event.setProposedAction(event.proposedAction())
        scene_event.setDropAction(event.dropAction())
        return scene_event

    def _leave_item_drag(self):
        item, self._drop_item = self._drop_item, None
        previous, self._last_drop = self._last_drop, None
        scene = self._graphics_scene
        if item is not None and previous is not None and item.scene() is scene:
            scene.sendEvent(item, self._item_drag_event(QEvent.GraphicsSceneDragLeave, previous, item))

    def _route_item_drag(self, event, kind):
        scene = self._graphics_scene
        if scene is None or not self._interactive:
            event.ignore()
            return
        hits = [item for item in self.items(event.pos())
                if item.isEnabled() and item.acceptDrops() and scene._blocking_panel(item) is None]
        if not hits or self._drop_item is not hits[0]:
            old = self._drop_item
            for item in hits:
                if item is old:
                    break
                candidate = self._item_drag_event(QEvent.GraphicsSceneDragEnter, event, item)
                candidate.ignore()
                if scene.sendEvent(item, candidate) and candidate.isAccepted() and item.scene() is scene:
                    self._leave_item_drag()
                    self._drop_item = item
                    event.setDropAction(candidate.dropAction())
                    if kind != QEvent.GraphicsSceneDragMove:
                        move_event = self._item_drag_event(QEvent.GraphicsSceneDragMove, event, item)
                        scene.sendEvent(item, move_event)
                        if not move_event.isAccepted() and kind == QEvent.GraphicsSceneDrop:
                            self._last_drop = event
                            self._leave_item_drag()
                            event.ignore()
                            return
                        event.setDropAction(move_event.dropAction())
                    break
            else:
                self._leave_item_drag()
        self._last_drop = event
        item = self._drop_item
        if kind == QEvent.GraphicsSceneDragEnter:
            # Keep receiving move events while crossing empty space in the view.
            event.accept()
        elif item is None:
            event.ignore()
        else:
            translated = self._item_drag_event(kind, event, item)
            scene.sendEvent(item, translated)
            event.setAccepted(translated.isAccepted())
            if translated.isAccepted():
                event.setDropAction(translated.dropAction())
        if kind == QEvent.GraphicsSceneDrop:
            self._drop_item = self._last_drop = None

    def _dispatch_scene_drag(self, event, kind):
        scene = self._graphics_scene
        if scene is None or not self._interactive:
            event.ignore()
            return
        raw = self._last_drop if kind == QEvent.GraphicsSceneDragLeave else event
        translated = (self._item_drag_event(kind, raw, None) if raw is not None
                      else QGraphicsSceneDragDropEvent(kind))
        translated.ignore()

        def dispatch():
            if kind == QEvent.GraphicsSceneDragLeave:
                self._leave_item_drag()
                translated.accept()
            else:
                event.setDropAction(translated.dropAction())
                self._route_item_drag(event, kind)
                translated.setDropAction(event.dropAction())
                translated.setAccepted(event.isAccepted())

        translated._view_dispatch = dispatch
        try:
            self._kestrel_app.sendEvent(scene, translated)
            event.setAccepted(translated.isAccepted())
            if translated.isAccepted() and kind != QEvent.GraphicsSceneDragLeave:
                event.setDropAction(translated.dropAction())
        finally:
            translated._view_dispatch = None

    def dragEnterEvent(self, event):
        """Deliver drag entry through the scene's virtual handler."""
        self._dispatch_scene_drag(event, QEvent.GraphicsSceneDragEnter)

    def dragMoveEvent(self, event):
        """Deliver drag movement through the scene's virtual handler."""
        self._dispatch_scene_drag(event, QEvent.GraphicsSceneDragMove)

    def dragLeaveEvent(self, event):
        """Deliver drag exit through the scene's virtual handler."""
        self._dispatch_scene_drag(event, QEvent.GraphicsSceneDragLeave)

    def dropEvent(self, event):
        """Deliver a drop through the scene's virtual handler."""
        self._dispatch_scene_drag(event, QEvent.GraphicsSceneDrop)

    def wheelEvent(self, event):
        """Send wheel input to the scene, then scroll if it is unclaimed."""
        scene = self._graphics_scene
        if scene is not None and self._interactive:
            translated = QGraphicsSceneWheelEvent()
            self._position_event(translated, event.position(), event.globalPos(), event.modifiers())
            delta = event.angleDelta()
            horizontal = abs(delta.x()) > abs(delta.y())
            translated.setOrientation(Qt.Horizontal if horizontal else Qt.Vertical)
            translated.setDelta(delta.x() if horizontal else delta.y())
            translated.setButtons(event.buttons())
            translated.ignore()
            self._kestrel_app.sendEvent(scene, translated)
            if translated.isAccepted():
                event.accept()
                return
        super().wheelEvent(event)

    def contextMenuEvent(self, event):
        """Send a context-menu request through the scene's virtual handler."""
        scene = self._graphics_scene
        event.ignore()
        if scene is not None and self._interactive:
            translated = QGraphicsSceneContextMenuEvent()
            self._position_event(translated, QPointF(event.pos()), event.globalPos(), event.modifiers())
            translated.setReason(event.reason())
            translated.ignore()
            self._kestrel_app.sendEvent(scene, translated)
            event.setAccepted(translated.isAccepted())

    def _key_target(self):
        scene = self._graphics_scene
        return (scene._grabber("keyboard") or scene.focusItem()) if self._interactive and scene is not None else None

    def _send_key(self, event):
        scene = self._graphics_scene
        if scene is None or not self._interactive:
            event.ignore()
            return False
        event.accept()
        self._kestrel_app.sendEvent(scene, event)
        return event.isAccepted()

    def keyPressEvent(self, event):
        """Give the scene first refusal on each key press."""
        if not self._send_key(event):
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        """Forward key release through the scene."""
        if not self._send_key(event):
            super().keyReleaseEvent(event)

    def inputMethodEvent(self, event):
        """Forward input-method commits through the scene."""
        self._send_key(event)

    def inputMethodQuery(self, query):
        """Map the scene's input-method geometry into viewport coordinates."""
        scene = self._graphics_scene
        if scene is None or not self._interactive:
            return super().inputMethodQuery(query)
        result = type(scene).inputMethodQuery(scene, query)
        if isinstance(result, (QRect, QRectF)):
            return self.viewportTransform().mapRect(QRectF(result))
        return result if result is not None else super().inputMethodQuery(query)


    def event(self, event):
        """Offer Tab navigation to scene items before QWidget focus navigation."""
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Tab, Qt.Key_Backtab):
            if self._send_key(event):
                return True
        return super().event(event)

    def focusInEvent(self, event):
        """Activate the scene and dispatch focus entry to its virtual handler."""
        super().focusInEvent(event)
        scene = self._graphics_scene
        if scene is not None:
            scene._active_views.add(self)
            self._kestrel_app.sendEvent(scene, _QFocusEvent(QEvent.FocusIn, event.reason()))

    def focusOutEvent(self, event):
        """Dispatch scene focus exit when the view loses keyboard focus."""
        super().focusOutEvent(event)
        scene = self._graphics_scene
        if scene is not None:
            scene._active_views.discard(self)
            self._kestrel_app.sendEvent(scene, _QFocusEvent(QEvent.FocusOut, event.reason()))

    def _sync_input_method(self):
        item = self._key_target()
        self.setAttribute(Qt.WA_InputMethodEnabled, bool(item is not None and item._flags & item.ItemAcceptsInputMethod))
        if self.hasFocus():
            self._kestrel_app.inputMethod().update(Qt.ImEnabled)


def _set_hints(painter, hints):
    painter.setRenderHints(painter.renderHints() & ~hints, False)
    painter.setRenderHints(hints)


def _empty_background(painter, rect):
    pass
