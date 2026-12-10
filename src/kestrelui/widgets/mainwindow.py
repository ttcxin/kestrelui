"""Application windows with menu, toolbar, dock, central, and status regions."""

import json
from enum import IntFlag as _IntFlag

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QByteArray as _QByteArray
from kestrelui.core import QEvent, QRect, QSize, Qt, Signal

from . import _app_docks
from ._app_docks import DockDivider, DockSplit, DockTabBar, DockTabs
from .dockwidget import QDockWidget
from .layouts.base import QLayout as _QLayout
from .menu import QMenu
from .menubar import QMenuBar
from .statusbar import QStatusBar
from .tabwidget import QTabWidget
from .toolbar import QToolBar
from .widget import QWidget


_EDGES = (1, 2, 4, 8)
_HORIZONTAL = (4, 8)
_STATE_HEADER = b"KMW\x01"


class _MainWindowLayout(_QLayout):
    """Expose the main window's preferred size through its owned layout."""

    def __init__(self, window):
        super().__init__()
        type(self).setContentsMargins(self, 0, 0, 0, 0)
        type(self).setSizeConstraint(self, self.SetNoConstraint)
        QWidget.setLayout(window, self)

    def sizeHint(self):
        return QMainWindow.sizeHint(type(self).parentWidget(self))


