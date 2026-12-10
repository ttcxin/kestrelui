"""Skia-backed rendering and recording for static SVG documents."""

from copy import deepcopy
from enum import IntFlag as _IntFlag
import math
import os
import re
import xml.etree.ElementTree as ET

import numpy as np
import skia

from kestrelui.core._dispatch import _signal
from kestrelui.core import QObject, QRect, QRectF, QSize, Signal
from kestrelui.core.geometry import _round

from .image import QImage
from .imageio import _file_bytes, _write_bytes
from .paintdevice import QPaintDevice
from .painter import QPainter, _BLEND


_NAMESPACE = "http://www.w3.org/2000/svg"
_RENDERABLE = frozenset({"svg", "g", "a", "switch", "path", "rect", "circle", "ellipse",
                         "line", "polyline", "polygon", "image", "text", "use"})
_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
_LENGTH_UNITS = {"": 1, "px": 1, "in": 96, "cm": 96 / 2.54, "mm": 96 / 25.4,
                 "pt": 96 / 72, "pc": 16}


def _tag(node):
    return node.tag.rsplit("}", 1)[-1]


def _numbers(value):
    return [float(number) for number in re.findall(_NUMBER, value)]


def _length(value, default):
    match = re.fullmatch(rf"\s*({_NUMBER})([a-z]*)\s*", value)
    if match and match[2] in _LENGTH_UNITS:
        return float(match[1]) * _LENGTH_UNITS[match[2]]
    return default


def _dom(root):
    root = deepcopy(root)
    for node in root.iter():
        if node.tag.startswith(f"{{{_NAMESPACE}}}"):
            node.tag = _tag(node)
    root.set("xmlns", _NAMESPACE)
    # The stream must own the serialized XML after the temporary Python bytes are released.
    stream = skia.MemoryStream(ET.tostring(root, encoding="utf-8"), copyData=True)
    return skia.SVGDOM.MakeFromStream(stream)


def _rect_values(rect):
    return rect.x(), rect.y(), rect.width(), rect.height()


def _view_attribute(rect):
    return " ".join(format(value, ".16g") for value in _rect_values(rect))


class QtSvg:
    """Namespace for Qt 6 SVG option flags."""

    class Option(_IntFlag):
        """Flags identifying additional SVG parsing policies in Qt 6."""

        NoOption = 0
        Tiny12FeaturesOnly = 1
        AssumeTrustedSource = 2

    Options = Option
    locals().update(Option.__members__)


