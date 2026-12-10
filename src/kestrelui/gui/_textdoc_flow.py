"""Lazy placement of document blocks, containers and table rows."""

from bisect import bisect_left
from dataclasses import dataclass, field
from itertools import accumulate, groupby
from math import ceil, floor

from kestrelui.core._dispatch import _class_method
from kestrelui.core import QPointF, QRectF, Qt

from .pen import QPen
from .textformat import QTextFrameFormat, QTextLength, QTextTableCellFormat


_CELL_BORDER_PROPERTIES = tuple(
    getattr(QTextTableCellFormat, f"TableCell{side}{property_name}")
    for side in ("Top", "Left", "Bottom", "Right")
    for property_name in ("Border", "BorderStyle", "BorderBrush")
)


@dataclass(slots=True)
class Placement:
    number: int
    geometry: object
    x: float
    y: float
    available: float
    cell: object = None
    float_wrap: tuple | None = None

    def rect(self):
        """Return the assigned layout box in document coordinates."""
        return QRectF(self.x, self.y, max(self.geometry.width, self.available or 0.), self.geometry.height)


@dataclass(slots=True)
class Decoration:
    rect: QRectF
    format: object
    edges: tuple = ("top", "left", "bottom", "right")
    cell: object = None
    table_format: object = None

    def draw(self, painter, palette, dx=0., dy=0., selected=False):
        """Paint the background and visible sides of the box."""
        rect = self.rect.translated(dx, dy)
        fmt = self.format
        if fmt is not None and fmt.hasProperty(fmt.BackgroundBrush):
            painter.fillRect(rect, fmt.background())
        elif (self.cell is not None and self.cell.row < self.table_format.headerRowCount()
              and not self.table_format.hasProperty(self.table_format.BackgroundBrush)):
            painter.fillRect(rect, palette.brush(palette.AlternateBase))
        if selected:
            color = palette.color(palette.Highlight)
            color.setAlphaF(.27)
            painter.fillRect(rect, color)
        common = self.table_format if self.cell is not None else fmt
        if common is None:
            return
        options = _PEN_STYLES
        for side in self.edges:
            width, style, brush = common.border(), common.borderStyle(), common.borderBrush()
            if self.cell is not None and fmt is not None:
                name = side.title()
                if fmt.hasProperty(getattr(fmt, f"TableCell{name}Border")):
                    width = getattr(fmt, side + "Border")()
                if fmt.hasProperty(getattr(fmt, f"TableCell{name}BorderStyle")):
                    style = getattr(fmt, side + "BorderStyle")()
                if fmt.hasProperty(getattr(fmt, f"TableCell{name}BorderBrush")):
                    brush = getattr(fmt, side + "BorderBrush")()
            if width <= 0 or style == QTextFrameFormat.BorderStyle_None:
                continue
            painter.setPen(QPen(brush, width, options.get(style, Qt.SolidLine)))
            half = width / 2
            left, top, right, bottom = rect.left() + half, rect.top() + half, rect.right() - half, rect.bottom() - half
            if side in ("top", "bottom"):
                y = top if side == "top" else bottom
                painter.drawLine(QPointF(left, y), QPointF(right, y))
            else:
                x = left if side == "left" else right
                painter.drawLine(QPointF(x, top), QPointF(x, bottom))


_PEN_STYLES = {
    QTextFrameFormat.BorderStyle_Dotted: Qt.DotLine,
    QTextFrameFormat.BorderStyle_Dashed: Qt.DashLine,
    QTextFrameFormat.BorderStyle_DotDash: Qt.DashDotLine,
    QTextFrameFormat.BorderStyle_DotDotDash: Qt.DashDotDotLine,
}


@dataclass(slots=True)
class _Band:
    top: float
    bottom: float
    right: float
    blocks: list = field(default_factory=list)
    decorations: list = field(default_factory=list)
    frames: list = field(default_factory=list)
    floating: bool = False


