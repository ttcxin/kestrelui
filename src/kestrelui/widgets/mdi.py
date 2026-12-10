"""Internal document windows, window arrangement and document tabs."""

from enum import IntEnum, IntFlag
from math import ceil, sqrt

from kestrelui.core import QEvent, QPoint, QRect, QSize, Qt, Signal
from kestrelui.gui import QBrush, QPainter

from .abstractbutton import QAbstractButton
from .abstractscrollarea import QAbstractScrollArea
from .menu import QMenu
from .shortcut import QShortcut
from .style import QStyleOption
from .style.kestrel._p7_widgets_b import MDI_AREA, MDI_BUTTON, MDI_FRAME, MDI_OUTLINE, mdi_background, mdi_inner_path
from .tabbar import QTabBar
from .tabwidget import QTabWidget
from .widget import QWidget

_TITLE = 28
_SLIM = 24
_EDGE = 6
_BUTTON = 24
_MIN_WIDTH = 112
_MIN_HEIGHT = 56
_CURSOR = {
    (-1, 0): Qt.SizeHorCursor, (1, 0): Qt.SizeHorCursor,
    (0, -1): Qt.SizeVerCursor, (0, 1): Qt.SizeVerCursor,
    (-1, -1): Qt.SizeFDiagCursor, (1, 1): Qt.SizeFDiagCursor,
    (1, -1): Qt.SizeBDiagCursor, (-1, 1): Qt.SizeBDiagCursor,
}


def _draw(widget, primitive, **fields):
    option = QStyleOption()
    option.initFrom(widget)
    vars(option).update(fields)
    with QPainter(widget) as painter:
        widget.style().drawPrimitive(primitive, option, painter, widget)


class _DocumentButton(QAbstractButton):
    def __init__(self, parent, glyph, label, callback):
        super().__init__(parent)
        self.glyph = glyph
        self.setToolTip(label)
        self.setFocusPolicy(Qt.NoFocus)
        self.clicked.connect(lambda *_: callback())

    def paintEvent(self, event):
        _draw(self, MDI_BUTTON, glyph=self.glyph)


class _Edge(QWidget):
    def __init__(self, owner, edge):
        super().__init__(owner)
        self.owner = owner
        self.edge = edge
        self.setCursor(_CURSOR[edge])

    def mousePressEvent(self, event):
        self.owner._start_pointer(event, self.edge)

    def mouseMoveEvent(self, event):
        self.owner._move_pointer(event)

    def mouseReleaseEvent(self, event):
        self.owner._end_pointer(event)


class _Outline(QWidget):
    def paintEvent(self, event):
        _draw(self, MDI_OUTLINE)


