"""Drive complete windows from three permissively licensed PyPI wheels."""

import runpy

from kestrelui.core import QEventLoop, QPoint, Qt, QTimer
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QApplication, QLineEdit, QPushButton, QTextEdit, QTreeWidget


def _frames(window, count=4):
    """Render successive timer frames and verify that the window stays drawable."""
    loop = QEventLoop()
    timer = QTimer()
    frames = []

    def frame():
        frames.append(window.grab())
        if len(frames) >= count:
            loop.quit()

    timer.timeout.connect(frame)
    timer.start(16)
    loop.exec()
    timer.stop()
    assert window.isVisible()
    assert len(frames) == count and all(not image.isNull() for image in frames)


def test_qtpynodeeditor_style_example(library, tmp_path):
    library("qtpynodeeditor")
    from qtpynodeeditor.examples.style import main

    with offscreen() as app:
        scene, view, _ = main(app)
        view.show()
        _frames(view)
        path = tmp_path / "diagram.flow"
        scene.save(path)
        scene.clear_scene()
        assert not scene.nodes

        def select_file():
            dialog = app.activeModalWidget()
            editor = dialog.findChild(QLineEdit, "fileNameEdit")
            QTest.keyClicks(editor, str(path))
            QTest.keyClick(editor, Qt.Key_Return)

        def dismiss_file_dialog():
            if dialog := app.activeModalWidget():
                dialog.reject()

        QTimer.singleShot(0, select_file)
        watchdog = QTimer()
        watchdog.setSingleShot(True)
        watchdog.timeout.connect(dismiss_file_dialog)
        watchdog.start(1000)
        scene.load()
        watchdog.stop()
        assert len(scene.nodes) == 1

        def select_model():
            popup = app.activePopupWidget()
            tree = popup.findChild(QTreeWidget)
            field = popup.findChild(QLineEdit)
            QTest.keyClicks(field, "MyData")
            model = tree.topLevelItem(0).child(0)
            QTest.mouseClick(tree.viewport(), pos=tree.visualItemRect(model).center())

        def dismiss_popup():
            if popup := app.activePopupWidget():
                popup.close()

        watchdog.timeout.disconnect(dismiss_file_dialog)
        watchdog.timeout.connect(dismiss_popup)
        watchdog.start(1000)
        QTimer.singleShot(30, select_model)
        QTest.mouseClick(view.viewport(), Qt.RightButton, pos=QPoint(60, 60))
        watchdog.stop()
        assert len(scene.nodes) == 2
        _frames(view)


def test_guietta_sum_demo(library, monkeypatch):
    with offscreen() as app:
        library("guietta")
        def play():
            window = next(widget for widget in app.topLevelWidgets() if widget.isVisible())
            _frames(window)
            entries = window.findChildren(QLineEdit)
            for entry, text in zip(entries, ("12.5", "3.25"), strict=True):
                QTest.mouseClick(entry)
                QTest.keyClicks(entry, text)
            calculate = next(button for button in window.findChildren(QPushButton)
                             if button.text() == "Calculate")
            QTest.mouseClick(calculate)
            return 0

        monkeypatch.setattr(QApplication, "exec_", staticmethod(play))
        gui = runpy.run_module("guietta.examples.sum_events")["gui"]
        assert float(gui.result) == 15.75
        _frames(gui.window())


def test_pyqt5_math_widget_formula_dialog(library):
    package = library("pyqt5_math_widget")

    with offscreen(2):
        dialog = package.MathDialog(initial_text="x")
        dialog.show()
        _frames(dialog)
        canvas = dialog.focusWidget()
        assert canvas is not None
        QTest.keyClick(canvas, Qt.Key_End)
        QTest.keyClicks(canvas, "+2")
        assert dialog.result_text() == "x+2"
        assert "x+2" in dialog.findChild(QTextEdit).toPlainText()
        QTest.keyClick(canvas, Qt.Key_Z, Qt.ControlModifier)
        assert dialog.result_text() == "x+"
        QTest.keyClick(canvas, Qt.Key_Y, Qt.ControlModifier)
        assert dialog.result_text() == "x+2"
        accept = next(button for button in dialog.findChildren(QPushButton)
                      if button.text() == "Insert")
        QTest.mouseClick(accept)
        assert dialog.result() == dialog.Accepted
        assert dialog.result_sympy() == "x+2"
