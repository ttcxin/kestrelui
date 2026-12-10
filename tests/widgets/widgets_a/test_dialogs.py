"""Dialog lifecycle, navigation, suppression, and integration checks."""

import pytest

from kestrelui.core import QPoint, QRect, Qt, QTimer, delete
from kestrelui.gui import QColor, QFont, QIcon, QPixmap
from kestrelui.platform.base import ScreenInfo, ScreensChangedEvent, WindowFlags
from kestrelui.test import QSignalSpy, QTest, offscreen
from kestrelui.widgets import (
    QApplication, QCheckBox, QDesktopWidget, QErrorMessage, QFocusFrame, QLabel,
    QLineEdit, QListWidget, QMenu, QProgressBar, QProgressDialog, QPushButton,
    QRubberBand, QSplashScreen, QSystemTrayIcon, QVBoxLayout, QWhatsThis,
    QWidget, QWizard, QWizardPage,
)

from .test_controls import Clock


@pytest.fixture
def scene():
    clock = Clock()
    with offscreen(clock=clock) as app:
        app.setQuitOnLastWindowClosed(False)
        yield app, clock


@pytest.mark.parametrize("duration", [0, 100, 4000])
@pytest.mark.parametrize("modal", [False, True])
@pytest.mark.parametrize("auto_reset", [False, True])
@pytest.mark.parametrize("auto_close", [False, True])
@pytest.mark.parametrize("elapsed", [0, 100])
def test_progress_delay_completion(scene, duration, modal, auto_reset, auto_close, elapsed):
    app, clock = scene
    progress = QProgressDialog("Loading files", "Cancel", 0, 10)
    assert progress.minimumDuration() == 4000
    progress.setMinimumDuration(duration)
    progress.setModal(modal)
    progress.setAutoClose(auto_close)
    progress.setAutoReset(auto_reset)
    progress.setValue(0)
    assert progress.isVisible() == (duration == 0)
    clock.ms += elapsed
    app.processEvents()
    assert progress.isVisible() == (elapsed >= duration)
    progress.setValue(10)
    assert progress.value() == (-1 if auto_reset else 10)
    assert progress.isVisible() == (elapsed >= duration and not (auto_reset and auto_close))
    clock.ms += 5000
    app.processEvents()
    assert progress.isVisible() == (elapsed >= duration and not (auto_reset and auto_close))


@pytest.mark.parametrize("trigger", ["button", "escape", "close", "cancel"])
@pytest.mark.parametrize("open_with", ["receiver", "method", "no_slot"])
def test_progress_cancel_reset_and_open(scene, trigger, open_with):
    app, _ = scene
    progress = QProgressDialog()

    class Receiver(QWidget):
        called = 0

        def stop(self):
            self.called += 1
            assert progress.wasCanceled()

    receiver = Receiver()
    cancel = QSignalSpy(progress.canceled)
    if open_with == "receiver":
        progress.open(receiver, b"1stop()")
    elif open_with == "method":
        progress.open(receiver, receiver.stop)
    else:
        progress.open()
    app.processEvents()
    if trigger == "button":
        QTest.mouseClick(progress.findChild(QPushButton))
    elif trigger == "escape":
        QTest.keyClick(progress, Qt.Key_Escape)
    elif trigger == "close":
        progress.close()
    else:
        progress.cancel()
    signal = trigger != "cancel"
    assert len(cancel) == int(signal)
    assert receiver.called == int(signal and open_with != "no_slot")
    assert not progress.isVisible()
    assert progress.wasCanceled()
    progress.setValue(1)
    assert progress.value() == -1
    progress.reset()
    assert not progress.wasCanceled()
    progress.open()
    QTest.mouseClick(progress.findChild(QPushButton))
    assert receiver.called == int(signal and open_with != "no_slot")


def test_progress_modal_pumps_cancel_event(scene):
    app, _ = scene
    progress = QProgressDialog()
    progress.setMinimumDuration(0)
    progress.setModal(True)
    progress.setValue(0)
    QTimer.singleShot(0, lambda: QTest.mouseClick(progress.findChild(QPushButton)))
    progress.setValue(1)
    assert progress.wasCanceled()


