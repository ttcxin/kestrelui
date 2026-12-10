"""Exercise QtPy bindings and its non-native file chooser helper."""

from kestrelui.test import QTest, offscreen


def test_public_modules_and_dialog(library, tmp_path):
    qtpy = library("qtpy")
    from qtpy import QtCore, QtGui, QtWidgets, compat

    assert qtpy.API_NAME == "PyQt5"
    assert QtGui.QColor("#ad193b").name() == "#ad193b"

    class Source(QtCore.QObject):
        changed = QtCore.Signal(int)

        @QtCore.Slot(int)
        def record(self, value):
            self.received = value

    with offscreen() as app:
        source = Source()
        source.changed.connect(source.record)
        source.changed.emit(42)
        assert source.received == 42

        target = tmp_path / "report.txt"
        target.write_text("selected by QTest")

        def select():
            dialog = app.activeModalWidget()
            editor = dialog.findChild(QtWidgets.QLineEdit, "fileNameEdit")
            QTest.keyClicks(editor, target.name)
            QTest.keyClick(editor, QtCore.Qt.Key_Return)

        def cancel_on_timeout():
            if dialog := app.activeModalWidget():
                dialog.reject()

        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(cancel_on_timeout)
        timer.start(500)
        QtCore.QTimer.singleShot(0, select)
        assert compat.getopenfilename(basedir=str(tmp_path), filters="Text (*.txt)",
                                      options=QtWidgets.QFileDialog.DontUseNativeDialog) == (
            str(target), "Text (*.txt)"
        )
        timer.stop()
