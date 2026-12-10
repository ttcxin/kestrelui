"""Skia-backed graphics effects shared by scene items and widgets."""

from enum import IntFlag

import skia

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QObject, QPointF, QRectF, Qt, Signal, pyqtProperty
from kestrelui.gui import QBrush, QColor, QPainter, QPixmap
from kestrelui.gui.paintdevice import _SkiaCanvasDevice

from .item import _enums


def _set_effect(owner, effect):
    old = owner._effect
    if old is effect:
        return
    previous = effect._owner if effect is not None else None
    if previous is not None:
        previous._effect_changed()
        previous._effect = None
        effect.sourceChanged(effect.SourceDetached)
    owner._effect_changed()
    owner._effect = effect
    if old is not None:
        old._owner = None
        old.sourceChanged(old.SourceDetached)
        old._destroy()
    if effect is not None:
        effect._owner = owner
        effect.sourceChanged(effect.SourceAttached)
    owner._effect_changed()


def _layer(painter, effect, rect, source):
    saved_source = effect._source
    effect._source = source, rect
    try:
        effect.draw(painter)
    finally:
        effect._source = saved_source


def _paint_layer(painter, paint, source):
    canvas = painter._canvas
    save = canvas.saveLayer(None, paint)
    # Isolate source clipping from the canvas that owns the layer.
    device = _SkiaCanvasDevice(canvas, canvas.imageInfo().width(), canvas.imageInfo().height())
    try:
        with QPainter(device) as target:
            target.setRenderHints(QPainter.TextAntialiasing, False)
            target.setRenderHints(painter.renderHints())
            source(target)
    finally:
        canvas.restoreToCount(save)


def _paint_with_opacity(painter, source):
    opacity = painter.opacity()
    if opacity == 1:
        source(painter)
    elif opacity:
        _paint_layer(painter, skia.Paint(Alphaf=opacity), source)


@_enums
class QGraphicsEffect(QObject):
    """Filter the rasterized source of an item or widget."""

    enabledChanged = Signal(bool)

    class ChangeFlag(IntFlag):
        """Identify changes to the attached source."""

        SourceAttached = 1
        SourceDetached = 2
        SourceBoundingRectChanged = 4
        SourceInvalidated = 8

    ChangeFlags = ChangeFlag

    def __init__(self, parent=None):
        super().__init__(parent)
        self._enabled_effect = True
        self._owner = self._source = None

    def _destroy(self):
        if self._owner is not None:
            owner, self._owner = self._owner, None
            owner._effect_changed()
            owner._effect = None
            owner._effect_changed()
            _virtual(self, "sourceChanged")(self.SourceDetached)
        super()._destroy()

    def isEnabled(self):
        """Return whether to apply the effect when painting."""
        return self._enabled_effect

    def setEnabled(self, enabled):
        """Enable or bypass the effect and invalidate its old and new bounds."""
        enabled = bool(enabled)
        if self._enabled_effect != enabled:
            type(self).updateBoundingRect(self)
            self._enabled_effect = enabled
            type(self).updateBoundingRect(self)
            _signal(self, "enabledChanged").emit(enabled)

    enabled = pyqtProperty(bool, isEnabled, setEnabled, notify=enabledChanged)

    def boundingRectFor(self, sourceRect):
        """Return the maximum local extent produced for the given source."""
        return QRectF(sourceRect)

    def sourceBoundingRect(self, system=Qt.LogicalCoordinates):
        """Return the source bounds in the current drawing coordinate system."""
        if self._source is not None:
            return QRectF(self._source[1])
        owner = self._owner
        if owner is None:
            return QRectF()
        return QRectF(_virtual(owner, "boundingRect")() if hasattr(type(owner), "boundingRect") else type(owner).rect(owner))

    def boundingRect(self):
        """Return the effect's current local output extent."""
        return _virtual(self, "boundingRectFor")(type(self).sourceBoundingRect(self))

    def updateBoundingRect(self):
        """Invalidate the output extent after a filter parameter changes."""
        if self._owner is not None:
            self._owner._effect_changed()

    def update(self):
        """Request repaint of the effect's output."""
        type(self).updateBoundingRect(self)

    def sourceChanged(self, flags):
        """Handle a change in source ownership, bounds, or content."""

    def drawSource(self, painter):
        """Draw the source with no filtering."""
        if self._source is not None:
            self._source[0](painter)

    def sourcePixmap(self, system=Qt.LogicalCoordinates, offset=None, mode=None):
        """Rasterize the source and optionally return its top-left through offset."""
        if self._source is None:
            return QPixmap()
        rect = type(self).sourceBoundingRect(self).toAlignedRect()
        image = QPixmap(rect.size())
        image.fill(Qt.transparent)
        if offset is not None:
            offset.setX(rect.x())
            offset.setY(rect.y())
        if not image.isNull():
            with QPainter(image) as painter:
                painter.translate(-rect.x(), -rect.y())
                type(self).drawSource(self, painter)
        return image

    def draw(self, painter):
        """Draw the effect, or override to implement a custom composite."""
        type(self).drawSource(self, painter)

    def _draw_layer(self, painter, paint, mask=None):
        def draw(target):
            type(self).drawSource(self, target)
            if mask is not None:
                target.setCompositionMode(QPainter.CompositionMode_DestinationIn)
                target.fillRect(type(self).sourceBoundingRect(self), mask)

        _paint_layer(painter, paint, draw)


