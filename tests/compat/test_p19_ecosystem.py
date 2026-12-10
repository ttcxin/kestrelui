"""Regressions from Qt-based scientific applications, using only KestrelUI."""

from threading import Event

import pytest

from kestrelui import compat
from kestrelui.QtCore import QAbstractListModel, QByteArray, QDir, QEventLoop, QModelIndex, QSize, Qt, QThread, QTimer
from kestrelui.QtGui import QImage, QImageReader, QPixmap
from kestrelui.QtSvg import QSvgRenderer
from kestrelui.QtWidgets import QDockWidget, QLabel, QListView, QMainWindow, QMenu, QPushButton, QSplitter, QVBoxLayout, QWidget
from kestrelui.test import QTest, offscreen


def test_legacy_gl_module_probe_keeps_modern_gl_imports():
    compat.install(qtpy=False)
    try:
        from PyQt5 import QtOpenGL
        from PyQt5.QtWidgets import QOpenGLWidget
        from kestrelui import QtOpenGL as native
        from kestrelui.QtWidgets import QOpenGLWidget as Widget

        assert QtOpenGL is native
        assert QOpenGLWidget is Widget
    finally:
        compat.uninstall()


PRIORITIES = [
    "IdlePriority", "LowestPriority", "LowPriority", "NormalPriority",
    "HighPriority", "HighestPriority", "TimeCriticalPriority", "InheritPriority",
]


@pytest.mark.parametrize("value,name", list(enumerate(PRIORITIES)))
@pytest.mark.parametrize("keyword", [False, True])
def test_thread_priority_flat_enum_and_start_argument(value, name, keyword):
    member = getattr(QThread.Priority, name)
    assert int(member) == value and getattr(QThread, name) is member
    release = Event()
    worker = QThread.create(release.wait, 2)
    try:
        if keyword:
            worker.start(priority=member)
        else:
            worker.start(value)
        assert worker.priority() is member
        worker.start(QThread.HighPriority)
        assert worker.priority() is member
    finally:
        release.set()
        assert worker.wait(2000)
    assert worker.priority() is QThread.InheritPriority


@pytest.mark.parametrize("levels", [0, 1, 2, 3])
@pytest.mark.parametrize("manual_pump", [False, True])
def test_event_loop_level_counts_exec_only(levels, manual_pump):
    with offscreen() as app:
        thread = app.thread()
        observed = []

        def collect():
            if manual_pump:
                QTimer.singleShot(0, lambda: observed.append(thread.loopLevel()))
                app.processEvents()
            else:
                observed.append(thread.loopLevel())

        def descend(loop):
            try:
                next_level = thread.loopLevel()
                if next_level < levels:
                    child = QEventLoop()
                    QTimer.singleShot(0, lambda: descend(child))
                    child.exec()
                    observed.append(thread.loopLevel())
                else:
                    collect()
            finally:
                loop.quit()

        if levels:
            outer = QEventLoop()
            QTimer.singleShot(0, lambda: descend(outer))
            outer.exec()
            assert observed == list(range(levels, 0, -1))
        else:
            collect()
            assert observed == [0]
        assert thread.loopLevel() == 0


class Rows(QAbstractListModel):
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 5

    def data(self, index, role=Qt.DisplayRole):
        return f"Layer {index.row()}" if role == Qt.DisplayRole and index.isValid() else None


