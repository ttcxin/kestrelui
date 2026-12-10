"""KestrelUI regressions reproduced by third-party callers without importing them."""

from array import array as packed
from itertools import product
import sys

import pytest

from kestrelui import compat, sip
from kestrelui.core import (
    QLineF, QMetaObject, QObject, QPointF, QRectF, QSize, QSizeF, QTimer, Qt, Signal,
)
from kestrelui.gui import (
    QBrush, QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QImage, QPainter, QPainterPath,
    QPen, QPixmap, QPolygon, QPolygonF, QWindow,
)
from kestrelui.test import QSignalSpy, QTest, offscreen
from kestrelui.widgets import (
    QAbstractSpinBox, QComboBox, QFileDialog, QGraphicsGridLayout, QGraphicsLinearLayout, QGraphicsRectItem,
    QGraphicsScene, QGraphicsWidget, QLabel, QListWidget, QSlider, QSplitter,
    QTreeWidget, QTreeWidgetItem, QWidget,
)


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("bounds", [(0, 25), (-50, 25), (100, 160), (150, 150)])
def test_widget_geometry_does_not_use_subclass_value_bounds(dpr, bounds):
    class BoundedWidget(QWidget):
        def __init__(self):
            self._minimum, self._maximum = bounds
            super().__init__()

    with offscreen(dpr):
        widget = BoundedWidget()
        widget.setMinimumSize(60, 36)
        widget.setMaximumSize(160, 90)
        widget.resize(40, 100)
        widget.show()
        assert widget.size() == QSize(60, 90)
        assert (widget._minimum, widget._maximum) == bounds


@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("bounds", [(0, 20), (-20, -10), (-10, 10), (99, 100)])
def test_slider_keeps_base_values_separate_from_python_state(orientation, bounds):
    class LocalStateSlider(QSlider):
        def __init__(self):
            super().__init__(orientation)
            self._value = "value displayed separately"
            self._position = ["left", "right"]

    with offscreen():
        slider = LocalStateSlider()
        slider.setRange(*bounds)
        slider.setValue(bounds[0])
        slider.show()
        slider.setFocus()
        key = Qt.Key_Right if orientation == Qt.Horizontal else Qt.Key_Up
        QTest.keyClick(slider, key)
        assert slider.value() == bounds[0] + 1
        assert slider._value == "value displayed separately"
        assert slider._position == ["left", "right"]


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("start,step", [(0, 1), (2**40, 3), (-2**32, 8), (10, 100), (-2, 3)])
def test_abstract_spinbox_builds_without_calling_virtual_style_early(dpr, start, step):
    class Counter(QAbstractSpinBox):
        def __init__(self):
            super().__init__()
            self.counter = start
            self.lineEdit().setText(str(start))

        def _interpret(self, contents):
            return int(contents)

        def stepEnabled(self):
            assert isinstance(self.counter, int)
            return self.StepUpEnabled | self.StepDownEnabled

        def stepBy(self, amount):
            self.counter += step * amount
            self.lineEdit().setText(str(self.counter))

    with offscreen(dpr):
        spin = Counter()
        spin.show()
        spin.lineEdit().setFocus()
        QTest.keyClick(spin.lineEdit(), Qt.Key_Up)
        QTest.keyClick(spin.lineEdit(), Qt.Key_Return)
        assert spin.text() == str(start + step)


@pytest.mark.parametrize("count", [1, 2, 8, 16, 30])
@pytest.mark.parametrize("editable", [False, True])
def test_combo_item_model_reflects_row_edits_and_removals(count, editable):
    with offscreen():
        combo = QComboBox()
        combo.setEditable(editable)
        model = combo.model()
        inserted, removed = QSignalSpy(model.rowsInserted), QSignalSpy(model.rowsRemoved)
        combo.addItems([f"Entry {i}" for i in range(count)])
        assert len(inserted) == 1
        assert (model.rowCount(), model.columnCount()) == (count, 1)
        last = model.index(count - 1, 0)
        combo.setCurrentIndex(count - 1)
        assert model.setData(last, "edited", Qt.EditRole)
        assert combo.currentText() == "edited"
        assert model.removeRows(0, count)
        assert len(removed) == 1
        assert combo.count() == 0 and combo.currentIndex() == -1


