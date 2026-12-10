"""Picture-backed print preview and its toolbar dialog."""

from bisect import bisect_right
from enum import IntEnum
from math import isfinite

from kestrelui.core._dispatch import _class_method, _signal
from kestrelui.core import QEvent, QRect, QRectF, QSize, Qt, Signal, delete
from kestrelui.gui import QPageLayout, QPainter, QPrinter
from kestrelui.gui.pagedpaint import _publish
from kestrelui.gui.printer import _RecordingPrinter

from .abstractscrollarea import QAbstractScrollArea
from .dialog import QDialog
from .layout import QHBoxLayout, QVBoxLayout
from .printdialog import QPageSetupDialog, QPrintDialog, _printer_parent
from .spinbox import QSpinBox
from .style import QStyleOption
from .style.kestrel._print import PREVIEW_BACKDROP, PRINT_SHEET, PreviewSeparator, preview_icon, replay_picture
from .toolbutton import QToolButton
from .widget import QWidget


_GAP = 24
_POINTS_TO_LOGICAL = 96 / 72


class _PreviewArea(QAbstractScrollArea):
    def __init__(self, preview):
        self._preview = preview
        self._rows = ()
        self._tops = []
        self._navigating = False
        super().__init__(preview)
        type(self).setFrameShape(self, self.NoFrame)
        _class_method(type(self).viewport(self), "setObjectName")("printPreviewViewport")

    def _metrics(self, size):
        preview = self._preview
        rows = preview._picture_rows
        scale = preview._zoom * _POINTS_TO_LOGICAL
        if rows and preview.zoomMode() != preview.CustomZoom:
            scale = min((size.width() - _GAP * (len(row) + 1)) / sum(w for w, _ in row)
                        for row in rows)
            if preview.zoomMode() == preview.FitInView:
                scale = min(scale, (size.height() - 2 * _GAP) / preview._tallest)
            scale = max(.001, scale)
        return scale, rows

    def _content_ranges(self, size):
        scale, rows = self._metrics(size)
        if not rows:
            return (0, 0), (0, 0)
        width = max(sum(max(1, int(w * scale)) for w, _ in row) + _GAP * (len(row) + 1) for row in rows)
        height = sum(max(1, int(max(h for _, h in row) * scale)) + _GAP for row in rows) + _GAP
        return (0, max(0, width - size.width())), (0, max(0, height - size.height()))

    def _apply_viewport_size(self, size):
        scale, rows = self._metrics(size)
        self._rows, self._tops = [], []
        top = _GAP
        for row in rows:
            sizes = [(max(1, int(w * scale)), max(1, int(h * scale))) for w, h in row]
            width = sum(w for w, _ in sizes) + (len(row) - 1) * _GAP
            height = max(h for _, h in sizes)
            left = max(_GAP, (size.width() - width) // 2)
            rects = []
            for w, h in sizes:
                rects.append(QRect(left, top, w, h))
                left += w + _GAP
            self._rows.append(rects)
            self._tops.append(top)
            top += height + _GAP
        if rows:
            self._preview._zoom = scale / _POINTS_TO_LOGICAL
        for bar, length in ((type(self).horizontalScrollBar(self), size.width()), (type(self).verticalScrollBar(self), size.height())):
            bar.setPageStep(length)
            bar.setSingleStep(32)
        _class_method(type(self).viewport(self), "update")()

    def reflow(self):
        self._layout_viewport()
        type(self).go_to_page(self, self._preview.currentPage())

    def go_to_page(self, page):
        if page and self._tops:
            self._navigating = True
            try:
                row = (page - 1) // self._preview._columns
                type(self).verticalScrollBar(self).setValue(self._tops[row] - _GAP)
            finally:
                self._navigating = False

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        if not self._navigating and not self._arranging_scroll_area and dy and self._tops:
            row = max(0, bisect_right(self._tops, type(self).verticalScrollBar(self).value() + _GAP) - 1)
            if type(self).verticalScrollBar(self).value() == type(self).verticalScrollBar(self).maximum():
                row = len(self._tops) - 1
            preview = self._preview
            if (preview._current - 1) // preview._columns != row:
                preview._current = row * preview._columns + 1
                _signal(preview, "previewChanged").emit()

    def resizeEvent(self, event):
        old_zoom = self._preview._zoom
        super().resizeEvent(event)
        type(self).go_to_page(self, self._preview.currentPage())
        if self._preview._zoom != old_zoom:
            _signal(self._preview, "previewChanged").emit()

    def viewportEvent(self, event):
        if event.type() != QEvent.Paint:
            return super().viewportEvent(event)
        viewport = type(self).viewport(self)
        option = QStyleOption()
        option.initFrom(viewport)
        with QPainter(viewport) as painter:
            style = type(viewport).style(viewport)
            style.drawControl(PREVIEW_BACKDROP, option, painter, viewport)
            x = type(self).horizontalScrollBar(self).value()
            y = type(self).verticalScrollBar(self).value()
            damage = event.rect().translated(x, y)
            start = max(0, bisect_right(self._tops, damage.top()) - 1)
            for row in range(start, len(self._rows)):
                if self._tops[row] > damage.bottom():
                    break
                for column, rect in enumerate(self._rows[row]):
                    if rect.intersects(damage):
                        option.rect = rect.translated(-x, -y)
                        picture = self._preview._pages[row * self._preview._columns + column]
                        style.drawControl(PRINT_SHEET, option, painter, viewport)
                        replay_picture(painter, option.rect, picture)
        return True


@_publish
class QPrintPreviewWidget(QWidget):
    """Render printable content from one recorded Skia picture per page."""

    class ZoomMode(IntEnum):
        """Choose an explicit scale or fit the current row to the viewport."""
        CustomZoom, FitToWidth, FitInView = range(3)

    class ViewMode(IntEnum):
        """Arrange sheets in one, two, or three columns."""
        SinglePageView, FacingPagesView, AllPagesView = range(3)

    paintRequested = Signal(QPrinter)
    previewChanged = Signal()

    def __init__(self, printer=None, parent=None, flags=Qt.WindowType(0)):
        if not isinstance(printer, QPrinter) and isinstance(parent, int):
            flags, parent = parent, None
        self._printer, parent = _printer_parent(printer, parent)
        super().__init__(parent, flags)
        self._pages = ()
        self._picture_rows = ()
        self._tallest = 0
        self._columns = 1
        self._current = 0
        self._zoom = 1.
        self._zoom_mode = self.FitInView
        self._view_mode = self.SinglePageView
        self._loaded = self._recording = False
        self._area = _PreviewArea(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._area)

    def sizeHint(self):
        """Return the preferred space for a page and its surrounding backdrop."""
        return QSize(640, 480)

    def showEvent(self, event):
        """Request the first set of pages on initial show."""
        super().showEvent(event)
        if not self._loaded:
            type(self).updatePreview(self)

    def pageCount(self):
        """Return the number of recorded sheets."""
        return len(self._pages)

    def currentPage(self):
        """Return the one-based current page, or zero for an empty preview."""
        return self._current

    def setCurrentPage(self, page):
        """Scroll to an existing page and make it current."""
        page = int(page)
        if 1 <= page <= type(self).pageCount(self) and page != self._current:
            self._current = page
            self._area.go_to_page(page)
            _signal(self, "previewChanged").emit()

    def zoomFactor(self):
        """Return the logical display scale relative to actual size at 96 DPI."""
        return self._zoom

    def setZoomFactor(self, factor):
        """Choose custom zoom at a positive, finite factor."""
        factor = float(factor)
        if not isfinite(factor) or factor <= 0:
            return
        factor = min(100., max(.01, factor))
        if self._zoom_mode != self.CustomZoom or self._zoom != factor:
            self._zoom, self._zoom_mode = factor, self.CustomZoom
            self._area.reflow()
            _signal(self, "previewChanged").emit()

    def zoomIn(self, factor=1.1):
        """Multiply the zoom by factor."""
        type(self).setZoomFactor(self, self._zoom * factor)

    def zoomOut(self, factor=1.1):
        """Divide the zoom by a positive factor."""
        if factor > 0:
            type(self).setZoomFactor(self, self._zoom / factor)

    def zoomMode(self):
        """Return the current zoom policy."""
        return self._zoom_mode

    def setZoomMode(self, mode):
        """Set the policy for fitting recorded sheets."""
        mode = self.ZoomMode(mode)
        if mode != self._zoom_mode:
            self._zoom_mode = mode
            self._area.reflow()
            _signal(self, "previewChanged").emit()

    def fitToWidth(self):
        """Fit a row of sheets to the viewport width."""
        type(self).setZoomMode(self, self.FitToWidth)

    def fitInView(self):
        """Fit a complete row of sheets to the viewport."""
        type(self).setZoomMode(self, self.FitInView)

    def viewMode(self):
        """Return the page arrangement."""
        return self._view_mode

    def setViewMode(self, mode):
        """Change between single, facing, and overview rows."""
        mode = self.ViewMode(mode)
        if mode != self._view_mode:
            self._view_mode = mode
            self._columns = int(mode) + 1
            self._group_pages()
            self._area.reflow()
            _signal(self, "previewChanged").emit()

    def setSinglePageViewMode(self):
        """Arrange one sheet per row."""
        type(self).setViewMode(self, self.SinglePageView)

    def setFacingPagesViewMode(self):
        """Arrange two sheets side by side."""
        type(self).setViewMode(self, self.FacingPagesView)

    def setAllPagesViewMode(self):
        """Arrange an overview with up to three sheets per row."""
        type(self).setViewMode(self, self.AllPagesView)

    def orientation(self):
        """Return the configured printer orientation."""
        return self._printer.pageLayout().orientation()

    def setOrientation(self, orientation):
        """Change the printer orientation and request a fresh preview."""
        if orientation != type(self).orientation(self):
            self._printer.setPageOrientation(orientation)
            type(self).updatePreview(self)

    def setPortraitOrientation(self):
        """Use portrait paper and regenerate the preview."""
        type(self).setOrientation(self, QPageLayout.Portrait)

    def setLandscapeOrientation(self):
        """Use landscape paper and regenerate the preview."""
        type(self).setOrientation(self, QPageLayout.Landscape)

    def _group_pages(self):
        sizes = [(page.cullRect().width(), page.cullRect().height()) for page in self._pages]
        self._picture_rows = [sizes[i:i + self._columns] for i in range(0, len(sizes), self._columns)]
        self._tallest = max((h for _, h in sizes), default=0)

    def updatePreview(self):
        """Emit paintRequested with a fresh recording device and replace the preview."""
        if self._recording:
            return
        self._recording = True
        try:
            printer = _RecordingPrinter(self._printer)
            _signal(self, "paintRequested").emit(printer)
            self._pages = tuple(printer.pages)
            self._current = min(max(1, self._current), type(self).pageCount(self))
            self._loaded = True
            self._group_pages()
            self._area.reflow()
        finally:
            self._recording = False
        _signal(self, "previewChanged").emit()

    def print_(self):
        """Request painting to the associated output printer."""
        previous = self._printer._preview_page
        self._printer._preview_page = self._current
        try:
            _signal(self, "paintRequested").emit(self._printer)
        finally:
            self._printer._preview_page = previous


class QPrintPreviewDialog(QDialog):
    """Preview and navigate print pages, adjust page setup, and print."""

    paintRequested = Signal(QPrinter)

    def __init__(self, printer=None, parent=None, flags=Qt.WindowType(0)):
        if not isinstance(printer, QPrinter) and isinstance(parent, int):
            flags, parent = parent, None
        self._printer, parent = _printer_parent(printer, parent)
        super().__init__(parent, flags)
        type(self).setWindowTitle(self, "Print Preview")
        self._preview = QPrintPreviewWidget(self._printer, self)
        self._preview.setObjectName("printPreview")
        self._preview.paintRequested.connect(_signal(self, "paintRequested"))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        toolbar = QHBoxLayout()
        toolbar.setSpacing(4)
        layout.addLayout(toolbar)
        layout.addWidget(self._preview, 1)
        self._tools = {}
        preview = self._preview

        def tool(name, glyph, help_text, slot, checkable=False):
            button = QToolButton(self)
            button.setObjectName(name)
            button.setText(help_text)
            button.setToolTip(help_text)
            button.setAutoRaise(True)
            button.setCheckable(checkable)
            button.setFixedSize(32, 32)
            button.setIconSize(QSize(20, 20))
            button.clicked.connect(slot)
            toolbar.addWidget(button)
            self._tools[name] = button, glyph

        tool("fitWidth", "fit-width", "Fit width", preview.fitToWidth, True)
        tool("fitPage", "fit-page", "Fit page", preview.fitInView, True)
        tool("zoomIn", "zoom-in", "Zoom in", lambda: preview.zoomIn())
        tool("zoomOut", "zoom-out", "Zoom out", lambda: preview.zoomOut())
        toolbar.addWidget(PreviewSeparator(self))
        tool("portrait", "page-portrait", "Portrait", preview.setPortraitOrientation, True)
        tool("landscape", "page-landscape", "Landscape", preview.setLandscapeOrientation, True)
        toolbar.addWidget(PreviewSeparator(self))
        tool("firstPage", "first-page", "First page", lambda: preview.setCurrentPage(1))
        tool("previousPage", "chevron-left", "Previous page", lambda: preview.setCurrentPage(preview.currentPage() - 1))
        self._page_spin = QSpinBox(self)
        self._page_spin.setObjectName("pageSpin")
        self._page_spin.setToolTip("Page number")
        self._page_spin.setFixedWidth(76)
        toolbar.addWidget(self._page_spin)
        self._page_spin.valueChanged.connect(preview.setCurrentPage)
        tool("nextPage", "chevron-right", "Next page", lambda: preview.setCurrentPage(preview.currentPage() + 1))
        tool("lastPage", "last-page", "Last page", lambda: preview.setCurrentPage(preview.pageCount()))
        toolbar.addWidget(PreviewSeparator(self))
        tool("singlePage", "single-page", "Single page", preview.setSinglePageViewMode, True)
        tool("facingPages", "facing-pages", "Facing pages", preview.setFacingPagesViewMode, True)
        tool("allPages", "all-pages", "All pages", preview.setAllPagesViewMode, True)
        toolbar.addStretch()
        toolbar.addWidget(PreviewSeparator(self))
        tool("pageSetup", "page-setup", "Page setup", self._page_setup)
        tool("print", "print", "Print", self._print)
        for button, _ in self._tools.values():
            if button.isCheckable():
                button.clicked.connect(self._sync_toolbar)
        preview.previewChanged.connect(self._sync_toolbar)
        self._set_icons()
        self._sync_toolbar()

    def changeEvent(self, event):
        """Refresh glyph colors whenever the dialog palette changes."""
        super().changeEvent(event)
        if event.type() == QEvent.PaletteChange and hasattr(self, "_tools"):
            self._set_icons()

    def _set_icons(self):
        for button, glyph in self._tools.values():
            button.setIcon(preview_icon(glyph, type(self).palette(self)))

    def _sync_toolbar(self):
        preview = self._preview
        count, page = preview.pageCount(), preview.currentPage()
        old = self._page_spin.blockSignals(True)
        self._page_spin.setRange(int(bool(count)), count)
        self._page_spin.setValue(page)
        self._page_spin.setEnabled(count > 1)
        self._page_spin.blockSignals(old)
        for name, checked in (
            ("fitWidth", preview.zoomMode() == preview.FitToWidth),
            ("fitPage", preview.zoomMode() == preview.FitInView),
            ("portrait", preview.orientation() == QPageLayout.Portrait),
            ("landscape", preview.orientation() == QPageLayout.Landscape),
            ("singlePage", preview.viewMode() == preview.SinglePageView),
            ("facingPages", preview.viewMode() == preview.FacingPagesView),
            ("allPages", preview.viewMode() == preview.AllPagesView),
        ):
            self._tools[name][0].setChecked(checked)
        for name, enabled in (
            ("firstPage", page > 1), ("previousPage", page > 1),
            ("nextPage", page < count), ("lastPage", page < count),
            ("print", count > 0),
        ):
            self._tools[name][0].setEnabled(enabled)

    def _page_setup(self):
        dialog = QPageSetupDialog(self._printer, self)
        try:
            if dialog.exec() == dialog.Accepted:
                self._preview.updatePreview()
        finally:
            delete(dialog)

    def _print(self):
        dialog = QPrintDialog(self._printer, self)
        dialog.setMinMax(1, self._preview.pageCount())
        try:
            if dialog.exec() == dialog.Accepted:
                self._preview.print_()
                self._preview.updatePreview()
        finally:
            delete(dialog)
