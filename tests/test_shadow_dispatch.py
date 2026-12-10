"""Exercise Qt entry points with application attributes on the wrapped objects."""

import sys
import traceback
from pathlib import Path

import pytest

from kestrelui import QtCore as C, QtGui as G, QtWidgets as W, uic
from kestrelui.platform.base import WheelEvent, WindowEvent, WindowEventKind
from kestrelui.test import QTest, offscreen

_SENTINEL = object()
_WIDGETS = [
    cls for name in W.__all__
    if isinstance(cls := getattr(W, name), type) and issubclass(cls, W.QWidget)
]
# QMacCocoaViewContainer's platform shim always raises NotImplementedError.
_WIDGETS.remove(W.QMacCocoaViewContainer)

# Shared collision vocabulary for the model, graphics and core cases.
_NAMES = """
parent children data index rowCount columnCount flags headerData setData type rect
pos size font palette model item scene value text update metric layout style show
timer event eventFilter boundingRect shape paint render viewport sizeHint minimumSizeHint
hasChildren createIndex sibling setParent property setProperty objectName
objectNameChanged destroyed start stop timeout interval isActive currentTime
duration state valueChanged finished dataChanged changed visibleChanged
setVisible isVisible testAttribute mapToScene sceneRect selectedItems setSelected
""".split()


def _shadow(obj, names=_NAMES):
    obj.__dict__.update(dict.fromkeys(names, _SENTINEL))


def _widget_names(cls):
    return {
        name for base in cls.__mro__ for name, attr in vars(base).items()
        if not name.startswith("_") and hasattr(type(attr), "__get__")
        and not hasattr(type(attr), "__set__") and not hasattr(type(attr), "__delete__")
    }


@pytest.fixture
def app(monkeypatch, capfd):
    errors = []

    def exception(*info):
        errors.append("".join(traceback.format_exception(*info)))

    def message(kind, _context, text):
        if kind in (C.QtWarningMsg, C.QtCriticalMsg, C.QtFatalMsg):
            errors.append(text)

    monkeypatch.setattr(sys, "excepthook", exception)
    previous = C.qInstallMessageHandler(message)
    try:
        with offscreen() as application:
            W.QApplication.setQuitOnLastWindowClosed(False)
            yield application
    finally:
        C.qInstallMessageHandler(previous)
        assert not errors, "\n".join(errors)
        stderr = capfd.readouterr().err
        assert not any(message in stderr for message in ("Traceback", "Error:", "GL error")), stderr


def _make_widget(cls):
    if cls is W.QHeaderView:
        return cls(C.Qt.Horizontal)
    if cls is W.QRubberBand:
        return cls(W.QRubberBand.Rectangle)
    if cls is W.QSplitterHandle:
        owner = W.QSplitter()
        W.QSplitter.resize(owner, 300, 180)
        W.QSplitter.show(owner)
        return cls(C.Qt.Horizontal, owner)
    if cls is W.QSplashScreen:
        pixmap = G.QPixmap(50, 50)
        pixmap.fill(C.Qt.blue)
        return cls(pixmap)
    if issubclass(cls, W.QAbstractButton):
        widget = cls()
        W.QAbstractButton.setText(widget, "Shadow")
        return widget
    if cls is W.QLabel:
        return cls("Shadow")
    return cls()


def _pixels(image):
    return image._array()


def _send_inputs(app, widget, point):
    window = type(widget).window(widget)
    ident = type(window).winId(window)
    inject = app._platform.inject
    inject(WindowEvent(ident, WindowEventKind.FOCUS_IN))
    inject(WindowEvent(ident, WindowEventKind.ENTER))
    moved = point + C.QPoint(3, 3)
    QTest.mouseMove(widget, point)
    QTest.mousePress(widget, C.Qt.LeftButton, pos=point)
    QTest.mouseMove(widget, moved)
    QTest.mouseRelease(widget, C.Qt.LeftButton, pos=moved)
    window_pos = type(widget).mapTo(widget, window, moved)
    inject(WheelEvent(ident, window_pos.x(), window_pos.y(), 0, -1, False, False, C.Qt.NoModifier))
    QTest.keyClick(widget, C.Qt.Key_Down)
    inject(WindowEvent(ident, WindowEventKind.FOCUS_OUT))
    inject(WindowEvent(ident, WindowEventKind.LEAVE))
    W.QApplication.processEvents()


@pytest.mark.parametrize("cls", _WIDGETS, ids=lambda cls: cls.__name__)
def test_widget_descriptor_matrix(app, cls):
    widget = _make_widget(cls)
    names = _widget_names(cls)
    # An unshadowed capture detects which default widgets actually draw at
    # this size, including the platform-dependent OpenGL fallback.
    cls.resize(widget, 290, 170)
    cls.show(widget)
    W.QApplication.processEvents()
    control = _pixels(cls.grab(widget).toImage())
    cls.hide(widget)
    _shadow(widget, names)

    cls.setFocusPolicy(widget, C.Qt.StrongFocus)
    cls.setMouseTracking(widget, True)
    cls.show(widget)
    cls.resize(widget, 300, 180)
    W.QApplication.processEvents()
    image = _pixels(cls.grab(widget).toImage())
    assert image.size
    if (control != control[0, 0]).any():
        assert (image != image[0, 0]).any()

    _send_inputs(app, widget, C.QPoint(18, 17))

    cls.setEnabled(widget, False)
    cls.setEnabled(widget, True)
    cls.setStyleSheet(widget, "QWidget { background-color: #f0ece0; }")
    W.QApplication.processEvents()
    cls.hide(widget)
    assert cls.close(widget)
    cls.deleteLater(widget)
    W.QApplication.processEvents()
    assert widget._deleted