@_enums
class QGraphicsBlurEffect(QGraphicsEffect):
    """Soften the source using a Gaussian image filter."""

    blurRadiusChanged = Signal(float)
    blurHintsChanged = Signal(object)

    class BlurHint(IntFlag):
        """Specify the preferred trade-off for a blur effect."""

        PerformanceHint = 0
        QualityHint = 1
        AnimationHint = 2

    BlurHints = BlurHint

    def __init__(self, parent=None):
        super().__init__(parent)
        self._radius = 5.
        self._hints = self.PerformanceHint

    def blurRadius(self):
        """Return the blur radius."""
        return self._radius

    def setBlurRadius(self, radius):
        """Change the blur radius and update the output extents."""
        radius = max(0., float(radius))
        if radius != self._radius:
            type(self).updateBoundingRect(self)
            self._radius = radius
            type(self).updateBoundingRect(self)
            _signal(self, "blurRadiusChanged").emit(radius)

    def blurHints(self):
        """Return the stored blur quality and animation hints."""
        return self._hints

    def setBlurHints(self, hints):
        """Set the blur quality and animation hints."""
        hints = self.BlurHint(hints)
        if hints != self._hints:
            self._hints = hints
            _signal(self, "blurHintsChanged").emit(hints)

    def boundingRectFor(self, sourceRect):
        """Expand the source by the Gaussian filter's output radius."""
        margin = self._radius * 1.5
        return QRectF(sourceRect).adjusted(-margin, -margin, margin, margin)

    def draw(self, painter):
        """Apply the blur, bypassing the layer when its radius is zero."""
        if self._radius:
            sigma = self._radius / 2
            self._draw_layer(painter, skia.Paint(ImageFilter=skia.ImageFilters.Blur(sigma, sigma)))
        else:
            type(self).drawSource(self, painter)


class QGraphicsDropShadowEffect(QGraphicsEffect):
    """Draw a blurred, offset copy of the source alpha beneath the source."""

    blurRadiusChanged = Signal(float)
    colorChanged = Signal(QColor)
    offsetChanged = Signal(QPointF)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._radius = 1.
        self._offset = QPointF(8, 8)
        self._color = QColor(63, 63, 63, 180)

    def blurRadius(self):
        """Return the shadow blur radius."""
        return self._radius

    def setBlurRadius(self, radius):
        """Set the amount of softening at the shadow edges."""
        radius = max(0., float(radius))
        if self._radius != radius:
            type(self).updateBoundingRect(self)
            self._radius = radius
            type(self).updateBoundingRect(self)
            _signal(self, "blurRadiusChanged").emit(radius)

    def color(self):
        """Return the shadow color."""
        return QColor(self._color)

    def setColor(self, color):
        """Change the color of the shadow."""
        color = QColor(color)
        if self._color != color:
            self._color = color
            type(self).update(self)
            _signal(self, "colorChanged").emit(QColor(color))

    def offset(self):
        """Return the shadow offset from the source."""
        return QPointF(self._offset)

    def setOffset(self, *args):
        """Set both offsets from a point, a pair, or a single shared distance."""
        if len(args) == 1 and isinstance(args[0], (int, float)):
            args *= 2
        offset = QPointF(*args)
        if offset != self._offset:
            type(self).updateBoundingRect(self)
            self._offset = offset
            type(self).updateBoundingRect(self)
            _signal(self, "offsetChanged").emit(QPointF(offset))

    def xOffset(self):
        """Return the horizontal shadow offset."""
        return self._offset.x()

    def yOffset(self):
        """Return the vertical shadow offset."""
        return self._offset.y()

    def setXOffset(self, dx):
        """Set the horizontal offset, preserving the vertical offset."""
        type(self).setOffset(self, dx, type(self).yOffset(self))

    def setYOffset(self, dy):
        """Set the vertical offset, preserving the horizontal offset."""
        type(self).setOffset(self, type(self).xOffset(self), dy)

    def boundingRectFor(self, sourceRect):
        """Return the union of the source and the offset shadow's extents."""
        margin = self._radius * 1.5
        shadow = QRectF(sourceRect).translated(self._offset).adjusted(-margin, -margin, margin, margin)
        return sourceRect.united(shadow)

    def draw(self, painter):
        """Composite the Skia shadow and the source."""
        sigma = self._radius / 2
        image_filter = skia.ImageFilters.DropShadow(type(self).xOffset(self), type(self).yOffset(self), sigma, sigma,
                                                  self._color.rgba())
        self._draw_layer(painter, skia.Paint(ImageFilter=image_filter))


