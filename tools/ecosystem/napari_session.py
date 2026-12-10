"""Drive a synthetic napari microscopy session through QtPy and QTest."""

import argparse
import json
from pathlib import Path

from .examples import install_alias


def _pixels(pixmap):
    import numpy as np

    image = pixmap.toImage()
    rgba = image.convertToFormat(image.Format_RGBA8888)
    rows = np.frombuffer(rgba.constBits(), dtype=np.uint8).reshape(rgba.height(), rgba.bytesPerLine())
    return rows[:, :rgba.width() * 4].reshape(rgba.height(), rgba.width(), 4)


def _mask_counts(array, dpr):
    rgb = array[..., :3].astype("int16")
    red, green, blue = rgb.transpose(2, 0, 1)
    masks = {
        "red": (red > 145) & (red > green + 70) & (red > blue + 70),
        "green": (green > 145) & (green > red + 70) & (green > blue + 70),
        "cyan": (green > 120) & (blue > 120) & (red + 65 < green) & (red + 65 < blue),
        "amber": (red > 130) & (green > 50) & (red > green + 25) & (green > blue + 40),
        "gray": (red > 70) & (red < 235) & (abs(red - green) < 3) & (abs(red - blue) < 3),
        "surface": (rgb.max(axis=2) - rgb.min(axis=2) > 12) & (rgb.max(axis=2) < 140),
    }
    return {name: int(mask.sum() / dpr ** 2) for name, mask in masks.items()}


def _control_backgrounds(capture, window, panel, dpr):
    """Check the panel color inside rendered labels and outside slider grooves."""
    import numpy as np
    from qtpy.QtCore import QPoint, QRect
    from qtpy.QtWidgets import QLabel, QSlider

    expected = panel.palette().window().color().getRgb()[:3]
    counts = {"labels": 0, "sliders": 0}
    for cls, group in ((QLabel, "labels"), (QSlider, "sliders")):
        for widget in panel.findChildren(cls):
            if not widget.isVisible() or widget.width() < 8 or widget.height() < 8:
                continue
            if cls is QLabel and (widget.parentWidget() is not panel or not widget.text()):
                continue
            origin = widget.mapTo(window, QPoint())
            bounds = QRect(origin, widget.size())
            ancestor = widget.parentWidget()
            while ancestor is not window and QRect(
                    ancestor.mapTo(window, QPoint()), ancestor.size()).contains(bounds):
                ancestor = ancestor.parentWidget()
            if ancestor is not window or not window.rect().contains(bounds):
                continue
            x, y = origin.x() * dpr, origin.y() * dpr
            width, height = widget.width() * dpr, widget.height() * dpr
            rgb = capture[y:y + height, x:x + width, :3]
            assert rgb.shape[:2] == (height, width)
            # Text and slider handles sit between these two inset edge strips.
            edges = np.concatenate((rgb[dpr:2 * dpr, 2 * dpr:-2 * dpr],
                                    rgb[-2 * dpr:-dpr, 2 * dpr:-2 * dpr]))
            matches = np.all(edges == expected, axis=2)
            assert matches.mean() >= .95, (type(widget).__name__, widget.geometry(),
                                          expected, float(matches.mean()))
            assert np.count_nonzero(np.any(rgb != expected, axis=2)) >= 4 * dpr ** 2, (
                type(widget).__name__, "missing foreground pixels")
            counts[group] += 1
    assert counts["labels"] >= 2 and counts["sliders"] >= 1, counts
    return {"rgb": expected, **counts}


