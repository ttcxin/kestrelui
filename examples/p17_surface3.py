"""Edit a field note and display its record number."""

import argparse

from kestrelui.QtCore import Qt, QTimer
from kestrelui.QtWidgets import (
    QAction, QApplication, QComboBox, QGraphicsProxyWidget, QGraphicsScene,
    QGraphicsView, QGraphicsWidget, QLCDNumber, QLineEdit, QMainWindow, QPlainTextEdit,
)


def build_demo():
    """Build a scene with a framed graphics window and embedded controls."""
    window = QMainWindow()
    window.setWindowTitle("Field notebook")
    scene = QGraphicsScene(0, 0, 500, 340, window)
    view = QGraphicsView(scene)
    window.setCentralWidget(view)

    panel = QGraphicsWidget(None, Qt.Window)
    panel.setWindowTitle("Field note")
    panel.setWindowFrameMargins(3, 28, 3, 3)
    panel.setGeometry(66, 78, 368, 208)
    panel.setAutoFillBackground(True)
    scene.addItem(panel)

    title = QLineEdit("Marsh survey")
    title.setAccessibleName("Note title")
    title.setPlaceholderText("Note title")
    title.resize(330, 32)
    status = QComboBox()
    status.setAccessibleName("Note status")
    status.setPlaceholderText("Set status")
    status.addItems(["Draft", "Ready for review", "Published"])
    status.setCurrentIndex(0)
    status.resize(330, 32)
    body = QPlainTextEdit()
    body.setAccessibleName("Note body")
    body.setPlaceholderText("Field observations")
    body.appendHtml("<b>East bank</b><br>Water level fell overnight.")
    body.setDocumentTitle(title.text())
    body.resize(330, 84)

    proxies = []
    for widget, y in ((title, 16), (status, 56), (body, 106)):
        proxy = QGraphicsProxyWidget(panel)
        proxy.setWidget(widget)
        proxy.setPos(19, y)
        proxy.setFocusPolicy(Qt.StrongFocus)
        proxies.append(proxy)
    for a, b in zip(proxies, proxies[1:]):
        QGraphicsWidget.setTabOrder(a, b)
    panel.setFocusProxy(proxies[0])
    title.textChanged.connect(body.setDocumentTitle)
    rename = QAction("Edit note title", panel)
    rename.setShortcut("Ctrl+L")
    rename.triggered.connect(panel.setFocus)
    panel.addAction(rename)
    window.statusBar().showMessage("Ctrl+L  Edit note title")
    display = QLCDNumber(3)
    display.display("181")
    display.setAccessibleName("Record number")
    display.setFixedSize(display.sizeHint())
    window.statusBar().addPermanentWidget(display)
    window.resize(532, 390)
    return window, view, panel, title, status, body, display


def main():
    """Run the notebook, optionally stopping after a number of frames."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    window, view, panel, *_ = build_demo()
    window.show()
    view.setFocus()
    panel.setFocus()
    pending = args.frames
    if pending:
        timer = QTimer(window)

        def frame():
            nonlocal pending
            view.viewport().repaint()
            pending -= 1
            if not pending:
                app.quit()

        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
