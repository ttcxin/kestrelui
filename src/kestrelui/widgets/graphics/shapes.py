"""Built-in Graphics View shapes, pixmaps, and simple text."""

from enum import IntEnum

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QLineF, QPointF, QRectF, Qt
from kestrelui.gui import (
    QBrush, QFont, QFontMetricsF, QPainter, QPainterPath, QPainterPathStroker,
    QPen, QPixmap, QPolygonF,
)

from ..style.kestrel._graphics import draw_selection
from .item import QGraphicsItem, _enums, _rect_path


_DEFAULT_PEN, _DEFAULT_BRUSH = QPen(), QBrush()


def _parent_arg(args, parent):
    if args and (isinstance(args[-1], QGraphicsItem) or args[-1] is None):
        return args[:-1], args[-1]
    return args, parent


def _stroke(path, pen):
    stroker = QPainterPathStroker(pen)
    stroker.setDashPattern(Qt.SolidLine)
    return stroker.createStroke(path)


def _selection(item, painter, option):
    if type(item).isSelected(item):
        draw_selection(painter, option, _virtual(item, "boundingRect")())


class QAbstractGraphicsShapeItem(QGraphicsItem):
    """Base for items with a pen and fill brush."""

    def __init__(self, parent=None):
        # These defaults are read-only internally. Setters replace them with
        # copies and the public getters always return copies.
        self._pen = _DEFAULT_PEN
        self._brush = _DEFAULT_BRUSH
        self._shape_cache = None
        self._local_bounds = None
        super().__init__(parent)

    def pen(self):
        """Return a copy of the item's stroke pen."""
        return QPen(self._pen)

    def setPen(self, pen):
        """Replace the stroke pen and recalculate the painted bounds."""
        pen = QPen(pen)
        if pen != self._pen:
            type(self).prepareGeometryChange(self)
            self._pen = pen

    def brush(self):
        """Return a copy of the item's fill brush."""
        return QBrush(self._brush)

    def setBrush(self, brush):
        """Replace the fill brush."""
        brush = QBrush(brush)
        if brush != self._brush:
            self._brush = brush
            type(self).update(self)

    def prepareGeometryChange(self):
        """Discard cached shape geometry before changing the item."""
        self._shape_cache = self._local_bounds = None
        super().prepareGeometryChange()

    def _path(self):
        return QPainterPath()

    def shape(self):
        """Return the fill and the continuous outline of the item's path."""
        if self._shape_cache is None:
            path = self._path()
            if self._pen.style() != Qt.NoPen and not path.isEmpty():
                path = path.united(_stroke(path, self._pen))
            self._shape_cache = path
        return QPainterPath(self._shape_cache)

    def _bounds(self):
        if self._local_bounds is None:
            self._local_bounds = _virtual(self, "shape")().controlPointRect()
        return self._local_bounds

    def boundingRect(self):
        """Return bounds containing the fill and stroke."""
        return QRectF(self._bounds())

    def opaqueArea(self):
        """Return the filled interior when the brush is known opaque."""
        return self._path() if self._brush.isOpaque() else QPainterPath()

    def paint(self, painter, option, widget=None):
        """Draw the item's path and its selection outline."""
        painter.setPen(self._pen)
        painter.setBrush(self._brush)
        painter.drawPath(self._path())
        _selection(self, painter, option)


class _RectGeometry:
    """Share the rectangle overloads between rect and ellipse items."""

    def __init__(self, *args, parent=None):
        args, parent = _parent_arg(args, parent)
        self._rect = QRectF(*args)
        super().__init__(parent)

    def rect(self):
        """Return the rectangle before the stroke is applied."""
        return QRectF(self._rect)

    def setRect(self, *args):
        """Replace the rectangle using a QRectF or four coordinates."""
        rect = QRectF(*args)
        if rect != self._rect:
            self.prepareGeometryChange()
            self._rect = rect


class QGraphicsRectItem(_RectGeometry, QAbstractGraphicsShapeItem):
    """Paint and hit-test a rectangle."""

    Type = 3

    def _bounds(self):
        if self._local_bounds is None:
            half = self._pen.widthF() / 2 if self._pen.style() != Qt.NoPen else 0.
            x, y, width, height = self._rect.getRect()
            if width < 0 or height < 0:
                x, y, width, height = self._rect.normalized().getRect()
            left, top = x - half, y - half
            self._local_bounds = QRectF._from_values(
                (left, top, x + width + half - left, y + height + half - top)
            )
        return self._local_bounds

    def contains(self, point):
        """Test a local point against the rectangle and its stroke."""
        if self._rect.contains(point):
            return True
        return self._bounds().contains(point) and super().contains(point)

    def _path(self):
        return _rect_path(self._rect.normalized())

    def paint(self, painter, option, widget=None):
        """Paint the rectangle using its fill and stroke."""
        shared = getattr(option, "_rectangle_painter", None)
        if shared is not None and shared.draw_default(painter, self):
            return
        painter.setPen(self._pen)
        painter.setBrush(self._brush)
        painter.drawRect(self._rect)
        if self._selected or self._parent_item is not None:
            _selection(self, painter, option)