def test_progress_replace_controls_and_range(scene):
    app, _ = scene
    dialog = QProgressDialog()
    bar, label = QProgressBar(), QLabel("Pending")
    dialog.setLabel(label)
    dialog.setBar(bar)
    dialog.setCancelButton(None)
    assert not dialog.findChildren(QPushButton)
    assert dialog.labelText() == "Pending"
    dialog.setMinimumDuration(0)
    dialog.setValue(3)
    assert bar.value() == 3
    dialog.setRange(10, 20)
    assert dialog.value() == 9
    assert not dialog.isVisible()


class _Page(QWizardPage):
    def __init__(self, title, mandatory=False, jump=None, validate=True):
        super().__init__()
        self.setTitle(title)
        self.setSubTitle(f"Configure {title.lower()}")
        self.calls = []
        self.valid = validate
        self.jump = jump
        self.entry = QLineEdit()
        QVBoxLayout(self).addWidget(self.entry)
        if mandatory:
            self.registerField(title + "*", self.entry)

    def initializePage(self):
        self.calls.append("initialize")

    def cleanupPage(self):
        self.calls.append("cleanup")
        super().cleanupPage()

    def validatePage(self):
        self.calls.append("validate")
        return self.valid

    def nextId(self):
        return super().nextId() if self.jump is None else self.jump


@pytest.mark.parametrize("platform", ["kde", "mac", "windows"])
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("skip", [False, True])
@pytest.mark.parametrize("validate", [False, True])
def test_wizard_required_input_and_validation(scene, monkeypatch, platform, direction, skip, validate):
    from kestrelui.gui import keysequence
    app, _ = scene
    monkeypatch.setattr(keysequence, "_platform_override", platform)
    wizard = QWizard()
    wizard.setLayoutDirection(direction)
    intro = _Page("Intro", True, 2 if skip else None, validate)
    assert wizard.addPage(intro) == 0
    wizard.addPage(_Page("Details"))
    wizard.addPage(_Page("Review"))
    wizard.setStepPanelVisible(True)
    wizard.show()
    app.processEvents()
    next_button = wizard.button(QWizard.NextButton)
    back_button = wizard.button(QWizard.BackButton)
    assert (back_button.x() < next_button.x()) == (direction == Qt.LeftToRight)
    assert not next_button.isEnabled()
    assert intro.calls == ["initialize"]
    assert intro.entry.hasFocus()
    complete = QSignalSpy(intro.completeChanged)
    QTest.keyClicks(intro.entry, "Apple")
    assert wizard.field("Intro") == "Apple"
    assert complete == [[]]
    assert next_button.isEnabled()
    QTest.mouseClick(next_button)
    assert intro.calls[-1] == "validate"
    assert wizard.currentId() == ((2 if skip else 1) if validate else 0)
    assert wizard.visitedPages() == ([0, 2 if skip else 1] if validate else [0])


@pytest.mark.parametrize("independent", [False, True])
@pytest.mark.parametrize("cancel", [False, True])
@pytest.mark.parametrize("early_finish", [False, True])
def test_wizard_options_and_back_cleanup(scene, independent, cancel, early_finish):
    app, _ = scene
    wizard = QWizard()
    first, last = _Page("First"), _Page("Last", True)
    wizard.addPage(first)
    wizard.addPage(last)
    wizard.setOption(QWizard.IndependentPages, independent)
    wizard.setOption(QWizard.NoCancelButton, not cancel)
    wizard.setOption(QWizard.HaveFinishButtonOnEarlyPages, early_finish)
    wizard.setOption(QWizard.NoBackButtonOnStartPage)
    wizard.setOption(QWizard.HaveHelpButton)
    wizard.show()
    app.processEvents()
    assert wizard.button(QWizard.BackButton).isHidden()
    assert wizard.button(QWizard.CancelButton).isVisible() == cancel
    assert wizard.button(QWizard.FinishButton).isVisible() == early_finish
    assert not wizard.button(QWizard.FinishButton).isEnabled()
    help_requested = QSignalSpy(wizard.helpRequested)
    QTest.mouseClick(wizard.button(QWizard.HelpButton))
    assert help_requested == [[]]
    QTest.mouseClick(wizard.button(QWizard.NextButton))
    wizard.setField("Last", "done")
    assert wizard.button(QWizard.FinishButton).isEnabled()
    QTest.mouseClick(wizard.button(QWizard.BackButton))
    assert wizard.currentPage() is first
    assert last.entry.text() == ("done" if independent else "")
    assert last.calls == (["initialize"] if independent else ["initialize", "cleanup"])
    QTest.mouseClick(wizard.button(QWizard.NextButton))
    assert last.calls.count("initialize") == (1 if independent else 2)


