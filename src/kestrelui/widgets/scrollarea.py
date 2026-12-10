"""Scrollable presentation of a single child widget."""

from kestrelui.core import QEvent, QPoint, QRect, QSize, Qt, delete

from .abstractscrollarea import QAbstractScrollArea
from .layout import QWidgetItem
from .layouts.items import _axis_spec


class QScrollArea(QAbstractScrollArea):
    """Show a large child in a viewport and expose it through scrolling."""

    def __init__(self, parent=None):
        self._widget = None
        self._resizable = False
        self._alignment = Qt.AlignmentFlag(0)
        super().__init__(parent)
        self._kestrel_app.focusChanged.connect(self._ensure_focused_visible)

    def widget(self):
        """Return the child currently displayed in the viewport."""
        return self._widget

    def setWidget(self, widget):
        """Take ownership of a child, deleting any previously installed child."""
        if widget is None or widget is self._widget:
            return
        if widget is self or widget is self.viewport() or widget.isAncestorOf(self):
            raise ValueError("scroll content must be distinct from the scroll area and its viewport")
        preferred = widget.sizeHint() if not widget._explicit_size else None
        old = self.takeWidget()
        if old is not None:
            delete(old)
        widget.setParent(self.viewport())
        self._widget = widget
        widget.destroyed.connect(self._widget_destroyed)
        widget.installEventFilter(self)
        widget.setAutoFillBackground(True)
        if preferred is not None and preferred.isValid():
            widget.resize(preferred)
        type(widget).show(widget)
        self._layout_viewport()
        self.updateGeometry()

    def _widget_destroyed(self, obj=None):
        self._widget = None
        self._layout_viewport()
        self.updateGeometry()

    def takeWidget(self):
        """Detach the current child and transfer ownership to the caller."""
        widget = self._widget
        if widget is not None:
            self._widget = None
            widget.destroyed.disconnect(self._widget_destroyed)
            widget.removeEventFilter(self)
            widget.setParent(None)
            self._layout_viewport()
            self.updateGeometry()
        return widget

    def setupViewport(self, viewport):
        """Transfer installed content into a new viewport."""
        super().setupViewport(viewport)
        if self._widget is not None:
            self._widget.setParent(viewport)
            type(self._widget).show(self._widget)

    def widgetResizable(self):
        """Return whether the area should resize its child to fit."""
        return self._resizable

    def setWidgetResizable(self, resizable):
        """Choose whether the content follows the viewport size."""
        self._resizable = bool(resizable)
        self._layout_viewport()
        self.updateGeometry()

    def alignment(self):
        """Return the content alignment when smaller than the viewport."""
        return self._alignment

    def setAlignment(self, alignment):
        """Align content inside any space it does not fill."""
        self._alignment = Qt.AlignmentFlag(alignment)
        self._position_content()

    def _desired_content_size(self, viewport_size):
        widget = self._widget
        if widget is None:
            return QSize(0, 0)
        if not self._resizable:
            return widget.size()
        item = QWidgetItem(widget)
        if item.isEmpty():
            size = QSize(0, 0)
        else:
            horizontal, vertical = (_axis_spec(item, axis) for axis in range(2))
            size = QSize(
                min(horizontal.maximum, max(horizontal.minimum, viewport_size.width())),
                min(vertical.maximum, max(vertical.minimum, viewport_size.height())),
            )
        if widget.hasHeightForWidth():
            height = item.minimumHeightForWidth(size.width())
            size.setHeight(min(widget.maximumHeight(), max(size.height(), height)))
        return size

    def _content_ranges(self, size):
        desired = self._desired_content_size(size)
        return (0, max(0, desired.width() - size.width())), (0, max(0, desired.height() - size.height()))

    def _apply_viewport_size(self, size):
        self.horizontalScrollBar().setPageStep(size.width())
        self.verticalScrollBar().setPageStep(size.height())
        if self._widget is not None and self._resizable:
            self._widget.resize(self._desired_content_size(size))

    def _position_content(self):
        widget = self._widget
        if widget is None:
            return
        viewport = self.viewport().rect()
        aligned = self.style().alignedRect(self.layoutDirection(), self._alignment, widget.size(), viewport)
        x = self.horizontalScrollBar().value()
        y = self.verticalScrollBar().value()
        if self.layoutDirection() == Qt.RightToLeft:
            x = self.horizontalScrollBar().maximum() - x
        widget.move(aligned.x() if widget.width() <= viewport.width() else -x,
                    aligned.y() if widget.height() <= viewport.height() else -y)

    def scrollContentsBy(self, dx, dy):
        """Move the child without resizing it or running its layout."""
        if not self._arranging_scroll_area:
            self._position_content()

    @staticmethod
    def _visible_offset(start, end, margin, current, length):
        margin = max(0, min(int(margin), max(0, (length - 1) // 2)))
        if end - start + 1 + 2 * margin > length:
            return (start + end + 1 - length) // 2
        if start - margin < current:
            return start - margin
        if end + margin >= current + length:
            return end + margin + 1 - length
        return current

    def _ensure_rect(self, rect, xmargin, ymargin):
        if self._widget is None:
            return
        hbar, vbar = self.horizontalScrollBar(), self.verticalScrollBar()
        viewport = self.viewport()
        rtl = self.layoutDirection() == Qt.RightToLeft
        x = hbar.maximum() - hbar.value() if rtl else hbar.value()
        x = self._visible_offset(rect.left(), rect.right(), xmargin, x, viewport.width())
        y = self._visible_offset(rect.top(), rect.bottom(), ymargin, vbar.value(), viewport.height())
        hbar.setValue(hbar.maximum() - x if rtl else x)
        vbar.setValue(y)

    def ensureVisible(self, x, y, xmargin=50, ymargin=50):
        """Scroll enough to expose a point in child coordinates."""
        self._ensure_rect(QRect(int(x), int(y), 1, 1), xmargin, ymargin)

    def ensureWidgetVisible(self, child, xmargin=50, ymargin=50):
        """Scroll enough to expose a descendant of the content widget."""
        if self._widget is not None and (child is self._widget or self._widget.isAncestorOf(child)):
            self._ensure_rect(QRect(child.mapTo(self._widget, QPoint()), child.size()), xmargin, ymargin)

    def _ensure_focused_visible(self, old, new):
        if new is not None and self.isVisible() and self._widget is not None and self._widget.isAncestorOf(new):
            bounds = QRect(new.mapTo(self.viewport(), QPoint()), new.size())
            if not self.viewport().rect().contains(bounds):
                self.ensureWidgetVisible(new)

    def viewportSizeHint(self):
        """Return the preferred content size."""
        if self._widget is None:
            return super().viewportSizeHint()
        size = self._widget.sizeHint() if self._resizable else self._widget.size()
        return size if size.isValid() else self._widget.size()

    def eventFilter(self, watched, event):
        """Update scroll extents on content resize or layout changes."""
        if watched is self._widget:
            if event.type() == QEvent.ParentChange and watched.parentWidget() is not self.viewport():
                self._widget = None
                watched.destroyed.disconnect(self._widget_destroyed)
                watched.removeEventFilter(self)
                self._layout_viewport()
                self.updateGeometry()
            elif event.type() in (QEvent.Resize, QEvent.LayoutRequest):
                self._layout_viewport()
                self.updateGeometry()
        return super().eventFilter(watched, event)
