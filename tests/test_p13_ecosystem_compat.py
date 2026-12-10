"""Regressions for ecosystem-facing APIs using only KestrelUI and the standard library."""

import gc
from array import array
from pathlib import Path
from struct import pack
import sys
from zlib import compress

import pytest

from kestrelui import QtCore, QtGui, QtWidgets, compat, sip
from kestrelui.platform.base import ScreenInfo
from kestrelui.test import QTest, offscreen


def _resource_blobs(version, name, contents, compressed):
    def node(head, fields):
        return head + fields + (pack(">Q", 1234) if version == 2 else b"")

    def entry_name(text):
        raw = text.encode("utf-16-be")
        return pack(">HI", len(raw) // 2, 0) + raw

    prefix = entry_name("eco-tests")
    names = prefix + entry_name(name)
    tree = b"".join((
        node(pack(">IH", 0, 2), pack(">II", 1, 1)),
        node(pack(">IH", 0, 2), pack(">II", 1, 2)),
        node(pack(">IH", len(prefix), int(compressed)), pack(">HHI", 0, 1, 0)),
    ))
    data = pack(">I", len(contents)) + compress(contents) if compressed else contents
    return version, tree, names, pack(">I", len(data)) + data


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("compressed", [False, True])
@pytest.mark.parametrize("name", ["theme.qss", "café", "颜色", "📎", "two files", "empty"])
@pytest.mark.parametrize("prefix", [":", ":/"])
def test_compiled_resource_file(version, compressed, name, prefix):
    contents = b"" if name == "empty" else f"value={name}\n".encode()
    data = _resource_blobs(version, name, contents, compressed)
    assert QtCore.qRegisterResourceData(*data)
    try:
        assert QtCore.qRegisterResourceData(*data)
        path = prefix + "eco-tests/" + name
        assert QtCore.QFile.exists(path)
        device = QtCore.QFile(path)
        assert not device.open(QtCore.QFile.WriteOnly)
        assert device.open(QtCore.QFile.ReadOnly)
        assert bytes(device.readAll()) == contents
        device.close()
        assert QtCore.QResource(path).size() == len(contents)
        assert QtCore.QResource._is_directory(":/eco-tests")
    finally:
        assert QtCore.qUnregisterResourceData(*data)
    assert not QtCore.QFile.exists(path)
    assert not QtCore.qUnregisterResourceData(*data)


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("part", ["tree-tail", "tree-cycle", "name", "payload", "version"])
def test_compiled_resources_refuse_broken_tables(version, part):
    version, tree, names, data = _resource_blobs(version, "broken", b"data", False)
    if part == "tree-tail":
        tree = tree[:-1]
    elif part == "tree-cycle":
        tree = tree[:10] + pack(">I", 0) + tree[14:]
    elif part == "name":
        names = names[:-2]
    elif part == "payload":
        data = data[:-1]
    else:
        version = 3
    assert not QtCore.qRegisterResourceData(version, tree, names, data)
    assert not QtCore.QFile.exists(":/eco-tests/broken")


@pytest.mark.parametrize("row_padding", [0, 1, 4, 8])
@pytest.mark.parametrize("width,height", [(1, 1), (2, 3), (4, 2), (7, 3), (13, 5)])
@pytest.mark.parametrize("as_address", [False, True])
def test_qimage_from_sip_buffer(width, height, row_padding, as_address):
    pixel = bytes((4, 30, 90, 255))
    stride = 4 * width + row_padding
    pixels = bytearray((pixel * width + bytes(row_padding)) * height)
    pointer = sip.voidptr(pixels)
    image = QtGui.QImage(int(pointer) if as_address else pointer,
                         width, height, stride, QtGui.QImage.Format_RGBA8888)
    image.owner = pixels
    del pixels, pointer
    gc.collect()
    offset = stride * (height - 1) + 4 * (width - 1)
    image.owner[offset:offset + 4] = bytes((70, 100, 120, 255))
    assert image.bytesPerLine() == stride
    assert image.pixelColor(width - 1, height - 1).getRgb() == (70, 100, 120, 255)


@pytest.mark.parametrize("size", [0, 1, 2, 9, 64, 128])
@pytest.mark.parametrize("writeable", [False, True])
def test_voidptr_buffer_view(size, writeable):
    data = bytearray(b"kestrel" * 32)
    pointer = sip.voidptr(data, size, writeable)
    view = memoryview(pointer)
    assert view.readonly is not writeable
    assert pointer.getsize() == size
    assert pointer.asstring() == bytes(data[:size])
    if size:
        data[size - 1] = 249
        assert view[size - 1] == 249
        assert int(pointer) == int(sip.voidptr(data))


@pytest.mark.parametrize("count", [1, 2, 4, 8, 25, 100])
@pytest.mark.parametrize("offset", [0, 2.5])
def test_polygon_writable_storage(count, offset):
    polygon = QtGui.QPolygonF()
    polygon.resize(count)
    coords = memoryview(polygon.data()).cast("B").cast("d")
    assert len(coords) == 2 * count
    coords[:] = array("d", (i + offset for i in range(2 * count)))
    assert polygon.point(-1) == (2 * count - 2 + offset, 2 * count - 1 + offset)
    polygon.setPoint(0, 17, 21)
    assert tuple(coords[:2]) == (17, 21)
    polygon.append(QtCore.QPointF(40, 50))
    assert polygon.at(count) == QtCore.QPointF(40, 50)
    assert len(coords) == 2 * count
    assert len(polygon) == count + 1


@pytest.mark.parametrize("translation", [(0, 0), (5, -2), (-2, 9), (100, 2), (0, -1)])
@pytest.mark.parametrize("scale", [(2, 4), (4, -2), (.25, .125), (-.125, -4)])
def test_transform_adjoint_and_scalar_multiplication(translation, scale):
    original = QtGui.QTransform().translate(*translation).scale(*scale)
    inverse = original.adjoint()
    inverse *= 1 / original.determinant()
    assert inverse == original.inverted()[0]
    assert inverse * original == QtGui.QTransform()


@pytest.mark.parametrize("endian", [">", "<"])
@pytest.mark.parametrize("scalar", ["d", "f"])
@pytest.mark.parametrize("rule", [QtCore.Qt.OddEvenFill, QtCore.Qt.WindingFill])
@pytest.mark.parametrize("variant", ["lines", "cubic", "truncated", "illegal-verb"])
def test_qt5_painter_path_stream(endian, scalar, rule, variant):
    elements = [(0, 1, 2), (1, 4, 5), (0, 6, 7), (1, 9, 8)]
    if variant == "cubic":
        elements[1:2] = [(2, 2, 3), (3, 3, 5), (3, 4, 5)]
    elif variant == "illegal-verb":
        elements[1] = (3, 4, 5)
    payload = pack(endian + "i", len(elements)) + b"".join(
        pack(endian + "i" + scalar * 2, *record) for record in elements
    ) + pack(endian + "ii", 0, rule)
    if variant == "truncated":
        payload = payload[:10]
    stream = QtCore.QDataStream(QtCore.QByteArray(payload))
    stream.setByteOrder(stream.BigEndian if endian == ">" else stream.LittleEndian)
    stream.setFloatingPointPrecision(stream.DoublePrecision if scalar == "d" else stream.SinglePrecision)
    path = QtGui.QPainterPath(QtCore.QPointF(15, 16))
    assert stream >> path is stream
    if variant in ("truncated", "illegal-verb"):
        assert stream.status() == (stream.ReadPastEnd if variant == "truncated" else stream.ReadCorruptData)
        assert path.currentPosition() == QtCore.QPointF(15, 16)
    else:
        assert stream.status() == stream.Ok
        assert path.fillRule() == rule
        assert path.elementCount() == len(elements)
        assert [(e.type, e.x, e.y) for e in map(path.elementAt, range(len(elements)))] == elements


@pytest.mark.parametrize("name", ["", "Regular", "Bold", "Condensed", "Book", "Oblique"])
def test_font_style_name_survives_copy_and_resolution(name):
    font = QtGui.QFont()
    font.setStyleName(name)
    other = QtGui.QFont("sans-serif")
    other.setStyleName("Alternate")
    assert font.styleName() == QtGui.QFont(font).styleName() == name
    assert font.resolve(other).styleName() == name


@pytest.mark.parametrize("location", ["PrefixPath", "BinariesPath", "LibrariesPath", "PluginsPath"])
def test_library_location_in_flat_and_scoped_enums(location):
    info = QtCore.QLibraryInfo
    value = getattr(info, location)
    assert value == getattr(info.LibraryLocation, location)
    path = info.location(value)
    if location == "PluginsPath":
        assert path == ""
    else:
        assert Path(path).is_dir()


def test_alias_library_version_and_legacy_sip():
    original = QtCore.QLibraryInfo.version().toString()
    compat.install(qtpy=False)
    try:
        import sip as legacy
        from PyQt5 import sip as qualified

        assert legacy is qualified is sip
        assert QtCore.QLibraryInfo.version().toString() == QtCore.qVersion()
    finally:
        compat.uninstall()
    assert "sip" not in sys.modules
    assert QtCore.QLibraryInfo.version().toString() == original


@pytest.mark.parametrize("value", [0, 1, 63, 128, 255, 256, -1])
@pytest.mark.parametrize("alpha", [0, 1, 128, 255])
def test_packed_channels_for_indexed_images(value, alpha):
    image = QtGui.QImage(1, 1, QtGui.QImage.Format_Indexed8)
    packed = QtGui.qRgba(value, value + 1, value + 2, alpha)
    assert QtGui.qRgb(value, value + 1, value + 2) == packed | 0xFF000000
    image.setColorTable([packed])
    image.setPixel(0, 0, 0)
    assert image.pixelColor(0, 0).getRgb() == (value & 255, (value + 1) & 255, (value + 2) & 255, alpha)


@pytest.mark.parametrize("old,new", [(1, 2), (2, 1), (1.25, 1.5), (2, 2)])
def test_screen_dpi_notifies_observers(old, new):
    def screen(dpr):
        return ScreenInfo((0, 0, 800, 600), (0, 0, 800, 580), dpr, 60, "Display")

    display = QtGui.QScreen(screen(old))
    physical, logical = [], []
    display.physicalDotsPerInchChanged.connect(physical.append)
    display.logicalDotsPerInchChanged.connect(logical.append)
    display._replace_info(screen(new))
    assert physical == logical == ([new * 96] if old != new else [])
    assert display.physicalDotsPerInch() == new * 96


@pytest.mark.parametrize("text,status", [
    ("-1,26", "Acceptable"), ("+2,4", "Acceptable"), ("1,23e1", "Intermediate"),
    ("1,234", "Invalid"), ("-", "Intermediate"), ("1.23", "Invalid"), (",4", "Acceptable"),
])
def test_double_validator_uses_explicit_decimal_separator(text, status):
    validator = QtGui.QDoubleValidator(-10, 10, 2)
    german = QtCore.QLocale("de_DE")
    changes = []
    validator.changed.connect(lambda: changes.append(validator.locale().name()))
    validator.setLocale(german)
    validator.setLocale(german)
    assert changes == ["de_DE"]
    assert validator.validate(text, len(text)) == (getattr(validator, status), text, len(text))


@pytest.mark.parametrize("class_", [QtWidgets.QWidget, QtWidgets.QToolBar])
def test_widget_action_storage_allows_subclass_dict(class_):
    class Custom(class_):
        def __init__(self):
            super().__init__()
            self._actions = {}
    with offscreen():
        widget = Custom()
        action = QtWidgets.QAction("Example", widget)
        widget.addAction(action)
        assert widget.actions() == [action]
        assert widget._actions == {}
        widget.removeAction(action)
        assert not widget.actions()


@pytest.mark.parametrize("scaled", [1, 2])
def test_nonvirtual_label_updates_do_not_enter_subclass(scaled):
    class Custom(QtWidgets.QLabel):
        def __init__(self):
            super().__init__("initial")
            self.updates = 0

        def update(self, *args):
            self.updates += 1
            super().update(*args)

    with offscreen(scaled) as app:
        widget = Custom()
        widget.show()
        widget.setText("changed")
        app.processEvents()
        assert widget.updates == 0
        widget.update()
        assert widget.updates == 1


@pytest.mark.parametrize("orientation", [QtCore.Qt.Horizontal, QtCore.Qt.Vertical])
@pytest.mark.parametrize("how", ["parent-argument", "reparent", "explicit-insert"])
def test_splitter_direct_children_and_handles(orientation, how):
    with offscreen() as app:
        split = QtWidgets.QSplitter(orientation)
        first = QtWidgets.QWidget(split)
        second = QtWidgets.QWidget(split if how == "parent-argument" else None)
        if how == "reparent":
            second.setParent(split)
        if how == "explicit-insert":
            split.insertWidget(0, second)
        assert split.count() == 2
        assert split.widget(0) is (second if how == "explicit-insert" else first)
        assert not split.handle(1).isWindow()
        split.resize(300, 240)
        split.show()
        app.processEvents()
        assert split.handle(1).isVisible()
        second.setParent(None)
        assert split.count() == 1


@pytest.mark.parametrize("kind", [QtCore.Qt.Widget, QtCore.Qt.Window])
@pytest.mark.parametrize("scale", [1, 2, 3])
def test_graphics_transform_and_window_lookup(kind, scale):
    parent = QtWidgets.QGraphicsWidget(wFlags=kind)
    a, b = QtWidgets.QGraphicsWidget(parent), QtWidgets.QGraphicsWidget(parent)
    a.setPos(3, 5)
    b.setScale(scale)
    transform, ok = a.itemTransform(b)
    assert ok
    assert transform.map(QtCore.QPointF()) == b.mapFromScene(a.scenePos())
    assert a.window() is (parent if kind == QtCore.Qt.Window else None)


@pytest.mark.parametrize("attribute,setter_name", [("scale", "setScale"), ("rotation", "setRotation"), ("opacity", "setOpacity")])
def test_graphics_subclass_can_shadow_callable_metadata(attribute, setter_name):
    class Item(QtWidgets.QGraphicsObject):
        pass

    setattr(Item, setter_name, lambda self, value: setattr(self, attribute, value))
    item = Item()
    getattr(item, setter_name)(.35)
    assert getattr(item, attribute) == .35
    assert item.setProperty(attribute, .7)
    assert item.property(attribute) == .7
    meta = item.metaObject()
    prop = meta.property(meta.indexOfProperty(attribute))
    assert prop.read(item) == .7
    assert prop.write(item, .6)
    assert item.property(attribute) == .6
    assert getattr(item, attribute) == .35


@pytest.mark.parametrize("consume", [False, True])
def test_graphics_scene_mouse_virtuals(consume):
    class Scene(QtWidgets.QGraphicsScene):
        def __init__(self):
            super().__init__()
            self.press = None

        def mousePressEvent(self, event):
            self.press = event.scenePos()
            if consume:
                event.accept()
            else:
                super().mousePressEvent(event)

    with offscreen() as app:
        scene = Scene()
        item = scene.addRect(0, 0, 100, 80)
        item.setFlag(item.ItemIsSelectable)
        view = QtWidgets.QGraphicsView(scene)
        view.resize(320, 240)
        view.show()
        app.processEvents()
        point = view.mapFromScene(QtCore.QPointF(40, 35))
        QTest.mouseClick(view.viewport(), pos=point)
        assert scene.press == view.mapToScene(point)
        assert item.isSelected() is not consume


@pytest.mark.parametrize("attached", [False, True])
def test_scene_falls_back_from_opengl_and_reads_null_context(attached, monkeypatch):
    monkeypatch.setenv("KESTRELUI_OPENGL", "0")
    with offscreen():
        view = QtWidgets.QGraphicsView()
        gl = QtWidgets.QOpenGLWidget(view if attached else None)
        assert not gl.isValid()
        assert gl.context() is None
        view.setViewport(gl)
        assert type(view.viewport()) is QtWidgets.QWidget


@pytest.mark.parametrize("change", ["removed", "kept", "added", "never-selectable"])
def test_unrelated_graphics_flags_do_not_enter_selection_override(change):
    class Item(QtWidgets.QGraphicsItem):
        def setSelected(self, selected):
            self.requests.append(selected)
            super().setSelected(selected)

    item = Item()
    item.requests = []
    if change in ("removed", "kept"):
        item.setFlag(item.ItemIsSelectable)
        item.setSelected(True)
    item.requests.clear()
    flags = item.ItemIsFocusable
    if change in ("kept", "added"):
        flags |= item.ItemIsSelectable
    item.setFlags(flags)
    assert item.requests == ([False] if change == "removed" else [])


@pytest.mark.parametrize("mode", [QtCore.Qt.AutoConnection, QtCore.Qt.DirectConnection, QtCore.Qt.QueuedConnection])
def test_signal_receiver_may_finish_construction_after_connect(mode):
    class Source(QtCore.QObject):
        sent = QtCore.Signal(int)

    class Receiver(QtCore.QObject):
        def __init__(self, source):
            self.values = []
            source.sent.connect(self.receive, mode)
            source.sent.emit(-1)
            super().__init__()

        def receive(self, value):
            self.values.append(value)

    with offscreen() as app:
        source = Source()
        receiver = Receiver(source)
        source.sent.emit(7)
        app.processEvents()
        assert receiver.values == [7]
        sip.delete(receiver)
        source.sent.emit(9)
        app.processEvents()
        assert receiver.values == [7]


def test_scroll_area_does_not_delegate_unset_internal_attributes():
    class Scroll(QtWidgets.QAbstractScrollArea):
        def __init__(self, parent):
            super().__init__(parent)
            self.delegate = parent

        def __getattr__(self, key):
            return getattr(self.delegate, key)

    with offscreen():
        parent = QtWidgets.QWidget()
        scroll = Scroll(parent)
        assert scroll.viewport().parentWidget() is scroll


@pytest.mark.parametrize("offset", [(0, 0), (3, 4), (5, 7)])
def test_enter_event_rounds_local_and_global_coordinates(offset):
    local = QtCore.QPointF(4.3, 8.8)
    global_point = local + QtCore.QPointF(*offset)
    event = QtGui.QEnterEvent(local, local, global_point)
    assert event.pos() == local.toPoint()
    assert event.globalPos() == global_point.toPoint()


def test_application_state_and_palette_change():
    assert QtCore.QCoreApplication.startingUp()
    with offscreen() as app:
        assert not app.startingUp()
        messages = []
        app.paletteChanged.connect(messages.append)
        palette = app.palette()
        color = QtGui.QColor("#204060")
        palette.setColor(QtGui.QPalette.Window, color)
        app.setPalette(palette)
        app.setPalette(palette)
        assert len(messages) == 1
        assert messages[0].color(QtGui.QPalette.Window) == color
    assert QtCore.QCoreApplication.startingUp()


@pytest.mark.parametrize("column", [0, 1, 2])
def test_tree_widget_font_size_and_span(column):
    with offscreen():
        tree = QtWidgets.QTreeWidget()
        tree.setColumnCount(3)
        row = QtWidgets.QTreeWidgetItem(tree)
        font = QtGui.QFont()
        font.setBold(True)
        row.setFont(column, font)
        row.setSizeHint(column, QtCore.QSize(25, 30))
        assert row.font(column).bold()
        row.font(column).setBold(False)
        assert row.font(column).bold()
        assert row.sizeHint(column) == QtCore.QSize(25, 30)
        row.setFirstColumnSpanned(True)
        assert row.isFirstColumnSpanned()


@pytest.mark.parametrize("position", [(5, 5), (12, 11), (20, 7)])
def test_painter_pixmap_fragment(position):
    src = QtGui.QPixmap(4, 4)
    src.fill(QtCore.Qt.red)
    target = QtGui.QImage(30, 30, QtGui.QImage.Format_ARGB32_Premultiplied)
    target.fill(QtCore.Qt.transparent)
    fragment = QtGui.QPainter.PixmapFragment.create(
        QtCore.QPointF(*position), QtCore.QRectF(0, 0, 4, 4), 2, 2, 90, .5
    )
    with QtGui.QPainter(target) as painter:
        painter.drawPixmapFragments([fragment], src)
    red, green, blue, alpha = target.pixelColor(*position).getRgb()
    assert (red, green, blue) == (255, 0, 0)
    assert 126 <= alpha <= 129


@pytest.mark.skipif(sys.version_info < (3, 12), reason="PEP 688 buffer support starts with Python 3.12")
@pytest.mark.parametrize("size", [0, 1, 3, 8])
def test_bytearray_exposes_writable_storage(size):
    data = QtCore.QByteArray(b"abc")
    data.resize(size)
    assert len(data) == size
    if size:
        view = memoryview(data)
        view[0] = ord("z")
        assert data[0] == b"z"


def test_spinbox_scoped_step_flag():
    flags = QtWidgets.QAbstractSpinBox.StepEnabledFlag
    assert flags.StepUpEnabled == QtWidgets.QAbstractSpinBox.StepUpEnabled


@pytest.mark.parametrize("mode", ["MaskInColor", "MaskOutColor"])
@pytest.mark.parametrize("dpr", [1, 1.5, 2])
def test_pixmap_mask_keeps_selected_pixels(mode, dpr):
    image = QtGui.QImage(3, 1, QtGui.QImage.Format_ARGB32)
    image.setPixelColor(0, 0, QtGui.QColor("black"))
    image.setPixelColor(1, 0, QtGui.QColor("white"))
    image.setPixelColor(2, 0, QtGui.QColor("transparent"))
    pixmap = QtGui.QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(dpr)
    mask = pixmap.createMaskFromColor(QtGui.QColor("black"), getattr(QtCore.Qt.MaskMode, mode))
    assert mask.depth() == 1
    assert mask.devicePixelRatio() == dpr
    pixmap.fill(QtCore.Qt.red)
    pixmap.setMask(mask)
    result = pixmap.toImage()
    assert result.devicePixelRatio() == dpr
    assert [result.pixelColor(i, 0).alpha() for i in range(3)] == (
        [0, 255, 255] if mode == "MaskInColor" else [255, 0, 0]
    )


@pytest.mark.parametrize("control", [QtWidgets.QSlider, QtWidgets.QScrollBar, QtWidgets.QSpinBox, QtWidgets.QDoubleSpinBox])
@pytest.mark.parametrize("name", ["value", b"value"])
def test_generated_forms_write_range_control_value(control, name):
    with offscreen():
        widget = control()
        requested = []
        widget.valueChanged.connect(requested.append)
        widget.setMaximum(1000)
        assert widget.setProperty(name, 128)
        assert widget.value() == widget.property(name) == 128
        assert b"value" not in widget.dynamicPropertyNames()
        assert requested == [128]


@pytest.mark.parametrize("fixed", [24, 48, 80])
@pytest.mark.parametrize("direction", ["row", "column"])
def test_graphics_grid_respects_child_minimum_with_zero_track_minimum(fixed, direction):
    grid = QtWidgets.QGraphicsGridLayout()
    first, second = QtWidgets.QGraphicsWidget(), QtWidgets.QGraphicsWidget()
    if direction == "column":
        first.setMinimumWidth(fixed)
        first.setMaximumWidth(fixed)
        grid.addItem(first, 0, 0)
        grid.addItem(second, 0, 1)
        grid.setColumnMinimumWidth(0, 0)
        grid.setColumnPreferredWidth(0, 0)
        grid.setColumnStretchFactor(1, 100)
        position = lambda item: item.geometry().x()
        extent = lambda item: item.geometry().width()
        spacing = grid.horizontalSpacing()
    else:
        first.setMinimumHeight(fixed)
        first.setMaximumHeight(fixed)
        grid.addItem(first, 0, 0)
        grid.addItem(second, 1, 0)
        grid.setRowMinimumHeight(0, 0)
        grid.setRowPreferredHeight(0, 0)
        grid.setRowStretchFactor(1, 100)
        position = lambda item: item.geometry().y()
        extent = lambda item: item.geometry().height()
        spacing = grid.verticalSpacing()
    grid.setGeometry(QtCore.QRectF(0, 0, 320, 240))
    assert extent(first) == fixed
    assert position(second) >= position(first) + fixed + spacing


@pytest.mark.parametrize("x,y,width,height", [
    (14.38273, 17.7213, 14.165, 14.165), (0, 127.35, 12.2, 13.43),
    (2.1, 4.1, .2, .3), (17.1, 50.5, 12.27, 13.54), (5.55, 20.25, 6.45, 3.12),
])
def test_contained_float_rect_keeps_exact_dimensions(x, y, width, height):
    bounds = QtCore.QRectF(0, 0, 48, 200)
    rect = QtCore.QRectF(x, y, width, height)
    assert rect.normalized() == rect
    assert bounds & rect == rect
    assert rect & bounds == rect



def test_graphics_view_retains_scene_during_pointer_leave_at_destruction():
    class View(QtWidgets.QGraphicsView):
        def leaveEvent(self, event):
            self.scene_at_leave = self.scene()

    with offscreen() as app:
        scene = QtWidgets.QGraphicsScene()
        view = View(scene)
        view.resize(250, 200)
        view.show()
        app.processEvents()
        QTest.mouseMove(view.viewport())
        sip.delete(view)
        assert view.scene_at_leave is scene



def test_deleted_graphics_object_window_query_reports_deletion():
    scene = QtWidgets.QGraphicsScene()
    item = QtWidgets.QGraphicsWidget()
    scene.addItem(item)
    assert item.window() is None
    scene.clear()
    with pytest.raises(RuntimeError, match="deleted"):
        item.window()
