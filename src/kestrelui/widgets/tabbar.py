"""Tab selection, overflow navigation, and drag reordering."""

from dataclasses import dataclass, field
from enum import IntEnum

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEasingCurve, QEvent, QPoint, QRect, QSize, Qt, QVariantAnimation, Signal
from kestrelui.gui import QFont, QFontMetrics, QIcon

from .style import QStyle, QStyleOptionTab, QStyleOptionTabBarBase, QStylePainter
from .widget import QWidget


_TAB_HEIGHT = 34
_SCROLL_BUTTON_WIDTH = 24


@dataclass(eq=False)
class _Tab:
    text: str
    icon: QIcon
    data: object = None
    tooltip: str = ""
    enabled: bool = True
    visible: bool = True
    rect: QRect = field(default_factory=QRect)
    buttons: dict = field(default_factory=dict)


class _TabCloseButton(QWidget):
    """Host the close target while the strip paints and handles it in tab order."""


class _TabScrollButton(QWidget):
    _qss_class_name = "QToolButton"

    def __init__(self, bar, direction):
        super().__init__(bar)
        self._direction = direction
        self._pressed = False
        type(self).setObjectName(self, "ScrollLeftButton" if direction < 0 else "ScrollRightButton")

    def mousePressEvent(self, event):
        """Arm the overflow button on a primary press."""
        if event.button() == Qt.LeftButton:
            self._pressed = True
            event.accept()
        else:
            event.ignore()

    def mouseDoubleClickEvent(self, event):
        """Allow rapid clicks to navigate several tabs."""
        _virtual(self, "mousePressEvent")(event)

    def mouseReleaseEvent(self, event):
        """Advance the strip when the armed button is released inside."""
        if not self._pressed or event.button() != Qt.LeftButton:
            return super().mouseReleaseEvent(event)
        self._pressed = False
        if type(self).rect(self).contains(event.pos()):
            type(self).parentWidget(self)._scroll_tabs(self._direction)
        event.accept()

    def event(self, event):
        """Cancel the press if the overflow button loses its grab."""
        if event.type() in (QEvent.Hide, QEvent.UngrabMouse):
            self._pressed = False
        return super().event(event)

    def paintEvent(self, event):
        """Draw the overflow chevron through the tab style."""
        option = QStyleOptionTab()
        option.initFrom(self)
        option.scrollArrow = self._direction
        with QStylePainter(self) as painter:
            painter.drawControl(QStyle.CE_TabBarTab, option)


