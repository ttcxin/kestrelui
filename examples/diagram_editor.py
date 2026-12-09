"""Move, select, edit, and export diagram elements from a graphics scene."""

from argparse import ArgumentParser
from pathlib import Path
from sys import argv

from kiteui.QtCore import QPointF, QRectF, QTimer, Qt, delete
from kiteui.QtGui import QBrush, QPageLayout, QPageSize, QPainter, QPalette, QPdfWriter, QPen
from kiteui.QtWidgets import (
    QApplication, QFileDialog, QGraphicsDropShadowEffect, QGraphicsItem, QGraphicsScene,
    QGraphicsTextItem, QGraphicsView, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)


class DiagramView(QGraphicsView):
    """Add Ctrl+wheel zoom and deletion to the standard graphics view."""

    def wheelEvent(self, event):
        """Keep normal scrolling and zoom only while Ctrl is held."""
        if event.modifiers() & Qt.ControlModifier:
            factor = 1.12 ** (event.angleDelta().y() / 120)
            if .25 <= self.transform().m11() * factor <= 5:
                self.scale(factor, factor)
            event.accept()
        else:
            super().wheelEvent(event)

    def keyPressEvent(self, event):
        """Delete selected items unless the focused item consumes the key."""
        item = self.scene().focusItem()
        editing = bool(item is not None and hasattr(item, "textInteractionFlags")
                       and item.textInteractionFlags() & Qt.TextEditable)
        if event.key() == Qt.Key_Delete and not editing:
            for item in self.scene().selectedItems():
                self.scene().removeItem(item)
            event.accept()
        else:
            super().keyPressEvent(event)


class DiagramLabel(QGraphicsTextItem):
    """Drag and select labels until double-click switches to text editing."""

    def mouseDoubleClickEvent(self, event):
        """Start editing the label and select the clicked word."""
        self.setTextInteractionFlags(Qt.TextEditorInteraction)
        self.setFocus(Qt.MouseFocusReason)
        super().mouseDoubleClickEvent(event)

    def focusOutEvent(self, event):
        """Restore ordinary item interaction when editing ends."""
        self.setTextInteractionFlags(Qt.NoTextInteraction)
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        """Use Escape to leave label editing."""
        if event.key() == Qt.Key_Escape:
            self.clearFocus()
            event.accept()
        else:
            super().keyPressEvent(event)


def _export(parent, scene):
    filename, _selected = QFileDialog.getSaveFileName(parent, "Export diagram", "diagram.pdf", "PDF (*.pdf)")
    if not filename:
        return
    path = Path(filename)
    if not path.suffix:
        path = path.with_suffix(".pdf")
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageOrientation(QPageLayout.Landscape)
    writer.setResolution(96)
    writer.setTitle("Diagram")
    writer.setCreator("KiteUI Diagram Editor")
    with QPainter(writer) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        scene.render(painter, QRectF(0, 0, writer.width(), writer.height()))


def _build_window(app):
    window = QWidget()
    window.setWindowTitle("Diagram Editor")
    window.resize(752, 452)
    layout = QVBoxLayout(window)
    header = QHBoxLayout()
    header.addWidget(QLabel("Drag items or select an area. Ctrl+wheel zooms."))
    header.addStretch()
    button = QPushButton("Export PDF…")
    header.addWidget(button)
    layout.addLayout(header)

    palette = app.palette()
    scene = QGraphicsScene(0, 0, 688, 340, window)
    scene.setBackgroundBrush(palette.brush(QPalette.Base))
    view = DiagramView(scene)
    view.setRenderHint(QPainter.Antialiasing)
    view.setDragMode(view.RubberBandDrag)
    view.setTransformationAnchor(view.AnchorUnderMouse)
    layout.addWidget(view, 1)

    border = QPen(palette.color(QPalette.Highlight), 1.5)
    brush = QBrush(palette.color(QPalette.AlternateBase))
    rect = scene.addRect(86, 102, 164, 100, border, brush)
    circle = scene.addEllipse(390, 96, 154, 112, border, brush)
    connector = scene.addLine(250, 152, 390, 152, QPen(palette.color(QPalette.Mid), 2))
    connector.setZValue(-1)
    for text, position in (
        ("Design", QPointF(133, 132)),
        ("Review", QPointF(439, 132)),
        ("Double-click to edit a label", QPointF(88, 244)),
    ):
        label = DiagramLabel(text)
        scene.addItem(label)
        label.setPos(position)
        label.setDefaultTextColor(palette.color(QPalette.Text))
        label.setFlag(QGraphicsItem.ItemIsMovable)
        label.setFlag(QGraphicsItem.ItemIsSelectable)
    for shape in (rect, circle):
        shape.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable)

    current = []

    def update_shadow():
        ordered = scene.selectedItems()
        item = ordered[0] if ordered else None
        previous = current.pop() if current else None
        if previous is not None:
            previous.setGraphicsEffect(None)
        if item is not None:
            shadow = QGraphicsDropShadowEffect()
            shadow.setBlurRadius(12)
            shadow.setOffset(0, 5)
            shadow.setColor(palette.color(QPalette.Dark))
            item.setGraphicsEffect(shadow)
            current.append(item)

    scene.selectionChanged.connect(update_shadow)
    button.clicked.connect(lambda: _export(window, scene))
    rect.setSelected(True)
    return window, view


def main():
    """Run the diagram editor or render a fixed number of smoke-test frames."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    app = QApplication(argv[:1])
    try:
        window, view = _build_window(app)
        if options.frames:
            timer = QTimer(window)
            frames = 0

            def update():
                nonlocal frames
                view.viewport().repaint()
                frames += 1
                if frames >= options.frames:
                    timer.stop()
                    window.close()

            timer.timeout.connect(update)
            timer.start(16)
        window.show()
        return app.exec()
    finally:
        delete(app)


if __name__ == "__main__":
    raise SystemExit(main())
