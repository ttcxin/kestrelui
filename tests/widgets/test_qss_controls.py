"""Widget geometry, state, interaction and DPR coverage for stylesheet parts."""

from pathlib import Path

import pytest

from kestrelui.core import QPoint, QRect, QSize, Qt
from kestrelui.gui import QColor, QImage, QPalette
from kestrelui.test import QTest, offscreen_fixture  # noqa: F401
from kestrelui.widgets import (
    QAbstractScrollArea, QCalendarWidget, QCheckBox, QComboBox, QDateEdit,
    QDateTimeEdit, QDockWidget, QDoubleSpinBox, QLabel, QListWidget, QMenu,
    QProgressBar, QPushButton, QRadioButton, QScrollBar, QSlider, QSpinBox,
    QStyle, QStyleOption, QStyleOptionButton, QStyleOptionComboBox,
    QStyleOptionHeader, QStyleOptionProgressBar, QStyleOptionSlider,
    QStyleOptionSpinBox, QStyleOptionTab, QStyleOptionTabWidgetFrame, QStyleOptionToolButton,
    QStyleOptionViewItem, QTabBar, QTableWidget, QTabWidget, QToolBar,
    QToolButton, QTreeWidget, QTreeWidgetItem, QWidget,
)
from kestrelui.widgets._qss.parser import parse


S = QStyle
RTL = Qt.RightToLeft
LTR = Qt.LeftToRight
H = Qt.Horizontal
V = Qt.Vertical


def configure(widget, sheet, size=(180, 52), direction=LTR):
    widget.setLayoutDirection(direction)
    widget.resize(*size)
    widget.setStyleSheet(sheet)
    return widget


def option_for(widget, kind):
    option = kind()
    widget.initStyleOption(option)
    return option


def pixel(widget, point):
    pixmap = widget.grab()
    dpr = pixmap.devicePixelRatio()
    return pixmap.toImage().pixelColor(round((point.x() + .1) * dpr), round((point.y() + .1) * dpr))


def art(tmp_path, name, color):
    image = QImage(5, 5, QImage.Format_ARGB32)
    image.fill(QColor(color))
    path = tmp_path / f"{name}.png"
    assert image.save(str(path))
    return f'url("{path}")'


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("direction", [LTR, RTL])
@pytest.mark.parametrize("dims", [(11, 13), (20, 17), (27, 22), (32, 25)])
@pytest.mark.parametrize("margins", [0, 2, 4])
@pytest.mark.parametrize("cls,indicator,contents,hit", [
    (QCheckBox, S.SE_CheckBoxIndicator, S.SE_CheckBoxContents, S.SE_CheckBoxClickRect),
    (QRadioButton, S.SE_RadioButtonIndicator, S.SE_RadioButtonContents, S.SE_RadioButtonClickRect),
])
def test_choice_geometry(offscreen, direction, dims, margins, cls, indicator, contents, hit):
    width, height = dims
    widget = configure(cls("Choice"),
                       f"* {{ spacing:7px }} *::indicator {{ width:{width}px; height:{height}px;"
                       f"margin:{margins}px; border:1px solid blue; background:red }}", direction=direction)
    option = option_for(widget, QStyleOptionButton)
    style = widget.style()
    slot = style.subElementRect(indicator, option, widget)
    label = style.subElementRect(contents, option, widget)
    click = style.subElementRect(hit, option, widget)
    assert slot.size() == QSize(width + 2, height + 2)
    assert click.contains(slot)
    if direction == LTR:
        assert slot.left() == margins
        assert label.left() == slot.right() + margins + 8
    else:
        assert slot.right() == widget.width() - 1 - margins
        assert label.right() == slot.left() - margins - 8
    assert pixel(widget, slot.center()) == QColor("red")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("direction", [LTR, RTL])
