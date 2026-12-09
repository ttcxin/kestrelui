"""Viewport geometry and line scrolling for the document editors."""

from bisect import bisect_left
from collections import OrderedDict
from itertools import accumulate
from math import ceil

from kiteui.core import QPointF, QRect, QRectF, Qt
from kiteui.gui import QPalette, QTextCursor

from .style.kite._base import INPUT_PADDING


class _VisualLines:
    """Map scrollbar lines to blocks using sparse corrections to one line per block."""

    def __init__(self):
        self.clear()

    def clear(self):
        self._extra = {}
        self._keys = None

    def set(self, block, count):
        extra = count - 1
        if self._extra.get(block, 0) == extra:
            return
        if extra:
            self._extra[block] = extra
        else:
            self._extra.pop(block, None)
        self._keys = None

    def _prepare(self):
        if self._keys is None:
            self._keys = sorted(self._extra)
            self._prefix = [0, *accumulate(self._extra[key] for key in self._keys)]

    def start(self, block):
        self._prepare()
        return block + self._prefix[bisect_left(self._keys, block)]

    def locate(self, row, count):
        self._prepare()
        if not self._keys:
            return min(row, count - 1), 0
        lo, hi = 0, count
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if self.start(mid) <= row:
                lo = mid
            else:
                hi = mid
        return lo, row - self.start(lo)


