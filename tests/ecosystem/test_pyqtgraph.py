"""Exercise pyqtgraph's raster plotting widgets and mouse interaction."""

from time import perf_counter

import pytest

from kestrelui.platform.base import WheelEvent
from kestrelui.test import QTest, offscreen


@pytest.fixture(scope="module")
def plotting(library):
    """Keep one application alive for pyqtgraph's process-wide view registry."""
    pg = library("pyqtgraph")
    with offscreen(2) as app:
        yield pg, app


def test_curve_and_interactions(plotting, tmp_path):
    pg, app = plotting
    import numpy as np
    from pyqtgraph.exporters import ImageExporter
    from PyQt5.QtCore import QPoint, QPointF, Qt
    from PyQt5.QtGui import QImage, QOpenGLContext
    from PyQt5.QtWidgets import QOpenGLWidget, QWidget

    from kestrelui.core import delete

    probe = QOpenGLContext()
    available = probe.create()
    delete(probe)
    # The viewport can own a GL context while scene painting remains raster.
    window = pg.PlotWidget()
    window.setViewport(QOpenGLWidget())
    if available:
        assert isinstance(window.viewport(), QOpenGLWidget)
        assert window.viewport().isValid()
    else:
        assert type(window.viewport()) is QWidget
    window.resize(700, 460)
    started = perf_counter()
    x = np.linspace(0, 20, 100_000)
    curve = window.plot(x, np.sin(x), pen="#36bdf5")
    view = window.getViewBox()
    marker = pg.InfiniteLine(pos=7, movable=True)
    view.addItem(marker)
    window.show()
    app.processEvents()
    assert curve.getData()[0].size == 100_000
    rendered = window.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
    pixels = np.frombuffer(rendered.constBits(), dtype=np.uint8).reshape(-1, 4)
    assert np.count_nonzero(np.all(pixels[:, :3] == (54, 189, 245), axis=1)) > 30
    assert curve.curve.getPath().elementCount() == 100_000
    print(f"100k point plot and first paint: {perf_counter() - started:.3f} s")

    vp = window.viewport()
    center = view.sceneBoundingRect().center()
    start = window.mapFromScene(center)
    before = view.viewRange()
    QTest.mousePress(vp, Qt.LeftButton, pos=start)
    QTest.mouseMove(vp, start + QPoint(20, 15))
    QTest.mouseRelease(vp, Qt.LeftButton, pos=start + QPoint(25, 15))
    assert view.viewRange() != before
    before = view.viewRange()[0]
    raw = vp.mapTo(window, start)
    app._platform.inject(WheelEvent(window.winId(), raw.x(), raw.y(), 0, 1, False, False, 0))
    app.processEvents()
    after = view.viewRange()[0]
    assert after[1] - after[0] < before[1] - before[0]
    pos = window.mapFromScene(view.mapViewToScene(QPointF(marker.value(), 0)))
    QTest.mouseMove(vp, pos, delay=30)
    QTest.mousePress(vp, Qt.LeftButton, pos=pos)
    QTest.mouseMove(vp, pos + QPoint(12, 0), delay=30)
    QTest.mouseMove(vp, pos + QPoint(25, 0), delay=30)
    QTest.mouseRelease(vp, Qt.LeftButton, pos=pos + QPoint(25, 0))
    assert marker.value() != 7
    target = tmp_path / "plot.png"
    ImageExporter(window.getPlotItem()).export(str(target))
    image = QImage(str(target))
    assert image.width() > 100
    assert len(set(bytes(image.constBits()))) > 8
    view.unregister()
    window.close()


def test_image_layout_and_parameters(plotting):
    pg, app = plotting
    import numpy as np
    from pyqtgraph.parametertree import Parameter, ParameterTree

    image = pg.ImageView()
    image.resize(640, 480)
    data = np.arange(64 * 96, dtype=np.uint8).reshape(64, 96)
    image.setImage(data)
    image.show()

    plots = pg.GraphicsLayoutWidget()
    plots.resize(700, 520)
    first, second = plots.addPlot(title="A"), plots.addPlot(title="B")
    first.plot([0, 3, 2, 4])
    broken = second.plot([4, 2, 1, 0], connect="pairs")
    plots.show()

    tree = ParameterTree()
    params = Parameter.create(name="Options", type="group", children=[
        {"name": "Samples", "type": "int", "value": 10},
        {"name": "Visible", "type": "bool", "value": True},
    ])
    tree.setParameters(params, showTop=False)
    tree.show()
    app.processEvents()
    assert image.getImageItem().qimage.width() == 64
    assert image.getImageItem().qimage.height() == 96
    assert plots.ci.getItem(0, 0) is not plots.ci.getItem(0, 1)
    assert broken.curve.getPath().elementCount() == 4
    group = tree.topLevelItem(0)
    assert [group.child(i).text(0) for i in range(group.childCount())] == ["Samples", "Visible"]
    assert group.child(0).childCount() == 0
    params.child("Samples").setValue(40)
    assert params["Samples"] == 40
    # Release registered view links while their menu widgets are still alive.
    for view in (first.getViewBox(), second.getViewBox(), image.getView(),
                 image.getRoiPlot().getViewBox(), image.getHistogramWidget().vb):
        view.unregister()
    for widget in (tree, plots, image):
        widget.close()
