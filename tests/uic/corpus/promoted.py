"""Application-specific widgets for the Designer corpus."""

from kestrelui import QtCore, QtWidgets


class StatusBadge(QtWidgets.QLabel):
    """A promoted label with an extra property."""

    def setSeverity(self, severity):
        self._severity = severity

    def severity(self):
        return self._severity


class PageHost(QtWidgets.QWidget):
    """A promoted container that registers its added pages."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pages = []
        self._page_layout = QtWidgets.QVBoxLayout(self)

    def appendPage(self, page):
        self.pages.append(page)
        self._page_layout.addWidget(page)


class OverloadedButton(QtWidgets.QPushButton):
    """A promoted button with two signal signatures."""

    selected = QtCore.pyqtSignal([int], [str])
