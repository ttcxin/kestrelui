"""Exercise application components through their normal entry points."""

from kestrelui.core import Qt, QTimer
from kestrelui.test import QTest
from kestrelui.widgets import QDockWidget, QInputDialog, QLabel, QMainWindow, QMessageBox


def test_application_shell(app):
    win = QMainWindow()
    menu = win.menuBar().addMenu("&File")
    calls = []
    action = menu.addAction("Save", lambda: calls.append("save"), "Ctrl+S")
    bar = win.addToolBar("Edit")
    bar.addAction(action)
    win.setCentralWidget(QLabel("Body"))
    win.statusBar().showMessage("Ready")
    dock = QDockWidget("Dock")
    dock.setWidget(QLabel("dock"))
    win.addDockWidget(Qt.RightDockWidgetArea, dock)
    win.show()
    app.processEvents()
    QTest.keyClick(win, Qt.Key_S, Qt.ControlModifier)
    assert calls == ["save"]
    QTest.keyClick(win, Qt.Key_F, Qt.AltModifier)
    assert app.activePopupWidget() is menu
    QTest.keyClick(menu, Qt.Key_Escape)
    assert app.activePopupWidget() is None
    state = win.saveState()
    win.addDockWidget(Qt.LeftDockWidgetArea, dock)
    assert win.restoreState(state)
    assert win.dockWidgetArea(dock) == Qt.RightDockWidgetArea


def test_modal_input_and_question(app):
    win = QMainWindow()
    win.show()

    def enter_question():
        modal = app.activeModalWidget()
        assert isinstance(modal, QMessageBox)
        QTest.keyClick(modal, Qt.Key_Return)

    QTimer.singleShot(0, enter_question)
    assert QMessageBox.question(win, "Question", "Proceed?", QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) == QMessageBox.No

    def edit_int():
        modal = app.activeModalWidget()
        assert isinstance(modal, QInputDialog)
        QTest.keyClicks(modal, "7")
        QTest.keyClick(modal, Qt.Key_Return)

    QTimer.singleShot(0, edit_int)
    assert QInputDialog.getInt(win, "t", "l", 5, 0, 10) == (7, True)
