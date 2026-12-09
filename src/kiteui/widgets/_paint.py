"""Damage collection, raster traversal, and widget capture."""

from enum import IntFlag
from math import ceil, floor
from warnings import warn

import skia

from kiteui.core import QEvent, QPoint, QRect, Qt
from kiteui.gui import QImage, QPainter, QPalette, QPixmap, QRegion
from kiteui.gui.events import QPaintEvent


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
    if region.rectCount() == 1:
        rect = region.boundingRect()
        canvas.clipRect(skia.Rect.MakeXYWH(rect.x(), rect.y(), rect.width(), rect.height()))
    else:
        canvas.clipPath(region._boundary(), False)


def _physical_rect(rect, dpr):
    x, y = floor(rect.x() * dpr), floor(rect.y() * dpr)
    right = ceil((rect.x() + rect.width()) * dpr)
    bottom = ceil((rect.y() + rect.height()) * dpr)
    return x, y, right - x, bottom - y


class _WidgetPaint:
    RenderFlag = RenderFlags = _RenderFlag
    DrawWindowBackground = _RenderFlag.DrawWindowBackground
    DrawChildren = _RenderFlag.DrawChildren
    IgnoreMask = _RenderFlag.IgnoreMask

    def _init_paint(self):
        self._dirty = QRegion()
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
            self.update()

    def update(self, *args):
        """Queue a repaint of the specified local damage, or the entire widget."""
        self._queue_damage(args)

    def _queue_damage(self, args, *, immediate=False):
        if not self.isVisible() or not self.updatesEnabled():
            return
        damage = _region(args, self.rect())
        widget = self
        while damage and not widget.isWindow():
            damage.translate(widget.x(), widget.y())
            widget = widget.parentWidget()
            damage = damage.intersected(widget.rect())
        if not damage:
            return
        widget._dirty = widget._dirty.united(damage)
        if immediate and not widget._painting_window:
            widget._deliver_paint()
        elif not widget._paint_posted:
            widget._paint_posted = True
            self._app.postEvent(widget, QEvent(QEvent.UpdateRequest))

    def repaint(self, *args):
        """Paint the requested region synchronously when possible."""
        self._queue_damage(args, immediate=True)

    def scroll(self, dx, dy, rect=None):
        """Invalidate the scrolled area."""
        self.update() if rect is None else self.update(rect)

    def _geometry_changed(self, old):
        if self._visible:
            if self.isWindow():
                self.update()
            else:
                self.parentWidget().update(old.united(self.geometry()))

    def _deliver_paint(self):
        if self._painting_window:
            return
        damage, self._dirty = self._dirty, QRegion()
        if damage and self._visible and self.updatesEnabled():
            self._paintWindow(damage)

    def _paintWindow(self, dirty):
        handle = self._platform_window
        if handle is None or self.testAttribute(Qt.WA_DontShowOnScreen):
            return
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
        finally:
            canvas.restoreToCount(save)
            self._painting_window = False
        if self.windowHandle() is handle and self._visible:
            handle.flush([_physical_rect(rect, dpr) for rect in dirty.rects()])

    def _draw_subtree(self, canvas, damage, dpr, flags, *, onscreen, root=True):
        if self._deleted or (onscreen and (not self._visible or Qt.WA_DontShowOnScreen in self._attrs)):
            return
        if not root and self._hidden:
            return
        damage = damage.intersected(self.rect())
        if not damage:
            return
        save = canvas.save()
        try:
            _clip(canvas, damage)
            self._paint_widget(canvas, damage, dpr, bool(root and flags & self.DrawWindowBackground))
            if flags & self.DrawChildren and not self._deleted:
                bounds = damage.boundingRect()
                left, top, width, height = bounds.getRect()
                right, bottom = left + width, top + height
                from .widget import QWidget

                window_bit = int(Qt.Window)
                for child in tuple(self._children):
                    if not isinstance(child, QWidget):
                        continue
                    x, y, width, height = child._geometry.getRect()
                    if (x >= right or y >= bottom or x + width <= left or y + height <= top
                            or child._deleted or child.parentWidget() is not self
                            or int(child._flags) & window_bit):
                        continue
                    child_save = canvas.save()
                    try:
                        canvas.translate(x, y)
                        child._draw_subtree(canvas, damage.translated(-x, -y), dpr,
                                            flags, onscreen=onscreen, root=False)
                    finally:
                        canvas.restoreToCount(child_save)
        finally:
            canvas.restoreToCount(save)

    def _paint_widget(self, canvas, damage, dpr, background):
        saved = canvas.save()
        previous = self._paint_canvas, self._paint_dpr, self._paint_painter
        try:
            if dpr != 1.0:
                canvas.scale(1 / dpr, 1 / dpr)
            self._paint_canvas, self._paint_dpr = canvas, dpr
            transparent = Qt.WA_TranslucentBackground in self._attrs
            if background and transparent:
                canvas.clear(skia.ColorTRANSPARENT)
            if ((background and not transparent and Qt.WA_NoSystemBackground not in self._attrs)
                    or self._auto_fill or Qt.WA_StyledBackground in self._attrs):
                with QPainter(self) as painter:
                    if self._auto_fill:
                        painter.fillRect(self.rect(), self.palette().brush(self.backgroundRole()))
                    elif self.style() is None:
                        painter.fillRect(self.rect(), self.palette().brush(QPalette.Window))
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
        return self._paint_dpr, self.size(), self.font()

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
        finally:
            canvas.restoreToCount(save)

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
