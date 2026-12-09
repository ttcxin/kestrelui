"""Switch grouped actions and preserve a tabified control-room workspace."""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QAction, QActionGroup, QApplication, QDockWidget, QLabel, QMainWindow, QMenu, QShortcut,
    QSystemTrayIcon, QToolBar, QToolButton,
)


class Window(QMainWindow):
    """Expose the same exclusive operating modes in the menu and toolbar."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Dock command")
        self.setCentralWidget(QLabel("Harbor status"))
        self.mode = QLabel("Idle")
        self.tray_status = QLabel("Tray ready" if QSystemTrayIcon.isSystemTrayAvailable() else "Window controls")
        self.statusBar().addPermanentWidget(self.mode)
        self.statusBar().addPermanentWidget(self.tray_status)
        self.group = QActionGroup(self)
        self.group.setExclusive(True)
        self.toolbar = QToolBar("Modes", self)
        self.toolbar.setObjectName("operations")
        self.addToolBar(self.toolbar)
        menu = self.menuBar().addMenu("Operating mode")
        self.actions_by_name = {}
        for name in ("Intake", "Dispatch", "Clearance", "Inspection", "Maintenance", "Reports"):
            action = QAction(name, self)
            action.setCheckable(True)
            self.group.addAction(action)
            menu.addAction(action)
            self.toolbar.addAction(action)
            action.toggled.connect(lambda checked, mode=name: self.change_mode(checked, mode))
            self.actions_by_name[name] = action
        self.last_action = None
        self.group.triggered.connect(lambda action: setattr(self, "last_action", action))
        self.dispatch = QShortcut(QKeySequence("Ctrl+D"), self)
        self.dispatch.setContext(Qt.WindowShortcut)
        self.dispatch.activated.connect(self.actions_by_name["Dispatch"].trigger)
        self.signals_dock = self.add_panel("Signals")
        self.log_dock = self.add_panel("Log")
        self.tabifyDockWidget(self.signals_dock, self.log_dock)

    def add_panel(self, title):
        dock = QDockWidget(title, self)
        dock.setObjectName(title.lower())
        dock.setWidget(QLabel(f"{title} feed"))
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        return dock

    def change_mode(self, checked, mode):
        if checked:
            self.mode.setText(mode)


def exercise(window):
    """Use a toolbar action and shortcut, then check the workspace snapshot."""
    action = window.actions_by_name["Intake"]
    QTest.mouseClick(window.toolbar.widgetForAction(action), Qt.LeftButton)
    assert action.isChecked()
    assert window.last_action is action
    QTest.keyClick(window, Qt.Key_D, Qt.ControlModifier)
    assert not action.isChecked()
    assert window.mode.text() == "Dispatch"
    if not QSystemTrayIcon.isSystemTrayAvailable():
        assert window.tray_status.text() == "Window controls"
    assert window.tabifiedDockWidgets(window.signals_dock) == [window.log_dock]
    state = window.saveState(3)
    window.addDockWidget(Qt.LeftDockWidgetArea, window.log_dock)
    assert window.restoreState(state, 3)
    assert window.dockWidgetArea(window.log_dock) == Qt.RightDockWidgetArea
    assert window.tabifiedDockWidgets(window.signals_dock) == [window.log_dock]
    window.resize(310, window.height())
    QTest.qWait(20)
    reports = window.actions_by_name["Reports"]
    action_buttons = [window.toolbar.widgetForAction(action) for action in window.toolbar.actions()]
    assert not window.toolbar.widgetForAction(reports).isVisible()
    extension, = [button for button in window.toolbar.findChildren(QToolButton)
                  if button not in action_buttons and button.isVisible()]
    QTest.mouseClick(extension, Qt.LeftButton)
    popup = QApplication.activePopupWidget()
    assert isinstance(popup, QMenu) and reports in popup.actions()
    QTest.mouseClick(popup, Qt.LeftButton, pos=popup.actionGeometry(reports).center())
    assert window.mode.text() == "Reports"


def main():
    """Launch the tool and optionally run its headless interaction script."""
    import argparse
    import sys

    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options, qt_options = parser.parse_known_args()
    app = QApplication([sys.argv[0], *qt_options])
    window = Window()
    window.resize(520, 360)
    window.show()
    if options.frames:
        QTest.qWait(10)
        exercise(window)
        remaining = options.frames
        clock = QTimer(window)

        def finish_frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                clock.stop()
                window.close()
                app.quit()

        clock.timeout.connect(finish_frame)
        clock.start(1)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
