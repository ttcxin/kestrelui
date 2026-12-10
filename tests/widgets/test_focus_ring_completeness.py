"""Compare the overlay with the style's ring raster across controls and themes."""

import numpy as np
import pytest

from kestrelui.core import QPoint, QRectF, Qt
from kestrelui.gui import (
    QPainter, QPainterPath, QStandardItem, QStandardItemModel, kestrelDarkPalette, kestrelLightPalette,
)
from kestrelui.test import QTest, grabWindow, offscreen
from kestrelui.widgets import (
    QAbstractButton, QAbstractScrollArea, QAbstractSlider, QAbstractSpinBox, QCalendarWidget,
    QCheckBox, QComboBox, QCommandLinkButton, QDateEdit, QDateTimeEdit, QDial, QDoubleSpinBox,
    QFontComboBox, QGraphicsView, QGroupBox, QKeySequenceEdit, QLabel, QLineEdit, QListView,
    QPlainTextEdit, QPushButton, QRadioButton, QScrollArea, QScrollBar, QSlider, QSpinBox, QSplitter,
    QStyle, QTabBar, QTableView, QTabWidget, QTextBrowser, QTextEdit, QTimeEdit, QToolButton, QTreeView,
    QWidget,
)
from kestrelui.widgets.style.kestrel._base import FOCUS_OFFSET, FOCUS_WIDTH


_CONTROLS = (
    QAbstractButton, QPushButton, QCommandLinkButton, QToolButton, QCheckBox, QRadioButton, QLabel, QLineEdit,
    QAbstractSpinBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit,
    QKeySequenceEdit, QComboBox, "editable combo", QFontComboBox, QAbstractSlider, QSlider, QDial,
    QTabBar, QTabWidget, QSplitter, QCalendarWidget,
    QListView, QTreeView, QTableView, QGroupBox, QScrollBar, QAbstractScrollArea, QScrollArea,
    QPlainTextEdit, QTextEdit, QTextBrowser, QGraphicsView,
)


def _control(parent, kind):
    if kind in (QSlider, QScrollBar):
        widget = kind(Qt.Horizontal, parent)
    elif kind == "editable combo":
        widget = QComboBox(parent)
        widget.setEditable(True)
    else:
        widget = kind(parent)

    if isinstance(widget, QComboBox) and kind is not QFontComboBox:
        widget.addItems(["First", "Second"])
    if isinstance(widget, (QCheckBox, QRadioButton, QPushButton)):
        widget.setText("Choice")
    if kind is QLabel:
        widget.setText('<a href="#choice">Choice</a>')
        widget.setTextInteractionFlags(Qt.LinksAccessibleByKeyboard)
    if isinstance(widget, QGroupBox):
        widget.setTitle("Options")
        widget.setCheckable(True)
    if isinstance(widget, QTabBar):
        widget.addTab("First")
        widget.addTab("Second")
    if kind is QTabWidget:
        widget.addTab(QWidget(), "First")
        widget.addTab(QWidget(), "Second")
    if kind is QSplitter:
        widget.addWidget(QWidget())
        widget.addWidget(QWidget())
        widget.handle(1).setFocusPolicy(Qt.StrongFocus)
    if isinstance(widget, (QListView, QTreeView, QTableView)):
        model = QStandardItemModel(widget)
        model.appendRow(QStandardItem("Selected row"))
        widget.setModel(model)
        widget.setCurrentIndex(model.index(0, 0))
    if isinstance(widget, QScrollBar):
        # Scroll bars opt out by default but have an overlay if made focusable.
        widget.setFocusPolicy(Qt.StrongFocus)
    if isinstance(widget, (QSlider, QDial, QScrollBar)):
        widget.setValue(25)

    if isinstance(widget, QAbstractScrollArea) or kind in (QAbstractButton, QAbstractSlider, QGroupBox,
                                                           QSplitter, QTabWidget):
        widget.resize(144, 92)
    else:
        widget.resize(widget.sizeHint())
    widget.move(16, 12)
    return widget


def _paint_ring(background, path, color, clip, position):
    result = background.copy()
    with QPainter(result) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setClipRect(clip)
        painter.translate(position)
        painter.fillPath(path, color)
    return result._rgba()


