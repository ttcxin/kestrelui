"""Fill brushes and Skia-backed gradient shaders."""

import copy
import math
from enum import IntEnum
from functools import lru_cache

import numpy as np
import skia

from kiteui.core import QPointF, Qt

from .color import QColor
from .image import QImage, QPixmap, _sampling
from .transform import QTransform


_GRADIENT_STYLES = (Qt.LinearGradientPattern, Qt.RadialGradientPattern, Qt.ConicalGradientPattern)
_TILE_MODES = (skia.TileMode.kClamp, skia.TileMode.kMirror, skia.TileMode.kRepeat)


def _point(args):
    return QPointF(args[0]) if len(args) == 1 else QPointF(*args)


class QGradient:
    """Shared gradient stops, spread and coordinate settings."""

    __slots__ = ("_stops", "_spread", "_coordinates")

    class Type(IntEnum):
        """Identify the shape of a gradient."""

        LinearGradient, RadialGradient, ConicalGradient, NoGradient = range(4)

    class Spread(IntEnum):
        """Control the colours beyond the gradient endpoints."""

        PadSpread, ReflectSpread, RepeatSpread = range(3)

    class CoordinateMode(IntEnum):
        """Select the coordinate space for gradient geometry."""

        LogicalMode, StretchToDeviceMode, ObjectBoundingMode, ObjectMode = range(4)

    LinearGradient, RadialGradient, ConicalGradient, NoGradient = Type
    PadSpread, ReflectSpread, RepeatSpread = Spread
    LogicalMode, StretchToDeviceMode, ObjectBoundingMode, ObjectMode = CoordinateMode
    _type = NoGradient

    def __init__(self):
        self._stops = ()
        self._spread = self.PadSpread
        self._coordinates = self.LogicalMode

    def type(self):
        """Return the gradient's geometry type."""
        return self._type

    def spread(self):
        """Return the current spread mode."""
        return self._spread

    def setSpread(self, mode):
        """Set the handling of positions beyond the endpoints."""
        self._spread = self.Spread(mode)

    def coordinateMode(self):
        """Return the coordinate mode."""
        return self._coordinates

    def setCoordinateMode(self, mode):
        """Set the coordinate space used by gradient points."""
        self._coordinates = self.CoordinateMode(mode)

    def stops(self):
        """Return sorted copies of the colour stops, using black to white by default."""
        return [(position, QColor(color)) for position, color in self._stops] or [
            (0., QColor(Qt.black)), (1., QColor(Qt.white))]

    def setStops(self, stops):
        """Replace the gradient stops with position and colour pairs."""
        accepted = {float(position): QColor(color) for position, color in stops if 0 <= position <= 1}
        self._stops = tuple(sorted(accepted.items()))

    def setColorAt(self, position, color):
        """Set or replace the colour stop at a position in the unit interval."""
        if 0 <= position <= 1:
            self.setStops((*self._stops, (position, color)))

    def _geometry(self):
        return ()

    def __eq__(self, other):
        if not isinstance(other, QGradient):
            return NotImplemented
        return (self.type(), self.spread(), self.coordinateMode(), self.stops(), self._geometry()) == (
            other.type(), other.spread(), other.coordinateMode(), other.stops(), other._geometry())

    def _shader(self, transform, bounds, device_bounds):
        if self._coordinates == self.StretchToDeviceMode and device_bounds is not None:
            bounds = device_bounds
        if self._coordinates != self.LogicalMode and bounds is not None:
            if not bounds.width() or not bounds.height():
                return None
            placement = QTransform().translate(bounds.x(), bounds.y()).scale(bounds.width(), bounds.height())
            if self._coordinates == self.ObjectMode:
                transform = placement * transform
            else:
                transform = transform * placement
        stops = self.stops()
        if stops[0][0] != 0:
            stops.insert(0, (0., stops[0][1]))
        if stops[-1][0] != 1:
            stops.append((1., stops[-1][1]))
        positions, colors = zip(*((position, color._skia()) for position, color in stops))
        return self._make_shader(list(colors), list(positions), _TILE_MODES[self._spread], transform)


class QLinearGradient(QGradient):
    """A gradient running between two points."""

    __slots__ = ("_start", "_end")
    _type = QGradient.LinearGradient

    def __init__(self, *args):
        super().__init__()
        if not args:
            self._start, self._end = QPointF(), QPointF(1, 1)
        elif len(args) == 2:
            self._start, self._end = map(QPointF, args)
        else:
            self._start, self._end = QPointF(*args[:2]), QPointF(*args[2:])

    def start(self):
        """Return the starting point."""
        return QPointF(self._start)

    def setStart(self, *args):
        """Set the starting point."""
        self._start = _point(args)

    def finalStop(self):
        """Return the ending point."""
        return QPointF(self._end)

    def setFinalStop(self, *args):
        """Set the ending point."""
        self._end = _point(args)

    def _geometry(self):
        return self._start, self._end

    def _make_shader(self, colors, positions, mode, transform):
        points = [skia.Point(p.x(), p.y()) for p in self._geometry()]
        return skia.GradientShader.MakeLinear(points, colors, positions, mode, 0, transform._skia())