@pytest.mark.parametrize("row", [-1, 0, 1, 4, 5, 40])
def test_list_model_index_defaults_to_sole_column(row):
    model = Rows()
    index = model.index(row)
    assert index == model.index(row, 0)
    assert index.isValid() == (0 <= row < 5)


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("row", range(5))
def test_list_view_can_store_its_own_root_and_select_rows(dpr, row):
    class LayerList(QListView):
        def __init__(self):
            super().__init__()
            self._root = ["layer names"]
            self.setModel(Rows(self))
            self.setRootIndex(QModelIndex())

    with offscreen(dpr):
        view = LayerList()
        view.resize(280, 240)
        view.show()
        index = view.model().index(row, 0)
        rect = view.visualRect(index)
        QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=rect.center())
        assert view._root == ["layer names"]
        assert not view.rootIndex().isValid()
        assert view.currentIndex() == index


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("action_text", ["Open", "Preferences", "Show Layers", "3D View", "Close"])
def test_subclass_menu_application_state_does_not_shadow_widget_engine(dpr, action_text):
    class CommandMenu(QMenu):
        def __init__(self, commands):
            super().__init__("File")
            self._app = commands
            self.setObjectName("commandMenu")
            self.addAction(action_text, self._invoke)

        def _invoke(self):
            self._app.append(action_text)

    with offscreen(dpr):
        win = QMainWindow()
        bar = win.menuBar()
        commands = []
        menu = CommandMenu(commands)
        bar.addMenu(menu)
        win.show()
        QTest.mouseClick(bar, Qt.LeftButton, pos=bar.actionGeometry(menu.menuAction()).center())
        assert menu.isVisible()
        QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(menu.actions()[0]).center())
        assert commands == [action_text] and not menu.isVisible()


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("size", [QSize(100, 70), QSize(560, 240), QSize(320, 400), QSize(680, 460)])
def test_main_window_owned_layout_exposes_current_preferred_size(dpr, size):
    class Canvas(QWidget):
        def sizeHint(self):
            return size

    with offscreen(dpr):
        window = QMainWindow()
        layout = window.layout()
        assert layout.parent() is window
        window.setCentralWidget(Canvas())
        hint = QSize(max(size.width(), 480), max(size.height(), 320))
        assert layout.sizeHint() == window.sizeHint() == hint
        window.resize(layout.sizeHint())
        window.show()
        assert window.centralWidget().size() == hint


@pytest.mark.parametrize("size", [(1, 1), (3, 2), (8, 9), (31, 4)])
@pytest.mark.parametrize("format", [
    QImage.Format_ARGB32, QImage.Format_ARGB32_Premultiplied, QImage.Format_RGBA8888,
    QImage.Format_RGB888, QImage.Format_Grayscale8, QImage.Format_Mono,
])
def test_const_bits_supports_sip_sized_readonly_pixel_export(size, format):
    image = QImage(*size, format)
    image.fill(Qt.black)
    borrowed = image.constBits()
    borrowed.setsize(image.sizeInBytes())
    assert borrowed.readonly and not borrowed.getwriteable()
    assert borrowed.asstring() == bytes(memoryview(borrowed))
    assert borrowed == image.copy().constBits()
    previous = borrowed.asstring()
    writable = image.bits()
    memoryview(writable)[0] ^= 127
    assert borrowed.asstring() != previous
    assert borrowed[0] == writable[0]
    assert memoryview(borrowed).readonly
    with pytest.raises(ValueError):
        borrowed.setsize(image.sizeInBytes() + 1)


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("area", [Qt.LeftDockWidgetArea, Qt.RightDockWidgetArea, Qt.BottomDockWidgetArea])
def test_adding_explicitly_hidden_dock_keeps_it_hidden(dpr, area):
    with offscreen(dpr):
        window = QMainWindow()
        dock = QDockWidget("Optional console", window)
        dock.hide()
        window.addDockWidget(area, dock)
        window.show()
        assert dock.isHidden() and not dock.toggleViewAction().isChecked()
        dock.toggleViewAction().trigger()
        assert dock.isVisible() and dock.toggleViewAction().isChecked()


