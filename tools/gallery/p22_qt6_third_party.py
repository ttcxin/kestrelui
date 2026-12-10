"""Exercise the pinned third-party Qt 6 corpus with its original entry points."""

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
import hashlib
from html import escape
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import tokenize
from urllib.request import urlopen

import numpy as np

from tools.gallery.p22_qt6 import FAILURE, ROOT, _make_sheets, verify

CORPUS = ROOT / "tmp/qt6-corpus"
MANIFEST = Path(__file__).with_name("p22_qt6_corpus.json")
OUT_OF_SCOPE = {"QtMultimedia", "QtMultimediaWidgets", "QtWebEngineCore",
                "QtWebEngineWidgets", "QtQml", "QtQuick", "QtQuickWidgets"}


def _remote_path(case, local):
    repo = case["repo"].split("/")[-1]
    if repo == "pyqtgraph":
        return f"pyqtgraph/examples/{local}"
    return str(Path(local).relative_to(repo))


def fetch(manifest):
    """Fetch the pinned corpus and verify each input before storing it."""
    for case in manifest:
        url = f'https://raw.githubusercontent.com/{case["repo"]}/{case["commit"]}'
        for local, expected in case["hashes"].items():
            path = CORPUS / local
            if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
                continue
            with urlopen(f"{url}/{_remote_path(case, local)}", timeout=20) as response:
                contents = response.read()
            if hashlib.sha256(contents).hexdigest() != expected:
                raise ValueError(f"{local}: upstream digest differs from pinned digest")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents)
        if case["evidence"] != case["path"]:
            repo = case["repo"].split("/")[-1]
            parent = CORPUS if repo == "pyqtgraph" else CORPUS / repo
            target = parent / case["evidence"]
            if not target.exists():
                with urlopen(f'{url}/{case["evidence"]}', timeout=20) as response:
                    target.write_bytes(response.read())