class QMainWindow(QWidget):
    """Arrange the standard parts of a desktop application window."""

    _qss_background_mode = "auto"


    class DockOption(_IntFlag):
        """Choose interaction and grouping policies for dock panels."""

        AnimatedDocks = 1
        AllowNestedDocks = 2
        AllowTabbedDocks = 4
        ForceTabbedDocks = 8
        VerticalTabs = 16
        GroupedDragging = 32

    DockOptions = DockOption
    locals().update(DockOption.__members__)

    iconSizeChanged = Signal(QSize)
    toolButtonStyleChanged = Signal(Qt.ToolButtonStyle)
    tabifiedDockWidgetActivated = Signal(QDockWidget)

    def __init__(self, parent=None, flags=Qt.Window):
        super().__init__(parent, flags | Qt.Window)
        self._central = self._menu_widget = self._status_bar = None
        self._toolbars = {area: [] for area in _EDGES}
        self._docks = {area: None for area in _EDGES}
        self._dock_sizes = {}
        self._dock_areas = {}
        self._dock_dividers = {}
        self._dock_tab_positions = dict.fromkeys(_EDGES, QTabWidget.South)
        self._bar_keys = {}
        self._dock_keys = {}
        self._next_key = 0
        self._corners = {Qt.TopLeftCorner: Qt.TopDockWidgetArea,
                         Qt.TopRightCorner: Qt.TopDockWidgetArea,
                         Qt.BottomLeftCorner: Qt.BottomDockWidgetArea,
                         Qt.BottomRightCorner: Qt.BottomDockWidgetArea}
        self._icon_size = QSize(20, 20)
        self._button_style = Qt.ToolButtonIconOnly
        self._dock_options = self.AnimatedDocks | self.AllowTabbedDocks
        self._document_mode = None
        self._tab_shape = QTabWidget.Rounded
        self._pending_dock_state = None
        self._arranging = False
        _MainWindowLayout(self)

    def centralWidget(self):
        """Return the central content widget."""
        return self._central

    def setCentralWidget(self, widget):
        """Install the content widget and take ownership of it."""
        self._set_part("_central", widget)

    def takeCentralWidget(self):
        """Detach the central widget and transfer ownership to the caller."""
        widget, self._central = self._central, None
        if widget is not None:
            widget.hide()
            widget.setParent(None)
        self._arrange()
        return widget

    def menuBar(self):
        """Return the menu bar, creating it on demand."""
        if not isinstance(self._menu_widget, QMenuBar):
            type(self).setMenuBar(self, QMenuBar(self))
        return self._menu_widget

    def setMenuBar(self, bar):
        """Install a menu bar along the window's upper edge."""
        type(self).setMenuWidget(self, bar)

    def menuWidget(self):
        """Return the installed menu widget."""
        return self._menu_widget

    def setMenuWidget(self, widget):
        """Install a standard or custom menu widget."""
        self._set_part("_menu_widget", widget)

    def statusBar(self):
        """Return the status bar, creating it on demand."""
        if self._status_bar is None:
            type(self).setStatusBar(self, QStatusBar(self))
        return self._status_bar

    def setStatusBar(self, bar):
        """Install the window's status bar."""
        self._set_part("_status_bar", bar)

    def _set_part(self, attribute, widget):
        old = getattr(self, attribute)
        if old is widget:
            return
        setattr(self, attribute, widget)
        if old is not None:
            old.hide()
            old.deleteLater()
        if widget is not None:
            widget.setParent(self)
            type(widget).show(widget)
        self._arrange()

    def _key_for(self, widget, keys):
        if widget not in keys:
            keys[widget] = self._next_key
            self._next_key += 1

    def addToolBar(self, *args):
        """Add a toolbar by title or instance, optionally to a specified area."""
        area, toolbar = (Qt.TopToolBarArea, args[0]) if len(args) == 1 else args
        created = isinstance(toolbar, str)
        if created:
            toolbar = QToolBar(toolbar, self)
        self._place_toolbar(area, toolbar)
        return toolbar if created else None

    def _place_toolbar(self, area, toolbar, before=None):
        area = int(area)
        if area not in _EDGES or before is toolbar:
            return
        first = type(self).toolBarArea(self, toolbar) == Qt.NoToolBarArea
        self._detach_toolbar(toolbar)
        strip = self._toolbars[area]
        strip.insert(strip.index(before) if before is not None and before in strip else len(strip), toolbar)
        toolbar.setParent(self)
        toolbar.setOrientation(Qt.Horizontal if area in _HORIZONTAL else Qt.Vertical)
        self._key_for(toolbar, self._bar_keys)
        if not toolbar._explicit_icon:
            toolbar._set_icon_size(self._icon_size)
        if not toolbar._explicit_style:
            toolbar._set_button_style(self._button_style)
        if first:
            toolbar.visibilityChanged.connect(self._toolbar_visibility_changed)
            type(toolbar).show(toolbar)
        self._arrange()

    def _detach_toolbar(self, toolbar):
        for strip in self._toolbars.values():
            if toolbar in strip:
                strip.remove(toolbar)

    def _toolbar_visibility_changed(self, visible):
        self._arrange()

    def _toolbar_contents_changed(self, toolbar):
        if type(self).isVisible(self) and type(self).toolBarArea(self, toolbar) != Qt.NoToolBarArea:
            self._arrange()

    def insertToolBar(self, before, toolbar):
        """Insert a toolbar immediately before another toolbar."""
        self._place_toolbar(type(self).toolBarArea(self, before), toolbar, before)

    def removeToolBar(self, toolbar):
        """Hide a toolbar and cease managing its layout."""
        if type(self).toolBarArea(self, toolbar) != Qt.NoToolBarArea:
            self._detach_toolbar(toolbar)
            toolbar.visibilityChanged.disconnect(self._toolbar_visibility_changed)
            toolbar.hide()
            self._arrange()

    def addToolBarBreak(self, area=Qt.TopToolBarArea):
        """Start the next added toolbar on a new strip."""
        strip = self._toolbars.get(int(area))
        if strip and strip[-1] is not None:
            strip.append(None)
            self._arrange()

    def insertToolBarBreak(self, before):
        """Start a new strip before the given toolbar."""
        strip = self._toolbars.get(int(type(self).toolBarArea(self, before)))
        if strip is not None:
            index = strip.index(before)
            if index and strip[index - 1] is not None:
                strip.insert(index, None)
                self._arrange()

    def removeToolBarBreak(self, before):
        """Remove the strip break preceding the toolbar."""
        strip = self._toolbars.get(int(type(self).toolBarArea(self, before)))
        if strip is not None:
            index = strip.index(before)
            if index and strip[index - 1] is None:
                strip.pop(index - 1)
                self._arrange()

    def toolBarBreak(self, toolbar):
        """Return whether a strip break precedes this toolbar."""
        strip = self._toolbars.get(int(type(self).toolBarArea(self, toolbar)))
        if strip is None:
            return False
        index = strip.index(toolbar)
        return index > 0 and strip[index - 1] is None

    def toolBarArea(self, toolbar):
        """Return the toolbar's assigned area."""
        return Qt.ToolBarArea(next((area for area, strip in self._toolbars.items() if toolbar in strip), 0))

    def addDockWidget(self, area, dock, orientation=None):
        """Dock a panel at a window edge."""
        area = int(area)
        if area not in _EDGES:
            return
        old_area = self._take_dock(dock)
        self._adopt_dock(dock, area, bool(old_area))
        leaf, root = DockTabs([dock]), self._docks[area]
        if orientation is None:
            orientation = Qt.Horizontal if area in _HORIZONTAL else Qt.Vertical
        self._docks[area] = DockSplit(Qt.Orientation(orientation), root, leaf) if root is not None else leaf
        if old_area != area:
            _signal(dock, "dockLocationChanged").emit(Qt.DockWidgetArea(area))
        self._arrange()

    def _adopt_dock(self, dock, area, existing):
        was_floating = dock.isFloating()
        explicitly_hidden = dock.isHidden() and dock.testAttribute(Qt.WA_WState_ExplicitShowHide)
        dock.setParent(self)
        dock._floating_area = Qt.NoDockWidgetArea
        self._dock_areas[dock] = area
        self._key_for(dock, self._dock_keys)
        if not existing and not explicitly_hidden:
            dock._requested_visible = True
            dock.toggleViewAction().setChecked(True)
        if was_floating:
            _signal(dock, "topLevelChanged").emit(False)

    def _take_dock(self, dock):
        area = self._dock_areas.pop(dock, 0)
        if area:
            root = self._docks[area]
            leaf = root.leaf(dock)
            leaf.docks.remove(dock)
            if not leaf.docks:
                leaf.release()
                self._docks[area] = _app_docks.replace(root, leaf, None)
        return area

    def removeDockWidget(self, dock):
        """Remove a panel from the layout and hide it."""
        if self._take_dock(dock):
            dock._select_tab(False)
            dock.toggleViewAction().setChecked(False)
            _signal(dock, "dockLocationChanged").emit(Qt.NoDockWidgetArea)
            self._arrange()

    def splitDockWidget(self, first, second, orientation):
        """Place two dock panels side by side along an axis."""
        area = self._dock_areas.get(first)
        if area is None or first is second:
            return
        old_area = self._take_dock(second)
        self._adopt_dock(second, area, bool(old_area))
        root = self._docks[area]
        leaf = root.leaf(first)
        self._docks[area] = _app_docks.replace(root, leaf, DockSplit(Qt.Orientation(orientation),
                                                                   leaf, DockTabs([second])))
        if old_area != area:
            _signal(second, "dockLocationChanged").emit(Qt.DockWidgetArea(area))
        self._arrange()

    def tabifyDockWidget(self, first, second):
        """Put two dock panels in the same tabbed region."""
        area = self._dock_areas.get(first)
        if area is None or first is second:
            return
        old_area = self._take_dock(second)
        self._adopt_dock(second, area, bool(old_area))
        leaf = self._docks[area].leaf(first)
        leaf.docks.append(second)
        leaf.current = first
        if old_area != area:
            _signal(second, "dockLocationChanged").emit(Qt.DockWidgetArea(area))
        self._arrange()

    def tabifiedDockWidgets(self, dock):
        """Return the other panels sharing the dock's tab strip."""
        area = self._dock_areas.get(dock)
        return [item for item in self._docks[area].leaf(dock).docks if item is not dock] if area else []

    def resizeDocks(self, docks, sizes, orientation):
        """Resize dock regions along the given axis using relative sizes."""
        requests = {dock: max(1, int(size)) for dock, size in zip(docks, sizes)}
        for area, root in self._docks.items():
            if root is None:
                continue
            length = _app_docks.resize(root, requests, orientation)
            thickness_axis = Qt.Vertical if area in _HORIZONTAL else Qt.Horizontal
            if length and orientation == thickness_axis:
                self._dock_sizes[area] = length
        self._arrange()

    def dockWidgetArea(self, dock):
        """Return the dock's assigned area."""
        return Qt.DockWidgetArea(self._dock_areas.get(dock, 0))

    def tabPosition(self, area):
        """Return the tab strip's edge for a dock area."""
        if self._dock_options & self.VerticalTabs:
            if area == Qt.LeftDockWidgetArea:
                return QTabWidget.West
            if area == Qt.RightDockWidgetArea:
                return QTabWidget.East
        return self._dock_tab_positions.get(area, QTabWidget.South)

    def setTabPosition(self, areas, position):
        """Place tab strips along the given edge in each selected dock area."""
        position = QTabWidget.TabPosition(position)
        for area in _EDGES:
            if areas & area:
                self._dock_tab_positions[area] = position
        self._arrange()

    def _dock_visibility_changed(self, dock):
        if dock not in self._dock_areas:
            return False
        self._arrange()
        return True

    def _dock_title_changed(self, dock):
        self._arrange()

    def _dock_tab_bar(self, leaf, visible):
        if leaf.bar is None:
            leaf.bar = DockTabBar(self)

            leaf.bar.setUsesScrollButtons(False)
            leaf.bar.setElideMode(Qt.ElideRight)

            def changed(index):
                if self._arranging or index < 0:
                    return
                leaf.current = leaf.bar.tabData(index)
                self._arrange()
                if leaf.current is not None:
                    _signal(self, "tabifiedDockWidgetActivated").emit(leaf.current)

            leaf.bar.currentChanged.connect(changed)
        bar = leaf.bar
        bar.setDocumentMode(self._document_mode is not False)
        if [bar.tabData(index) for index in range(bar.count())] != visible:
            while bar.count():
                bar.removeTab(0)
            for dock in visible:
                index = bar.addTab(dock.windowTitle())
                bar.setTabData(index, dock)
        else:
            for index, dock in enumerate(visible):
                if bar.tabText(index) != dock.windowTitle():
                    bar.setTabText(index, dock.windowTitle())
        bar.setCurrentIndex(visible.index(leaf.current))
        return bar

    def iconSize(self):
        """Return the default toolbar icon dimensions."""
        return QSize(self._icon_size)

    def setIconSize(self, size):
        """Set the default icon dimensions for managed toolbars."""
        size = QSize(size) if size.isValid() else QSize(20, 20)
        if size != self._icon_size:
            self._icon_size = size
            for toolbar in self._managed_toolbars():
                if not toolbar._explicit_icon:
                    toolbar._set_icon_size(size)
            _signal(self, "iconSizeChanged").emit(type(self).iconSize(self))
            self._arrange()

    def toolButtonStyle(self):
        """Return the default action-button arrangement."""
        return self._button_style

    def setToolButtonStyle(self, style):
        """Set the default action-button arrangement in managed toolbars."""
        style = Qt.ToolButtonStyle(style)
        if style != self._button_style:
            self._button_style = style
            for toolbar in self._managed_toolbars():
                if not toolbar._explicit_style:
                    toolbar._set_button_style(style)
            _signal(self, "toolButtonStyleChanged").emit(style)
            self._arrange()

    def setCorner(self, corner, area):
        """Store the dock-area assignment for a corner."""
        self._corners[Qt.Corner(corner)] = Qt.DockWidgetArea(area)

    def corner(self, corner):
        """Return the stored dock-area assignment."""
        return self._corners[Qt.Corner(corner)]

    def isAnimated(self):
        """Return the stored dock animation preference."""
        return bool(self._dock_options & self.AnimatedDocks)

    def setAnimated(self, enabled):
        """Store the preference for animated dock movement."""
        type(self).setDockOptions(self, self._dock_options | self.AnimatedDocks if enabled else self._dock_options & ~self.AnimatedDocks)


    def dockOptions(self):
        """Return the configured dock options."""
        return self._dock_options

    def setDockOptions(self, options):
        """Set dock options and update the placement of visible tab strips."""
        options = self.DockOptions(options)
        if options != self._dock_options:
            self._dock_options = options
            self._arrange()

    def isDockNestingEnabled(self):
        """Return whether nested dock rearrangement is enabled."""
        return bool(self._dock_options & self.AllowNestedDocks)

    def setDockNestingEnabled(self, enabled):
        """Change the nested dock rearrangement option."""
        nested = self.AllowNestedDocks
        type(self).setDockOptions(self, self._dock_options | nested if enabled else self._dock_options & ~nested)

    def documentMode(self):
        """Return whether dock tabs use document mode."""
        return bool(self._document_mode)

    def setDocumentMode(self, enabled):
        """Use document mode for dock tab bars."""
        self._document_mode = bool(enabled)
        self._arrange()

    def tabShape(self):
        """Return the configured dock tab shape."""
        return self._tab_shape

    def setTabShape(self, tabShape):
        """Set the requested shape of dock tab bars."""
        self._tab_shape = QTabWidget.TabShape(tabShape)
        self._arrange()

    def isSeparator(self, pos):
        """Return whether the point hits a currently visible dock divider."""
        return any(divider.isVisibleTo(self) and divider.geometry().contains(pos)
                   for divider in self._dock_dividers.values())

    def unifiedTitleAndToolBarOnMac(self):
        """Report unified frame availability on the current platform."""
        return bool(getattr(self, "_unified_mac_title", False))

    def setUnifiedTitleAndToolBarOnMac(self, set):
        """Apply the unified title preference where native toolbars are available."""
        # The SDL-backed toolbar always occupies the toolkit client area.
        window = self._platform_window
        update = getattr(window, "setUnifiedToolbar", None)
        self._unified_mac_title = bool(update and update(bool(set)) and set)

    def restoreDockWidget(self, dock):
        """Place a late-created, named dock using the last restored state."""
        if self._pending_dock_state is None or not dock.objectName():
            return False
        raw, version, names = self._pending_dock_state
        if dock.objectName() not in names or dock in self._dock_areas:
            return False
        if dock.parentWidget() is not self:
            dock.setParent(self)
        self._key_for(dock, self._dock_keys)
        return type(self).restoreState(self, raw, version) and dock in self._dock_areas

    def _managed_toolbars(self):
        return [bar for strip in self._toolbars.values() for bar in strip if bar is not None]

    def createPopupMenu(self):
        """Create a menu of toolbar and dock toggle actions."""
        toolbars = self._managed_toolbars()
        if not toolbars and not self._dock_areas:
            return None
        menu = QMenu(self)
        for toolbar in toolbars:
            menu.addAction(toolbar.toggleViewAction())
        if toolbars and self._dock_areas:
            menu.addSeparator()
        for dock in self._dock_areas:
            menu.addAction(dock.toggleViewAction())
        return menu

    def contextMenuEvent(self, event):
        """Open visibility controls from the window's furniture."""
        menu = _virtual(self, "createPopupMenu")()
        if menu is None:
            event.ignore()
            return
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(event.globalPos())
        event.accept()

    def event(self, event):
        """Forward status tips to the installed status bar."""
        if event.type() == QEvent.StatusTip and self._status_bar is not None:
            self._status_bar.showMessage(event.tip())
            event.accept()
            return True
        result = super().event(event)
        if event.type() == QEvent.StyleChange and hasattr(self, "_docks"):
            self._arrange()
        return result

    def sizeHint(self):
        """Return a usable initial size based on central content."""
        hint = self._central.sizeHint() if self._central is not None else QSize()
        return self._qss_size(QSize(max(480, hint.width()), max(320, hint.height())), add=True)

    def showEvent(self, event):
        """Arrange parts before showing the main window."""
        self._arrange()

    def resizeEvent(self, event):
        """Reallocate the available space to the window's regions."""
        self._arrange()

    def childEvent(self, event):
        """Remove window parts that were destroyed or reparented externally."""
        super().childEvent(event)
        if not event.removed() or self._destroying:
            return
        child = event.child()
        changed = False
        for attribute in ("_central", "_menu_widget", "_status_bar"):
            if getattr(self, attribute) is child:
                setattr(self, attribute, None)
                changed = True
        if isinstance(child, QToolBar) and type(self).toolBarArea(self, child) != Qt.NoToolBarArea:
            self._detach_toolbar(child)
            if not child._deleted:
                child.visibilityChanged.disconnect(self._toolbar_visibility_changed)
            changed = True
        if isinstance(child, QDockWidget):
            changed = bool(self._take_dock(child)) or changed
        if changed:
            self._arrange()

    def _arrange(self):
        if self._arranging or self._destroying:
            return
        self._arranging = True
        try:
            rect = type(self).contentsRect(self)
            for part, area in ((self._menu_widget, 4), (self._status_bar, 8)):
                if part is not None and not part.isHidden():
                    used, rect = _take_edge(rect, area, max(0, part.sizeHint().height()))
                    _put(part, used)
            for area in (4, 8, 1, 2):
                rect = self._place_strips(area, rect)
            for area in (4, 8, 1, 2):
                root = self._docks[area]
                handle = self._dock_dividers.get(area)
                if root is None:
                    if handle is not None:
                        handle.hide()
                    continue
                used, gap = QRect(), QRect()
                if root.visible():
                    axis = Qt.Vertical if area in _HORIZONTAL else Qt.Horizontal
                    available = rect.height() if area in _HORIZONTAL else rect.width()
                    requested = self._dock_sizes.get(area, max(96, root.prompt_size(axis)))
                    extent = min(requested, available // 2)
                    used, rect = _take_edge(rect, area, extent)
                    divider = 4
                    if self._qss_context is not None and (separator := self._qss_rule("separator")).values:
                        divider = separator.metrics(self).length("width" if axis == Qt.Horizontal else "height", 4)
                    if extent and 0 < divider < available - extent:
                        gap, rect = _take_edge(rect, area, divider)
                if not gap.isEmpty():
                    if handle is None:
                        handle = self._dock_dividers[area] = DockDivider(self, area, axis)
                    handle.extent = extent
                    _put(handle, gap)
                    if handle.isHidden():
                        handle.show()
                elif handle is not None:
                    handle.hide()
                root.place(self, used)
            if self._central is not None:
                _put(self._central, rect)
        finally:
            self._arranging = False

    def _place_strips(self, area, rect):
        horizontal = area in _HORIZONTAL
        strip = []
        for bar in [*self._toolbars[area], None]:
            if bar is not None:
                if not bar.isHidden():
                    strip.append(bar)
                continue
            if not strip:
                continue
            hints = [toolbar.sizeHint() for toolbar in strip]
            widths = [hint.width() if horizontal else hint.height() for hint in hints]
            breadth = max(hint.height() if horizontal else hint.width() for hint in hints)
            used, rect = _take_edge(rect, area, breadth)
            available = used.width() if horizontal else used.height()
            remaining = available
            for index, (toolbar, preferred) in enumerate(zip(strip, widths)):
                if index == len(strip) - 1:
                    extent = remaining
                elif sum(widths[index:]) <= remaining:
                    extent = preferred
                else:
                    extent = min(preferred, remaining // (len(strip) - index))
                start = available - remaining
                region = (QRect(used.x() + start, used.y(), extent, used.height()) if horizontal
                          else QRect(used.x(), used.y() + start, used.width(), extent))
                _put(toolbar, region)
                remaining -= extent
            strip.clear()
        return rect

    def saveState(self, version=0):
        """Serialize toolbar strips, dock splits, tabs, sizes, and visibility."""
        def key(widget, keys):
            return widget.objectName() or f"#{keys[widget]}"

        def encode(root):
            if isinstance(root, DockTabs):
                return ["tabs", [key(dock, self._dock_keys) for dock in root.docks],
                        key(root.current, self._dock_keys) if root.current is not None else None]
            if isinstance(root, DockSplit):
                return ["split", int(root.orientation), root.weights, encode(root.first), encode(root.second)]
            return None

        state = {
            "version": int(version),
            "bars": [[None if bar is None else [key(bar, self._bar_keys), not bar.isHidden()]
                      for bar in self._toolbars[area]] for area in _EDGES],
            "docks": [encode(self._docks[area]) for area in _EDGES],
            "visible": {key(dock, self._dock_keys): dock._requested_visible for dock in self._dock_areas},
            "sizes": self._dock_sizes,
        }
        return _QByteArray(_STATE_HEADER + json.dumps(state, separators=(",", ":")).encode())

    def restoreState(self, state, version=0):
        """Restore a saved layout, returning False for incompatible state data."""
        bars = {bar.objectName() or f"#{key}": bar for bar, key in self._bar_keys.items() if not bar._deleted and bar.parentWidget() is self}
        docks = {dock.objectName() or f"#{key}": dock for dock, key in self._dock_keys.items() if not dock._deleted and dock.parentWidget() is self}
        assigned, bar_visibility = {}, {}
        named_docks = set()

        def decode(node, area):
            if node is None:
                return None
            if node[0] == "tabs" and len(node) == 3:
                panels = []
                for name in node[1]:
                    named_docks.add(name)
                    dock = docks.get(name)
                    if dock is not None:
                        if dock in assigned:
                            raise ValueError("duplicate dock")
                        assigned[dock] = area
                        panels.append(dock)
                return DockTabs(panels, docks.get(node[2])) if panels else None
            if node[0] == "split" and len(node) == 5 and node[1] in (1, 2):
                weights = [int(value) for value in node[2]]
                if len(weights) != 2 or min(weights) <= 0:
                    raise ValueError("invalid split weights")
                a, b = decode(node[3], area), decode(node[4], area)
                return DockSplit(Qt.Orientation(node[1]), a, b, weights) if a and b else a or b
            raise ValueError("invalid dock node")

        try:
            raw = bytes(state)
            if not raw.startswith(_STATE_HEADER):
                return False
            data = json.loads(raw[len(_STATE_HEADER):])
            if data["version"] != int(version) or len(data["bars"]) != 4 or len(data["docks"]) != 4:
                return False
            strips = {area: [] for area in _EDGES}
            for area, entries in zip(_EDGES, data["bars"]):
                for entry in entries:
                    if entry is None:
                        strips[area].append(None)
                    else:
                        name, visible = entry
                        bar = bars.get(name)
                        if bar is not None:
                            if bar in bar_visibility:
                                return False
                            bar_visibility[bar] = bool(visible)
                            strips[area].append(bar)
            roots = {area: decode(node, area) for area, node in zip(_EDGES, data["docks"])}
            sizes = {int(area): max(1, int(size)) for area, size in data["sizes"].items() if int(area) in _EDGES}
            dock_visibility = {dock: bool(data["visible"].get(name, True)) for name, dock in docks.items()}
        except (AttributeError, IndexError, KeyError, OverflowError, RecursionError, TypeError, ValueError):
            return False
        for area in _EDGES:
            for bar in self._toolbars[area]:
                if bar is not None and bar not in bar_visibility:
                    strips[area].append(bar)
            root = self._docks[area]
            if root is not None:
                root.release()
        for dock, area in self._dock_areas.items():
            if dock not in assigned:
                leaf, root = DockTabs([dock]), roots[area]
                axis = Qt.Horizontal if area in _HORIZONTAL else Qt.Vertical
                roots[area] = DockSplit(axis, root, leaf) if root is not None else leaf
                assigned[dock] = area
        previous_docks, previous_bars = self._dock_areas, self._managed_toolbars()
        self._arranging = True
        try:
            self._dock_areas, self._docks, self._dock_sizes = assigned, roots, sizes
            self._toolbars = strips
            for area, strip in strips.items():
                for bar in strip:
                    if bar is None:
                        continue
                    if bar not in previous_bars:
                        bar.setParent(self)
                        bar.visibilityChanged.connect(self._toolbar_visibility_changed)
                    bar.setOrientation(Qt.Horizontal if area in _HORIZONTAL else Qt.Vertical)
                    if bar in bar_visibility:
                        bar.setVisible(bar_visibility[bar])
            for dock, area in assigned.items():
                dock.setParent(self)
                dock.setVisible(dock_visibility.get(dock, dock._requested_visible))
                if previous_docks.get(dock) != area:
                    _signal(dock, "dockLocationChanged").emit(Qt.DockWidgetArea(area))
        finally:
            self._arranging = False
        self._arrange()
        self._pending_dock_state = raw, version, named_docks.difference(docks)
        return True


def _take_edge(rect, area, extent):
    """Split a strip off one edge, keeping both rectangles inside the input."""
    x, y, width, height = rect.getRect()
    if area in _HORIZONTAL:
        extent = min(height, extent)
        if area == 4:
            return QRect(x, y, width, extent), QRect(x, y + extent, width, height - extent)
        return QRect(x, y + height - extent, width, extent), QRect(x, y, width, height - extent)
    extent = min(width, extent)
    if area == 1:
        return QRect(x, y, extent, height), QRect(x + extent, y, width - extent, height)
    return QRect(x + width - extent, y, extent, height), QRect(x, y, width - extent, height)


def _put(widget, rect):
    if widget.geometry() != rect:
        widget.setGeometry(rect)
