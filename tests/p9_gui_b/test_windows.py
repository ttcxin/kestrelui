"""Window lifecycle, damage, composition, and surface value contracts."""

from itertools import product

import pytest

from kestrelui.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt, QUrl, delete
from kestrelui.QtGui import (
    QBackingStore, QColor, QFileOpenEvent, QHelpEvent, QPainter, QPlatformSurfaceEvent,
    QRasterWindow, QRegion, QSurface, QSurfaceFormat, QWindow,
)
from kestrelui.QtWidgets import QToolTip, QVBoxLayout, QWidget
from kestrelui.platform.base import FileDropEvent
from kestrelui.test import QSignalSpy, QTest, grabWindow, offscreen


class Raster(QRasterWindow):
    def __init__(self):
        super().__init__()
        self.events = []

    def event(self, event):
        if event.type() in (QEvent.UpdateRequest, QEvent.PlatformSurface):
            self.events.append(event)
        return super().event(event)

    def exposeEvent(self, event):
        self.events.append(event)

    def paintEvent(self, event):
        self.events.append(event)
        with QPainter(self) as painter:
            painter.fillRect(QRect(0, 0, self.width(), self.height()), QColor("red"))


@pytest.mark.parametrize("field,value", list(product(
    ("redBufferSize", "greenBufferSize", "blueBufferSize", "alphaBufferSize", "depthBufferSize",
     "stencilBufferSize", "samples", "majorVersion", "minorVersion", "swapInterval"),
    (-1, 0, 1, 2, 4, 8, 16, 32),
)))
def test_surface_format_numeric_roundtrip(field, value):
    format = QSurfaceFormat()
    setter = "set" + field[0].upper() + field[1:]
    getattr(format, setter)(value)
    copied = QSurfaceFormat(format)
    assert getattr(copied, field)() == value
    getattr(format, setter)(value + 1)
    assert getattr(copied, field)() == value
    assert format != copied


@pytest.mark.parametrize("field,value", [
    (field, value) for field, enum in (
        ("swapBehavior", QSurfaceFormat.SwapBehavior), ("renderableType", QSurfaceFormat.RenderableType),
        ("profile", QSurfaceFormat.OpenGLContextProfile), ("colorSpace", QSurfaceFormat.ColorSpace),
        ("options", QSurfaceFormat.FormatOptions),
    ) for value in enum
])
def test_surface_format_enums_are_typed(field, value):
    format = QSurfaceFormat()
    getattr(format, "set" + field[0].upper() + field[1:])(int(value))
    assert getattr(format, field)() is value


@pytest.mark.parametrize("surface_type", list(QSurface.SurfaceType))
def test_surface_type_and_default_format_are_value_semantics(surface_type):
    old = QSurfaceFormat.defaultFormat()
    requested = QSurfaceFormat()
    requested.setVersion(4, 1)
    requested.setStereo(True)
    requested.setAlphaBufferSize(8)
    try:
        QSurfaceFormat.setDefaultFormat(requested)
        requested.setStereo(False)
        with offscreen():
            window = QWindow()
            window.setSurfaceType(surface_type)
            assert window.surfaceClass() == QSurface.Window
            assert window.surfaceType() == surface_type
            assert window.supportsOpenGL() == (surface_type in (QSurface.OpenGLSurface, QSurface.RasterGLSurface))
            copy = window.format()
            assert copy.version() == (4, 1)
            assert copy.stereo() and copy.hasAlpha()
            copy.setMinorVersion(5)
            assert window.format().version() == (4, 1)
    finally:
        QSurfaceFormat.setDefaultFormat(old)


@pytest.mark.parametrize("dpr", (1, 1.5, 2))
@pytest.mark.parametrize("position", ((0, 0), (22, 37), (-7, 4), (110, 50), (210, 135)))
@pytest.mark.parametrize("size", ((15, 24), (48, 40), (63, 61), (90, 37)))
def test_raster_exposes_before_paint_and_clips_coalesced_damage(dpr, position, size):
    with offscreen(dpr=dpr) as app:
        raster = Raster()
        raster.setGeometry(*position, *size)
        assert not raster.isVisible()
        raster.show()
        app.processEvents()
        assert raster.isVisible() and raster.isExposed()
        kinds = [event.type() for event in raster.events]
        assert kinds.index(QEvent.Expose) < kinds.index(QEvent.Paint)
        assert next(e for e in raster.events if isinstance(e, QPlatformSurfaceEvent)).surfaceEventType() == 0
        canvas = grabWindow(raster)
        assert canvas.devicePixelRatio() == dpr
        assert canvas.pixelColor(3, 4) == QColor("red")
        raster.events.clear()
        for _ in range(5):
            raster.requestUpdate()
        raster.update(QRect(2, 3, 3, 4))
        raster.update(7, 8, 2, 3)
        app.processEvents()
        assert [e.type() for e in raster.events] == [QEvent.UpdateRequest, QEvent.Paint]
        assert raster.events[-1].region() == QRegion(QRect(2, 3, 3, 4)) | QRegion(QRect(7, 8, 2, 3))
        raster.events.clear()
        raster.resize(size[0] + 5, size[1] + 2)
        app.processEvents()
        assert raster.events[-1].rect().size() == raster.size()