def _assert_radio_sectors(indicator, position, ring_pixels, dpr):
    center_x = (position.x() + indicator.x() + indicator.width() / 2) * dpr
    center_y = (position.y() + indicator.y() + indicator.height() / 2) * dpr
    y, x = np.nonzero(ring_pixels)
    dx, dy = x + .5 - center_x, y + .5 - center_y
    radius = np.hypot(dx, dy) / dpr
    inner = indicator.width() / 2 + FOCUS_OFFSET
    in_ring = (radius >= inner - .5 / dpr) & (radius <= inner + FOCUS_WIDTH + .5 / dpr)
    angle = np.degrees(np.arctan2(dy[in_ring], dx[in_ring])) % 360
    sectors = np.bincount((angle / 5).astype(int), minlength=72)
    assert np.all(sectors), f"Missing 5° radio sectors {np.flatnonzero(sectors == 0) * 5}"


@pytest.mark.parametrize("kind", _CONTROLS, ids=lambda kind: getattr(kind, "__name__", kind))
@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("palette", [kestrelLightPalette, kestrelDarkPalette], ids=["light", "dark"])
@pytest.mark.parametrize("placement", ["inset", "parent-edge", "viewport-edge"])
def test_focus_ring_completeness(kind, dpr, palette, placement, monkeypatch):
    with offscreen(dpr) as app:
        app.setPalette(palette())
        window = QWidget()
        window.resize(360, 260)
        anchor = QWidget(window)
        anchor.resize(1, 1)
        anchor.setFocusPolicy(Qt.TabFocus)
        parent = QWidget(window)
        parent.setGeometry(124, 32, 204, 204)
        parent._clips_focus_ring = placement == "viewport-edge"
        widget = _control(parent, kind)
        window.show()
        app.processEvents()

        assert anchor.hasFocus()
        QTest.keyClick(anchor, Qt.Key_Tab)
        target = app.focusWidget()._focus_ring_target()
        assert target is widget or widget.isAncestorOf(target)
        style = target.style()
        option = target._focus_ring_option()
        path = style.focusRingPath(option, target)
        assert not path.isEmpty()

        if placement != "inset":
            # For a ring around an interior feature, move that feature to the
            # edge so its ring actually overhangs the parent.
            left = path.boundingRect().left() + target.mapTo(widget, QPoint()).x()
            widget.move(-max(0, int(left) + 2), 12)
            app.processEvents()
        position = target.mapTo(window, QPoint())
        clip = window.rect()
        if placement == "viewport-edge":
            clip = parent.geometry()

        presented = grabWindow(window)._rgba()
        captured = window.grab().toImage()._rgba()
        with monkeypatch.context() as patch:
            # Keep the focused chrome (e.g. input borders and caret) for the
            # reference background. Suppress only the translucent overlay.
            patch.setattr(type(style), "focusRingPath", lambda self, option, widget: type(path)())
            background = window.grab().toImage()

        color = style.focusRingColor(option)
        expected_rgba = _paint_ring(background, path, color, clip, position)
        background_rgba = background._rgba()
        stroke = np.any(expected_rgba != background_rgba, axis=2)
        assert np.any(stroke)
        if placement != "inset":
            left = parent.x() * dpr
            if placement == "parent-edge":
                assert np.any(stroke[:, :left])
            else:
                assert path.boundingRect().left() + position.x() < parent.x()
                assert not np.any(stroke[:, :left])

        for actual in (captured, presented):
            matches = np.all(np.abs(actual.astype(int) - expected_rgba) <= 1, axis=2)
            painted = matches & np.any(actual != background_rgba, axis=2)
            assert painted[stroke].mean() >= .98
            if placement == "viewport-edge":
                np.testing.assert_array_equal(actual[:, :left], background_rgba[:, :left])
            elif kind is QRadioButton:
                indicator = style.subElementRect(QStyle.SE_RadioButtonIndicator, option, target)
                # The style path itself can be damaged. Check the intended
                # annulus independently using the indicator and style metrics.
                annulus = QPainterPath()
                for margin in (FOCUS_OFFSET + FOCUS_WIDTH, FOCUS_OFFSET):
                    annulus.addEllipse(QRectF(indicator).adjusted(-margin, -margin, margin, margin))
                circular = _paint_ring(background, annulus, color, clip, position)
                circle_pixels = np.any(circular != background_rgba, axis=2)
                # Ignore tiny raster differences from tracing the same circle
                # with the ellipse and rounded-rectangle path builders.
                ring_pixels = (np.max(np.abs(actual.astype(int) - circular), axis=2) <= 4)
                ring_pixels &= circle_pixels & np.any(actual != background_rgba, axis=2)
                assert ring_pixels[circle_pixels].mean() >= .98
                _assert_radio_sectors(indicator, position, ring_pixels, dpr)
