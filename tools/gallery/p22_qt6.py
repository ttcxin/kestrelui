"""Validate and capture the Qt 6 examples before and after porting."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.request import urlretrieve

import numpy as np
import skia


ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = "https://raw.githubusercontent.com/pyqtgraph/pyqtgraph/a20028b98294b9cc8770f2015a92eb342224b788"
THIRD_PARTY = ("BarGraphItem", "BoxplotItem", "ErrorBarItem", "Legend", "MultiplePlotAxes", "Symbols")
ORIGINALS = {
    "color_scheme": (12, 12, 280, 116),
    "checkpoint": (15, 12, 280, 120), "command_pad": (15, 12, 280, 145),
    "display_info": (10, 10, 290, 150), "drop_notes": (220, 5, 445, 260),
    "greenhouse_timer": (12, 10, 430, 160), "lab_checklist": (10, 5, 330, 179),
    "marker_canvas": (120, 70, 221, 160), "notebook": (10, 33, 385, 230),
    "observatory": (10, 5, 330, 180), "parcel": (12, 8, 350, 160),
    "parts_tree": (15, 30, 220, 165), "reading_room": (10, 55, 280, 200),
    "reservation": (10, 10, 435, 172), "route_map": (25, 50, 365, 230),
    "seed_inventory": (5, 30, 330, 170), "station_form": (10, 10, 435, 195),
    "tags": (10, 10, 375, 125), "undo_log": (10, 40, 345, 210),
    "volume_mixer": (5, 10, 435, 245), "workbench": (5, 10, 400, 145),
}
FAILURE = re.compile(r"Traceback \(most recent call last\)|GL_INVALID_\w+|\bOpenGL.error\b")


def bootstrap():
    """Give an unchanged application a capture deadline and a theme."""
    from kestrelui.QtCore import QMimeData, QPoint, QTimer
    from kestrelui.QtWidgets import QApplication, QLabel
    from kestrelui.gui import kestrelDarkPalette, kestrelLightPalette
    from kestrelui.test import QTest, simulateExternalDrop

    initialize = QApplication.__init__
    run = QApplication.exec
    palette = kestrelDarkPalette if os.environ["P22_THEME"] == "dark" else kestrelLightPalette

    def init(app, *args, **kwargs):
        initialize(app, *args, **kwargs)
        QApplication.setPalette(palette())

    def capture():
        app = QApplication.instance()
        app.setQuitOnLastWindowClosed(False)

        def finish():
            windows = [widget for widget in app.topLevelWidgets()
                       if type(widget).isVisible(widget) and not type(widget).size(widget).isEmpty()]
            if not windows:
                raise AssertionError("No visible window")
            window = max(windows, key=lambda widget: type(widget).width(widget) * type(widget).height(widget))
            name = Path(sys.argv[0]).stem
            if name == "marker_canvas":
                QTest.mouseMove(window, QPoint(175, 120))
                assert window.marker.toPoint() == QPoint(175, 120)
            if name == "drop_notes":
                panel = window.findChild(QLabel)
                mime = QMimeData()
                mime.setText("Label samples")
                simulateExternalDrop(window, panel.geometry().center(), mime)
                assert panel.text().startswith("Label samples\nReceived at")
            if name == "Legend":
                verify_legend(window)
            if not type(window).grab(window).save(os.environ["P22_CAPTURE"]):
                raise AssertionError("Could not capture window")
            app.quit()

        # Advance a fixed number of event turns for layout and autorange.
        remaining = 5

        def advance():
            nonlocal remaining
            remaining -= 1
            if remaining:
                QTimer.singleShot(0, advance)
            else:
                finish()

        QTimer.singleShot(0, advance)
        return run()

    QApplication.__init__ = init
    QApplication.exec = QApplication.exec_ = staticmethod(capture)

    def handle_exception(kind, error, traceback):
        sys.__excepthook__(kind, error, traceback)
        app = QApplication.instance()
        if app:
            app.exit(1)

    sys.excepthook = handle_exception
    np.random.seed(197)


def verify_legend(window):
    """Require distinct ink bands for each named label and its sample."""
    from pyqtgraph import LegendItem

    legend, = (item for item in window.scene().items() if isinstance(item, LegendItem))
    expected = ("bar", "curve1", "curve2", "scatter")
    assert tuple(label.text for sample, label in legend.items) == expected
    view = window.viewport()

    def capture():
        image = view.grab().toImage()
        return np.frombuffer(image.bits(), dtype=np.uint8).reshape(image.height(), image.width(), 4)

    original = capture()
    frame = legend.deviceTransform(window.viewportTransform()).mapRect(legend.boundingRect())
    dpr = view.devicePixelRatio()
    previous_bottom = -1
    for sample, label in legend.items:
        bands = []
        for item in (label, sample):
            item.hide()
            try:
                rows = np.flatnonzero(np.any(original != capture(), axis=(1, 2)))
            finally:
                item.show()
            assert len(rows) >= 2, f"Legend: {label.text} is missing label or sample ink"
            bands.append((int(rows[0]), int(rows[-1])))
        top = min(band[0] for band in bands)
        bottom = max(band[1] for band in bands)
        assert top > previous_bottom, (f"Legend: {label.text} overlaps an earlier row "
                                       f"(ink {top}–{bottom}, previous ends at {previous_bottom})")
        assert frame.top() * dpr - 1 <= top <= bottom <= frame.bottom() * dpr + 1, (
            f"Legend: {label.text} extends outside the legend frame")
        previous_bottom = bottom


def verify(path, name, theme, dpr):
    """Require foreground content in each demo's content region."""
    pixels = skia.Image.open(str(path)).toarray()
    rgb = pixels[:, :, :3].astype(np.int16)
    if name in ORIGINALS:
        x1, y1, x2, y2 = (coordinate * dpr for coordinate in ORIGINALS[name])
        region = rgb[y1:y2, x1:x2]
        # Text and border contrast varies with the palette. Saturated objects
        # also have independent color checks in the custom-paint examples.
        ink = region.max(axis=2) < 110 if theme == "light" else region.min(axis=2) > 155
        if name == "marker_canvas":
            ink = (region[:, :, 1] > 175) & (region[:, :, 2] < 100)
            assert ink.sum() > 60 * dpr ** 2, "marker_canvas: no teal crosshair"
        else:
            assert ink.sum() >= 45 * dpr ** 2, f"{name}: no visible foreground in the content region"
        if name == "route_map":
            assert ((region[:, :, 2] > 190) & (region[:, :, 0] < 120)).sum() > 100 * dpr ** 2
    else:
        # Keep the axes and window chrome out of the plot content check.
        height, width = rgb.shape[:2]
        plot = rgb[height // 8:height * 7 // 8, width // 8:width * 7 // 8]
        bright = plot.max(axis=2) > 120
        data = rgb[height // 6:height * 5 // 6, width * 3 // 10:width * 8 // 10]
        blue, green, red = data.transpose(2, 0, 1)
        has_red = ((red > 170) & (green < 100) & (blue < 100)).sum()
        has_blue = ((blue > 170) & (green < 100) & (red < 100)).sum()
        has_yellow = ((red > 180) & (green > 180) & (blue < 90)).sum()
        has_green = ((green > 150) & (red < 100) & (blue < 130)).sum()
        if name == "BarGraphItem":
            for channel in range(3):
                primary = plot[:, :, channel] > 180
                pure = plot[:, :, (channel + 1) % 3] < 90
                assert (primary & pure).sum() > 200 * dpr ** 2
        elif name == "Legend":
            assert min(has_red, has_blue, has_green) > 30 * dpr ** 2, "Legend: missing plotted series"
        elif name == "MultiplePlotAxes":
            assert min(has_red, has_blue) > 20 * dpr ** 2, "MultiplePlotAxes: missing overlaid curves"
        elif name == "Symbols":
            assert min(has_red, has_blue, has_yellow) > 45 * dpr ** 2, "Symbols: missing colored symbols"
        elif name == "BoxplotItem":
            assert has_yellow > 350 * dpr ** 2 and has_green > 100 * dpr ** 2, "BoxplotItem: missing boxes or outliers"
            # Five boxes have ten vertical outlines in each of the top panels.
            # Five horizontal boxes have ten horizontal outlines below them.
            yellow = (rgb[:, :, 0] < 75) & (rgb[:, :, 1] > 150) & (rgb[:, :, 2] > 150)
            for y1, y2, x1, x2, axis in ((175, 205, 50, 435, 0), (175, 205, 510, 985, 0),
                                          (440, 762, 223, 263, 1), (438, 774, 729, 790, 1)):
                counts = yellow[y1*dpr:y2*dpr, x1*dpr:x2*dpr].sum(axis=axis)
                bands = counts > 20 * dpr
                assert np.count_nonzero(bands & ~np.r_[False, bands[:-1]]) == 10, (
                    "BoxplotItem: expected five separate box outlines per panel")
        else:
            y, x = np.where(bright)
            assert len(x) > 400 * dpr ** 2 and np.ptp(x) > width // 2 and np.ptp(y) > height // 2
    return pixels


def _fetch(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name in THIRD_PARTY:
        path = directory / (name + ".py")
        if not path.exists():
            urlretrieve(f"{UPSTREAM}/pyqtgraph/examples/{path.name}", path)
    license_file = directory / "LICENSE.txt"
    if not license_file.exists():
        urlretrieve(f"{UPSTREAM}/LICENSE.txt", license_file)


def _render(path, capture, theme, dpr, work, python, ported):
    capture.unlink(missing_ok=True)
    env = {key: value for key, value in os.environ.items() if key not in {"DISPLAY", "WAYLAND_DISPLAY"}}
    env.update(PYTHONPATH=os.pathsep.join(map(str, (work, ROOT, ROOT / "src"))),
               KESTRELUI_PLATFORM="offscreen", SDL_VIDEODRIVER="offscreen",
               KESTRELUI_ANIMATIONS="0", QT_SCALE_FACTOR=str(dpr), QT_API="pyqt6",
               PYQTGRAPH_QT_LIB="PyQt6", OPENBLAS_NUM_THREADS="1",
               XDG_CONFIG_HOME=str(work / "config"), P22_THEME=theme, P22_CAPTURE=str(capture))
    env["PYTHONHASHSEED"] = "0"
    # External dependencies still need the aliases after rewriting their entry point.
    command = [python]
    if not ported or path.stem in THIRD_PARTY:
        command += ["-m", "kestrelui.run"]
    result = subprocess.run([*command, str(path)], text=True, capture_output=True, env=env, timeout=25)
    diagnostic = result.stdout + result.stderr
    if result.returncode or FAILURE.search(diagnostic) or not capture.is_file():
        raise RuntimeError(diagnostic or "No screenshot")
    return verify(capture, path.stem, theme, dpr)


def _make_sheets(output, names, themes, dprs):
    for theme in themes:
        for dpr in dprs:
            tile_width, tile_height = 240, 165
            width, height = tile_width * 4, tile_height * ((len(names) + 3) // 4)
            surface = skia.Surface(width, height)
            canvas = surface.getCanvas()
            canvas.clear(skia.ColorWHITE)
            font = skia.Font(skia.Typeface.MakeFromName("sans-serif", skia.FontStyle()), 13)
            for index, name in enumerate(names):
                x, y = index % 4 * tile_width, index // 4 * tile_height
                path = output / f"{name}-{theme}-{dpr}x.png"
                if path.is_file():
                    image = skia.Image.open(str(path))
                    scale = min(230 / image.width(), 138 / image.height())
                    canvas.drawImageRect(image, skia.Rect.MakeXYWH(
                        x + 5, y + 22, image.width() * scale, image.height() * scale))
                canvas.drawString(name, x + 5, y + 16, font, skia.Paint(Color=skia.ColorBLACK))
            surface.makeImageSnapshot().save(str(output / f"sheet_{theme}_{dpr}x.png"))


def main():
    """Capture all programs or a subset and report visual parity."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--external-python", default=sys.executable)
    parser.add_argument("--program", action="append", choices=(*ORIGINALS, *THIRD_PARTY))
    parser.add_argument("--theme", choices=("light", "dark"), action="append")
    parser.add_argument("--dpr", choices=(1, 2), type=int, action="append")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    work = ROOT / "tmp/qt6-gallery"
    work.mkdir(parents=True, exist_ok=True)
    (work / "sitecustomize.py").write_text(
        'import os\nif "P22_CAPTURE" in os.environ:\n'
        '    from tools.gallery.p22_qt6 import bootstrap\n    bootstrap()\n', encoding="utf-8")
    external = ROOT / "tmp/qt6-corpus"
    originals = ROOT / "examples/qt6_style"
    _fetch(external)
    names = args.program or sorted((*ORIGINALS, *THIRD_PARTY))
    themes = args.theme or ("light", "dark")
    dprs = args.dpr or (1, 2)

    def run_case(case):
        name, theme, dpr = case
        folder, python = (external, args.external_python) if name in THIRD_PARTY else (originals, sys.executable)
        source = folder / (name + ".py")
        image = f"{name}-{theme}-{dpr}x.png"
        target = output / image
        try:
            ported_dir = work / "ported" / f"{theme}-{dpr}x" / name
            ported_dir.mkdir(parents=True, exist_ok=True)
            for asset in (source, *folder.glob("*.ui"), *folder.glob("_demo.py")):
                shutil.copyfile(asset, ported_dir / asset.name)
            ported = ported_dir / source.name
            original = _render(source, target, theme, dpr, work, python, False)
            env = {key: value for key, value in os.environ.items() if key not in {"DISPLAY", "WAYLAND_DISPLAY"}}
            env.update(PYTHONPATH=str(ROOT / "src"), SDL_VIDEODRIVER="offscreen")
            for mode in ("--write", "--check"):
                subprocess.run([sys.executable, "-m", "kestrelui.port", mode, str(ported)],
                               check=True, env=env, capture_output=True, text=True)
            converted = _render(ported, ported_dir / image, theme, dpr, work, python, True)
            if not np.array_equal(original, converted):
                raise AssertionError("Original and ported screenshot pixels differ")
        except Exception as error:
            return name, theme, dpr, str(error)
        return name, theme, dpr, None

    cases = [(name, theme, dpr) for name in names for theme in themes for dpr in dprs]
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(run_case, cases))
    (output / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    _make_sheets(output, names, themes, dprs)
    files = sorted(output.glob("*.png"))
    third_party = ('<p><a href="third_party/index.html">Third-party Qt 6 corpus</a></p>'
                   if (output / "third_party/index.html").is_file() else "")
    (output / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Qt 6 examples</title><h1>Qt 6 examples</h1>'
        + third_party
        + "".join(f'<div><a href="{path.name}">{path.stem}</a></div>' for path in files), encoding="utf-8")
    for name, theme, dpr, error in results:
        print(f"{name} {theme} {dpr}x {'PASS' if error is None else error}")
    return int(any(row[-1] is not None for row in results))


if __name__ == "__main__":
    sys.exit(main())
