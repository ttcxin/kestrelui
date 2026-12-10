"""Stateful drawing into raster paint devices."""

import copy
import math
from dataclasses import dataclass, field
from enum import IntEnum, IntFlag
from functools import lru_cache

import skia

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QLine, QLineF, QPoint, QPointF, QRect, QRectF, Qt

from ._geometry import _POINTS, _RECTS, _fill_type, _from_rect, _rect, _rounded, _sk_rect, _xy
from .brush import QBrush
from .color import QColor
from .font import QFont, QFontInfo
from .fontmetrics import QFontMetrics, _box, _box_rect, _vertical_offset
from .image import _sampling
from .paintdevice import QPaintDevice, _SkiaCanvasDevice
from .paintengine import QPaintEngineState, QTextItem
from .text.layout import TextLayout
from .path import QPainterPath
from .pen import QPen
from .region import QRegion
from .statictext import QStaticText
from .textoption import QTextOption
from .transform import QTransform


class _RenderHint(IntFlag):
    """Optional raster rendering features."""

    Antialiasing = 0x01
    TextAntialiasing = 0x02
    SmoothPixmapTransform = 0x04
    HighQualityAntialiasing = 0x08
    NonCosmeticDefaultPen = 0x10
    LosslessImageRendering = 0x40
    Qt4CompatiblePainting = 32


class _CompositionMode(IntEnum):
    """Porter-Duff compositing and colour blend operations."""

    CompositionMode_SourceOver = 0
    CompositionMode_DestinationOver = 1
    CompositionMode_Clear = 2
    CompositionMode_Source = 3
    CompositionMode_Destination = 4
    CompositionMode_SourceIn = 5
    CompositionMode_DestinationIn = 6
    CompositionMode_SourceOut = 7
    CompositionMode_DestinationOut = 8
    CompositionMode_SourceAtop = 9
    CompositionMode_DestinationAtop = 10
    CompositionMode_Xor = 11
    CompositionMode_Plus = 12
    CompositionMode_Multiply = 13
    CompositionMode_Screen = 14
    CompositionMode_Overlay = 15
    CompositionMode_Darken = 16
    CompositionMode_Lighten = 17
    CompositionMode_ColorDodge = 18
    CompositionMode_ColorBurn = 19
    CompositionMode_HardLight = 20
    CompositionMode_SoftLight = 21
    CompositionMode_Difference = 22
    CompositionMode_Exclusion = 23
    RasterOp_ClearDestination = 35
    RasterOp_NotDestination = 37
    RasterOp_NotSource = 30
    RasterOp_NotSourceAndDestination = 31
    RasterOp_NotSourceAndNotDestination = 27
    RasterOp_NotSourceOrDestination = 33
    RasterOp_NotSourceOrNotDestination = 28
    RasterOp_NotSourceXorDestination = 29
    RasterOp_SetDestination = 36
    RasterOp_SourceAndDestination = 25
    RasterOp_SourceAndNotDestination = 32
    RasterOp_SourceOrDestination = 24
    RasterOp_SourceOrNotDestination = 34
    RasterOp_SourceXorDestination = 26


_BLEND = tuple(getattr(skia.BlendMode, "k" + name) for name in (
    "SrcOver", "DstOver", "Clear", "Src", "Dst", "SrcIn", "DstIn", "SrcOut", "DstOut",
    "SrcATop", "DstATop", "Xor", "Plus", "Multiply", "Screen", "Overlay", "Darken",
    "Lighten", "ColorDodge", "ColorBurn", "HardLight", "SoftLight", "Difference", "Exclusion",
))


# These default values are read-only. State setters replace them and public
# accessors return independent values, including after save and restore.
_DEFAULT_PEN = QPen()
_DEFAULT_FONT = QFont()
_DEFAULT_BRUSH = QBrush()
_DEFAULT_BACKGROUND = QBrush(Qt.white)
_ZERO_ORIGIN = QPointF()
_IDENTITY = QTransform()
_EMPTY_VIEW = QRect()
_AA_HINTS = int(_RenderHint.Antialiasing | _RenderHint.HighQualityAntialiasing)


@lru_cache(maxsize=256)
def _solid_paint(color, antialias, blend, opacity):
    paint = skia.Paint(Color=color, AntiAlias=antialias, BlendMode=blend)
    if opacity != 1.:
        paint.setAlphaf(((color >> 24) / 255) * opacity)
    return paint


@dataclass(slots=True)
class _PainterState:
    pen: QPen = field(default_factory=lambda: _DEFAULT_PEN)
    font: QFont = field(default_factory=lambda: _DEFAULT_FONT)
    brush: QBrush = field(default_factory=lambda: _DEFAULT_BRUSH)
    background: QBrush = field(default_factory=lambda: _DEFAULT_BACKGROUND)
    background_mode: Qt.BGMode = Qt.TransparentMode
    origin: QPointF = field(default_factory=lambda: _ZERO_ORIGIN)
    opacity: float = 1.
    hints: _RenderHint = _RenderHint.TextAntialiasing
    blend: _CompositionMode = _CompositionMode.CompositionMode_SourceOver
    world: QTransform = field(default_factory=lambda: _IDENTITY)
    world_enabled: bool = False
    viewport: QRect = field(default_factory=lambda: _EMPTY_VIEW)
    window: QRect = field(default_factory=lambda: _EMPTY_VIEW)
    view_enabled: bool = False
    clip: skia.Path | None = None
    clipping: bool = False
    direction: Qt.LayoutDirection = Qt.LayoutDirectionAuto

    def __copy__(self):
        # Public setters replace these members, so a shallow snapshot suffices.
        return _PainterState(self.pen, self.font, self.brush, self.background, self.background_mode,
                             self.origin, self.opacity, self.hints, self.blend, self.world, self.world_enabled,
                             self.viewport, self.window, self.view_enabled, self.clip, self.clipping, self.direction)


