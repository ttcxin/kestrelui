"""Docked panels with window titles and toggle actions."""

from enum import IntFlag

from kiteui.core import QRect, QSize, Qt, Signal
from kiteui.gui import QPainter

from ._app_chrome import ChromeButton
from ._app_support import view_action
from .style import QStyle, QStyleOption
from .style.kite._mainwindow import DOCK_TITLE
from .widget import QWidget


class QDockWidget(QWidget):
    """Host a side panel with a close button in a main window."""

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
        self._requested_visible = not self.isHidden()
        self._tab_selected = True
        self._close_button = ChromeButton("close", self, 24)
        self._close_button.setToolTip("Close")
        self._close_button.clicked.connect(self.close)
        self.setWindowTitle(title)
        self._toggle = view_action(self, title)
        self.windowTitleChanged.connect(self._title_changed)

    def _title_changed(self, title):
        self._toggle.setText(title)
        self._request_update()
        owner = self.parentWidget()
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
        self.updateGeometry()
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
            self.featuresChanged.emit(features)

    def allowedAreas(self):
        """Return the dock's allowed area flags."""
        return self._allowed

    def setAllowedAreas(self, areas):
        """Set the dock's allowed area flags."""
        areas = Qt.DockWidgetArea(areas)
        if areas != self._allowed:
            self._allowed = areas
            self.allowedAreasChanged.emit(areas)

    def isAreaAllowed(self, area):
        """Return whether the dock is allowed in the requested area."""
        return bool(self._allowed & area)

    def isFloating(self):
        """Return whether this dock floats separately."""
        return False

    def setFloating(self, floating):
        """Keep the dock attached to its main window."""

    def toggleViewAction(self):
        """Return the action controlling the dock panel's visibility."""
        return self._toggle

    def setVisible(self, visible):
        """Change whether the dock participates in its area's layout."""
        self._requested_visible = bool(visible)
        self._toggle.setChecked(self._requested_visible)
        owner = self.parentWidget()
        if hasattr(owner, "_dock_visibility_changed") and owner._dock_visibility_changed(self):
            return
        super().setVisible(visible)

    def _select_tab(self, active):
        self._tab_selected = active
        visible = active and self._requested_visible
        if self.isHidden() == visible:
            super().setVisible(visible)

    def _title_height(self):
        return 28 if self._title_bar is None else max(0, self._title_bar.sizeHint().height())

    def sizeHint(self):
        """Return the content's preferred size plus title space."""
        hint = self._content.sizeHint() if self._content is not None else QSize()
        return QSize(max(120, hint.width()), max(64, hint.height()) + self._title_height())

    def minimumSizeHint(self):
        """Return the minimum size of a usable dock panel."""
        return QSize(48, self._title_height() + 24)

    def _arrange(self):
        height = self._title_height()
        if self._content is not None:
            self._content.setGeometry(0, height, self.width(), max(0, self.height() - height))
        if self._title_bar is not None:
            self._title_bar.setGeometry(0, 0, self.width(), height)
        close = self._title_bar is None and bool(self._features & self.DockWidgetClosable)
        if self._close_button.isHidden() == close:
            self._close_button.setVisible(close)
        if close:
            rect = QRect(max(0, self.width() - 28), 2, 24, 24)
            self._close_button.setGeometry(QStyle.visualRect(self.layoutDirection(), self.rect(), rect))

    def resizeEvent(self, event):
        """Position the title, close control, and dock content."""
        self._arrange()

    def showEvent(self, event):
        """Notify about the effective dock visibility."""
        self.visibilityChanged.emit(True)

    def hideEvent(self, event):
        """Notify about the effective dock visibility."""
        self.visibilityChanged.emit(False)

    def paintEvent(self, event):
        """Draw the standard title through the style registry."""
        if self._title_bar is None:
            option = QStyleOption()
            option.initFrom(self)
            option.rect = QRect(0, 0, self.width(), 28)
            with QPainter(self) as painter:
                self.style().drawPrimitive(DOCK_TITLE, option, painter, self)
