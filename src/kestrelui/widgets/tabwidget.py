"""A tab bar paired with stacked page widgets."""

from enum import IntEnum

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QRect, QSize, Qt, Signal

from .shortcut import QShortcut
from .stackedwidget import QStackedWidget
from .style import QStyle, QStyleOptionTabWidgetFrame, QStylePainter
from .tabbar import QTabBar
from .widget import QWidget


class _TabWidgetBar(QTabBar):
    def updateGeometry(self):
        """Refresh the owning tab widget when the bar's size hint changes."""
        super().updateGeometry()
        owner = type(self).parentWidget(self)
        if owner is not None and getattr(owner, "_bar", None) is self and hasattr(owner, "_stack"):
            owner._layout_pages()
            type(owner).updateGeometry(owner)

    def setDrawBase(self, drawTheBase):
        """Invalidate the page-wide baseline along with the strip's baseline."""
        super().setDrawBase(drawTheBase)
        owner = type(self).parentWidget(self)
        if owner is not None:
            owner._request_update()


class QTabWidget(QWidget):
    """Present one page at a time with a tab strip above the content.

    Kestrel draws the north placement for each stored tab position.
    """

    _qss_background_mode = "auto"

    class TabPosition(IntEnum):
        """Select the requested edge for the tab strip."""

        North, South, West, East = range(4)

    class TabShape(IntEnum):
        """Select the requested shape of the strip's tabs."""

        Rounded, Triangular = range(2)

    North, South, West, East = TabPosition
    Rounded, Triangular = TabShape

    currentChanged = Signal(int)
    tabCloseRequested = Signal(int)
    tabBarClicked = Signal(int)
    tabBarDoubleClicked = Signal(int)
    tabMoved = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pages = []
        self._corners = {}
        self._position = self.North
        self._shape = self.Rounded
        self._bar = _TabWidgetBar(self)
        self._stack = QStackedWidget(self)
        self._stack._clips_focus_ring = True
        type(self._stack).setContentsMargins(self._stack, 1, 0, 1, 1)
        _signal(self._bar, "currentChanged").connect(self._selection_changed)
        _signal(self._bar, "tabCloseRequested").connect(_signal(self, "tabCloseRequested").emit)
        _signal(self._bar, "tabBarClicked").connect(_signal(self, "tabBarClicked").emit)
        _signal(self._bar, "tabBarDoubleClicked").connect(_signal(self, "tabBarDoubleClicked").emit)
        _signal(self._bar, "tabMoved").connect(self._move_page)
        _signal(self._stack, "widgetRemoved").connect(self._page_removed)
        type(self).setFocusPolicy(self, Qt.TabFocus)
        type(self).setFocusProxy(self, self._bar)
        self._back = QShortcut("Ctrl+Shift+Tab", self, lambda: self._bar._cycle(-1, True),
                               context=Qt.WidgetWithChildrenShortcut)
        self._next = QShortcut("Ctrl+Tab", self, lambda: self._bar._cycle(1, True),
                               context=Qt.WidgetWithChildrenShortcut)
        self._layout_pages()

    def tabBar(self):
        """Return the tab strip."""
        return self._bar

    def addTab(self, widget, *args):
        """Append a page with text or icon and text."""
        return type(self).insertTab(self, type(self).count(self), widget, *args)

    def insertTab(self, index, widget, *args):
        """Insert a page and its tab and return the resulting index."""
        if len(args) not in (1, 2):
            raise TypeError("expected a page and text or a page, icon, and text")
        if widget in self._pages:
            type(self).removeTab(self, type(self).indexOf(self, widget))
        if not 0 <= index <= type(self).count(self):
            index = type(self).count(self)
        self._stack.addWidget(widget)
        self._pages.insert(index, widget)
        self._bar.insertTab(index, *args)
        self._sync_page()
        self._layout_pages()
        type(self).updateGeometry(self)
        return index

    def removeTab(self, index):
        """Remove the tab and hide its page while retaining ownership."""
        page = type(self).widget(self, index)
        if page is None:
            return
        self._pages.pop(index)
        self._stack.removeWidget(page)
        self._bar.removeTab(index)
        self._sync_page()
        self._layout_pages()
        type(self).updateGeometry(self)

    def _page_removed(self, index):
        # External reparenting or deletion can also remove a stack entry.
        for i, page in enumerate(self._pages):
            if self._stack.indexOf(page) < 0:
                self._pages.pop(i)
                self._bar.removeTab(i)
                self._sync_page()
                self._layout_pages()
                type(self).updateGeometry(self)
                break

    def clear(self):
        """Remove all tabs."""
        while self._pages:
            type(self).removeTab(self, type(self).count(self) - 1)

    def count(self):
        """Return the number of tab pages."""
        return len(self._pages)

    def widget(self, index):
        """Return a page by index, or None if absent."""
        return self._pages[index] if 0 <= index < type(self).count(self) else None

    def indexOf(self, widget):
        """Return the index of a page or -1 if absent."""
        return self._pages.index(widget) if widget in self._pages else -1

    def currentIndex(self):
        """Return the active tab index."""
        return type(self._bar).currentIndex(self._bar)

    def setCurrentIndex(self, index):
        """Select the tab at index."""
        self._bar.setCurrentIndex(index)

    def currentWidget(self):
        """Return the active page."""
        return type(self).widget(self, type(self).currentIndex(self))

    def setCurrentWidget(self, widget):
        """Select the tab for an installed page."""
        type(self).setCurrentIndex(self, type(self).indexOf(self, widget))

    def _sync_page(self):
        widget = type(self).currentWidget(self)
        if widget is None:
            self._stack.hide()
        else:
            self._stack.setCurrentWidget(widget)
            if self._stack.isHidden():
                self._stack.show()

    def _selection_changed(self, index):
        self._sync_page()
        _signal(self, "currentChanged").emit(index)

    def _move_page(self, from_, to):
        self._pages.insert(to, self._pages.pop(from_))
        self._sync_page()
        _signal(self, "tabMoved").emit(from_, to)

    def tabPosition(self):
        """Return the requested edge of the strip."""
        return self._position

    def setTabPosition(self, position):
        """Store the requested strip edge."""
        self._position = self.TabPosition(position)
        self._bar.setShape(QTabBar.Shape(int(self._position) + 4 * int(self._shape)))

    def tabShape(self):
        """Return the requested tab shape."""
        return self._shape

    def setTabShape(self, shape):
        """Store a rounded or triangular tab shape."""
        self._shape = self.TabShape(shape)
        type(self).setTabPosition(self, self._position)

    def cornerWidget(self, corner=Qt.TopRightCorner):
        """Return the widget at the requested top corner."""
        return self._corners.get(Qt.Corner(corner))

    def setCornerWidget(self, widget, corner=Qt.TopRightCorner):
        """Install a widget adjacent to the strip."""
        corner = Qt.Corner(corner)
        if corner not in (Qt.TopLeftCorner, Qt.TopRightCorner):
            return
        previous = self._corners.get(corner)
        if previous is widget:
            return
        if previous is not None:
            self._corners.pop(corner)
            previous.hide()
        if widget is not None:
            self._corners = {side: child for side, child in self._corners.items() if child is not widget}
            widget.setParent(self)
            self._corners[corner] = widget
            type(widget).show(widget)
        self._layout_pages()
        type(self).updateGeometry(self)

    def documentMode(self):
        """Return whether the content border is suppressed."""
        return type(self._bar).documentMode(self._bar)

    def setDocumentMode(self, set):
        """Set document presentation on the strip and content frame."""
        self._bar.setDocumentMode(set)
        self._stack.setContentsMargins(*(0, 0, 0, 0) if set else (1, 0, 1, 1))
        self._layout_pages()
        type(self).updateGeometry(self)

    def tabText(self, index):
        """Return a page's tab label."""
        return self._bar.tabText(index)

    def setTabText(self, index, label):
        """Replace a page's tab label."""
        self._bar.setTabText(index, label)
        type(self).updateGeometry(self)

    def tabIcon(self, index):
        """Return a page's tab icon."""
        return self._bar.tabIcon(index)

    def setTabIcon(self, index, icon):
        """Replace a page's tab icon."""
        self._bar.setTabIcon(index, icon)
        type(self).updateGeometry(self)

    def tabToolTip(self, index):
        """Return a page's tab tooltip."""
        return self._bar.tabToolTip(index)

    def setTabToolTip(self, index, tip):
        """Change a page's tab tooltip."""
        self._bar.setTabToolTip(index, tip)

    def isTabEnabled(self, index):
        """Return whether the user can select this tab."""
        return self._bar.isTabEnabled(index)

    def setTabEnabled(self, index, enable):
        """Set a tab and page's enabled state."""
        page = type(self).widget(self, index)
        if page is not None:
            page.setEnabled(enable)
            self._bar.setTabEnabled(index, enable)

    def isTabVisible(self, index):
        """Return whether a page's tab appears in the strip."""
        return self._bar.isTabVisible(index)

    def setTabVisible(self, index, visible):
        """Show or hide a page's tab."""
        self._bar.setTabVisible(index, visible)
        self._layout_pages()
        type(self).updateGeometry(self)

    def tabsClosable(self):
        """Return whether the strip displays close affordances."""
        return self._bar.tabsClosable()

    def setTabsClosable(self, closeable):
        """Set whether the strip displays close affordances."""
        self._bar.setTabsClosable(closeable)
        type(self).updateGeometry(self)

    def isMovable(self):
        """Return whether the user can reorder the tabs."""
        return self._bar.isMovable()

    def setMovable(self, movable):
        """Allow or disallow drag reordering."""
        self._bar.setMovable(movable)

    def elideMode(self):
        """Return how tab labels are shortened."""
        return self._bar.elideMode()

    def setElideMode(self, mode):
        """Set how tab labels are shortened."""
        self._bar.setElideMode(mode)

    def usesScrollButtons(self):
        """Return whether overflow chevrons are enabled."""
        return self._bar.usesScrollButtons()

    def setUsesScrollButtons(self, useButtons):
        """Choose whether to show overflow chevrons."""
        self._bar.setUsesScrollButtons(useButtons)

    def iconSize(self):
        """Return the size reserved for tab icons."""
        return self._bar.iconSize()

    def setIconSize(self, size):
        """Set the size reserved for tab icons."""
        self._bar.setIconSize(size)
        type(self).updateGeometry(self)

    def _corner_hint(self, side):
        widget = self._corners.get(side)
        if widget is None or widget.isHidden():
            return QSize(0, 0)
        return widget.sizeHint().expandedTo(widget.minimumSize()).boundedTo(widget.maximumSize())

    def _layout_pages(self):
        area = type(self).contentsRect(self)
        left = self._corner_hint(Qt.TopLeftCorner)
        right = self._corner_hint(Qt.TopRightCorner)
        hint = _virtual(self._bar, "sizeHint")()
        height = max(hint.height() if type(self).count(self) else 0, left.height(), right.height())
        if Qt.TopLeftCorner in self._corners:
            self._corners[Qt.TopLeftCorner].setGeometry(area.x(), area.y(), left.width(), height)
        if Qt.TopRightCorner in self._corners:
            self._corners[Qt.TopRightCorner].setGeometry(area.right() + 1 - right.width(), area.y(),
                                                        right.width(), height)
        x = area.x() + left.width()
        available = max(0, area.width() - left.width() - right.width())
        width = available
        if not type(self).documentMode(self):
            width = min(available, hint.width())
            option = QStyleOptionTabWidgetFrame()
            option.initFrom(self)
            option.shape = type(self._bar).shape(self._bar)
            alignment = _virtual(type(self).style(self), "styleHint")(QStyle.SH_TabBar_Alignment, option, self)
            alignment = QStyle.visualAlignment(option.direction, alignment)
            if alignment & Qt.AlignHCenter:
                x += (available - width) // 2
            elif alignment & Qt.AlignRight:
                x += available - width
        bar = QRect(x, area.y(), width, height)
        pane = QRect(area.x(), area.y() + height, area.width(), max(0, area.height() - height))
        context = self._qss_context
        if context is not None and not context.suspended:
            from .style.kestrel._qss_parts import place

            shape = int(type(self._bar).shape(self._bar)) % 4
            if shape == 1:
                bar.moveBottom(area.bottom())
                pane = area.adjusted(0, 0, 0, -height)
            elif shape in (2, 3) and self._bar._vertical_strip():
                width, height = min(area.width(), hint.width()), min(area.height(), hint.height())
                bar = QRect(area.x() if shape == 2 else area.right() + 1 - width, area.y(), width, height)
                pane = area.adjusted(width if shape == 2 else 0, 0, -width if shape == 3 else 0, 0)
            bar_rule = self._qss_rule("tab-bar")
            bar = place(self, self._qss_rule(), bar_rule, area, bar,
                        Qt.AlignTop | Qt.AlignLeft) if bar_rule.get("subcontrol-position") is not None else bar
            if bar_rule.get("subcontrol-position") is None and bar_rule.values:
                box = bar_rule.metrics(self)
                bar.translate(box.length("left") - box.length("right"), box.length("top") - box.length("bottom"))
            pane_rule = self._qss_rule("pane")
            self._pane_rect = place(self, self._qss_rule(), pane_rule, pane, pane, Qt.AlignLeft | Qt.AlignTop)
            if pane_rule.box:
                pane = pane_rule.metrics(self).rects(self._pane_rect)["content"]
            else:
                pane = self._pane_rect
        else:
            self._pane_rect = pane
        type(self._bar).setGeometry(self._bar, bar)
        type(self._stack).setGeometry(self._stack, pane)
        self._request_update()

    def _hint(self, minimum):
        left = self._corner_hint(Qt.TopLeftCorner)
        right = self._corner_hint(Qt.TopRightCorner)
        bar = self._bar.minimumSizeHint() if minimum else self._bar.sizeHint()
        pages = self._stack.minimumSizeHint() if minimum else self._stack.sizeHint()
        margins = type(self).contentsMargins(self)
        return QSize(max(bar.width() + left.width() + right.width(), pages.width()) + margins.left() + margins.right(),
                     max(bar.height(), left.height(), right.height()) + pages.height() + margins.top() + margins.bottom())

    def sizeHint(self):
        """Return the preferred combined size of the strip and pages."""
        return self._hint(False)

    def minimumSizeHint(self):
        """Return the space needed for navigation and the largest page minimum."""
        return self._hint(True)

    def resizeEvent(self, event):
        """Reflow the strip, corners and page area."""
        self._layout_pages()
        super().resizeEvent(event)

    def showEvent(self, event):
        """Lay out pages on first show."""
        self._layout_pages()
        super().showEvent(event)

    def event(self, event):
        """Reflow tab content when its layout inputs change."""
        result = super().event(event)
        if hasattr(self, "_stack") and event.type() in (
                QEvent.ContentsRectChange, QEvent.LayoutRequest, QEvent.LayoutDirectionChange, QEvent.StyleChange):
            self._layout_pages()
        return result

    def childEvent(self, event):
        """Drop references to displaced corner widgets."""
        if event.removed() and hasattr(self, "_corners"):
            before = len(self._corners)
            self._corners = {side: child for side, child in self._corners.items() if child is not event.child()}
            if len(self._corners) != before and not self._destroying:
                self._layout_pages()
        super().childEvent(event)

    def keyPressEvent(self, event):
        """Cycle pages when Ctrl+Tab reaches the tab widget."""
        if event.key() in (Qt.Key_Tab, Qt.Key_Backtab) and event.modifiers() & Qt.ControlModifier:
            backward = event.key() == Qt.Key_Backtab or event.modifiers() & Qt.ShiftModifier
            self._bar._cycle(-1 if backward else 1, True)
            event.accept()
        else:
            super().keyPressEvent(event)

    def initStyleOption(self, option):
        """Describe the strip and content positions for frame drawing."""
        option.initFrom(self)
        option.shape = type(self._bar).shape(self._bar)
        option.tabBarSize = type(self._bar).size(self._bar)
        option.tabBarRect = type(self._bar).geometry(self._bar)
        option.drawTabBarBase = type(self._bar).drawBase(self._bar)
        option.rightCornerWidgetSize = self._corner_hint(Qt.TopRightCorner)
        option.leftCornerWidgetSize = self._corner_hint(Qt.TopLeftCorner)
        option.selectedTabRect = type(self._bar).tabRect(self._bar, type(self).currentIndex(self)).translated(type(self._bar).pos(self._bar))
        option.lineWidth = 0 if type(self).documentMode(self) else 1
        option.contentRect = type(self._stack).geometry(self._stack)
        option.paneRect = getattr(self, "_pane_rect", option.contentRect)

    def paintEvent(self, event):
        """Draw the tab page surface and optional frame."""
        option = QStyleOptionTabWidgetFrame()
        type(self).initStyleOption(self, option)
        with QStylePainter(self) as painter:
            painter.drawPrimitive(QStyle.PE_FrameTabWidget, option)
