"""Shared workloads, imported only after the child has selected its binding."""

from functools import partial
from threading import Event

from PyQt5.QtCore import (
    QAbstractListModel, QAbstractTableModel, QItemSelectionModel, QObject,
    QRect, QThread, Qt, pyqtSignal, pyqtSlot,
)
from PyQt5.QtGui import QColor, QImage, QPainter, QStandardItem, QStandardItemModel
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QCheckBox, QFormLayout, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel,
    QLineEdit, QListView, QPlainTextEdit, QPushButton, QTableView, QTextEdit,
    QTreeView, QVBoxLayout, QWidget,
)


def _show(app, widget, size=(720, 480)):
    widget.resize(*size)
    widget.show()
    app.processEvents()


def _check(condition, message):
    if not condition:
        raise RuntimeError(message)


def create_widgets(app):
    """Create 1,000 owned controls with no layout or painting."""
    root = QWidget()
    types = (QLabel, QPushButton, QCheckBox, QLineEdit)

    def operate():
        for i in range(1000):
            types[i % len(types)](f"Control {i}", root)

    return operate, lambda: _check(len(root.children()) == 1000, "widget count differs")


def item_view(app, table):
    """Attach a virtual model, scroll 50 pages and select the final row."""
    class ListModel(QAbstractListModel):
        def rowCount(self, parent=None):
            return 0 if parent is not None and parent.isValid() else 100_000

        def data(self, index, role=Qt.DisplayRole):
            if role == Qt.DisplayRole:
                return f"Item {index.row()}:{index.column()}"
            return None

    class TableModel(QAbstractTableModel):
        rowCount = ListModel.rowCount
        data = ListModel.data

        def columnCount(self, parent=None):
            return 0 if parent is not None and parent.isValid() else 6

    view = QTableView() if table else QListView()
    model = (TableModel if table else ListModel)(view)
    _show(app, view)

    def operate():
        view.setModel(model)
        app.processEvents()
        bar = view.verticalScrollBar()
        limit = bar.maximum()
        for step in range(1, 51):
            bar.setValue(limit * step // 50)
            app.processEvents()
        index = model.index(99_999, 0)
        view.selectionModel().setCurrentIndex(index, QItemSelectionModel.ClearAndSelect)
        app.processEvents()

    def verify():
        selection = view.selectionModel()
        _check(selection.currentIndex().row() == 99_999 and selection.hasSelection(),
               "final row was not selected")

    return operate, verify


def tree(app):
    """Expand all nodes in a prepared 10,000-node tree."""
    view = QTreeView()
    model = QStandardItemModel(view)
    parents = []
    for i in range(200):
        parent = QStandardItem(f"Group {i}")
        for j in range(49):
            parent.appendRow(QStandardItem(f"Child {j}"))
        model.appendRow(parent)
        parents.append(parent)
    view.setModel(model)
    _show(app, view)

    def operate():
        view.expandAll()
        app.processEvents()

    return operate, lambda: _check(all(view.isExpanded(p.index()) for p in parents),
                                   "tree did not expand all parents")


def _scroll(app, widget, steps):
    bar = widget.verticalScrollBar()
    limit = bar.maximum()
    for step in range(1, steps + 1):
        bar.setValue(limit * step // steps)
        app.processEvents()
    return limit


def plain_text(app):
    """Load 100,000 lines, scroll 20 positions and type 200 characters."""
    edit = QPlainTextEdit()
    edit.setLineWrapMode(QPlainTextEdit.NoWrap)
    _show(app, edit)
    edit.setFocus()
    text = "\n".join(f"{row:06d} The quick brown fox" for row in range(100_000))
    typed = "abcde" * 40
    scroll_range = 0

    def operate():
        nonlocal scroll_range
        edit.setPlainText(text)
        app.processEvents()
        scroll_range = _scroll(app, edit, 20)
        QTest.keyClick(edit, Qt.Key_End, Qt.ControlModifier)
        QTest.keyClicks(edit, typed)
        app.processEvents()

    def verify():
        _check(scroll_range > 0 and edit.blockCount() == 100_000 and
               edit.toPlainText().endswith(typed), "plain text workload did not finish")

    return operate, verify


def rich_text(app):
    """Load 2,000 formatted paragraphs and scroll 20 positions."""
    edit = QTextEdit()
    _show(app, edit)
    html = "".join(f"<p>Paragraph <b>{i}</b> has <em>formatted</em> text.</p>"
                   for i in range(2000))
    scroll_range = 0

    def operate():
        nonlocal scroll_range
        edit.setHtml(html)
        app.processEvents()
        scroll_range = _scroll(app, edit, 20)

    return operate, lambda: _check(scroll_range > 0 and edit.document().blockCount() == 2000,
                                   "rich document workload did not finish")


def graphics(app):
    """Build a 10,000-item scene, then pan and zoom through ten frames."""
    view = QGraphicsView()
    scene = QGraphicsScene(view)
    scene.setSceneRect(0, 0, 2500, 2500)
    view.setScene(scene)
    _show(app, view)

    def operate():
        for i in range(10_000):
            scene.addRect(i % 100 * 25, i // 100 * 25, 20, 20)
        app.processEvents()
        for i in range(1, 11):
            view.centerOn(i * 200, i * 200)
            view.scale(1.1, 1.1)
            app.processEvents()

    return operate, lambda: _check(len(scene.items()) == 10_000 and view.transform().m11() > 2,
                                   "scene build or zoom did not finish")


def painter(app):
    """Stroke 10,000 lines and rectangles and draw 10,000 short text runs."""
    image = QImage(800, 600, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor("white"))
    positions = [(i * 23 % 740, 20 + i * 41 % 550) for i in range(10_000)]
    labels = [f"Run {i % 256:03d}" for i in range(10_000)]

    def operate():
        p = QPainter(image)
        try:
            p.setPen(QColor("black"))
            for (x, y), label in zip(positions, labels):
                p.drawLine(x, y, x + 20, y)
                p.drawRect(x, y + 2, 20, 8)
                p.drawText(x, y, label)
        finally:
            p.end()

    return operate, lambda: _check(image.pixelColor(0, 20) != QColor("white"),
                                   "painter did not update its target image")


def style_tree(app):
    """Apply a cascading stylesheet to a visible tree of 500 controls."""
    root = QWidget()
    root.resize(1000, 580)
    buttons = []
    for group in range(20):
        parent = QWidget(root)
        parent.setObjectName("panel")
        parent.setGeometry(group % 5 * 200, group // 5 * 145, 200, 145)
        for i in range(25):
            button = QPushButton(str(i), parent)
            button.setObjectName(f"button{i}")
            button.setGeometry(i % 5 * 40, i // 5 * 29, 40, 29)
            buttons.append(button)
    root.show()
    app.processEvents()
    css = "QWidget#panel QPushButton { color: #345678; background-color: #e8eef5; }"
    css += "".join(f"QPushButton#button{i} {{ color: #{i:02x}4567; }}" for i in range(25))

    def operate():
        root.setStyleSheet(css)
        app.processEvents()

    def verify():
        _check(root.styleSheet() == css and len(buttons) == 500, "stylesheet was not applied")

    return operate, verify


class _Sender(QObject):
    tick = pyqtSignal(int)


def direct_signals(app):
    """Deliver one million direct signals to one Python callback."""
    sender = _Sender()
    count = 0

    def slot(value):
        nonlocal count
        count += 1

    sender.tick.connect(slot, Qt.DirectConnection)

    def operate():
        emit = sender.tick.emit
        for i in range(1_000_000):
            emit(i)

    return operate, lambda: _check(count == 1_000_000, "direct signal delivery lost events")


def queued_signals(app):
    """Deliver 100,000 events across thread affinity and shut down the receiver."""
    class Receiver(QObject):
        def __init__(self):
            super().__init__()
            self.done = Event()
            self.count = 0

        @pyqtSlot(int)
        def slot(self, value):
            self.count += 1
            if value == 99_999:
                self.done.set()

    sender, receiver, thread = _Sender(), Receiver(), QThread()
    receiver.moveToThread(thread)
    sender.tick.connect(receiver.slot, Qt.QueuedConnection)
    thread.finished.connect(receiver.deleteLater)

    def operate():
        thread.start()
        try:
            emit = sender.tick.emit
            for i in range(100_000):
                emit(i)
            _check(receiver.done.wait(30), "queued delivery timed out")
        finally:
            thread.quit()
            thread.wait()

    return operate, lambda: _check(receiver.count == 100_000, "queued signal delivery lost events")


def nested_layout(app, paint=False):
    """Reflow a nested 300-control form 50 times, optionally presenting each step."""
    class ObservedForm(QWidget):
        paints = 0

        def paintEvent(self, event):
            self.paints += 1
            super().paintEvent(event)

    root = ObservedForm() if paint else QWidget()
    layout = QHBoxLayout(root)
    for col in range(5):
        column = QVBoxLayout()
        layout.addLayout(column)
        for group in range(3):
            form = QFormLayout()
            column.addLayout(form)
            for row in range(10):
                form.addRow(f"Field {col}.{group}.{row}", QLineEdit())
    _show(app, root, (1800, 1300))
    root.setUpdatesEnabled(paint)
    field = layout.itemAt(0).itemAt(0).itemAt(0, QFormLayout.FieldRole).widget()
    widths = []
    initial_paints = root.paints if paint else 0

    def operate():
        for step in range(50):
            root.resize(1800 + step * 4, 1300 + step)
            app.processEvents()
            widths.append(field.width())

    def verify():
        _check(widths[-1] > widths[0], "nested form did not resize")
        if paint:
            _check(root.paints - initial_paints >= 49, "some resize steps did not paint")

    return operate, verify


SCENARIOS = {
    "startup.form": None,
    "widgets.create": create_widgets,
    "view.list": partial(item_view, table=False),
    "view.table": partial(item_view, table=True),
    "view.tree_expand": tree,
    "text.plain": plain_text,
    "text.rich": rich_text,
    "graphics.scene": graphics,
    "painter.image": painter,
    "style.tree": style_tree,
    "signals.direct": direct_signals,
    "signals.queued": queued_signals,
    "layout.resize": nested_layout,
    "layout.resize_paint": partial(nested_layout, paint=True),
}