class QSvgRenderer(QObject):
    """Render a static SVG document on a QPainter using Skia SVGDOM."""

    repaintNeeded = Signal()

    def __init__(self, source=None, parent=None):
        if isinstance(source, QObject) and not hasattr(source, "read") and parent is None:
            parent, source = source, None
        super().__init__(parent)
        self._document = self._nodes = None
        self._size = QSize()
        self._view = QRectF()
        self._elements = {}
        self._element_bounds = {}
        self._fps = 30
        if source is not None:
            type(self).load(self, source)

    def load(self, source):
        """Replace the document with SVG bytes or the contents of a filename."""
        self._document = self._nodes = None
        self._size, self._view = QSize(), QRectF()
        self._elements.clear()
        self._element_bounds.clear()
        try:
            data = _file_bytes(source) if isinstance(source, (str, os.PathLike)) else bytes(source)
            if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)", data, re.IGNORECASE):
                return False
            root = ET.fromstring(data)
            if _tag(root) != "svg":
                return False
            values = _numbers(root.get("viewBox", ""))
            view = QRectF(*values) if len(values) == 4 else QRectF()
            width = _length(root.get("width", ""), view.width() or 300)
            height = _length(root.get("height", ""), view.height() or 150)
            if min(width, height) <= 0 or not all(map(math.isfinite, (width, height, *_rect_values(view)))):
                return False
            if view.isEmpty():
                view = QRectF(0, 0, width, height)
            root.set("width", str(width))
            root.set("height", str(height))
            root.set("viewBox", _view_attribute(view))
            root.set("preserveAspectRatio", "none")
            document = _dom(root)
            if document is None:
                return False
            node_root = deepcopy(root)
            node_root.set("width", str(view.width()))
            node_root.set("height", str(view.height()))
            self._nodes = _dom(node_root)
            self._document = document
            self._native_size = width, height
            self._node_view = QRectF(view)
            self._size, self._view = QSize(_round(width), _round(height)), view
            self._elements = {node.get("id"): node for node in root.iter()
                              if node.get("id") and _tag(node) in _RENDERABLE}
        except (ET.ParseError, OSError, ValueError, TypeError, RuntimeError, OverflowError):
            return False
        finally:
            _signal(self, "repaintNeeded").emit()
        return True

    def isValid(self):
        """Return whether a document is loaded."""
        return self._document is not None

    def defaultSize(self):
        """Return the document's natural pixel size."""
        return QSize(self._size)

    def viewBox(self):
        """Return the document's current view box in integer coordinates."""
        return self._view.toRect()

    def viewBoxF(self):
        """Return the document's current floating-point view box."""
        return QRectF(self._view)

    def setViewBox(self, rect):
        """Select the SVG coordinate rectangle mapped to the destination."""
        rect = QRectF(rect)
        if type(self).isValid(self) and not rect.isEmpty() and rect != self._view:
            self._view = rect
            _signal(self, "repaintNeeded").emit()

    def elementExists(self, elementId):
        """Return whether the ID identifies a renderable element."""
        return elementId in self._elements

    def boundsOnElement(self, elementId):
        """Return the element bounds in SVG coordinates, excluding ancestor transforms."""
        node = self._elements.get(elementId)
        if node is None:
            return QRectF()
        if not node.get("transform") and not node.get("class") and not node.get("style") and not node.get("stroke"):
            def length(name):
                return _length(node.get(name, ""), 0)

            kind = _tag(node)
            if kind in ("rect", "image") and not any("%" in value for value in node.attrib.values()):
                return QRectF(length("x"), length("y"), length("width"), length("height"))
            if kind in ("circle", "ellipse") and not any("%" in value for value in node.attrib.values()):
                rx, ry = (length("r"),) * 2 if kind == "circle" else (length("rx"), length("ry"))
                return QRectF(length("cx") - rx, length("cy") - ry, 2 * rx, 2 * ry)
        if elementId not in self._element_bounds:
            self._element_bounds[elementId] = self._sample_bounds(elementId)
        return QRectF(self._element_bounds[elementId])

    def _sample_bounds(self, elementId):
        view = self._node_view
        factor = min(16., 1024 / max(view.width(), view.height()))
        pad = 128
        surface = skia.Surface(math.ceil(view.width() * factor) + 2 * pad,
                               math.ceil(view.height() * factor) + 2 * pad)
        canvas = surface.getCanvas()
        canvas.translate(pad, pad)
        canvas.scale(factor, factor)
        self._nodes.renderNode(canvas, elementId)
        alpha = surface.makeImageSnapshot().toarray()[..., 3]
        rows, columns = np.nonzero(alpha)
        if not len(rows):
            return QRectF()
        x, y = columns.min(), rows.min()
        return QRectF(view.x() + (x - pad) / factor, view.y() + (y - pad) / factor,
                      (columns.max() - x + 1) / factor, (rows.max() - y + 1) / factor)

    def render(self, painter, bounds=None, elementId=None):
        """Draw the document or named element into the bounds or painter viewport."""
        if isinstance(bounds, str):
            bounds, elementId = elementId, bounds
        if not type(self).isValid(self) or not painter.isActive():
            return
        target = QRectF(bounds) if bounds is not None else QRectF()
        if target.isEmpty():
            target = QRectF(painter.window())
        if target.isEmpty():
            return
        if elementId is not None:
            view = type(self).boundsOnElement(self, elementId)
            original = self._node_view
            width, height = original.width(), original.height()
        else:
            view = self._view
            original = self._node_view
            width, height = self._native_size
        if view.isEmpty():
            return
        canvas = painter._canvas
        save_count = canvas.save()
        try:
            frame = skia.Rect.MakeXYWH(*_rect_values(target))
            canvas.clipRect(frame)
            mode = painter.compositionMode()
            if painter.opacity() != 1 or mode != QPainter.CompositionMode_SourceOver:
                paint = skia.Paint(Alphaf=painter.opacity(), BlendMode=_BLEND[mode])
                canvas.saveLayer(frame, paint)
            canvas.translate(target.x(), target.y())
            canvas.scale(target.width() / view.width(), target.height() / view.height())
            canvas.translate(original.x() - view.x(), original.y() - view.y())
            canvas.scale(original.width() / width, original.height() / height)
            if elementId is None:
                self._document.render(canvas)
            else:
                self._nodes.renderNode(canvas, elementId)
        finally:
            canvas.restoreToCount(save_count)

    def _rasterize(self, size=None, dpr=1.):
        if not type(self).isValid(self):
            return QImage()
        if size is None or size.isEmpty():
            size = type(self).defaultSize(self)
        image = QImage(_round(size.width() * dpr), _round(size.height() * dpr),
                       QImage.Format_ARGB32_Premultiplied)
        if not image.isNull():
            image.setDevicePixelRatio(dpr)
            with QPainter(image) as painter:
                type(self).render(self, painter, QRectF(0, 0, image.width() / dpr, image.height() / dpr))
        return image

    def animated(self):
        """Return False because SVG is rendered as static artwork."""
        return False

    def framesPerSecond(self):
        """Return the stored frame rate hint."""
        return self._fps

    def setFramesPerSecond(self, rate):
        """Store a rate hint for API compatibility with animated renderers."""
        self._fps = max(0, int(rate))


