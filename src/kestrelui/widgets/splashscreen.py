"""Startup splash with a status-message overlay."""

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
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_QuitOnClose, False)
        self._message = ""
        self._alignment = Qt.AlignLeft
        self._color = QColor(Qt.black)
        self._finish_widget = None
        self._splash_screen = screen
        self.setPixmap(pixmap if pixmap is not None else QPixmap())

    def pixmap(self):
        """Return the splash image."""
        return QPixmap(self._pixmap)

    def setPixmap(self, pixmap):
        """Set the splash image and size the window to its logical dimensions."""
        self._pixmap = QPixmap(pixmap)
        self.setFixedSize(self.sizeHint())
        if self._splash_screen is not None:
            rect = self._splash_screen.availableGeometry()
            self.move(rect.center() - self.rect().center())
        self._request_update()

    def sizeHint(self):
        """Return the image's size in logical pixels."""
        dpr = self._pixmap.devicePixelRatio()
        return QSize(round(self._pixmap.width() / dpr), round(self._pixmap.height() / dpr))

    def message(self):
        """Return the current status message."""
        return self._message

    def showMessage(self, message, alignment=Qt.AlignLeft, color=Qt.black):
        """Draw a status message over the image."""
        self._message = str(message)
        self._alignment = alignment
        self._color = QColor(color)
        self.messageChanged.emit(self._message)
        self.repaint()

    def clearMessage(self):
        """Remove the status text from the splash."""
        self.showMessage("")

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
            self.finish(None)
        return False

    def mousePressEvent(self, event):
        """Dismiss the splash when clicked."""
        self.hide()
        event.accept()

    def drawContents(self, painter):
        """Draw the message with its requested alignment and color."""
        painter.setPen(self._color)
        painter.drawText(self.rect().adjusted(8, 8, -8, -8), int(self._alignment), self._message)

    def paintEvent(self, event):
        """Draw the pixmap and then the status overlay."""
        with QPainter(self) as painter:
            painter.drawPixmap(0, 0, self._pixmap)
            if self._message:
                self.drawContents(painter)