class _TextEditView:
    def _init_view(self):
        self._width_key = None
        self._content_width = None
        self._widest = 0.
        self._visual_lines = _VisualLines()
        self._scroll_page = 1
        self._last_top = None
        self._view_cache = OrderedDict()
        self._palette_link = None
        self._width_metrics = {}
        self._layout_blocks_last_paint = 0
        self._setup_view(self.viewport())

    def _setup_view(self, viewport):
        viewport._clips_focus_ring = True
        viewport.setMouseTracking(True)
        viewport.setCursor(Qt.IBeamCursor)

    def setupViewport(self, viewport):
        """Configure clipping and pointer tracking on the replacement viewport."""
        self._setup_view(viewport)

    def _horizontal_pad(self):
        return max(0., INPUT_PADDING - self.frameWidth() + self._doc.documentMargin() - 4.)

    def _paragraph_geometry(self, record, composing=False):
        direction = Qt.RightToLeft if self.layoutDirection() == Qt.RightToLeft else None
        preedit = None
        if composing and self._preedit and record.number == self._cursor.blockNumber():
            preedit = (self._cursor.positionInBlock(), self._preedit, self._preedit_pos)
        data = record.data
        styled = bool(data.runs or record.highlight or data.format is not None or data.char_format is not None)
        link = self._palette_link if styled else None
        key = (self._width_key, id(data) if styled else data.text, id(record.highlight) if styled else None, link)
        cached = self._view_cache.get(key) if preedit is None else None
        if cached is None:
            geometry = self._doc.documentLayout()._geometry(
                record, self._content_width, preedit, link, direction, nowrap=self._wrap_mode == self.NoWrap)
            if preedit is None:
                self._view_cache[key] = (data, record.highlight, geometry)
                if len(self._view_cache) > 768:
                    self._view_cache.popitem(last=False)
        else:
            self._view_cache.move_to_end(key)
            geometry = cached[2]
        if preedit is None:
            self._visual_lines.set(record.number, len(geometry.lines) if record.visible else 0)
            self._widest = max(self._widest, geometry.width)
        return geometry

    def _clear_view_metrics(self):
        self._width_key = None
        self._last_top = None
        self._visual_lines.clear()
        self._width_metrics.clear()
        self._view_cache.clear()
        self._widest = 0.

    def _configure_width(self, width):
        document = self._doc
        content = width - 2 * self._horizontal_pad() - 1.
        if self._wrap_mode == getattr(self, "FixedPixelWidth", None):
            content = self._fixed_width
        elif self._wrap_mode == getattr(self, "FixedColumnWidth", None):
            content = self._fixed_width * self.fontMetrics().horizontalAdvance("M")
        content = max(1., content)
        key = (content, self._wrap_mode, self.layoutDirection(), document.documentLayout()._generation)
        if self._width_key != key:
            if self._width_key is not None:
                self._width_metrics[self._width_key] = self._visual_lines, self._widest
            self._width_key = key
            self._content_width = content
            self._visual_lines, self._widest = self._width_metrics.get(key, (_VisualLines(), 0.))
            if len(self._width_metrics) > 6:
                self._width_metrics.clear()
            self._last_top = None

    def _ranges_for_view(self, size, top, line):
        # Layout at most the current viewport. Line counts are refined when a
        # previously unseen block scrolls into view.
        typical = None
        for record, geom, y in self._rows(top, line, size.height()):
            if typical is None:
                typical = geom.tops[1] - geom.tops[0]
        if typical is None:
            typical = self.fontMetrics().lineSpacing()
        page = max(1, int((size.height() - self._doc.documentMargin()) / max(1., typical)))
        return self._scroll_ranges(size, page), page

    def _scroll_ranges(self, size, page):
        total = self._visual_lines.start(self._doc.blockCount())
        v_max = max(0, total - (1 if self._center_on_scroll else page))
        h_max = (max(0, ceil(self._widest + 2 * self._horizontal_pad() + 1 - size.width()))
                 if self._wrap_mode != self.WidgetWidth else 0)
        return (0, h_max), (0, v_max)

    def _content_ranges(self, size):
        if not hasattr(self, "_doc"):
            return super()._content_ranges(size)
        self._configure_width(size.width())
        ranges, self._scroll_page = self._ranges_for_view(size, *self._top_location())
        return ranges

    def _apply_viewport_size(self, size):
        if not hasattr(self, "_doc"):
            return
        self._doc._width = self._content_width + 2 * self._doc.documentMargin()
        self.verticalScrollBar().setPageStep(self._scroll_page)
        self.horizontalScrollBar().setPageStep(max(1, size.width() - 16))
        self.viewport().update()
        self.updateRequest.emit(self.viewport().rect(), 0)

    def _top_location(self):
        if self._last_top is None or self._last_top[0] != self.verticalScrollBar().value():
            value = self.verticalScrollBar().value()
            number, line = self._visual_lines.locate(value, self._doc.blockCount())
            self._last_top = value, number, line
        return self._last_top[1:]

    def _rows(self, number, line, limit, *, composing=False):
        blocks = self._doc._records
        y = self._doc.documentMargin() if (number, line) == (0, 0) else 0.
        for index in range(number, len(blocks)):
            record = blocks[index]
            if not record.visible:
                self._visual_lines.set(index, 0)
                continue
            geom = self._paragraph_geometry(record, composing)
            if index == number and line:
                y -= geom.top + geom.tops[min(line, len(geom.lines) - 1)]
            yield record, geom, y
            y += geom.height
            if y >= limit:
                break

    def _visible_rows(self, *, composing=False):
        return self._rows(*self._top_location(), self.viewport().height(), composing=composing)

    def _set_top(self, row):
        self.verticalScrollBar().setValue(row)

    def scrollContentsBy(self, dx, dy):
        """Scroll by visual lines vertically and by logical pixels horizontally."""
        if not hasattr(self, "_visual_lines"):
            return
        old = self._last_top
        self._last_top = None
        if dy and not self._arranging_scroll_area:
            size = self.viewport().size()
            top, line = self._top_location()
            for _ in self._rows(top, line, size.height()):
                pass
            horizontal, vertical = self._scroll_ranges(size, self._scroll_page)
            if (horizontal[1] != self.horizontalScrollBar().maximum()
                    or vertical[1] != self.verticalScrollBar().maximum()):
                self._layout_viewport()
        self.viewport().update()
        offset = 0
        if dy and old:
            number, line = self._top_location()
            if number == old[1]:
                geometry = self._paragraph_geometry(self._doc._records[number])
                offset = round(geometry.tops[min(old[2], len(geometry.lines) - 1)]
                               - geometry.tops[min(line, len(geometry.lines) - 1)])
            else:
                offset = dy * self.fontMetrics().lineSpacing()
        self.updateRequest.emit(self.viewport().rect(), offset)

    def firstVisibleBlock(self):
        """Return the first visible paragraph at the top of the viewport."""
        number, _ = self._top_location()
        block = self._doc.findBlockByNumber(number)
        while block.isValid() and not block.isVisible():
            block = block.next()
        return block

    def contentOffset(self):
        """Return the viewport translation for block geometry."""
        number, line = self._top_location()
        offset = self._doc.documentMargin() if (number, line) == (0, 0) else 0.
        if line:
            geometry = self._paragraph_geometry(self._doc._records[number])
            offset -= geometry.top + geometry.tops[min(line, len(geometry.lines) - 1)]
        return QPointF(self._horizontal_pad() - self.horizontalScrollBar().value(), offset)

    def blockBoundingRect(self, block):
        """Return a paragraph's bounds in its own coordinates."""
        if block.document() is not self._doc or not block.isVisible():
            return QRectF()
        geometry = self._paragraph_geometry(block._record)
        return QRectF(0, 0, geometry.width, geometry.height)

    def blockBoundingGeometry(self, block):
        """Return content-relative bounds, measured from the first visible block."""
        if block.document() is not self._doc or not block.isVisible():
            return QRectF()
        first = self.firstVisibleBlock().blockNumber()
        number = block.blockNumber()
        low, high = sorted((first, number))
        if high - low > 256:
            height = (self._visual_lines.start(high) - self._visual_lines.start(low)) * self.fontMetrics().lineSpacing()
        else:
            height = sum(self._paragraph_geometry(self._doc._records[i]).height for i in range(low, high)
                         if self._doc._records[i].visible)
        return self.blockBoundingRect(block).translated(0, height if number >= first else -height)

    def cursorForPosition(self, pos):
        """Return a cursor at the nearest caret to a viewport-local point."""
        cursor = QTextCursor(self._doc)
        cursor._view = self._view_ref
        x, y = pos.x(), pos.y()
        result = None
        for record, geom, top in self._visible_rows(composing=True):
            result = record, geom, top
            if y < top + geom.height:
                break
        if result is None:
            return cursor
        record, geom, top = result
        local_y = y - top - geom.top
        local_x = x - self._horizontal_pad() + self.horizontalScrollBar().value() - geom.left
        offset = geom.engine.hitTest(local_x, local_y)
        visual_line = geom.engine.lineAt(local_y)
        if geom.engine.preeditCursor is not None:
            preedit_at = self._cursor.positionInBlock()
            if offset > preedit_at:
                offset = max(preedit_at, offset - len(self._preedit))
        cursor.setPosition(self._doc._positions.start(record.number) + offset)
        if geom.engine.lineForIndex(offset) != visual_line:
            cursor._line_hint = visual_line
        return cursor

    def _cursor_line(self, cursor, composing=False):
        geom = self._paragraph_geometry(cursor.block()._record, composing=composing)
        local = cursor.positionInBlock()
        if composing and geom.engine.preeditCursor is not None:
            local = geom.engine.preeditCursor
        hint = None if geom.engine.preeditCursor is not None else cursor._line_hint
        line = geom.engine.lineForIndex(local) if hint is None else min(hint, len(geom.lines) - 1)
        return geom, local, line

    def _caret_geometry(self, cursor):
        if cursor.document() is not self._doc:
            return QRectF()
        geom, local, line = self._cursor_line(cursor, composing=cursor is self._cursor)
        top, _ = self._top_location()
        height = 0.
        number = cursor.blockNumber()
        if abs(number - top) > 256:
            height = (self._visual_lines.start(number) - self._visual_lines.start(top)) * self.fontMetrics().lineSpacing()
        else:
            low, high = sorted((number, top))
            height = sum(self._paragraph_geometry(self._doc._records[i]).height for i in range(low, high)
                         if self._doc._records[i].visible)
            if number < top:
                height = -height
        offset = self.contentOffset()
        x = QTextCursor._line_x(geom, local, line)
        if self._overwrite and not self._preedit:
            end = geom.engine.nextCursorPosition(local)
            rects = geom.engine.selectionRects(local, end)
            width = rects[0][2] if rects else 1.
            if rects:
                x = rects[0][0]
        else:
            width = 1.
        return QRectF(offset.x() + geom.left + x, offset.y() + height + geom.top + geom.tops[line],
                      width, geom.tops[line + 1] - geom.tops[line])

    def cursorRect(self, cursor=None):
        """Return the caret rectangle in viewport coordinates."""
        rect = self._caret_geometry(self._cursor if cursor is None else cursor)
        return QRect(round(rect.x()), round(rect.y()), round(rect.width()), round(rect.height()))

    def ensureCursorVisible(self):
        """Scroll just enough to bring the caret into the viewport."""
        if not hasattr(self, "_cursor"):
            return
        geom, local, line = self._cursor_line(self._cursor, composing=True)
        number = self._cursor.blockNumber()
        row = self._visual_lines.start(number) + line
        top = self.verticalScrollBar().value()
        if self._center_on_scroll and not top <= row < top + self._scroll_page:
            self.centerCursor()
        elif row < top:
            self._set_top(row)
        elif row >= top + self._scroll_page:
            target = row - self._scroll_page + 1
            if target > self.verticalScrollBar().maximum():
                self._layout_viewport()
            self._set_top(target)
        if self._wrap_mode != self.WidgetWidth:
            hbar = self.horizontalScrollBar()
            x = self._horizontal_pad() + geom.left + QTextCursor._line_x(geom, local, line)
            if x < hbar.value():
                hbar.setValue(max(0, round(x - self._horizontal_pad())))
            elif x >= hbar.value() + self.viewport().width() - self._horizontal_pad():
                target = ceil(x + self._horizontal_pad() + 1 - self.viewport().width())
                if target > hbar.maximum():
                    self._layout_viewport()
                hbar.setValue(target)

    def centerCursor(self):
        """Center the caret vertically whenever the scroll range allows it."""
        _, _, line = self._cursor_line(self._cursor, composing=True)
        row = self._visual_lines.start(self._cursor.blockNumber()) + line
        self._set_top(max(0, row - self._scroll_page // 2))
