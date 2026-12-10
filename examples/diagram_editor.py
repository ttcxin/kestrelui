"""Move, select, edit, and export diagram elements from a graphics scene."""

from argparse import ArgumentParser
from math import floor, hypot
from pathlib import Path
from sys import argv

from kestrelui.QtCore import QPointF, QRectF, QTimer, Qt, delete
from kestrelui.QtGui import (
    QFont, QPageLayout, QPageSize, QPainter, QPainterPath, QPainterPathStroker, QPalette, QPdfWriter, QPen,
)
from kestrelui.QtWidgets import (
    QApplication, QFileDialog, QGraphicsPathItem, QGraphicsScene,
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
                for edge in tuple(item.edges):
                    edge.detach()
                self.scene().removeItem(item)
            event.accept()
        else:
            super().keyPressEvent(event)


class DiagramLabel(QGraphicsTextItem):
    """Edit a node label in place."""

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


class WorkflowScene(QGraphicsScene):
    """Draw a quiet canvas grid behind the diagram."""

    def __init__(self, palette, parent):
        super().__init__(0, 0, 1024, 576, parent)
        self.setBackgroundBrush(palette.brush(QPalette.Base))
        self._grid_ink = palette.color(QPalette.Mid)
        self._grid_ink.setAlphaF(.5)

    def drawBackground(self, painter, rect):
        """Paint the background and DPR-independent grid."""
        super().drawBackground(painter, rect)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, False)
        painter.setPen(QPen(self._grid_ink, 0))
        step = 24
        for x in range(floor(rect.left() / step) * step, int(rect.right()) + 1, step):
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
        for y in range(floor(rect.top() / step) * step, int(rect.bottom()) + 1, step):
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
        painter.restore()


class DiagramNode(QGraphicsPathItem):
    """A movable node with a centered label and a separate selection outline."""

    def __init__(self, path, text, palette):
        super().__init__(path)
        self.edges = []
        self.rect = path.boundingRect()
        self.setPen(QPen(palette.color(QPalette.Dark), 1))
        self.setBrush(palette.brush(QPalette.Window))
        self._accent = QPen(palette.color(QPalette.Highlight), 2)
        outline = QPainterPathStroker()
        outline.setWidth(9)
        outline.setJoinStyle(Qt.RoundJoin)
        self._selection_path = path.united(outline.createStroke(path))
        self.setFlags(self.ItemIsSelectable | self.ItemIsMovable | self.ItemSendsScenePositionChanges)

        self.label = DiagramLabel(text, self)
        self.label.setDefaultTextColor(palette.color(QPalette.Text))
        font = self.label.font()
        font.setPixelSize(17)
        font.setWeight(QFont.DemiBold)
        self.label.setFont(font)
        self.label.document().contentsChanged.connect(self._center_label)
        self._center_label()

    def _center_label(self):
        self.label.setPos(self.rect.center() - self.label.boundingRect().center())

    def boundingRect(self):
        """Include room for the outer selection stroke in scene damage."""
        return super().boundingRect().adjusted(-5, -5, 5, 5)

    def paint(self, painter, option, widget=None):
        """Draw the node and a single accent ring outside the shape."""
        painter.setPen(self.pen())
        painter.setBrush(self.brush())
        painter.drawPath(self.path())
        if self.isSelected():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(self._accent)
            painter.drawPath(self._selection_path)

    def itemChange(self, change, value):
        """Rebuild attached arrows after every scene-position change."""
        if change == self.ItemScenePositionHasChanged:
            for edge in self.edges:
                edge.update_path()
        return super().itemChange(change, value)


class DiagramEdge(QGraphicsPathItem):
    """An arrow linking two node ports."""

    def __init__(self, source, start, target, end, palette):
        super().__init__()
        self._source, self._target = source, target
        self._start, self._end = start, end
        self.setPen(QPen(palette.color(QPalette.PlaceholderText), 1.5))
        self.setBrush(palette.brush(QPalette.PlaceholderText))
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setZValue(-1)
        source.edges.append(self)
        target.edges.append(self)
        self.update_path()

    def update_path(self):
        """Keep the stem and arrowhead attached as either node moves."""
        start = self._source.mapToScene(self._start)
        tip = self._target.mapToScene(self._end)
        delta = tip - start
        length = hypot(delta.x(), delta.y())
        path = QPainterPath()
        if length > 10:
            direction = delta / length
            side = QPointF(-direction.y(), direction.x()) * 4
            base = tip - direction * 10
            path.moveTo(start)
            path.lineTo(base)
            path.moveTo(tip)
            path.lineTo(base + side)
            path.lineTo(base - side)
            path.closeSubpath()
        self.setPath(path)

    def detach(self):
        """Remove the arrow from the scene and both endpoint nodes."""
        self._source.edges.remove(self)
        self._target.edges.remove(self)
        self.scene().removeItem(self)


def _node_path(shape):
    rect = QRectF(-94, -48, 188, 96)
    path = QPainterPath()
    if shape == "rounded":
        path.addRoundedRect(rect, 18, 18)
    elif shape == "ellipse":
        path.addEllipse(rect)
    elif shape == "diamond":
        path.moveTo(0, rect.top())
        path.lineTo(rect.right(), 0)
        path.lineTo(0, rect.bottom())
        path.lineTo(rect.left(), 0)
        path.closeSubpath()
    else:
        path.addRect(rect)
    return path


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
    writer.setCreator("KestrelUI Diagram Editor")
    with QPainter(writer) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        scene.render(painter, QRectF(0, 0, writer.width(), writer.height()))


def _build_window(app):
    window = QWidget()
    window.setWindowTitle("Diagram Editor")
    window.resize(1100, 680)
    layout = QVBoxLayout(window)
    header = QHBoxLayout()
    header.addWidget(QLabel("Drag nodes to rearrange. Double-click a label to edit. Ctrl+wheel to zoom."))
    header.addStretch()
    button = QPushButton("Export PDF…")
    header.addWidget(button)
    layout.addLayout(header)

    palette = app.palette()
    scene = WorkflowScene(palette, window)
    view = DiagramView(scene)
    view.setRenderHint(QPainter.Antialiasing)
    view.setDragMode(view.RubberBandDrag)
    view.setTransformationAnchor(view.AnchorUnderMouse)
    layout.addWidget(view, 1)

    nodes = []
    for shape, name, x, y in (
        ("ellipse", "Intake", 168, 150),
        ("rect", "Draft", 512, 150),
        ("diamond", "Review", 856, 150),
        ("rounded", "Approve", 856, 426),
        ("rect", "Publish", 512, 426),
        ("ellipse", "Archive", 168, 426),
    ):
        node = DiagramNode(_node_path(shape), name, palette)
        node.setPos(x, y)
        scene.addItem(node)
        nodes.append(node)
    for source, target, start, end in (
        (0, 1, (94, 0), (-94, 0)),
        (1, 2, (94, 0), (-94, 0)),
        (2, 3, (0, 48), (0, -48)),
        (3, 4, (-94, 0), (94, 0)),
        (4, 5, (-94, 0), (94, 0)),
    ):
        scene.addItem(DiagramEdge(nodes[source], QPointF(*start), nodes[target], QPointF(*end), palette))
    button.clicked.connect(lambda: _export(window, scene))
    nodes[1].setSelected(True)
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
