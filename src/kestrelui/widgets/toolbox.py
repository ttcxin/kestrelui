"""Accordion-style page container."""

from dataclasses import dataclass
import os

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QEasingCurve, QSize, Qt, Signal, QVariantAnimation
from kestrelui.gui import QIcon

from ._buttons_properties import _ButtonProperties as _WidgetProperties
from .frame import QFrame
from .layout import QHBoxLayout, QVBoxLayout
from .pushbutton import QPushButton
from .style import QStyle, QStyleOptionToolBox, QStylePainter
from .style.kestrel._widgets_a import TOOLBOX_ICON_GAP, TOOLBOX_INSET
from .widget import QWidget


class _Header(QPushButton):
    def __init__(self, parent, icon, text):
        super().__init__(icon, text, parent)
        type(self).setFlat(self, True)
        type(self).setFixedHeight(self, 40)
        self.angle = 0.0
        self.divided = False
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(120)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self._rotate)

    def _rotate(self, value):
        self.angle = value
        self._request_update()

    def set_open(self, opened):
        target = 90.0 if opened else 0.0
        self.motion.stop()
        if self.angle == target:
            return
        if type(self).isVisible(self) and self._kestrel_app.isEffectEnabled(Qt.UI_General) and not os.getenv("KESTRELUI_NO_ANIMATIONS"):
            self.motion.setStartValue(self.angle)
            self.motion.setEndValue(target)
            self.motion.start()
        else:
            self._rotate(target)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if not event.isAutoRepeat():
                type(self).click(self)
            event.accept()
        else:
            super().keyPressEvent(event)

    def _tab_rule(self):
        parent = type(self).parentWidget(self)
        pages = parent._pages
        return parent._qss_rule("tab", {"selected": parent._current_page is not None and
                                        self is parent._current_page.header,
                                        "first": bool(pages) and self is pages[0].header,
                                        "last": bool(pages) and self is pages[-1].header,
                                        "only-one": len(pages) == 1, "hover": type(self).underMouse(self),
                                        "pressed": type(self).isDown(self), "disabled": not type(self).isEnabled(self),
                                        "enabled": type(self).isEnabled(self)})

    def changeEvent(self, event):
        """Apply a styled tab height to the accordion header."""
        if event.type() == QEvent.StyleChange and hasattr(self, "motion"):
            from .style.kestrel._qss_parts import dimensions

            part = self._tab_rule() if self._qss_context is not None else None
            height = dimensions(self, part, QSize(0, 40)).height() if part is not None and part.get("height") is not None else 40
            type(self).setFixedHeight(self, height)
        super().changeEvent(event)

    def sizeHint(self):
        size = super().sizeHint()
        return QSize(size.width() + 20, type(self).minimumHeight(self))

    def minimumSizeHint(self):
        return QSize(64, type(self).minimumHeight(self))

    def paintEvent(self, event):
        from .style import QStyleOptionButton

        button = QStyleOptionButton()
        type(self).initStyleOption(self, button)
        option = QStyleOptionToolBox(button)
        box = type(self).parentWidget(self)
        index = next(i for i, page in enumerate(box._pages) if page.header is self)
        current = box.currentIndex()
        if box.count() == 1:
            option.position = option.OnlyOneTab
        elif index == box.count() - 1:
            option.position = option.End
        elif index:
            option.position = option.Middle
        if index == current:
            option.state |= QStyle.State_Selected
        elif index + 1 == current:
            option.selectedPosition = option.NextIsSelected
        elif index - 1 == current:
            option.selectedPosition = option.PreviousIsSelected
        with QStylePainter(self) as painter:
            painter.drawControl(QStyle.CE_ToolBoxTab, option)


@dataclass
class _Page:
    widget: QWidget
    header: _Header
    row: QHBoxLayout

    def align_content(self, direction):
        leading = TOOLBOX_INSET
        if not self.header.icon().isNull():
            leading += self.header.iconSize().width() + TOOLBOX_ICON_GAP
        left, right = ((0, leading) if direction == Qt.RightToLeft else (leading, 0))
        self.row.setContentsMargins(left, 0, right, 0)


