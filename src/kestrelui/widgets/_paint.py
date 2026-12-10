"""Damage collection, raster traversal, and widget capture."""

from dataclasses import dataclass
from enum import IntFlag
from math import ceil, floor
from warnings import warn

import skia

from kestrelui.core import QEvent, QPoint, QRect, QRectF, Qt
from kestrelui.gui import QColor, QImage, QPainter, QPainterPath, QPalette, QPixmap, QRegion
from kestrelui.gui.events import QPaintEvent

from .style import QStyle, QStyleOption


class _RenderFlag(IntFlag):
    DrawWindowBackground = 1
    DrawChildren = 2
    IgnoreMask = 4


def _region(args, rect):
    if not args:
        return QRegion(rect)
    if len(args) == 1 and isinstance(args[0], QRegion):
        return args[0].intersected(rect)
    return QRegion(QRect(*args).intersected(rect))


def _clip(canvas, region):
    native = region._region
    if native.isRect():
        canvas.clipRect(skia.Rect.Make(native.getBounds()))
    else:
        canvas.clipPath(region._boundary(), False)


def _physical_rect(rect, dpr):
    x, y = floor(rect.x() * dpr), floor(rect.y() * dpr)
    right = ceil((rect.x() + rect.width()) * dpr)
    bottom = ceil((rect.y() + rect.height()) * dpr)
    return x, y, right - x, bottom - y


@dataclass(frozen=True)
class _FocusRing:
    path: QPainterPath
    position: QPoint
    clip: QRect
    bounds: QRect
    color: QColor

    def paint(self, canvas, damage):
        damage = damage.intersected(self.clip)
        if not damage.intersects(self.bounds):
            return
        save = canvas.save()
        try:
            _clip(canvas, damage)
            canvas.translate(self.position.x(), self.position.y())
            canvas.drawPath(self.path._path, skia.Paint(Color=self.color.rgba(), AntiAlias=True))
        finally:
            canvas.restoreToCount(save)