class QMdiSubWindow(QWidget):
    """A movable child document window with an internal title bar."""

    class SubWindowOption(IntFlag):
        """Control feedback and keyboard resizing of a document window."""

        AllowOutsideAreaHorizontally = 0x1
        AllowOutsideAreaVertically = 0x2
        RubberBandResize = 0x4
        RubberBandMove = 0x8

    SubWindowOptions = SubWindowOption
    locals().update(SubWindowOption.__members__)

    windowStateChanged = Signal(Qt.WindowState, Qt.WindowState)
    aboutToActivate = Signal()

    def __init__(self, parent=None, flags=Qt.WindowFlags(0)):
        super().__init__(parent, Qt.Widget)
        self._document_flags = flags
        self._area = None
        self._widget = None
        self._state = Qt.WindowNoState
        self._options = self.SubWindowOption(0)
        self._normal = QRect(0, 0, 320, 220)
        self._shaded = False
        self._drag = None
        self._outline = None
        self._title_rect = QRect()
        self._menu = None
        self._keyboard_step = 5
        self._keyboard_page = 20
        self._positioning = False
        self._buttons = (
            _DocumentButton(self, "window-menu", "Window menu", self._open_menu),
            _DocumentButton(self, "window-minimize", "Minimize", self.showMinimized),
            _DocumentButton(self, "window-maximize", "Maximize", self._toggle_maximize),
            _DocumentButton(self, "close", "Close", self.close),
        )
        self._edges = {edge: _Edge(self, edge) for edge in _CURSOR}
        self.setFocusPolicy(Qt.ClickFocus)
        self.resize(self._normal.size())

    def mdiArea(self):
        """Return the area that manages this internal window."""
        return self._area

    def widget(self):
        """Return the document widget."""
        return self._widget

    def setWidget(self, widget):
        """Replace the document widget and use its nonempty title."""
        old = self._widget
        if old is widget:
            return
        if old is not None:
            old.windowTitleChanged.disconnect(self.setWindowTitle)
            old.destroyed.disconnect(self._widget_destroyed)
            old.hide()
            old.setParent(None)
        self._widget = widget
        if widget is not None:
            widget.setParent(self, Qt.Widget)
            widget.destroyed.connect(self._widget_destroyed)
            widget.windowTitleChanged.connect(self.setWindowTitle)
            if widget.windowTitle():
                self.setWindowTitle(widget.windowTitle())
        self._arrange()

    def _widget_destroyed(self, widget):
        if self._widget is widget:
            self._widget = None

    def setOption(self, option, on=True):
        """Enable or disable a subwindow option."""
        self._options = self._options | option if on else self._options & ~option

    def testOption(self, option):
        """Return whether a subwindow option is enabled."""
        return bool(self._options & option)

    def keyboardSingleStep(self):
        """Return the arrow-key distance for system menu move and resize."""
        return self._keyboard_step

    def setKeyboardSingleStep(self, step):
        """Set the arrow-key distance for system menu move and resize."""
        self._keyboard_step = max(1, int(step))

    def keyboardPageStep(self):
        """Return the Shift-arrow distance for system menu move and resize."""
        return self._keyboard_page

    def setKeyboardPageStep(self, step):
        """Set the Shift-arrow distance for system menu move and resize."""
        self._keyboard_page = max(1, int(step))

    def sizeHint(self):
        """Return the default document size, expanded for the child hint."""
        hint = self._widget.sizeHint() + QSize(2, _TITLE + 1) if self._widget is not None else QSize()
        return QSize(320, 220).expandedTo(hint)

    def windowState(self):
        """Return the state of the internal window."""
        return self._state

    def setWindowState(self, state):
        """Restore, minimize or maximize this internal window."""
        state = Qt.WindowState(state)
        mode = state & (Qt.WindowMinimized | Qt.WindowMaximized | Qt.WindowFullScreen)
        self._shaded = False
        self._set_state(mode | (self._state & Qt.WindowActive))
        if state & Qt.WindowActive:
            self.activateWindow()

    def _set_state(self, state):
        old, self._state = self._state, state
        self._arrange()
        if self._area is not None:
            self._area._layout_viewport()
        if old != state:
            self.windowStateChanged.emit(old, state)

    def isActiveWindow(self):
        """Return whether this is the active document."""
        return bool(self._state & Qt.WindowActive)

    def activateWindow(self):
        """Activate the document in its area."""
        if self._area is not None:
            self._area.setActiveSubWindow(self)

    def isShaded(self):
        """Return whether only the title bar is showing."""
        return self._shaded

    def showShaded(self):
        """Collapse the document while leaving its title at its current position."""
        self._shaded = True
        self._set_state(self._state & Qt.WindowActive)
        type(self).show(self)

    def _toggle_maximize(self):
        if self.isMaximized() or self.isMinimized() or self.isShaded():
            self.showNormal()
        else:
            self.showMaximized()

    def _is_tabbed(self):
        return self._area is not None and self._area.viewMode() == self._area.TabbedView

    def _title_height(self):
        if self._is_tabbed():
            return 0
        return _SLIM if self.isMaximized() else _TITLE

    def _arrange(self):
        if not hasattr(self, "_edges"):
            return
        w, h = self.width(), self.height()
        title = self._title_height()
        rtl = self.layoutDirection() == Qt.RightToLeft

        def place(rect):
            return QRect(w - rect.right() - 1, rect.y(), rect.width(), rect.height()) if rtl else rect

        system, minimize, maximize, close = self._buttons
        minimize.setVisible(title > 0 and not self.isMinimized())
        for button in (system, maximize, close):
            button.setVisible(title > 0)
        maximize.glyph = "window-restore" if self.isMaximized() or self.isMinimized() or self.isShaded() else "window-maximize"
        system.setGeometry(place(QRect(4, (title - _BUTTON) // 2, _BUTTON, _BUTTON)))
        right_buttons = (close, maximize) if self.isMinimized() else (close, maximize, minimize)
        for i, button in enumerate(right_buttons, 1):
            button.setGeometry(place(QRect(w - 4 - i * _BUTTON, (title - _BUTTON) // 2, _BUTTON, _BUTTON)))
        self._title_rect = place(QRect(32, 0, max(0, w - 40 - len(right_buttons) * _BUTTON), title))
        if self._widget is not None:
            self._widget.setGeometry(1, title, max(0, w - 2), max(0, h - title - 1))
            self._widget.setVisible(not (self.isMinimized() or self._shaded) or self._is_tabbed())
        for (x, y), edge in self._edges.items():
            corner = bool(x and y)
            extent = 2 * _EDGE if corner else _EDGE
            edge.setGeometry(0 if x < 0 else max(0, w - extent) if x else extent,
                             0 if y < 0 else max(0, h - extent) if y else extent,
                             extent if x else max(0, w - 2 * extent),
                             extent if y else max(0, h - 2 * extent))
            edge.setVisible(not (self.isMaximized() or self.isMinimized() or self._shaded or self._is_tabbed()))
            edge.raise_()
        # Keep the title controls clickable where they meet the top resize strip.
        for button in self._buttons:
            button.raise_()
        self._request_update()

    def _remember_geometry(self):
        if not (self._positioning or self._is_tabbed() or self.isMaximized() or self.isMinimized() or self.isShaded()):
            offset = self._area._scroll_offset() if self._area is not None else QPoint()
            self._normal = self.geometry().translated(offset)
            if self._area is not None:
                self._area._layout_viewport()

    def _geometry_changed(self, old):
        super()._geometry_changed(old)
        if hasattr(self, "_positioning"):
            self._remember_geometry()

    def resizeEvent(self, event):
        """Arrange chrome after a geometry change."""
        self._arrange()

    def changeEvent(self, event):
        """Update the title when inherited presentation properties change."""
        super().changeEvent(event)
        self._arrange()

    def setVisible(self, visible):
        """Show or hide the document within its area."""
        if self._area is None:
            super().setVisible(visible)
        elif visible:
            self._area._show_document(self)
        else:
            self._area._hide_document(self)

    def close(self):
        """Request document close, respecting a veto from its child widget."""
        if not super().close():
            return False
        if self._area is not None:
            self._area._forget(self)
        return True

    def closeEvent(self, event):
        """Offer the contained widget a chance to veto close."""
        if self._widget is not None and not type(self._widget).close(self._widget):
            event.ignore()
        else:
            event.accept()

    def paintEvent(self, event):
        """Draw the internal window surface, border and title."""
        _draw(self, MDI_FRAME, active=self.isActiveWindow(), maximized=self.isMaximized() or self._is_tabbed(),
              title=self.windowTitle(), title_rect=self._title_rect)

    def _child_clip_path(self):
        if not (self.isMaximized() or self._is_tabbed()):
            return mdi_inner_path(self.rect())

    def mouseDoubleClickEvent(self, event):
        """Maximize or restore on a double click in the title."""
        if event.button() == Qt.LeftButton and 0 <= event.pos().y() < self._title_height():
            self.activateWindow()
            self._toggle_maximize()
            event.accept()
        else:
            event.ignore()

    def mousePressEvent(self, event):
        """Begin dragging a title bar or activate an empty document."""
        self.activateWindow()
        if not (self.isMaximized() or self.isMinimized()) and 0 <= event.pos().y() < self._title_height():
            self._start_pointer(event, (0, 0))
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        """Update geometry during a title drag."""
        self._move_pointer(event)

    def mouseReleaseEvent(self, event):
        """Finish a title drag."""
        self._end_pointer(event)

    def _start_pointer(self, event, edge):
        if event.button() != Qt.LeftButton:
            event.ignore()
            return
        self.activateWindow()
        self._start_drag(edge, event.globalPos())
        event.accept()

    def _start_drag(self, edge, point, *, keyboard=False):
        if self._area is None:
            return
        self._drag = (edge, point, QRect(self._normal), QRect(self._normal), keyboard)
        option = self.RubberBandResize if edge != (0, 0) else self.RubberBandMove
        if self.testOption(option):
            try:
                from .rubberband import QRubberBand
            except ImportError:
                self._outline = _Outline(self.parentWidget())
                self._outline.setAttribute(Qt.WA_TransparentForMouseEvents)
            else:
                self._outline = QRubberBand(QRubberBand.Rectangle, self.parentWidget())
                self._outline.setAttribute(Qt.WA_TransparentForMouseEvents)
            self._outline.setGeometry(self.geometry())
            self._outline.show()
            self._outline.raise_()

    def _move_pointer(self, event):
        if self._drag is None:
            event.ignore()
            return
        self._update_drag(event.globalPos())
        event.accept()

    def _update_drag(self, point):
        edge, start, original, _, keyboard = self._drag
        delta = point - start
        x, y = edge
        if edge == (0, 0):
            proposed = original.translated(delta)
        else:
            min_w = max(_MIN_WIDTH, self.minimumWidth())
            min_h = max(_MIN_HEIGHT, self.minimumHeight())
            dx = min(delta.x(), original.width() - min_w) if x < 0 else max(delta.x(), min_w - original.width())
            dy = min(delta.y(), original.height() - min_h) if y < 0 else max(delta.y(), min_h - original.height())
            proposed = original.adjusted(dx if x < 0 else 0, dy if y < 0 else 0,
                                         dx if x > 0 else 0, dy if y > 0 else 0)
        self._drag = (edge, start, original, proposed, keyboard)
        if self._outline is not None:
            self._outline.setGeometry(proposed.translated(-self._area._scroll_offset()))
        else:
            self._normal = proposed
            self._area._layout_viewport()

    def _finish_drag(self, cancel=False):
        if self._drag is None:
            return
        self._normal = self._drag[2 if cancel else 3]
        self._drag = None
        if self._outline is not None:
            self._outline.hide()
            self._outline.deleteLater()
            self._outline = None
        self._area._layout_viewport()

    def _end_pointer(self, event):
        if self._drag is not None and event.button() == Qt.LeftButton:
            self._finish_drag()
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        """Handle arrow keys during a system menu move or resize."""
        if self._drag is not None and self._drag[-1]:
            key = event.key()
            directions = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0),
                          Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
            if key in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
                self._finish_drag(key == Qt.Key_Escape)
            elif key in directions:
                edge, start, original, proposed, _ = self._drag
                step = self._keyboard_page if event.modifiers() & Qt.ShiftModifier else self._keyboard_step
                x, y = directions[key]
                previous = (proposed.bottomRight() - original.bottomRight() if edge != (0, 0)
                            else proposed.topLeft() - original.topLeft())
                self._update_drag(start + previous + QPoint(x * step, y * step))
            else:
                event.ignore()
                return
            event.accept()
        else:
            event.ignore()

    def _menu_drag(self, edge):
        self.setFocus(Qt.MenuBarFocusReason)
        self._start_drag(edge, QPoint(), keyboard=True)

    def systemMenu(self):
        """Return the menu of internal window operations."""
        if self._menu is None:
            menu = self._menu = QMenu(self)
            menu.addAction("&Restore", self.showNormal)
            menu.addAction("&Move", lambda: self._menu_drag((0, 0)))
            menu.addAction("&Size", lambda: self._menu_drag((1, 1)))
            menu.addAction("Mi&nimize", self.showMinimized)
            menu.addAction("Ma&ximize", self.showMaximized)
            menu.addSeparator()
            menu.addAction("&Close", self.close)
            stay = menu.addAction("Stay on &Top")
            stay.setCheckable(True)
            stay.toggled.connect(self._set_on_top)
            stay.setChecked(bool(self._document_flags & Qt.WindowStaysOnTopHint))
        return self._menu

    def setSystemMenu(self, menu):
        """Replace the system menu."""
        self._menu = menu
        if menu is not None:
            menu.setParent(self, Qt.Popup)

    def _open_menu(self):
        self.activateWindow()
        button = self._buttons[0]
        self.systemMenu().popup(button.mapToGlobal(QPoint(0, button.height())))

    def _set_on_top(self, enabled):
        if enabled:
            self._document_flags |= Qt.WindowStaysOnTopHint
        else:
            self._document_flags &= ~Qt.WindowStaysOnTopHint
        if self._area is not None:
            self._area._restack()


class QMdiArea(QAbstractScrollArea):
    """Manage a group of internal documents inside a scrollable workspace."""

    class AreaOption(IntFlag):
        """Configure how activation affects maximized windows."""

        DontMaximizeSubWindowOnActivation = 1

    AreaOptions = AreaOption
    DontMaximizeSubWindowOnActivation = AreaOption.DontMaximizeSubWindowOnActivation

    class WindowOrder(IntEnum):
        """Choose how documents are ordered for listing and cycling."""

        CreationOrder, StackingOrder, ActivationHistoryOrder = range(3)

    CreationOrder, StackingOrder, ActivationHistoryOrder = WindowOrder

    class ViewMode(IntEnum):
        """Switch between independent windows and document tabs."""

        SubWindowView, TabbedView = range(2)

    SubWindowView, TabbedView = ViewMode
    subWindowActivated = Signal(QMdiSubWindow)

    def __init__(self, parent=None):
        self._windows = []
        self._shown = []
        self._history = []
        self._active = None
        self._mode = self.SubWindowView
        self._order = self.CreationOrder
        self._options = self.AreaOption(0)
        self._tab_position = QTabWidget.North
        self._tab_shape = QTabWidget.Rounded
        self._background = None
        self._changing = False
        self._tabs = None
        super().__init__(parent)
        self.setFrameShape(self.NoFrame)
        self._tabs = QTabBar(self)
        self._tabs.setDocumentMode(True)
        self._tabs.setExpanding(False)
        self._tabs.hide()
        self._tabs.currentChanged.connect(self._tab_selected)
        self._tabs.tabCloseRequested.connect(self._tab_close)
        self._kestrel_app.focusChanged.connect(self._focus_changed)
        for sequence, callback in (("Ctrl+F6", self.activateNextSubWindow),
                                   ("Ctrl+Shift+F6", self.activatePreviousSubWindow)):
            shortcut = QShortcut(sequence, self, context=Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)

    def sizeHint(self):
        """Return the preferred initial workspace size."""
        return QSize(640, 400)

    def addSubWindow(self, widget, flags=Qt.WindowFlags(0)):
        """Manage an existing subwindow or wrap a document widget."""
        sub = widget if isinstance(widget, QMdiSubWindow) else QMdiSubWindow(self.viewport(), flags)
        if sub in self._windows:
            return sub
        if sub._area is not None:
            sub._area.removeSubWindow(sub)
        sub.setParent(self.viewport(), Qt.Widget)
        if widget is not sub:
            sub.setWidget(widget)
            sub.setAttribute(Qt.WA_DeleteOnClose)
        sub._area = self
        self._windows.append(sub)
        offset = ((len(self._windows) - 1) % 8) * _TITLE
        hint = sub.sizeHint()
        sub._normal = QRect(QPoint(offset, offset), hint)
        sub.windowTitleChanged.connect(self._title_changed)
        sub.destroyed.connect(self._forget)
        # Managed visibility is independent of the page visibility in tabbed mode.
        QWidget.setVisible(sub, False)
        self._layout_viewport()
        return sub

    def removeSubWindow(self, widget):
        """Release a subwindow or detach a widget from its wrapper."""
        sub = next((entry for entry in self._windows if entry is widget or entry.widget() is widget), None)
        if sub is None:
            return
        self._forget(sub)
        if widget is sub:
            sub.setParent(None, Qt.Widget)
        else:
            sub.setWidget(None)
            sub.deleteLater()

    def _forget(self, sub):
        if sub not in self._windows:
            return
        if not self._destroying:
            self._hide_document(sub)
            sub.windowTitleChanged.disconnect(self._title_changed)
            sub.destroyed.disconnect(self._forget)
        self._windows.remove(sub)
        if sub in self._history:
            self._history.remove(sub)
        sub._area = None

    def _show_document(self, sub):
        if sub not in self._shown:
            self._shown.append(sub)
            self._sync_tabs()
        if not sub.testAttribute(Qt.WA_ShowWithoutActivating):
            self.setActiveSubWindow(sub)
        self._position_content()
        self._layout_viewport()

    def _hide_document(self, sub):
        if sub in self._shown:
            self._shown.remove(sub)
        if self._active is sub and not self._destroying:
            successor = next((window for window in reversed(self._history) if window in self._shown), None)
            self.setActiveSubWindow(successor or next(iter(self._shown), None))
        QWidget.setVisible(sub, False)
        if not self._destroying:
            self._sync_tabs()
            self._layout_viewport()

    def subWindowList(self, order=CreationOrder):
        """Return managed subwindows in the requested order."""
        order = self.WindowOrder(order)
        if order == self.StackingOrder:
            return [child for child in self.viewport().children() if child in self._windows]
        if order == self.ActivationHistoryOrder:
            return [sub for sub in self._windows if sub not in self._history] + list(self._history)
        return list(self._windows)

    def activeSubWindow(self):
        """Return the active document, if any."""
        return self._active

    def currentSubWindow(self):
        """Return the current or most recently active visible document."""
        return self._active or next((window for window in reversed(self._history) if window in self._shown), None)

    def setActiveSubWindow(self, window):
        """Activate, raise and focus a visible document, or clear activation."""
        if self._changing or window is self._active or (window is not None and window not in self._shown):
            return
        self._changing = True
        try:
            old = self._active
            transfer_max = (old is not None and old.isMaximized() and self._mode == self.SubWindowView
                            and not self.testOption(self.DontMaximizeSubWindowOnActivation))
            if window is not None:
                window.aboutToActivate.emit()
            self._active = window
            if old is not None:
                state = old.windowState() & ~Qt.WindowActive
                old._set_state(state & ~Qt.WindowMaximized if transfer_max and window is not None else state)
            if window is not None:
                if window in self._history:
                    self._history.remove(window)
                self._history.append(window)
                window._set_state(window.windowState() | Qt.WindowActive
                                  | (Qt.WindowMaximized if transfer_max else Qt.WindowNoState))
                self._restack()
            self._sync_tabs()
            self._layout_viewport()
            focus = self._kestrel_app.focusWidget()
            if (window is not None and window.isVisible()
                    and (focus is None or (focus is not window and not window.isAncestorOf(focus)))):
                child = window.widget()
                target = child if child is not None and child.isVisible() and child.focusPolicy() != Qt.NoFocus else window
                target.setFocus()
        finally:
            self._changing = False
        self.subWindowActivated.emit(window)

    def _focus_changed(self, old, focus):
        while focus is not None and focus is not self:
            if isinstance(focus, QMdiSubWindow) and focus in self._shown:
                self.setActiveSubWindow(focus)
                break
            focus = focus.parentWidget()

    def _restack(self):
        if self._active is not None:
            self._active.raise_()
        for sub in self._shown:
            if sub._document_flags & Qt.WindowStaysOnTopHint:
                sub.raise_()

    def activationOrder(self):
        """Return the order used to cycle documents."""
        return self._order

    def setActivationOrder(self, order):
        """Choose the order used by next and previous activation."""
        self._order = self.WindowOrder(order)

    def _cycle(self, offset):
        windows = [sub for sub in self.subWindowList(self._order) if sub in self._shown]
        if windows:
            start = windows.index(self._active) if self._active in windows else (-1 if offset > 0 else 0)
            self.setActiveSubWindow(windows[(start + offset) % len(windows)])

    def activateNextSubWindow(self):
        """Activate the next document in the configured order."""
        self._cycle(1)

    def activatePreviousSubWindow(self):
        """Activate the preceding document in the configured order."""
        self._cycle(-1)

    def closeActiveSubWindow(self):
        """Request close on the current document."""
        if self._active is not None:
            type(self._active).close(self._active)

    def closeAllSubWindows(self):
        """Request close on every document."""
        for sub in list(self._windows):
            type(sub).close(sub)

    def _arrange_windows(self, rectangles):
        for sub, rect in zip(self._shown, rectangles):
            sub._shaded = False
            sub._set_state(sub.windowState() & Qt.WindowActive)
            sub._normal = rect
        self.horizontalScrollBar().setValue(0)
        self.verticalScrollBar().setValue(0)
        self._layout_viewport()

    def tileSubWindows(self):
        """Fit the visible documents into a nonoverlapping grid."""
        if not self._shown:
            return
        if self._mode == self.TabbedView:
            self.setViewMode(self.SubWindowView)
        size = self.maximumViewportSize()
        count = len(self._shown)
        columns = ceil(sqrt(count))
        rows = ceil(count / columns)
        rects = []
        for row in range(rows):
            cells = min(columns, count - row * columns)
            y0, y1 = row * size.height() // rows, (row + 1) * size.height() // rows
            for column in range(cells):
                x0, x1 = column * size.width() // cells, (column + 1) * size.width() // cells
                rects.append(QRect(x0, y0, x1 - x0, y1 - y0))
        self._arrange_windows(rects)

    def cascadeSubWindows(self):
        """Stagger visible windows by one title-bar height."""
        if self._mode == self.TabbedView:
            self.setViewMode(self.SubWindowView)
        size = self.maximumViewportSize()
        width, height = max(_MIN_WIDTH, size.width() * 3 // 4), max(_MIN_HEIGHT, size.height() * 3 // 4)
        self._arrange_windows(QRect(i * _TITLE, i * _TITLE, width, height) for i in range(len(self._shown)))

    def setOption(self, option, on=True):
        """Enable or disable an area option."""
        self._options = self._options | option if on else self._options & ~option

    def testOption(self, option):
        """Return whether an area option is enabled."""
        return bool(self._options & option)

    def background(self):
        """Return the workspace brush resolved against the current palette."""
        return QBrush(self._background) if self._background is not None else mdi_background(self.palette())

    def setBackground(self, background):
        """Set the workspace brush."""
        self._background = QBrush(background)
        self.viewport().update()

    def viewMode(self):
        """Return whether the area shows internal windows or tabs."""
        return self._mode

    def setViewMode(self, mode):
        """Switch between free window geometry and document tabs."""
        mode = self.ViewMode(mode)
        if mode == self._mode:
            return
        self._mode = mode
        self._tabs.setVisible(mode == self.TabbedView)
        self._sync_tabs()
        self._position_tabs()
        for sub in self._windows:
            sub._arrange()
        self._layout_viewport()

    def tabsClosable(self):
        """Return whether document tabs show close controls."""
        return self._tabs.tabsClosable()

    def setTabsClosable(self, enabled):
        """Show or hide close controls on document tabs."""
        self._tabs.setTabsClosable(enabled)

    def tabsMovable(self):
        """Return whether document tabs can be reordered."""
        return self._tabs.isMovable()

    def setTabsMovable(self, enabled):
        """Enable dragging to reorder document tabs."""
        self._tabs.setMovable(enabled)

    def documentMode(self):
        """Return the tab bar's document-mode setting."""
        return self._tabs.documentMode()

    def setDocumentMode(self, enabled):
        """Change the tab bar's document-mode setting."""
        self._tabs.setDocumentMode(enabled)

    def tabPosition(self):
        """Return the side where document tabs are displayed."""
        return self._tab_position

    def setTabPosition(self, position):
        """Display document tabs at the given side of the workspace."""
        self._tab_position = QTabWidget.TabPosition(position)
        self._position_tabs()

    def tabShape(self):
        """Return the shape of the document tabs."""
        return self._tab_shape

    def setTabShape(self, shape):
        """Select rounded or triangular document tabs."""
        self._tab_shape = QTabWidget.TabShape(shape)
        self._position_tabs()

    def _position_tabs(self):
        if self._tabs is None:
            return
        if self._mode == self.SubWindowView:
            self.setViewportMargins(0, 0, 0, 0)
            return
        pos = self._tab_position
        self._tabs.setShape(QTabBar.Shape(int(pos) + 4 * int(self._tab_shape)))
        hint = self._tabs.sizeHint()
        w, h = self.width(), self.height()
        if pos in (QTabWidget.East, QTabWidget.West):
            thickness = hint.width()
            x = 0 if pos == QTabWidget.West else max(0, w - thickness)
            self._tabs.setGeometry(x, 0, thickness, h)
            self.setViewportMargins(thickness if x == 0 else 0, 0, thickness if x else 0, 0)
        else:
            thickness = hint.height()
            y = 0 if pos == QTabWidget.North else max(0, h - thickness)
            self._tabs.setGeometry(0, y, w, thickness)
            self.setViewportMargins(0, thickness if y == 0 else 0, 0, thickness if y else 0)

    def _sync_tabs(self):
        if self._tabs is None or self._mode != self.TabbedView:
            return
        blocked = self._tabs.blockSignals(True)
        try:
            for i in reversed(range(self._tabs.count())):
                if self._tabs.tabData(i) not in self._shown:
                    self._tabs.removeTab(i)
            existing = [self._tabs.tabData(i) for i in range(self._tabs.count())]
            for sub in self._shown:
                if sub not in existing:
                    i = self._tabs.addTab(sub.windowTitle())
                    self._tabs.setTabData(i, sub)
            index = next((i for i in range(self._tabs.count()) if self._tabs.tabData(i) is self._active), -1)
            if index >= 0:
                self._tabs.setCurrentIndex(index)
        finally:
            self._tabs.blockSignals(blocked)

    def _title_changed(self, title):
        for i in range(self._tabs.count()):
            if self._tabs.tabData(i) is self.sender():
                self._tabs.setTabText(i, title)
                break
        if self.sender() is not None:
            self.sender().update()

    def _tab_selected(self, index):
        self.setActiveSubWindow(self._tabs.tabData(index))

    def _tab_close(self, index):
        sub = self._tabs.tabData(index)
        if sub is not None:
            type(sub).close(sub)

    def _content_ranges(self, size):
        if self._mode == self.TabbedView or any(sub.isMaximized() for sub in self._shown):
            return (0, 0), (0, 0)
        extent = QRect(QPoint(), size)
        for sub in self._shown:
            if not sub.isMinimized():
                rect = sub._normal
                if sub.isShaded():
                    rect = QRect(rect.x(), rect.y(), rect.width(), _TITLE)
                extent = extent.united(rect)
        return (min(0, extent.left()), max(0, extent.right() + 1 - size.width())), (
            min(0, extent.top()), max(0, extent.bottom() + 1 - size.height()))

    def _scroll_offset(self):
        return QPoint(self.horizontalScrollBar().value(), self.verticalScrollBar().value())

    def _apply_viewport_size(self, size):
        self.horizontalScrollBar().setPageStep(size.width())
        self.verticalScrollBar().setPageStep(size.height())

    def _position_content(self):
        viewport = self.viewport()
        minimized = 0
        shelf_width = min(200, max(_MIN_WIDTH, viewport.width()))
        across = max(1, viewport.width() // shelf_width)
        for sub in self._shown:
            if self._mode == self.TabbedView or sub.isMaximized():
                rect = viewport.rect()
            elif sub.isMinimized():
                row, column = divmod(minimized, across)
                rect = QRect(column * shelf_width, max(0, viewport.height() - (row + 1) * _TITLE), shelf_width, _TITLE)
                minimized += 1
            else:
                rect = sub._normal.translated(-self._scroll_offset())
                if sub.isShaded():
                    rect.setHeight(_TITLE)
            sub._positioning = True
            try:
                sub.setGeometry(rect)
                QWidget.setVisible(sub, self._mode == self.SubWindowView or sub is self._active)
            finally:
                sub._positioning = False
        for sub in self._shown:
            if sub.isMinimized() and self._mode == self.SubWindowView:
                sub.raise_()

    def scrollContentsBy(self, dx, dy):
        """Move document geometry in response to workspace scrolling."""
        self._position_content()

    def viewportEvent(self, event):
        """Paint the workspace background and route scroll events."""
        if event.type() == QEvent.Paint:
            _draw(self.viewport(), MDI_AREA, background=self.background())
            return True
        return super().viewportEvent(event)

    def resizeEvent(self, event):
        """Lay out the workspace and tab strip."""
        super().resizeEvent(event)
        self._position_tabs()