class QGraphicsEllipseItem(_RectGeometry, QAbstractGraphicsShapeItem):
    """Paint an ellipse or a pie sector within a rectangle."""

    Type = 4

    def __init__(self, *args, parent=None):
        self._start, self._span = 0, 360 * 16
        super().__init__(*args, parent=parent)

    def startAngle(self):
        """Return the start angle in sixteenths of a degree."""
        return self._start

    def setStartAngle(self, angle):
        """Set the counterclockwise start angle in sixteenths of a degree."""
        if angle != self._start:
            type(self).prepareGeometryChange(self)
            self._start = int(angle)

    def spanAngle(self):
        """Return the angle traversed in sixteenths of a degree."""
        return self._span

    def setSpanAngle(self, angle):
        """Set how far the sector extends in sixteenths of a degree."""
        if angle != self._span:
            type(self).prepareGeometryChange(self)
            self._span = int(angle)

    def _path(self):
        path = QPainterPath()
        if abs(self._span) >= 5760:
            path.addEllipse(self._rect)
        elif self._span:
            path.moveTo(self._rect.center())
            path.arcTo(self._rect, self._start / 16, self._span / 16)
            path.closeSubpath()
        return path


class QGraphicsLineItem(QGraphicsItem):
    """Paint a line and use its stroke as its hit shape."""

    Type = 6

    def __init__(self, *args, parent=None):
        args, parent = _parent_arg(args, parent)
        self._line = QLineF(*args)
        self._pen = QPen()
        self._shape_cache = None
        super().__init__(parent)

    def line(self):
        """Return the local line segment."""
        return QLineF(self._line)

    def setLine(self, *args):
        """Replace the line from a segment or four endpoint coordinates."""
        line = QLineF(*args)
        if line != self._line:
            type(self).prepareGeometryChange(self)
            self._line = line
            self._shape_cache = None

    def pen(self):
        """Return a copy of the line's stroke pen."""
        return QPen(self._pen)

    def setPen(self, pen):
        """Replace the stroke pen."""
        pen = QPen(pen)
        if pen != self._pen:
            type(self).prepareGeometryChange(self)
            self._pen = pen
            self._shape_cache = None

    def shape(self):
        """Return the stroked line's local hit path."""
        if self._shape_cache is None:
            path = QPainterPath(self._line.p1())
            path.lineTo(self._line.p2())
            self._shape_cache = _stroke(path, self._pen) if self._pen.style() != Qt.NoPen else path
        return QPainterPath(self._shape_cache)

    def boundingRect(self):
        """Return local bounds of the line including its stroke."""
        return _virtual(self, "shape")().controlPointRect()

    def paint(self, painter, option, widget=None):
        """Draw the line and any active selection outline."""
        painter.setPen(self._pen)
        painter.drawLine(self._line)
        _selection(self, painter, option)


class QGraphicsPathItem(QAbstractGraphicsShapeItem):
    """Paint an arbitrary QPainterPath."""

    Type = 2

    def __init__(self, *args, parent=None):
        args, parent = _parent_arg(args, parent)
        self._item_path = QPainterPath(*args)
        super().__init__(parent)

    def path(self):
        """Return a copy of the local path."""
        return QPainterPath(self._item_path)

    def setPath(self, path):
        """Replace the local path."""
        if path != self._item_path:
            type(self).prepareGeometryChange(self)
            self._item_path = QPainterPath(path)

    def _path(self):
        return self._item_path


class QGraphicsPolygonItem(QAbstractGraphicsShapeItem):
    """Paint a closed polygon with an adjustable fill rule."""

    Type = 5

    def __init__(self, *args, parent=None):
        args, parent = _parent_arg(args, parent)
        self._polygon = QPolygonF(*args)
        self._fill_rule = Qt.OddEvenFill
        super().__init__(parent)

    def polygon(self):
        """Return the vertices in local coordinates."""
        return QPolygonF(self._polygon)

    def setPolygon(self, polygon):
        """Replace the local vertices."""
        type(self).prepareGeometryChange(self)
        self._polygon = QPolygonF(polygon)

    def fillRule(self):
        """Return how overlapping polygon edges determine the interior."""
        return self._fill_rule

    def setFillRule(self, rule):
        """Set the polygon's interior fill rule."""
        if rule != self._fill_rule:
            type(self).prepareGeometryChange(self)
            self._fill_rule = Qt.FillRule(rule)

    def _path(self):
        path = QPainterPath()
        path.setFillRule(self._fill_rule)
        path.addPolygon(self._polygon)
        path.closeSubpath()
        return path


