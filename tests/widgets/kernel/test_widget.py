import pytest

from kestrelui.core import QEvent, QMargins, QPoint, QPointF, QRect, QSize, Qt, isDeleted
from kestrelui.gui import QCursor, QGuiApplication
from kestrelui.platform import qtvalues
from kestrelui.platform.base import WindowEvent, WindowEventKind
from kestrelui.widgets import QBoxLayout, QFormLayout, QGridLayout, QHBoxLayout, QLayout, QStackedLayout, QVBoxLayout, QWidget


class Hinted(QWidget):
    def sizeHint(self):
        return QSize(60, 40)

    def minimumSizeHint(self):
        return QSize(20, 10)


def test_requires_application():
    with pytest.raises(RuntimeError, match="Must construct a QApplication before a QWidget"):
        QWidget()


def test_services(offscreen):
    assert QGuiApplication.primaryScreen().geometry() == QRect(0, 0, 1920, 1080)
    assert QGuiApplication.primaryScreen().logicalDotsPerInch() == 96
    clipboard = offscreen.clipboard()
    notifications = []
    clipboard.dataChanged.connect(lambda: notifications.append(clipboard.text()))
    clipboard.setText("你好")
    offscreen.processEvents()
    assert notifications == ["你好"]
    assert clipboard.mimeData().data("text/plain") == "你好".encode()
    QCursor.setPos(4, 8)
    assert QCursor.pos() == QPoint(4, 8)
    assert offscreen._platform.mouseButtonsAndPosition()[1:] == (4, 8)


@pytest.mark.parametrize(("name", "member"), [
    ("KEY_UNKNOWN", Qt.Key_unknown), ("KEY_A", Qt.Key_A), ("KEY_BACKTAB", Qt.Key_Backtab),
    ("LEFT_BUTTON", Qt.LeftButton), ("IBEAM_CURSOR", Qt.IBeamCursor),
    ("CONTROL_MODIFIER", Qt.ControlModifier), ("WINDOW_ACTIVE", Qt.WindowActive),
])
def test_platform_enum_alias(name, member):
    assert getattr(qtvalues, name) == int(member)


@pytest.mark.parametrize("action", ["default", "hide", "show"])
@pytest.mark.parametrize("late", [False, True])
def test_child_visibility(offscreen, late, action):
    window = QWidget()
    if late:
        window.show()
    child = QWidget(window)
    if action != "default":
        getattr(child, action)()
    if not late:
        assert not child.isVisible()
        window.show()
    expected = action == "show" or (action == "default" and not late)
    assert child.isVisible() == expected
    assert child.isHidden() != expected
    window.hide()
    assert not child.isVisible()
    assert child.isVisibleTo(window) == expected
    window.show()
    assert child.isVisible() == expected


def test_pending_geometry_before_show(offscreen):
    class Recorder(QWidget):
        def event(self, event):
            if event.type() in (QEvent.Move, QEvent.Resize, QEvent.Show):
                sequence.append(event.type())
            return super().event(event)

    sequence = []
    widget = Recorder()
    for i in range(3):
        widget.setGeometry(i, i * 2, 80 + i, 90)
    assert sequence == []
    widget.show()
    assert sequence == [QEvent.Move, QEvent.Resize, QEvent.Show]
    widget.hide()
    widget.show()
    assert sequence[-1:] == [QEvent.Show]
    assert sequence.count(QEvent.Resize) == 1


@pytest.mark.parametrize("point_class", [QPoint, QPointF])
@pytest.mark.parametrize("parent_offset", [(0, 0), (20, 30), (-22, -15), (300, -125)])
@pytest.mark.parametrize("child_offset", [(0, 0), (5, 6), (-3, -5)])
def test_coordinate_mapping(offscreen, point_class, parent_offset, child_offset):
    root = QWidget()
    root.move(*parent_offset)
    child = QWidget(root)
    child.move(*child_offset)
    point = point_class(7, 11)
    expected = point_class(7 + parent_offset[0] + child_offset[0],
                           11 + parent_offset[1] + child_offset[1])
    global_pos = child.mapToGlobal(point)
    assert type(global_pos) is point_class
    assert global_pos == expected
    assert child.mapFromGlobal(global_pos) == point
    assert child.mapTo(root, point) == child.mapToParent(point)
    assert root.mapFrom(child, child.mapFromParent(point)) == point