@pytest.mark.parametrize("index", [0, 1, 2, 3, 4, 5])
def test_combo_model_items_follow_rows_and_allow_disabling(index):
    with offscreen():
        combo = QComboBox()
        combo.addItems([str(n) for n in range(6)])
        item = combo.model().item(index)
        combo.insertItem(0, "new")
        assert item.index().row() == index + 1
        item.setToolTip("Unavailable")
        item.setEnabled(False)
        assert combo.itemData(index + 1, Qt.ToolTipRole) == "Unavailable"
        assert not combo.model().flags(item.index()) & Qt.ItemIsEnabled
        combo.setCurrentIndex(index + 1)
        assert combo.currentIndex() != index + 1 or index == 0


@pytest.mark.skipif(sys.version_info < (3, 12), reason="Python-defined buffer protocol")
@pytest.mark.parametrize("kind,num_fields", [
    (QPointF, 2), (QLineF, 4), (QRectF, 4), (QPainter.PixmapFragment, 10),
])
@pytest.mark.parametrize("count", [0, 1, 2, 7, 16])
def test_sip_arrays_have_owned_writable_primitive_storage(kind, num_fields, count):
    primitives = sip.array(kind, count)
    with memoryview(primitives) as view:
        assert view.nbytes == count * num_fields * 8
        view[:] = packed("d", range(1, count * num_fields + 1))
    assert len(primitives) == count
    assert len(primitives[::2]) == (count + 1) // 2
    if count:
        assert primitives[-1] == kind(*range((count - 1) * num_fields + 1, count * num_fields + 1))
        assert len(memoryview(sip.voidptr(primitives))) == count * num_fields * 8


@pytest.mark.parametrize("width,height", [(1, 1), (3, 2), (8, 3), (31, 4)])
@pytest.mark.parametrize("format", [QImage.Format_RGBA8888, QImage.Format_RGB888, QImage.Format_Grayscale8])
def test_image_bits_size_matches_owned_buffer(width, height, format):
    image = QImage(width, height, format)
    image.fill(Qt.black)
    bits = image.bits()
    bits.setsize(height * image.bytesPerLine())
    view = memoryview(bits)
    view[0] = 45
    assert image.constBits()[0] == 45
    with pytest.raises(ValueError):
        bits.setsize(view.nbytes + 1)


@pytest.mark.parametrize("kind", [QPen, QBrush, QPainterPath])
@pytest.mark.parametrize("token", [0, 5, "cache", object()])
def test_python_value_attributes_do_not_change_copy_or_value_comparison(kind, token):
    value = kind()
    value.cache_token = token
    copied = kind(value)
    assert copied == value
    assert not hasattr(copied, "cache_token")
    assert value.cache_token is token


@pytest.mark.parametrize("endpoint", [QPointF(20, 0), QPointF(30, 15), QPointF(-12, 35)])
@pytest.mark.parametrize("kind", ["line", "quadratic", "cubic", "closed"])
def test_reverse_path_traces_the_same_contour(endpoint, kind):
    path = QPainterPath(QPointF(0, 0))
    if kind == "quadratic":
        path.quadTo(QPointF(5, 8), endpoint)
    elif kind == "cubic":
        path.cubicTo(QPointF(5, 8), QPointF(10, 18), endpoint)
    else:
        path.lineTo(endpoint)
        if kind == "closed":
            path.lineTo(QPointF(1, 7))
            path.closeSubpath()
    path.setFillRule(Qt.WindingFill)
    reverse = path.toReversed()
    assert reverse.fillRule() == path.fillRule()
    assert reverse.length() == pytest.approx(path.length(), abs=.25)
    assert reverse.boundingRect().getRect() == pytest.approx(path.boundingRect().getRect())
    if kind != "closed":
        assert reverse.pointAtPercent(0) == endpoint
        assert reverse.currentPosition() == QPointF()


