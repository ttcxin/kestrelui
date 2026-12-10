"""Dependency-free regressions for the P15 application failures."""

from pathlib import Path
import os
import subprocess
import sys

import pytest

from kestrelui.core import QEvent, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, Qt, delete, isDeleted
from kestrelui.gui import QColor, QHelpEvent, QIcon, QPainter, QPicture, QPixmap, QPolygonF
from kestrelui.test import QSignalSpy, QTest, offscreen
from kestrelui.widgets import (
    QFrame, QGraphicsGridLayout, QGraphicsLinearLayout, QGraphicsView, QGraphicsScene,
    QGraphicsWidget, QGridLayout, QLabel, QLineEdit, QProgressBar, QProgressDialog,
    QPushButton, QScrollArea, QSizePolicy, QStackedLayout, QStackedWidget, QStyle, QToolTip,
    QVBoxLayout, QWidget,
)


@pytest.mark.parametrize("start_again", [False, True])
@pytest.mark.parametrize("parented", [False, True])
def test_live_qthread_does_not_prevent_process_exit(start_again, parented):
    root = Path(__file__).resolve().parents[2]
    script = """
from queue import Queue
from threading import Event
from kestrelui.core import QObject, QThread

class Worker(QThread):
    def run(self):
        started.set()
        if block:
            queue.get()

owner = QObject() if parented else None
started, queue = Event(), Queue()
block = not restart
worker = Worker(owner)
worker.start()
assert started.wait(2)
if restart:
    assert worker.wait(2000)
    started.clear()
    block = True
    worker.start()
    assert started.wait(2)
assert worker.isRunning()
"""
    result = subprocess.run(
        [sys.executable, "-c", f"restart={start_again}\nparented={parented}\n{script}"],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).parents[2] / "src")
             if "PYTHONPATH" not in os.environ else os.environ["PYTHONPATH"]},
        cwd=root, capture_output=True, text=True, timeout=6,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("visible", [False, True])
@pytest.mark.parametrize("layout_type", [QGridLayout, QVBoxLayout])
def test_progress_dialog_accepts_application_layout_with_nested_bars(dpr, visible, layout_type):
    with offscreen(dpr) as app:
        outer = QProgressDialog("Preparing", "Cancel", 0, 10)
        inner = QProgressDialog("Reading", "Cancel", 0, 5)
        assert outer.layout() is None
        if visible:
            outer.show()
        layout = layout_type(outer)
        assert outer.layout() is layout
        rows = QVBoxLayout()
        if layout_type is QGridLayout:
            layout.addLayout(rows, 0, 0)
        else:
            layout.addLayout(rows)
        bars = []
        for dialog in (outer, inner):
            panel = QFrame()
            group = QVBoxLayout(panel)
            label = dialog.findChild(QLabel)
            bar = dialog.findChild(QProgressBar)
            group.addWidget(label)
            group.addWidget(bar)
            rows.addWidget(panel)
            assert bar.parentWidget() is panel
            bars.append(bar)
        button = outer.findChild(QPushButton)
        if layout_type is QGridLayout:
            layout.addWidget(button, 1, 0)
        else:
            layout.addWidget(button)
        outer.setValue(4)
        inner.setValue(2)
        outer.show()
        app.processEvents()
        assert [bar.value() for bar in bars] == [4, 2]
        assert all(bar.isVisible() and bar.height() > 0 for bar in bars)
        canceled = QSignalSpy(outer.canceled)
        QTest.mouseClick(button)
        assert outer.wasCanceled() and len(canceled) == 1