@pytest.mark.parametrize("mode,state", [
    (QWindow.Windowed, Qt.WindowNoState), (QWindow.Maximized, Qt.WindowMaximized),
    (QWindow.Minimized, Qt.WindowMinimized), (QWindow.FullScreen, Qt.WindowFullScreen),
])
@pytest.mark.parametrize("initial", (True, False))
def test_window_visibility_notifies_when_state_changes(mode, state, initial):
    with offscreen() as app:
        window = QWindow()
        changes = QSignalSpy(window.visibilityChanged)
        if initial:
            window.show()
        window.setVisibility(mode)
        app.processEvents()
        assert window.isVisible() and window.visibility() == mode and window.windowState() == state
        assert changes[-1] == [mode]
        window.hide()
        app.processEvents()
        assert window.visibility() == window.Hidden
        assert changes[-1] == [window.Hidden]


@pytest.mark.parametrize("dpr", (1, 2))
@pytest.mark.parametrize("geometry", ((14, 12, 51, 68), (73, 30, 32, 70), (70, 110, 128, 72)))
def test_widget_handle_shares_geometry_identity_title_and_bounds(dpr, geometry):
    with offscreen(dpr=dpr) as app:
        widget = QWidget()
        child = QWidget(widget)
        assert widget.windowHandle() is None
        widget.setGeometry(*geometry)
        widget.setWindowTitle("widget title")
        widget.show()
        app.processEvents()
        handle = widget.windowHandle()
        assert isinstance(handle, QWindow)
        assert child.windowHandle() is None
        assert handle is app.focusWindow()
        assert handle.geometry() == widget.geometry()
        assert handle.title() == "widget title"
        assert handle.devicePixelRatio() == dpr
        assert handle.winId() == widget.winId()
        x_changed = QSignalSpy(handle.xChanged)
        width_changed = QSignalSpy(handle.widthChanged)
        widget.move(4, 70)
        handle.resize(90, 80)
        assert x_changed[-1] == [4]
        assert width_changed[-1] == [90]
        titles = QSignalSpy(widget.windowTitleChanged)
        handle.setTitle("native title")
        assert handle.title() == widget.windowTitle() == "native title"
        assert list(titles) == [["native title"]]
        handle.setMinimumSize(QSize(52, 56))
        handle.resize(10, 13)
        assert handle.size() == widget.minimumSize() == QSize(52, 56)
        point = QPointF(2.25, -3.5)
        assert handle.mapFromGlobal(handle.mapToGlobal(point)) == point


@pytest.mark.parametrize("dpr", (1, 2))
@pytest.mark.parametrize("offset", (0, 2, 4, 8))
def test_backing_store_partial_flush_from_offset(dpr, offset):
    with offscreen(dpr=dpr) as app:
        window = QWindow()
        window.resize(32, 24)
        window.show()
        app.processEvents()
        store = QBackingStore(window)
        store.resize(QSize(42, 30))
        region = QRegion(0, 0, 42, 30)
        store.beginPaint(region)
        with QPainter(store.paintDevice()) as painter:
            painter.fillRect(QRect(0, 0, 42, 30), QColor("red"))
            painter.fillRect(QRect(offset, 0, 4, 5), QColor("blue"))
        store.endPaint()
        store.flush(QRegion(0, 0, 12, 12), offset=QPoint(offset, 0))
        image = grabWindow(window)
        assert image.pixelColor(0, 0) == QColor("blue")
        assert image.pixelColor(5 * dpr, 0) == QColor("red")


@pytest.mark.parametrize("dpr", (1, 2))
@pytest.mark.parametrize("explicit_show", (False, True))
def test_container_composes_raster_window_and_releases_it_with_owner(dpr, explicit_show):
    with offscreen(dpr=dpr) as app:
        parent = QWidget()
        parent.resize(230, 120)
        layout = QVBoxLayout(parent)
        raster = Raster()
        container = parent.createWindowContainer(raster, parent)
        layout.addWidget(container)
        if explicit_show:
            raster.show()
        parent.show()
        app.processEvents()
        assert raster.isExposed() and raster.winId() == 0
        assert raster.size() == container.size()
        point = container.mapTo(parent, QPoint(15, 15)) * dpr
        assert grabWindow(parent).pixelColor(point) == QColor("red")
        delete(parent)
        assert raster._deleted