class QSvgGenerator(QPaintDevice):
    """Record QPainter drawing to a static SVG file or binary device."""

    _engine_type = 9

    def __init__(self):
        super().__init__()
        self._filename, self._device = "", None
        self._size, self._view = QSize(), QRectF()
        self._title, self._description = "", ""
        self._resolution = 90
        self._stream = None

    def fileName(self):
        """Return the output filename."""
        return self._filename

    def setFileName(self, filename):
        """Select the file that receives the SVG document."""
        if not type(self).paintingActive(self):
            self._filename, self._device = os.fsdecode(filename), None

    def outputDevice(self):
        """Return the explicitly selected binary output device."""
        return self._device

    def setOutputDevice(self, device):
        """Select a binary device that receives the SVG document."""
        if not type(self).paintingActive(self):
            self._filename, self._device = "", device

    def size(self):
        """Return the requested output size."""
        return QSize(self._size)

    def setSize(self, size):
        """Set the SVG's intrinsic pixel dimensions."""
        if not type(self).paintingActive(self):
            self._size = QSize(size)

    def viewBox(self):
        """Return the integer SVG view box."""
        return self._view.toRect()

    def viewBoxF(self):
        """Return the floating-point SVG view box."""
        return QRectF(self._view)

    def setViewBox(self, viewBox):
        """Set the coordinate rectangle covered by the output."""
        if not type(self).paintingActive(self):
            self._view = QRectF(viewBox)

    def title(self):
        """Return the document title."""
        return self._title

    def setTitle(self, title):
        """Set the title embedded in the output XML."""
        self._title = str(title)

    def description(self):
        """Return the document description."""
        return self._description

    def setDescription(self, description):
        """Set the description embedded in the output XML."""
        self._description = str(description)

    def resolution(self):
        """Return the configured logical dots per inch."""
        return self._resolution

    def setResolution(self, dpi):
        """Set the logical resolution in dots per inch."""
        if not type(self).paintingActive(self) and dpi > 0:
            self._resolution = int(dpi)

    def width(self):
        """Return the paint device width."""
        return self._size.width() if not self._size.isEmpty() else _round(self._view.width()) or 256

    def height(self):
        """Return the paint device height."""
        return self._size.height() if not self._size.isEmpty() else _round(self._view.height()) or 256

    def _output_view(self):
        return QRectF(0, 0, type(self).width(self), type(self).height(self)) if self._view.isEmpty() else self._view

    def _begin_paint(self):
        if not self._filename and self._device is None:
            return None
        self._stream = skia.DynamicMemoryWStream()
        view = self._output_view()
        canvas = skia.SVGCanvas.Make(skia.Rect.MakeWH(math.ceil(view.width()), math.ceil(view.height())),
                                     self._stream, skia.SVGCanvas.kConvertTextToPaths_Flag)
        if canvas is not None:
            canvas.translate(-view.x(), -view.y())
        return canvas

    def _end_paint(self):
        if self._stream is None:
            return
        data = bytes(self._stream.detachAsData())
        self._stream = None
        view = self._output_view()
        # Retain namespace declarations in Skia's XML, including those used by embedded images.
        from xml.sax.saxutils import escape

        title = f"<title>{escape(self._title)}</title>" if self._title else ""
        description = f"<desc>{escape(self._description)}</desc>" if self._description else ""
        metadata = (title + description).encode()
        attributes = f' width="{type(self).width(self)}" height="{type(self).height(self)}" viewBox="{_view_attribute(view)}"'.encode()

        root = re.search(rb"(<svg\b[^>]*?)(/?)>", data)
        header = data[:root.start()] + re.sub(rb' (?:width|height)="[^"]*"', b"", root[1]) + attributes
        if root[2]:
            content = b">" + metadata + b"</svg>" if metadata else b"/>"
            data = header + content + data[root.end():]
        else:
            drawing, closing, tail = data[root.end():].rpartition(b"</svg>")
            if view.x() or view.y():
                # Undo the recording offset in SVG coordinates.
                start = f'<g transform="translate({view.x():.16g} {view.y():.16g})">'.encode()
                drawing = start + drawing + b"</g>"
            data = header + b">" + metadata + drawing + closing + tail
        if not _write_bytes(self._device, self._filename, data):
            raise OSError("Could not write the SVG document")
