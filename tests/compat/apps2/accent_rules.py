"""Preview a proxy style that annotates tree branches and focus frames."""

from PyQt5.QtCore import QRect, Qt
from PyQt5.QtGui import QColor, QImage, QPainter
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QCommonStyle, QProxyStyle, QPushButton, QStyle, QStyleFactory,
    QStyleOptionFocusRect, QStylePainter, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)


class AccentStyle(QProxyStyle):
    """Supply larger icons and style-owned branch and button accents."""

    def __init__(self):
        super().__init__(QCommonStyle())
        self.calls = set()

    def pixelMetric(self, metric, option=None, widget=None):
        if metric == self.PM_SmallIconSize:
            return 23
        return super().pixelMetric(metric, option, widget)

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == self.SH_UnderlineShortcut:
            return 0
        return super().styleHint(hint, option, widget, returnData)

    def drawPrimitive(self, element, option, painter, widget=None):
        if element in (self.PE_IndicatorBranch, self.PE_FrameFocusRect):
            self.calls.add(element)
            painter.fillRect(option.rect.adjusted(2, 2, -2, -2), QColor("#087865"))
            return
        super().drawPrimitive(element, option, painter, widget)

    def drawControl(self, element, option, painter, widget=None):
        if element == self.CE_PushButton:
            self.calls.add(element)
        super().drawControl(element, option, painter, widget)


class FocusKey(QPushButton):
    """Paint a sample focus area, independent of the current focus owner."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QStylePainter(self)
        sample = QStyleOptionFocusRect()
        sample.initFrom(self)
        sample.rect = QRect(6, 6, 14, 14)
        painter.drawPrimitive(QStyle.PE_FrameFocusRect, sample)
        painter.end()


class Window(QWidget):
    """Show a tree together with a button that expands its branches."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Accent rules")
        self.proxy = AccentStyle()
        QApplication.setStyle(self.proxy)
        layout = QVBoxLayout(self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabel("Line check")
        self.route = QTreeWidgetItem(self.tree, ["Canal"])
        QTreeWidgetItem(self.route, ["Switch 6"])
        self.expand = FocusKey("&Expand routes")
        self.expand.clicked.connect(self.tree.expandAll)
        layout.addWidget(self.tree)
        layout.addWidget(self.expand)


def exercise(window):
    """Exercise overridden metrics, control drawing, and primitive drawing."""
    assert QStyleFactory.keys()
    assert QStyleFactory.create(QStyleFactory.keys()[0]) is not None
    assert window.expand.style().pixelMetric(QStyle.PM_SmallIconSize) == 23
    assert window.expand.style().styleHint(QStyle.SH_UnderlineShortcut) == 0
    QTest.mouseClick(window.expand, Qt.LeftButton)
    assert window.route.isExpanded()
    target = QImage(window.size(), QImage.Format_ARGB32)
    painter = QPainter(target)
    window.render(painter)
    painter.end()
    assert QStyle.PE_IndicatorBranch in window.proxy.calls
    assert QStyle.PE_FrameFocusRect in window.proxy.calls
    assert QStyle.CE_PushButton in window.proxy.calls


def main():
    """Launch the tool and optionally run its headless interaction script."""
    import argparse
    import sys

    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options, qt_options = parser.parse_known_args()
    app = QApplication([sys.argv[0], *qt_options])
    window = Window()
    window.resize(520, 360)
    window.show()
    if options.frames:
        QTest.qWait(10)
        exercise(window)
        remaining = options.frames
        clock = QTimer(window)

        def finish_frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                clock.stop()
                window.close()
                app.quit()

        clock.timeout.connect(finish_frame)
        clock.start(1)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
