"""Startup splash with a status-message overlay."""

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QSize, Qt, Signal
from kestrelui.gui import QColor, QPainter, QPixmap

from .widget import QWidget


class QSplashScreen(QWidget):
    """Present a startup pixmap in a frameless window."""

    messageChanged = Signal(str)

    def __init__(self, *args, pixmap=None, flags=Qt.WindowType(0), parent=None, screen=None):
        if args and (args[0] is None or isinstance(args[0], QWidget)):
            parent, *args = args
        elif args and hasattr(args[0], "availableGeometry"):
            screen, *args = args
        if args:
            pixmap, *args = args
        if args:
            flags, *args = args
        if args:
            raise TypeError("expected optional screen or parent, pixmap and flags")
        super().__init__(parent, Qt.SplashScreen | Qt.FramelessWindowHint | flags)
        type(self).setAttribute(self, Qt.WA_ShowWithoutActivating)
        type(self).setAttribute(self, Qt.WA_QuitOnClose, False)
        self._message = ""
        self._alignment = Qt.AlignLeft
        self._color = QColor(Qt.black)
        self._finish_widget = None
        self._splash_screen = screen
        type(self).setPixmap(self, pixmap if pixmap is not None else QPixmap())

    def pixmap(self):
        """Return the splash image."""
        return QPixmap(self._pixmap)

    def setPixmap(self, pixmap):
        """Set the splash image and size the window to its logical dimensions."""
        self._pixmap = QPixmap(pixmap)
        type(self).setFixedSize(self, _virtual(self, "sizeHint")())
        if self._splash_screen is not None:
            rect = self._splash_screen.availableGeometry()
            type(self).move(self, rect.center() - type(self).rect(self).center())
        self._request_update()

    def sizeHint(self):
        """Return the image's size in logical pixels."""
        dpr = type(self._pixmap).devicePixelRatio(self._pixmap)
        return QSize(round(type(self._pixmap).width(self._pixmap) / dpr), round(type(self._pixmap).height(self._pixmap) / dpr))

    def message(self):
        """Return the current status message."""
        return self._message

    def showMessage(self, message, alignment=Qt.AlignLeft, color=Qt.black):
        """Draw a status message over the image."""
        self._message = str(message)
        self._alignment = alignment
        self._color = QColor(color)
        _signal(self, "messageChanged").emit(self._message)
        type(self).repaint(self)

    def clearMessage(self):
        """Remove the status text from the splash."""
        type(self).showMessage(self, "")

    def finish(self, widget):
        """Hide when the application's main widget is shown."""
        if self._finish_widget is not None and not self._finish_widget._deleted:
            self._finish_widget.removeEventFilter(self)
        self._finish_widget = None
        if widget is None or widget.isVisible():
            type(self).close(self)
        else:
            self._finish_widget = widget
            widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        """Observe the pending main widget's first show."""
        if watched is self._finish_widget and event.type() == QEvent.Show:
            type(self).finish(self, None)
        return False

    def mousePressEvent(self, event):
        """Dismiss the splash when clicked."""
        type(self).hide(self)
        event.accept()

    def drawContents(self, painter):
        """Draw the message with its requested alignment and color."""
        painter.setPen(self._color)
        painter.drawText(type(self).rect(self).adjusted(8, 8, -8, -8), int(self._alignment), self._message)

    def paintEvent(self, event):
        """Draw the pixmap and then the status overlay."""
        with QPainter(self) as painter:
            painter.drawPixmap(0, 0, self._pixmap)
            if self._message:
                type(self).drawContents(self, painter)