@pytest.mark.parametrize("parented", [False, True])
@pytest.mark.parametrize("remove", ["reparent", "delete", "retain"])
def test_stacked_widget_subclass_gets_child_events_for_pages_only(parented, remove):
    class Stack(QStackedWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.page_events = []

        def childEvent(self, event):
            self.page_events.append((event.added(), event.child()))
            super().childEvent(event)

    with offscreen() as app:
        parent = QWidget() if parented else None
        stack = Stack(parent)
        assert isinstance(stack.layout(), QStackedLayout)
        page = QWidget()
        stack.addWidget(page)
        assert stack.currentWidget() is page
        if remove == "reparent":
            page.setParent(None)
        elif remove == "delete":
            delete(page)
        else:
            stack.removeWidget(page)
        assert stack.currentWidget() is None
        assert stack.page_events == ([(True, page)] if remove == "retain"
                                     else [(True, page), (False, page)])


@pytest.mark.parametrize("popup", [False, True])
@pytest.mark.parametrize("parented", [False, True])
@pytest.mark.parametrize("chain_length", [1, 2])
def test_focus_proxy_can_target_a_widget_in_another_window(popup, parented, chain_length):
    with offscreen() as app:
        host = QWidget()
        editor = QLineEdit(host)
        host.show()
        editor.setFocus()
        flags = Qt.Popup if popup else Qt.Window
        proxy = QWidget(host if parented else None, flags)
        intermediary = QWidget(proxy)
        if chain_length == 2:
            intermediary.setFocusProxy(editor)
            proxy.setFocusProxy(intermediary)
        else:
            proxy.setFocusProxy(editor)
        assert proxy.focusProxy() is (intermediary if chain_length == 2 else editor)
        assert proxy._focus_target() is editor
        if popup:
            proxy.show()
            app.processEvents()
            assert app.focusWidget() is editor
            proxy.hide()
        QTest.keyClicks(editor, "ready")
        assert editor.text() == "ready"
        with pytest.raises(ValueError, match="cycle"):
            editor.setFocusProxy(proxy)
        delete(editor)
        assert proxy._focus_target() is (intermediary if chain_length == 2 else proxy)


@pytest.mark.parametrize("coordinates", [QPoint, QPointF])
@pytest.mark.parametrize("variant", ["points", "sequence", "counted"])
@pytest.mark.parametrize("dpr", [1, 2])
def test_convex_polygon_overloads_record_filled_mesh_cells(coordinates, variant, dpr):
    recording = QPicture()
    quad = [coordinates(x, y) for x, y in [(0, 0), (8, 0), (7, 7), (1, 7)]]
    with QPainter(recording) as painter:
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#377fbd"))
        for index in range(8):
            if variant == "points":
                painter.drawConvexPolygon(*quad)
            elif variant == "sequence":
                painter.drawConvexPolygon(QPolygonF(quad))
            else:
                painter.drawConvexPolygon(quad + [coordinates(20, 20)], 4)
            painter.translate(9, 0)
    image = QPixmap(72 * dpr, 9 * dpr)
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        painter.drawPicture(0, 0, recording)
    pixels = image.toImage()
    for index in range(8):
        assert pixels.pixelColor((9 * index + 4) * dpr, 3 * dpr) == QColor("#377fbd")
        assert pixels.pixelColor((9 * index + 8) * dpr, 8 * dpr).alpha() == 0


def _layout(kind, axis):
    if kind == "grid":
        result = QGraphicsGridLayout()
    else:
        result = QGraphicsLinearLayout(Qt.Vertical if axis else Qt.Horizontal)
    result.setContentsMargins(0, 0, 0, 0)
    result.setSpacing(0)
    return result


def _append(layout, item, index, axis):
    if isinstance(layout, QGraphicsGridLayout):
        layout.addItem(item, index if axis else 0, index if not axis else 0)
    else:
        layout.addItem(item)


def _stretch(layout, item, index, axis, factor):
    if isinstance(layout, QGraphicsGridLayout):
        setter = layout.setRowStretchFactor if axis else layout.setColumnStretchFactor
        setter(index, factor)
    else:
        layout.setStretchFactor(item, factor)


def _sized_item(preferred, maximum=10000):
    item = QGraphicsWidget()
    item.setMinimumSize(10, 10)
    item.setPreferredSize(preferred, preferred)
    item.setMaximumSize(maximum, maximum)
    return item


@pytest.mark.parametrize("outer_kind", ["grid", "linear"])
@pytest.mark.parametrize("inner_kind", ["grid", "linear"])
@pytest.mark.parametrize("axis", [0, 1], ids=["horizontal", "vertical"])
@pytest.mark.parametrize("scenario, expected", [
    ("default", (40, 260, 130, 130)),
    ("stretch", (100, 200, 100, 100)),
    ("fixed", (220, 80, 40, 40)),
    ("capped", (40, 260, 160, 100)),
    ("same-hint", (80, 220, 110, 110)),
])
def test_nested_graphics_layout_distributes_space(outer_kind, inner_kind, axis, scenario, expected):
    host = QGraphicsWidget()
    outer, inner = _layout(outer_kind, axis), _layout(inner_kind, axis)
    host.setLayout(outer)
    first = _sized_item(40)
    second = _sized_item(40, 100 if scenario == "capped" else 10000)
    sibling = _sized_item(80 if scenario == "same-hint" else 40)
    for layout, items in ((inner, (first, second)), (outer, (sibling, inner))):
        for index, item in enumerate(items):
            _append(layout, item, index, axis)
    if scenario == "stretch":
        _stretch(outer, sibling, 0, axis, 1)
        _stretch(outer, inner, 1, axis, 2)
    elif scenario == "fixed":
        inner.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    host.setGeometry(QRectF(0, 0, 300, 300))
    dimension = QRectF.height if axis else QRectF.width
    assert [dimension(item.geometry()) for item in (sibling, inner, first, second)] == pytest.approx(expected)
    start = QRectF.y if axis else QRectF.x
    assert start(inner.geometry()) == pytest.approx(expected[0])
    assert start(second.geometry()) == pytest.approx(sum(expected[::2]))


@pytest.mark.parametrize("axis", [0, 1])
@pytest.mark.parametrize("user, resolved", [
    ((-1, -1, 0), (0, 0, 0)),
    ((-1, -1, 10), (10, 10, 10)),
    ((110, -1, -1), (110, 110, 110)),
    ((110, -1, 10), (10, 10, 10)),
    ((-1, 8, -1), (8, 8, 90)),
    ((-1, 120, -1), (20, 120, 120)),
    ((15, 8, 10), (10, 10, 10)),
])
def test_explicit_graphics_size_hint_takes_precedence(axis, user, resolved):
    class HintedWidget(QGraphicsWidget):
        def sizeHint(self, which, constraint=QSizeF()):
            value = (20, 50, 90)[int(which)]
            return QSizeF(value, value)

    widget = HintedWidget()
    other = (20, 50, 90)
    for setter, value in zip((widget.setMinimumSize, widget.setPreferredSize, widget.setMaximumSize), user):
        setter(*((-1, value) if axis else (value, -1)))
    assert [tuple((hint.width(), hint.height())) for hint in
            (widget.minimumSize(), widget.preferredSize(), widget.maximumSize())] == [
        (unset, set_) if axis else (set_, unset) for set_, unset in zip(resolved, other)
    ]


@pytest.mark.parametrize("axis", [0, 1])
@pytest.mark.parametrize("track_preference", [0, 25, 50, 90])
@pytest.mark.parametrize("outer_kind", ["grid", "linear"])
def test_nested_grid_preserves_plot_hint_and_collapses_hidden_title(axis, track_preference, outer_kind):
    class Title(QGraphicsWidget):
        def sizeHint(self, which, constraint=QSizeF()):
            value = (28, 28, 1000)[int(which)]
            return QSizeF(value, value)

    host = QGraphicsWidget()
    outer, inner = _layout(outer_kind, axis), _layout("grid", axis)
    host.setLayout(outer)
    title = Title()
    title.setMaximumSize(0, 0)
    plot = _sized_item(50)
    _append(inner, title, 0, axis)
    _append(inner, plot, 1, axis)
    if axis:
        inner.setRowFixedHeight(0, 0)
        inner.setRowPreferredHeight(1, track_preference)
    else:
        inner.setColumnFixedWidth(0, 0)
        inner.setColumnPreferredWidth(1, track_preference)
    _append(outer, inner, 0, axis)
    host.resize(240, 240)
    assert title.size().isEmpty()
    dimension = QSizeF.height if axis else QSizeF.width
    assert dimension(plot.size()) == 240
    assert dimension(inner.preferredSize()) == max(50, track_preference)


@pytest.mark.parametrize("icon_extent", [8, 12, 16])
@pytest.mark.parametrize("requested", [16, 24])
@pytest.mark.parametrize("dpr", [1.5, 2., 3.])
def test_low_density_icon_does_not_lose_logical_size(icon_extent, requested, dpr):
    source = QPixmap(icon_extent, icon_extent)
    source.fill(Qt.black)
    icon = QIcon(source)
    frame = QPixmap(int(32 * dpr), int(32 * dpr))
    frame.setDevicePixelRatio(dpr)
    frame.fill(Qt.transparent)
    source_variant = icon.pixmap(QSize(requested, requested), devicePixelRatio=dpr)
    assert source_variant.devicePixelRatio() == 1
    with QPainter(frame) as painter:
        icon.paint(painter, QRect(0, 0, 32, 32))
        assert not painter.testRenderHint(QPainter.SmoothPixmapTransform)
    image = frame.toImage()
    assert image.pixelColor(round((16 - icon_extent / 2 + 1) * dpr), round(16 * dpr)).alpha() == 255


@pytest.mark.parametrize("glyph", [QStyle.SP_ArrowUp, QStyle.SP_ArrowDown, QStyle.SP_ArrowLeft, QStyle.SP_ArrowRight])
@pytest.mark.parametrize("dpr", [1, 2, 3])
def test_standard_icon_created_without_widget_rasterizes_at_destination_dpr(glyph, dpr):
    with offscreen(dpr) as app:
        host = QWidget()
        host.show()
        style = app.style()
        icon = style.standardIcon(glyph)
        native = style.standardPixmap(glyph, None, host)
        pixels = icon.pixmap(QSize(16, 16), devicePixelRatio=dpr)
        assert pixels.size() == QSize(16*dpr, 16*dpr)
        assert pixels.devicePixelRatio() == dpr
        assert bytes(pixels.toImage().constBits()) == bytes(native.toImage().constBits())


@pytest.mark.parametrize("initial_scene", [False, True])
@pytest.mark.parametrize("install_replacement", [False, True])
def test_graphics_view_does_not_dispatch_set_scene_to_incomplete_subclass(initial_scene, install_replacement):
    class View(QGraphicsView):
        def __init__(self, scene):
            super().__init__(scene=scene)
            self.changes = []

        def setScene(self, scene):
            self.changes.append(scene)
            super().setScene(scene)

    with offscreen():
        original = QGraphicsScene() if initial_scene else None
        view = View(original)
        assert view.scene() is original
        replacement = QGraphicsScene() if install_replacement else None
        if install_replacement:
            view.setScene(replacement)
            assert view.scene() is replacement
        delete(view)
        assert isDeleted(view)
        assert view.changes == ([replacement] if install_replacement else [])
        assert original is None or original.views() == []
        assert replacement is None or replacement.views() == []


@pytest.mark.parametrize("axis", [0, 1])
@pytest.mark.parametrize("fixed_width", [12, 20, 32])
def test_spanning_graphics_item_allocates_room_to_flexible_tracks(axis, fixed_width):
    layout = _layout("grid", axis)
    label = _sized_item(fixed_width, fixed_width)
    label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    panels = [_sized_item(40), _sized_item(40)]
    for panel in panels:
        panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    for index, item in enumerate((label, *panels)):
        _append(layout, item, index, axis)
    title = _sized_item(500)
    title.setMinimumSize(500, 500)
    if axis:
        layout.addItem(title, 0, 1, 3, 1)
    else:
        layout.addItem(title, 1, 0, 1, 3)
    layout.setGeometry(QRectF(0, 0, 500, 500))
    size = QRectF.height if axis else QRectF.width
    start = QRectF.y if axis else QRectF.x
    half = (500 - fixed_width) / 2
    assert [size(item.geometry()) for item in (label, *panels, title)] == [fixed_width, half, half, 500]
    assert [start(item.geometry()) for item in panels] == [fixed_width, fixed_width + half]


@pytest.mark.parametrize("axis", [0, 1])
@pytest.mark.parametrize("size", [50, 80])
def test_linear_cross_axis_uses_largest_child_maximum(axis, size):
    layout = _layout("linear", axis)
    fixed = _sized_item(20)
    fixed.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    flexible = _sized_item(40, 80)
    layout.addItem(fixed)
    layout.addItem(flexible)
    cross = QRectF.width if axis else QRectF.height
    layout.setGeometry(QRectF(0, 0, size if axis else 150, 150 if axis else size))
    assert [cross(item.geometry()) for item in (layout, fixed, flexible)] == [size, 20, size]


@pytest.mark.parametrize("shadow", ["property", "attribute"])
@pytest.mark.parametrize("dpr", [1, 2])
def test_scene_tooltips_use_view_scene_even_if_subclass_exposes_it_as_data(shadow, dpr):
    class PropertyView(QGraphicsView):
        @property
        def scene(self):
            return self._scene_value

    with offscreen(dpr) as app:
        scene = QGraphicsScene(0, 0, 200, 100)
        view = PropertyView(scene) if shadow == "property" else QGraphicsView(scene)
        if shadow == "property":
            view._scene_value = scene
        else:
            view.scene = scene
        item = scene.addRect(30, 20, 40, 40)
        item.setToolTip("Scene item")
        view.resize(240, 140)
        view.show()
        app.processEvents()
        viewport = view.viewport()
        pos = view.mapFromScene(QPointF(50, 40))
        event = QHelpEvent(QEvent.ToolTip, pos, viewport.mapToGlobal(pos))
        assert app.sendEvent(viewport, event)
        assert QToolTip.text() == "Scene item"
        QToolTip.hideText()
        delete(scene)
        assert QGraphicsView.scene(view) is None


@pytest.mark.parametrize("available, expected", [
    (QSize(30, 20), QSize(50, 30)),
    (QSize(150, 70), QSize(150, 70)),
    (QSize(500, 800), QSize(200, 100)),
])
def test_scroll_content_measures_minimum_and_maximum_together(available, expected):
    class Content(QWidget):
        def sizeHint(self):
            self.preferred_queries += 1
            return QSize(110, 55)

        def minimumSizeHint(self):
            self.minimum_queries += 1
            return QSize(50, 30)

    with offscreen():
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = Content()
        content.preferred_queries = content.minimum_queries = 0
        content.setMaximumSize(200, 100)
        scroll.setWidget(content)
        content.preferred_queries = content.minimum_queries = 0
        assert scroll._desired_content_size(available) == expected
        assert content.preferred_queries == content.minimum_queries == 2
