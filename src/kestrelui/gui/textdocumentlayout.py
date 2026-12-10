"""Lazy paragraph layout shared by document cursors and text editors."""

from collections import OrderedDict
from dataclasses import dataclass, field, replace
from functools import lru_cache
import base64
from urllib.parse import unquote_to_bytes
from weakref import WeakSet

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QObject, QPointF, QRectF, QSizeF, Qt, Signal

from ._textdoc_blocks import LIST_KIND, LIST_NUMBER, Run, at_format, full_runs
from ._textdoc_flow import DocumentFlow
from .color import QColor
from .textobjects import _marker
from .textformat import QTextCharFormat
from .textblock import QTextBlock
from .textlayout import _draw_marks
from .image import QImage, QPixmap
from .palette import QPalette
from .text import Selection, TextLayout, TextSpan
from .textoption import QTextOption


@lru_cache(maxsize=64)
def _data_image(url):
    header, separator, data = url.partition(",")
    if not separator or not header.lower().startswith("data:image/"):
        return None
    try:
        payload = unquote_to_bytes(data)
        if header.lower().endswith(";base64"):
            payload = base64.b64decode(payload, validate=True)
        image = QImage.fromData(payload)
        return None if image.isNull() else image
    except (ValueError, OverflowError):
        return None


def _image(document, name):
    if name.startswith("data:"):
        return _data_image(name)
    value = document.resource(document.ImageResource, name)
    if isinstance(value, QPixmap):
        value = value.toImage()
    if isinstance(value, (bytes, bytearray)):
        value = QImage.fromData(value)
    return value if isinstance(value, QImage) and not value.isNull() else None


def _paint_runs(data, highlighting):
    if not highlighting:
        yield from data.runs
        return
    original = iter(full_runs(data))
    original_run = next(original, None)
    overlays = iter(highlighting)
    overlay = next(overlays, None)
    while original_run:
        start, end, fmt = original_run.start, original_run.end, original_run.format
        while overlay and overlay.start < end:
            if start < overlay.start:
                yield Run(start, overlay.start, fmt)
                start = overlay.start
            merged = type(fmt)(fmt)
            merged.merge(overlay.format)
            stop = min(end, overlay.end)
            yield Run(start, stop, merged)
            start = stop
            if overlay.end <= stop:
                overlay = next(overlays, None)
            if start == end:
                break
        if start < end:
            yield Run(start, end, fmt)
        original_run = next(original, None)


@dataclass(slots=True)
class _Geometry:
    engine: TextLayout
    lines: tuple
    tops: tuple
    height: float
    width: float
    left: float
    top: float
    backgrounds: tuple
    images: tuple
    bullet: TextLayout | None
    marker_x: float
    flags: int
    ruler: float | None

    def line_rect(self, index):
        line = self.lines[index]
        return QRectF(line.x + self.left, self.tops[index] + self.top, line.width,
                      self.tops[index + 1] - self.tops[index])

    def draw(self, painter, x, y, color, *, underlines=(), clip=None, overlays=(), foregrounds=()):
        """Paint the paragraph at the supplied top-left point."""
        canvas = painter._canvas
        canvas.save()
        try:
            painter_x, painter_y = x + self.left, y + self.top
            for start, end, shade in self.backgrounds:
                for left, top, width, height in self.engine.selectionRects(start, end):
                    painter.fillRect(QRectF(painter_x + left, painter_y + top, width, height), QColor.fromRgba(shade))
            for rect, brush in overlays:
                painter.fillRect(rect, brush)
            if self.bullet is not None:
                self.bullet.draw(canvas, x + self.marker_x, painter_y, color)
            if self.ruler is not None:
                painter.fillRect(QRectF(painter_x, painter_y + self.height / 2, self.ruler, 1.), QColor.fromRgba(color))
            self.engine.draw(canvas, painter_x, painter_y, color, foregrounds, clip=clip, underlines=underlines)
            _draw_marks(self.engine, painter, painter_x, painter_y, self.flags, color)
            for offset, image, width, height, custom in self.images:
                rects = self.engine.selectionRects(offset, offset + 1)
                if not rects:
                    continue
                left = rects[0][0]
                baseline = self.lines[self.engine.lineForIndex(offset)].baseline
                ascent = custom[1].ascent() if custom is not None else height
                target = QRectF(painter_x + left, painter_y + baseline - ascent, width, height)
                if image is not None:
                    painter.drawImage(target, image)
                if custom is not None:
                    layout, item, record, index, fmt = custom
                    position = layout.document()._positions.start(record.number) + index
                    painter.save()
                    try:
                        layout.drawInlineObject(painter, target, item, position, QTextCharFormat(fmt))
                    finally:
                        painter.restore()
        finally:
            canvas.restore()