@pytest.mark.parametrize("origin,inset", [("margin", 0), ("border", 3), ("padding", 5), ("content", 9)])
@pytest.mark.parametrize("width", [12, 20, 28, 39])
@pytest.mark.parametrize("editable", [False, True])
def test_combo_button_geometry(offscreen, direction, origin, inset, width, editable):
    combo = QComboBox()
    combo.addItems(["One", "Two"])
    combo.setEditable(editable)
    configure(combo, f"QComboBox {{ margin:3px; border:2px solid gray; padding:4px }}"
              f"QComboBox::drop-down {{ subcontrol-origin:{origin}; subcontrol-position:top right;"
              f"width:{width}px; height:19px; background:red }}", direction=direction)
    option = option_for(combo, QStyleOptionComboBox)
    style = combo.style()
    drop = style.subControlRect(S.CC_ComboBox, option, S.SC_ComboBoxArrow, combo)
    field = style.subControlRect(S.CC_ComboBox, option, S.SC_ComboBoxEditField, combo)
    assert drop.top() == inset
    assert drop.size() == QSize(width, 19)
    assert drop.right() == combo.width() - 1 - inset
    assert field.width() > 0
    assert not field.intersects(drop)
    assert style.hitTestComplexControl(S.CC_ComboBox, option, drop.center(), combo) == S.SC_ComboBoxArrow
    if editable:
        assert combo.lineEdit().geometry() == field


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_combo_arrow_geometry_changes_independently_of_dropdown(offscreen):
    combo = QComboBox()
    combo.addItems(["One", "Two"])
    combo.setEditable(True)
    sheet = ("QComboBox::drop-down { width:24px; height:22px; } "
             "QComboBox::down-arrow { width:%dpx; height:%dpx; }")
    for size in (5, 17):
        configure(combo, sheet % (size, size))
        combo.show()
        option = option_for(combo, QStyleOptionComboBox)
        style = combo.style()
        arrow = style.subControlRect(S.CC_ComboBox, option, S.SC_ComboBoxArrow, combo)
        assert arrow.size() == QSize(size, size)
        drop_corner = QPoint(combo.width() - 1, 0)
        assert not arrow.contains(drop_corner)
        assert style.hitTestComplexControl(S.CC_ComboBox, option, drop_corner, combo) == S.SC_ComboBoxArrow


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("direction", [LTR, RTL])
@pytest.mark.parametrize("cls", [QSpinBox, QDoubleSpinBox, QDateTimeEdit])
@pytest.mark.parametrize("width,height", [(14, 13), (18, 17), (21, 19), (25, 20), (30, 23), (35, 24)])
@pytest.mark.parametrize("up", [False, True])
def test_stepper_button_geometry(offscreen, direction, cls, width, height, up):
    widget = configure(cls(), f"QAbstractSpinBox {{ padding-right: 6px; background: white; }}"
                       f"QAbstractSpinBox::{'up' if up else 'down'}-button {{ width:{width}px; height:{height}px; "
                       "background:red }}", direction=direction)
    option = option_for(widget, QStyleOptionSpinBox)
    sub = S.SC_SpinBoxUp if up else S.SC_SpinBoxDown
    style = widget.style()
    slot = style.subControlRect(S.CC_SpinBox, option, sub, widget)
    assert slot.size() == QSize(width, height)
    assert slot.top() == (0 if up else widget.height() - height)
    assert slot.left() == (0 if direction == RTL else widget.width() - width)
    assert style.hitTestComplexControl(S.CC_SpinBox, option, slot.center(), widget) == sub
    assert not widget.lineEdit().geometry().intersects(slot)
    assert pixel(widget, slot.topLeft() + QPoint(1, 1)) == QColor("red")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("direction", [LTR, RTL])
@pytest.mark.parametrize("orientation", [H, V])
@pytest.mark.parametrize("inverse", [False, True])
@pytest.mark.parametrize("length", [7, 12, 18, 23])
@pytest.mark.parametrize("end", ["add", "sub"])
def test_scrollbar_line_geometry(offscreen, direction, orientation, inverse, length, end):
    widget = QScrollBar(orientation)
    widget.setInvertedAppearance(inverse)
    widget.setRange(0, 100)
    widget.setValue(50)
    h = orientation == H
    axis, span = ("height", "width") if h else ("width", "height")
    configure(widget, f"QScrollBar {{ {axis}:19px; background:white }}"
              f"QScrollBar::{end}-line {{ {span}:{length}px; {axis}:17px; background:red }}",
              (155, 19) if h else (19, 155), direction)
    option = option_for(widget, QStyleOptionSlider)
    style = widget.style()
    sub = S.SC_ScrollBarAddLine if end == "add" else S.SC_ScrollBarSubLine
    line = style.subControlRect(S.CC_ScrollBar, option, sub, widget)
    track = style.subControlRect(S.CC_ScrollBar, option, S.SC_ScrollBarGroove, widget)
    assert line.size() == (QSize(length, 17) if h else QSize(17, length))
    assert option.rect.contains(line) and not line.intersects(track)
    assert style.pixelMetric(S.PM_ScrollBarExtent, option, widget) == 19
    assert style.hitTestComplexControl(S.CC_ScrollBar, option, line.center(), widget) == sub
    assert not style.styleHint(S.SH_ScrollBar_Transient, option, widget)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("orientation", [H, V])
@pytest.mark.parametrize("negative", [2, 4, 6, 8])
@pytest.mark.parametrize("position", [0, 31, 66, 100])
def test_slider_handle_extends_across_groove(offscreen, orientation, negative, position):
    widget = QSlider(orientation)
    widget.setRange(0, 100)
    widget.setValue(position)
    h = orientation == H
    orient = "horizontal" if h else "vertical"
    cross, along = ("height", "width") if h else ("width", "height")
    margin = f"-{negative}px 0" if h else f"0 -{negative}px"
    configure(widget, f"QSlider::groove:{orient} {{ {cross}:6px; background:#102030 }}"
              f"QSlider::handle {{ {along}:17px; margin:{margin}; background:#129087 }}"
              "QSlider::sub-page { background:#a03050 }", (151, 38) if h else (38, 151))
    option = option_for(widget, QStyleOptionSlider)
    style = widget.style()
    handle = style.subControlRect(S.CC_Slider, option, S.SC_SliderHandle, widget)
    groove = style.subControlRect(S.CC_Slider, option, S.SC_SliderGroove, widget)
    assert handle.size() == (QSize(17, 6 + 2 * negative) if h else QSize(6 + 2 * negative, 17))
    center = handle.center()
    side = QPoint(center.x(), handle.top()) if h else QPoint(handle.left(), center.y())
    assert not groove.contains(side)
    assert style.hitTestComplexControl(S.CC_Slider, option, side, widget) == S.SC_SliderHandle
    assert pixel(widget, center) == QColor("#129087")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("orientation,direction", [(H, LTR), (H, RTL), (V, LTR)])