@pytest.mark.parametrize("style", [QWizard.ClassicStyle, QWizard.ModernStyle, QWizard.MacStyle])
@pytest.mark.parametrize("method", ["exec", "exec_"])
def test_wizard_finish_modal(scene, style, method):
    app, _ = scene
    wizard = QWizard()
    wizard.setWizardStyle(style)
    page = _Page("Summary")
    wizard.setPage(42, page)
    wizard.setStartId(42)
    wizard.setButtonText(QWizard.FinishButton, "Apply")
    page.setButtonText(QWizard.FinishButton, "Save")
    button = wizard.button(QWizard.FinishButton)
    accepted = QSignalSpy(wizard.accepted)
    QTimer.singleShot(0, lambda: QTest.mouseClick(button))
    assert getattr(wizard, method)() == wizard.Accepted
    assert wizard.wizardStyle() == style
    assert button.text() == "Save"
    assert page.calls == ["initialize", "validate"]
    assert accepted == [[]]


def test_wizard_remove_current_page_and_reset_start(scene):
    app, _ = scene
    wizard = QWizard()
    wizard.setPage(2, _Page("Start"))
    wizard.setPage(4, _Page("Middle"))
    wizard.setPage(8, _Page("Finish"))
    wizard.setStartId(4)
    wizard.show()
    wizard.next()
    change = QSignalSpy(wizard.currentIdChanged)
    removed = QSignalSpy(wizard.pageRemoved)
    wizard.removePage(8)
    assert wizard.currentId() == 4
    wizard.removePage(4)
    assert wizard.currentId() == wizard.startId() == 2
    assert removed == [[8], [4]]
    assert change == [[4], [2]]


@pytest.mark.parametrize("use_type", [False, True])
@pytest.mark.parametrize("dismissal", ["ok", "escape", "close"])
@pytest.mark.parametrize("suppress", [False, True])
def test_error_queue_and_suppression(scene, use_type, dismissal, suppress):
    app, _ = scene
    dialog = QErrorMessage()
    dialog.showMessage("First", "sample" if use_type else None)
    dialog.showMessage("Second" if use_type else "First", "sample" if use_type else None)
    dialog.showMessage("Final", "another" if use_type else None)
    app.processEvents()
    checkbox = dialog.findChild(QCheckBox)
    label = dialog.findChild(QLabel)
    if suppress:
        QTest.mouseClick(checkbox)
        assert not checkbox.isChecked()
    if dismissal == "ok":
        QTest.mouseClick(dialog.findChild(QPushButton))
    elif dismissal == "escape":
        QTest.keyClick(dialog, Qt.Key_Escape)
    else:
        dialog.close()
    assert label.text() == ("Final" if suppress else "Second" if use_type else "First")
    assert dialog.isVisible() and checkbox.isChecked()


def test_error_log_handler_hook(scene, monkeypatch):
    from kestrelui import core
    app, _ = scene
    installed = []
    monkeypatch.setattr(core, "qInstallMessageHandler", installed.append, raising=False)
    handler = QErrorMessage.qtHandler()
    assert QErrorMessage.qtHandler() is handler and len(installed) == 1
    installed[0](0, None, "Logged message")
    assert handler.isVisible() and handler.findChild(QLabel).text() == "Logged message"