@pytest.mark.parametrize("layout_cls", [QHBoxLayout, QVBoxLayout, QGridLayout, QFormLayout, QStackedLayout])
@pytest.mark.parametrize("install_first", [False, True])
@pytest.mark.parametrize("show_first", [False, True])
def test_real_layout_adoption(offscreen, layout_cls, install_first, show_first):
    window = QWidget()
    window.resize(220, 180)
    window.setContentsMargins(3, 4, 5, 6)
    if show_first:
        window.show()
    layout = layout_cls(window) if install_first else layout_cls()
    child = Hinted()
    if layout_cls is QGridLayout:
        layout.addWidget(child, 0, 0)
    elif layout_cls is QFormLayout:
        layout.addRow(child)
    else:
        layout.addWidget(child)
    if not install_first:
        window.setLayout(layout)
    assert child.parentWidget() is window
    assert layout.parent() is window
    if not show_first:
        window.show()
    offscreen.processEvents()
    offscreen.processEvents()
    assert child.isVisible()
    assert layout.geometry() == window.contentsRect()
    assert window.contentsRect().contains(child.geometry())
    window.resize(300, 290)
    assert layout.geometry() == window.contentsRect()
    elsewhere = QWidget()
    child.setParent(elsewhere)
    assert layout.indexOf(child) == -1


@pytest.mark.parametrize("constraint", list(QLayout.SizeConstraint))
def test_layout_constraints(offscreen, constraint):
    window = QWidget()
    layout = QHBoxLayout(window)
    layout.setSizeConstraint(constraint)
    child = Hinted()
    child.setMaximumSize(100, 100)
    layout.addWidget(child)
    window.resize(350, 250)
    if constraint == QLayout.SetFixedSize:
        assert window.minimumSize() == window.maximumSize() == window.sizeHint()
    else:
        if constraint in (QLayout.SetDefaultConstraint, QLayout.SetMinimumSize, QLayout.SetMinAndMaxSize):
            assert window.minimumSize() == window.minimumSizeHint()
        else:
            assert window.minimumSize() == QSize(0, 0)
        if constraint in (QLayout.SetDefaultConstraint, QLayout.SetMaximumSize, QLayout.SetMinAndMaxSize):
            assert window.maximumSize() == layout.totalMaximumSize()


def test_layout_request_coalescing(offscreen):
    class Host(QWidget):
        def event(self, event):
            if event.type() == QEvent.LayoutRequest:
                requests.append(event)
            return super().event(event)

    requests = []
    window = Host()
    layout = QVBoxLayout(window)
    child = Hinted()
    nested = QBoxLayout(QBoxLayout.LeftToRight)
    nested.addWidget(child)
    layout.addLayout(nested)
    child.updateGeometry()
    layout.setSpacing(3)
    assert requests == []
    offscreen.processEvents()
    assert len(requests) == 1
    assert child.parentWidget() is window
    child.setParent(QWidget())
    assert nested.count() == 0


def test_layout_height_for_width(offscreen):
    class Wrapping(Hinted):
        def hasHeightForWidth(self):
            return True

        def heightForWidth(self, width):
            return 150 if width < 70 else 50

    root = QWidget()
    layout = QVBoxLayout(root)
    layout.setContentsMargins(QMargins())
    layout.addWidget(Wrapping())
    root.resize(60, 1)
    assert root.height() == 150
    root.resize(90, 1)
    assert root.height() == 50


@pytest.mark.parametrize("delete_on_close", [False, True])
@pytest.mark.parametrize("ignore", [False, True])
def test_close(offscreen, delete_on_close, ignore):
    class Window(QWidget):
        def closeEvent(self, event):
            if ignore:
                event.ignore()

    widget = Window()
    widget.setAttribute(Qt.WA_DeleteOnClose, delete_on_close)
    widget.show()
    notifications = []
    offscreen.lastWindowClosed.connect(lambda: notifications.append(True))
    offscreen._platform.inject(WindowEvent(widget.winId(), WindowEventKind.CLOSE_REQUESTED))
    offscreen.processEvents()
    offscreen.processEvents()
    assert notifications == ([] if ignore else [True])
    assert isDeleted(widget) == (delete_on_close and not ignore)
    if not isDeleted(widget):
        assert widget.isVisible() == ignore
    if not ignore:
        assert offscreen.exec() == 0


def test_native_geometry_matches_drawable_and_never_replays_older_sizes(offscreen):
    class Recorder(QWidget):
        def resizeEvent(self, event):
            sizes.append(event.size())

    sizes = []
    window = Recorder()
    window.resize(100, 100)
    window.show()
    offscreen.processEvents()
    sizes.clear()
    window.resize(120, 140)
    window.resize(160, 180)
    offscreen.processEvents()
    assert sizes == [QSize(120, 140), QSize(160, 180)]
    offscreen._platform.inject(WindowEvent(window.winId(), WindowEventKind.RESIZED, (133, 144)))
    offscreen.processEvents()
    native = window._platform_window
    handle = window.windowHandle()
    assert sizes[-1] == window.size() == QSize(133, 144)
    assert (native.backingStore().width(), native.backingStore().height()) == (133, 144)
    assert offscreen.focusWindow() is handle
    assert handle in offscreen.topLevelWindows()