@pytest.mark.parametrize("inverted", [False, True])
def test_styled_slider_pages_have_separate_hits_and_step_directions(offscreen, orientation, direction, inverted):
    slider = QSlider(orientation)
    slider.setRange(0, 100)
    slider.setPageStep(13)
    slider.setInvertedAppearance(inverted)
    horizontal = orientation == H
    thickness = "height" if horizontal else "width"
    configure(slider, f"QSlider::groove {{ {thickness}:8px; background:gray }}"
              "QSlider::add-page { background:red } QSlider::sub-page { background:blue }",
              (170, 32) if horizontal else (32, 170), direction)
    slider.show()
    style = slider.style()
    for part, delta, color in [(S.SC_SliderSubPage, -13, "blue"), (S.SC_SliderAddPage, 13, "red")]:
        slider.setValue(50)
        option = option_for(slider, QStyleOptionSlider)
        page = style.subControlRect(S.CC_Slider, option, part, slider)
        groove = style.subControlRect(S.CC_Slider, option, S.SC_SliderGroove, slider)
        handle = style.subControlRect(S.CC_Slider, option, S.SC_SliderHandle, slider)
        assert groove.contains(page) and not page.intersects(handle)
        assert style.hitTestComplexControl(S.CC_Slider, option, page.center(), slider) == part
        assert pixel(slider, page.center()) == QColor(color)
        QTest.mouseClick(slider, pos=page.center())
        assert slider.value() == 50 + delta


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("choice,element", [(QCheckBox, S.SE_CheckBoxIndicator),
                                           (QRadioButton, S.SE_RadioButtonIndicator)])
def test_indicator_images_follow_state(offscreen, tmp_path, choice, element):
    red, green, blue = (art(tmp_path, name, name) for name in ("red", "green", "blue"))
    widget = configure(choice("Image"), f"QAbstractButton::indicator {{ width:20px; height:14px; image:{red} }}"
                       f"QAbstractButton::indicator:checked {{ image:{green} }}"
                       f"QAbstractButton::indicator:indeterminate {{ image:{blue} }}")
    option = option_for(widget, QStyleOptionButton)
    center = widget.style().subElementRect(element, option, widget).center()
    assert pixel(widget, center) == QColor("red")
    widget.show()
    QTest.mouseClick(widget, pos=center)
    assert pixel(widget, center) == QColor("green")
    if isinstance(widget, QCheckBox):
        widget.setCheckState(Qt.PartiallyChecked)
        assert pixel(widget, center) == QColor("blue")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("reverse", [False, True])