@pytest.mark.parametrize("minimum", [90, 160, 210])
@pytest.mark.parametrize("edge", [Qt.LeftDockWidgetArea, Qt.RightDockWidgetArea])
def test_dock_split_gives_panel_space_for_its_controls(minimum, edge):
    with offscreen() as app:
        window = QMainWindow()
        window.resize(550, 450)
        controls = QDockWidget("Layer controls")
        pane = QWidget()
        layout = QVBoxLayout(pane)
        label = QLabel("Controls")
        label.setMinimumHeight(minimum)
        layout.addWidget(label)
        controls.setWidget(pane)
        other = QDockWidget("Layer list")
        other.setWidget(QLabel("Layers"))
        window.addDockWidget(edge, controls)
        window.addDockWidget(edge, other)
        window.resizeDocks([controls, other], [1, 9], Qt.Vertical)
        window.show()
        app.processEvents()
        assert pane.height() >= pane.minimumSizeHint().height()
        assert not controls.geometry().intersects(other.geometry())


@pytest.mark.parametrize("version", [-1, 0, 7, 255])
def test_main_window_state_supports_qbytearray_base64_round_trip(version):
    with offscreen():
        window = QMainWindow()
        dock = QDockWidget("Layers")
        dock.setObjectName("layers")
        window.addDockWidget(Qt.LeftDockWidgetArea, dock)
        state = window.saveState(version)
        decoded = QByteArray.fromBase64(state.toBase64().data())
        assert bytes(decoded) == bytes(state)
        window.addDockWidget(Qt.RightDockWidgetArea, dock)
        assert window.restoreState(decoded, version)
        assert window.dockWidgetArea(dock) == Qt.LeftDockWidgetArea


@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("minimum", [120, 180])
def test_splitter_reflows_on_pane_layout_request(orientation, minimum):
    with offscreen() as app:
        split = QSplitter(orientation)
        canvas, pane = QWidget(), QWidget()
        layout = QVBoxLayout(pane)
        item = QLabel("Dimensions")
        item.hide()
        layout.addWidget(item)
        split.addWidget(canvas)
        split.addWidget(pane)
        split.resize(450, 450)
        split.show()
        split.setSizes([440, 10])
        app.processEvents()
        assert split.sizes()[1] < minimum
        item.setMinimumSize(QSize(minimum, minimum))
        item.show()
        app.processEvents()
        assert split.sizes()[1] >= minimum


def test_destroyed_splitter_child_clears_pane_and_handle():
    from kestrelui import sip

    with offscreen() as app:
        split = QSplitter()
        first, second = QWidget(), QWidget()
        split.addWidget(first)
        split.addWidget(second)
        split.show()
        sip.delete(first)
        app.processEvents()
        assert split.count() == 1 and split.widget(0) is second


@pytest.mark.parametrize("prefix", ["theme_dark", "theme-dark"])
def test_add_search_path_accepts_named_theme_prefix(tmp_path, monkeypatch, prefix):
    monkeypatch.setattr(QDir, "_search_paths", {})
    QDir.addSearchPath(prefix, str(tmp_path))
    assert QDir.searchPaths(prefix) == [str(tmp_path)]


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("format", ["svg", "png"])
@pytest.mark.parametrize("use_prefix", [False, True])
def test_search_path_images_render_in_stylesheets(tmp_path, monkeypatch, dpr, format, use_prefix):
    monkeypatch.setattr(QDir, "_search_paths", {})
    assets = tmp_path / "assets"
    assets.mkdir()
    name = "swatch." + format
    if format == "svg":
        (assets / name).write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12">'
            '<rect width="12" height="12" fill="#ff1700"/></svg>'
        )
    else:
        original = QImage(12, 12, QImage.Format_RGB32)
        original.fill(0xFFFF1700)
        assert original.save(str(assets / name))
    QDir.addSearchPath("art", str(tmp_path / "other"))
    QDir.addSearchPath("art", str(assets))
    source = "art:/" + name if use_prefix else str(assets / name)

    with offscreen(dpr):
        assert not QPixmap(source).isNull()
        assert QImageReader(source).canRead()
        if format == "svg":
            assert QSvgRenderer(source).isValid()
        button = QPushButton()
        button.setStyleSheet(f'QPushButton {{ image: url("{source}"); background-color: black; }}')
        button.resize(82, 34)
        button.show()
        image = button.grab().toImage()
        assert image.pixelColor(image.width() // 2, image.height() // 2).name() == "#ff1700"
