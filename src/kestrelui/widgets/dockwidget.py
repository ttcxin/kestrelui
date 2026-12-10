"""Docked panels with window titles and toggle actions."""

from enum import IntFlag

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QRect, QSize, Qt, Signal
from kestrelui.gui import QPainter

from ._app_chrome import ChromeButton
from ._app_support import view_action
from .style import QStyle, QStyleOption
from .style.kestrel._mainwindow import DOCK_TITLE
from .widget import QWidget


class QDockWidget(QWidget):
    """Host a side panel with a close button in a main window."""

    _qss_background_mode = "auto"

    class DockWidgetFeature(IntFlag):
        """Dock interaction preferences."""
        NoDockWidgetFeatures = 0
        DockWidgetClosable = 1
        DockWidgetMovable = 2
        DockWidgetFloatable = 4
        DockWidgetVerticalTitleBar = 8
        AllDockWidgetFeatures = 7

    DockWidgetFeatures = DockWidgetFeature
    (NoDockWidgetFeatures, DockWidgetClosable, DockWidgetMovable, DockWidgetFloatable,
     DockWidgetVerticalTitleBar) = map(DockWidgetFeature, (0, 1, 2, 4, 8))
    AllDockWidgetFeatures = DockWidgetFeature.AllDockWidgetFeatures
    allowedAreasChanged = Signal(Qt.DockWidgetArea)
    featuresChanged = Signal(DockWidgetFeature)
    dockLocationChanged = Signal(Qt.DockWidgetArea)
    topLevelChanged = Signal(bool)
    visibilityChanged = Signal(bool)

    def __init__(self, title="", parent=None, flags=Qt.Widget):
        if isinstance(title, QWidget) or title is None:
            title, parent = "", title
        super().__init__(parent, flags)
        self._content = None
        self._title_bar = None
        self._features = self.AllDockWidgetFeatures
        self._allowed = Qt.AllDockWidgetAreas
        self._requested_visible = not type(self).isHidden(self)
        self._tab_selected = True
        self._floating_area = Qt.NoDockWidgetArea
        self._close_button = ChromeButton("close", self, 24)
        self._close_button._dock_qss_part = "close-button"
        type(self._close_button).setToolTip(self._close_button, "Close")
        _signal(self._close_button, "clicked").connect(_class_method(self, "close"))
        self._float_button = None
        type(self).setWindowTitle(self, title)
        self._toggle = view_action(self, title)
        _signal(self, "windowTitleChanged").connect(self._title_changed)

    def _title_changed(self, title):
        self._toggle.setText(title)
        self._request_update()
        owner = type(self).parentWidget(self)
        if hasattr(owner, "_dock_title_changed"):
            owner._dock_title_changed(self)

    def widget(self):
        """Return the panel's content widget."""
        return self._content

    def setWidget(self, widget):
        """Install a content widget beneath the dock title."""
        self._set_part("_content", widget)

    def titleBarWidget(self):
        """Return the custom title widget, if installed."""
        return self._title_bar

    def setTitleBarWidget(self, widget):
        """Install a custom title widget or restore the standard title."""
        self._set_part("_title_bar", widget)

    def _set_part(self, attribute, widget):
        old = getattr(self, attribute)
        if old is widget:
            return
        if old is not None:
            old.hide()
        setattr(self, attribute, widget)
        if widget is not None:
            widget.setParent(self)
            type(widget).show(widget)
        self._arrange()
        type(self).updateGeometry(self)
        self._request_update()

    def features(self):
        """Return the dock's feature flags."""
        return self._features

    def setFeatures(self, features):
        """Set the dock feature flags."""
        features = self.DockWidgetFeature(features)
        if features != self._features:
            self._features = features
            self._arrange()
            self._request_update()
            _signal(self, "featuresChanged").emit(features)

    def allowedAreas(self):
        """Return the dock's allowed area flags."""
        return self._allowed

    def setAllowedAreas(self, areas):
        """Set the dock's allowed area flags."""
        areas = Qt.DockWidgetArea(areas)
        if areas != self._allowed:
            self._allowed = areas
            _signal(self, "allowedAreasChanged").emit(areas)

    def isAreaAllowed(self, area):
        """Return whether the dock is allowed in the requested area."""
        return bool(self._allowed & area)

    def isFloating(self):
        """Return whether this dock floats separately."""
        return self._floating_area != Qt.NoDockWidgetArea

    def setFloating(self, floating):
        """Detach a dock as an owned tool window or return it to its edge."""
        floating = bool(floating)
        if floating == type(self).isFloating(self):
            return
        owner = type(self).parentWidget(self)
        if owner is None or not hasattr(owner, "dockWidgetArea"):
            return
        if floating:
            area = owner.dockWidgetArea(self)
            if area == Qt.NoDockWidgetArea or not self._features & self.DockWidgetFloatable:
                return
            position = type(self).mapToGlobal(self, type(self).rect(self).topLeft())
            size = type(self).size(self)
            shown = self._requested_visible
            owner.removeDockWidget(self)
            self._floating_area = area
            self._tab_selected = True
            type(self).setWindowFlags(self, Qt.Tool)
            type(self).setGeometry(self, QRect(position, size))
            _virtual(self, "setVisible")(shown)
            _signal(self, "topLevelChanged").emit(True)
        else:
            owner.addDockWidget(self._floating_area, self)

    def toggleViewAction(self):
        """Return the action controlling the dock panel's visibility."""
        return self._toggle

    def setVisible(self, visible):
        """Change whether the dock participates in its area's layout."""
        self._requested_visible = bool(visible)
        type(self._toggle).setChecked(self._toggle, self._requested_visible)
        owner = type(self).parentWidget(self)
        if hasattr(owner, "_dock_visibility_changed") and owner._dock_visibility_changed(self):
            return
        super().setVisible(visible)

    def _select_tab(self, active):
        self._tab_selected = active
        visible = active and self._requested_visible
        if type(self).isHidden(self) == visible:
            super().setVisible(visible)

    def _title_height(self):
        if self._title_bar is not None:
            return max(0, self._title_bar.sizeHint().height())
        if self._qss_context is not None:
            from .style.kestrel._qss_parts import dimensions

            return dimensions(self, self._qss_rule("title"), QSize(type(self).width(self), 28)).height()
        return 28

    def sizeHint(self):
        """Return the content's preferred size plus title space."""
        hint = self._content.sizeHint() if self._content is not None else QSize()
        return QSize(max(120, hint.width()), max(64, hint.height()) + self._title_height())

    def minimumSizeHint(self):
        """Return the minimum size of a usable dock panel."""
        minimum = self._content.minimumSizeHint().expandedTo(self._content.minimumSize()) if self._content else QSize()
        return QSize(max(48, minimum.width()), self._title_height() + max(24, minimum.height()))

    def _arrange(self):
        frame = type(self).contentsRect(self)
        height = min(frame.height(), self._title_height())
        if self._content is not None:
            self._content.setGeometry(frame.adjusted(0, height, 0, 0))
        if self._title_bar is not None:
            self._title_bar.setGeometry(frame.x(), frame.y(), frame.width(), height)
        close = self._title_bar is None and bool(self._features & self.DockWidgetClosable)
        if self._qss_context is not None:
            from .style.kestrel._qss_chrome import dock_buttons

            for element, rect in dock_buttons(self._title_option(), self):
                if element == QStyle.SE_DockWidgetCloseButton:
                    close = not rect.isEmpty()
                    if not rect.isEmpty():
                        type(self._close_button).setFixedSize(self._close_button, rect.size())
                        type(self._close_button).setGeometry(self._close_button, rect)
                elif not rect.isEmpty() or self._float_button is not None:
                    if self._float_button is None:
                        self._float_button = ChromeButton("more", self, 24)
                        self._float_button._dock_qss_part = "float-button"
                        self._float_button.setToolTip("Float")
                        self._float_button.clicked.connect(lambda: type(self).setFloating(self, not type(self).isFloating(self)))
                    if not rect.isEmpty():
                        self._float_button.setFixedSize(rect.size())
                        self._float_button.setGeometry(rect)
                    self._float_button.setVisible(not rect.isEmpty())
        else:
            if self._float_button is not None:
                self._float_button.hide()
            if close:
                rect = QRect(max(0, type(self).width(self) - 28), 2, 24, 24)
                type(self._close_button).setFixedSize(self._close_button, 24, 24)
                type(self._close_button).setGeometry(self._close_button, QStyle.visualRect(type(self).layoutDirection(self), type(self).rect(self), rect))
        if type(self._close_button).isHidden(self._close_button) == close:
            self._close_button.setVisible(close)

    def _title_option(self):
        option = QStyleOption()
        option.initFrom(self)
        area = type(self).contentsRect(self)
        option.rect = QRect(area.x(), area.y(), area.width(), min(area.height(), self._title_height()))
        return option

    def changeEvent(self, event):
        """Recompute title geometry when stylesheet settings change."""
        if event.type() in (QEvent.StyleChange, QEvent.LayoutDirectionChange) and hasattr(self, "_close_button"):
            self._arrange()
        super().changeEvent(event)

    def resizeEvent(self, event):
        """Position the title, close control, and dock content."""
        self._arrange()

    def showEvent(self, event):
        """Notify about the effective dock visibility."""
        _signal(self, "visibilityChanged").emit(True)

    def hideEvent(self, event):
        """Notify about the effective dock visibility."""
        _signal(self, "visibilityChanged").emit(False)

    def paintEvent(self, event):
        """Draw the standard title through the style registry."""
        if self._title_bar is None:
            option = self._title_option()
            with QPainter(self) as painter:
                _virtual(type(self).style(self), "drawPrimitive")(DOCK_TITLE, option, painter, self)