@dataclass
class _LayoutSelection:
    """A document cursor and the format used to paint its range."""

    cursor: object = field(default_factory=lambda: _empty_cursor())
    format: QTextCharFormat = field(default_factory=QTextCharFormat)


def _empty_cursor():
    from .textcursor import QTextCursor

    return QTextCursor()


@dataclass
class _PaintContext:
    """Palette, clip, caret and selections for a document paint pass."""

    cursorPosition: int = -1
    palette: QPalette = field(default_factory=QPalette)
    clip: QRectF = field(default_factory=QRectF)
    selections: list = field(default_factory=list)


class QTextObjectInterface:
    """Measure and draw an inline object associated with a custom object type."""

    def intrinsicSize(self, doc, posInDocument, format):
        """Return the object's size in logical pixels."""
        raise NotImplementedError

    def drawObject(self, painter, rect, doc, posInDocument, format):
        """Draw the object in the rectangle assigned by the layout."""
        raise NotImplementedError


class QTextInlineObject:
    """An inline object's dimensions and character-format metadata."""

    def __init__(self):
        self._width = self._ascent = self._descent = 0.
        self._direction = Qt.LeftToRight
        self._position = self._format_index = -1
        self._format = QTextCharFormat()

    def isValid(self):
        """Return whether the handle identifies an object."""
        return self._position >= 0

    def width(self):
        """Return the object's horizontal advance."""
        return self._width

    def setWidth(self, width):
        """Set the object's horizontal advance."""
        self._width = float(width)

    def ascent(self):
        """Return the height above the baseline."""
        return self._ascent

    def setAscent(self, ascent):
        """Set the height above the baseline."""
        self._ascent = float(ascent)

    def descent(self):
        """Return the height below the baseline."""
        return self._descent

    def setDescent(self, descent):
        """Set the height below the baseline."""
        self._descent = float(descent)

    def height(self):
        """Return the total inline box height."""
        return self._ascent + self._descent

    def rect(self):
        """Return the bounding rectangle relative to the item's baseline."""
        return QRectF(0., -self._ascent, self._width, self.height())

    def textDirection(self):
        """Return the resolved run direction."""
        return self._direction

    def textPosition(self):
        """Return the paragraph-relative text position."""
        return self._position

    def formatIndex(self):
        """Return the document's format index for the object."""
        return self._format_index

    def format(self):
        """Return a copy of the object's character format."""
        return QTextCharFormat(self._format)


