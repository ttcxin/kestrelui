"""Headless interaction and raster coverage for the design review changes."""

from pathlib import Path

import pytest

from kestrelui.core import QDir, QPoint, Qt, QTimer
from kestrelui.gui import QColor, kestrelDarkPalette, kestrelLightPalette
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, grabWindow, offscreen
from kestrelui.widgets import (
    QColorDialog, QDialog, QDockWidget, QFileDialog, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QShortcut, QSlider, QStyle, QStyleOptionSlider, QTabBar,
    QTabWidget, QToolBar, QWidget,
)


@pytest.fixture(params=[1, 2], ids=["1x", "2x"])
def dpr(request):
    return request.param


@pytest.fixture(params=[False, True], ids=["light", "dark"])
def dark(request):
    return request.param


@pytest.fixture
def app(dpr, dark):
    """Run at the requested scale and theme with animations disabled."""
    with offscreen(dpr=dpr, screen_size=(1000, 760)) as app:
        app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
        app.setQuitOnLastWindowClosed(False)
        yield app


def _show(app, widget):
    widget.show()
    app.processEvents()


def _message(parent=None):
    message = QMessageBox(QMessageBox.Information, "Document", "Save the document?",
                          QMessageBox.Ok | QMessageBox.Cancel, parent)
    message.setDefaultButton(QMessageBox.Ok)
    return message


