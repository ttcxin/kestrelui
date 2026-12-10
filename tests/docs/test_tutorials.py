"""Run every Python fence in the tutorials through the offscreen event loop."""

import os
from pathlib import Path

import pytest

from kestrelui.QtCore import QResource, QTimer, Qt, delete
from kestrelui.QtGui import QAccessible, kestrelLightPalette
from kestrelui.QtWidgets import QApplication, QDialogButtonBox
from kestrelui.test import QTest, grabWindow
from tools.docs.markup import CodeBlock, blocks


TUTORIALS = sorted((Path(__file__).resolve().parents[2] / "docs/tutorials").glob("*.md"))


def code_blocks(path):
    return [block for block in blocks(path.read_text(encoding="utf-8"))
            if isinstance(block, CodeBlock)]


def tutorial_steps():
    """Collect cumulative steps and the final listing as independent cases."""
    for path in TUTORIALS:
        snippets = code_blocks(path)
        for index, block in enumerate(snippets):
            prefix = () if index == len(snippets) - 1 else snippets[:index]
            yield pytest.param(path, prefix, block, id=f"{path.stem}:{block.line}")


def test_ten_tutorials():
    assert len(TUTORIALS) == 10


@pytest.mark.parametrize("path", TUTORIALS, ids=lambda path: path.stem)
def test_tutorial_has_stages_and_complete_listing(path):
    steps = code_blocks(path)
    assert 4 <= len(steps) <= 8
    assert steps[-1].source.strip() == "\n\n".join(step.source.strip() for step in steps[:-1])


@pytest.mark.parametrize("path,prefix,block", tuple(tutorial_steps()))
def test_tutorial_block(path, prefix, block, monkeypatch, tmp_path):
    assert block.language == "python", "Tutorial fences must be executable Python"
    monkeypatch.setenv("KESTRELUI_PLATFORM", "offscreen")
    monkeypatch.setenv("KESTRELUI_ANIMATIONS", "0")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    # PYTHONPATH may be relative to the checkout, including in the port scanner's child.
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(str(Path(p).resolve())
                                                  for p in os.environ.get("PYTHONPATH", "").split(os.pathsep)
                                                  if p))
    namespace = {"__name__": "__main__", "__file__": str(path)}
    real_exec = QApplication.exec
    executed = False

    def bounded_exec():
        nonlocal executed
        executed = True
        app = QApplication.instance()
        app.processEvents()
        windows = app.topLevelWidgets()
        assert any(widget.isVisible() and not grabWindow(widget).isNull() for widget in windows)
        if path.stem == "02-signals-and-slots":
            QTest.mouseClick(namespace["button"], Qt.LeftButton)
            assert namespace["total"].text() == "Total: 1"
        elif path.stem == "03-model-view":
            namespace["query"].setText("paper")
            assert namespace["proxy"].rowCount() == 1
        elif path.stem == "05-dialogs-and-settings":
            namespace["author"].setText("Field researcher")
            namespace["buttons"].button(QDialogButtonBox.Ok).click()
            assert namespace["settings"].value("author") == "Field researcher"
        elif path.stem == "04-custom-painting":
            namespace["slider"].setValue(25)
            assert namespace["card"]._fraction == 0.25
        elif path.stem == "06-styling":
            namespace["dark"].setChecked(False)
            assert app.palette() == kestrelLightPalette()
        elif path.stem == "08-designer-files":
            assert namespace["window"].message.text() == "Enter a notebook name to begin."
        elif path.stem == "09-style-sheets":
            window, approve = namespace["window"], namespace["approve"]
            assert window.styleSheet() == namespace["sheet"]
            approve.click()
            assert not approve.isEnabled()
            namespace["reset"].click()
            assert approve.isEnabled()
        elif path.stem == "10-accessibility":
            with namespace["AccessibilityObserver"]() as observer:
                namespace["advance"].click()
                assert any(event.type() == QAccessible.ValueChanged for event in observer.events)
        QTimer.singleShot(0, app.quit)
        return real_exec()

    monkeypatch.setattr(QApplication, "exec", staticmethod(bounded_exec))
    monkeypatch.setattr(QApplication, "exec_", staticmethod(bounded_exec))
    previous = QApplication.instance()
    try:
        for step in (*prefix, block):
            source = "\n" * (step.line - 1) + step.source
            exec(compile(source, str(path), "exec"), namespace)
        if block == code_blocks(path)[-1] or block == code_blocks(path)[-2]:
            assert executed
    finally:
        if path.stem == "08-designer-files" and "bundle" in namespace:
            QResource.unregisterResource(str(namespace["bundle"]))
        if path.stem == "10-accessibility" and "meter_factory" in namespace:
            QAccessible.removeFactory(namespace["meter_factory"])
        if "scratch" in namespace:
            namespace["scratch"].cleanup()
        app = QApplication.instance()
        if app is not None and app is not previous:
            delete(app)
