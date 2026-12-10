"""Widget and Graphics View adapters for static SVG documents."""

from kestrelui.core import QRectF, QSize
from kestrelui.gui.painter import QPainter
from kestrelui.gui.svg import QSvgRenderer

from .graphics import QGraphicsItem, QGraphicsObject
from .style import QStyle
from .style.kestrel._graphics import draw_selection
from .widget import QWidget


class QSvgWidget(QWidget):
    """Display an SVG document in a QWidget."""

    def __init__(self, source=None, parent=None):
        if isinstance(source, QWidget) and parent is None:
            parent, source = source, None
        super().__init__(parent)
        self._renderer = QSvgRenderer(self)
        self._renderer.repaintNeeded.connect(self._svg_changed)
        if source is not None:
            type(self).load(self, source)

    def _svg_changed(self):
        type(self).updateGeometry(self)
        self._request_update()

    def load(self, source):
        """Load SVG data or a filename into the widget's renderer."""
        self._renderer.load(source)

    def renderer(self):
        """Return the renderer owned by this widget."""
        return self._renderer

    def sizeHint(self):
        """Return the default size advertised by the SVG document."""
        return self._renderer.defaultSize()

    def paintEvent(self, event):
        """Render the document into the widget's content rectangle."""
        with QPainter(self) as painter:
            self._renderer.render(painter, QRectF(type(self).contentsRect(self)))


class QGraphicsSvgItem(QGraphicsObject):
    """Render a complete SVG or one named element in a graphics scene."""

    Type = 13

    def __init__(self, source=None, parent=None):
        if isinstance(source, QGraphicsItem) and parent is None:
            parent, source = source, None
        # Parent insertion can query the item's bounds while constructing it.
        self._bounds = QRectF()
        self._element = ""
        self._maximum = QSize(1024, 768)
        super().__init__(parent)
        self._owned_renderer = QSvgRenderer(source, self)
        self._renderer = self._owned_renderer
        self._renderer.repaintNeeded.connect(self._svg_changed)
        self._svg_changed()

    def _svg_changed(self):
        if self._element:
            raw = self._renderer.boundsOnElement(self._element)
            bounds = QRectF(0, 0, raw.width(), raw.height())
        else:
            size = self._renderer.defaultSize()
            bounds = QRectF(0, 0, size.width(), size.height()) if size.isValid() else QRectF()
        if self._bounds != bounds:
            type(self).prepareGeometryChange(self)
            self._bounds = bounds
        type(self).update(self)

    def renderer(self):
        """Return the current SVG renderer."""
        return self._renderer

    def setSharedRenderer(self, renderer):
        """Use an external renderer without taking QObject ownership."""
        renderer = self._owned_renderer if renderer is None else renderer
        if renderer is self._renderer:
            return
        self._renderer.repaintNeeded.disconnect(self._svg_changed)
        self._renderer = renderer
        renderer.repaintNeeded.connect(self._svg_changed)
        self._svg_changed()

    def elementId(self):
        """Return the selected element ID, or an empty string for the whole SVG."""
        return self._element

    def setElementId(self, elementId):
        """Select a named element or render the whole document for an empty ID."""
        self._element = str(elementId)
        self._svg_changed()

    def maximumCacheSize(self):
        """Return the stored maximum cache size hint."""
        return QSize(self._maximum)

    def setMaximumCacheSize(self, size):
        """Set the cache size hint. SVG items render directly from the document."""
        self._maximum = QSize(size)

    def boundingRect(self):
        """Return the item-local bounds of the selected artwork."""
        return QRectF(self._bounds)

    def type(self):
        """Return the graphics-item type identifier for SVG items."""
        return self.Type

    def paint(self, painter, option, widget=None):
        """Draw the selected artwork into the item bounds."""
        if not self._bounds.isEmpty():
            self._renderer.render(painter, self._bounds, self._element or None)
            if option.state & QStyle.State_Selected:
                draw_selection(painter, option, self._bounds)