class QAbstractTextDocumentLayout(QObject):
    """Base class for document geometry, drawing and inline object handlers."""

    update = Signal(QRectF)
    updateBlock = Signal(QTextBlock)
    documentSizeChanged = Signal(QSizeF)
    pageCountChanged = Signal(int)
    PaintContext = _PaintContext
    Selection = _LayoutSelection

    def __init__(self, document):
        super().__init__(document)
        self._document = document
        self._handlers = {}
        self._paint_device = None
        self._lazy_size_connections = WeakSet()

    def _connect_viewport_size(self, slot):
        # Editors already lay out visible rows lazily. Their own connection
        # must not force measurement of the rest of the document on edits.
        connection = _signal(self, "documentSizeChanged").connect(slot)
        self._lazy_size_connections.add(connection)
        return connection

    def _has_size_observers(self):
        size = self._signal_connections.get(_signal(self, "documentSizeChanged")._key, ())
        pages = self._signal_connections.get(_signal(self, "pageCountChanged")._key, ())
        return any(pages) or any(c and c not in self._lazy_size_connections for c in size)

    def document(self):
        """Return the associated document."""
        return self._document

    def paintDevice(self):
        """Return the configured measuring device."""
        return self._paint_device

    def setPaintDevice(self, device):
        """Set the measuring device and invalidate cached layout."""
        self._paint_device = device
        self._invalidate()

    def registerHandler(self, objectType, component):
        """Register an object implementing intrinsicSize and drawObject."""
        if not callable(getattr(component, "intrinsicSize", None)) or not callable(getattr(component, "drawObject", None)):
            raise TypeError("inline object handlers need intrinsicSize and drawObject")
        self._handlers[int(objectType)] = component
        self._invalidate()

    def unregisterHandler(self, objectType, component=None):
        """Remove the handler for the supplied type, optionally matching the component."""
        current = self._handlers.get(int(objectType))
        if current is not None and (component is None or component is current):
            del self._handlers[int(objectType)]
            self._invalidate()

    def handlerForObject(self, objectType):
        """Return the handler registered for an object type."""
        return self._handlers.get(int(objectType))

    def _invalidate(self):
        _signal(self, "update").emit(QRectF())

    def documentChanged(self, from_, charsRemoved, charsAdded):
        """Handle a notification that document content changed."""
        self._invalidate()

    def resizeInlineObject(self, item, posInDocument, format):
        """Set an inline object's dimensions through its registered handler."""
        handler = type(self).handlerForObject(self, format.objectType())
        if handler is not None:
            size = handler.intrinsicSize(self._document, posInDocument, format)
            item.setWidth(max(0., size.width()))
            item.setAscent(max(0., size.height()))

    def positionInlineObject(self, item, posInDocument, format):
        """Receive the positioned item before a document paint."""
        return None

    def drawInlineObject(self, painter, rect, item, posInDocument, format):
        """Paint an inline object through its registered handler."""
        handler = type(self).handlerForObject(self, format.objectType())
        if handler is not None:
            handler.drawObject(painter, rect, self._document, posInDocument, format)

    def _format_at_position(self, position):
        block = self._document.findBlock(position)
        if not block.isValid():
            return QTextCharFormat()
        return QTextCharFormat(at_format(block._record.data, position - block.position()))

    def formatAt(self, point):
        """Return the character format hit by a document-relative point."""
        return self._format_at_position(_virtual(self, "hitTest")(point, Qt.ExactHit))

    def anchorAt(self, point):
        """Return the URL of the anchor hit by the point."""
        return type(self).formatAt(self, point).anchorHref()

    def imageAt(self, point):
        """Return the name of the image hit by the point."""
        fmt = type(self).formatAt(self, point)
        return fmt.property(fmt.ImageName) or ""

    def draw(self, painter, context):
        """Paint the document with a paint context."""
        raise NotImplementedError

    def hitTest(self, point, accuracy):
        """Map a document coordinate to a character or caret position."""
        raise NotImplementedError

    def pageCount(self):
        """Return the number of laid-out pages."""
        raise NotImplementedError

    def documentSize(self):
        """Return the document extent."""
        raise NotImplementedError

    def blockBoundingRect(self, block):
        """Return a paragraph's document-relative bounds."""
        raise NotImplementedError

    def frameBoundingRect(self, frame):
        """Return a frame's document-relative bounds."""
        raise NotImplementedError