@pytest.mark.parametrize("alignment", [Qt.AlignTop | Qt.AlignLeft, Qt.AlignCenter, Qt.AlignBottom | Qt.AlignRight])
@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("close", ["click", "finish", "schedule"])
def test_splash_pixmap_message_and_dismissal(alignment, dpr, close):
    with offscreen(dpr=dpr) as app:
        app.setQuitOnLastWindowClosed(False)
        pixmap = QPixmap(200 * dpr, 120 * dpr)
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(QColor("navy"))
        splash = QSplashScreen(pixmap)
        splash.show()
        app.processEvents()
        assert splash.width() == 200 and splash.height() == 120
        assert splash._platform_window.flags & WindowFlags.SKIP_TASKBAR
        assert splash._platform_window.flags & WindowFlags.FRAMELESS
        initial = splash.grab().toImage()
        changes = QSignalSpy(splash.messageChanged)
        splash.showMessage("Loading", alignment, QColor("white"))
        assert initial.constBits() != splash.grab().toImage().constBits()
        splash.clearMessage()
        assert changes == [["Loading"], [""]]
        assert initial.constBits() == splash.grab().toImage().constBits()
        if close == "click":
            QTest.mouseClick(splash)
        else:
            target = QWidget()
            if close == "finish":
                target.show()
            splash.finish(target)
            if close == "schedule":
                assert splash.isVisible()
                target.show()
        assert not splash.isVisible()


@pytest.mark.parametrize("mode", [QListWidget.ExtendedSelection, QListWidget.MultiSelection])
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("scope", [QListWidget.SelectItems, QListWidget.SelectRows, QListWidget.SelectColumns])
def test_view_blank_space_drag_uses_rubber_band(scene, mode, direction, scope):
    app, _ = scene
    view = QListWidget()
    view.setLayoutDirection(direction)
    view.addItems(["One", "Two", "Three"])
    view.setSelectionMode(mode)
    view.setSelectionBehavior(scope)
    view.resize(270, 220)
    view.show()
    app.processEvents()
    viewport = view.viewport()
    QTest.mousePress(viewport, pos=QPoint(8, 150))
    QTest.mouseMove(viewport, pos=QPoint(90, 35))
    band = view.findChild(QRubberBand)
    assert band is not None and band.isVisible()
    assert band.shape() == QRubberBand.Rectangle
    actual = [index.row() for index in view.selectedIndexes()]
    assert actual == ([0, 1, 2] if scope == QListWidget.SelectColumns else [1, 2])
    QTest.mouseRelease(viewport, pos=QPoint(90, 35))
    assert not band.isVisible()


def test_desktop_work_area_and_screen_change(scene):
    app, _ = scene
    platform = app._platform
    platform._screens = [
        ScreenInfo((0, 0, 500, 400), (0, 0, 500, 370), 1, 60, "left"),
        ScreenInfo((500, 0, 500, 400), (500, 20, 500, 380), 2, 60, "right"),
    ]
    platform.inject(ScreensChangedEvent())
    app.processEvents()
    desktop = QApplication.desktop()
    assert isinstance(desktop, QDesktopWidget) and desktop is app.desktop()
    assert desktop.screenCount() == 2 and desktop.primaryScreen() == 0
    assert desktop.screenNumber(QPoint(501, 10)) == 1
    assert desktop.screenGeometry(1) == QRect(500, 0, 500, 400)
    assert desktop.screen(1).geometry() == desktop.screenGeometry(1)
    window = QWidget()
    window.setGeometry(650, 50, 100, 80)
    assert desktop.availableGeometry(window) == QRect(500, 20, 500, 380)
    resized, work = QSignalSpy(desktop.resized), QSignalSpy(desktop.workAreaResized)
    platform._screens[1] = ScreenInfo((500, 0, 600, 400), (500, 0, 600, 360), 2, 60, "right")
    platform.inject(ScreensChangedEvent())
    app.processEvents()
    assert resized == work == [[1]]
    assert desktop.screen(1).geometry() == QRect(500, 0, 600, 400)


@pytest.mark.parametrize("visible", [False, True])
@pytest.mark.parametrize("icon", list(QSystemTrayIcon.MessageIcon))
def test_tray_state_without_platform_support(scene, visible, icon):
    app, _ = scene
    assert not QSystemTrayIcon.supportsMessages()
    assert not QSystemTrayIcon.isSystemTrayAvailable()
    tray = QSystemTrayIcon()
    tray.setVisible(visible)
    menu = QMenu()
    tray.setContextMenu(menu)
    tray.setToolTip("Import status")
    pixmap = QPixmap(16, 16)
    pixmap.fill(QColor("green"))
    tray.setIcon(QIcon(pixmap))
    activated, clicked = QSignalSpy(tray.activated), QSignalSpy(tray.messageClicked)
    tray.showMessage("Imported", "Three files", icon, 500)
    assert tray.isVisible() == visible and tray.geometry().isEmpty()
    assert tray.toolTip() == "Import status" and not tray.icon().isNull()
    assert tray.contextMenu() is menu
    delete(menu)
    assert tray.contextMenu() is None
    assert not activated and not clicked