@pytest.mark.parametrize("policy", list(range(1, 6)))
def test_rounding_policy_is_accessible_before_application_creation(policy):
    original = QGuiApplication.highDpiScaleFactorRoundingPolicy()
    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(policy)
        requested = Qt.HighDpiScaleFactorRoundingPolicy(policy)
        assert QGuiApplication.highDpiScaleFactorRoundingPolicy() is requested
        assert getattr(Qt, requested.name) is requested
    finally:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(original)


@pytest.mark.parametrize("before_show", [False, True])
@pytest.mark.parametrize("kind", [QWidget, QWindow])
@pytest.mark.parametrize("explicit", [False, True])
def test_application_icon_is_the_window_default(before_show, kind, explicit):
    with offscreen():
        window = kind()
        setter = window.setWindowIcon if kind is QWidget else window.setIcon
        get = window.windowIcon if kind is QWidget else window.icon
        small, large = QIcon(QPixmap(10, 10)), QIcon(QPixmap(24, 24))
        if explicit:
            setter(small)
        if not before_show:
            window.show()
        QGuiApplication.setWindowIcon(large)
        assert get().availableSizes() == [QSize(10, 10) if explicit else QSize(24, 24)]
        assert QGuiApplication.windowIcon().availableSizes() == [QSize(24, 24)]
        setter(QIcon())
        assert get().availableSizes() == [QSize(24, 24)]
        window.close()


@pytest.mark.parametrize("timer_type", [Qt.CoarseTimer, Qt.PreciseTimer, Qt.VeryCoarseTimer])
@pytest.mark.parametrize("interval", [0, 10, 100, 1000])
def test_timer_accepts_qobject_property_keywords(timer_type, interval):
    receiver = QObject()
    timer = QTimer(receiver, interval=interval, timerType=timer_type, singleShot=True)
    assert timer.parent() is receiver
    assert timer.timerType() == timer_type
    assert timer.interval() == interval
    assert timer.isSingleShot()


@pytest.mark.parametrize("extent,depth", tuple(product([20, 40, 83], [1, 2, 3, 4])))
def test_graphics_layout_reuses_nested_hints_and_invalidates_on_changes(extent, depth):
    class MeasuredItem(QGraphicsWidget):
        calls = 0

        def sizeHint(self, which, constraint=None):
            self.calls += 1
            return super().sizeHint(which, constraint)

    with offscreen():
        nested = leaf = MeasuredItem()
        leaf_minimum = leaf.minimumSize()
        calls = leaf.calls
        assert leaf.minimumSize() == leaf_minimum
        assert leaf.calls == calls
        for _ in range(depth):
            parent = QGraphicsWidget()
            layout = QGraphicsGridLayout(parent)
            layout.addItem(nested, 0, 0)
            nested = parent
        minimum = nested.minimumSize()
        preferred = nested.preferredSize()
        measurements = leaf.calls
        for _ in range(3):
            assert nested.minimumSize() == minimum
            assert nested.preferredSize() == preferred
        assert leaf.calls == measurements
        leaf.setMinimumSize(preferred.width() + extent, preferred.height() + extent)
        assert nested.minimumSize() == QSizeF(preferred.width() + extent, preferred.height() + extent)


@pytest.mark.parametrize("letter", ["a", "b", "é", "東", "л", "π"])
@pytest.mark.parametrize("flags", [Qt.MatchStartsWith, Qt.MatchEndsWith])
def test_list_item_search_respects_model_match_flags(letter, flags):
    with offscreen():
        widget = QListWidget()
        widget.addItems([letter + " middle", "middle " + letter, "other"])
        item, = widget.findItems(letter, flags)
        assert item is widget.item(0 if flags == Qt.MatchStartsWith else 1)


