"""Core signals integrated with offscreen widgets, translation, and file changes."""

import json
from time import monotonic, sleep

import pytest

from kestrelui.QtCore import (
    QCoreApplication, QEvent, QFileSystemWatcher, QPersistentModelIndex, QThread,
    QTimeLine, QTranslator, delete,
)
from kestrelui.QtWidgets import QApplication, QFileSystemModel, QWidget
from kestrelui.platform.offscreen import OffscreenPlatform


class Clock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now

    def step(self, msecs):
        self.now += msecs / 1000


@pytest.fixture
def gui_app():
    app = QApplication(["test"], platform=OffscreenPlatform())
    yield app
    delete(app)


@pytest.fixture
def timer_clock(app):
    clock = Clock()
    previous = app._thread_data._timer_clock
    app._thread_data._set_timer_clock(clock)
    try:
        yield clock
    finally:
        app._thread_data._set_timer_clock(previous)


@pytest.mark.parametrize("shape", list(QTimeLine.CurveShape))
@pytest.mark.parametrize("position", [-20, 0, 13, 25, 50, 75, 87, 100, 120])
def test_timeline_value_matches_easing(shape, position):
    timeline = QTimeLine(100)
    timeline.setCurveShape(shape)
    timeline.setFrameRange(100, 200)
    assert timeline.curveShape() == shape
    expected = timeline.easingCurve().valueForProgress(max(0, min(position, 100)) / 100)
    assert timeline.valueForTime(position) == expected
    assert timeline.frameForTime(position) == 100 + int(expected * 100)


@pytest.mark.parametrize("direction", [QTimeLine.Forward, QTimeLine.Backward])
@pytest.mark.parametrize("pause", [False, True])
def test_timeline_frame_progress_and_finish(app, timer_clock, direction, pause):
    timeline = QTimeLine(200, app)
    timeline.setFrameRange(0, 100)
    timeline.setUpdateInterval(20)
    timeline.setDirection(direction)
    frames, states, finished = [], [], []
    timeline.frameChanged.connect(frames.append)
    timeline.stateChanged.connect(states.append)
    timeline.finished.connect(lambda: finished.append(timeline.currentFrame()))
    timeline.start()
    for index in range(1, 12):
        if pause and index == 4:
            timeline.setPaused(True)
            previous = timeline.currentFrame()
            timer_clock.step(1000)
            app.processEvents()
            assert timeline.currentFrame() == previous
            timeline.setPaused(False)
        timer_clock.step(21)
        app.processEvents()
    assert frames == sorted(frames, reverse=direction == timeline.Backward)
    assert finished == ([0] if direction == timeline.Backward else [100])
    assert states == ([timeline.Running, timeline.Paused, timeline.Running, timeline.NotRunning]
                      if pause else [timeline.Running, timeline.NotRunning])


@pytest.mark.parametrize("loops", [0, 1, 2, 3])
def test_timeline_loops(app, timer_clock, loops):
    timeline = QTimeLine(100, app)
    timeline.setLoopCount(loops)
    finished = []
    timeline.finished.connect(lambda: finished.append(timeline.currentTime()))
    timeline.start()
    for index in range(1, 5):
        timer_clock.step(101)
        app.processEvents()
        assert len(finished) == int(0 < loops <= index)
    timeline.stop()
    assert timeline.state() == timeline.NotRunning


def _until(app, predicate, timeout=2):
    deadline = monotonic() + timeout
    while not predicate() and monotonic() < deadline:
        app.processEvents()
        sleep(0.005)
    assert predicate()


@pytest.mark.parametrize("change", ["modify", "replace", "remove"])
def test_file_watcher_changes_deliver_on_owner(app, tmp_path, monkeypatch, change):
    monkeypatch.setenv("KESTRELUI_FSWATCH_INTERVAL_MS", "15")
    file = tmp_path / "watched"
    file.write_bytes(b"start")
    watcher = QFileSystemWatcher([file], app)
    observed = []
    watcher.fileChanged.connect(lambda path: observed.append((path, QThread.currentThread())))
    assert watcher.files() == [str(file)]
    assert watcher.addPaths([file, tmp_path / "missing"]) == [file, tmp_path / "missing"]
    if change == "modify":
        file.write_bytes(b"changed")
    elif change == "replace":
        new = tmp_path / "new"
        new.write_bytes(b"start")
        new.replace(file)
    else:
        file.unlink()
    _until(app, lambda: bool(observed))
    assert observed == [(str(file), app.thread())]
    assert watcher.files() == ([] if change == "remove" else [str(file)])
    assert watcher.removePath(file) == (change != "remove")
    delete(watcher)


@pytest.mark.parametrize("subdirectory", [False, True])
def test_watcher_updates_loaded_model_and_preserves_persistent_indexes(gui_app, tmp_path, monkeypatch, subdirectory):
    monkeypatch.setenv("KESTRELUI_FSWATCH_INTERVAL_MS", "20")
    folder = tmp_path / "sub" if subdirectory else tmp_path
    folder.mkdir(exist_ok=True)
    existing = folder / "original"
    existing.touch()
    model = QFileSystemModel(gui_app)
    root = model.setRootPath(tmp_path)
    parent = model.index(str(folder)) if subdirectory else root
    model.fetchMore(parent)
    index = QPersistentModelIndex(model.index(str(existing)))
    watcher = QFileSystemWatcher([folder], gui_app)
    changes = []
    watcher.directoryChanged.connect(changes.append)
    new = folder / "added"
    new.touch()
    _until(gui_app, lambda: changes and model.rowCount(parent) == 2)
    assert changes == [str(folder)]
    assert model.fileName(model.index(0, 0, parent)) == "added"
    assert index.isValid() and index.row() == 1
    new.unlink()
    _until(gui_app, lambda: model.rowCount(parent) == 1)
    assert index.isValid() and index.row() == 0


