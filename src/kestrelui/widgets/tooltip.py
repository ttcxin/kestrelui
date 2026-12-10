"""Transient tooltip windows and their hover and expiration timers."""

from dataclasses import replace
from math import ceil
from weakref import ref

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QObject, QPoint, QRect, QSize, QTimer, Qt
from kestrelui.gui import QFont, QPalette, QTextDocumentLite
from kestrelui.gui.text import LayoutOptions, TextLayout, TextSpan, WrapMode

from kestrelui.gui.windowevents import QHelpEvent

from .application import QApplication
from .style import QStyle, QStyleOption, QStylePainter
from .style.kestrel._tooltip import TOOLTIP_FONT_SIZE, TOOLTIP_PADDING_X, TOOLTIP_PADDING_Y, TOOLTIP_WIDTH
from .widget import QWidget


class QToolTip:
    """Control the application's single transient text bubble."""

    @staticmethod
    def showText(pos, text, w=None, rect=QRect(), msecShowTime=-1):
        """Show text near a global point, optionally limited to a widget area."""
        _controller().show(QPoint(pos), str(text), w, QRect(rect), int(msecShowTime))

    @staticmethod
    def hideText():
        """Hide the current tooltip and cancel any pending hover."""
        app = QApplication.instance()
        if app is not None and getattr(app, "_tooltip_controller", None) is not None:
            app._tooltip_controller.hide()

    @staticmethod
    def isVisible():
        """Return whether a tooltip window is currently visible."""
        app = QApplication.instance()
        manager = getattr(app, "_tooltip_controller", None)
        return manager is not None and manager.is_visible()

    @staticmethod
    def text():
        """Return the text of the visible tooltip."""
        return _controller().text if QToolTip.isVisible() else ""

    @staticmethod
    def palette():
        """Return the tooltip palette using its inactive color group."""
        return _controller().palette()

    @staticmethod
    def setPalette(palette):
        """Set the palette used to draw tooltip windows."""
        manager = _controller()
        manager.custom_palette = QPalette(palette)
        manager.refresh()

    @staticmethod
    def font():
        """Return the font used by the tooltip window."""
        return _controller().font()

    @staticmethod
    def setFont(font):
        """Customize the font attributes used with Kestrel's fixed tooltip size."""
        manager = _controller()
        manager.custom_font = QFont(font)
        manager.refresh()


def _controller():
    app = QApplication.instance()
    if app is None:
        raise RuntimeError("QToolTip requires a QApplication")
    manager = getattr(app, "_tooltip_controller", None)
    if manager is None:
        manager = app._tooltip_controller = _ToolTips(app)
    return manager


class _ToolTips(QObject):
    def __init__(self, app, width=TOOLTIP_WIDTH):
        super().__init__(app)
        self._width = width
        self.text = ""
        self.custom_font = self.custom_palette = None
        self._hovered = self._owner = None
        self._area = QRect()
        self._bubble = None
        self._pos = QPoint()
        self._hover = QTimer(self)
        type(self._hover).setSingleShot(self._hover, True)
        _signal(self._hover, "timeout").connect(self._show_hover)
        self._expiry = QTimer(self)
        type(self._expiry).setSingleShot(self._expiry, True)
        _signal(self._expiry, "timeout").connect(_class_method(self, "hide"))

    def palette(self):
        """Resolve tooltip colors from the override or the current theme."""
        palette = QPalette(self.custom_palette) if self.custom_palette is not None else type(self).parent(self).palette()
        palette.setCurrentColorGroup(QPalette.Inactive)
        return palette

    def font(self):
        """Resolve the tooltip font independently of its owner."""
        font = type(self).parent(self).font()
        if self.custom_font is not None:
            font = self.custom_font.resolve(font)
        font.setPixelSize(TOOLTIP_FONT_SIZE)
        return font

    def is_visible(self):
        """Check the transient window's effective visibility."""
        return self._bubble is not None and not self._bubble._deleted and self._bubble.isVisible()

    def hover_changed(self, widget):
        """Begin a new dwell when the pointer changes receiver."""
        previous = self._hovered() if self._hovered is not None else None
        if widget is previous:
            return
        type(self).hide(self)
        if widget is not None:
            self._hovered = ref(widget)
            type(self._hover).start(self._hover, 700)
        else:
            self._hovered = None

    def hover_moved(self, widget):
        """Restart a dwell when movement resumes after a dismissal."""
        if widget is not None and not type(self).is_visible(self) and not type(self._hover).isActive(self._hover):
            self._hovered = ref(widget)
            type(self._hover).start(self._hover, 700)

    def follow_pointer(self, pos):
        """Dismiss a rectangle-limited tooltip when the pointer exits."""
        if type(self).is_visible(self) and self._owner is not None and not self._area.isEmpty():
            owner = self._owner()
            if owner is None or owner._deleted or not self._area.contains(owner.mapFromGlobal(pos)):
                type(self).hide(self)

    def _show_hover(self):
        app = type(self).parent(self)
        widget = self._hovered() if self._hovered is not None else None
        if widget is None or widget._deleted or not widget.isVisible() or app.mouseButtons():
            return
        pos = app._cursor_pos
        if pos is None:
            return
        for target in widget._ancestors():
            if app._blocking_window(target.window()):
                return
            event = QHelpEvent(QEvent.ToolTip, target.mapFromGlobal(pos), pos)
            if app.sendEvent(target, event) and event.isAccepted():
                return
            if target.isWindow():
                break

    def show(self, pos, text, owner, area, duration):
        """Place the bubble and schedule its expiration."""
        if not text:
            type(self).hide(self)
            return
        if not area.isEmpty() and owner is None:
            raise ValueError("a tooltip rectangle requires a widget")
        self._hover.stop()
        if type(self).is_visible(self) and text == self.text:
            previous = self._owner() if self._owner is not None else None
            if previous is owner and area == self._area and (area.isEmpty() or area.contains(owner.mapFromGlobal(pos))):
                return
        self._owner = ref(owner) if owner is not None else None
        self._area, self._pos, self.text = area, pos, text
        if self._bubble is None or self._bubble._deleted:
            self._bubble = _ToolTipWindow(self._width)
        type(self).refresh(self)
        self._bubble.show()
        self._expiry.start(duration if duration >= 0 else max(10_000, 40 * len(text)))

    def refresh(self):
        """Apply appearance settings and constrain placement to the screen."""
        if not self.text or self._bubble is None or self._bubble._deleted:
            return
        bubble = self._bubble
        bubble.setFont(type(self).font(self))
        bubble.setPalette(type(self).palette(self))
        bubble.set_text(self.text)
        screen = next((screen for screen in type(self).parent(self).screens() if screen.geometry().contains(self._pos)),
                      type(self).parent(self).primaryScreen())
        x, y = self._pos.x(), self._pos.y() + 16
        if screen is not None:
            bounds = screen.availableGeometry()
            x = max(bounds.left(), min(x, bounds.right() - bubble.width() + 1))
            if y + bubble.height() > bounds.bottom() + 1:
                y = max(bounds.top(), self._pos.y() - bubble.height() - 16)
        bubble.move(x, y)
        bubble.update()

    def hide(self):
        """Cancel tooltip timers and hide the transient window."""
        type(self._hover).stop(self._hover)
        type(self._expiry).stop(self._expiry)
        self._owner = None
        self.text = ""
        if type(self).is_visible(self):
            self._bubble.hide()