class Table(C.QAbstractTableModel):
    def rowCount(self, parent=C.QModelIndex()):
        return 0 if parent.isValid() else 2

    def columnCount(self, parent=C.QModelIndex()):
        return 0 if parent.isValid() else 1

    def data(self, index, role=C.Qt.DisplayRole):
        if role == C.Qt.DisplayRole and index.isValid():
            return "Table row"


class Tree(C.QAbstractItemModel):
    def rowCount(self, parent=C.QModelIndex()):
        return int(not parent.isValid() or parent.internalId() == 1)

    def columnCount(self, parent=C.QModelIndex()):
        return 1

    def index(self, row, column, parent=C.QModelIndex()):
        if row == column == 0 and Tree.rowCount(self, parent):
            return C.QAbstractItemModel.createIndex(self, 0, 0, 2 if parent.isValid() else 1)
        return C.QModelIndex()

    def parent(self, index):
        return Tree.index(self, 0, 0) if index.internalId() == 2 else C.QModelIndex()

    def data(self, index, role=C.Qt.DisplayRole):
        if role == C.Qt.DisplayRole and index.isValid():
            return "Child row" if index.internalId() == 2 else "Tree row"


def _standard_model():
    model = G.QStandardItemModel()
    model.appendRow(G.QStandardItem("Standard row"))
    return model


@pytest.mark.parametrize(("factory", "view_class", "label"), [
    (_standard_model, W.QTableView, "Standard row"),
    (lambda: C.QStringListModel(["String row"]), W.QListView, "String row"),
    (Table, W.QTableView, "Table row"),
    (Tree, W.QTreeView, "Tree row"),
])
def test_model_rows(app, factory, view_class, label):
    model = factory()
    view = view_class()
    _shadow(model)
    _shadow(view)
    view_class.setModel(view, model)
    view_class.resize(view, 300, 180)
    view_class.show(view)
    if view_class is W.QTreeView:
        view_class.expandAll(view)
    W.QApplication.processEvents()
    index = type(model).index(model, 0, 0)
    assert index.data() == label
    image = view_class.grab(view).toImage()
    viewport = view_class.viewport(view)
    offset = W.QWidget.pos(viewport)
    cell = view_class.visualRect(view, index).translated(offset)
    ink = W.QWidget.palette(view).color(G.QPalette.Text)
    assert _ink_count(image, ink, cell) >= 3
    if view_class is W.QTreeView:
        child = type(model).index(model, 0, 0, index)
        assert child.data() == "Child row"
        assert _ink_count(image, ink, view_class.visualRect(view, child).translated(offset)) >= 3
    _send_inputs(app, view, cell.center())
    if view_class is W.QListView:
        view_class.setRowHidden(view, 0, True)
        assert view_class.isRowHidden(view, 0)
    if view_class is W.QTreeView:
        view_class.setFirstColumnSpanned(view, 0, C.QModelIndex(), True)
        assert view_class.isFirstColumnSpanned(view, 0, C.QModelIndex())


def _ink_count(image, ink, area):
    area = area.intersected(image.rect())
    return sum(image.pixelColor(x, y) == ink
               for y in range(area.top(), area.bottom() + 1)
               for x in range(area.left(), area.right() + 1))


class PaintedItem(W.QGraphicsItem):
    def boundingRect(self):
        return C.QRectF(0, 0, 30, 30)

    def paint(self, painter, option, widget=None):
        painter.fillRect(PaintedItem.boundingRect(self), G.QColor("magenta"))


def test_graphics_items(app):
    scene = W.QGraphicsScene(0, 0, 240, 120)
    view = W.QGraphicsView()
    rect = W.QGraphicsRectItem(0, 0, 30, 30)
    rect.setBrush(G.QBrush(C.Qt.red))
    text = W.QGraphicsTextItem("Graphics text")
    text.setDefaultTextColor(G.QColor("green"))
    pixmap = G.QPixmap(30, 30)
    pixmap.fill(C.Qt.blue)
    image = W.QGraphicsPixmapItem(pixmap)
    custom = PaintedItem()

    _shadow(scene)
    _shadow(view)
    for x, item in enumerate((rect, text, image, custom), 1):
        _shadow(item)
        W.QGraphicsItem.setPos(item, x * 32, 20 + (x % 2) * 40)
        W.QGraphicsScene.addItem(scene, item)
    W.QGraphicsView.setScene(view, scene)
    W.QGraphicsView.resize(view, 300, 180)
    W.QGraphicsView.show(view)
    W.QApplication.processEvents()
    capture = W.QGraphicsView.grab(view).toImage()
    for color in (G.QColor("red"), G.QColor("green"), G.QColor("blue"), G.QColor("magenta")):
        assert _ink_count(capture, color, capture.rect()) >= 3

    rect.paint = lambda painter, option, widget: painter.fillRect(
        W.QGraphicsRectItem.rect(rect), G.QColor("yellow"))
    W.QGraphicsItem.update(rect)
    W.QApplication.processEvents()
    capture = W.QGraphicsView.grab(view).toImage()
    assert _ink_count(capture, G.QColor("yellow"), capture.rect()) > 100
    point = W.QGraphicsView.mapFromScene(view, C.QPointF(47, 75))
    _send_inputs(app, view, point)