class QGraphicsColorizeEffect(QGraphicsEffect):
    """Blend the source toward a specified hue while retaining luminance."""

    colorChanged = Signal(QColor)
    strengthChanged = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = QColor(0, 0, 192)
        self._strength = 1.

    def color(self):
        """Return the color applied by the filter."""
        return QColor(self._color)

    def setColor(self, color):
        """Change the filter's tint."""
        color = QColor(color)
        if self._color != color:
            self._color = color
            type(self).update(self)
            _signal(self, "colorChanged").emit(QColor(color))

    def strength(self):
        """Return the blend strength between zero and one."""
        return self._strength

    def setStrength(self, strength):
        """Set the fraction of the tint blended into the source."""
        strength = max(0., min(1., float(strength)))
        if strength != self._strength:
            self._strength = strength
            type(self).update(self)
            _signal(self, "strengthChanged").emit(strength)

    def draw(self, painter):
        """Apply a luminance-derived color matrix to the source."""
        if not self._strength:
            type(self).drawSource(self, painter)
            return
        matrix = []
        for row, tint in enumerate((self._color.redF(), self._color.greenF(), self._color.blueF())):
            values = [(1 - tint) * self._strength * amount for amount in (.2126, .7152, .0722)]
            values[row] += 1 - self._strength
            matrix.extend((*values, 0, tint * self._strength))
        matrix.extend((0, 0, 0, 1, 0))
        color_filter = skia.ColorFilters.Matrix(matrix)
        self._draw_layer(painter, skia.Paint(ColorFilter=color_filter))


class QGraphicsOpacityEffect(QGraphicsEffect):
    """Composite the whole source with a uniform opacity and optional alpha mask."""

    opacityChanged = Signal(float)
    opacityMaskChanged = Signal(QBrush)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._opacity = .7
        self._mask = QBrush()

    def opacity(self):
        """Return the layer opacity between zero and one."""
        return self._opacity

    def setOpacity(self, opacity):
        """Set the opacity used to composite the entire source."""
        opacity = max(0., min(1., float(opacity)))
        if self._opacity != opacity:
            self._opacity = opacity
            type(self).update(self)
            _signal(self, "opacityChanged").emit(opacity)

    def opacityMask(self):
        """Return a copy of the brush used as an alpha mask."""
        return QBrush(self._mask)

    def setOpacityMask(self, mask):
        """Set the mask applied in source coordinates."""
        mask = QBrush(mask)
        if self._mask != mask:
            self._mask = mask
            type(self).update(self)
            _signal(self, "opacityMaskChanged").emit(QBrush(mask))

    def draw(self, painter):
        """Composite once using the configured opacity and alpha mask."""
        mask = self._mask if self._mask.style() != Qt.NoBrush else None
        if self._opacity == 1 and mask is None:
            type(self).drawSource(self, painter)
        elif self._opacity:
            self._draw_layer(painter, skia.Paint(Alphaf=self._opacity), mask)