@pytest.mark.parametrize("column", [0, 1, 2])
@pytest.mark.parametrize("role", ["foreground", "background"])
def test_tree_cell_brushes_and_content_resize(column, role):
    with offscreen():
        tree = QTreeWidget()
        tree.setColumnCount(3)
        item = QTreeWidgetItem(tree, ["Results over a very long observation period"] * 3)
        brush = QBrush(QColor("red"))
        getattr(item, "set" + role.title())(column, brush)
        assert getattr(item, role)(column) == brush
        tree.setColumnWidth(column, 35)
        tree.resizeColumnToContents(column)
        assert tree.columnWidth(column) > 100


@pytest.mark.parametrize("widget_type", [QWidget, QSplitter])
@pytest.mark.parametrize("dpr", [1, 2])
def test_widget_style_lookup_works_with_shadowed_style_attribute(widget_type, dpr):
    class DrawingWidget(widget_type):
        def __init__(self):
            super().__init__()
            self.style = {"series": "orange"}

    with offscreen(dpr):
        widget = DrawingWidget()
        if widget_type is QSplitter:
            widget._stretch = (1, 2)
            widget.addWidget(QLabel("A"))
            widget.addWidget(QLabel("B"))
        widget.resize(180, 80)
        widget.show()
        assert not widget.grab().isNull()
        assert widget.style == {"series": "orange"}


@pytest.mark.parametrize("x,y", [(1, 1), (-15, 2), (-2, -3), (.25, 7.5)])
def test_graphics_move_by_preserves_parent_coordinate_offsets(x, y):
    parent = QGraphicsRectItem()
    parent.setPos(40, 50)
    item = QGraphicsRectItem(parent)
    item.setPos(10, 20)
    item.moveBy(x, y)
    assert item.pos() == QPointF(10 + x, 20 + y)
    assert item.scenePos() == QPointF(50 + x, 70 + y)


@pytest.mark.parametrize("button", ["LookIn", "FileName", "FileType", "Accept", "Reject"])
def test_file_dialog_label_enum_has_flat_pyqt5_access(button):
    assert getattr(QFileDialog, button) is getattr(QFileDialog.DialogLabel, button)


@pytest.mark.parametrize("kind", [QPolygon, QPolygonF])
@pytest.mark.parametrize("length", [0, 1, 4, 9])
def test_polygon_concatenation_preserves_type_and_operands(kind, length):
    left = kind([(1, 2)] * length)
    right = kind([(3, 4), (5, 6)])
    joined = left + right
    assert type(joined) is kind
    assert len(joined) == length + 2
    assert joined[:length] == left
    assert joined[length:] == right


def test_font_database_smooth_scaling_matches_vector_face():
    family = QFontDatabase.systemFont(QFontDatabase.GeneralFont).family()
    assert QFontDatabase.isSmoothlyScalable(family) == QFontDatabase.isScalable(family)


def test_metaobject_exposes_signal_connection_type():
    class Source(QObject):
        changed = Signal()

    source = Source()
    connection = source.changed.connect(lambda: None)
    assert isinstance(connection, QMetaObject.Connection)


@pytest.mark.skipif(sys.version_info < (3, 12), reason="Python-defined buffer protocol")
def test_compat_alias_advertises_primitive_array_support():
    import kestrelui.QtCore as native

    compat.install(qtpy=False)
    try:
        from PyQt5 import QtCore

        assert QtCore.PYQT_VERSION >= 0x050F07
    finally:
        compat.uninstall()
    assert native.PYQT_VERSION == native.QT_VERSION


def test_widget_destroy_releases_native_window_without_deleting_object():
    with offscreen() as app:
        widget = QWidget()
        original = widget.winId()
        widget.destroy()
        assert original not in app._windows
        widget.show()
        assert widget.isVisible()
        assert widget.winId() in app._windows


