"""Prepare one deterministic workload and return its timed operation."""

from functools import cache, partial
from threading import Event

ROOT_SIZE = (720, 480)


@cache
def _plain_text():
    return "\n".join(f"{row:06d} | The quick brown fox" for row in range(100_000))


def _show(app, widget, size=ROOT_SIZE):
    widget.resize(*size)
    widget.show()
    app.processEvents()
    return widget


def grid(app):
    """Resize and paint a grid containing 1,000 buttons."""
    from kestrelui.QtWidgets import QGridLayout, QPushButton, QWidget

    window = QWidget()
    layout = QGridLayout(window)
    for i in range(1000):
        layout.addWidget(QPushButton(str(i)), i // 25, i % 25)
    _show(app, window, (2000, 1580))
    return lambda: (window.resize(2100, 1660), app.processEvents())


def boxes(app):
    """Resize eight levels of alternating box layouts."""
    from kestrelui.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

    window = QWidget()
    parent = window
    for depth in range(8):
        layout = (QVBoxLayout if depth % 2 else QHBoxLayout)(parent)
        for i in range(10):
            layout.addWidget(QLabel(f"Item {depth}.{i}"))
        parent = QWidget()
        layout.addWidget(parent)
    _show(app, window)
    return lambda: (window.resize(900, 600), app.processEvents())


def form(app):
    """Resize a form with 200 label and editor pairs."""
    from kestrelui.QtWidgets import QFormLayout, QLineEdit, QWidget

    window = QWidget()
    layout = QFormLayout(window)
    for i in range(200):
        layout.addRow(f"Field {i}", QLineEdit())
    _show(app, window)
    return lambda: (window.resize(850, 800), app.processEvents())


def tour_repaint(app):
    """Repaint the displayed widgets tour."""
    from examples.widgets_tour import WidgetsTour

    return _show(app, WidgetsTour()).repaint


def hover(app):
    """Dispatch a pointer move and frame for each of 200 buttons."""
    from kestrelui.QtCore import QPoint
    from kestrelui.QtWidgets import QGridLayout, QPushButton, QWidget
    from kestrelui.test import QTest

    window = QWidget()
    layout = QGridLayout(window)
    for i in range(200):
        layout.addWidget(QPushButton(str(i)), i // 20, i % 20)
    _show(app, window, (1200, 400))
    points = [QPoint(layout.itemAt(i).widget().geometry().center()) for i in range(200)]

    def sweep():
        for point in points:
            QTest.mouseMove(window, point)

    return sweep


def table(app):
    """Scroll a virtual 10,000-row table by twenty pages."""
    from kestrelui.QtCore import QAbstractTableModel, Qt
    from kestrelui.QtWidgets import QTableView

    class Model(QAbstractTableModel):
        def rowCount(self, parent=None):
            return 10_000

        def columnCount(self, parent=None):
            return 8

        def data(self, index, role=Qt.DisplayRole):
            if role == Qt.DisplayRole:
                return f"{index.row()}:{index.column()}"
            return None

    view = QTableView()
    view.setModel(Model(view))
    _show(app, view)
    bar = view.verticalScrollBar()

    def scroll():
        for _ in range(20):
            bar.setValue(bar.value() + bar.pageStep())
            app.processEvents()

    return scroll


def table_paint(app):
    """Paint 40 by 12 visible cells at a new vertical scroll position."""
    from kestrelui.QtCore import QAbstractTableModel, QEvent, QObject, Qt
    from kestrelui.QtWidgets import QTableView

    rows, columns = 40, 12
    cell_width, cell_height = 96, 28

    class Model(QAbstractTableModel):
        def rowCount(self, parent=None):
            return 1000

        def columnCount(self, parent=None):
            return columns

        def data(self, index, role=Qt.DisplayRole):
            if role == Qt.DisplayRole:
                return f"Item {index.row()}:{index.column()}"
            return None

    class Recorder(QObject):
        full_frame = False

        def eventFilter(self, watched, event):
            if event.type() == QEvent.Paint and event.rect() == watched.rect():
                self.full_frame = True
            return False

    view = QTableView()
    view.setFrameStyle(view.NoFrame)
    view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    view.setModel(Model(view))
    view.horizontalHeader().setDefaultSectionSize(cell_width)
    view.verticalHeader().setDefaultSectionSize(cell_height)
    view.horizontalHeader().hide()
    view.verticalHeader().hide()
    view.setViewportMargins(0, 0, 0, 0)
    view.setVerticalScrollMode(view.ScrollPerItem)
    width, height = cell_width * columns, cell_height * rows
    _show(app, view, (width, height))
    viewport = view.viewport()
    if (viewport.width(), viewport.height()) != (width, height):
        raise RuntimeError("40 by 12 cells do not fit the benchmark viewport")
    recorder = Recorder(view)
    viewport.installEventFilter(recorder)
    scroll = view.verticalScrollBar()

    def paint():
        recorder.full_frame = False
        scroll.setValue(rows)
        app.processEvents()
        if not recorder.full_frame or view.rowAt(0) != rows:
            raise RuntimeError("scroll did not paint the full grid at the requested offset")

    return paint


def tree(app):
    """Expand and paint a tree containing 5,000 nodes."""
    from kestrelui.QtGui import QStandardItem, QStandardItemModel
    from kestrelui.QtWidgets import QTreeView

    view = QTreeView()
    model = QStandardItemModel(view)
    for i in range(100):
        parent = QStandardItem(f"Group {i}")
        for j in range(49):
            parent.appendRow(QStandardItem(f"Row {j}"))
        model.appendRow(parent)
    view.setModel(model)
    _show(app, view)
    return lambda: (view.expandAll(), app.processEvents())


def plain(app, action):
    """Open, scroll, or type in an editor with 100,000 lines."""
    from kestrelui.QtCore import Qt
    from kestrelui.QtWidgets import QPlainTextEdit
    from kestrelui.test import QTest

    edit = _show(app, QPlainTextEdit())
    edit.setFocus()
    text = _plain_text()
    if action == "open":
        return lambda: (edit.setPlainText(text), app.processEvents())
    edit.setPlainText(text)
    app.processEvents()

    def scroll():
        bar = edit.verticalScrollBar()
        bar.setValue(bar.maximum())
        app.processEvents()

    if action == "scroll":
        return scroll
    QTest.keyClick(edit, Qt.Key_End, Qt.ControlModifier)
    return lambda: QTest.keyClicks(edit, "abcde" * 20)


def rich(app, action):
    """Load or scroll an HTML document with 200 printable pages."""
    from kestrelui.QtCore import QSizeF
    from kestrelui.QtWidgets import QTextEdit

    intro = "<h2>Page 1</h2><p><b>Workshop</b> notes for review.</p>"
    html = intro + "".join(
        f'<div data-kestrel-frame="1" style="page-break-before: always"><h2>Page {i}</h2>'
        '<p><b>Workshop</b> notes for review. <i>Measurements and observations.</i></p></div>'
        for i in range(2, 201)
    )
    edit = _show(app, QTextEdit())
    edit.document().setPageSize(QSizeF(600, 800))

    def load():
        edit.setHtml(html)
        if edit.document().pageCount() != 200:
            raise RuntimeError("rich-text workload must lay out 200 pages")
        app.processEvents()

    if action == "load":
        return load
    load()
    bar = edit.verticalScrollBar()

    def scroll():
        for i in range(1, 21):
            bar.setValue(bar.maximum() * i // 20)
            app.processEvents()

    return scroll


def graphics(app):
    """Pan and zoom through a scene containing 10,000 rectangles."""
    from kestrelui.QtWidgets import QGraphicsScene, QGraphicsView

    view = QGraphicsView()
    scene = QGraphicsScene(view)
    scene.setSceneRect(0, 0, 2500, 2500)
    view.setScene(scene)
    for i in range(10_000):
        scene.addRect(i % 100 * 25, i // 100 * 25, 20, 20)
    _show(app, view)

    def pan_and_zoom():
        for i in range(1, 11):
            view.centerOn(200 * i, 200 * i)
            view.scale(1.1, 1.1)
            app.processEvents()

    return pan_and_zoom


def mixed_text(app):
    """Shape and lay out one MiB of mixed-script UTF-8 paragraphs."""
    from kestrelui.gui.text import FontSpec, LayoutOptions, TextLayout, WrapMode

    # Whole paragraphs fill exactly one MiB of UTF-8, without cutting a sequence.
    paragraph = "Latin example text 中文日本語 العربية mixed writing 123.\n"
    size = 1 << 20
    count, padding = divmod(size, len(paragraph.encode("utf-8")))
    batches, remainder = divmod(count, 128)
    chunks = [paragraph * 128] * batches + [paragraph * remainder + "x" * padding]
    font = FontSpec()
    options = LayoutOptions(width=480, wrap=WrapMode.WordWrap)

    def shape():
        for chunk in chunks:
            TextLayout(chunk, font, options).layout()

    return shape


def metrics(app):
    """Measure 100,000 distinct short strings with one font."""
    from kestrelui.QtGui import QFont, QFontMetrics

    advance = QFontMetrics(QFont()).horizontalAdvance
    text = [f"item {i:05d}" for i in range(100_000)]

    def measure():
        for word in text:
            advance(word)

    return measure


def style(app, switch=False):
    """Apply or replace a 300-rule style sheet on the tour."""
    from examples.widgets_tour import WidgetsTour

    _show(app, WidgetsTour())
    rules = "\n".join(f'QLabel[objectName="bench{i}"] {{ color: #345678; }}' for i in range(299))
    light = rules + "\nQToolBox { background: #f1f5f9; }"
    dark = rules + "\nQToolBox { background: #172136; }"
    if switch:
        app.setStyleSheet(light)
        app.processEvents()

    def apply():
        app.setStyleSheet(dark if switch else light)
        app.processEvents()

    return apply


def signals(app, slots, count):
    """Deliver signals to the requested number of direct callables."""
    from kestrelui.QtCore import QObject, Signal

    class Sender(QObject):
        tick = Signal(int)

    sender = Sender(app)

    def slot(value):
        pass

    for _ in range(slots):
        sender.tick.connect(slot)
    emit = sender.tick.emit

    def deliver():
        for i in range(count):
            emit(i)

    return deliver


def queued(app):
    """Deliver 100,000 queued signals to a worker and await completion."""
    from kestrelui.QtCore import QObject, QThread, Qt, Signal

    class Sender(QObject):
        tick = Signal(int)

    class Receiver(QObject):
        def __init__(self):
            super().__init__()
            self.done = Event()
            self.count = 0

        def slot(self, value):
            self.count += 1
            if value == 99_999:
                self.done.set()

    sender, receiver = Sender(), Receiver()
    thread = QThread(app)
    receiver.moveToThread(thread)
    sender.tick.connect(receiver.slot, Qt.QueuedConnection)

    def deliver():
        thread.start()
        try:
            emit = sender.tick.emit
            for i in range(100_000):
                emit(i)
            if not receiver.done.wait(30) or receiver.count != 100_000:
                raise RuntimeError("queued signal benchmark did not deliver all emissions")
        finally:
            thread.quit()
            thread.wait()

    return deliver


SCENARIOS = {
    "layout.grid_resize": grid,
    "layout.nested_boxes": boxes,
    "layout.form_resize": form,
    "paint.tour_repaint": tour_repaint,
    "paint.hover_sweep": hover,
    "paint.table_scroll": table,
    "view.table_paint": table_paint,
    "paint.tree_expand": tree,
    "paint.plain_open": partial(plain, action="open"),
    "paint.plain_scroll": partial(plain, action="scroll"),
    "paint.plain_type": partial(plain, action="type"),
    "paint.rich_load": partial(rich, action="load"),
    "paint.rich_scroll": partial(rich, action="scroll"),
    "paint.graphics_pan_zoom": graphics,
    "text.mixed_layout": mixed_text,
    "text.horizontal_advance": metrics,
    "style.apply": style,
    "style.switch": partial(style, switch=True),
    "signals.one_slot": partial(signals, slots=1, count=1_000_000),
    "signals.ten_slots": partial(signals, slots=10, count=100_000),
    "signals.queued": queued,
}