class _WidgetPaint:
    RenderFlag = RenderFlags = _RenderFlag
    DrawWindowBackground = _RenderFlag.DrawWindowBackground
    DrawChildren = _RenderFlag.DrawChildren
    IgnoreMask = _RenderFlag.IgnoreMask
    # Viewports and tab pages opt in as clipping boundaries for the overlay.
    _clips_focus_ring = False
    # Text inputs keep their focus overlay in pointer mode.
    _focus_ring_for_text_input = False
    # Rounded containers may clip descendants inside their own painted frame.
    _child_clip_path = None

    def _init_paint(self):
        self._effect = None
        self._graphics_proxy = None
        self._dirty = QRegion()
        self._presented_focus_ring = None
        self._focus_ring_owner_rect = QRect()
        self._focus_ring_pending = True
        self._paint_posted = False
        self._painting_window = False
        self._paint_canvas = None
        self._paint_dpr = None
        self._paint_painter = None

    def updatesEnabled(self):
        """Return whether this widget and its ancestors permit updates."""
        for widget in self._ancestors():
            if Qt.WA_UpdatesDisabled in widget._attrs:
                return False
            if widget.isWindow():
                break
        return True

    def setUpdatesEnabled(self, enabled):
        """Suspend or resume updates for the subtree."""
        previous = self.updatesEnabled()
        self._set_attr(Qt.WA_UpdatesDisabled, not enabled)
        if enabled and not previous:
            self._request_update()

    def graphicsEffect(self):
        """Return the effect installed on this widget."""
        return self._effect

    def setGraphicsEffect(self, effect):
        """Composite the widget and its children through the supplied effect."""
        from .graphics.effects import _set_effect

        _set_effect(self, effect)

    def _effect_rect(self, rect):
        if self._effect is None or not self._effect.isEnabled():
            return rect
        return self._effect.boundingRectFor(QRectF(rect)).toAlignedRect()

    def _effect_geometry(self, geometry):
        return self._effect_rect(QRect(QPoint(), geometry.size())).translated(geometry.topLeft())

    def _effect_changed(self):
        self._request_update()

    def _request_update(self, *args):
        self._queue_damage(args)

    def update(self, *args):
        """Queue a repaint of the specified local damage, or the entire widget."""
        self._queue_damage(args)

    def _queue_damage(self, args, *, immediate=False):
        if not type(self).isVisible(self) or not type(self).updatesEnabled(self):
            return
        damage = _region(args, type(self).rect(self))
        widget = self
        while damage and not type(widget).isWindow(widget):
            if widget._effect is not None and widget._effect.isEnabled():
                widget._effect.sourceChanged(widget._effect.SourceInvalidated)
                damage = QRegion(widget._effect_rect(widget.rect()))
            damage.translate(widget._geometry.x(), widget._geometry.y())
            widget = type(widget).parentWidget(widget)
            damage._clip_damage(type(widget).rect(widget))
        if not damage:
            return
        if widget._graphics_proxy is not None:
            widget._graphics_proxy.update()
            return
        widget._dirty._add_damage(damage)
        if immediate and not widget._painting_window:
            widget._deliver_paint()
        else:
            widget._schedule_paint()

    def _schedule_paint(self):
        if self._visible and not self._paint_posted:
            self._paint_posted = True
            self._kestrel_app.postEvent(self, QEvent(QEvent.UpdateRequest))

    def _schedule_focus_ring_update(self):
        self._focus_ring_pending = True
        self._schedule_paint()

    def repaint(self, *args):
        """Paint the requested region synchronously when possible."""
        self._queue_damage(args, immediate=True)

    def scroll(self, dx, dy, rect=None):
        """Invalidate the scrolled area."""
        self._request_update() if rect is None else self._request_update(rect)

    def _geometry_changed(self, old):
        if self._visible:
            if self.isWindow():
                self._request_update()
                self._schedule_focus_ring_update()
            else:
                self.parentWidget()._request_update(self._effect_geometry(old).united(self._effect_geometry(self.geometry())))
                focus = self._kestrel_app._focus
                if focus is self or (focus is not None and self.isAncestorOf(focus)):
                    self.window()._schedule_focus_ring_update()

    def _deliver_paint(self):
        if self._painting_window:
            return
        damage, self._dirty = self._dirty, QRegion()
        if self._visible and self.updatesEnabled():
            self._paintWindow(damage)

    def _focus_ring_target(self):
        return self

    def _focus_ring_option(self):
        option = QStyleOption()
        option.initFrom(self)
        return option

    def _focus_ring(self, widget, *, onscreen):
        if (widget is None or widget._deleted or widget.window() is not self.window()
                or not (widget is self or self.isAncestorOf(widget))):
            return None
        # A focus-chain sentinel can have a degenerate rect, and a fully
        # scrolled-out control has no outline to highlight.
        if widget.width() <= 1 or widget.height() <= 1:
            return None
        position = widget.mapTo(self, QPoint())
        clip = (self.rect().adjusted(-4, -4, 4, 4) if not onscreen and self._graphics_proxy is not None
                else self.rect())
        visible = widget.rect().translated(position).intersected(clip)
        clip_found = False
        for ancestor in widget._ancestors():
            if not ancestor._visible or (onscreen and ancestor.testAttribute(Qt.WA_DontShowOnScreen)):
                return None
            if ancestor is self:
                break
            if ancestor is not widget:
                rect = ancestor.rect().translated(ancestor.mapTo(self, QPoint()))
                visible = visible.intersected(rect)
                if ancestor._clips_focus_ring and not clip_found:
                    clip = clip.intersected(rect)
                    clip_found = True
        style = widget.style()
        if visible.isEmpty() or style is None:
            return None
        option = widget._focus_ring_option()
        if (not option.state & QStyle.State_HasFocus or
                not (option.state & QStyle.State_KeyboardFocusChange or widget._focus_ring_for_text_input)):
            return None
        path = style.focusRingPath(option, widget)
        if path.isEmpty():
            return None
        bounds = path.controlPointRect().toAlignedRect().translated(position).intersected(clip)
        if bounds.isEmpty():
            return None
        return _FocusRing(path, position, clip, bounds, style.focusRingColor(option))

    def _paintWindow(self, dirty):
        handle = self._platform_window
        if handle is None or self.testAttribute(Qt.WA_DontShowOnScreen):
            return
        ring = self._presented_focus_ring
        if self._focus_ring_pending or dirty.intersects(self._focus_ring_owner_rect):
            self._focus_ring_pending = False
            focus = self._kestrel_app._focus
            target = focus._focus_ring_target() if focus is not None and focus.window() is self else None
            self._focus_ring_owner_rect = (target.rect().translated(target.mapTo(self, QPoint()))
                                           if target is not None else QRect())
            previous = ring
            ring = self._focus_ring(target, onscreen=True)
            if ring != previous:
                if previous is not None:
                    dirty = dirty.united(previous.bounds)
                if ring is not None:
                    dirty = dirty.united(ring.bounds)
            self._presented_focus_ring = ring
        dirty = dirty.intersected(self.rect())
        if not dirty:
            return
        surface = handle.backingStore()
        canvas = surface.getCanvas()
        dpr = handle.devicePixelRatio()
        self._painting_window = True
        save = canvas.save()
        try:
            canvas.scale(dpr, dpr)
            self._draw_subtree(canvas, dirty, dpr, self.DrawWindowBackground | self.DrawChildren,
                               onscreen=True)
            if ring is not None:
                ring.paint(canvas, dirty)
            self._paint_drag_overlay(canvas, dirty)
        finally:
            canvas.restoreToCount(save)
            self._painting_window = False
            gl_composition = self.__dict__.pop("_gl_composition", ())
        if self._platform_window is handle and self._visible:
            if gl_composition:
                for widget in gl_composition:
                    if not widget._deleted:
                        widget.aboutToCompose.emit()
                if self._platform_window is not handle or not self._visible:
                    return
            handle.flush([_physical_rect(rect, dpr) for rect in dirty.rects()])
            for widget in gl_composition:
                if not widget._deleted:
                    widget.frameSwapped.emit()

    def _draw_subtree(self, canvas, damage, dpr, flags, *, onscreen, offset=None,
                      apply_effect=True, background=None):
        root = offset is None
        if self._deleted or (onscreen and (not self._visible or Qt.WA_DontShowOnScreen in self._attrs)):
            return
        if not root and self._hidden:
            return
        if background is None:
            background = bool(root and flags & self.DrawWindowBackground)
        effect = self._effect
        if apply_effect and effect is not None and effect.isEnabled():
            if not damage.intersects(self._effect_rect(self.rect())):
                return
            from kestrelui.gui.paintdevice import _SkiaCanvasDevice
            from .graphics.effects import _layer

            save = canvas.save()
            try:
                if offset is not None:
                    canvas.translate(*offset)
                _clip(canvas, damage)
                device = _SkiaCanvasDevice(canvas, self.width(), self.height())
                with QPainter(device) as painter:
                    def draw_source(source):
                        self._draw_subtree(source._canvas, QRegion(self.rect()), dpr, flags,
                                           onscreen=onscreen, apply_effect=False, background=background)
                    _layer(painter, effect, QRectF(self.rect()), draw_source)
            finally:
                canvas.restoreToCount(save)
            return
        damage = damage.intersected(self.rect())
        if not damage:
            return
        save = canvas.save()
        try:
            if offset is not None:
                canvas.translate(*offset)
            _clip(canvas, damage)
            self._paint_widget(canvas, damage, dpr, background, onscreen=onscreen)
            if flags & self.DrawChildren and not self._deleted:
                if self._child_clip_path is not None:
                    path = self._child_clip_path()
                    if path is not None:
                        canvas.clipPath(path._path, True)
                bounds = damage.boundingRect()
                left, top, width, height = bounds.getRect()
                right, bottom = left + width, top + height
                disjoint = damage.rectCount() > 1
                from .widget import QWidget

                window_bit = int(Qt.Window)
                for child in tuple(self._children):
                    if not isinstance(child, QWidget):
                        continue
                    geometry = child._geometry
                    extent = geometry if child._effect is None else child._effect_geometry(geometry)
                    x, y, width, height = extent._values
                    if (x >= right or y >= bottom or x + width <= left or y + height <= top
                            or width <= 0 or height <= 0
                            or child._deleted or type(child).parentWidget(child) is not self
                            or int(child._flags) & window_bit
                            or (disjoint and not damage.intersects(extent))):
                        continue
                    x, y = geometry.x(), geometry.y()
                    child._draw_subtree(canvas, damage.translated(-x, -y), dpr,
                                        flags, onscreen=onscreen, offset=(x, y))
        finally:
            canvas.restoreToCount(save)

    def _paint_widget(self, canvas, damage, dpr, background, *, onscreen):
        saved = canvas.save()
        previous = self._paint_canvas, self._paint_dpr, self._paint_painter
        try:
            if dpr != 1.0:
                canvas.scale(1 / dpr, 1 / dpr)
            self._paint_canvas, self._paint_dpr = canvas, dpr
            transparent = Qt.WA_TranslucentBackground in self._attrs
            if background and transparent:
                canvas.clear(skia.ColorTRANSPARENT)
            auto_fill = self._auto_fill and type(self).autoFillBackground(self)
            system_fill = background and not transparent and Qt.WA_NoSystemBackground not in self._attrs
            styled = False
            if self._qss_context is not None:
                from ._qss.render import draw_box
                from .widget import QWidget

                rule = self._qss_rule()
                mode = self._qss_background_mode
                if rule.box:
                    styled = True
                    draws_box = (mode != "attribute" or type(self) is QWidget
                                 or Qt.WA_StyledBackground in self._attrs)
                    if draws_box and background and onscreen and not transparent:
                        canvas.clear(skia.ColorTRANSPARENT)
                    fill_palette = auto_fill or (system_fill and not draws_box)
                    paint_box = draws_box and mode != "control"
                    if fill_palette or paint_box:
                        with QPainter(self) as painter:
                            if fill_palette:
                                role = self._background_role if auto_fill else QPalette.Window
                                painter.fillRect(self.rect(), type(self).palette(self).brush(role))
                            if paint_box:
                                draw_box(painter, self, rule, self.rect())
            if not styled and (system_fill or auto_fill or Qt.WA_StyledBackground in self._attrs):
                with QPainter(self) as painter:
                    if auto_fill:
                        painter.fillRect(self.rect(), type(self).palette(self).brush(self._background_role))
                    elif type(self).style(self) is None:
                        painter.fillRect(self.rect(), type(self).palette(self).brush(QPalette.Window))
                    else:
                        self._draw_style_background(painter)
            self._send(QPaintEvent(damage))
        finally:
            if self._paint_painter is not None:
                painter = self._paint_painter()
                if painter is not None and painter.device() is self:
                    painter.end()
            self._paint_canvas, self._paint_dpr, self._paint_painter = previous
            canvas.restoreToCount(saved)

    def _begin_paint(self):
        if self._paint_canvas is None:
            warn("QPainter can paint a QWidget only during its paintEvent", RuntimeWarning, stacklevel=3)
        return self._paint_canvas

    def _paint_parameters(self):
        return self._paint_dpr, self.size(), self._effective_font()

    def _painter_started(self, painter):
        from weakref import ref
        self._paint_painter = ref(painter)

    def paintEvent(self, event):
        """Paint the widget's damaged region."""

    def render(self, target, targetOffset=None, sourceRegion=None,
               flags=DrawWindowBackground | DrawChildren):
        """Paint this widget and its visible children onto an active target."""
        offset = QPoint() if targetOffset is None else QPoint(targetOffset)
        damage = QRegion(self.rect()) if not sourceRegion else _region((sourceRegion,), self.rect())
        self.ensurePolished()
        self._activate_layout()
        if isinstance(target, QPainter):
            self._render_to_painter(target, offset, damage, flags)
        else:
            with QPainter(target) as painter:
                self._render_to_painter(painter, offset, damage, flags)

    def _render_to_painter(self, painter, offset, damage, flags):
        canvas = painter._canvas
        if canvas is None or not damage or self._paint_canvas is canvas:
            return
        origin = damage.boundingRect().topLeft()
        save = canvas.save()
        try:
            canvas.translate(offset.x() - origin.x(), offset.y() - origin.y())
            self._draw_subtree(canvas, damage, painter._dpr, flags, onscreen=False)
            proxy = self._graphics_proxy
            focus = self._kestrel_app._focus if proxy is None else proxy._widget_focus
            target = focus._focus_ring_target() if focus is not None else None
            if flags & self.DrawChildren or target is self:
                ring = self._focus_ring(target, onscreen=False)
                if ring is not None:
                    ring.paint(canvas, damage if proxy is None else damage.united(ring.bounds))
            self._paint_drag_overlay(canvas, damage)
        finally:
            canvas.restoreToCount(save)

    def _paint_drag_overlay(self, canvas, damage):
        session = self._kestrel_app._drag_session
        if session is not None and self is session.window:
            session.paint(canvas, damage)

    def grab(self, rect=None):
        """Return a fresh capture at the widget's current device-pixel ratio."""
        rect = self.rect() if rect is None else QRect(rect)
        if rect.width() < 0:
            rect.setWidth(self.width() - rect.x())
        if rect.height() < 0:
            rect.setHeight(self.height() - rect.y())
        if rect.isEmpty():
            return QPixmap()
        dpr = self.devicePixelRatio()
        pixmap = QPixmap(ceil(rect.width() * dpr), ceil(rect.height() * dpr))
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.transparent)
        if self.rect().intersects(rect):
            self.render(pixmap, QPoint(max(0, -rect.x()), max(0, -rect.y())),
                        QRegion(rect), self.DrawWindowBackground | self.DrawChildren)
        return pixmap


def _snapshot_image(image, dpr):
    rgba = image.toarray(colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kUnpremul_AlphaType)
    return QImage._from_rgba(rgba, QImage.Format_ARGB32, dpr)