class QTabBar(QWidget):
    """Select, close, and reorder tabs in a single strip.

    All shape values are accepted. Kestrel renders the RoundedNorth layout.
    """

    _qss_background_mode = "auto"

    class Shape(IntEnum):
        """Store the requested tab outline and placement."""

        RoundedNorth, RoundedSouth, RoundedWest, RoundedEast, TriangularNorth, TriangularSouth, TriangularWest, TriangularEast = range(8)

    class SelectionBehavior(IntEnum):
        """Choose which tab becomes current after removing the active tab."""

        SelectLeftTab, SelectRightTab, SelectPreviousTab = range(3)

    class ButtonPosition(IntEnum):
        """Choose a side for a tab button."""

        LeftSide, RightSide = range(2)

    LeftSide, RightSide = ButtonPosition

    currentChanged = Signal(int)
    tabCloseRequested = Signal(int)
    tabBarClicked = Signal(int)
    tabBarDoubleClicked = Signal(int)
    tabMoved = Signal(int, int)
    _kestrel_focus_control = QStyle.CE_TabBarTab
    _honor_tab_shape = False

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tabs = []
        self._current = None
        self._history = []
        self._hovered = None
        self._hover_pos = None
        self._fading_tab = None
        self._hover_start = 0.0
        self._fade_start = 0.0
        self._hover_animation = QVariantAnimation(self)
        type(self._hover_animation).setDuration(self._hover_animation, 120)
        type(self._hover_animation).setEasingCurve(self._hover_animation, QEasingCurve.OutCubic)
        type(self._hover_animation).setStartValue(self._hover_animation, 0.0)
        type(self._hover_animation).setEndValue(self._hover_animation, 1.0)
        _signal(self._hover_animation, "valueChanged").connect(lambda amount: self._request_update())
        self._pressed = None
        self._pressed_close = None
        self._press_pos = QPoint()
        self._closable = self._movable = self._document = False
        self._draw_base = self._expanding = self._scroll_buttons = True
        self._elide = Qt.ElideRight
        self._shape = self.RoundedNorth
        self._selection_behavior = self.SelectRightTab
        self._offset = self._total_width = 0
        self._clip = QRect()
        self._icon_size = QSize(16, 16)
        self._left = _TabScrollButton(self, -1)
        self._right = _TabScrollButton(self, 1)
        type(self._left).hide(self._left)
        type(self._right).hide(self._right)
        type(self).setFocusPolicy(self, Qt.TabFocus)
        type(self).setMouseTracking(self, True)

    def _tab(self, index):
        return self._tabs[index] if 0 <= index < len(self._tabs) else None

    def _index(self, tab):
        return self._tabs.index(tab) if tab in self._tabs else -1

    def count(self):
        """Return the number of tabs, including hidden tabs."""
        return len(self._tabs)

    def addTab(self, *args):
        """Append a text tab or an icon-and-text tab."""
        return type(self).insertTab(self, type(self).count(self), *args)

    def insertTab(self, index, *args):
        """Insert a tab and return its final index."""
        if len(args) == 1:
            icon, text = QIcon(), args[0]
        elif len(args) == 2:
            icon, text = QIcon(args[0]), args[1]
        else:
            raise TypeError("expected text or icon and text")
        index = int(index)
        if not 0 <= index <= type(self).count(self):
            index = type(self).count(self)
        tab = _Tab(str(text), icon)
        self._tabs.insert(index, tab)
        self._changed()
        if self._current is None:
            self._select(tab)
        return index

    def removeTab(self, index):
        """Remove a tab and apply the current selection policy."""
        tab = self._tab(index)
        if tab is None:
            return
        self._tabs.pop(index)
        for button in tab.buttons.values():
            if button is None:
                continue
            button.hide()
            if isinstance(button, _TabCloseButton):
                button.deleteLater()
        self._history = [entry for entry in self._history if entry is not tab]
        for name in ("_hovered", "_fading_tab", "_pressed", "_pressed_close"):
            if getattr(self, name) is tab:
                setattr(self, name, None)
        self._changed()
        if tab is self._current:
            self._select(self._replacement(index))

    def _replacement(self, index):
        left = list(reversed(self._tabs[:index]))
        right = self._tabs[index:]
        if self._selection_behavior == self.SelectLeftTab:
            choices = left + right
        elif self._selection_behavior == self.SelectPreviousTab:
            choices = list(reversed(self._history)) + right + left
        else:
            choices = right + left
        return next((tab for tab in choices if tab.visible and tab.enabled), None)

    def currentIndex(self):
        """Return the selected tab's index or -1."""
        return self._index(self._current)

    def setCurrentIndex(self, index):
        """Select a visible tab."""
        tab = self._tab(index)
        if tab is not None and tab.visible:
            self._select(tab)

    def _select(self, tab):
        if tab is self._current:
            return
        previous = self._current
        if previous in self._tabs:
            self._history = [entry for entry in self._history if entry is not previous]
            self._history.append(previous)
        self._current = tab
        if self._styled_tabs():
            self._changed()
        else:
            self._layout_tab_buttons()
        if tab is not None:
            self._make_visible(tab)
        self._request_update()
        _signal(self, "currentChanged").emit(type(self).currentIndex(self))

    def tabText(self, index):
        """Return the tab's label."""
        tab = self._tab(index)
        return tab.text if tab is not None else ""

    def setTabText(self, index, text):
        """Replace the label of an existing tab."""
        tab = self._tab(index)
        if tab is not None:
            tab.text = str(text)
            self._changed()

    def tabIcon(self, index):
        """Return a copy of the tab's icon."""
        tab = self._tab(index)
        return QIcon(tab.icon) if tab is not None else QIcon()

    def setTabIcon(self, index, icon):
        """Replace a tab's icon."""
        tab = self._tab(index)
        if tab is not None:
            tab.icon = QIcon(icon)
            self._changed()

    def iconSize(self):
        """Return the space reserved for tab icons."""
        return QSize(self._icon_size)

    def setIconSize(self, size):
        """Change the size reserved for tab icons."""
        self._icon_size = QSize(size)
        self._changed()

    def tabData(self, index):
        """Return the application data associated with a tab."""
        tab = self._tab(index)
        return tab.data if tab is not None else None

    def setTabData(self, index, data):
        """Associate application data with a tab."""
        tab = self._tab(index)
        if tab is not None:
            tab.data = data

    def tabToolTip(self, index):
        """Return the tooltip of a tab."""
        tab = self._tab(index)
        return tab.tooltip if tab is not None else ""

    def setTabToolTip(self, index, tip):
        """Set the tooltip shown when hovering over a tab."""
        tab = self._tab(index)
        if tab is not None:
            tab.tooltip = str(tip)
            if tab is self._hovered:
                type(self).setToolTip(self, tab.tooltip)

    def isTabEnabled(self, index):
        """Return whether the tab accepts selection by the user."""
        tab = self._tab(index)
        return tab is not None and tab.enabled

    def setTabEnabled(self, index, enabled):
        """Enable or disable user interaction on a tab."""
        tab = self._tab(index)
        if tab is None or tab.enabled == bool(enabled):
            return
        tab.enabled = bool(enabled)
        if tab is self._current and not enabled:
            replacement = self._replacement(index + 1)
            if replacement is not None:
                self._select(replacement)
        elif self._current is None and enabled and tab.visible:
            self._select(tab)
        self._layout_tab_buttons()
        self._request_update()

    def isTabVisible(self, index):
        """Return whether the tab participates in the strip."""
        tab = self._tab(index)
        return tab is not None and tab.visible

    def setTabVisible(self, index, visible):
        """Show or hide a tab while retaining its data and index."""
        tab = self._tab(index)
        if tab is None or tab.visible == bool(visible):
            return
        tab.visible = bool(visible)
        self._changed()
        if not visible and tab is self._current:
            self._select(self._replacement(index + 1))
        elif visible and self._current is None and tab.enabled:
            self._select(tab)

    def tabsClosable(self):
        """Return whether tabs display close affordances."""
        return self._closable

    def setTabsClosable(self, closeable):
        """Show close affordances on hovered and selected tabs."""
        closeable = bool(closeable)
        if closeable == self._closable:
            return
        self._closable = closeable
        if not closeable:
            for tab in self._tabs:
                button = tab.buttons.get(self.RightSide)
                if isinstance(button, _TabCloseButton):
                    del tab.buttons[self.RightSide]
                    button.hide()
                    button.deleteLater()
        self._pressed_close = None
        self._changed()

    def tabButton(self, index, position):
        """Return the button widget on the given side of a tab."""
        tab = self._tab(index)
        return tab.buttons.get(self.ButtonPosition(position)) if tab is not None else None

    def setTabButton(self, index, position, widget):
        """Install a widget on the given side of a tab, or remove it with None."""
        tab = self._tab(index)
        if tab is None:
            return
        position = self.ButtonPosition(position)
        previous = tab.buttons.get(position)
        if previous is widget:
            return
        if previous is not None:
            previous.hide()
            if isinstance(previous, _TabCloseButton):
                previous.deleteLater()
        # An empty slot explicitly replaces the automatic close button.
        if widget is not None:
            widget.setParent(self)
        tab.buttons[position] = widget
        self._changed()

    def isMovable(self):
        """Return whether tabs can be reordered by dragging."""
        return self._movable

    def setMovable(self, movable):
        """Allow or disallow reordering by dragging."""
        self._movable = bool(movable)

    def elideMode(self):
        """Return the mode used when labels exceed their available width."""
        return self._elide

    def setElideMode(self, mode):
        """Set how the style shortens long labels."""
        self._elide = Qt.TextElideMode(mode)
        self._changed()

    def usesScrollButtons(self):
        """Return whether an overflowing strip can show chevrons."""
        return self._scroll_buttons

    def setUsesScrollButtons(self, useButtons):
        """Enable or disable the overflow chevrons."""
        self._scroll_buttons = bool(useButtons)
        self._changed()

    def expanding(self):
        """Return whether tabs share surplus strip width."""
        return self._expanding

    def setExpanding(self, enabled):
        """Choose whether tabs expand to fill the strip."""
        self._expanding = bool(enabled)
        self._changed()

    def documentMode(self):
        """Return the document presentation flag."""
        return self._document

    def setDocumentMode(self, set):
        """Set document presentation mode."""
        self._document = bool(set)
        self._request_update()

    def drawBase(self):
        """Return whether the divider baseline is drawn."""
        return self._draw_base

    def setDrawBase(self, drawTheBase):
        """Show or hide the divider baseline."""
        self._draw_base = bool(drawTheBase)
        self._request_update()

    def selectionBehaviorOnRemove(self):
        """Return the policy for replacing a removed current tab."""
        return self._selection_behavior

    def setSelectionBehaviorOnRemove(self, behavior):
        """Choose how removal selects another tab."""
        self._selection_behavior = self.SelectionBehavior(behavior)

    def shape(self):
        """Return the requested tab shape."""
        return self._shape

    def setShape(self, shape):
        """Set the requested tab shape."""
        shape = self.Shape(shape)
        if shape != self._shape:
            self._shape = shape
            self._changed()

    def _vertical_strip(self):
        return (self._honor_tab_shape or self._styled_tabs()) and int(self._shape) % 4 in (2, 3)

    def _styled_tabs(self):
        context = self._qss_context
        return context is not None and "tab" in context.plan.groups

    def _strip_size(self, length):
        return QSize(_TAB_HEIGHT, length) if self._vertical_strip() else QSize(length, _TAB_HEIGHT)

    def _visual_tab_rect(self, rect):
        if self._vertical_strip() and not rect.isEmpty():
            return QRect(type(self).width(self) - rect.bottom() - 1, rect.x(), rect.height(), rect.width())
        return rect

    def _logical_button_rect(self, rect):
        if self._vertical_strip() and not rect.isEmpty():
            return QRect(rect.y(), type(self).width(self) - rect.right() - 1, rect.height(), rect.width())
        return rect

    def _button_size(self, tab, side):
        button = tab.buttons.get(side)
        if isinstance(button, _TabCloseButton):
            return QSize(16, 16)
        if button is None:
            return QSize()
        hint = button.sizeHint().expandedTo(button.minimumSizeHint())
        size = hint if hint.isValid() else button.size()
        size = size.expandedTo(button.minimumSize()).boundedTo(button.maximumSize())
        return size.transposed() if self._vertical_strip() else size

    def _has_close_button(self, tab):
        return isinstance(tab.buttons.get(self.RightSide), _TabCloseButton)

    def _tab_font(self):
        font = QFont(type(self).font(self))
        font.setWeight(QFont.DemiBold)
        return font

    def _preferred_width(self, tab, metrics):
        icon = self._icon_size.width() + 6 if not tab.icon.isNull() else 0
        buttons = sum(size.width() + 6 for side in self.ButtonPosition
                      if (size := self._button_size(tab, side)).width() > 0)
        return max(36, metrics.size(Qt.TextShowMnemonic, tab.text).width() + 24 + icon + buttons)

    def _natural_widths(self):
        metrics = QFontMetrics(self._tab_font())
        return [width for width, _ in self._natural_sizes(metrics)]

    def _natural_sizes(self, metrics):
        if not self._styled_tabs():
            return [(self._preferred_width(tab, metrics), _TAB_HEIGHT) for tab in self._tabs if tab.visible]
        from .style.kestrel._qss_tabs import measure

        sizes = []
        visible = [tab for tab in self._tabs if tab.visible]
        for index, tab in enumerate(visible):
            option = QStyleOptionTab()
            self._tab_option(option, tab, visible, index)
            size = measure(self, option, QSize(self._preferred_width(tab, metrics), _TAB_HEIGHT))
            sizes.append((size.width(), size.height()))
        return sizes

    def _scroll_width(self):
        if self._qss_context is not None:
            part = self._qss_rule("scroller")
            if part.values:
                return max(1, part.metrics(self).length("width", 2 * _SCROLL_BUTTON_WIDTH) // 2)
        return _SCROLL_BUTTON_WIDTH

    def sizeHint(self):
        """Return the preferred strip size before overflow."""
        sizes = self._natural_sizes(QFontMetrics(self._tab_font()))
        length, breadth = sum(width for width, _ in sizes), max((h for _, h in sizes), default=_TAB_HEIGHT)
        return QSize(breadth, length) if self._vertical_strip() else QSize(length, breadth)

    def minimumSizeHint(self):
        """Return a strip size that preserves navigation in a narrow slot."""
        natural = sum(self._natural_widths())
        return self._strip_size(min(natural, 2 * _SCROLL_BUTTON_WIDTH + 36))

    def _changed(self):
        self._layout_tabs()
        type(self).updateGeometry(self)
        self._request_update()

    def _layout_tabs(self):
        if self._closable:
            for tab in self._tabs:
                if self.RightSide not in tab.buttons:
                    tab.buttons[self.RightSide] = _TabCloseButton(self)
        widths = self._natural_widths()
        button_width = self._scroll_width()
        vertical = self._vertical_strip()
        full, breadth = (type(self).height(self), type(self).width(self)) if vertical else (type(self).width(self), type(self).height(self))
        overflow = self._scroll_buttons and sum(widths) > full and full > 2 * button_width
        available = full - 2 * button_width if overflow else full
        if widths and self._elide != Qt.ElideNone:
            if overflow:
                widths = [min(available, width) for width in widths]
            elif not self._scroll_buttons and available < sum(widths):
                # Fit all tab widths into the strip, distributing the rounding error.
                total = sum(widths)
                edges = [0]
                for width in widths:
                    edges.append(edges[-1] + width)
                widths = [round(b * available / total) - round(a * available / total)
                          for a, b in zip(edges, edges[1:])]
        if widths and self._expanding and sum(widths) < available:
            extra, remainder = divmod(available - sum(widths), len(widths))
            widths = [width + extra + (i < remainder) for i, width in enumerate(widths)]
        self._total_width = sum(widths)
        self._offset = max(0, min(self._offset if overflow else 0, self._total_width - available))
        rtl = type(self).layoutDirection(self) == Qt.RightToLeft
        self._clip = QRect(full - available if rtl else 0, 0, available, breadth)
        x = 0
        sizes = iter(widths)
        for tab in self._tabs:
            if not tab.visible:
                tab.rect = QRect()
                continue
            width = next(sizes)
            tab.rect = QRect(x, 0, width, breadth)
            x += width
        for offset, button in enumerate((self._left, self._right)):
            x = (0 if rtl else available) + offset * button_width
            type(button).setGeometry(button, self._visual_tab_rect(QRect(x, 0, button_width, breadth)))
            if type(button).isHidden(button) == overflow:
                button.setVisible(overflow)
        backward, forward = (self._right, self._left) if rtl else (self._left, self._right)
        type(backward).setEnabled(backward, self._offset > 0)
        type(forward).setEnabled(forward, self._offset + available < self._total_width)
        self._layout_tab_buttons()

    def _layout_tab_buttons(self):
        clip = self._visual_tab_rect(self._clip)
        for index in self._paint_order():
            tab = self._tabs[index]
            if not tab.buttons:
                continue
            option = QStyleOptionTab()
            type(self).initStyleOption(self, option, index)
            for side, button in tab.buttons.items():
                if button is None:
                    continue
                rect = option.leftButtonRect if side == self.LeftSide else option.rightButtonRect
                close = isinstance(button, _TabCloseButton)
                button.setGeometry(rect.intersected(clip) if close else rect)
                visible = tab.visible and rect.intersects(clip)
                if close:
                    visible = visible and tab.enabled and tab in (self._current, self._hovered)
                if button.isHidden() == visible:
                    button.setVisible(visible)
                if visible:
                    button.raise_()
        if not type(self._left).isHidden(self._left):
            self._left.raise_()
            self._right.raise_()

    def _make_visible(self, tab):
        if self._left.isHidden() or tab.rect.isEmpty():
            return
        if tab.rect.x() < self._offset:
            self._offset = tab.rect.x()
        elif tab.rect.right() >= self._offset + self._clip.width():
            self._offset = tab.rect.right() + 1 - self._clip.width()
        self._layout_tabs()

    def _scroll_tabs(self, direction):
        if type(self).layoutDirection(self) == Qt.RightToLeft:
            direction = -direction
        visible = [tab.rect for tab in self._tabs if tab.visible]
        if direction > 0:
            next_rect = next((rect for rect in visible if rect.right() >= self._offset + self._clip.width()), None)
            if next_rect is not None:
                self._offset = max(self._offset + self._clip.width() if next_rect.width() > self._clip.width()
                                   else self._offset + 1, next_rect.right() + 1 - self._clip.width())
        else:
            previous = next((rect for rect in reversed(visible) if rect.x() < self._offset), None)
            if previous is not None:
                self._offset = max(previous.x(), self._offset - self._clip.width())
        self._layout_tabs()
        self._request_update()

    def tabRect(self, index):
        """Return the tab's layout rectangle in strip coordinates."""
        return self._visual_tab_rect(self._logical_tab_rect(index))

    def _logical_tab_rect(self, index):
        tab = self._tab(index)
        if tab is None or not tab.visible:
            return QRect()
        logical = tab.rect.translated(-self._offset + self._clip.x(), 0)
        return type(self).style(self).visualRect(type(self).layoutDirection(self), self._clip, logical)

    def _paint_order(self):
        current = type(self).currentIndex(self)
        indices = [i for i, tab in enumerate(self._tabs) if tab.visible and i != current]
        if type(self).isTabVisible(self, current):
            indices.append(current)
        return indices

    def _painted_tab_rect(self, option):
        if not self._styled_tabs():
            return option.rect
        from .style.kestrel._qss_tabs import tab_rule

        rect = self._logical_button_rect(option.rect)
        part = tab_rule(self, option)
        return self._visual_tab_rect(part.metrics(self).rects(rect)["border"]) if part.box else option.rect

    def tabAt(self, position):
        """Return the topmost painted tab at a strip-local point."""
        if not self._visual_tab_rect(self._clip).contains(position):
            return -1
        styled = self._styled_tabs()
        for index in reversed(self._paint_order()):
            tab = self._tabs[index]
            if not styled and not tab.buttons:
                if type(self).tabRect(self, index).contains(position):
                    return index
                continue
            option = QStyleOptionTab()
            type(self).initStyleOption(self, option, index)
            if self._painted_tab_rect(option).contains(position):
                return index
            if tab.enabled and tab in (self._current, self._hovered) and option.closeRect.contains(position):
                return index
            if (option.leftButtonRect.contains(position)
                    or not option.hasCloseButton and option.rightButtonRect.contains(position)):
                return index
        return -1

    def _close_rect(self, index):
        option = QStyleOptionTab()
        type(self).initStyleOption(self, option, index)
        return getattr(option, "closeRect", QRect())

    def _close_at(self, index, pos):
        return (self._closable and self._tab(index) in (self._current, self._hovered)
                and self._close_rect(index).contains(pos))

    def moveTab(self, from_, to):
        """Move a tab and emit its old and new indices."""
        if self._tab(from_) is None or self._tab(to) is None or from_ == to:
            return
        self._tabs.insert(to, self._tabs.pop(from_))
        self._changed()
        _signal(self, "tabMoved").emit(from_, to)

    def _cycle(self, direction, wrap):
        if not self._tabs:
            return
        index = type(self).currentIndex(self)
        if index < 0 and direction < 0:
            index = type(self).count(self)
        for step in range(1, type(self).count(self) + 1):
            target = index + step * direction
            if not wrap and not 0 <= target < type(self).count(self):
                return
            tab = self._tabs[target % type(self).count(self)]
            if tab.enabled and tab.visible:
                self._select(tab)
                return

    def mousePressEvent(self, event):
        """Select a tab or arm its close target."""
        index = type(self).tabAt(self, event.pos())
        if event.button() == Qt.MiddleButton and self._closable and type(self).isTabEnabled(self, index):
            _signal(self, "tabCloseRequested").emit(index)
            event.accept()
            return
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        tab = self._tab(index)
        if tab is not None and tab.enabled and self._close_at(index, event.pos()):
            self._pressed_close = tab
        else:
            _signal(self, "tabBarClicked").emit(index)
            if tab is not None and tab.enabled and tab in self._tabs:
                self._pressed = tab
                self._press_pos = event.pos()
                self._select(tab)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        """Report a double click on the tab under the pointer."""
        if event.button() != Qt.LeftButton:
            return super().mouseDoubleClickEvent(event)
        _signal(self, "tabBarDoubleClicked").emit(type(self).tabAt(self, event.pos()))
        _virtual(self, "mousePressEvent")(event)

    def mouseMoveEvent(self, event):
        """Update hover affordances and reorder tabs past their midpoints."""
        pos = event.pos()
        index = type(self).tabAt(self, pos)
        self._update_pointer(pos)
        pressed = self._index(self._pressed)
        if self._movable and pressed >= 0 and index >= 0 and pressed != index:
            drag = pos.x() - self._press_pos.x()
            center = type(self).tabRect(self, index).center().x()
            forward = (index > pressed) ^ (type(self).layoutDirection(self) == Qt.RightToLeft)
            if abs(drag) >= self._kestrel_app.startDragDistance() and (pos.x() >= center if forward else pos.x() <= center):
                type(self).moveTab(self, pressed, index)
        event.accept()

    def mouseReleaseEvent(self, event):
        """Complete a close click or finish a drag."""
        if event.button() != Qt.LeftButton:
            return super().mouseReleaseEvent(event)
        index = self._index(self._pressed_close)
        self._pressed_close = self._pressed = None
        if index >= 0 and type(self).tabAt(self, event.pos()) == index and self._close_rect(index).contains(event.pos()):
            _signal(self, "tabCloseRequested").emit(index)
        event.accept()

    def _hover_amount(self, tab):
        if self._hover_animation.state() != self._hover_animation.Running:
            return float(tab is not None and tab is self._hovered)
        phase = self._hover_animation.currentValue()
        if tab is self._hovered:
            return self._hover_start + (1.0 - self._hover_start) * phase
        if tab is self._fading_tab:
            return self._fade_start * (1.0 - phase)
        return 0.0

    def _set_hovered(self, tab):
        if self._hovered is tab:
            return
        self._hover_start = self._hover_amount(tab) if tab is not None else 0.0
        self._fade_start = self._hover_amount(self._hovered) if self._hovered is not None else 0.0
        self._fading_tab, self._hovered = self._hovered, tab
        self._hover_animation.stop()
        if self._kestrel_app.isEffectEnabled(Qt.UI_General):
            self._hover_animation.start()
        type(self).setToolTip(self, tab.tooltip if tab is not None else "")
        self._layout_tab_buttons()
        self._request_update()

    def _update_pointer(self, pos):
        index = type(self).tabAt(self, pos) if pos is not None else -1
        tab = self._tab(index)
        close = self._close_rect(index) if self._closable else QRect()
        before = self._hover_pos is not None and close.contains(self._hover_pos)
        after = pos is not None and close.contains(pos)
        self._hover_pos = pos
        if tab is self._hovered and before != after:
            self._layout_tab_buttons()
            self._request_update()
        self._set_hovered(tab)

    def enterEvent(self, event):
        """Resolve the hovered tab when the pointer enters the strip."""
        self._update_pointer(event.localPos().toPoint())
        super().enterEvent(event)

    def leaveEvent(self, event):
        """Hide close affordances on tabs outside the pointer."""
        self._update_pointer(None)
        super().leaveEvent(event)

    def keyPressEvent(self, event):
        """Select another tab with the arrows along the strip."""
        first, last = (Qt.Key_Up, Qt.Key_Down) if self._vertical_strip() else (Qt.Key_Left, Qt.Key_Right)
        if event.key() in (first, last):
            forward = (event.key() == last) ^ (type(self).layoutDirection(self) == Qt.RightToLeft)
            self._cycle(1 if forward else -1, False)
            event.accept()
        else:
            super().keyPressEvent(event)

    def event(self, event):
        """Refresh strip geometry when font or direction changes."""
        kind = event.type()
        if kind in (QEvent.Hide, QEvent.UngrabMouse):
            self._pressed = self._pressed_close = None
        elif kind in (QEvent.FontChange, QEvent.LayoutDirectionChange, QEvent.StyleChange):
            self._changed()
        elif kind == QEvent.ToolTip and hasattr(event, "pos"):
            type(self).setToolTip(self, type(self).tabToolTip(self, type(self).tabAt(self, event.pos())))
        return super().event(event)

    def resizeEvent(self, event):
        """Reflow the tabs and retain the current tab in view."""
        self._layout_tabs()
        if self._current is not None:
            self._make_visible(self._current)
        super().resizeEvent(event)

    def initStyleOption(self, option, index):
        """Describe a tab's label, selection, and affordances to the style."""
        tab = self._tab(index)
        if tab is None:
            return
        self._tab_option(option, tab)
        option.rect = type(self).tabRect(self, index)
        option.tabIndex = index
        style = type(self).style(self)
        option.leftButtonRect = style.subElementRect(QStyle.SE_TabBarTabLeftButton, option, self)
        option.closeHovered = False
        option.rightButtonRect = style.subElementRect(QStyle.SE_TabBarTabRightButton, option, self)
        option.closeRect = option.rightButtonRect if option.hasCloseButton else QRect()
        option.closeHovered = (tab is self._hovered and self._hover_pos is not None
                               and option.closeRect.contains(self._hover_pos))
        if option.closeHovered:
            option.rightButtonRect = option.closeRect = style.subElementRect(QStyle.SE_TabBarTabRightButton, option, self)

    def _tab_option(self, option, tab, visible=None, position=None):
        option.initFrom(self)
        option.shape = self._shape
        option.text, option.icon, option.iconSize = tab.text, tab.icon, type(self).iconSize(self)
        option.documentMode = self._document
        option.leftButtonSize = self._button_size(tab, self.LeftSide)
        option.rightButtonSize = self._button_size(tab, self.RightSide)
        option.hasCloseButton = self._has_close_button(tab)
        option.elideMode = self._elide
        option.hoverAmount = self._hover_amount(tab)
        if self._qss_context is not None:
            if visible is None:
                visible = [entry for entry in self._tabs if entry.visible]
                position = visible.index(tab) if tab in visible else -1
            count = len(visible)
            option.position = option.TabPosition(3 if count == 1 else 0 if position == 0 else
                                                 2 if position == count - 1 else 1)
            if position > 0 and visible[position - 1] is self._current:
                option.selectedPosition = option.SelectedPosition.PreviousIsSelected
            elif 0 <= position < count - 1 and visible[position + 1] is self._current:
                option.selectedPosition = option.SelectedPosition.NextIsSelected
        if tab is self._pressed:
            option.state |= QStyle.State_Sunken
        option.state &= ~(QStyle.State_MouseOver | QStyle.State_HasFocus)
        if not tab.enabled:
            option.state &= ~QStyle.State_Enabled
            option.palette.setCurrentColorGroup(option.palette.Disabled)
        if tab is self._hovered:
            option.state |= QStyle.State_MouseOver
        if tab is self._current:
            option.state |= QStyle.State_Selected
            if type(self).hasFocus(self):
                option.state |= QStyle.State_HasFocus

    def paintEvent(self, event):
        """Draw the strip baseline and the visible tabs through the style."""
        with QStylePainter(self) as painter:
            vertical = self._vertical_strip()
            if vertical:
                painter.translate(type(self).width(self), 0)
                painter.rotate(90)
            if self._draw_base:
                base = QStyleOptionTabBarBase()
                base.initFrom(self)
                base.documentMode = self._document
                base.shape = self._shape
                if vertical:
                    base.rect = QRect(0, 0, type(self).height(self), type(self).width(self))
                painter.drawPrimitive(QStyle.PE_FrameTabBarBase, base)
            painter.setClipRect(self._clip, Qt.IntersectClip)
            clip = self._visual_tab_rect(self._clip)
            for index in self._paint_order():
                option = QStyleOptionTab()
                type(self).initStyleOption(self, option, index)
                if self._painted_tab_rect(option).intersects(clip) or option.closeRect.intersects(clip):
                    option.rect = self._logical_tab_rect(index)
                    option.closeRect = self._logical_button_rect(option.closeRect)
                    option.leftButtonRect = self._logical_button_rect(option.leftButtonRect)
                    option.rightButtonRect = self._logical_button_rect(option.rightButtonRect)
                    painter.drawControl(QStyle.CE_TabBarTab, option)
            if self._qss_context is not None and self._qss_rule("tear").values:
                option = QStyleOptionTabBarBase()
                option.initFrom(self)
                for element, primitive in ((QStyle.SE_TabBarTearIndicatorLeft, QStyle.PE_IndicatorTabTearLeft),
                                           (QStyle.SE_TabBarTearIndicatorRight, QStyle.PE_IndicatorTabTearRight)):
                    option.rect = type(self).style(self).subElementRect(element, option, self)
                    if not option.rect.isEmpty():
                        painter.drawPrimitive(primitive, option)


for _enum in (QTabBar.Shape, QTabBar.SelectionBehavior):
    for _name, _member in _enum.__members__.items():
        setattr(QTabBar, _name, _member)
