import pytest

from kestrelui.core import QPoint, QRect, Qt
from kestrelui.gui import QColor, QImage, QPainter, QRegion
from kestrelui.gui.events import QPaintEvent
from kestrelui.test import grabWindow
from kestrelui.widgets import QWidget


class Block(QWidget):
    def __init__(self, color, parent=None):
        super().__init__(parent)
        self.color = QColor(color)
        self.damage = []

    def paintEvent(self, event):
        self.damage.append(event.region())
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), self.color)


@pytest.mark.parametrize("offscreen", [1, 1.25, 1.5, 2, 3], indirect=True)
@pytest.mark.parametrize("color", ["#336699", "#ff0000", "#35a553", "#000088"])
def test_grab_at_dpr(offscreen, color):
    block = Block(color)
    block.resize(48, 40)
    block.show()
    pixmap = block.grab()
    dpr = block.devicePixelRatio()
    assert pixmap.devicePixelRatio() == dpr
    assert (pixmap.width(), pixmap.height()) == (48 * dpr, 40 * dpr)
    assert pixmap.toImage().pixelColor(pixmap.width() // 2, pixmap.height() // 2) == QColor(color)


@pytest.mark.parametrize("damage", [(), (0, 0, 12, 9), (QRect(2, 5, 3, 4),),
                                   (QRegion(QRect(1, 1, 3, 3)),)])
def test_damage_coalescing(offscreen, damage):
    root = Block("blue")
    root.resize(60, 40)
    root.show()
    offscreen.processEvents()
    offscreen.processEvents()
    root.damage.clear()
    native = root._platform_window
    initial = native.flushCount
    root.update(*damage)
    root.update(*damage)
    assert native.flushCount == initial
    offscreen.processEvents()
    assert native.flushCount == initial + 1
    assert len(root.damage) == 1


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("reorder", ["none", "raise", "lower", "stack"])
def test_clip_and_stacking(offscreen, reorder):
    root = Block("white")
    root.resize(60, 60)
    parent = Block("green", root)
    parent.setGeometry(5, 5, 30, 30)
    red = Block("red", parent)
    red.setGeometry(5, 5, 50, 50)
    blue = Block("blue", parent)
    blue.setGeometry(10, 10, 50, 50)
    root.show()
    if reorder == "raise":
        red.raise_()
    elif reorder == "lower":
        blue.lower()
    elif reorder == "stack":
        blue.stackUnder(red)
    offscreen.processEvents()
    image = grabWindow(root)
    dpr = int(root.devicePixelRatio())
    assert image.pixelColor(20 * dpr, 20 * dpr) == QColor("blue" if reorder == "none" else "red")
    assert image.pixelColor(36 * dpr, 36 * dpr) == QColor("white")
    assert image.pixelColor(7 * dpr, 7 * dpr) == QColor("green")


def test_disconnected_damage(offscreen):
    root = Block("blue")
    root.show()
    offscreen.processEvents()
    offscreen.processEvents()
    root.damage.clear()
    region = QRegion(QRect(1, 1, 1, 1)) | QRegion(QRect(3, 3, 2, 2))
    root.repaint(region)
    assert root.damage == [region]
    assert isinstance(QPaintEvent(QRect(1, 2, 3, 4)).region(), QRegion)


def test_painter_lifetime_and_logical_viewport(offscreen):
    class Recorder(QWidget):
        def paintEvent(self, event):
            self.painter = QPainter(self)
            assert self.painter.viewport() == self.rect()
            assert self.painter.font() == self.font()

    root = Recorder()
    root.resize(20, 30)
    with pytest.warns(RuntimeWarning, match="paintEvent"):
        assert not QPainter(root).isActive()
    root.show()
    offscreen.processEvents()
    assert not root.painter.isActive()


@pytest.mark.parametrize("clip", [None, QRegion(QRect(5, 5, 10, 10))])
def test_render_to_transformed_device(offscreen, clip):
    root = Block("red")
    root.resize(20, 20)
    image = QImage(75, 75, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        painter.translate(10, 10)
        painter.scale(2, 2)
        root.render(painter, QPoint(5, 5), clip)
    assert image.pixelColor(20, 20) == QColor("red")
    assert image.pixelColor(19, 19).alpha() == 0
    assert image.pixelColor(40, 40).alpha() == (0 if clip else 255)


def test_translucent_window_and_disabled_updates(offscreen):
    root = QWidget()
    root.resize(40, 40)
    root.setAttribute(Qt.WA_TranslucentBackground)
    child = Block("red", root)
    child.resize(20, 20)
    root.show()
    offscreen.processEvents()
    offscreen.processEvents()
    assert grabWindow(root).pixelColor(25, 25).alpha() == 0
    assert grabWindow(root).pixelColor(10, 10) == QColor("red")
    root.setUpdatesEnabled(False)
    flushes = root._platform_window.flushCount
    child.repaint()
    assert root._platform_window.flushCount == flushes
    root.setUpdatesEnabled(True)
    child.hide()
    offscreen.processEvents()
    assert grabWindow(root).pixelColor(10, 10).alpha() == 0