class QToolBox(_WidgetProperties, QFrame):
    """Arrange labeled page headers vertically and show one page at a time."""

    _property_readers = {"currentIndex": None, "count": None}

    currentChanged = Signal(int)

    def __init__(self, parent=None, flags=Qt.WindowType(0)):
        super().__init__(parent, flags)
        self._pages = []
        self._current_page = None
        self._column = QVBoxLayout(self)
        type(self._column).setContentsMargins(self._column, 0, 0, 0, 0)
        type(self._column).setSpacing(self._column, 0)

    def addItem(self, widget, *args):
        """Append a page with text or with an icon and text."""
        return type(self).insertItem(self, -1, widget, *args)

    def insertItem(self, index, widget, *args):
        """Insert a page and return its final index."""
        if len(args) == 1:
            icon, label = QIcon(), args[0]
        elif len(args) == 2:
            icon, label = args
        else:
            raise TypeError("expected label or icon and label")
        existing = type(self).indexOf(self, widget)
        if existing != -1:
            return existing
        if not 0 <= index < type(self).count(self):
            index = type(self).count(self)
        header = _Header(self, icon, label)
        header.divided = index > 0
        if index == 0 and self._pages:
            previous = self._pages[0].header
            previous.divided = True
            previous.update()
        row = QHBoxLayout()
        page = _Page(widget, header, row)
        page.align_content(type(self).layoutDirection(self))
        self._pages.insert(index, page)
        widget.hide()
        self._column.insertWidget(2 * index, header)
        self._column.insertLayout(2 * index + 1, row, 1)
        row.addWidget(widget)
        header.clicked.connect(lambda: type(self).setCurrentWidget(self, widget))
        widget.destroyed.connect(self._page_destroyed)
        for first, second in zip(self._pages, self._pages[1:]):
            type(self).setTabOrder(first.header, second.header)
        if self._current_page is None:
            type(self).setCurrentIndex(self, index)
        type(self).itemInserted(self, index)
        return index

    def _page_destroyed(self, widget):
        index = type(self).indexOf(self, widget)
        if not self._destroying and not self._deleted and index >= 0:
            self._remove(index, destroying=True)

    def removeItem(self, index):
        """Remove the page from the container and hide it."""
        if self._page(index) is not None:
            self._remove(index)

    def _remove(self, index, destroying=False):
        page = self._pages.pop(index)
        if not destroying:
            page.widget.destroyed.disconnect(self._page_destroyed)
            page.widget.hide()
        page.row.removeWidget(page.widget)
        self._column.removeItem(page.row)
        page.row.deleteLater()
        self._column.removeWidget(page.header)
        page.header.hide()
        page.header.deleteLater()
        if index == 0 and self._pages:
            first = self._pages[0].header
            first.divided = False
            first.update()
        if self._current_page is page:
            self._current_page = None
            if self._pages:
                type(self).setCurrentIndex(self, min(index, type(self).count(self) - 1))
            else:
                _signal(self, "currentChanged").emit(-1)
        type(self).itemRemoved(self, index)

    def itemInserted(self, index):
        """Run subclass logic after inserting a page."""

    def itemRemoved(self, index):
        """Run subclass logic after removing a page."""

    def _page(self, index):
        return self._pages[index] if 0 <= index < type(self).count(self) else None

    def count(self):
        """Return the number of pages."""
        return len(self._pages)

    def widget(self, index):
        """Return the page at index, or None."""
        page = self._page(index)
        return page.widget if page else None

    def indexOf(self, widget):
        """Return the index of widget, or -1."""
        return next((i for i, page in enumerate(self._pages) if page.widget is widget), -1)

    def currentWidget(self):
        """Return the open page."""
        return self._current_page.widget if self._current_page else None

    def currentIndex(self):
        """Return the index of the open page, or -1."""
        return type(self).indexOf(self, type(self).currentWidget(self))

    def setCurrentWidget(self, widget):
        """Open an existing page."""
        type(self).setCurrentIndex(self, type(self).indexOf(self, widget))

    def setCurrentIndex(self, index):
        """Open the page at index and close the previous page."""
        page = self._page(index)
        old = self._current_page
        if page is None or page is old:
            return
        self._current_page = page
        if old:
            old.header.set_open(False)
            old.widget.hide()
        page.header.set_open(True)
        type(page.widget).show(page.widget)
        _signal(self, "currentChanged").emit(index)

    def isItemEnabled(self, index):
        """Return whether the page header is enabled."""
        page = self._page(index)
        return page is not None and page.header.isEnabledTo(self)

    def setItemEnabled(self, index, enabled):
        """Enable or disable user activation of a page header."""
        page = self._page(index)
        if page is None:
            return
        page.header.setEnabled(enabled)
        if not enabled and page is self._current_page:
            for i in (*range(index + 1, type(self).count(self)), *range(index - 1, -1, -1)):
                if type(self).isItemEnabled(self, i):
                    type(self).setCurrentIndex(self, i)
                    break

    def itemText(self, index):
        """Return the page label."""
        page = self._page(index)
        return page.header.text() if page else ""

    def setItemText(self, index, text):
        """Change the page label."""
        page = self._page(index)
        if page:
            page.header.setText(text)

    def itemIcon(self, index):
        """Return the icon beside the page label."""
        page = self._page(index)
        return page.header.icon() if page else QIcon()

    def setItemIcon(self, index, icon):
        """Change the icon beside the page label."""
        page = self._page(index)
        if page:
            page.header.setIcon(icon)
            page.align_content(type(self).layoutDirection(self))

    def changeEvent(self, event):
        """Realign page insets when the reading direction changes."""
        if event.type() == QEvent.LayoutDirectionChange:
            for page in self._pages:
                page.align_content(type(self).layoutDirection(self))
        super().changeEvent(event)

    def itemToolTip(self, index):
        """Return the page header's tooltip."""
        page = self._page(index)
        return page.header.toolTip() if page else ""

    def setItemToolTip(self, index, text):
        """Set the page header's tooltip."""
        page = self._page(index)
        if page:
            page.header.setToolTip(text)