def scan(manifest):
    """Record binding imports and scope decisions before launching any program."""
    for case in manifest:
        source = CORPUS / case["local"]
        paths = [source, *case.get("support", ())]
        modules = set()
        hashes = {}
        for path in paths:
            path = CORPUS / path
            hashes[str(path.relative_to(CORPUS))] = hashlib.sha256(path.read_bytes()).hexdigest()
            if path.suffix != ".py":
                continue
            with tokenize.open(path) as stream:
                tree = ast.parse(stream.read(), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    modules.update(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    modules.add(node.module)
                    if node.module in {"PyQt6", "PySide6"}:
                        modules.update(f"{node.module}.{alias.name}" for alias in node.names)
        case["imports"] = sorted(modules)
        case["excluded"] = sorted(OUT_OF_SCOPE.intersection(name.split(".")[-1] for name in modules))
        if case["hashes"] != hashes:
            raise ValueError(f'{case["name"]}: local files differ from pinned digests')
        if case["binding"] in {"PyQt6", "PySide6"}:
            assert any(module.split(".")[0] == case["binding"] for module in modules), source


def rgb(widget, rect=None):
    image = type(widget).grab(widget, rect).toImage()
    return np.frombuffer(image.bits(), dtype=np.uint8).reshape(image.height(), image.width(), 4)[:, :, :3]


def foreground(pixels, theme):
    return pixels.max(axis=2) < 110 if theme == "light" else pixels.min(axis=2) > 155


def changed(before, after, description, minimum=12):
    assert before.shape == after.shape, f"{description}: capture resized"
    delta = np.max(np.abs(before.astype(np.int16) - after), axis=2)
    assert (delta > 45).sum() >= minimum, f"{description}: no visible effect"


def exercise(name, window, capture, theme):
    from kestrelui.QtCore import QPoint, QRect, Qt, QTimer
    from kestrelui.QtWidgets import (
        QApplication, QComboBox, QDialog, QGraphicsProxyWidget,
        QLabel, QLineEdit, QPushButton, QSpinBox,
        QTabWidget, QTextEdit, QWidget, QWizard,
    )
    from kestrelui.test import QTest

    def get(cls, predicate=lambda obj: True, parent=window):
        return next(obj for obj in parent.findChildren(cls) if obj.isVisible() and predicate(obj))

    def button(text, parent=window):
        return get(QPushButton, lambda obj: obj.text().replace("&", "") == text, parent)

    def region(widget, parent=window):
        return QRect(widget.mapTo(parent, QPoint()), type(widget).size(widget))

    def ink(widget, parent=window, *, custom_colors=False):
        rect = region(widget, parent)
        assert parent.rect().contains(rect), f"{type(widget).__name__}: clipped {rect}"
        crop = rgb(parent, rect)
        # Exclude rounded borders and focus rings from the foreground check.
        interior = crop[3:-3, 5:-5]
        if custom_colors:
            background = np.median(interior.reshape(-1, 3), axis=0)
            mask = (np.abs(interior - background).max(axis=2) > 70)
        else:
            mask = foreground(interior, theme)
        assert mask.sum() >= 7, f"{type(widget).__name__}: missing ink"

    def click(widget):
        QTest.mouseClick(widget)
        QApplication.processEvents()

    def type_text(widget, text):
        click(widget)
        QTest.keyClicks(widget, text)
        QApplication.processEvents()

    def snap(widget, suffix=""):
        path = capture.with_stem(capture.stem + suffix)
        assert type(widget).grab(widget).save(str(path))
        return path

    def menu(text):
        bar = window.menuBar()
        action = next(a for a in bar.actions() if a.text().replace("&", "") == text)
        QTest.mouseClick(bar, pos=bar.actionGeometry(action).center())
        popup = action.menu()
        assert popup.isVisible(), f"{text} menu did not open"
        assert foreground(rgb(popup)[3:-3, 6:-6], theme).sum() > 15, f"{text} menu is blank"
        snap(popup, "-menu")
        return popup

    def menu_click(popup, text):
        action = next(a for a in popup.actions() if a.text().replace("&", "") == text)
        QTest.mouseClick(popup, pos=popup.actionGeometry(action).center())
        QApplication.processEvents()

    def modal(activate, inspect):
        errors = []

        def check():
            try:
                dialog = next(widget for widget in QApplication.topLevelWidgets()
                              if isinstance(widget, QDialog) and widget.isVisible() and widget is not window)
                inspect(dialog)
            except BaseException as error:
                errors.append(error)
            finally:
                for widget in QApplication.topLevelWidgets():
                    if isinstance(widget, QDialog) and widget.isVisible() and widget is not window:
                        widget.reject()

        QTimer.singleShot(25, check)
        activate()
        if errors:
            raise errors[0]

    snap(window)
    if name in {"BarGraphItem", "BoxplotItem", "ErrorBarItem", "Legend", "MultiplePlotAxes", "Symbols"}:
        verify(capture, name, theme, 1)
        graph = window if hasattr(window, "getPlotItem") or hasattr(window, "scene") else get(
            QWidget, lambda obj: hasattr(obj, "scene") and hasattr(obj, "viewport"))
        viewport = graph.viewport()
        before = rgb(viewport)
        if name == "Legend":
            from tools.gallery.p22_qt6 import verify_legend
            verify_legend(graph)
        start = QPoint(viewport.width() // 4, viewport.height() // 4) if name == "BoxplotItem" else viewport.rect().center()
        QTest.mousePress(viewport, pos=start)
        QTest.mouseMove(viewport, start + QPoint(47, 28))
        QTest.mouseRelease(viewport, pos=start + QPoint(47, 28))
        QApplication.processEvents()
        changed(before, rgb(viewport), "plot pan", 150)
    elif name == "zet-calendar":
        from kestrelui.QtWidgets import QCalendarWidget
        calendar = get(QCalendarWidget)
        label = window.lbl
        assert label.text() == calendar.selectedDate().toString()
        ink(label)
        bounds = QRect(label.mapTo(window, QPoint()), label.size())
        before = rgb(window, bounds)
        next_date = calendar.selectedDate().addDays(1)
        QTest.mouseClick(calendar, pos=calendar._day_rect(next_date).center())
        assert label.text() == next_date.toString()
        changed(before, rgb(window, bounds), "selected date")
    elif name == "zet-event-sender":
        ink(button("Button 1"))
        ink(button("Button 2"))
        before = rgb(window.statusBar())
        click(button("Button 2"))
        assert window.statusBar().currentMessage() == "Button 2 was pressed"
        changed(before, rgb(window.statusBar()), "sender message")
    elif name == "zet-combobox":
        combo = get(QComboBox)
        assert window.lbl.text() == combo.currentText() == "Ubuntu"
        ink(window.lbl)
        before = rgb(window, QRect(46, 68, 135, 42))
        QTest.keyClick(combo, Qt.Key_Down)
        assert window.lbl.text() == combo.itemText(1)
        changed(before, rgb(window, QRect(46, 68, 135, 42)), "distribution label")
    elif name == "zet-line-edit":
        field = get(QLineEdit)
        assert field.text() == window.lbl.text() == ""
        bounds = QRect(58, 85, 160, 39)
        before = rgb(window, bounds)
        type_text(field, "Corpus")
        assert window.lbl.text() == "Corpus"
        ink(window.lbl)
        changed(before, rgb(window, bounds), "mirrored text")
    elif name == "zet-menu":
        assert window.statusBar().currentMessage() == "Ready"
        status = rgb(window.statusBar())[:, :65]
        assert (np.abs(status - np.median(status.reshape(-1, 3), axis=0)).max(axis=2) > 65).sum() > 12
        popup = menu("View")
        before = rgb(window.statusBar())
        rect = region(window.statusBar())
        menu_click(popup, "View statusbar")
        assert not window.statusBar().isVisible()
        changed(before, rgb(window, rect), "hidden status bar")
    elif name in {"zet-input-dialog", "pguis-dialog"}:
        text = "Dialog" if name == "zet-input-dialog" else "Press me for a dialog!"
        trigger = button(text)
        ink(trigger)

        def review(dialog):
            snap(dialog, "-dialog")
            if name == "pguis-dialog":
                assert dialog.text() == "Something went very wrong."
                ink(get(QLabel, lambda obj: obj.text() == dialog.text(), dialog), dialog)
                click(button("Discard", dialog))
            else:
                edit = get(QLineEdit, parent=dialog)
                type_text(edit, "Corpus")
                assert edit.text() == "Corpus"
                ink(edit, dialog)
                click(button("OK", dialog))
        modal(lambda: click(trigger), review)
        if name == "zet-input-dialog":
            assert window.le.text() == "Corpus"
            ink(window.le)
    elif name == "zet-tetris":
        board = window.tboard
        pixels = rgb(board)
        assert (np.ptp(pixels, axis=2) > 90).sum() > 70, "no colored tetromino"
        initial_x = board.curX
        QTest.keyClick(board, Qt.Key_Left)
        assert board.curX == initial_x - 1
        changed(pixels, rgb(board), "tetromino moved", 90)
    elif name == "zet-brushes":
        pixels = rgb(window)
        for y in (15, 105, 195):
            for x in (10, 130, 250):
                cell = pixels[y+2:y+57, x+2:x+87]
                black = cell.max(axis=2) < 12
                assert black.sum() > 40, f"brush swatch at {x}, {y} is blank"
                if (x, y) != (10, 15):
                    assert (~black).sum() > 40, f"brush swatch at {x}, {y} is solid"
    elif name == "pguis-calculator":
        display = window.lcdNumber
        assert display.value() == 0
        before = rgb(display)
        for label in ("2", "+", "3", "="):
            ink(button(label), custom_colors=True)
            click(button(label))
        assert display.value() == 5
        changed(before, rgb(display), "LCD 0 to 5")
    elif name == "pguis-modelview":
        ink(button("Add Todo"))
        view = window.ui.todoView
        before = rgb(view.viewport(), QRect(0, 0, 145, 28))
        type_text(window.ui.todoEdit, "Corpus task")
        click(button("Add Todo"))
        index = window.model.index(0, 0)
        assert view.model().data(index, Qt.DisplayRole) == "Corpus task"
        changed(before, rgb(view.viewport(), QRect(0, 0, 145, 28)), "new to-do row")
    elif name == "qt-tab-dialog":
        field = get(QLineEdit)
        assert field.text() == "tabdialog.py"
        ink(field)
        bar = get(QTabWidget).tabBar()
        before = rgb(window)
        QTest.mouseClick(bar, pos=bar.tabRect(1).center())
        QApplication.processEvents()
        assert get(QTabWidget).currentIndex() == 1
        owner = get(QLabel, lambda obj: obj.text() == "Owner")
        snap(window, "-permissions")
        changed(before, rgb(window), "Permissions page replaces file details", 500)
        ink(owner, custom_colors=True)
    elif name == "qt-wizard":
        label = get(QLabel, lambda obj: obj.text().startswith("This wizard"))
        ink(label)
        click(window.button(QWizard.WizardButton.NextButton))
        assert window.currentPage().title() == "Registration"
        ink(get(QLabel, lambda obj: obj.text() == "Name:"))
    elif name == "qt-layouts":
        for label in ("Button 1", "Button 2", "Button 3", "Button 4"):
            ink(button(label), custom_colors=True)
        field = get(QLineEdit)
        type_text(field, "Corpus")
        assert field.text() == "Corpus"
        ink(field)
    elif name == "qt-anchor-layout":
        items = {item.widget().text(): item for item in window.scene().items()
                 if isinstance(item, QGraphicsProxyWidget)}
        assert set(items) == set("ABCDEFG")
        rectangles = {}
        for label, item in items.items():
            viewport = window.viewport()
            rect = window.mapFromScene(item.sceneBoundingRect()).boundingRect().intersected(viewport.rect())
            pixels = rgb(viewport, rect.adjusted(4, 4, -4, -4))
            assert foreground(pixels, theme).sum() >= 7, f"anchor {label} is blank"
            rectangles[label] = rect
        for label, rect in rectangles.items():
            assert all(rect.intersected(other).width() <= 1 or rect.intersected(other).height() <= 1
                       for key, other in rectangles.items() if key != label), f"anchor {label} overlaps"
        rect = rectangles["A"]
        before = rgb(window.viewport(), rect)
        QTest.mousePress(window.viewport(), pos=rect.center())
        assert items["A"].widget().isDown()
        changed(before, rgb(window.viewport(), rect), "pressed anchor button")
        QTest.mouseRelease(window.viewport(), pos=rect.center())
    elif name == "qt-spin-delegate":
        model = window.model()
        index = model.index(1, 0)
        assert model.data(index, Qt.DisplayRole) == 2
        rect = window.visualRect(index)
        assert foreground(rgb(window.viewport(), rect.adjusted(2, 2, -2, -2)), theme).sum() >= 7
        QTest.mouseDClick(window.viewport(), pos=rect.center())
        editor = get(QSpinBox)
        QTest.keyClick(editor, Qt.Key_Up)
        QTest.keyClick(editor, Qt.Key_Return)
        assert model.data(index, Qt.DisplayRole) == 3
        assert foreground(rgb(window.viewport(), rect.adjusted(2, 2, -2, -2)), theme).sum() >= 7
    elif name == "qt-clock":
        pixels = rgb(window)[5:-5, 8:-8]
        bands = np.any(foreground(pixels, theme), axis=0)
        assert (bands & ~np.roll(bands, 1)).sum() >= 5, "missing clock digits and separator"
    elif name == "qt-order-form":
        popup = menu("File")

        def review(dialog):
            ink(get(QLabel, lambda obj: obj.text() == "Name:", dialog), dialog)
            ink(get(QLabel, lambda obj: obj.text() == "Address:", dialog), dialog)
            field = get(QLineEdit, parent=dialog)
            type_text(field, "Corpus")
            assert field.text() == "Corpus"
            ink(field, dialog)
            snap(dialog, "-dialog")
        modal(lambda: menu_click(popup, "New..."), review)
    elif name == "erriez-settings":
        ink(get(QLabel, lambda obj: obj.text() == "Click File | Settings"))
        popup = menu("File")

        def review(dialog):
            ink(get(QLabel, lambda obj: obj.text() == "Window title:", dialog), dialog)
            snap(dialog, "-dialog")

        modal(lambda: menu_click(popup, "Settings"), review)
    elif name == "erriez-clipboard":
        editor = get(QTextEdit)
        assert editor.toPlainText() == "Enter your text here"
        crop = QRect(5, 4, 160, 25)
        before = rgb(editor.viewport(), crop)
        assert foreground(before, theme).sum() > 24
        click(button("Select all"))

        def review(dialog):
            assert dialog.text() == "Selected text copied to clipboard!"
            snap(dialog, "-dialog")

        modal(lambda: click(button("Copy to clipboard")), review)
        click(button("Delete"))
        assert editor.toPlainText() == ""
        changed(before, rgb(editor.viewport(), crop), "deleted text")
        click(button("Paste from clipboard"))
        assert editor.toPlainText() == "Enter your text here"
        assert foreground(rgb(editor.viewport(), crop), theme).sum() > 24
    elif name == "erriez-login":
        ink(get(QLabel, lambda obj: obj.text() == "Username:"))
        ink(get(QLabel, lambda obj: obj.text() == "Password:"))
        edit = window.edit_password
        type_text(edit, "Corpus")
        before = rgb(edit)
        click(window.button_show_password)
        assert edit.echoMode() == QLineEdit.EchoMode.Normal
        changed(before, rgb(edit), "revealed password")
    elif name == "smith-calculator":
        display = window.result_display
        before = rgb(display)
        for label in ("2", "+", "3", "="):
            ink(button(label), custom_colors=True)
            click(button(label))
        assert display.text() == "5"
        ink(display)
        changed(before, rgb(display), "result field")
    else:
        raise ValueError(name)
    snap(window, "-after")


def bootstrap():
    """Install a capture deadline without modifying an upstream program."""
    from kestrelui.QtCore import QTimer
    from kestrelui.QtWidgets import QApplication, QDialog
    from kestrelui.gui import kestrelDarkPalette, kestrelLightPalette

    name = os.environ["P22_CORPUS_CASE"]
    theme = os.environ["P22_CORPUS_THEME"]
    capture = Path(os.environ["P22_CORPUS_CAPTURE"])
    initialize = QApplication.__init__
    execute = QApplication.exec
    dialog_execute = QDialog.exec
    random.seed(197)
    np.random.seed(197)

    def init(app, *args, **kwargs):
        initialize(app, *args, **kwargs)
        QApplication.setPalette(kestrelDarkPalette() if theme == "dark" else kestrelLightPalette())

    def finish(window=None):
        app = QApplication.instance()
        try:
            if window is None:
                windows = [w for w in app.topLevelWidgets()
                           if type(w).isVisible(w) and not type(w).size(w).isEmpty()]
                assert windows, "No visible window"
                window = max(windows, key=lambda w: type(w).width(w) * type(w).height(w))
            exercise(name, window, capture, theme)
        finally:
            if name in {"qt-layouts", "qt-wizard"}:
                window.reject()

    def run():
        def check():
            finish()
            QApplication.quit()
        QTimer.singleShot(70, check)
        return execute()

    def run_dialog(dialog):
        if name in {"qt-layouts", "qt-wizard"}:
            QTimer.singleShot(70, lambda: finish(dialog))
        return dialog_execute(dialog)

    def fail(kind, error, traceback):
        sys.__excepthook__(kind, error, traceback)
        QApplication.exit(1)

    QApplication.__init__ = init
    QApplication.exec = QApplication.exec_ = staticmethod(run)
    QDialog.exec = QDialog.exec_ = run_dialog
    sys.excepthook = fail


def run_case(case, theme, output, python, site, source_tree):
    name = case["name"]
    capture = output / f"{name}-{theme}-1x.png"
    for previous in output.glob(f"{capture.stem}*.png"):
        previous.unlink()
    source = CORPUS / case["local"]
    env = {key: value for key, value in os.environ.items() if key not in {"DISPLAY", "WAYLAND_DISPLAY"}}
    env.update(PYTHONPATH=os.pathsep.join(map(str, (site, ROOT, source_tree))),
               KESTRELUI_PLATFORM="offscreen", SDL_VIDEODRIVER="offscreen",
               KESTRELUI_ANIMATIONS="0", QT_SCALE_FACTOR="1", QT_API="pyqt6",
               PYQTGRAPH_QT_LIB="PyQt6", OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0",
               P22_CORPUS_CASE=name, P22_CORPUS_THEME=theme, P22_CORPUS_CAPTURE=str(capture))
    try:
        with TemporaryDirectory(dir=CORPUS, prefix="run-") as directory:
            work = Path(directory)
            for asset in case.get("support", ()):
                path = CORPUS / asset
                if path.parent == source.parent and path.suffix != ".py":
                    shutil.copyfile(path, work / path.name)
            env["XDG_CONFIG_HOME"] = str(work / "config")
            arguments = [str(source)] if name == "qt-tab-dialog" else []
            result = subprocess.run([python, "-m", "kestrelui.run", str(source), *arguments], cwd=work,
                                    env=env, text=True, capture_output=True, timeout=12)
        diagnostic = result.stdout + result.stderr
        passed = not result.returncode and not FAILURE.search(diagnostic) and capture.is_file()
        if not capture.is_file():
            diagnostic += "\nNo screenshot"
    except subprocess.TimeoutExpired as error:
        diagnostic = f"Timed out\n{error.stdout or b''!r}\n{error.stderr or b''!r}"
        passed = False
    return {"name": name, "theme": theme, "pass": passed, "diagnostic": diagnostic}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--source-tree", type=Path, default=ROOT / "src")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--case", action="append")
    parser.add_argument("--theme", action="append", choices=("light", "dark"))
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text())
    if args.fetch:
        fetch(manifest)
    scan(manifest)
    (output / "import-scan.json").write_text(json.dumps(manifest, indent=2) + "\n")
    site = CORPUS / "meta"
    site.mkdir(exist_ok=True)
    (site / "sitecustomize.py").write_text(
        'import os\nif "P22_CORPUS_CASE" in os.environ:\n'
        '    from tools.gallery.p22_qt6_third_party import bootstrap\n    bootstrap()\n')
    cases = [case for case in manifest if not case["excluded"]
             and (not args.case or case["name"] in args.case)]
    themes = args.theme or ("light", "dark")
    python = str(Path(args.python).absolute())
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda pair: run_case(*pair, output, python, site, args.source_tree.resolve()),
                                ((case, theme) for case in cases for theme in themes)))
    (output / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    _make_sheets(output, [case["name"] for case in cases], themes, (1,))
    lines = ['<!doctype html><meta charset="utf-8"><title>Third-party Qt 6 corpus</title>',
             "<h1>Third-party Qt 6 corpus</h1>"]
    for theme in themes:
        lines.append(f'<p><a href="sheet_{theme}_1x.png">{theme.title()} contact sheet</a></p>')
    for result in results:
        stem = f'{result["name"]}-{result["theme"]}-1x'
        status = "Pass" if result["pass"] else "Fail"
        links = [f'<a href="{path.name}">{path.stem}</a>' for path in sorted(output.glob(stem + "*.png"))]
        lines.append(f'<p>{escape(stem)} · {status} · {" · ".join(links)}</p>')
        if not result["pass"]:
            print(stem, result["diagnostic"].strip().splitlines()[-1])
    (output / "index.html").write_text("\n".join(lines) + "\n")
    print(f"{sum(result['pass'] for result in results)}/{len(results)} theme cases passed")
    return int(not all(result["pass"] for result in results))


if __name__ == "__main__":
    sys.exit(main())