def test_core_signals_timer_and_animation(app):
    obj = C.QObject()
    timer = C.QTimer()
    animation = C.QPropertyAnimation(obj, b"amount")
    names, destroyed, ticks, values, finished = [], [], [], [], []
    C.QObject.objectNameChanged.__get__(obj).connect(names.append)
    obj.destroyed.connect(destroyed.append)
    timer.timeout.connect(lambda: ticks.append(True))
    animation.valueChanged.connect(values.append)
    animation.finished.connect(lambda: finished.append(True))
    for target in (obj, timer, animation):
        _shadow(target)
    C.QObject.setObjectName(obj, "Shadowed")
    assert obj.objectNameChanged is _SENTINEL
    C.QTimer.setSingleShot(timer, True)
    C.QTimer.start(timer, 0)
    W.QApplication.processEvents()
    meta = C.QObject.metaObject(obj)
    signal = meta.method(meta.indexOfSignal("objectNameChanged(QString)"))
    signal.invoke(obj, C.Q_ARG(str, "Via meta-object"))
    assert names == ["Shadowed", "Via meta-object"]
    assert ticks == [True]
    C.QPropertyAnimation.setStartValue(animation, 0)
    C.QPropertyAnimation.setEndValue(animation, 10)
    C.QPropertyAnimation.setDuration(animation, 100)
    C.QPropertyAnimation.start(animation)
    C.QPropertyAnimation.setCurrentTime(animation, 100)
    W.QApplication.processEvents()
    assert C.QObject.property(obj, "amount") == 10
    assert values[-1] == 10 and finished == [True]
    C.delete(obj)
    assert destroyed == [obj]


def test_callable_overrides(app):
    widget = W.QWidget()
    layout = W.QVBoxLayout(widget)
    child = W.QWidget()
    layout.addWidget(child)
    _shadow(widget)
    _shadow(child)
    painted, pressed = [], []
    widget.paintEvent = painted.append
    widget.mousePressEvent = pressed.append
    child.sizeHint = lambda: C.QSize(123, 41)
    widget.sizeHint = lambda: C.QSize(193, 101)
    W.QWidget.show(widget)
    W.QApplication.processEvents()
    assert W.QWidget.size(widget) == C.QSize(193, 101)
    assert W.QVBoxLayout.sizeHint(layout).width() >= 123
    assert painted
    QTest.mousePress(widget, pos=C.QPoint(2, 2))
    assert len(pressed) == 1
    QTest.mouseRelease(widget, pos=C.QPoint(2, 2))
    widget.metric = lambda kind: 101 if kind == G.QPaintDevice.PdmDpiY else G.QPaintDevice.metric(widget, kind)
    assert W.QWidget.logicalDpiY(widget) == 101

    # Even a callable on a non-virtual method or a signal cannot intercept Qt.
    def unexpected(*args):
        pytest.fail("toolkit called an instance attribute")
    widget.update = widget.rect = widget.setStyleSheet = unexpected
    W.QWidget.resize(widget, 200, 120)
    W.QWidget.setStyleSheet(widget, "QWidget { background: #cc0000; }")
    W.QApplication.processEvents()
    for button_class in (W.QCheckBox, W.QPushButton, W.QRadioButton, W.QToolButton, W.QComboBox):
        button = button_class()
        button.initStyleOption = unexpected
        button_class.resize(button, 150, 50)
        button_class.show(button)
        W.QApplication.processEvents()
        assert not button_class.grab(button).isNull()

    model = Table()
    index = Table.index(model, 0, 0)
    model.data = []
    assert index.data() == "Table row"
    model.data = lambda index, role: "Instance row"
    assert index.data() == "Instance row"


def test_designer_metric_radio_text(app):
    root = uic.loadUi(Path(__file__).with_name("uic") / "corpus" / "19_button_groups.ui")
    radio = root.metric
    assert isinstance(radio, W.QRadioButton)
    W.QWidget.resize(root, 350, 150)
    W.QWidget.show(root)
    W.QApplication.processEvents()
    image = W.QWidget.grab(root).toImage()
    for button in (radio, root.imperial):
        text_area = W.QWidget.geometry(button).adjusted(26, 0, 0, 0)
        color = W.QWidget.palette(button).color(G.QPalette.WindowText)
        assert _ink_count(image, color, text_area) >= 3