class DocumentFlow:
    """Index placed geometry as needed for drawing, measurement and hit testing."""

    def __init__(self, layout, width, link=None, direction=None, nowrap=False):
        self.layout = layout
        self.doc = type(layout).document(layout)
        self.width, self.link, self.direction, self.nowrap = width, link, direction, nowrap
        self.margin = _class_method(self.doc, "documentMargin")()
        self.page = _class_method(self.doc, "pageSize")().height()
        self.bands, self._bottoms = [], []
        self.blocks, self.frames = {}, {}
        self._cell_boxes = {}
        self.line_count = 0
        self.right = self.bottom = self._frontier = self.margin
        self.last_number = -1
        self.complete = False
        self._iterator = self._root()

    def _root(self):
        fmt = self.doc._root_format
        x = self.margin + fmt.leftMargin() + fmt.border() + fmt.padding()
        y = self.margin + fmt.topMargin() + fmt.border() + fmt.padding()
        width = None if self.width is None else max(1., self.width - (x - self.margin)
                                                   - fmt.rightMargin() - fmt.border() - fmt.padding())
        yield from self._sequence(range(len(self.doc._records)), 0, x, y, width, paginate=True)
        ending = fmt.bottomMargin() + fmt.border() + fmt.padding()
        if ending > 0:
            yield _Band(self.bottom, self.bottom + ending, self.right + ending)

    def _advance(self):
        band = next(self._iterator, None)
        if band is None:
            self.complete = True
            return
        self.bands.append(band)
        self.bottom = max(band.bottom, self.bottom)
        self._frontier = max(self._frontier, band.top if band.floating else band.bottom)
        self.right = max(band.right, self.right)
        self._bottoms.append(self.bottom)
        for p in band.blocks:
            if p.number not in self.blocks:
                self.blocks[p.number] = p
                self.line_count += len(p.geometry.lines)
            self.last_number = max(self.last_number, p.number)
        for key, rect in band.frames:
            self.frames[key] = self.frames[key].united(rect) if key in self.frames else rect
        for decoration in band.decorations:
            if decoration.cell is not None:
                self._cell_boxes.setdefault(decoration.cell.key, decoration.rect)

    def through(self, y):
        """Measure enough vertical bands to cover the supplied y coordinate."""
        while not self.complete and self._frontier <= y:
            self._advance()

    def finish(self):
        """Measure the rest of the document."""
        while not self.complete:
            self._advance()

    def placement(self, number):
        """Return a visible block's placement, measuring bands as needed."""
        while not self.complete and self.last_number < number and number not in self.blocks:
            self._advance()
        return self.blocks.get(number)

    def visit(self, top, bottom):
        """Yield bands intersecting the vertical range."""
        self.through(bottom)
        first = bisect_left(self._bottoms, top)
        for i in range(first, len(self.bands)):
            band = self.bands[i]
            if band.top > bottom:
                break
            if band.bottom >= top:
                yield band

    def estimated_height(self):
        """Estimate unmeasured height for the interactive scrollbar."""
        height = self.bottom + self.margin
        remaining = len(self.doc._records) - self.last_number - 1
        if not self.complete and remaining > 0:
            height += max(4., (self.bottom - self.margin) / max(1, self.last_number + 1)) * remaining
        return height

    def refresh(self, number):
        """Replace a paragraph in place if its new metrics fit the current band."""
        p = self.blocks.get(number)
        if p is None:
            return number > self.last_number
        geometry = self.layout._geometry(self.doc._records[number], p.available, link_color=self.link,
                                         direction=self.direction, nowrap=self.nowrap, float_wrap=p.float_wrap)
        prior = p.geometry
        if geometry.height != prior.height:
            return False
        # Table boxes already reserve the full assigned width.
        if max(geometry.width, p.available or 0.) != max(prior.width, p.available or 0.):
            return False
        self.line_count += len(geometry.lines) - len(prior.lines)
        p.geometry = geometry
        return True

    def _geometry(self, number, width):
        return self.layout._geometry(self.doc._records[number], width, link_color=self.link,
                                     direction=self.direction, nowrap=self.nowrap)

    def _page_start(self, y):
        return (floor((y - self.margin) / self.page) + 1) * self.page + self.margin

    def _new_page(self, y, height, *, force=False):
        if self.page <= 0:
            return y
        next_y = self._page_start(y)
        boundary = next_y - 2 * self.margin
        if force:
            return y if (y - self.margin) % self.page < 1.e-7 else next_y
        if (0 < height <= self.page - 2 * self.margin and y + height > boundary
                and (y - self.margin) % self.page > 1.e-7):
            return next_y
        return y

    def _sequence(self, numbers, depth, x, y, width, *, paginate=False):
        records = self.doc._records
        floats = []
        stack_bottom = y

        def child(number):
            path = records[number].data.path
            return path[depth] if depth < len(path) else None

        for node, members in groupby(numbers, child):
            if node is None:
                for number in members:
                    if not records[number].visible:
                        continue
                    floats = [(rect, side) for rect, side in floats if rect.bottom() > y]
                    line_width = width if width is not None else (640. if floats else None)
                    geometry = self._geometry(number, line_width)
                    float_wrap = None
                    if floats:
                        left = max((rect.right() - x for rect, side in floats
                                    if side == QTextFrameFormat.FloatLeft), default=0.)
                        right = max((x + line_width - rect.left() for rect, side in floats
                                     if side == QTextFrameFormat.FloatRight), default=0.)
                        narrow = max(1., line_width - left - right)
                        until = max(rect.bottom() for rect, _ in floats)
                        count = sum(y + geometry.top + line.y < until for line in geometry.lines)
                        if count == len(geometry.lines) and y + geometry.height < until:
                            # Lay out just enough narrow lines to reach the float's lower edge,
                            # even when wrapping creates more lines than the wide measurement.
                            narrow_geometry = self._geometry(number, narrow)
                            count = sum(y + narrow_geometry.top + line.y < until for line in narrow_geometry.lines)
                        float_wrap = narrow, count, left
                        geometry = self.layout._geometry(records[number], line_width, link_color=self.link,
                                                         direction=self.direction, nowrap=self.nowrap, float_wrap=float_wrap)
                    if paginate:
                        y = self._new_page(y, geometry.height)
                    p = Placement(number, geometry, x, y, line_width, float_wrap=float_wrap)
                    yield _Band(y, y + geometry.height, p.x + geometry.width, [p])
                    y += geometry.height
            else:
                members = tuple(members)
                if node.rows:
                    y = max(y, stack_bottom)
                    for band in self._table(node, members, depth + 1, x, y, width, paginate):
                        yield band
                        y = band.bottom
                    stack_bottom = max(stack_bottom, y)
                else:
                    if node.format.position() == node.format.InFlow:
                        y = max(y, stack_bottom)
                    band = self._frame(node, members, depth + 1, x, y, width, paginate)
                    yield band
                    stack_bottom = max(stack_bottom, band.bottom)
                    if node.format.position() == node.format.InFlow:
                        y = band.bottom
                    else:
                        floats.append((band.frames[-1][1], node.format.position()))

    def _frame(self, node, members, depth, x, y, available, paginate):
        fmt = node.format
        outer = available if available is not None else 640.
        default = outer if fmt.position() == fmt.InFlow else outer * .35
        width = fmt.width().value(outer) if fmt.width().type() != QTextLength.VariableLength else default
        width = max(1., width - fmt.leftMargin() - fmt.rightMargin())
        inset = max(0., fmt.border() + fmt.padding())
        x += fmt.leftMargin()
        if fmt.position() == fmt.FloatRight:
            x += max(0., outer - width - fmt.leftMargin() - fmt.rightMargin())
        if paginate and fmt.pageBreakPolicy() & fmt.PageBreak_AlwaysBefore:
            y = self._new_page(y, 0., force=True)
        y += fmt.topMargin()
        inner_y = y + inset
        blocks, decorations, frames = [], [], []
        bottom = inner_y
        for band in self._sequence(members, depth, x + inset, inner_y, max(1., width - 2 * inset)):
            bottom = max(bottom, band.bottom)
            blocks.extend(band.blocks)
            decorations.extend(band.decorations)
            frames.extend(band.frames)
        height = max(bottom + inset - y, fmt.height().value(max(0., self.page))
                     if fmt.height().type() != QTextLength.VariableLength else 0.)
        rect = QRectF(x, y, width, height)
        frames.append((node.key, rect))
        end = rect.bottom() + fmt.bottomMargin()
        if paginate and fmt.pageBreakPolicy() & fmt.PageBreak_AlwaysAfter:
            end = self._new_page(end, 0., force=True)
        return _Band(y, end, rect.right(), blocks, [Decoration(rect, fmt), *decorations], frames,
                     fmt.position() != fmt.InFlow)

    def _table_widths(self, fmt, available):
        columns = fmt.columns()
        spacing = 0. if fmt.borderCollapse() else max(0., fmt.cellSpacing())
        area = available if available is not None else 640.
        width = max(1., fmt.width().value(area) - fmt.leftMargin() - fmt.rightMargin())
        border = max(0., fmt.border())
        constraints = (fmt.columnWidthConstraints() + [QTextLength()] * columns)[:columns]
        widths = [None if length.type() == QTextLength.VariableLength else max(1., length.value(width))
                  for length in constraints]
        remainder = width - 2 * border - (columns + 1) * spacing - sum(value or 0. for value in widths)
        variable = widths.count(None)
        widths = [max(1., remainder / variable) if value is None else value for value in widths]
        return widths, spacing, border, sum(widths) + 2 * border + (columns + 1) * spacing

    def _cell_content(self, cell, members, depth, x, width, fmt):
        styles = cell.format
        padding = []
        for side in ("top", "right", "bottom", "left"):
            prop = getattr(styles, "TableCell" + side.title() + "Padding") if styles is not None else None
            value = getattr(styles, side + "Padding")() if styles is not None and styles.hasProperty(prop) else fmt.cellPadding()
            padding.append(max(0., value) + max(0., fmt.border()))
        top, right, bottom, left = padding
        areas = list(self._sequence(members, depth, x + left, top, max(1., width - left - right)))
        height = max((band.bottom for band in areas), default=top) + bottom
        return areas, height

    def _table(self, node, numbers, depth, x, y, available, paginate):
        fmt = node.format
        widths, spacing, border, width = self._table_widths(fmt, available)
        outer = available if available is not None else width
        align = fmt.alignment()
        x += fmt.leftMargin()
        if align & Qt.AlignRight:
            x += max(0., outer - width - fmt.leftMargin() - fmt.rightMargin())
        elif align & Qt.AlignHCenter:
            x += max(0., (outer - width - fmt.leftMargin() - fmt.rightMargin()) / 2)
        starts = tuple(accumulate((x + border + spacing, *(w + spacing for w in widths))))
        rows = [[] for _ in range(node.rows)]
        records = self.doc._records
        for cell, members in groupby(numbers, key=lambda i: records[i].data.path[depth]):
            rows[cell.row].append((cell, tuple(members)))
        # Default grid lines can share the leading edge of each cell. Keep
        # explicitly styled cell edges independent so their paint is preserved.
        shared_grid = fmt.borderCollapse() and not any(
            cell.format is not None and any(cell.format.hasProperty(prop) for prop in _CELL_BORDER_PROPERTIES)
            for cells in rows for cell, _ in cells
        )
        if paginate and fmt.pageBreakPolicy() & fmt.PageBreak_AlwaysBefore:
            y = self._new_page(y, 0., force=True)
        y += fmt.topMargin() + border + spacing
        row = 0
        headers = min(fmt.headerRowCount(), node.rows)
        header_bands = []
        header_height = 0.
        while row < node.rows:
            # A spanning cell and the rows it covers must be measured together.
            stop = row + 1
            contents = []
            index = row
            while index < stop:
                for cell, members in rows[index]:
                    stop = max(stop, cell.row + cell.rows)
                    w = starts[cell.column + cell.columns] - starts[cell.column] - spacing
                    areas, height = self._cell_content(cell, members, depth + 1, starts[cell.column], w, fmt)
                    contents.append((cell, w, areas, height))
                index += 1
            heights = [0.] * (stop - row)
            for cell, _, _, height in sorted(contents, key=lambda entry: entry[0].rows):
                first = cell.row - row
                last = first + cell.rows
                extra = height - sum(heights[first:last]) - (cell.rows - 1) * spacing
                if extra > 0:
                    heights[last - 1] += extra
            edges = tuple(accumulate((0., *(height + spacing for height in heights))))
            height = edges[-1]
            if paginate:
                target = self._new_page(y, height)
                if target > y:
                    y = target
                    if row >= headers and header_bands and header_height + height <= self.page - 2 * self.margin:
                        for header in header_bands:
                            copy = _translate_band(header, y - header.top)
                            yield copy
                            y = copy.bottom
            band = _Band(y, y + height, x + width)
            for cell, w, areas, _ in contents:
                offset = edges[cell.row - row]
                cell_height = edges[cell.row - row + cell.rows] - offset - spacing
                rect = QRectF(starts[cell.column], y + offset, w, cell_height)
                decoration = Decoration(rect, cell.format, cell=cell, table_format=fmt)
                if shared_grid:
                    decoration.edges = (("top",) if cell.row else ()) + (("left",) if cell.column else ())
                band.decorations.append(decoration)
                for part in areas:
                    shifted = _translate_band(part, rect.top(), cell)
                    band.blocks.extend(shifted.blocks)
                    band.decorations.extend(shifted.decorations)
                    band.frames.extend(shifted.frames)
            outer_top = y - border - spacing if row == 0 else y
            outer_bottom = band.bottom + (border if stop == node.rows else 0.)
            outer_rect = QRectF(x, outer_top, width, outer_bottom - outer_top)
            borders = ("left", "right") + (("top",) if row == 0 else ()) + (("bottom",) if stop == node.rows else ())
            band.decorations.insert(0, Decoration(outer_rect, fmt, borders))
            band.frames.append((node.key, outer_rect))
            if stop <= headers:
                header_bands.append(band)
                header_height += height
            if stop == node.rows:
                band.bottom = outer_bottom + fmt.bottomMargin()
                if paginate and fmt.pageBreakPolicy() & fmt.PageBreak_AlwaysAfter:
                    band.bottom = self._new_page(band.bottom, 0., force=True)
            yield band
            y, row = band.bottom, stop

    def page_count(self):
        """Return the number of pages occupied by the flow."""
        self.finish()
        return max(1, ceil((self.bottom + self.margin) / self.page)) if self.page > 0 else 1


def _translate_band(band, dy, cell=None):
    blocks = [Placement(p.number, p.geometry, p.x, p.y + dy, p.available, p.cell or cell, p.float_wrap)
              for p in band.blocks]
    decorations = [Decoration(d.rect.translated(0., dy), d.format, d.edges, d.cell, d.table_format)
                   for d in band.decorations]
    return _Band(band.top + dy, band.bottom + dy, band.right, blocks, decorations,
                 [(key, rect.translated(0., dy)) for key, rect in band.frames])
