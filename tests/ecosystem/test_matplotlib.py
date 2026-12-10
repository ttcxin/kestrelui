"""Exercise the Matplotlib GUI backend through an ordinary embedded canvas."""

from io import BytesIO

import pytest

from kestrelui.test import QTest, offscreen
from kestrelui.platform.base import WheelEvent


@pytest.mark.parametrize("backend,dpr", [("QtAgg", 1), ("Qt5Agg", 2)])
def test_embedded_canvas(library, backend, dpr, tmp_path):
    mpl = library("matplotlib")
    mpl.use(backend)
    from matplotlib.animation import FuncAnimation
    from matplotlib.figure import Figure
    from kestrelui.gui import kestrelDarkPalette
    from PyQt5.QtCore import QPoint, Qt
    from PyQt5.QtWidgets import QApplication, QDialog, QMainWindow

    canvas_type = mpl.backends.backend_registry.load_backend_module(backend).FigureCanvas
    from matplotlib.backends.backend_qtagg import NavigationToolbar2QT

    with offscreen(dpr) as app:
        if dpr == 2:
            app.setPalette(kestrelDarkPalette())
        figure = Figure()
        canvas = canvas_type(figure)
        axes = figure.subplots()
        axes.imshow([[0, 1], [2, 3]], extent=(0, 3, 0, 3), alpha=.3)
        line, = axes.plot([0, 1, 2, 3], [.5, 2, 1, 2.5], color="crimson")
        window = QMainWindow()
        window.setCentralWidget(canvas)
        toolbar = NavigationToolbar2QT(canvas, window)
        window.addToolBar(toolbar)
        window.resize(680, 440)
        window.show()
        canvas.draw()
        app.processEvents()
        assert canvas.device_pixel_ratio == dpr
        assert canvas.get_width_height(physical=True) == (canvas.width() * dpr, canvas.height() * dpr)
        window.resize(760, 500)
        app.processEvents()
        assert canvas.get_width_height()[0] >= 700

        def point(x, y):
            px, py = axes.transAxes.transform((x, y)) / dpr
            return QPoint(round(px), canvas.height() - round(py))

        start, end = point(.25, .25), point(.65, .7)
        seen = []
        for event_name in ("button_press_event", "motion_notify_event", "scroll_event"):
            canvas.mpl_connect(event_name, seen.append)
        QTest.mouseMove(canvas, start)
        raw = canvas.mapTo(window, start)
        app._platform.inject(WheelEvent(window.winId(), raw.x(), raw.y(), 0, 1, False, False, 0))
        app.processEvents()

        for label in ("Pan", "Zoom"):
            action = next(a for a in toolbar.actions() if a.text() == label)
            QTest.mouseClick(toolbar.widgetForAction(action))
            assert action.isChecked()
            old = axes.get_xlim()
            QTest.mousePress(canvas, Qt.LeftButton, pos=start)
            QTest.mouseMove(canvas, end)
            QTest.mouseRelease(canvas, Qt.LeftButton, pos=end)
            assert axes.get_xlim() != old
            QTest.mouseClick(toolbar.widgetForAction(action))
        assert {"button_press_event", "motion_notify_event", "scroll_event"} <= {e.name for e in seen}
        assert next(e for e in seen if e.name == "scroll_event").step == 1

        target = tmp_path / "figure.png"
        figure.savefig(target)
        assert target.read_bytes().startswith(b"\x89PNG")
        before = BytesIO()
        assert canvas.grab().save(before, "PNG")

        frames = []

        def advance(index):
            frames.append(index)
            line.set_ydata([.5, 2, 1, 2.5 - index / 60])
            return (line,)

        animation = FuncAnimation(figure, advance, init_func=lambda: (line,), frames=30,
                                  repeat=False, interval=1, blit=True)
        assert animation._blit
        for _ in range(10):
            if len(frames) >= 30:
                break
            QTest.qWait(100)
        assert frames == list(range(30))
        after = BytesIO()
        assert canvas.grab().save(after, "PNG")
        assert before.getvalue() != after.getvalue()

        options = next((a for a in toolbar.actions() if a.text() == "Customize"), None)
        if options is not None:
            QTest.mouseClick(toolbar.widgetForAction(options))
            app.processEvents()
            dialogs = [w for w in QApplication.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible()]
            assert dialogs
            for dialog in dialogs:
                dialog.reject()
        window.close()


@pytest.mark.parametrize("dpr", [1, 2])
def test_pick_key_bindings_and_toolbar_dialogs(library, dpr):
    mpl = library("matplotlib")
    mpl.use("QtAgg")
    from matplotlib import pyplot as plt
    from PyQt5.QtCore import QPoint, Qt
    from PyQt5.QtWidgets import QDialog, QDoubleSpinBox, QPushButton

    with offscreen(dpr) as app:
        try:
            fig, axes = plt.subplots()
            canvas = fig.canvas
            manager = canvas.manager
            line, = axes.plot([0, 1, 2], [0, 1, 0], "o-", picker=8)
            picked = []
            canvas.mpl_connect("pick_event", picked.append)
            manager.show()
            canvas.draw()
            app.processEvents()
            x, y = axes.transData.transform((1, 1)) / dpr
            QTest.mouseClick(canvas, Qt.LeftButton, pos=QPoint(round(x), canvas.height() - round(y)))
            assert picked[0].artist is line
            assert list(picked[0].ind) == [1]
            assert not any(g.get_visible() for g in axes.get_xgridlines())
            canvas.setFocus()
            QTest.keyClick(canvas, Qt.Key_G)
            assert all(g.get_visible() for g in axes.get_xgridlines())

            toolbar = manager.toolbar

            def open_dialog(action_name):
                action = next(action for action in toolbar.actions() if action.text() == action_name)
                QTest.mouseClick(toolbar.widgetForAction(action))
                return next(widget for widget in app.topLevelWidgets()
                            if isinstance(widget, QDialog) and widget.isVisible())

            options = open_dialog("Customize")
            assert options.windowTitle() == "Figure options"
            assert options.reject() is None
            subplots = open_dialog("Subplots")
            assert subplots.objectName() == "SubplotTool"
            spins = subplots.findChildren(QDoubleSpinBox)
            assert len(spins) == 6
            before = fig.subplotpars.top
            box = spins[0]
            box.lineEdit().setFocus()
            QTest.keyClick(box.lineEdit(), Qt.Key_Up)
            assert fig.subplotpars.top == pytest.approx(before + box.singleStep())
            close = next(button for button in subplots.findChildren(QPushButton)
                         if button.text() == "Close")
            QTest.mouseClick(close)
            assert not subplots.isVisible()
        finally:
            plt.close("all")