def _ring_pixel(window, button, dpr):
    point = button.mapTo(window, QPoint(button.width() // 2, -2))
    return grabWindow(window).pixelColor(point.x() * dpr, point.y() * dpr)


def test_timer_message_box_first_paint_and_tab(app, dark, dpr):
    message = _message()
    QTimer.singleShot(0, message.show)
    app.processEvents()
    assert message.defaultButton().hasFocus()
    before = grabWindow(message)._rgba().copy()
    for button in message.findChildren(QPushButton):
        assert _ring_pixel(message, button, dpr) == tokenColor("window", dark)

    QTest.keyClick(message, Qt.Key_Tab)
    focused = message.focusWidget()
    assert isinstance(focused, QPushButton)
    assert _ring_pixel(message, focused, dpr) != tokenColor("window", dark)
    point = focused.mapTo(message, QPoint(focused.width() // 2, -2)) * dpr
    assert tuple(before[point.y(), point.x()]) == tokenColor("window", dark).getRgb()


def test_shortcut_dialog_inherits_keyboard_mode_on_first_paint(app, dark, dpr):
    owner = QWidget()
    button = QPushButton("Open", owner)
    button.setGeometry(16, 16, 80, 32)
    _show(app, owner)
    dialog = _message(owner)
    shortcut = QShortcut("Ctrl+D", owner)
    shortcut.activated.connect(dialog.show)
    QTest.keyClick(owner, Qt.Key_Tab)
    assert _ring_pixel(owner, button, dpr) != tokenColor("window", dark)
    QTest.keyClick(owner, Qt.Key_D, Qt.ControlModifier)
    app.processEvents()
    assert dialog.defaultButton().hasFocus()
    assert _ring_pixel(dialog, dialog.defaultButton(), dpr) != tokenColor("window", dark)


def test_programmatic_focus_starts_in_pointer_mode_and_arrow_enables_ring(app, dark, dpr):
    window = QWidget()
    button = QPushButton("First", window)
    button.setGeometry(16, 16, 80, 32)
    second = QPushButton("Second", window)
    second.setGeometry(16, 56, 80, 32)
    _show(app, window)
    assert button.hasFocus()
    second.setFocus()
    app.processEvents()
    assert second.hasFocus()
    assert _ring_pixel(window, second, dpr) == tokenColor("window", dark)
    QTest.keyClick(window, Qt.Key_Right)
    assert _ring_pixel(window, second, dpr) != tokenColor("window", dark)


def test_pointer_opened_dialog_uses_active_mode_at_show_time(app, dark, dpr):
    window = QWidget()
    button = QPushButton("Open", window)
    button.setGeometry(16, 16, 80, 32)
    _show(app, window)
    QTest.keyClick(window, Qt.Key_Right)
    message = _message(window)
    button.clicked.connect(message.show)
    QTest.mouseClick(button)
    app.processEvents()
    assert message.defaultButton().hasFocus()
    assert _ring_pixel(message, message.defaultButton(), dpr) == tokenColor("window", dark)


def test_text_input_exception_still_applies_on_initial_show(app, dark, dpr):
    dialog = QDialog()
    editor = QLineEdit(dialog)
    editor.setGeometry(16, 16, 120, 32)
    _show(app, dialog)
    assert editor.hasFocus()
    assert _ring_pixel(dialog, editor, dpr) != tokenColor("window", dark)


def test_toolbar_actions_have_no_focus_but_embedded_widget_retains_policy(app, dark, dpr):
    window = QMainWindow()
    window.resize(400, 240)
    window.setCentralWidget(QWidget())
    toolbar = window.addToolBar("Commands")
    toolbar.setToolButtonStyle(Qt.ToolButtonTextOnly)
    calls = []
    action = toolbar.addAction("Open", lambda checked: calls.append(checked))
    button = toolbar.widgetForAction(action)
    assert button.focusPolicy() == Qt.NoFocus
    _show(app, window)
    assert window.focusWidget() is None
    assert _ring_pixel(window, button, dpr) == tokenColor("window", dark)
    QTest.mouseClick(button)
    assert calls == [False]
    assert window.focusWidget() is None

    entry = QPushButton("Custom")
    entry.setFocusPolicy(Qt.TabFocus)
    embedded = toolbar.addWidget(entry)
    app.processEvents()
    assert toolbar.widgetForAction(embedded) is entry
    assert entry.focusPolicy() == Qt.TabFocus
    QTest.keyClick(window, Qt.Key_Tab)
    assert entry.hasFocus()
    assert _ring_pixel(window, button, dpr) == tokenColor("window", dark)


def _dock_window(area):
    window = QMainWindow()
    window.resize(460, 320)
    center = QWidget()
    window.setCentralWidget(center)
    toolbar = QToolBar("Commands")
    window.addToolBar(toolbar)
    window.menuBar().addMenu("&File")
    window.statusBar()
    dock = QDockWidget("Layers")
    dock.setWidget(QLabel("Dock content"))
    window.addDockWidget(area, dock)
    return window, center, dock


@pytest.mark.parametrize("area", [Qt.LeftDockWidgetArea, Qt.RightDockWidgetArea,
                                  Qt.TopDockWidgetArea, Qt.BottomDockWidgetArea])
def test_dock_divider_pixels_and_drag(app, dark, dpr, area):
    window, center, dock = _dock_window(area)
    _show(app, window)
    horizontal = area in (Qt.LeftDockWidgetArea, Qt.RightDockWidgetArea)
    leading = area in (Qt.LeftDockWidgetArea, Qt.TopDockWidgetArea)
    a, b = (dock.geometry(), center.geometry()) if leading else (center.geometry(), dock.geometry())
    start = a.right() + 1 if horizontal else a.bottom() + 1
    stop = b.x() if horizontal else b.y()
    assert stop - start == 4
    cross = center.geometry().center().y() if horizontal else center.geometry().center().x()
    target = QPoint(start, cross) if horizontal else QPoint(cross, start)

    image = grabWindow(window)
    pixels = [image.pixelColor(p, cross * dpr) if horizontal else image.pixelColor(cross * dpr, p)
              for p in range(start * dpr, stop * dpr)]
    divider = tokenColor("divider", dark)
    assert [i for i, color in enumerate(pixels) if color == divider] == list(range(dpr, 2 * dpr))
    assert all(color in (divider, tokenColor("window", dark)) for color in pixels)

    QTest.mouseMove(window, target)
    handle = window.childAt(target)
    assert handle.underMouse()
    assert handle.cursor().shape() == (Qt.SplitHCursor if horizontal else Qt.SplitVCursor)
    size = dock.width() if horizontal else dock.height()
    delta = 13 if leading else -13
    end = target + (QPoint(delta, 0) if horizontal else QPoint(0, delta))
    QTest.mousePress(window, pos=target)
    QTest.mouseMove(window, end)
    QTest.mouseRelease(window, pos=end)
    assert (dock.width() if horizontal else dock.height()) == size + 13

    dock.hide()
    app.processEvents()
    assert not handle.isVisible()


def test_menu_toolbar_and_status_share_window_fill_with_status_divider(app, dark, dpr):
    window, center, _ = _dock_window(Qt.RightDockWidgetArea)
    _show(app, window)
    image = grabWindow(window)
    x = center.geometry().center().x() * dpr
    toolbar = window.findChild(QToolBar)
    for y in (window.menuBar().geometry().bottom(), toolbar.y(), toolbar.geometry().bottom(), center.y()):
        assert image.pixelColor(x, y * dpr) == tokenColor("window", dark)
    status_y = window.statusBar().y() * dpr
    assert all(image.pixelColor(x, status_y + row) == tokenColor("divider", dark) for row in range(dpr))
    assert image.pixelColor(x, status_y + dpr) == tokenColor("window", dark)


@pytest.mark.parametrize("position", [None, QTabWidget.North, QTabWidget.West, QTabWidget.East],
                         ids=["default-south", "north", "west", "east"])
def test_tabified_docks_use_requested_document_tab_edge(app, dark, dpr, position):
    area = Qt.RightDockWidgetArea
    window, _, dock = _dock_window(area)
    other = QDockWidget("Notes")
    other.setWidget(QLabel("Other content"))
    window.addDockWidget(area, other)
    window.tabifyDockWidget(dock, other)
    _show(app, window)
    assert window.tabPosition(area) == QTabWidget.South
    if position is not None:
        window.setTabPosition(area | Qt.BottomDockWidgetArea, position)
        assert window.tabPosition(Qt.BottomDockWidgetArea) == position
        assert window.tabPosition(Qt.LeftDockWidgetArea) == QTabWidget.South
    else:
        position = QTabWidget.South
    assert window.tabPosition(area) == position

    bar = window.findChild(QTabBar)
    assert bar.documentMode() and bar.shape() == QTabBar.Shape(position)
    tabs, panel = bar.geometry(), dock.geometry()
    if position == QTabWidget.North:
        assert tabs.bottom() + 1 == panel.y()
        baseline = QPoint(tabs.right() - 1, tabs.bottom())
    elif position == QTabWidget.South:
        assert panel.bottom() + 1 == tabs.y()
        baseline = QPoint(tabs.right() - 1, tabs.y())
    elif position == QTabWidget.West:
        assert tabs.right() + 1 == panel.x()
        baseline = QPoint(tabs.right(), tabs.bottom() - 1)
    else:
        assert panel.right() + 1 == tabs.x()
        baseline = QPoint(tabs.x(), tabs.bottom() - 1)
    app.processEvents()
    frame = grabWindow(window)
    assert frame.pixelColor(baseline.x() * dpr, baseline.y() * dpr) == tokenColor("divider", dark)
    title = QPoint(panel.x() + 2, panel.y() + 27)
    assert frame.pixelColor(title.x() * dpr, title.y() * dpr) == tokenColor("divider", dark)
    assert dock.widget().geometry().top() == 28

    QTest.mouseClick(bar, pos=bar.tabRect(1).center())
    assert other.isVisible() and not dock.isVisible()
    assert other.widget().geometry().top() == 28


def _track(slider):
    option = QStyleOptionSlider()
    slider.initStyleOption(option)
    return slider.style().subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderGroove, slider)


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_hue_track_has_full_spectrum_and_standard_knob(app, dark, dpr, direction):
    dialog = QColorDialog(QColor("#00ff00"))
    dialog.setLayoutDirection(direction)
    _show(app, dialog)
    slider = dialog.findChild(QSlider, "hueSlider")
    rect = _track(slider)
    assert rect.height() == 6
    image = slider.grab().toImage()
    points = [rect.x() + 1, rect.center().x(), rect.right() - 1]
    if direction == Qt.RightToLeft:
        points.reverse()
    for x, expected in zip(points, (0, 180, 359)):
        pixel = image.pixelColor(x * dpr, (rect.y() + 3) * dpr)
        hue, saturation, value, _ = pixel.getHsv()
        assert abs((hue - expected + 180) % 360 - 180) <= 6
        assert min(saturation, value) >= 245

    option = QStyleOptionSlider()
    slider.initStyleOption(option)
    handle = slider.style().subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, slider)
    assert handle.width() == handle.height() == 18
    assert image.pixelColor(handle.center().x() * dpr, handle.center().y() * dpr) == tokenColor("surface", dark)
    QTest.keyClick(slider, Qt.Key_Tab)  # Enter keyboard mode through the window.
    slider.setFocus()
    QTest.keyClick(slider, Qt.Key_Right if direction == Qt.LeftToRight else Qt.Key_Left)
    assert slider.value() == 121


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_alpha_track_checkerboard_gradient_and_colour_update(app, dpr, direction):
    dialog = QColorDialog(QColor("#507acf"))
    dialog.setOption(QColorDialog.ShowAlphaChannel)
    dialog.setCurrentColor(QColor("#80507acf"))
    dialog.setLayoutDirection(direction)
    _show(app, dialog)
    slider = dialog.findChild(QSlider, "alphaSlider")
    rect = _track(slider)
    assert slider.isVisible() and rect.height() == 6
    rtl = direction == Qt.RightToLeft
    transparent_end = rect.right() if rtl else rect.x()
    opaque_end = rect.x() if rtl else rect.right()
    first = rect.right() - 5 if rtl else rect.x() + 5
    second = first + (-4 if rtl else 4)
    y = rect.y() + 2
    image = slider.grab().toImage()
    sample = lambda x, y: image.pixelColor(x * dpr, y * dpr)
    assert sample(first, y) != sample(second, y)
    assert sample(first, y).lightness() != sample(first, y + 2).lightness()
    near_transparent = sample(transparent_end + (-3 if rtl else 3), y)
    near_opaque = sample(opaque_end + (3 if rtl else -3), y)
    assert abs(near_transparent.lightness() - near_opaque.lightness()) >= 30
    assert abs(near_opaque.blue() - 0xcf) <= 10
    assert abs(near_opaque.red() - 0x50) <= 10

    dialog.setCurrentColor(QColor("#80cd4d3b"))
    app.processEvents()
    assert slider.value() == 128
    updated = slider.grab().toImage().pixelColor((opaque_end + (3 if rtl else -3)) * dpr, y * dpr)
    assert abs(updated.red() - 0xcd) <= 10
    assert abs(updated.blue() - 0x3b) <= 10


def test_basic_swatches_have_distinct_hues_hex_tips_and_rendered_samples(app, dpr):
    dialog = QColorDialog()
    _show(app, dialog)
    chips = [child for child in dialog.findChildren(QPushButton) if child.objectName().startswith("basicColor")]
    chips.sort(key=lambda chip: (chip.y(), chip.x()))
    assert len(chips) == 16
    colors = [QColor(chip.toolTip()) for chip in chips]
    assert len({color.hue() // 45 for color in colors[:8] if color.hue() >= 0}) >= 7
    assert colors[8] == QColor("white")
    for chip, color in zip(chips, colors):
        image = chip.grab().toImage()
        assert image.pixelColor(14 * dpr, 14 * dpr) == color
    QTest.mouseClick(chips[4])
    assert dialog.currentColor() == colors[4]


@pytest.mark.parametrize("directory", ["relative/dir", "relative/./dir/../dir", Path("relative/dir")])
def test_file_dialog_constructor_shows_absolute_directory(app, tmp_path, monkeypatch, directory):
    monkeypatch.chdir(tmp_path)
    expected = tmp_path / "relative" / "dir"
    expected.mkdir(parents=True)
    dialog = QFileDialog(directory=directory)
    _show(app, dialog)
    path_bar = dialog.findChild(QLineEdit, "lookInEdit")
    assert path_bar.text() == dialog.directory().absolutePath() == expected.as_posix()


@pytest.mark.parametrize("as_qdir", [False, True])
def test_set_directory_uses_working_directory_and_refreshes_same_path(app, tmp_path, monkeypatch, as_qdir):
    monkeypatch.chdir(tmp_path)
    initial = tmp_path / "initial"
    target = tmp_path / "target"
    initial.mkdir()
    target.mkdir()
    dialog = QFileDialog(directory=initial)
    path = QDir("target") if as_qdir else "target/."
    dialog.setDirectory(path)
    path_bar = dialog.findChild(QLineEdit, "lookInEdit")
    assert path_bar.text() == target.as_posix()
    path_bar.setText("target/.")
    dialog.setDirectory(path)
    assert path_bar.text() == target.as_posix()