class QRadialGradient(QGradient):
    """A gradient running from a focal point or circle to an outer circle."""

    __slots__ = ("_center", "_focal", "_radius", "_focal_radius")
    _type = QGradient.RadialGradient

    def __init__(self, *args):
        super().__init__()
        self._center = self._focal = QPointF()
        self._radius = 1.
        self._focal_radius = 0.
        if args:
            if hasattr(args[0], "x"):
                center, radius, *rest = args
                self._center, self._radius = QPointF(center), float(radius)
                self._focal = QPointF(rest[0]) if rest else QPointF(center)
                self._focal_radius = float(rest[1]) if len(rest) == 2 else 0.
            else:
                x, y, radius, *rest = args
                self._center, self._radius = QPointF(x, y), float(radius)
                self._focal = QPointF(*rest) if rest else QPointF(self._center)

    def center(self):
        """Return the center of the outer circle."""
        return QPointF(self._center)

    def setCenter(self, *args):
        """Set the center of the outer circle."""
        self._center = _point(args)

    def focalPoint(self):
        """Return the focal point."""
        return QPointF(self._focal)

    def setFocalPoint(self, *args):
        """Set the focal point."""
        self._focal = _point(args)

    def radius(self):
        """Return the outer circle radius."""
        return self._radius

    def setRadius(self, radius):
        """Set the outer circle radius."""
        self._radius = float(radius)

    centerRadius = radius
    setCenterRadius = setRadius

    def focalRadius(self):
        """Return the focal circle radius."""
        return self._focal_radius

    def setFocalRadius(self, radius):
        """Set the focal circle radius."""
        self._focal_radius = float(radius)

    def _geometry(self):
        return self._center, self._focal, self._radius, self._focal_radius

    def _make_shader(self, colors, positions, mode, transform):
        center = skia.Point(self._center.x(), self._center.y())
        radius = self._radius
        if radius <= 0:
            return skia.Shaders.Color(colors[-1])
        delta = self._focal - self._center
        if not delta and not self._focal_radius:
            return skia.GradientShader.MakeRadial(center, radius, colors, positions, mode, 0, transform._skia())
        distance = math.hypot(delta.x(), delta.y())
        focal = self._focal
        if not self._focal_radius and distance >= radius:
            focal = self._center + delta * (.999 * radius / distance)
        return skia.GradientShader.MakeTwoPointConical(
            skia.Point(focal.x(), focal.y()), self._focal_radius, center, radius,
            colors, positions, mode, 0, transform._skia())


class QConicalGradient(QGradient):
    """A full-turn gradient increasing counterclockwise from an angle."""

    __slots__ = ("_center", "_angle")
    _type = QGradient.ConicalGradient

    def __init__(self, *args):
        super().__init__()
        self._center = _point(args[:-1]) if args else QPointF()
        self._angle = float(args[-1]) if args else 0.

    def center(self):
        """Return the center of rotation."""
        return QPointF(self._center)

    def setCenter(self, *args):
        """Set the center of rotation."""
        self._center = _point(args)

    def angle(self):
        """Return the starting angle in degrees."""
        return self._angle

    def setAngle(self, angle):
        """Set the starting angle in degrees."""
        self._angle = float(angle)

    def _geometry(self):
        return self._center, self._angle

    def _make_shader(self, colors, positions, mode, transform):
        local = QTransform().translate(self._center.x(), self._center.y()).rotate(-self._angle).scale(1, -1)
        return skia.GradientShader.MakeSweep(0, 0, colors, positions, skia.TileMode.kClamp,
                                             0, 360, 0, (local * transform)._skia())


_BAYER = ((0, 2), (3, 1))
for _ in range(2):
    _BAYER = tuple(tuple(4 * value + offset for offset in offsets for value in line)
                   for offsets in ((0, 2), (3, 1)) for line in _BAYER)


@lru_cache(maxsize=128)
def _pattern_image(style, rgba, background):
    fg = QColor.fromRgba(rgba).getRgb()
    bg = (0, 0, 0, 0) if background is None else QColor.fromRgba(background).getRgb()
    threshold = (60, 56, 40, 32, 24, 8, 4)
    rows = []
    for y in range(8):
        row = []
        for x in range(8):
            if Qt.Dense1Pattern <= style <= Qt.Dense7Pattern:
                marked = _BAYER[y][x] < threshold[style - Qt.Dense1Pattern]
            else:
                marked = ((style in (Qt.HorPattern, Qt.CrossPattern) and y == 3)
                          or (style in (Qt.VerPattern, Qt.CrossPattern) and x == 3)
                          or (style in (Qt.BDiagPattern, Qt.DiagCrossPattern) and (x+y) % 8 == 0)
                          or (style in (Qt.FDiagPattern, Qt.DiagCrossPattern) and (x-y) % 8 == 0))
            row.append(fg if marked else bg)
        rows.append(row)
    return skia.Image.fromarray(np.array(rows, np.uint8), skia.kRGBA_8888_ColorType,
                                skia.kUnpremul_AlphaType, copy=True)