@pytest.mark.parametrize("method", ["keyboard", "action", "direct"])
@pytest.mark.parametrize("text", ["<b>Help title</b><p>Help text</p>", "Unbroken" * 75])
def test_context_help(scene, method, text):
    app, _ = scene
    window = QWidget()
    layout = QVBoxLayout(window)
    entry = QLineEdit()
    entry.setWhatsThis(text)
    layout.addWidget(entry)
    window.show()
    app.processEvents()
    if method == "keyboard":
        QTest.keyClick(window, Qt.Key_F1, Qt.ShiftModifier)
    elif method == "action":
        action = QWhatsThis.createAction(window)
        action.trigger()
        assert QWhatsThis.inWhatsThisMode() and action.isChecked()
        QTest.mouseClick(entry)
        assert not QWhatsThis.inWhatsThisMode() and not action.isChecked()
    else:
        QWhatsThis.showText(window.pos(), text, entry)
    assert app._whats_this_help.tips.is_visible()
    bubble = app._whats_this_help.tips._bubble
    assert bubble.width() <= 320
    QWhatsThis.hideText()
    assert not bubble.isVisible()


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("event", ["move", "hide", "delete"])
def test_focus_frame_tracks_target(dpr, event):
    with offscreen(dpr=dpr) as app:
        host = QWidget()
        host.resize(240, 130)
        button = QPushButton("Target", host)
        button.setGeometry(20, 30, 100, 32)
        host.show()
        app.processEvents()
        before = host.grab().toImage()
        frame = QFocusFrame()
        frame.setWidget(button)
        assert frame.widget() is button
        assert frame.geometry() == QRect(17, 27, 106, 38)
        assert host.grab().toImage().constBits() != before.constBits()
        if event == "move":
            button.move(40, 50)
            assert frame.geometry() == QRect(37, 47, 106, 38)
        elif event == "hide":
            button.hide()
            assert not frame.isVisible()
        else:
            delete(button)
            assert frame.widget() is None and not frame.isVisible()


def test_splash_accepts_owner_and_screen_overloads(scene):
    app, _ = scene
    pixmap = QPixmap(120, 50)
    owner = QWidget()
    splash = QSplashScreen(owner, pixmap)
    assert splash.parentWidget() is owner
    assert splash.isWindow()
    screen = app.primaryScreen()
    placed = QSplashScreen(screen, pixmap)
    placed.show()
    assert placed.geometry().center() == screen.availableGeometry().center()


@pytest.mark.parametrize("name,writable,initial,updated", [
    ("autoClose", True, True, False), ("minimumDuration", True, 4000, 10),
    ("value", True, -1, 3), ("wasCanceled", False, False, True),
])
def test_progress_meta_properties(scene, name, writable, initial, updated):
    progress = QProgressDialog()
    assert progress.property(name) == initial
    assert progress.setProperty(name, updated) is writable
    assert progress.property(name) == (updated if writable else initial)


@pytest.mark.parametrize("mode,modifiers", [
    (QListWidget.ExtendedSelection, Qt.ControlModifier),
    (QListWidget.MultiSelection, Qt.NoModifier),
])
def test_rubber_band_replaces_toggled_range_as_drag_shrinks(scene, mode, modifiers):
    app, _ = scene
    view = QListWidget()
    view.addItems(["One", "Two", "Three"])
    view.setSelectionMode(mode)
    view.item(1).setSelected(True)
    view.resize(250, 180)
    view.show()
    app.processEvents()
    viewport = view.viewport()
    QTest.mousePress(viewport, modifier=modifiers, pos=QPoint(8, 150))
    QTest.mouseMove(viewport, pos=QPoint(90, 12))
    assert [index.row() for index in view.selectedIndexes()] == [0, 2]
    QTest.mouseMove(viewport, pos=QPoint(90, 68))
    assert [index.row() for index in view.selectedIndexes()] == [1, 2]
    QTest.mouseRelease(viewport, modifier=modifiers, pos=QPoint(90, 68))
    assert [index.row() for index in view.selectedIndexes()] == [1, 2]