def test_segmented_progress(offscreen, reverse):
    widget = configure(QProgressBar(), "QProgressBar { background:#102030; padding:2px; text-align:center }"
                       "QProgressBar::chunk { width:8px; margin-right:2px; background:#f09020 }",
                       (102, 22))
    widget.setTextVisible(False)
    widget.setValue(60)
    widget.setInvertedAppearance(reverse)
    rect = widget.style().subElementRect(S.SE_ProgressBarContents, option_for(widget, QStyleOptionProgressBar), widget)
    assert rect == QRect(2, 2, 98, 18)
    first = rect.right() - 4 if reverse else rect.left() + 3
    gap = rect.right() - 1 if reverse else rect.left() + 8
    assert pixel(widget, QPoint(first, 8)) == QColor("#f09020")
    assert pixel(widget, QPoint(gap, 8)) == QColor("#102030")
    assert pixel(widget, QPoint(rect.center().x() + (-30 if reverse else 30), 8)) == QColor("#102030")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_combo_popup_click_and_descendant_palette(offscreen):
    combo = QComboBox()
    combo.addItems(["First", "Second", "Third"])
    combo.setEditable(True)
    configure(combo, "QComboBox { combobox-popup:0 } QComboBox::drop-down { width:20px }"
              "QComboBox QLineEdit { background:#eeeeee }"
              "QComboBox QAbstractItemView { background:#241538; selection-background-color:#bf3322; padding:4px }")
    combo.show()
    option = option_for(combo, QStyleOptionComboBox)
    click = combo.style().subControlRect(S.CC_ComboBox, option, S.SC_ComboBoxArrow, combo).center()
    QTest.mouseClick(combo, pos=click)
    popup = offscreen.activePopupWidget()
    assert popup is not None
    assert popup.y() >= combo.mapToGlobal(QPoint(0, combo.height())).y()
    assert popup.palette().color(QPalette.Base) == QColor("#241538")
    assert pixel(popup, QPoint(popup.width() - 10, 8)) == QColor("#bf3322")
    QTest.mouseClick(popup, pos=QPoint(45, 45))
    assert combo.currentIndex() == 1 and offscreen.activePopupWidget() is None


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_spin_step_and_calendar_popup(offscreen):
    spin = configure(QSpinBox(), "QSpinBox::up-button { width:36px; background:green }")
    spin.show()
    QTest.mouseClick(spin, pos=QPoint(spin.width() - 30, 7))
    assert spin.value() == 1
    spin.close()
    date = QDateEdit()
    date.setCalendarPopup(True)
    configure(date, "QDateEdit::drop-down { width:40px; background:green }"
              "QCalendarWidget #qt_calendar_navigationbar { background:red }")
    date.show()
    option = option_for(date, QStyleOptionSpinBox)
    rect = date.style().subControlRect(S.CC_SpinBox, option, S.SC_SpinBoxDown, date)
    assert rect.width() == 40
    QTest.mouseClick(date, pos=rect.center())
    assert offscreen.activePopupWidget() is not None
    calendar = date.calendarWidget()
    for name in ("navigationbar", "prevmonth", "nextmonth", "monthbutton", "yearbutton", "calendarview"):
        assert calendar.findChild(QWidget, f"qt_calendar_{name}") is not None


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_slider_drag_uses_styled_travel(offscreen):
    slider = configure(QSlider(H), "QSlider::groove { height:6px; margin:0 16px; background:#224488 }"
                       "QSlider::handle { width:20px; margin:-6px 0; background:#992222 }", (220, 40))
    slider.setRange(0, 100)
    slider.show()
    option = option_for(slider, QStyleOptionSlider)
    handle = slider.style().subControlRect(S.CC_Slider, option, S.SC_SliderHandle, slider)
    point = QPoint(handle.center().x(), handle.y() + 1)
    QTest.mousePress(slider, pos=point)
    QTest.mouseMove(slider, pos=QPoint(190, point.y()))
    QTest.mouseRelease(slider, pos=QPoint(190, point.y()))
    assert slider.value() > 85


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_scroll_steps_pages_and_corner(offscreen):
    area = QAbstractScrollArea()
    area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
    configure(area, "QScrollBar:vertical { width:19px } QScrollBar:horizontal { height:15px }"
              "QScrollBar::add-line, QScrollBar::sub-line { width:12px; height:12px; background:#aa8844 }"
              "QScrollBar::add-page { background:#874623 } QAbstractScrollArea::corner { background:#22aa99 }",
              (160, 191))
    area.show()
    vert, horiz = area.verticalScrollBar(), area.horizontalScrollBar()
    assert (vert.width(), horiz.height()) == (19, 15)
    assert pixel(area, QPoint(vert.x() + 2, horiz.y() + 2)) == QColor("#22aa99")
    vert.setRange(0, 100)
    vert.setValue(40)
    vert.setPageStep(12)
    option = option_for(vert, QStyleOptionSlider)
    style = vert.style()
    for part, delta in [(S.SC_ScrollBarAddLine, 1), (S.SC_ScrollBarSubLine, -1),
                        (S.SC_ScrollBarAddPage, 12), (S.SC_ScrollBarSubPage, -12)]:
        vert.initStyleOption(option)
        rect = style.subControlRect(S.CC_ScrollBar, option, part, vert)
        assert style.hitTestComplexControl(S.CC_ScrollBar, option, rect.center(), vert) == part
        initial = vert.value()
        QTest.mouseClick(vert, pos=rect.center())
        assert vert.value() == initial + delta


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_selected_tab_overlaps_and_closes(offscreen, tmp_path):
    x = art(tmp_path, "close", "#00aa44")
    tabs = QTabWidget()
    tabs.addTab(QLabel("First page"), "First")
    tabs.addTab(QLabel("Second page"), "Second")
    tabs.setTabsClosable(True)
    tabs.tabCloseRequested.connect(tabs.removeTab)
    configure(tabs, "QTabWidget::pane { border:2px solid navy; top:-2px; padding:3px }"
              "QTabWidget::tab-bar { left:5px }"
              "QTabBar::tab { width:60px; background:#003399; margin-right:-6px }"
              "QTabBar::tab:selected { background:#991100 }"
              f"QTabBar::close-button {{ width:12px; height:12px; right:8px; image:{x} }}", (260, 100))
    tabs.show()
    bar = tabs.tabBar()
    first, second = bar.tabRect(0), bar.tabRect(1)
    assert second.left() == first.right() + 1
    assert pixel(bar, QPoint(first.center().x(), first.y() + 3)) == QColor("#991100")
    assert pixel(bar, QPoint(second.left() + 2, second.y() + 3)) == QColor("#991100")
    assert pixel(bar, QPoint(second.center().x(), second.y() + 3)) == QColor("#003399")
    frame = option_for(tabs, QStyleOptionTabWidgetFrame)
    pane = tabs.style().subElementRect(S.SE_TabWidgetTabPane, frame, tabs)
    assert pane.top() == bar.height() - 2
    option = QStyleOptionTab()
    bar.initStyleOption(option, 0)
    close = bar.style().subElementRect(S.SE_TabBarTabRightButton, option, bar)
    assert close.size() == QSize(12, 12)
    assert pixel(bar, close.center()) == QColor("#00aa44")
    QTest.mouseClick(bar, pos=close.center())
    assert tabs.count() == 1


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("shape", [QTabBar.RoundedNorth, QTabBar.RoundedWest])
def test_tab_overlap_hits_painted_tab_and_its_close_button(offscreen, shape):
    bar = QTabBar()
    bar.setShape(shape)
    for title in ("First", "Second", "Third"):
        index = bar.addTab(title)
        bar.setTabToolTip(index, title)
    bar.setExpanding(False)
    bar.setTabsClosable(True)
    left = QPushButton("L")
    left.setFixedSize(14, 18)
    bar.setTabButton(0, bar.LeftSide, left)
    horizontal = shape == bar.RoundedNorth
    configure(bar, "QTabBar::tab { width:70px; height:34px; background:blue; margin-right:-9px }"
              "QTabBar::tab:selected { background:red }"
              "QTabBar::close-button { width:13px; height:15px; background:green }",
              (300, 42) if horizontal else (42, 300))
    bar.show()
    option = QStyleOptionTab()
    bar.initStyleOption(option, 0)
    style = bar.style()
    close = style.subElementRect(S.SE_TabBarTabRightButton, option, bar)
    assert close.size() == (QSize(13, 15) if horizontal else QSize(15, 13))
    assert style.subElementRect(S.SE_TabBarTabLeftButton, option, bar) == left.geometry()
    assert bar.tabButton(0, bar.LeftSide) is left
    button = bar.tabButton(0, bar.RightSide)
    assert button.geometry() == close
    assert bar.childAt(close.center()) is button
    assert not bar.tabRect(0).contains(close.center())
    assert bar.tabRect(1).contains(close.center())
    overlap = QPoint(close.center().x(), 4) if horizontal else QPoint(bar.width() - 5, close.center().y())
    assert pixel(bar, overlap) == QColor("red")
    assert bar.tabAt(overlap) == bar.tabAt(close.center()) == 0
    QTest.mouseMove(bar, overlap)
    assert bar.toolTip() == "First"
    bar.tabCloseRequested.connect(bar.removeTab)
    QTest.mousePress(bar, pos=close.center())
    QTest.mouseRelease(bar, pos=bar.tabRect(1).center())
    assert bar.count() == 3
    QTest.mouseClick(bar, pos=close.center())
    assert bar.count() == 2 and bar.tabText(0) == "Second"


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_header_hover_and_sort(offscreen, tmp_path):
    image = art(tmp_path, "sort", "#00cc88")
    table = QTableWidget(3, 2)
    table.setHorizontalHeaderLabels(["One", "Two"])
    table.setSortingEnabled(True)
    configure(table, "QHeaderView::section { background:#113322; padding:4px }"
              "QHeaderView::section:hover { background:#dd55aa }"
              f"QHeaderView::up-arrow, QHeaderView::down-arrow {{ width:10px; height:12px; image:{image} }}",
              (240, 145))
    table.show()
    header = table.horizontalHeader()
    point = QPoint(header.sectionViewportPosition(1) + 4, 4)
    QTest.mouseMove(header.viewport(), pos=point)
    assert pixel(header.viewport(), point) == QColor("#dd55aa")
    QTest.mouseClick(header.viewport(), pos=point)
    assert header.sortIndicatorSection() == 1
    option = QStyleOptionHeader()
    option.initFrom(header)
    option.rect = QRect(header.sectionViewportPosition(1), 0, header.sectionSize(1), header.height())
    option.sortIndicator = option.SortUp
    rect = header.style().subElementRect(S.SE_HeaderArrow, option, header)
    assert rect.size() == QSize(10, 12)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_tree_branch_art_and_hit_testing(offscreen, tmp_path):
    branch, leaf = art(tmp_path, "branch", "#ee2200"), art(tmp_path, "leaf", "#227799")
    tree = QTreeWidget()
    tree.setHeaderHidden(True)
    root = QTreeWidgetItem(tree, ["Parent"])
    QTreeWidgetItem(root, ["Child"])
    QTreeWidgetItem(tree, ["Sibling"])
    configure(tree, f"QTreeView::branch:has-children:closed {{ width:12px; height:12px; image:{branch} }}"
              f"QTreeView::branch:!has-children:adjoins-item {{ width:12px; height:12px; image:{leaf} }}",
              (180, 120))
    tree.show()
    row = tree.visualItemRect(root)
    point = QPoint(row.left() - tree.indentation() // 2, row.center().y())
    assert pixel(tree.viewport(), point) == QColor("#ee2200")
    QTest.mouseClick(tree.viewport(), pos=point)
    assert root.isExpanded()
    child = tree.visualItemRect(root.child(0))
    assert pixel(tree.viewport(), QPoint(child.left() - tree.indentation() // 2, child.center().y())) == QColor("#227799")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_menu_navigation_paints_selected_action(offscreen):
    menu = QMenu()
    first = menu.addAction("Open")
    second = menu.addAction("Save")
    fired = []
    second.triggered.connect(lambda: fired.append(True))
    menu.addSeparator()
    menu.addAction("Close")
    menu.setStyleSheet("QMenu { background:white; padding:6px } QMenu::item { padding:3px 8px }"
                       "QMenu::item:selected { background:#aa3344 }"
                       "QMenu::separator { height:2px; margin:4px 6px; background:blue }")
    menu.popup(QPoint(30, 30))
    assert menu.actionAt(menu.actionGeometry(first).center()) is first
    QTest.keyClick(menu, Qt.Key_Down)
    QTest.keyClick(menu, Qt.Key_Down)
    assert menu.activeAction() is second
    assert pixel(menu, menu.actionGeometry(second).topLeft() + QPoint(2, 2)) == QColor("#aa3344")
    QTest.keyClick(menu, Qt.Key_Return)
    assert fired == [True]


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_dock_title_close_geometry_and_color(offscreen, tmp_path):
    close = art(tmp_path, "dock", "#33bb66")
    dock = QDockWidget("A title that can be elided in a narrow space")
    dock.setWidget(QLabel("Contents"))
    configure(dock, "QDockWidget::title { background:#222299; text-align:center; padding:4px }"
              f"QDockWidget::close-button {{ width:15px; height:12px; right:3px; image:{close} }}", (145, 82))
    dock.show()
    option = QStyleOption()
    option.initFrom(dock)
    rect = dock.style().subElementRect(S.SE_DockWidgetCloseButton, option, dock)
    assert rect.size() == QSize(15, 12)
    assert pixel(dock, rect.center()) == QColor("#33bb66")
    assert pixel(dock, QPoint(2, 2)) == QColor("#222299")
    QTest.mouseClick(dock, pos=rect.center())
    assert dock.isHidden()


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_tool_button_split_menu_and_toolbar_geometry(offscreen):
    toolbar = QToolBar()
    action = toolbar.addSeparator()
    configure(toolbar, "QToolBar::handle { width:9px; background:red }"
              "QToolBar::separator { width:5px; height:15px; background:blue }", (180, 40))
    assert toolbar.actionGeometry(action).size() == QSize(5, 15)
    option = QStyleOption()
    option.initFrom(toolbar)
    assert toolbar.style().subElementRect(S.SE_ToolBarHandle, option, toolbar).width() == 9
    button = QToolButton()
    menu = QMenu(button)
    menu.addAction("Option")
    button.setMenu(menu)
    button.setPopupMode(button.MenuButtonPopup)
    configure(button, "QToolButton::menu-button { width:30px; background:red }", (100, 40))
    button.show()
    option = option_for(button, QStyleOptionToolButton)
    rect = button.style().subControlRect(S.CC_ToolButton, option, S.SC_ToolButtonMenu, button)
    assert rect.width() == 30
    QTest.mouseClick(button, pos=QPoint(button.width() - 25, 10))
    assert menu.isVisible()


@pytest.mark.parametrize("theme", ["kestrel_midnight", "paper"])
def test_theme_declarations_parse_without_drops(theme):
    path = Path(__file__).resolve().parents[2] / "examples" / "themes" / f"{theme}.qss"
    sheet = parse(path.read_text())
    assert len(sheet.rules) >= 100
    assert sheet.dropped_declarations == ()


def test_diagnostics_expose_dropped_declarations():
    result = parse("QWidget { unknown: 7; background:chart; color:red; stray; }")
    assert result.dropped_declarations == ("unknown: 7", "background:chart", "stray")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_focus_ring_uses_generic_style_option_safely(offscreen):
    widget = configure(QCheckBox("Keyboard"), "QCheckBox::indicator { width:26px; height:20px; background:red }")
    option = QStyleOption()
    option.initFrom(widget)
    path = widget.style().focusRingPath(option, widget)
    assert not path.isEmpty()
    assert path.boundingRect().width() > 26


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_menu_scroller_and_tearoff_rectangles(offscreen):
    from kestrelui.widgets.style.kestrel._qss_menus import scroll_rects, tear_rect

    menu = QMenu("Detached list")
    menu.setTearOffEnabled(True)
    for index in range(30):
        menu.addAction(f"Command {index}")
    menu.setStyleSheet("QMenu { background:white; menu-scrollable:1 }"
                       "QMenu::scroller { height:16px; background:#dd5500 }"
                       "QMenu::tearoff { height:12px; background:#6699aa }")
    menu.popup(QPoint(25, 25))
    menu.resize(200, 145)
    before, after = scroll_rects(menu)
    tear = tear_rect(menu)
    assert before.height() == after.height() == 16
    assert tear.height() == 12 and not before.intersects(tear)
    assert pixel(menu, QPoint(after.x() + 3, after.y() + 2)) == QColor("#dd5500")
    QTest.mouseClick(menu, pos=after.center())
    assert menu.actionGeometry(menu.actions()[0]).y() < tear.bottom()
    QTest.mouseClick(menu, pos=tear.center())
    assert menu.isTearOffMenuVisible()
    triggered = []
    menu.triggered.connect(triggered.append)
    detached = menu._torn_menu
    action = menu.actions()[0]
    QTest.mouseClick(detached, pos=detached.actionGeometry(action).center())
    assert triggered == [action]
    menu.hideTearOffMenu()
    assert not menu.isTearOffMenuVisible()


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_dock_float_button_returns_to_original_edge(offscreen, tmp_path):
    from kestrelui.widgets import QMainWindow

    image = art(tmp_path, "float", "#994288")
    window = QMainWindow()
    window.setCentralWidget(QLabel("Document"))
    dock = QDockWidget("Inspector")
    dock.setWidget(QLabel("Properties"))
    window.addDockWidget(Qt.RightDockWidgetArea, dock)
    configure(window, f"QDockWidget::float-button {{ width:16px; height:16px; subcontrol-position:left center;"
              f"left:2px; image:{image} }}", (390, 240))
    window.show()
    option = QStyleOption()
    option.initFrom(dock)
    rect = dock.style().subElementRect(S.SE_DockWidgetFloatButton, option, dock)
    assert rect.size() == QSize(16, 16) and rect.left() == 2
    assert pixel(dock, rect.center()) == QColor("#994288")
    QTest.mouseClick(dock, pos=rect.center())
    assert dock.isFloating() and dock.isWindow()
    QTest.mouseClick(dock, pos=rect.center())
    assert not dock.isFloating()
    assert window.dockWidgetArea(dock) == Qt.RightDockWidgetArea


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_named_calendar_year_editor_receives_sheet(offscreen):
    calendar = QCalendarWidget()
    configure(calendar, "QCalendarWidget QSpinBox#qt_calendar_yearedit { color:#224466; background:white }",
              (290, 240))
    calendar.show()
    QTest.keyClick(calendar, Qt.Key_F2)
    editor = calendar.findChild(QSpinBox, "qt_calendar_yearedit")
    assert editor is not None and editor.isVisible()
    assert editor.palette().color(QPalette.Text) == QColor("#224466")
    editor.setValue(2031)
    QTest.keyClick(editor.lineEdit(), Qt.Key_Return)
    assert calendar.yearShown() == 2031
    assert editor.isHidden()


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_item_indicator_uses_delegate_geometry_and_check_state(offscreen, tmp_path):
    unchecked = art(tmp_path, "empty", "#bb2222")
    checked = art(tmp_path, "checked", "#22cc66")
    view = QListWidget()
    view.addItem("Enable")
    item = view.item(0)
    item.setCheckState(Qt.Unchecked)
    configure(view, f"QListView::indicator {{ width:23px; height:14px; image:{unchecked} }}"
              f"QListView::indicator:checked {{ image:{checked} }} QAbstractItemView {{ show-decoration-selected:0 }}"
              "QListView::item:selected { background:#daccee }")
    view.show()
    index = view.model().index(0, 0)
    option = QStyleOptionViewItem()
    option.initFrom(view)
    option.rect = view.visualRect(index)
    view.itemDelegate().initStyleOption(option, index)
    rect = view.style().subElementRect(S.SE_ItemViewItemCheckIndicator, option, view)
    assert rect.size() == QSize(23, 14)
    assert pixel(view.viewport(), rect.center()) == QColor("#bb2222")
    QTest.mouseClick(view.viewport(), pos=rect.center())
    assert item.checkState() == Qt.Checked
    assert pixel(view.viewport(), rect.center()) == QColor("#22cc66")
    assert not view.style().styleHint(S.SH_ItemView_ShowDecorationSelected, option, view)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_tab_scroller_and_tear_public_geometry(offscreen):
    bar = QTabBar()
    for index in range(8):
        bar.addTab(f"Document {index + 1}")
    configure(bar, "QTabBar::tab { width:88px } QTabBar::scroller { width:40px; background:#112233 }"
              "QTabBar::tear { width:6px; background:#bb8899 }", (160, 38))
    bar.show()
    option = QStyleOptionTab()
    bar.initStyleOption(option, 0)
    right = bar.style().subElementRect(S.SE_TabBarScrollRightButton, option, bar)
    tear = bar.style().subElementRect(S.SE_TabBarTearIndicatorRight, option, bar)
    assert right.width() == 20 and tear.width() == 6
    assert pixel(bar, tear.center()) == QColor("#bb8899")
    QTest.mouseClick(bar, pos=right.center())
    assert bar.tabRect(0).left() < 0


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_toolbox_tab_position_and_selection_style(offscreen):
    from kestrelui.widgets import QToolBox

    box = QToolBox()
    box.addItem(QLabel("First"), "Page 1")
    box.addItem(QLabel("Last"), "Page 2")
    configure(box, "QToolBox::tab:first { background:#aa4411 }"
              "QToolBox::tab:last { background:#1177aa }"
              "QToolBox::tab:selected { background:#228844 }", (220, 170))
    box.show()
    first, last = [page.header for page in box._pages]
    spot = QPoint(4, 4)
    assert pixel(first, spot) == QColor("#228844")
    assert pixel(last, spot) == QColor("#1177aa")
    QTest.mouseClick(last)
    assert box.currentIndex() == 1
    assert pixel(first, spot) == QColor("#aa4411")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_svg_subcontrol_art_uses_declared_box(offscreen, tmp_path):
    art = tmp_path / "indicator.svg"
    art.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4">'
                   '<rect width="4" height="4" fill="#125a8c"/></svg>')
    widget = configure(QCheckBox("Vector"),
                       f'QCheckBox::indicator {{ width:19px; height:15px; image:url("{art}"); '
                       'image-position:left center }}')
    slot = widget.style().subElementRect(S.SE_CheckBoxIndicator, option_for(widget, QStyleOptionButton), widget)
    assert slot.size() == QSize(19, 15)
    assert pixel(widget, QPoint(slot.x() + 1, slot.center().y())) == QColor("#125a8c")
    assert pixel(widget, slot.topRight()) != QColor("#125a8c")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_nested_arrow_images_respect_button_geometry(offscreen, tmp_path):
    arrow = art(tmp_path, "arrow", "#65b224")
    combo = QComboBox()
    combo.addItem("Option")
    configure(combo, "QComboBox::drop-down { width:32px; height:28px; background:#112233 }"
              f"QComboBox::down-arrow {{ width:11px; height:9px; top:3px; image:{arrow} }}")
    option = option_for(combo, QStyleOptionComboBox)
    target = combo.style().subControlRect(S.CC_ComboBox, option, S.SC_ComboBoxArrow, combo)
    assert target.size() == QSize(11, 9)
    assert pixel(combo, target.center()) == QColor("#65b224")
    assert pixel(combo, target.center() - QPoint(0, 8)) == QColor("#112233")

    spin = configure(QSpinBox(), "QSpinBox::up-button { width:25px; background:#222244 }"
                     "QSpinBox::down-button { width:25px; background:#222244 }"
                     f"QSpinBox::up-arrow, QSpinBox::down-arrow:off {{ width:10px; height:8px; image:{arrow} }}")
    option = option_for(spin, QStyleOptionSpinBox)
    for control in (S.SC_SpinBoxUp, S.SC_SpinBoxDown):
        slot = spin.style().subControlRect(S.CC_SpinBox, option, control, spin)
        assert spin.style().hitTestComplexControl(S.CC_SpinBox, option, slot.center(), spin) == control
        assert pixel(spin, slot.center()) == QColor("#65b224")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_menu_and_table_accessory_images(offscreen, tmp_path):
    glyph = art(tmp_path, "accessory", "#c24468")
    menu = QMenu()
    item = menu.addAction("Item")
    item.setCheckable(True)
    item.setChecked(True)
    submenu = menu.addMenu("More")
    submenu.addAction("Submenu")
    menu.setStyleSheet("QMenu { background:#fafafa; padding:4px }"
                       f"QMenu::indicator:checked {{ width:12px; height:12px; image:{glyph} }}"
                       f"QMenu::right-arrow {{ width:12px; height:12px; image:{glyph}; right:3px }}")
    menu.popup(QPoint(10, 10))
    for action, trailing in ((item, False), (submenu.menuAction(), True)):
        row = menu.actionGeometry(action)
        point = QPoint(row.right() - 8 if trailing else row.left() + 5, row.center().y())
        assert menu.actionAt(point) is action
        assert pixel(menu, point) == QColor("#c24468")
    menu.close()

    table = QTableWidget(2, 2)
    configure(table, "QTableCornerButton::section { background:#c24468 }", (220, 110))
    table.show()
    rect = table._corner_button.geometry()
    assert table.childAt(rect.center()) is table._corner_button
    assert pixel(table, rect.center()) == QColor("#c24468")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_theme_switcher_restyles_inactive_pages_and_reuses_proxy(offscreen):
    from examples.theme_switcher import build_showcase

    window, selector = build_showcase(offscreen)
    window.show()
    offscreen.processEvents()
    table = window.findChild(QTableWidget)
    assert table is not None and not table.isVisible()
    baseline = table.palette().color(QPalette.WindowText)
    ids = {id(widget.style()) for widget in offscreen.allWidgets()}
    for i in range(20):
        selector.setCurrentIndex(3 if i % 2 == 0 else 2)
        assert {id(widget.style()) for widget in offscreen.allWidgets()} == ids
        changed = table.palette().color(QPalette.WindowText) != baseline
        assert changed == (i % 2 == 0)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_menu_indicator_and_tool_arrow_art(offscreen, tmp_path):
    glyph = art(tmp_path, "glyph", "#e13669")
    push = QPushButton("Commands")
    menu = QMenu(push)
    menu.addAction("Option")
    push.setMenu(menu)
    configure(push, f"QPushButton::menu-indicator {{ width:12px; height:10px; right:8px; image:{glyph} }}",
              (140, 38))
    push.show()
    point = QPoint(push.width() - 14, 19)
    assert pixel(push, point) == QColor("#e13669")
    QTest.mouseClick(push, pos=point)
    assert menu.isVisible()
    menu.close()

    tool = configure(QToolButton(), f"QToolButton {{ qproperty-arrowType: LeftArrow }}"
                     f"QToolButton::arrow {{ width:13px; height:11px; image:{glyph} }}", (48, 38))
    assert tool.arrowType() == Qt.LeftArrow
    option = option_for(tool, QStyleOptionToolButton)
    button = tool.style().subControlRect(S.CC_ToolButton, option, S.SC_ToolButton, tool)
    assert button == tool.rect()
    assert pixel(tool, button.center()) == QColor("#e13669")
