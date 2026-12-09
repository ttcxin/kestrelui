"""Lazy paragraph layout shared by document cursors and text editors."""

from collections import OrderedDict
from dataclasses import dataclass, replace
from functools import lru_cache
import base64
from urllib.parse import unquote_to_bytes

from kiteui.core import QObject, QRectF, QSizeF, Qt, Signal

from ._textdoc_blocks import LIST_KIND, LIST_NUMBER, Run, full_runs
from .color import QColor
from .image import QImage, QPixmap
from .palette import QPalette
from .text import TextLayout, TextSpan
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
                self.bullet.draw(canvas, x + max(0., self.left - self.bullet.width - 6.), painter_y, color)
            self.engine.draw(canvas, painter_x, painter_y, color, foregrounds, clip=clip, underlines=underlines)
            for offset, image, width, height in self.images:
                rects = self.engine.selectionRects(offset, offset + 1)
                if image is not None and rects:
                    left, top, _, _ = rects[0]
                    painter.drawImage(QRectF(painter_x + left, painter_y + top, width, height), image)
        finally:
            canvas.restore()


class QTextDocumentLayout(QObject):
    """Provide text-engine geometry and raster drawing for a QTextDocument."""

    update = Signal()
    updateBlock = Signal(object)
    documentSizeChanged = Signal(QSizeF)

    def __init__(self, document):
        super().__init__(document)
        self._document = document
        self._cache = OrderedDict()
        self._format_cache = OrderedDict()
        self._measured = None
        self._generation = 0
        self._layout_count = 0

    def document(self):
        """Return the associated document."""
        return self._document

    def _invalidate_measurement(self):
        self._measured = None

    def _invalidate(self):
        self._cache.clear()
        self._format_cache.clear()
        self._generation += 1
        self._invalidate_measurement()
        self.update.emit()

    def _options(self, width, fmt, preedit, direction=None):
        document = self._document
        option = document.defaultTextOption()
        if fmt.hasProperty(fmt.BlockAlignment):
            option.setAlignment(fmt.alignment())
        if direction is not None and option.textDirection() == Qt.LayoutDirectionAuto:
            option.setTextDirection(direction)
        return replace(option._engine_options(width, 1.12), preedit=preedit)

    def _geometry(self, record, width=None, preedit=None, link_color=None, direction=None, *, nowrap=False):
        document = self._document
        data = record.data
        fmt = data.block_format()
        left = max(0., document.indentWidth() * fmt.indent())
        list_kind = fmt.property(LIST_KIND)
        if list_kind:
            left += 22.
        width = None if width is None else max(1., width - left)
        top, bottom = fmt.topMargin(), fmt.bottomMargin()
        font = document._font
        spec = font._spec()
        options = self._options(width, fmt, preedit, direction)
        if nowrap:
            from .text import WrapMode
            options = replace(options, wrap=WrapMode.NoWrap)
        bullet = (f"{fmt.property(LIST_NUMBER) or 1}." if list_kind == "ol" else "•") if list_kind else ""
        styled = bool(data.runs or record.highlight)
        common_key = (data.text, spec, options, left, top, bottom, bullet, fmt.headingLevel())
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
        replacements = {}
        for run in _paint_runs(data, record.highlight):
            style = run.format
            styled_font = style._font(font)._spec()
            color = style.foreground().color().rgba() if style.hasProperty(style.ForegroundBrush) else None
            if style.isAnchor():
                if color is None:
                    color = link_color
                if not style.hasProperty(style.FontUnderline):
                    styled_font = replace(styled_font, underline=True)
            if style.hasProperty(style.BackgroundBrush):
                a, b = run.start, run.end
                if preedit:
                    at, preedit_text, _ = preedit
                    a += len(preedit_text) * (a >= at)
                    b += len(preedit_text) * (b > at)
                backgrounds.append((a, b, style.background().color().rgba()))
            if style.hasProperty(style.ImageName):
                resource = _image(document, style.property(style.ImageName))
                w = style.property(style.ImageWidth) or (resource.width() if resource else spec.pixel_size)
                h = style.property(style.ImageHeight) or (resource.height() if resource else spec.pixel_size)
                w, h = min(w, 4096.), min(h, 4096.)
                if width is not None and w > width:
                    w, h = width, h * width / w
                proxy_size = max(1., h)
                styled_font = replace(styled_font, pixel_size=proxy_size,
                                      stretch=max(1, round(100 * w / proxy_size)), letter_spacing=0.,
                                      letter_spacing_factor=1., word_spacing=0.)
                for offset in range(run.start, run.end):
                    replacements[offset] = "\u2003"
                    visual_offset = offset + (len(preedit[1]) if preedit and offset >= preedit[0] else 0)
                    images.append((visual_offset, resource, w, h))
                color = 0
            if styled_font != spec or color is not None:
                spans.append(TextSpan(run.start, run.end, styled_font, color))
        if replacements:
            text = "".join(replacements.get(index, char) for index, char in enumerate(text))
        if not text and data.initial_format().propertyCount():
            spec = data.initial_format()._font(font)._spec()
        engine = TextLayout(text, spec, options, spans=spans)
        lines = tuple(engine.lines)
        tops = (*[line.y for line in lines], engine.height)
        marker = TextLayout(bullet, spec) if bullet else None
        geometry = _Geometry(engine, lines, tops, max(0., top + engine.height + bottom),
                             left + engine.width, left, top, tuple(backgrounds), tuple(images), marker)
        # Keep the identity-bearing inputs alive for cached rich paragraphs.
        cache[key] = (data, record.highlight, geometry) if styled else geometry
        if len(cache) > (256 if styled else 512):
            cache.popitem(last=False)
        return geometry

    def _width(self):
        doc = self._document
        return None if doc.textWidth() < 0 else max(1., doc.textWidth() - 2 * doc.documentMargin())

    def _line_count(self, record):
        if not record.visible:
            return 0
        if self._document.textWidth() < 0 or self._document._option.wrapMode() in (QTextOption.NoWrap, QTextOption.ManualWrap):
            return record.data.text.count("\u2028") + 1
        return len(self._geometry(record, self._width()).lines)

    def lineCount(self):
        """Return the visual line count of the visible paragraphs."""
        return self._measure()[1]

    def _measure(self):
        if self._measured is None:
            document = self._document
            margin = document.documentMargin()
            width = height = 0.
            lines = 0
            area = self._width()
            for record in document._records:
                if record.visible:
                    geometry = self._geometry(record, area)
                    width = max(width, geometry.width)
                    height += geometry.height
                    lines += len(geometry.lines)
            self._measured = (QSizeF(width + 2 * margin, height + 2 * margin), lines)
        return self._measured

    def documentSize(self):
        """Return the size including document margins."""
        size = self._measure()[0]
        return QSizeF(size.width() if self._document.textWidth() < 0 else self._document.textWidth(), size.height())

    def blockBoundingRect(self, block):
        """Return a block rectangle in document coordinates."""
        if not block.isValid() or block.document() is not self._document or not block.isVisible():
            return QRectF()
        margin = self._document.documentMargin()
        width = self._width()
        y = margin
        for i in range(block.blockNumber()):
            record = self._document._records[i]
            if record.visible:
                y += self._geometry(record, width).height
        geometry = self._geometry(block._record, width)
        return QRectF(margin, y, geometry.width, geometry.height)

    def draw(self, painter, rect=None):
        """Draw the document, culling paragraphs beyond an optional clip."""
        from .guiapplication import QGuiApplication

        app = QGuiApplication.instance()
        palette = app.palette() if isinstance(app, QGuiApplication) else QPalette()
        link = palette.color(QPalette.Link).rgba()
        ink = (QColor(Qt.black) if getattr(painter.device(), "_paper_text", False)
               else palette.color(QPalette.Text)).rgba()
        margin = self._document.documentMargin()
        width, y = self._width(), margin
        painter.save()
        try:
            if rect is not None:
                painter.setClipRect(rect)
            for record in self._document._records:
                if not record.visible:
                    continue
                if rect is not None and y > rect.bottom():
                    break
                geometry = self._geometry(record, width, link_color=link)
                if rect is None or y + geometry.height >= rect.top():
                    geometry.draw(painter, margin, y, ink)
                y += geometry.height
        finally:
            painter.restore()