class QTextDocumentLayout(QAbstractTextDocumentLayout):
    """Provide engine geometry and raster drawing for a QTextDocument."""

    def __init__(self, document):
        super().__init__(document)
        self._cache = OrderedDict()
        self._format_cache = OrderedDict()
        self._flows = OrderedDict()
        self._measured = None
        self._reported_size = None
        self._reported_pages = None
        self._generation = 0
        self._layout_count = 0

    def _invalidate_measurement(self):
        self._measured = None
        self._flows.clear()

    def _records_changed(self, index, count, structural):
        self._measured = None
        if structural or count != 1:
            self._flows.clear()
            return
        for key, flow in tuple(self._flows.items()):
            if flow.page > 0 or not flow.refresh(index):
                del self._flows[key]

    def documentChanged(self, from_, charsRemoved, charsAdded):
        """Notify observers about text changes and remeasure subscribed extents."""
        doc = self._document
        block = type(doc).findBlock(doc, min(from_, type(doc).characterCount(doc) - 1))
        if block.isValid():
            _signal(self, "updateBlock").emit(block)
        _signal(self, "update").emit(QRectF())
        if self._has_size_observers():
            _virtual(self, "documentSize")()

    def _invalidate(self):
        self._cache.clear()
        self._format_cache.clear()
        self._generation += 1
        self._invalidate_measurement()
        _signal(self, "update").emit(QRectF())
        if self._has_size_observers():
            _virtual(self, "documentSize")()

    def _options(self, width, fmt, preedit, direction=None):
        document = self._document
        option = type(document).defaultTextOption(document)
        if fmt.hasProperty(fmt.BlockAlignment):
            option.setAlignment(fmt.alignment())
        if fmt.layoutDirection() != Qt.LayoutDirectionAuto:
            option.setTextDirection(fmt.layoutDirection())
        elif direction is not None and option.textDirection() == Qt.LayoutDirectionAuto:
            option.setTextDirection(direction)
        return replace(option._engine_options(width, 1.12), preedit=preedit)

    def _geometry(self, record, width=None, preedit=None, link_color=None, direction=None, *, nowrap=False,
                  float_wrap=None):
        document = self._document
        data = record.data
        fmt = data.block_format()
        left = max(0., type(document).indentWidth(document) * fmt.indent())
        list_kind = fmt.property(LIST_KIND)
        listing = data.listing
        bullet = (f"{fmt.property(LIST_NUMBER) or 1}." if list_kind == "ol" else "•") if list_kind else ""
        if listing:
            document._structure()
            index = document._list_number.get((listing.key, record.number), 0)
            bullet = _marker(listing.format, listing.start + index)
        if fmt.marker():
            bullet = "☑" if fmt.marker() == fmt.Checked else "☐"
        indent = max(22., document.indentWidth() * max(1, listing.format.indent())) if listing else 22. if bullet else 0.
        reserved = left + indent
        width = None if width is None else max(1., width - reserved)
        top, bottom = fmt.topMargin(), fmt.bottomMargin()
        font = document._font
        spec = font._spec()
        options = self._options(width, fmt, preedit, direction)
        if float_wrap is not None and width is not None:
            narrow, count, inset = float_wrap
            narrow = max(1., narrow - reserved)
            options = replace(options, line_constraints=((narrow, None),) * count + ((width, None),),
                              line_offsets=(inset,) * count)
        if nowrap:
            from .text import WrapMode
            options = replace(options, wrap=WrapMode.NoWrap)
        ruler_length = fmt.property(fmt.BlockTrailingHorizontalRulerWidth)
        flags = document._option.flags()
        styled = bool(data.runs or record.highlight or data.char_format is not None)
        common_key = (data.text, spec, options, reserved, top, bottom, bullet, fmt.headingLevel(), ruler_length, flags)
        if styled:
            key = (id(data), id(record.highlight), common_key, link_color)
            cache = self._format_cache
        else:
            key = common_key
            cache = self._cache
        cached = cache.get(key)
        if cached is not None:
            cache.move_to_end(key)
            return cached[2] if styled else cached
        self._layout_count += 1

        text = data.text
        spans, backgrounds, images = [], [], []
        for run in _paint_runs(data, record.highlight):
            style = run.format
            styled_font = style._font(font)._spec()
            color = style.foreground().color().rgba() if style.hasProperty(style.ForegroundBrush) else None
            if style.isAnchor():
                if color is None:
                    color = link_color
                if not (style.hasProperty(style.FontUnderline) or style.hasProperty(style.TextUnderlineStyle)):
                    styled_font = replace(styled_font, underline=True)
            if style.hasProperty(style.BackgroundBrush) and not flags & QTextOption.SuppressColors:
                a, b = run.start, run.end
                if preedit:
                    at, preedit_text, _ = preedit
                    a += len(preedit_text) * (a >= at)
                    b += len(preedit_text) * (b > at)
                backgrounds.append((a, b, style.background().color().rgba()))
            if flags & QTextOption.SuppressColors:
                color = None
            # Each replacement character gets its own metrics. A handler can
            # vary them by position even when adjacent objects share a format.
            handler = type(self).handlerForObject(self, style.objectType())
            name = style.property(style.ImageName)
            if name is not None:
                image = _image(document, name)
                w = style.property(style.ImageWidth) or (image.width() if image else spec.pixel_size)
                h = style.property(style.ImageHeight) or (image.height() if image else spec.pixel_size)
                if image and style.hasProperty(style.ImageWidth) != style.hasProperty(style.ImageHeight):
                    if style.hasProperty(style.ImageWidth):
                        h = image.height() * w / image.width()
                    else:
                        w = image.width() * h / image.height()
                size = max(0., w), max(0., h)
                handler = None
            else:
                image = size = None
            if name is not None or handler is not None:
                for offset in range(run.start, run.end):
                    if text[offset] != "\ufffc":
                        continue
                    visual_offset = offset + (len(preedit[1]) if preedit and offset >= preedit[0] else 0)
                    pos = document._positions.start(record.number) + offset
                    custom = None
                    if handler is not None:
                        item = QTextInlineObject()
                        item._position = offset
                        item._format = QTextCharFormat(style)
                        item._format_index = document._format_index(item._format)
                        type(self).resizeInlineObject(self, item, pos, item.format())
                        size = item.width(), item.height()
                        custom = (self, item, record, offset, style)
                    w, h = size
                    ascent, descent = (item.ascent(), item.descent()) if custom is not None else (h, 0.)
                    images.append((visual_offset, image, w, h, custom))
                    spans.append(TextSpan(offset, offset + 1, styled_font, color, (w, ascent, descent)))
            elif styled_font != spec or color is not None:
                spans.append(TextSpan(run.start, run.end, styled_font, color))
        if not text and data.initial_format().propertyCount():
            spec = data.initial_format()._font(font)._spec()
        engine = TextLayout(text, spec, options, spans=spans)
        lines = tuple(engine.lines)
        tops = (*[line.y for line in lines], engine.height)
        for offset, _, _, _, custom in images:
            if custom is not None:
                _, item, _, index, style = custom
                item._direction = Qt.RightToLeft if lines[engine.lineForIndex(offset)].is_rtl else Qt.LeftToRight
                type(self).positionInlineObject(self, item, document._positions.start(record.number) + index, QTextCharFormat(style))
        marker = TextLayout(bullet, spec) if bullet else None
        if marker is not None and lines[0].is_rtl:
            marker_x = (width if width is not None else engine.width) + left + 6.
        else:
            left = reserved
            marker_x = max(0., left - marker.width - 6.) if marker else 0.
        ruler = ruler_length.value(width or 160.) if ruler_length is not None else None
        text_width = max(line.x + line.width for line in lines) if float_wrap is not None else engine.width
        block_width = max(left + text_width, marker_x + marker.width if marker else 0., ruler or 0.)
        geometry = _Geometry(engine, lines, tops, max(0., top + engine.height + bottom),
                             block_width, left, top, tuple(backgrounds), tuple(images), marker, marker_x, flags, ruler)
        # Keep the identity-bearing inputs alive for cached rich paragraphs.
        if not any(item[-1] is not None for item in images):
            cache[key] = (data, record.highlight, geometry) if styled else geometry
        if len(cache) > (256 if styled else 512):
            cache.popitem(last=False)
        return geometry

    def _width(self):
        doc = self._document
        return None if type(doc).textWidth(doc) < 0 else max(1., doc.textWidth() - 2 * doc.documentMargin())

    def _flow(self, width=None, link=None, direction=None, *, nowrap=False):
        key = width, link, direction, nowrap
        flow = self._flows.get(key)
        if flow is None:
            flow = self._flows[key] = DocumentFlow(self, width, link, direction, nowrap)
            if len(self._flows) > 4:
                self._flows.popitem(last=False)
        self._flows.move_to_end(key)
        return flow

    def _block_geometry(self, record):
        if self._document._container_count or self._document.pageSize().height() > 0:
            placement = self._flow(self._width()).placement(record.number)
            if placement is not None:
                return placement.geometry
        return self._geometry(record, self._width())

    def _line_count(self, record):
        if not record.visible:
            return 0
        if self._document.textWidth() < 0 and not self._document._container_count:
            return record.data.text.count("\u2028") + 1
        return len(self._block_geometry(record).lines)

    def lineCount(self):
        """Return the visual line count of visible paragraphs."""
        return self._measure()[1]

    def _measure(self):
        if self._measured is None:
            flow = self._flow(self._width())
            pages = flow.page_count()
            size = QSizeF(flow.right + flow.margin, flow.bottom + flow.margin)
            self._measured = size, flow.line_count, pages
        return self._measured

    def _report(self, size, pages):
        if size != self._reported_size:
            self._reported_size = QSizeF(size)
            _signal(self, "documentSizeChanged").emit(size)
        if pages != self._reported_pages:
            self._reported_pages = pages
            _signal(self, "pageCountChanged").emit(pages)

    def documentSize(self):
        """Return the laid-out extent including document margins."""
        size, _, pages = self._measure()
        result = QSizeF(size.width() if type(self._document).textWidth(self._document) < 0 else self._document.textWidth(), size.height())
        self._report(result, pages)
        return result

    def pageCount(self):
        """Return the number of pages occupied by the document."""
        _virtual(self, "documentSize")()
        return self._measure()[2]

    def blockBoundingRect(self, block):
        """Return the paragraph rectangle in document coordinates."""
        if not block.isValid() or block.document() is not self._document or not block.isVisible():
            return QRectF()
        placement = self._flow(self._width()).placement(block.blockNumber())
        return placement.rect() if placement is not None else QRectF()

    def frameBoundingRect(self, frame):
        """Return the bounding box of the supplied frame or table."""
        if frame.document() is not self._document:
            return QRectF()
        if frame is self._document.rootFrame():
            size = _virtual(self, "documentSize")()
            return QRectF(0., 0., size.width(), size.height())
        flow = self._flow(self._width())
        members = frame._members()
        if members:
            flow.placement(members[-1])
        return QRectF(flow.frames.get(frame._key, QRectF()))

    def _hit_placement(self, point, accuracy, flow):
        x, y = point.x(), point.y()
        # Include the closest band on either side of an inter-row or page gap.
        flow.through(max(0., y))
        candidates = []
        for band in flow.visit(max(0., y - 1.), y + 1.):
            candidates.extend(band.blocks)
        if not candidates and accuracy == Qt.FuzzyHit:
            from bisect import bisect_left

            index = bisect_left(flow._bottoms, y)
            candidates = [p for band in flow.bands[max(0, index - 1):index + 1] for p in band.blocks]
        best = None
        for p in candidates:
            geom = p.geometry
            local_y, local_x = y - p.y - geom.top, x - p.x - geom.left
            line = geom.lines[geom.engine.lineAt(local_y)]
            inside = 0 <= local_y < geom.engine.height and line.x <= local_x < line.x + line.width
            if inside:
                return p, local_x, local_y
            if accuracy == Qt.FuzzyHit:
                rect = flow._cell_boxes.get(p.cell.key) if p.cell is not None else p.rect()
                dx = max(rect.left() - x, x - rect.right(), 0.)
                dy = max(p.y - y, y - p.y - geom.height, 0.)
                distance = dx * dx + dy * dy
                if best is None or distance < best[0]:
                    best = distance, p, local_x, local_y
        return best[1:] if best else (None, 0., 0.)

    def _hit(self, point, accuracy, *, character=False, flow=None):
        p, x, y = self._hit_placement(point, accuracy, flow or self._flow(self._width()))
        if p is None:
            return -1
        engine = p.geometry.engine
        local = engine.hitTest(x, y)
        if character:
            line = engine._data.lines[engine.lineAt(y)]
            local = next((cell.start for cell in line.cells if cell.left <= x < cell.right), local)
        return self._document._positions.start(p.number) + local

    def hitTest(self, point, accuracy):
        """Return the nearest caret, or -1 for an exact hit outside text."""
        return self._hit(point, accuracy)

    def formatAt(self, point):
        """Return the format of the character under the point."""
        return self._format_at_position(self._hit(point, Qt.ExactHit, character=True))

    def draw(self, painter, context=None):
        """Draw the document with a paint context or an optional rectangle clip."""
        from .guiapplication import QGuiApplication

        if not isinstance(context, self.PaintContext):
            app = QGuiApplication.instance()
            palette = app.palette() if isinstance(app, QGuiApplication) else QPalette()
            context = self.PaintContext(palette=palette, clip=QRectF(context) if context is not None else QRectF())
        palette = context.palette
        # Paper devices (printers, PDF) print body text in black whatever the screen theme.
        ink = (QColor(Qt.black) if getattr(painter.device(), "_paper_text", False)
               else palette.color(QPalette.Text)).rgba()
        layout_color = palette.color(QPalette.Link).rgba()
        # Reuse the measurement flow for the common case without links.
        flow = self._flow(self._width(), layout_color if self._document._has_links else None)
        clip = context.clip
        painter.save()
        try:
            if not clip.isEmpty():
                painter.setClipRect(clip, operation=Qt.IntersectClip)
            top, bottom = (clip.top(), clip.bottom()) if not clip.isEmpty() else (0., float("inf"))
            for band in flow.visit(top, bottom):
                for decoration in band.decorations:
                    decoration.draw(painter, palette)
                for p in band.blocks:
                    if p.y + p.geometry.height < top or p.y > bottom:
                        continue
                    self._draw_placement(painter, p, ink, context)
        finally:
            painter.restore()

    def _draw_placement(self, painter, p, ink, context):
        from .color import QColor

        start = self._document._positions.start(p.number)
        end = start + len(self._document._records[p.number].data.text)
        selections = []
        for selection in context.selections:
            cursor, fmt = selection.cursor, selection.format
            if cursor.document() is self._document:
                lo, hi = max(start, cursor.selectionStart()), min(end, cursor.selectionEnd())
                if lo < hi:
                    background = fmt.background().color().rgba() if fmt.hasProperty(fmt.BackgroundBrush) else 0
                    foreground = fmt.foreground().color().rgba() if fmt.hasProperty(fmt.ForegroundBrush) else None
                    selections.append(Selection(lo - start, hi - start, background, foreground))
        geom = p.geometry
        geom.draw(painter, p.x, p.y, ink, foregrounds=selections)
        if start <= context.cursorPosition <= end:
            x, y, _, height = geom.engine.cursorRect(context.cursorPosition - start)
            width = getattr(self, "_cursor_width", 1)
            painter.fillRect(QRectF(p.x + geom.left + x, p.y + geom.top + y, width, height), QColor.fromRgba(ink))


class QPlainTextDocumentLayout(QTextDocumentLayout):
    """Document layout for plain-text editors, with configurable caret width."""

    def __init__(self, document):
        super().__init__(document)
        self._cursor_width = 1

    def cursorWidth(self):
        """Return the plain-text caret width."""
        return self._cursor_width

    def setCursorWidth(self, width):
        """Set the plain-text caret width."""
        self._cursor_width = max(0, int(width))
        _signal(self, "update").emit(QRectF())

    def requestUpdate(self):
        """Request a redraw of the document."""
        _signal(self, "update").emit(QRectF())
