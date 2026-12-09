"""Run every Python fence in the tutorials through the offscreen event loop."""

import os
from pathlib import Path

import pytest

from kiteui.QtCore import QTimer, Qt, delete
from kiteui.QtWidgets import QApplication, QDialogButtonBox
from kiteui.test import QTest, grabWindow
from tools.docs.markup import CodeBlock, blocks


TUTORIALS = sorted((Path(__file__).resolve().parents[2] / "docs/tutorials").glob("*.md"))


def tutorial_blocks():
    """Collect executable blocks with line numbers for meaningful failures."""
    for path in TUTORIALS:
        for block in blocks(path.read_text(encoding="utf-8")):
            if isinstance(block, CodeBlock):
                yield pytest.param(path, block, id=f"{path.stem}:{block.line}")


def test_seven_tutorials_have_code():
    assert len(TUTORIALS) == 7
    assert all(any(isinstance(item, CodeBlock) for item in blocks(path.read_text(encoding="utf-8")))
               for path in TUTORIALS)


@pytest.mark.parametrize("path,block", tuple(tutorial_blocks()))
def test_tutorial_block(path, block, monkeypatch, tmp_path):
    assert block.language == "python", "Tutorial fences must be executable Python"
    monkeypatch.setenv("KITEUI_PLATFORM", "offscreen")
    monkeypatch.setenv("KITEUI_ANIMATIONS", "0")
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

    def bounded_exec():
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
        elif path.stem == "06-styling" and hasattr(namespace["window"], "styleSheet"):
            assert namespace["window"].styleSheet() == namespace["sheet"]
        QTimer.singleShot(0, app.quit)
        return real_exec()

    monkeypatch.setattr(QApplication, "exec", staticmethod(bounded_exec))
    monkeypatch.setattr(QApplication, "exec_", staticmethod(bounded_exec))
    previous = QApplication.instance()
    try:
        source = "\n" * (block.line - 1) + block.source
        exec(compile(source, str(path), "exec"), namespace)
    finally:
        app = QApplication.instance()
        if app is not None and app is not previous:
            delete(app)