def test_image_conversion_enum_preserves_color_and_alpha():
    source = QImage(2, 2, QImage.Format_RGBA8888)
    color = QColor(120, 140, 160, 190)
    source.fill(color)
    flags = Qt.ImageConversionFlags(Qt.NoFormatConversion | Qt.NoOpaqueDetection)
    assert int(flags) == 0x300
    result = QPixmap.fromImage(source, flags).toImage()
    assert result.format() == source.format()
    assert result.pixelColor(0, 0) == color


@pytest.mark.parametrize("origin", [QPointF(), QPointF(10, -9), QPointF(-71, 23)])
@pytest.mark.parametrize("text", ["aß", "אב", "ffi", "x́"])
def test_path_text_appends_glyph_outlines_at_the_requested_baseline(origin, text):
    font = QFont()
    font.setPixelSize(24)
    baseline = QPainterPath()
    baseline.addText(0, 0, font, text)
    placed = QPainterPath()
    placed.addText(origin, font, text)
    assert not baseline.isEmpty()
    rect = baseline.boundingRect()
    assert rect.y() < 0
    assert placed.boundingRect().getRect() == pytest.approx(rect.translated(origin).getRect())


@pytest.mark.parametrize("dx,dy", [(0, 0), (3, 5), (-9, -1), (.25, 2)])
def test_item_mapping_cancels_singular_transform_on_common_ancestor(dx, dy):
    root = QGraphicsRectItem()
    root.setScale(0)
    first = QGraphicsRectItem(root)
    second = QGraphicsRectItem(root)
    first.setPos(11, 23)
    second.setPos(2, 8)
    point = QPointF(dx, dy)
    matrix, ok = first.itemTransform(second)
    assert ok
    assert matrix.map(point) == QPointF(dx + 9, dy + 15)
    assert first.mapToItem(second, point) == matrix.map(point)


@pytest.mark.parametrize("depth", [1, 2, 4])
def test_graphics_ancestor_can_filter_descendant_events(depth):
    from kestrelui.core import QEvent

    class Filter(QGraphicsRectItem):
        def sceneEventFilter(self, watched, event):
            seen.append((watched, event))
            return True

    with offscreen():
        scene = QGraphicsScene()
        owner = Filter()
        child = owner
        for _ in range(depth):
            child = QGraphicsRectItem(child)
        scene.addItem(owner)
        seen = []
        event = QEvent(QEvent.User)
        owner.setFiltersChildEvents(True)
        assert owner.filtersChildEvents()
        assert scene.sendEvent(child, event)
        assert seen == [(child, event)]
        owner.setFiltersChildEvents(False)
        assert not scene.sendEvent(child, event)


@pytest.mark.parametrize("size", [QSizeF(64, 80), QSizeF(360, 300), QSizeF(640, 480)])
@pytest.mark.parametrize("layout_type", [QGraphicsGridLayout, QGraphicsLinearLayout])
def test_empty_graphics_layout_preserves_geometry_allocated_before_first_item(size, layout_type):
    with offscreen():
        host = QGraphicsWidget()
        layout = layout_type(host)
        host.resize(size)
        assert host.size() == size
        child = QGraphicsWidget()
        if layout_type is QGraphicsGridLayout:
            layout.addItem(child, 0, 0)
        else:
            layout.addItem(child)
        layout.activate()
        assert child.size() == size


@pytest.mark.parametrize("insert", ["one", "many"])
def test_combo_bulk_and_single_add_use_base_insert_overloads(insert):
    class RestrictedCombo(QComboBox):
        _items = {"application-owned": "state"}

        def insertItem(self, *args):
            raise RuntimeError("external inserts are forbidden")

        def insertItems(self, *args):
            raise RuntimeError("external inserts are forbidden")

    with offscreen():
        combo = RestrictedCombo()
        if insert == "one":
            combo.addItem("one")
        else:
            combo.addItems(["one", "two"])
        assert combo.itemText(0) == "one"
        expected = 1 if insert == "one" else 2
        assert combo.count() == expected
        assert combo._items == {"application-owned": "state"}