class _ToolTipWindow(QWidget):
    _qss_class_name = "QToolTip"
    _qss_background_mode = "control"
    def __init__(self, width):
        self._max_width = width
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint)
        type(self).setAttribute(self, Qt.WA_ShowWithoutActivating)
        type(self).setAttribute(self, Qt.WA_TransparentForMouseEvents)
        type(self).setAttribute(self, Qt.WA_TranslucentBackground)
        self._text_layout = None
        self._qss_tip_text = ""

    def set_text(self, text):
        """Lay out the tooltip text within the maximum content width."""
        self._qss_tip_text = text
        font = type(self).font(self)
        document = QTextDocumentLite(text, font, linkColor=type(self).palette(self).color(QPalette.ToolTipText))
        rule = self._qss_rule() if self._qss_context is not None else None
        padding = rule.metrics(self).insets if rule is not None and rule.box else (
            TOOLTIP_PADDING_Y, TOOLTIP_PADDING_X, TOOLTIP_PADDING_Y, TOOLTIP_PADDING_X)
        width = max(1, self._max_width - padding[1] - padding[3])
        spans = tuple(TextSpan(run.start, run.end, run.font if rule is not None and rule.font
                               else replace(run.font, pixel_size=TOOLTIP_FONT_SIZE), run.color)
                      for run in document.runs())
        self._text_layout = TextLayout(document.toPlainText(), font._spec(),
                                       LayoutOptions(width, WrapMode.WrapAtWordBoundaryOrAnywhere),
                                       spans=spans)
        type(self).resize(self, _virtual(self, "sizeHint")())
        opacity = rule.get("opacity", 255) if rule is not None else 255
        type(self).setWindowOpacity(self, min(255, opacity) / 255)

    def sizeHint(self):
        """Return the padded size of the wrapped tooltip text."""
        if self._text_layout is None:
            return super().sizeHint()
        if self._qss_context is not None and (rule := self._qss_rule()).box:
            return rule.metrics(self).size(QSize(ceil(self._text_layout.width), ceil(self._text_layout.height)), add=True)
        width = self._max_width - TOOLTIP_PADDING_X * 2
        return self._qss_size(QSize(min(width, ceil(self._text_layout.width)) + TOOLTIP_PADDING_X * 2,
                                    ceil(self._text_layout.height) + TOOLTIP_PADDING_Y * 2))

    def changeEvent(self, event):
        """Update an open tooltip when its stylesheet changes."""
        if event.type() == QEvent.StyleChange and self._qss_tip_text:
            type(self).set_text(self, self._qss_tip_text)
        super().changeEvent(event)

    def paintEvent(self, event):
        """Draw the transient surface in its current palette."""
        option = QStyleOption()
        option.initFrom(self)
        option.palette.setCurrentColorGroup(QPalette.Inactive)
        with QStylePainter(self) as painter:
            painter.drawPrimitive(QStyle.PE_PanelTipLabel, option)
