"""Raster and input regressions for QSS compound-widget chrome."""

from pathlib import Path

import pytest

from kestrelui.core import QPoint, Qt
from kestrelui.gui import QColor, QPalette
from kestrelui.test import QTest, offscreen_fixture  # noqa: F401
from kestrelui.widgets import (
    QComboBox, QDateEdit, QDateTimeEdit, QDockWidget, QDoubleSpinBox, QLineEdit,
    QSlider, QSpinBox, QStyle, QTableWidget, QTimeEdit,
)
from kestrelui.widgets._qss.parser import parse


ROOT = Path(__file__).resolve().parents[2]
EDITORS = (QSpinBox, QDoubleSpinBox, QDateEdit, QDateTimeEdit, QTimeEdit, QComboBox)
DIRECTIONS = (Qt.LeftToRight, Qt.RightToLeft)
EDITOR_PANEL = "background:#ee1461; border:3px solid #56f323;"


def _rgba(widget, point):
    shot = widget.grab()
    dpr = shot.devicePixelRatio()
    return shot.toImage().pixelColor(round(point.x() * dpr), round(point.y() * dpr))


def _owner(cls):
    owner = cls()
    if isinstance(owner, QComboBox):
        owner.setEditable(True)
    owner.resize(220, 42)
    return owner


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("cls", EDITORS)
@pytest.mark.parametrize("source", ["application", "parent", "editor"])
def test_owner_paints_the_embedded_panel(offscreen, direction, cls, source):
    owner = _owner(cls)
    owner.setLayoutDirection(direction)
    editor = owner.lineEdit()
    owner.setStyleSheet(f"{cls.__name__} {{ background:#28384c; border:2px solid #5370a0; }}")
    style = f"QLineEdit {{ {EDITOR_PANEL} color:#eec66a; selection-background-color:#678cca; }}"
    if source == "application":
        offscreen.setStyleSheet(style)
    elif source == "parent":
        owner.setStyleSheet(owner.styleSheet() + style)
    else:
        editor.setStyleSheet(style)
    owner.show()
    offscreen.processEvents()

    assert not editor.hasFrame()
    field = editor.geometry()
    assert field.width() > 100
    for row in (field.top(), field.top() + 3, field.bottom() - 3):
        assert _rgba(owner, QPoint(field.center().x(), row)) == QColor("#28384c")
    assert _rgba(owner, QPoint(owner.width() // 2, 0)) == QColor("#5370a0")
    assert editor.palette().color(QPalette.Text) == QColor("#eec66a")
    assert editor.palette().color(QPalette.Highlight) == QColor("#678cca")
    standalone = QLineEdit()
    standalone.resize(150, 40)
    standalone.setStyleSheet(style)
    standalone.show()
    assert _rgba(standalone, standalone.rect().center()) == QColor("#ee1461")
    assert _rgba(standalone, QPoint(75, 0)) == QColor("#56f323")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("theme", ["kestrel_midnight", "paper"])
@pytest.mark.parametrize("cls", [QSpinBox, QDateEdit, QDateTimeEdit, QComboBox])
def test_bundled_theme_editor_stays_flush(offscreen, theme, cls):
    owner = _owner(cls)
    offscreen.setStyleSheet((ROOT / f"examples/themes/{theme}.qss").read_text())
    owner.show()
    offscreen.processEvents()
    before = bytes(owner.grab().toImage().constBits())
    owner.lineEdit().setStyleSheet(EDITOR_PANEL)
    offscreen.processEvents()
    assert bytes(owner.grab().toImage().constBits()) == before


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("cls", [QSpinBox, QComboBox])
def test_replacement_editor_reuses_the_owner_panel(offscreen, cls):
    owner = _owner(cls)
    replacement = QLineEdit(owner)
    replacement.setStyleSheet(EDITOR_PANEL)
    owner.setStyleSheet(f"{cls.__name__} {{ background: #28384c; border:1px solid navy }}")
    owner.setLineEdit(replacement)
    owner.show()
    assert not replacement.hasFrame()
    pos = replacement.geometry().center() + QPoint(33, 0)
    assert _rgba(owner, pos) == QColor("#28384c")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("value", [0, 37, 100])
def test_slider_handle_projects_and_drags(offscreen, orientation, reverse, value):
    slider = QSlider(orientation)
    horizontal = orientation == Qt.Horizontal
    orient = "horizontal" if horizontal else "vertical"
    thickness = "height" if horizontal else "width"
    margin = "-9px 0" if horizontal else "0 -9px"
    slider.resize(*((198, 38) if horizontal else (38, 198)))
    slider.setRange(0, 100)
    slider.setInvertedAppearance(reverse)
    slider.setValue(value)
    slider.setStyleSheet(f"""
        QSlider::groove:{orient} {{ {thickness}:5px; background:#355078; border:1px solid #355078; }}
        QSlider::handle:{orient} {{
            background:#f1b745; border:1px solid #25384a; border-radius:4px;
            width:9px; height:9px; margin:{margin};
        }}
        QSlider::handle:{orient}:hover {{ background:#fbdb86; }}
    """)
    slider.show()
    offscreen.processEvents()
    opt = slider._option()
    style = slider.style()
    groove = style.subControlRect(QStyle.CC_Slider, opt, QStyle.SC_SliderGroove, slider)
    handle = style.subControlRect(QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, slider)
    point = handle.center() + (QPoint(0, -8) if horizontal else QPoint(-8, 0))
    assert handle.contains(point) and not groove.contains(point)
    assert _rgba(slider, point) == QColor("#f1b745")
    QTest.mouseMove(slider, point)
    assert _rgba(slider, point) == QColor("#fbdb86")
    QTest.mousePress(slider, Qt.LeftButton, pos=point)
    assert slider.isSliderDown()
    QTest.mouseMove(slider, groove.center() if value != 37 else groove.topLeft())
    QTest.mouseRelease(slider, Qt.LeftButton)
    assert not slider.isSliderDown()
    assert slider.value() != value


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("width", [60, 240])
@pytest.mark.parametrize("position", ["", "left center", "right center", "split"])
def test_dock_title_buttons_are_independently_placed(offscreen, direction, width, position):
    dock = QDockWidget("Inspector")
    dock.setLayoutDirection(direction)
    dock.resize(width, 80)
    close_pos = "" if not position else f"subcontrol-position:{'right center' if position == 'split' else position};"
    float_pos = "subcontrol-position:left center;" if position == "split" else close_pos
    dock.setStyleSheet(f"""
        QDockWidget::title {{ padding:3px 7px; spacing:4px; background:#202b43; }}
        QDockWidget::close-button {{
            {close_pos} icon-size:11px; padding:2px; background:#c67a4b; image:none;
        }}
        QDockWidget::float-button {{
            {float_pos} icon-size:13px; padding:1px; background:#357890; image:none;
        }}
    """)
    dock.show()
    offscreen.processEvents()
    option = dock._title_option()
    style = dock.style()
    close = style.subElementRect(QStyle.SE_DockWidgetCloseButton, option, dock)
    floating = style.subElementRect(QStyle.SE_DockWidgetFloatButton, option, dock)
    assert not close.intersects(floating)
    assert option.rect.contains(close) and option.rect.contains(floating)
    assert close.width() == floating.width() == 15
    assert _rgba(dock, close.center()) == QColor("#c67a4b")
    assert _rgba(dock, floating.center()) == QColor("#357890")
    assert dock.childAt(close.center()).geometry() == close
    assert dock.childAt(floating.center()).geometry() == floating
    close_is_right = position != "left center" if position else direction == Qt.LeftToRight
    assert (close.center().x() > floating.center().x()) == close_is_right
    QTest.mouseClick(dock, Qt.LeftButton, pos=close.center())
    assert dock.isHidden()


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("count", [1, 3])
def test_header_chained_states_apply_to_the_correct_sections(offscreen, orientation, enabled, count):
    table = QTableWidget(count, count)
    table.resize(400, 208)
    name = "horizontal" if orientation == Qt.Horizontal else "vertical"
    table.setStyleSheet(f"""
        QHeaderView::section {{ background:#345078; border:none; }}
        QHeaderView::section::{name} {{ background:#243652; }}
        QHeaderView::section::{name}::first, QHeaderView::section::{name}::only-one {{ background:#234a74; }}
        QHeaderView::section::{name}:disabled {{ background:#764b31; }}
    """)
    table.setEnabled(enabled)
    table.show()
    offscreen.processEvents()
    header = table.horizontalHeader() if orientation == Qt.Horizontal else table.verticalHeader()
    other = table.verticalHeader() if orientation == Qt.Horizontal else table.horizontalHeader()
    assert _rgba(header.viewport(), QPoint(2, 2)) == QColor("#234a74" if enabled else "#764b31")
    assert _rgba(other.viewport(), QPoint(2, 2)) == QColor("#345078")
    if count > 1:
        offset = header.sectionViewportPosition(1) + 2
        point = QPoint(offset, 2) if orientation == Qt.Horizontal else QPoint(2, offset)
        assert _rgba(header.viewport(), point) == QColor("#243652" if enabled else "#764b31")


def test_space_after_subcontrol_stays_a_descendant_boundary():
    sheet = parse("QSlider::add-page:vertical :disabled { background: red; }"
                  "QSlider::add-page:vertical:disabled { background: blue; }")
    assert len(sheet.rules) == 1
    assert sheet.dropped_declarations == ("background: red;",)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("direct_image", [False, True])
def test_dock_art_respects_icon_size_inside_larger_button(offscreen, tmp_path, direct_image):
    from kestrelui.gui import QImage

    art = QImage(20, 20, QImage.Format_ARGB32)
    art.fill(QColor("#0ae3ab"))
    path = tmp_path / "mark.png"
    assert art.save(str(path))
    decl = f'url("{path}")'
    dock = QDockWidget("Inspector")
    dock.resize(220, 80)
    chrome = f"image:{decl};" if direct_image else ""
    dock.setStyleSheet(f"""
        QDockWidget {{ titlebar-close-icon:{decl}; }}
        QDockWidget::close-button {{
            width:26px; height:24px; icon-size:10px; background:#28384c; {chrome}
        }}
    """)
    dock.show()
    option = dock._title_option()
    button = dock.style().subElementRect(QStyle.SE_DockWidgetCloseButton, option, dock)
    assert button.width() == 26
    assert _rgba(dock, button.center()) == QColor("#0ae3ab")
    assert _rgba(dock, button.center() + QPoint(7, 0)) == QColor("#28384c")