def _from_sk_matrix(matrix):
    a, d, g, b, e, h, c, f, i = matrix.get9()
    return QTransform(a, b, c, d, e, f, g, h, i)


def _line_coords(args):
    if len(args) == 1:
        line = args[0]
        return line.x1(), line.y1(), line.x2(), line.y2()
    if len(args) == 2:
        a, b = args
        return a.x(), a.y(), b.x(), b.y()
    return args


def _take(items, count=None):
    return list(items) if count is None else list(items)[:max(0, count)]


@dataclass(slots=True)
class _PixmapFragment:
    """Target center, source rectangle and transform for one pixmap fragment."""

    x: float = 0
    y: float = 0
    sourceLeft: float = 0
    sourceTop: float = 0
    width: float = 0
    height: float = 0
    scaleX: float = 1
    scaleY: float = 1
    rotation: float = 0
    opacity: float = 1

    @staticmethod
    def create(pos, sourceRect, scaleX=1., scaleY=1., rotation=0., opacity=1.):
        """Build a fragment from its center, source rectangle and optional transform."""
        return _PixmapFragment(pos.x(), pos.y(), *sourceRect.getRect(), scaleX, scaleY, rotation, opacity)


class QPainter:
    """Draw with a saved pen, brush, transform, clip and composition state."""

    __slots__ = ("_device", "_canvas", "_state", "_stack", "_dpr", "_base_matrix",
                 "_base_save", "_matrix", "_identity_matrix", "_stroke_cache", "_fill_cache", "_custom_engine",
                 "_recording_picture", "__weakref__")

    RenderHint = RenderHints = _RenderHint
    CompositionMode = _CompositionMode
    PixmapFragment = _PixmapFragment
    locals().update(RenderHint.__members__)

    def __init__(self, device=None):
        self._device = self._canvas = self._custom_engine = None
        self._stack = []
        self._dpr = 1.
        self._base_matrix = self._matrix = skia.Matrix.I()
        self._base_save = 0
        self._identity_matrix = True
        self._recording_picture = False
        self._stroke_cache = None
        self._fill_cache = {}
        if device is None or not self.begin(device):
            self._state = _PainterState()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.end()

    def __del__(self):
        if getattr(self, "_canvas", None) is not None:
            self.end()

    def begin(self, device):
        """Activate this painter on an available raster paint device."""
        if self.isActive() or device is None or type(device).paintingActive(device):
            return False
        paint_engine = _virtual(device, "paintEngine") if isinstance(device, QPaintDevice) else None
        if paint_engine is not None and getattr(paint_engine, "__func__", None) is not QPaintDevice.paintEngine:
            engine = paint_engine()
            if engine is None or engine.isActive():
                return False
            previous = engine.paintDevice()
            engine.setPaintDevice(device)
            try:
                started = engine.begin(device)
            except BaseException:
                engine.setPaintDevice(previous)
                raise
            if not started:
                engine.setPaintDevice(previous)
                return False
            self._custom_engine = engine
            engine._painter = self
            engine.setActive(True)
            canvas = skia.Canvas()
        else:
            canvas = device._begin_paint()
        if canvas is None:
            device._end_paint()
            return False
        self._canvas, self._device = canvas, device
        self._base_matrix = canvas.getTotalMatrix()
        self._base_save = canvas.save()
        parameters = getattr(device, "_paint_parameters", None)
        if parameters is None:
            self._dpr = type(device).devicePixelRatio(device)
            width = math.ceil(type(device).width(device) / self._dpr)
            height = math.ceil(type(device).height(device) / self._dpr)
            self._state = _PainterState(viewport=QRect(0, 0, width, height),
                                        window=QRect(0, 0, width, height))
        else:
            self._dpr, size, font = parameters()
            rect = QRect._from_values((0, 0, size.width(), size.height()))
            self._state = _PainterState(font=font, viewport=rect, window=rect)
            device._painter_started(self)
        self._stack.clear()
        self._invalidate_paints()
        self._matrix = self._base_matrix
        if self._dpr != 1.:
            self._matrix = skia.Matrix.Concat(self._base_matrix, skia.Matrix.Scale(self._dpr, self._dpr))
            canvas.setMatrix(self._matrix)
        self._identity_matrix = self._matrix.isIdentity()
        self._recording_picture = getattr(device, "_records_transformed_strokes", False)
        device._painting = True
        engine = getattr(device, "_engine", None)
        if engine is not None:
            engine._painter = self
        return True

    def end(self):
        """Finish drawing and release the current device."""
        if not self.isActive():
            return False
        self._canvas.restoreToCount(self._base_save)
        device = self._device
        self._canvas = self._device = None
        self._stack.clear()
        engine, self._custom_engine = self._custom_engine, None
        try:
            if engine is not None:
                return bool(engine.end())
            device._end_paint()
            return True
        finally:
            if engine is not None:
                engine._painter = None
                engine.setActive(False)
            native_engine = getattr(device, "_engine", None)
            if native_engine is not None:
                native_engine._painter = None
            device._painting = False

    def isActive(self):
        """Return whether this painter currently has a device."""
        return self._canvas is not None


    def layoutDirection(self):
        """Return the layout direction used for painter text."""
        return self._state.direction

    def setLayoutDirection(self, direction):
        """Choose the base direction used in text drawing."""
        self._state.direction = Qt.LayoutDirection(direction)

    def beginNativePainting(self):
        """Flush pending raster drawing before entering a native paint section."""
        if self._canvas is not None:
            context = self._canvas.recordingContext()
            if context is not None and hasattr(context, "flush"):
                context.flush()

    def endNativePainting(self):
        """Reapply the painter transform and clip after native painting."""
        if self._canvas is not None:
            self._update_matrix()
            self._update_clip()

    def paintEngine(self):
        """Return the engine currently targeted by this painter."""
        if self._device is None:
            return None
        engine = self._device.paintEngine()
        engine._painter = self
        return engine

    def device(self):
        """Return the current paint device, if any."""
        return self._device

    def save(self):
        """Push the current painter settings onto the state stack."""
        if self.isActive():
            self._stack.append(copy.copy(self._state))

    def restore(self):
        """Pop and restore the most recently saved painter settings."""
        if self._stack:
            old, self._state = self._state, self._stack.pop()
            self._invalidate_paints()
            state = self._state
            if (old.world is not state.world or old.world_enabled != state.world_enabled
                    or old.view_enabled != state.view_enabled or old.window is not state.window
                    or old.viewport is not state.viewport):
                self._update_matrix()
            if old.clip is not state.clip or old.clipping != state.clipping:
                self._update_clip()

    def _invalidate_paints(self):
        self._stroke_cache = None
        self._fill_cache.clear()

    def setPen(self, pen):
        """Set a stroke pen from a pen, pen style or colour."""
        self._state.pen = QPen(pen)
        self._stroke_cache = None

    def pen(self):
        """Return a copy of the current pen."""
        return QPen(self._state.pen)

    def setBrush(self, brush):
        """Set a fill brush from a brush, brush style or colour."""
        self._state.brush = QBrush(brush)

    def brush(self):
        """Return a copy of the current fill brush."""
        return QBrush(self._state.brush)

    def setBackground(self, brush):
        """Set the background brush used for erasing and opaque patterns."""
        self._state.background = QBrush(brush)
        self._stroke_cache = None

    def background(self):
        """Return a copy of the background brush."""
        return QBrush(self._state.background)

    def setBackgroundMode(self, mode):
        """Set the background mode for patterned and dashed drawing."""
        self._state.background_mode = Qt.BGMode(mode)
        self._stroke_cache = None

    def backgroundMode(self):
        """Return the current background mode."""
        return self._state.background_mode

    def setBrushOrigin(self, *args):
        """Set the origin for repeated brush patterns."""
        self._state.origin = QPointF(*_xy(args))

    def brushOrigin(self):
        """Return the current brush origin rounded to integer coordinates."""
        return self._state.origin.toPoint()

    def setOpacity(self, opacity):
        """Set the painter opacity between zero and one."""
        self._state.opacity = max(0., min(1., opacity))
        self._invalidate_paints()

    def opacity(self):
        """Return the current painter opacity."""
        return self._state.opacity

    def setRenderHint(self, hint, on=True):
        """Enable or disable a render hint."""
        self.setRenderHints(hint, on)

    def setRenderHints(self, hints, on=True):
        """Enable or disable all supplied render hints."""
        if on:
            self._state.hints |= self.RenderHints(hints)
        else:
            self._state.hints &= ~self.RenderHints(hints)
        self._invalidate_paints()

    def renderHints(self):
        """Return the currently enabled render hints."""
        return self._state.hints

    def testRenderHint(self, hint):
        """Return whether the supplied hint flags are enabled."""
        return self._state.hints & hint == hint

    def setCompositionMode(self, mode):
        """Set the blend mode used for subsequent drawing."""
        mode = self.CompositionMode(mode)
        if mode >= len(_BLEND):
            raise ValueError("raster operations are unavailable for this painter")
        self._state.blend = mode
        self._invalidate_paints()

    def compositionMode(self):
        """Return the current composition mode."""
        return self._state.blend

    def worldTransform(self):
        """Return a copy of the painter's world transform."""
        return QTransform(self._state.world)

    transform = worldTransform

    def setWorldTransform(self, transform, combine=False):
        """Replace the world transform or prepend the supplied transform."""
        self._state.world = transform * self._state.world if combine else QTransform(transform)
        self._state.world_enabled = True
        self._update_matrix()

    setTransform = setWorldTransform

    def setWorldMatrixEnabled(self, enabled):
        """Enable or disable the world transform."""
        self._state.world_enabled = bool(enabled)
        self._update_matrix()

    def worldMatrixEnabled(self):
        """Return whether the world transform is enabled."""
        return self._state.world_enabled

    def resetTransform(self):
        """Reset the world and viewport transforms."""
        self._state.world = QTransform()
        self._state.world_enabled = self._state.view_enabled = False
        if self.isActive():
            w, h = math.ceil(self._device.width()/self._dpr), math.ceil(self._device.height()/self._dpr)
            self._state.window = QRect(0, 0, w, h)
            self._state.viewport = QRect(0, 0, w, h)
        self._update_matrix()

    def translate(self, *args):
        """Prepend a translation to the painter transform."""
        self.setWorldTransform(QTransform.fromTranslate(*_xy(args)), True)

    def scale(self, sx, sy):
        """Prepend a scaling to the painter transform."""
        self.setWorldTransform(QTransform.fromScale(sx, sy), True)

    def rotate(self, degrees):
        """Prepend a clockwise rotation in degrees."""
        self.setWorldTransform(QTransform().rotate(degrees), True)

    def shear(self, sh, sv):
        """Prepend a shear to the painter transform."""
        self.setWorldTransform(QTransform().shear(sh, sv), True)

    def setViewport(self, *args):
        """Set the output rectangle in device logical coordinates."""
        self._state.viewport = QRect(_rect(args))
        self._state.view_enabled = True
        self._update_matrix()

    def viewport(self):
        """Return the viewport rectangle."""
        return QRect(self._state.viewport)

    def setWindow(self, *args):
        """Set the logical rectangle mapped to the viewport."""
        self._state.window = QRect(_rect(args))
        self._state.view_enabled = True
        self._update_matrix()

    def window(self):
        """Return the logical window rectangle."""
        return QRect(self._state.window)

    def setViewTransformEnabled(self, enabled):
        """Enable or disable the window-to-viewport mapping."""
        self._state.view_enabled = bool(enabled)
        self._update_matrix()

    def viewTransformEnabled(self):
        """Return whether the window-to-viewport mapping is enabled."""
        return self._state.view_enabled

    def combinedTransform(self):
        """Return the world and window-to-viewport transforms combined."""
        state = self._state
        result = QTransform(state.world) if state.world_enabled else QTransform()
        window, viewport = state.window, state.viewport
        if state.view_enabled and window.width() and window.height():
            result *= (QTransform().translate(viewport.x(), viewport.y())
                       .scale(viewport.width()/window.width(), viewport.height()/window.height())
                       .translate(-window.x(), -window.y()))
        return result

    def deviceTransform(self):
        """Return the transformation from current coordinates to physical pixels."""
        return _from_sk_matrix(self._matrix)

    def _update_matrix(self):
        if self.isActive():
            matrix = self.combinedTransform()._skia()
            matrix.postScale(self._dpr, self._dpr)
            self._matrix = skia.Matrix.Concat(self._base_matrix, matrix)
            self._identity_matrix = self._matrix.isIdentity()
            self._canvas.setMatrix(self._matrix)

    def _update_clip(self):
        if not self.isActive():
            return
        canvas, state = self._canvas, self._state
        canvas.restoreToCount(self._base_save)
        canvas.save()
        if state.clipping and state.clip is not None:
            canvas.resetMatrix()
            canvas.clipPath(state.clip, False)
        canvas.setMatrix(self._matrix)

    def _set_clip(self, path, operation):
        if not self.isActive():
            return
        state = self._state
        if operation == Qt.NoClip:
            state.clip, state.clipping = None, False
        else:
            path = skia.Path(path)
            path.transform(self._matrix)
            if operation == Qt.IntersectClip and state.clipping and state.clip is not None:
                path = skia.Op(state.clip, path, skia.PathOp.kIntersect_PathOp)
            state.clip, state.clipping = path, True
        self._update_clip()

    def setClipRect(self, *args, operation=Qt.ReplaceClip):
        """Set, intersect or clear clipping using a rectangle."""
        if len(args) in (2, 5):
            args, operation = args[:-1], args[-1]
        self._set_clip(skia.Path.Rect(_sk_rect(_rect(args))), operation)

    def setClipRegion(self, region, operation=Qt.ReplaceClip):
        """Set, intersect or clear clipping using a region."""
        self._set_clip(region._boundary(), operation)

    def setClipPath(self, path, operation=Qt.ReplaceClip):
        """Set, intersect or clear clipping using a path."""
        self._set_clip(path._path, operation)

    def setClipping(self, enabled):
        """Enable or disable the stored clip."""
        self._state.clipping = bool(enabled) and self._state.clip is not None
        self._update_clip()

    def hasClipping(self):
        """Return whether painter clipping is enabled."""
        return self._state.clipping

    def clipPath(self):
        """Return the current clip expressed in logical coordinates."""
        if not self.hasClipping():
            return QPainterPath()
        inverse = skia.Matrix()
        if not self._matrix.invert(inverse):
            return QPainterPath()
        clip = skia.Path(self._state.clip)
        clip.transform(inverse)
        return QPainterPath._from_path(clip)

    def clipRegion(self):
        """Return an integer pixel region for the logical clip."""
        return QRegion._from_path(self.clipPath()._path)

    def clipBoundingRect(self):
        """Return the logical bounds of the currently enabled clip."""
        return self.clipPath().boundingRect()

    def _is_aa(self):
        return bool(int(self._state.hints) & _AA_HINTS)

    def _sampling_mode(self):
        return Qt.SmoothTransformation if self._state.hints & self.SmoothPixmapTransform else Qt.FastTransformation

    def _configure_paint(self, paint, color, shader=None):
        paint.setAntiAlias(self._is_aa())
        paint.setBlendMode(_BLEND[self._state.blend])
        if shader is None:
            paint.setColor(color)
            paint.setAlphaf(((color >> 24) / 255) * self._state.opacity)
        else:
            paint.setShader(shader)
            paint.setAlphaf(self._state.opacity)
        return paint

    def _solid_fill_paint(self, color):
        paint = self._fill_cache.get(color)
        if paint is None:
            if len(self._fill_cache) >= 64:
                self._fill_cache.clear()
            paint = _solid_paint(color, self._is_aa(), _BLEND[self._state.blend], self._state.opacity)
            self._fill_cache[color] = paint
        return paint

    def _brush_paint(self, brush, bounds, paint=None, adjustment=None):
        if brush._style == Qt.NoBrush:
            return None
        color = brush._color._skia()
        if brush._style == Qt.SolidPattern and paint is None:
            return self._solid_fill_paint(color)
        shader = None
        if brush._style != Qt.SolidPattern:
            state = self._state
            background = (state.background._color._skia() if state.background_mode == Qt.OpaqueMode
                          and state.background._style == Qt.SolidPattern else None)
            device_bounds = QRectF(0, 0, type(self._device).width(self._device)/self._dpr, type(self._device).height(self._device)/self._dpr)
            shader = brush._shader(bounds, device_bounds, state.origin,
                                   self._sampling_mode(), background, adjustment)
            if shader is None:
                return None
        return self._configure_paint(paint if paint is not None else skia.Paint(), color, shader)

    def _pen_paint(self, bounds=None, pen=None, adjustment=None):
        if pen is None:
            pen = self._state.pen
            cache = pen._brush._style == Qt.SolidPattern
            if cache and self._stroke_cache is not None:
                return self._stroke_cache
        else:
            cache = False
        if pen._style == Qt.NoPen or pen._brush._style == Qt.NoBrush:
            return None
        paint = self._brush_paint(pen._brush, bounds, pen._paint(), adjustment)
        if self._recording_picture and paint is not None and self._recorded_hairline(pen):
            paint.setStrokeWidth(0)
        if cache:
            self._stroke_cache = paint
        return paint

    @staticmethod
    def _recorded_hairline(pen):
        # A Skia hairline keeps its device width when the picture is replayed
        # at an arbitrary scale.
        return pen.isCosmetic() and pen._width <= 1 and not pen._dashes

    def _stroke_offset(self, pen):
        if self._is_aa() or (self._recording_picture and self._recorded_hairline(pen)):
            return 0.
        width = pen._width or 1.
        if not pen.isCosmetic() and not self._identity_matrix:
            width *= self._matrix.getMaxScale()
        nearest = round(width)
        return .5 if nearest % 2 and abs(width-nearest) <= 1e-5 else 0.

    def _draw_stroke(self, path, bounds, pen=None):
        current = self._state.pen if pen is None else pen
        if current._style == Qt.NoPen:
            return
        cosmetic = current.isCosmetic() and not self._identity_matrix
        offset = self._stroke_offset(current)
        adjustment = self.deviceTransform() if cosmetic and current._brush._style != Qt.SolidPattern else None
        paint = self._pen_paint(bounds, pen, adjustment)
        if paint is None:
            return
        if cosmetic:
            path = skia.Path(path)
            path.transform(self._matrix)
            matrix = skia.Matrix.Translate(offset, offset)
        elif offset:
            matrix = skia.Matrix.Concat(skia.Matrix.Translate(offset, offset), self._matrix)
        else:
            matrix = None
        if matrix is not None:
            self._canvas.setMatrix(matrix)
        try:
            if current._dashes and self._state.background_mode == Qt.OpaqueMode:
                backing = current._paint(dashed=False)
                backing = self._brush_paint(self._state.background, bounds, backing, adjustment)
                if backing is not None:
                    self._canvas.drawPath(path, backing)
            self._canvas.drawPath(path, paint)
        finally:
            if matrix is not None:
                self._canvas.setMatrix(self._matrix)

    def _draw_shape(self, path, bounds):
        if self.isActive():
            paint = self._brush_paint(self._state.brush, bounds)
            if paint is not None:
                self._canvas.drawPath(path, paint)
            self._draw_stroke(path, bounds)

    def drawPoint(self, *args):
        """Draw one point at the given position."""
        if self.isActive():
            x, y = _xy(args)
            self._draw_points([(x, y)])

    def drawPoints(self, points, pointCount=None):
        """Draw a sequence of points."""
        if self.isActive():
            self._draw_points([(p.x(), p.y()) for p in _take(points, pointCount)])

    def _draw_points(self, points):
        if not points:
            return
        pen = self._state.pen
        cosmetic = pen.isCosmetic() and not self._identity_matrix
        xs, ys = zip(*points)
        bounds = QRectF(min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys))
        adjustment = self.deviceTransform() if cosmetic and pen._brush._style != Qt.SolidPattern else None
        paint = self._pen_paint(bounds, adjustment=adjustment)
        if paint is None:
            return
        offset = self._stroke_offset(pen)
        canvas = self._canvas
        if cosmetic:
            points = [(p.x(), p.y()) for p in self._matrix.mapPoints(points)]
            canvas.resetMatrix()
        elif offset and not self._identity_matrix:
            canvas.setMatrix(skia.Matrix.Concat(skia.Matrix.Translate(offset, offset), self._matrix))
            offset = 0.
        try:
            canvas.drawPoints(skia.Canvas.kPoints_PointMode,
                              [skia.Point(x+offset, y+offset) for x, y in points], paint)
        finally:
            canvas.setMatrix(self._matrix)

    def drawLine(self, *args):
        """Stroke a line, two endpoints or four coordinates."""
        if not self.isActive() or self._state.pen._style == Qt.NoPen:
            return
        x1, y1, x2, y2 = _line_coords(args)
        pen = self._state.pen
        if x1 == x2 and y1 == y2:
            if pen._cap != Qt.FlatCap:
                self.drawPoint(x1, y1)
            return
        if self._identity_matrix and pen._brush._style == Qt.SolidPattern and not pen._dashes:
            paint = self._pen_paint()
            offset = self._stroke_offset(pen)
            self._canvas.drawLine(x1+offset, y1+offset, x2+offset, y2+offset, paint)
            return
        path = skia.Path.Line((x1, y1), (x2, y2))
        self._draw_stroke(path, _from_rect(path.getBounds()))

    def drawLines(self, lines, lineCount=None):
        """Stroke a sequence of lines, or consume points in pairs."""
        lines = list(lines)
        if not lines:
            return
        if isinstance(lines[0], _POINTS):
            pairs = len(lines)//2 if lineCount is None else min(len(lines)//2, lineCount)
            for i in range(pairs):
                self.drawLine(lines[i*2], lines[i*2+1])
        else:
            for line in _take(lines, lineCount):
                self.drawLine(line)

    def drawRect(self, *args):
        """Draw the filled and stroked rectangle given by bounds."""
        rect = _rect(args)
        if not rect.isEmpty():
            self._draw_shape(skia.Path.Rect(_sk_rect(rect)), rect)

    def drawRects(self, rects, rectCount=None):
        """Draw a sequence of rectangles."""
        for rect in _take(rects, rectCount):
            self.drawRect(rect)

    def drawRoundedRect(self, *args, mode=Qt.AbsoluteSize):
        """Draw a rounded rectangle with absolute or percentage radii."""
        if len(args) in (4, 7):
            args, mode = args[:-1], args[-1]
        rect, rx, ry = _rect(args[:-2]), *args[-2:]
        if not rect.isEmpty():
            rx, ry = _rounded(rect, rx, ry, mode)
            path = skia.Path()
            path.addRoundRect(_sk_rect(rect), rx, ry)
            self._draw_shape(path, rect)

    def drawEllipse(self, *args):
        """Draw an ellipse from its bounds or from its center and radii."""
        if len(args) == 3:
            center, rx, ry = args
            rect = QRectF(center.x()-rx, center.y()-ry, 2*rx, 2*ry)
        else:
            rect = _rect(args)
        if self.isActive() and not rect.isEmpty():
            oval = _sk_rect(rect)
            paint = self._brush_paint(self._state.brush, rect)
            if paint is not None:
                self._canvas.drawOval(oval, paint)
            self._draw_stroke(skia.Path.Oval(oval), rect)

    def _draw_arc(self, args, kind):
        if not self.isActive():
            return
        rect, start, sweep = QRectF(_rect(args[:-2])), args[-2]/16, args[-1]/16
        if rect.isEmpty() or not sweep:
            return
        if abs(sweep) >= 360 and kind != "arc":
            self.drawEllipse(rect)
            return
        path = QPainterPath()
        if kind == "pie":
            path.moveTo(rect.center())
        else:
            path.arcMoveTo(rect, start)
        path.arcTo(rect, start, sweep)
        if kind == "arc":
            self._draw_stroke(path._path, path.boundingRect())
        else:
            path.closeSubpath()
            self.drawPath(path)

    def drawArc(self, *args):
        """Stroke an elliptic arc with angles in sixteenths of a degree."""
        self._draw_arc(args, "arc")

    def drawChord(self, *args):
        """Draw a filled and stroked arc closed by a chord."""
        self._draw_arc(args, "chord")

    def drawPie(self, *args):
        """Draw a filled and stroked elliptic sector."""
        self._draw_arc(args, "pie")

    def _draw_polygon(self, points, fill_rule, count, closed):
        if not self.isActive():
            return
        points = [skia.Point(p.x(), p.y()) for p in _take(points, count)]
        if len(points) < 2:
            return
        path = skia.Path.Polygon(points, closed, _fill_type(fill_rule))
        bounds = _from_rect(path.getBounds())
        if closed:
            self._draw_shape(path, bounds)
        else:
            self._draw_stroke(path, bounds)

    def drawPolygon(self, points, *args, fillRule=Qt.OddEvenFill):
        """Draw a closed polygon with the given fill rule."""
        count = None
        if args:
            if isinstance(args[0], Qt.FillRule):
                fillRule = args[0]
            else:
                count = args[0]
                if len(args) > 1:
                    fillRule = args[1]
        self._draw_polygon(points, fillRule, count, True)

    def drawPolyline(self, points, pointCount=None):
        """Stroke an open chain of line segments."""
        self._draw_polygon(points, Qt.OddEvenFill, pointCount, False)

    def drawConvexPolygon(self, points, pointCount=None, *vertices):
        """Draw a convex polygon from a sequence, counted buffer, or individual points."""
        if isinstance(points, _POINTS):
            points = (points, *vertices) if pointCount is None else (points, pointCount, *vertices)
            pointCount = None
        elif vertices:
            raise TypeError("expected individual points or a point sequence with an optional count")
        self._draw_polygon(points, Qt.WindingFill, pointCount, True)

    def drawPath(self, path):
        """Fill and stroke a painter path with the current brush and pen."""
        self._draw_shape(path._path, path.boundingRect())

    def fillPath(self, path, brush):
        """Fill a path using the supplied brush."""
        if self.isActive():
            paint = self._brush_paint(QBrush(brush), path.boundingRect())
            if paint is not None:
                self._canvas.drawPath(path._path, paint)

    def strokePath(self, path, pen):
        """Stroke a path using the supplied pen."""
        if self.isActive():
            self._draw_stroke(path._path, path.boundingRect(), QPen(pen))

    def fillRect(self, *args):
        """Fill a rectangle with a brush, style or colour."""
        if not self.isActive():
            return
        color = args[-1]
        if len(args) == 5:
            x, y, w, h = args[:4]
            if w <= 0 or h <= 0:
                return
            sk_rect = skia.Rect.MakeXYWH(x, y, w, h)
            rect = None
        else:
            rect = args[0]
            if rect.isEmpty():
                return
            sk_rect = _sk_rect(rect)
        if isinstance(color, QColor):
            paint = self._solid_fill_paint(color._skia())
        elif isinstance(color, Qt.GlobalColor):
            paint = self._solid_fill_paint(QColor(color)._skia())
        else:
            brush = color if isinstance(color, QBrush) else QBrush(color)
            paint = self._brush_paint(brush, rect if rect is not None else _from_rect(sk_rect))
        if paint is not None:
            self._canvas.drawRect(sk_rect, paint)

    def eraseRect(self, *args):
        """Fill a rectangle using the painter's background brush."""
        self.fillRect(*args, self._state.background)

    def _image_paint(self):
        return self._configure_paint(skia.Paint(), 0xFFFFFFFF)

    def _draw_image(self, target, image, source=None):
        if not self.isActive() or type(image).isNull(image):
            return
        src = QRectF(type(image).rect(image)) if source is None else QRectF(source)
        if src.width() < 0:
            src.setWidth(type(image).width(image) - src.x())
        if src.height() < 0:
            src.setHeight(type(image).height(image) - src.y())
        if isinstance(target, _POINTS):
            ratio = type(image).devicePixelRatio(image)
            target = QRectF(target.x(), target.y(), src.width()/ratio, src.height()/ratio)
        if not src.isEmpty() and not target.isEmpty():
            if self._custom_engine is not None:
                from .image import QPixmap

                pixmap = image if isinstance(image, QPixmap) else QPixmap.fromImage(image)
                self._custom_engine.updateState(QPaintEngineState(self))
                self._custom_engine.drawPixmap(QRectF(target), pixmap, src)
                return
            raster = image._skia_image()
            self._canvas.drawImageRect(raster, _sk_rect(src), _sk_rect(target),
                                       _sampling(self._sampling_mode()), self._image_paint())

    def _image_args(self, args):
        first = args[0]
        if isinstance(first, (*_POINTS, *_RECTS)):
            return first, args[1], args[2] if len(args) > 2 and isinstance(args[2], _RECTS) else None
        if len(args) >= 5 and hasattr(args[4], "_skia_image"):
            target, image = QRectF(*args[:4]), args[4]
            src = QRectF(*args[5:9]) if len(args) >= 9 else None
        else:
            target, image = QPointF(*args[:2]), args[2]
            sx, sy, sw, sh = (*args[3:7], *(0, 0, -1, -1)[len(args[3:7]):])
            src = QRectF(sx, sy, sw, sh)
        return target, image, src

    def drawImage(self, *args):
        """Draw an image at a point or scale a source rectangle to a target."""
        self._draw_image(*self._image_args(args))

    def drawPixmap(self, *args):
        """Draw a pixmap at a point or scale a source rectangle to a target."""
        self._draw_image(*self._image_args(args))

    def drawPixmapFragments(self, fragments, pixmap, hints=0):
        """Draw fragments of a pixmap with independent transforms and opacity."""
        if not self.isActive():
            return
        for fragment in fragments:
            self.save()
            try:
                self.translate(fragment.x, fragment.y)
                self.rotate(fragment.rotation)
                self.scale(fragment.scaleX, fragment.scaleY)
                self.setOpacity(self.opacity() * fragment.opacity)
                width, height = fragment.width, fragment.height
                source = QRectF(fragment.sourceLeft, fragment.sourceTop, width, height)
                self.drawPixmap(QRectF(-width / 2, -height / 2, width, height), pixmap, source)
            finally:
                self.restore()

    def drawTiledPixmap(self, *args):
        """Fill a rectangle with a repeated pixmap at an optional source offset."""
        if not self.isActive():
            return
        if isinstance(args[0], _RECTS):
            rect, pixmap, *rest = args
            sx, sy = _xy(rest) if rest else (0, 0)
        else:
            rect, pixmap = QRectF(*args[:4]), args[4]
            sx, sy = (*args[5:], *(0, 0)[len(args[5:]):])
        if rect.isEmpty() or pixmap.isNull():
            return
        ratio = pixmap.devicePixelRatio()
        matrix = QTransform().translate(rect.x()-sx/ratio, rect.y()-sy/ratio).scale(1/ratio, 1/ratio)
        tile = skia.TileMode.kRepeat
        shader = pixmap._skia_image().makeShader(tile, tile, _sampling(self._sampling_mode()), matrix._skia())
        paint = self._configure_paint(skia.Paint(), 0xFFFFFFFF, shader)
        self._canvas.drawRect(_sk_rect(rect), paint)

    def drawPicture(self, *args):
        """Draw a recorded picture with its origin at the supplied point."""
        if not self.isActive():
            return
        if len(args) == 2:
            point, picture = args
            x, y = point.x(), point.y()
        else:
            x, y, picture = args
        self.save()
        try:
            self.translate(x, y)
            picture.play(self)
        finally:
            self.restore()

    def drawGlyphRun(self, position, glyphRun):
        """Draw resolved glyphs at the origin plus each stored position."""
        state = self._state
        if not self.isActive() or state.pen._style == Qt.NoPen:
            return
        blob = glyphRun._blob()
        if blob is None:
            return
        paint = self._configure_paint(skia.Paint(), state.pen.color().rgba())
        paint.setAntiAlias(True)
        x, y = position.x(), position.y()
        self._canvas.drawTextBlob(blob, x, y, paint)
        if glyphRun.overline() or glyphRun.underline() or glyphRun.strikeOut():
            from dataclasses import replace

            spec = replace(glyphRun._font._spec, underline=glyphRun.underline(),
                           strikeout=glyphRun.strikeOut(), overline=glyphRun.overline())
            bounds = glyphRun.boundingRect()
            if not bounds.isEmpty():
                TextLayout._draw_decorations(self._canvas, spec, glyphRun._font._metrics(),
                                             paint, x + bounds.x(), y + glyphRun._positions[0].y(),
                                             bounds.width())

    def drawText(self, *args, boundingRect=None):
        """Draw plain text at a point baseline or in an aligned rectangle.

        Rectangle overloads return the occupied bounds. A supplied output
        rectangle is also updated in place.
        """
        if len(args) == 2 and isinstance(args[0], _POINTS):
            point, text = args
            x, baseline = point.x(), point.y()
        elif len(args) == 3 and not isinstance(args[0], _RECTS):
            x, baseline, text = args
        else:
            rect, flags, text, option, out = self._text_rect_args(args, boundingRect)
            box = self._paint_text_rect(rect, flags, text, option)
            bounds = _box_rect(rect, flags, box, isinstance(rect, QRect))
            if out is not None:
                value = _box_rect(rect, flags, box, isinstance(out, QRect))
                out.setRect(*value.getRect())
            return bounds
        box = _box(text, self._state.font, None, Qt.TextSingleLine, point=True)
        self._draw_text_box(box, x, baseline - box.ascent)

    def _paint_text_rect(self, rect, flags, text, option=None):
        if option is None and not flags & (Qt.TextForceLeftToRight | Qt.TextForceRightToLeft):
            if self._state.direction == Qt.RightToLeft:
                flags |= Qt.TextForceRightToLeft
            elif self._state.direction == Qt.LeftToRight:
                flags |= Qt.TextForceLeftToRight
        box = _box(text, self._state.font, max(0., rect.width()), flags, option=option)
        flags = int(flags)
        if not flags & int(Qt.TextDontPrint):
            y = rect.y() + _vertical_offset(rect.height(), box.height, flags)
            clip = None if flags & int(Qt.TextDontClip) else (0., rect.y() - y, rect.width(), rect.height())
            self._draw_text_box(box, rect.x(), y, clip)
        return box

    @staticmethod
    def _text_rect_args(args, out=None):
        option = None
        if 2 <= len(args) <= 4 and isinstance(args[0], _RECTS):
            rect, second, *rest = args
            if isinstance(second, str):
                text = second
                if len(rest) > 1 or rest and not isinstance(rest[0], QTextOption):
                    raise TypeError("drawText expects a QTextOption after the text")
                option = rest[0] if rest else QTextOption()
                flags = int(option.alignment())
            else:
                if not rest:
                    raise TypeError("drawText expects text after the flags")
                flags, text = int(second), rest[0]
                if len(rest) == 2:
                    out = rest[1]
        elif 6 <= len(args) <= 7:
            rect_type = QRect if all(isinstance(value, int) for value in args[:4]) else QRectF
            rect, flags, text = rect_type(*args[:4]), int(args[4]), args[5]
            if len(args) == 7:
                out = args[6]
        else:
            raise TypeError("expected a rectangle, text flags and text, or a rectangle, text and QTextOption")
        if out is not None and not isinstance(out, _RECTS):
            raise TypeError("boundingRect output must be a QRect or QRectF")
        return rect, flags, text, option, out

    def _text_blend_mode(self):
        return _BLEND[self._state.blend]

    def _draw_text_box(self, box, x, y, clip=None):
        state = self._state
        if self._canvas is not None and state.pen._style != Qt.NoPen:
            if self._custom_engine is not None:
                self._custom_engine.updateState(QPaintEngineState(self))
                spec = state.font._spec()
                decoration = ((QTextItem.Overline if spec.overline else 0)
                              | (QTextItem.Underline if spec.underline else 0)
                              | (QTextItem.StrikeOut if spec.strikeout else 0))
                for line in box.layout._data.lines:
                    info = line.info
                    flags = decoration | (QTextItem.RightToLeft if info.is_rtl else 0)
                    item = QTextItem(box.layout.text[info.start:info.end], state.font,
                                     info.width, info.ascent, info.descent, flags)
                    self._custom_engine.drawTextItem(QPointF(x + info.x, y + info.baseline), item)
                return
            box.layout.draw(
                self._canvas, x, y, state.pen._brush._color._skia(), clip=clip,
                opacity=state.opacity, blend_mode=_BLEND[state.blend], underlines=box.underlines,
            )

    def setFont(self, font):
        """Set the current font from a copy of the supplied request."""
        if not isinstance(font, QFont):
            raise TypeError("setFont expects a QFont")
        self._state.font = QFont(font)

    def font(self):
        """Return a copy of the current font request."""
        return QFont(self._state.font)

    def fontMetrics(self):
        """Return integer metrics for the current font."""
        return QFontMetrics(self._state.font)

    def fontInfo(self):
        """Return the resolved typeface and size for the current font."""
        return QFontInfo(self._state.font)

    def boundingRect(self, *args):
        """Return the occupied rectangle for plain text with the given arguments."""
        rect, flags, text, option, _ = self._text_rect_args(args)
        box = _box(text, self._state.font, max(0., rect.width()), flags, option=option)
        return _box_rect(rect, flags, box, isinstance(rect, QRect))

    def drawStaticText(self, *args):
        """Draw prepared text at a point or at the supplied x and y coordinates."""
        if len(args) not in (2, 3) or not isinstance(args[-1], QStaticText):
            raise TypeError("drawStaticText expects a position and QStaticText")
        x, y = _xy(args[:-1])
        self._draw_text_box(args[-1]._prepared(self._state.font), x, y)


for _mode in _CompositionMode:
    setattr(QPainter, _mode.name, _mode)