@pytest.mark.parametrize("format", ["ts", "json"])
def test_runtime_translation_and_language_change(gui_app, tmp_path, format):
    label_text = "%n file(s)"
    path = tmp_path / f"app_de.{format}"
    if format == "ts":
        path.write_text('''<?xml version="1.0" encoding="UTF-8"?>
<TS language="de"><context><name>Panel</name>
<message numerus="yes"><source>%n file(s)</source><translation>
<numerusform>%n Datei</numerusform><numerusform>%n Dateien</numerusform></translation></message>
<message><source>Skip</source><translation type="unfinished">Weg</translation></message>
</context><context><name>Other</name><message><source>Open</source><translation>Öffnen</translation></message>
</context></TS>''', encoding="utf-8")
    else:
        path.write_text(json.dumps({"Panel": {label_text: ["%n Datei", "%n Dateien"]},
                                    "Other": {"Open": "Öffnen"}}), encoding="utf-8")

    class Panel(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.changes = []

        def changeEvent(self, event):
            if event.type() == QEvent.LanguageChange:
                self.changes.append(self.tr(label_text, n=3))

    top, translator = Panel(), QTranslator()
    child = Panel(top)
    assert top.tr(label_text, n=3) == "3 file(s)"
    assert translator.load("app_de_DE", str(tmp_path))
    assert translator.language() == "de"
    assert translator.filePath() == str(path)
    assert not translator.isEmpty()
    assert gui_app.installTranslator(translator)
    assert top.changes == child.changes == ["3 Dateien"]
    assert QCoreApplication.translate("Other", "Open") == "Öffnen"
    assert top.tr("Skip") == "Skip"
    assert top.tr(label_text, n=1) == "1 Datei"
    assert gui_app.removeTranslator(translator)
    assert top.changes == child.changes == ["3 Dateien", "3 file(s)"]
    assert top.tr(label_text, n=3) == "3 file(s)"
    assert not gui_app.removeTranslator(translator)


@pytest.mark.parametrize("language,indices", [
    ("de", [1, 0, 1, 1, 1, 1, 1]), ("fr", [0, 0, 1, 1, 1, 1, 1]),
    ("ja", [0, 0, 0, 0, 0, 0, 0]), ("ko", [0, 0, 0, 0, 0, 0, 0]),
    ("ru", [2, 0, 1, 1, 2, 2, 0]), ("pl", [2, 0, 1, 1, 2, 2, 2]),
    ("ar", [0, 1, 2, 3, 3, 4, 4]), ("cs", [2, 0, 1, 1, 2, 2, 2]),
    ("ro", [1, 0, 1, 1, 1, 1, 2]), ("sl", [3, 0, 1, 2, 3, 3, 3]),
])
@pytest.mark.parametrize("index,count", list(enumerate((0, 1, 2, 3, 5, 11, 21))))
def test_plural_category_selection(tmp_path, language, indices, index, count):
    file = tmp_path / "catalog.json"
    file.write_text(json.dumps({"_language": language, "Scope": {"source": list("abcdef")}}))
    translator = QTranslator()
    assert translator.load(file)
    assert translator.translate("Scope", "source", n=count) == "abcdef"[indices[index]]


def test_translator_catalog_precedence_and_invalid_reload(app, tmp_path):
    a, b = QTranslator(), QTranslator()
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    first.write_text('{"Scope":{"a":"first","only":"fallback"}}')
    second.write_text('{"Scope":{"a":"second"}}')
    assert a.load(first) and b.load(second)
    app.installTranslator(a)
    app.installTranslator(b)
    assert app.translate("Scope", "a") == "second"
    assert app.translate("Scope", "only") == "fallback"
    second.write_text("invalid")
    assert not b.load(second)
    assert b.isEmpty() and b.filePath() == ""
    assert app.translate("Scope", "a") == "first"


def test_porting_advice_for_translation_catalogs(tmp_path, capsys):
    from kestrelui.port import main

    path = tmp_path / "legacy.py"
    path.write_text("from PyQt5.QtCore import QTranslator\nQTranslator().load('app.qm')\n")
    assert main([str(path)]) == 0
    assert "Running lrelease is unnecessary" in capsys.readouterr().out


def test_locale_catalog_overload_with_positional_and_keyword_arguments(tmp_path):
    class Locale:
        def name(self):
            return "de_DE"

    path = tmp_path / "app-de.ts"
    path.write_text('<TS language="de"><context><name>A</name><message>'
                    '<source>Yes</source><translation>Ja</translation></message></context></TS>')
    translator = QTranslator()
    assert translator.load(Locale(), "app", "-", tmp_path, ".ts")
    assert translator.translate("A", "Yes") == "Ja"
    assert translator.load(locale=Locale(), filename="app", prefix="-", directory=tmp_path, suffix=".ts")
    assert translator.language() == "de"