@pytest.mark.parametrize("kind", (QEvent.ToolTip, QEvent.WhatsThis))
@pytest.mark.parametrize("pos", ((0, 0), (15, 18), (64, 22), (-8, -11)))
def test_help_event_copies_the_positions(kind, pos):
    p = QPoint(*pos)
    event = QHelpEvent(kind, p, p + QPoint(100, 50))
    p.setX(78)
    assert event.type() == kind
    assert (event.x(), event.y()) == pos
    assert (event.globalX(), event.globalY()) == (pos[0] + 100, pos[1] + 50)


@pytest.mark.parametrize("default", (False, True))
def test_tooltip_dwell_delivers_public_help_event(default):
    clock = [0.]
    seen = []

    class Widget(QWidget):
        def event(self, event):
            if event.type() == QEvent.ToolTip:
                seen.append(event)
                if not default:
                    QToolTip.showText(event.globalPos(), "Override", self)
                    return True
            return super().event(event)

    with offscreen(clock=lambda: clock[0]) as app:
        widget = Widget()
        if default:
            widget.setToolTip("Ordinary")
        widget.show()
        app.processEvents()
        QTest.mouseMove(widget, QPoint(12, 20))
        clock[0] = .699
        app.processEvents()
        assert not QToolTip.isVisible()
        clock[0] = .701
        app.processEvents()
        assert isinstance(seen[0], QHelpEvent)
        assert seen[0].pos() == QPoint(12, 20)
        assert QToolTip.text() == ("Ordinary" if default else "Override")


@pytest.mark.parametrize("path", ("/tmp/example.txt", "/tmp/with space.txt", "/tmp/日本語.txt"))
def test_file_open_path_url_and_dispatch(path):
    with offscreen() as app:
        from kestrelui.QtCore import QObject

        class Observer(QObject):
            def eventFilter(self, watched, event):
                if event.type() == QEvent.FileOpen:
                    seen.append(event)
                return False

        seen = []
        observer = Observer(app)
        app.installEventFilter(observer)
        app._platform.inject(FileDropEvent(0, "file", path))
        app.processEvents()
        event = seen[0]
        assert isinstance(event, QFileOpenEvent)
        assert event.file() == path
        assert event.url() == QUrl.fromLocalFile(path)
        assert QFileOpenEvent(event.url()).file() == path


@pytest.mark.parametrize("widget_backed", (True, False))
@pytest.mark.parametrize("before_show", (True, False))
def test_window_icon_updates_platform_with_straight_rgba(widget_backed, before_show):
    from kestrelui.QtGui import QIcon, QPixmap

    with offscreen() as app:
        widget = QWidget() if widget_backed else None
        handle = QWindow() if widget is None else None
        owner = widget or handle
        pixmap = QPixmap(15, 12)
        pixmap.fill(QColor(20, 57, 90, 255))
        icon = QIcon(pixmap)
        if before_show:
            if widget is not None:
                widget.setWindowIcon(icon)
            else:
                handle.setIcon(icon)
        owner.show()
        app.processEvents()
        if widget is not None:
            handle = widget.windowHandle()
        if not before_show:
            handle.setIcon(icon)
        width, height, rgba = handle._handle._icon_pixels
        assert (width, height) == (15, 12)
        assert rgba[:4] == bytes((20, 57, 90, 255))
        assert not handle.icon().isNull()


def test_sdl_shown_event_exposes_and_paints_native_raster_window():
    from kestrelui.QtGui import QGuiApplication, QIcon, QPixmap
    from kestrelui.platform import createPlatform

    app = QGuiApplication([], platform=createPlatform("sdl2"))
    try:
        window = Raster()
        icon = QPixmap(16, 16)
        icon.fill(Qt.red)
        window.setIcon(QIcon(icon))
        window.resize(128, 96)
        window.show()
        app.processEvents()
        assert window.isExposed()
        kinds = [event.type() for event in window.events]
        assert kinds.index(QEvent.Expose) < kinds.index(QEvent.Paint)
    finally:
        delete(app)


def test_message_box_glyph_is_independent_of_its_qwindow_icon():
    from kestrelui.QtGui import QIcon, QPixmap
    from kestrelui.QtWidgets import QMessageBox

    with offscreen() as app:
        message = QMessageBox(QMessageBox.Warning, "Window", "Message")
        icon = QPixmap(12, 12)
        icon.fill(Qt.red)
        message.setWindowIcon(QIcon(icon))
        message.show()
        app.processEvents()
        assert message.icon() == QMessageBox.Warning
        assert not message.windowHandle().icon().isNull()
        assert message.windowHandle()._handle._icon_pixels[:2] == (12, 12)