_BLACK = QColor(Qt.black)


class QBrush:
    """A fill consisting of a colour, pattern, gradient or texture."""

    __slots__ = ("_color", "_style", "_gradient", "_texture", "_transform", "__dict__")

    def __init__(self, value=None, style=None):
        if isinstance(value, QBrush):
            self._color, self._style = QColor(value._color), value._style
            self._gradient = copy.deepcopy(value._gradient)
            self._texture = value._texture
            self._transform = QTransform(value._transform)
            return
        self._color = QColor(value) if isinstance(value, QColor) else QColor(_BLACK)
        self._style = Qt.NoBrush
        self._gradient = self._texture = None
        self._transform = QTransform()
        if isinstance(value, QGradient):
            if value.type() != QGradient.NoGradient:
                self._gradient = copy.deepcopy(value)
                self._style = _GRADIENT_STYLES[value.type()]
        elif isinstance(value, (QPixmap, QImage)):
            self.setTexture(value)
        elif isinstance(value, Qt.BrushStyle):
            self.setStyle(value)
        elif value is not None:
            if not isinstance(value, QColor):
                self.setColor(value)
            if isinstance(style, (QPixmap, QImage)):
                self.setTexture(style)
            elif style is None:
                self._style = Qt.SolidPattern
            else:
                self.setStyle(style)

    def color(self):
        """Return a copy of the brush colour."""
        return QColor(self._color)

    def setColor(self, color):
        """Set the foreground colour of the brush."""
        self._color = QColor(color)

    def style(self):
        """Return the brush style."""
        return self._style

    def setStyle(self, style):
        """Set a solid, empty or patterned brush style."""
        style = Qt.BrushStyle(style)
        if style in _GRADIENT_STYLES or style == Qt.TexturePattern:
            return
        self._style = style
        self._gradient = self._texture = None

    def gradient(self):
        """Return a copy of the gradient, if present."""
        return copy.deepcopy(self._gradient)

    def setTextureImage(self, image):
        """Use a copy of an image as a repeating texture."""
        self._texture = QImage(image) if not image.isNull() else None
        self._gradient = None
        self._style = Qt.TexturePattern if self._texture is not None else Qt.NoBrush

    def setTexture(self, pixmap):
        """Use a pixmap as a repeating texture."""
        self.setTextureImage(pixmap.toImage() if isinstance(pixmap, QPixmap) else pixmap)

    def textureImage(self):
        """Return a copy of the texture image, if present."""
        return QImage(self._texture) if self._texture is not None else QImage()

    def texture(self):
        """Return a pixmap copy of the texture, if present."""
        return QPixmap.fromImage(self.textureImage())

    def transform(self):
        """Return a copy of the brush-local transform."""
        return QTransform(self._transform)

    def setTransform(self, transform):
        """Replace the brush-local transform."""
        self._transform = QTransform(transform)

    def isOpaque(self):
        """Return whether the brush fills all pixels with opaque colours."""
        if self._style == Qt.SolidPattern:
            return self._color.alpha() == 255
        if self._gradient is not None:
            return all(c.alpha() == 255 for _, c in self._gradient.stops())
        if self._texture is not None:
            return not self._texture.hasAlphaChannel() or bool(np.all(self._texture._rgba()[..., 3] == 255))
        return False

    def _shader(self, bounds, device_bounds, origin, sampling, background, adjustment=None):
        transform = self._transform if adjustment is None else self._transform * adjustment
        if origin.x() or origin.y():
            transform = transform * QTransform.fromTranslate(origin.x(), origin.y())
        if self._gradient is not None:
            return self._gradient._shader(transform, bounds, device_bounds)
        if self._texture is not None:
            image = self._texture._skia_image()
            ratio = self._texture.devicePixelRatio()
            if ratio != 1:
                transform = QTransform.fromScale(1/ratio, 1/ratio) * transform
        else:
            image = _pattern_image(self._style, self._color.rgba(), background)
            sampling = Qt.FastTransformation
        return image.makeShader(skia.TileMode.kRepeat, skia.TileMode.kRepeat,
                                _sampling(sampling), transform._skia())

    def __eq__(self, other):
        if not isinstance(other, QBrush):
            return NotImplemented
        if (self._style, self._color, self._gradient, self._transform) != (
                other._style, other._color, other._gradient, other._transform):
            return False
        if self._texture is other._texture:
            return True
        if self._texture is None or other._texture is None:
            return False
        return (self._texture.size() == other._texture.size()
                and self._texture.devicePixelRatio() == other._texture.devicePixelRatio()
                and np.array_equal(self._texture._rgba(), other._texture._rgba()))