@_enums
class QGraphicsPixmapItem(QGraphicsItem):
    """Display a pixmap at an offset in item coordinates."""

    Type = 7

    class ShapeMode(IntEnum):
        """Choose how transparent pixels affect the item's shape."""

        MaskShape, BoundingRectShape, HeuristicMaskShape = range(3)

    def __init__(self, *args, parent=None):
        args, parent = _parent_arg(args, parent)
        self._pixmap = QPixmap(*args)
        self._offset = QPointF()
        self._shape_mode = self.MaskShape
        self._transformation_mode = Qt.FastTransformation
        self._mask_path = None
        super().__init__(parent)

    def pixmap(self):
        """Return a copy of the displayed pixmap."""
        return QPixmap(self._pixmap)

    def setPixmap(self, pixmap):
        """Replace the pixmap and its geometry."""
        type(self).prepareGeometryChange(self)
        self._pixmap = QPixmap(pixmap)
        self._mask_path = None

    def offset(self):
        """Return the local position of the pixmap's top left."""
        return QPointF(self._offset)

    def setOffset(self, *args):
        """Move the pixmap within the item's local coordinate system."""
        offset = QPointF(*args)
        if offset != self._offset:
            type(self).prepareGeometryChange(self)
            self._offset = offset
            self._mask_path = None

    def transformationMode(self):
        """Return the pixmap sampling preference."""
        return self._transformation_mode

    def setTransformationMode(self, mode):
        """Choose fast nearest-neighbor or smooth resampling."""
        self._transformation_mode = Qt.TransformationMode(mode)
        type(self).update(self)

    def shapeMode(self):
        """Return how the pixmap is hit-tested."""
        return self._shape_mode

    def setShapeMode(self, mode):
        """Choose whether transparent pixels count as part of the shape."""
        self._shape_mode = self.ShapeMode(mode)

    def boundingRect(self):
        """Return the pixmap's device-independent local rectangle."""
        dpr = type(self._pixmap).devicePixelRatio(self._pixmap)
        return QRectF(self._offset.x(), self._offset.y(), type(self._pixmap).width(self._pixmap) / dpr,
                      type(self._pixmap).height(self._pixmap) / dpr)

    def _alpha_shape(self, threshold):
        path = QPainterPath()
        image = self._pixmap.toImage()
        dpr = self._pixmap.devicePixelRatio()
        x0, y0 = self._offset.x(), self._offset.y()
        for y in range(image.height()):
            start = None
            for x in range(image.width() + 1):
                inside = x < image.width() and image.pixelColor(x, y).alpha() >= threshold
                if inside and start is None:
                    start = x
                elif not inside and start is not None:
                    path.addRect(x0 + start / dpr, y0 + y / dpr, (x - start) / dpr, 1 / dpr)
                    start = None
        return path

    def shape(self):
        """Return the rectangle or alpha-derived hit shape."""
        if self._shape_mode == self.BoundingRectShape or not self._pixmap.hasAlphaChannel():
            return super().shape()
        if self._mask_path is None:
            self._mask_path = self._alpha_shape(1)
        return QPainterPath(self._mask_path)

    def opaqueArea(self):
        """Return fully opaque pixels as a path."""
        return self._alpha_shape(255) if self._pixmap.hasAlphaChannel() else super().shape()

    def paint(self, painter, option, widget=None):
        """Draw the pixmap using the item's resampling preference."""
        painter.setRenderHint(QPainter.SmoothPixmapTransform,
                              self._transformation_mode == Qt.SmoothTransformation)
        painter.drawPixmap(self._offset, self._pixmap)
        _selection(self, painter, option)


class QGraphicsSimpleTextItem(QAbstractGraphicsShapeItem):
    """Draw plain text using one font, pen and brush."""

    Type = 9

    def __init__(self, *args, parent=None):
        args, parent = _parent_arg(args, parent)
        self._text = str(args[0]) if args else ""
        self._font = QFont()
        super().__init__(parent)
        self._pen, self._brush = QPen(Qt.NoPen), QBrush(Qt.black)

    def text(self):
        """Return the plain text displayed by the item."""
        return self._text

    def setText(self, text):
        """Replace the plain text."""
        if text != self._text:
            type(self).prepareGeometryChange(self)
            self._text = str(text)

    def font(self):
        """Return a copy of the text font."""
        return QFont(self._font)

    def setFont(self, font):
        """Set the text font, updating geometry and painting."""
        type(self).prepareGeometryChange(self)
        self._font = QFont(font)

    def _path(self):
        metrics = QFontMetricsF(self._font)
        lines = self._text.split("\n")
        return _rect_path(QRectF(0, 0, max(map(metrics.horizontalAdvance, lines), default=0),
                                 metrics.lineSpacing() * len(lines)))

    def paint(self, painter, option, widget=None):
        """Draw selectable plain text with one font and color."""
        painter.setFont(self._font)
        painter.setPen(self._brush.color() if self._pen.style() == Qt.NoPen else self._pen)
        metrics = QFontMetricsF(self._font)
        for i, line in enumerate(self._text.split("\n")):
            painter.drawText(QPointF(0, metrics.ascent() + i * metrics.lineSpacing()), line)
        _selection(self, painter, option)

    def opaqueArea(self):
        """Return an empty path because glyphs do not fill their bounds."""
        return QPainterPath()