def _toggle_art(capture, window, toggle, dpr):
    """Check for foreground artwork over the ndisplay button's horizontal gradient."""
    import numpy as np
    from qtpy.QtCore import QPoint

    origin = toggle.mapTo(window, QPoint())
    x, y = origin.x() * dpr, origin.y() * dpr
    width, height = toggle.width() * dpr, toggle.height() * dpr
    rgb = capture[y:y + height, x + 4 * dpr:x + width - 4 * dpr, :3].astype("int16")
    # Compare the button interior to the gradient at its top edge, column by column.
    difference = abs(rgb[4 * dpr:-4 * dpr] - rgb[2 * dpr])
    pixels = int(np.count_nonzero(difference.max(axis=2) > 24) / dpr ** 2)
    assert pixels >= 40, ("missing ndisplay button artwork", toggle.isChecked(), pixels)
    return pixels


def run(output, dpr):
    """Exercise the viewer with only built-in readers and save checked images."""
    import numpy as np
    from PIL import Image

    from ._glchecks import monitor_gl_paint

    install_alias()
    monitor_gl_paint()
    from qtpy import PYQT5
    from qtpy.QtCore import QPoint, Qt, QTimer
    from qtpy.QtTest import QTest
    from qtpy.QtWidgets import (
        QApplication, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QLineEdit,
        QSlider, QStyle, QStyleOptionSlider,
    )
    import napari
    from napari._qt.widgets.qt_color_swatch import QColorSwatchEdit
    from napari.settings import get_settings
    from napari.utils.colormaps import DirectLabelColormap

    assert PYQT5
    settings = get_settings()
    settings.application.first_time = True
    settings.application.save_window_geometry = False
    viewer = napari.Viewer(show=False)
    win = viewer.window._qt_window
    qt_viewer = viewer.window._qt_viewer
    native = qt_viewer.canvas.native
    output.mkdir(parents=True, exist_ok=True)
    results = {}

    def settle():
        viewer._layer_slicer.wait_until_idle(timeout=5)
        QTest.qWait(60)

    def snapshot(name, expected):
        settle()
        saved = viewer.screenshot(path=str(output / f"{name}-canvas.png"))
        assert saved.shape[:2] == (round(native.height() * dpr), round(native.width() * dpr))
        capture = win.grab()
        assert capture.devicePixelRatio() == dpr and capture.save(str(output / f"{name}-window.png"))
        rendered = _pixels(capture)
        results[f"{name}/control_background"] = _control_backgrounds(
            rendered, win, qt_viewer.controls.currentWidget(), dpr)
        results[f"{name}/ndisplay_art_pixels"] = _toggle_art(
            rendered, win, qt_viewer.viewerButtons.ndisplayButton, dpr)
        origin = native.mapTo(win, QPoint())
        x, y = round(origin.x() * dpr), round(origin.y() * dpr)
        height, width = saved.shape[:2]
        composed = rendered[y:y + height, x:x + width]
        assert composed.shape == saved.shape
        canvas_counts, window_counts = _mask_counts(saved, dpr), _mask_counts(composed, dpr)
        for kind, minimum in expected.items():
            for source, counts in (("napari", canvas_counts), ("window", window_counts)):
                pixels = counts[kind]
                assert pixels >= minimum, f"{name} {source} missing {kind}: {pixels} < {minimum}"
                results[f"{name}/{source}/{kind}"] = pixels
        layer_list = qt_viewer.layers.grab()
        assert layer_list.width() > 80 * dpr and layer_list.height() > 50 * dpr
        assert len(np.unique(_pixels(layer_list)[..., 0])) > 30, "Layer list has no rendered text or icons"

    def select(layer):
        model = qt_viewer.layers.model()
        index = next(model.index(row, 0) for row in range(model.rowCount())
                     if model.index(row, 0).data(Qt.DisplayRole) == layer.name)
        rect = qt_viewer.layers.visualRect(index)
        assert not rect.isEmpty(), f"Missing list row for {layer.name}"
        QTest.mouseClick(qt_viewer.layers.viewport(), Qt.LeftButton, pos=rect.center())
        assert viewer.layers.selection.active is layer

    def menu_item(menu, label):
        return next(action for action in menu.actions() if action.text().replace("&", "") == label)

    def drag_slider(slider, control, handle_control):
        option = QStyleOptionSlider()
        slider.initStyleOption(option)
        handle = slider.style().subControlRect(control, option, handle_control, slider)
        start = handle.center()
        x = slider.width() - 8 if start.x() < slider.width() // 2 else 8
        end = QPoint((x + start.x()) // 2, start.y())
        QTest.mousePress(slider, Qt.LeftButton, pos=start)
        QTest.mouseMove(slider, end)
        QTest.mouseRelease(slider, Qt.LeftButton, pos=end)

    def click_file_menu(label):
        menu_bar = win.menuBar()
        file_action = menu_item(menu_bar, "File")
        menu = file_action.menu()
        QTest.mouseClick(menu_bar, Qt.LeftButton, pos=menu_bar.actionGeometry(file_action).center())
        assert menu.isVisible()
        item = menu_item(menu, label)
        QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(item).center())

    y, x = np.ogrid[:96, :120]
    image_data = (.15 + .4 * x / 120 + .25 * np.exp(-((y - 48) ** 2 + (x - 60) ** 2) / 650)).astype("float32")
    base = viewer.add_image(image_data, name="Fluorescence", contrast_limits=(0, 1))
    viewer.show()
    win.resize(1080, 720)
    settle()

    z, y, x = np.ogrid[:48, :96, :120]
    center = ((z - 24) / 13) ** 2 + ((y - 48) / 28) ** 2 + ((x - 62) / 36) ** 2
    smaller = ((z - 17) / 10) ** 2 + ((y - 31) / 16) ** 2 + ((x - 35) / 17) ** 2
    volume = viewer.add_image(np.maximum(1 - center, .8 - smaller).clip(0, 1).astype("float32"),
                              name="Volume", rendering="mip", contrast_limits=(0, 1), colormap="fire")
    settle()
    dim = next(widget.slider for widget in qt_viewer.dims.slider_widgets
               if widget.slider.isVisible() and widget.slider.maximum() > 0)
    before = viewer.dims.current_step
    drag_slider(dim, QStyle.CC_ScrollBar, QStyle.SC_ScrollBarSlider)
    assert viewer.dims.current_step != before

    base.visible = False
    QTest.mouseClick(qt_viewer.viewerButtons.ndisplayButton, Qt.LeftButton)
    assert viewer.dims.ndisplay == 3
    viewer.camera.angles = (28, 37, 21)
    viewer.fit_to_view()
    snapshot("volume", {"amber": 1600})
    QTest.mouseClick(qt_viewer.viewerButtons.ndisplayButton, Qt.LeftButton)
    assert viewer.dims.ndisplay == 2
    volume.visible = False
    base.visible = True

    labels = np.zeros((96, 120), dtype="uint8")
    labels[15:37, 14:42] = 1
    viewer.add_labels(labels, name="Segmentation", opacity=1, colormap=DirectLabelColormap(
        color_dict={None: (0, 0, 0, 0), 0: (0, 0, 0, 0), 1: (1, 0.06, .08, 1)},
    ))
    points = viewer.add_points([[60, 25], [63, 38], [77, 30]], name="Detections",
                               size=8, face_color="lime", border_width=0)
    viewer.add_shapes([[[20, 78], [20, 102], [40, 102], [40, 78]]], name="ROI",
                      shape_type="rectangle", face_color="cyan", edge_color="cyan", opacity=1)
    surface = viewer.add_surface((
        np.array([[58, 76], [79, 78], [74, 103]], dtype="float32"),
        np.array([[0, 1, 2]]), np.array([0, .55, 1], dtype="float32"),
    ), name="Surface", colormap="viridis")
    assert len(viewer.layers) == 6
    viewer.fit_to_view()
    settle()
    select(points)
    settle()
    controls = qt_viewer.controls.currentWidget()
    assert controls.layer is points
    slider = next(widget for widget in controls.findChildren(QSlider) if widget.isVisible())
    old = slider.value()
    drag_slider(slider, QStyle.CC_Slider, QStyle.SC_SliderHandle)
    assert slider.value() != old, (type(slider), slider.geometry(), old)
    assert points.opacity == slider.value()
    combo = next(widget for widget in controls.findChildren(QComboBox)
                 if widget.isVisible() and widget.count() > 1)
    old = combo.currentIndex()
    combo.setFocus()
    QTest.keyClick(combo, Qt.Key_Up if old else Qt.Key_Down)
    assert combo.currentIndex() != old
    swatch = next(widget for widget in controls.findChildren(QColorSwatchEdit)
                  if widget.isVisible() and widget.color[1] > .9)
    QTest.mouseClick(swatch.color_swatch, Qt.LeftButton)
    settle()
    picker = next(widget for widget in win.findChildren(QColorDialog) if widget.isVisible())
    hex_edit = picker.findChild(QLineEdit, "hexEdit")
    hex_edit.setFocus()
    QTest.keyClick(hex_edit, Qt.Key_A, Qt.ControlModifier)
    QTest.keyClicks(hex_edit, "#29ff42")
    ok = picker.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok)
    QTest.keyClick(hex_edit, Qt.Key_Tab)
    assert picker.currentColor().name() == "#29ff42"
    assert picker.grab().save(str(output / "color-picker.png"))
    QTest.mouseClick(ok, Qt.LeftButton)
    settle()
    np.testing.assert_allclose(swatch.color[:3], np.array([41, 255, 66]) / 255, atol=.005)
    select(surface)
    snapshot("layers", {"red": 800, "green": 40, "cyan": 700, "gray": 5000, "surface": 450})

    console_button = qt_viewer.viewerButtons.consoleButton
    if console_button.isEnabled():
        QTest.mouseClick(console_button, Qt.LeftButton)
        settle()
        assert qt_viewer.dockConsole.isVisible()
        assert win.grab().save(str(output / "console.png"))
        QTest.mouseClick(console_button, Qt.LeftButton)
        assert not qt_viewer.dockConsole.isVisible()
        results["console"] = "opened and closed"
    else:
        results["console"] = "disabled by napari"

    click_file_menu("Preferences")
    settle()
    preferences = next(widget for widget in QApplication.topLevelWidgets()
                       if isinstance(widget, QDialog) and widget.isVisible() and widget.windowTitle() == "Preferences")
    assert preferences.grab().save(str(output / "preferences.png"))
    QTest.keyClick(preferences, Qt.Key_Escape)
    assert not preferences.isVisible()

    fixture_dir = output.resolve() / "fixtures"
    fixture_dir.mkdir(exist_ok=True)
    filename = fixture_dir / "opened-from-menu.png"
    Image.fromarray(np.uint8(image_data * 255)).save(filename)
    errors = []

    def type_in_chooser():
        chooser = next((widget for widget in QApplication.topLevelWidgets()
                        if isinstance(widget, QFileDialog) and widget.isVisible()), None)
        if chooser is None:
            errors.append("File menu did not open a file chooser")
            return
        try:
            edit = chooser.findChild(QLineEdit, "fileNameEdit")
            edit.setFocus()
            QTest.keyClick(edit, Qt.Key_A, Qt.ControlModifier)
            QTest.keyClicks(edit, str(filename))
            QTest.keyClick(edit, Qt.Key_Return)
        except Exception as exc:
            errors.append(str(exc))
            chooser.reject()

    QTimer.singleShot(100, type_in_chooser)
    click_file_menu("Open File(s)...")
    settle()
    assert not errors, errors
    opened = viewer.layers[-1]
    assert opened is not surface and opened.name == filename.stem
    np.testing.assert_array_equal(opened.data, np.uint8(image_data * 255))
    results["file_open"] = opened.name

    viewer.close()
    settle()
    (output / "session.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gallery", type=Path, required=True)
    parser.add_argument("--dpr", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    run(args.gallery, args.dpr)


if __name__ == "__main__":
    main()
