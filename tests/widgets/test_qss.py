"""Clean-room QSS parser, cascade, lifecycle and pixel regressions."""

import itertools

import pytest

from kestrelui.core import Property, QEvent, QPoint, QRect, QSize, Qt
from kestrelui.gui import QColor, QFont, QIcon, QImage, QPalette, kestrelDarkPalette
from kestrelui.test import QTest, grabWindow, offscreen as session, offscreen_fixture  # noqa: F401
from kestrelui.widgets import (
    QAbstractScrollArea, QDialog, QFrame, QGroupBox, QLabel, QLineEdit, QMainWindow,
    QPlainTextEdit, QPushButton, QScrollArea, QSizeGrip, QSplitter, QStackedWidget,
    QStatusBar, QStyle, QTextEdit, QToolButton, QToolTip, QVBoxLayout, QWidget,
)
from kestrelui.widgets._qss.computed import resolve_brush
from kestrelui.widgets._qss.matching import STATE_BITS, Subject, matches
from kestrelui.widgets._qss.parser import parse
from kestrelui.widgets._qss.values import BORDERS, Length


def _values(source):
    return dict(parse(source, inline=True).rules[0].values)


@pytest.mark.parametrize("padding", ["", " ", "\n", "\t", "/* comment */", "\r\n"])
@pytest.mark.parametrize(("source", "expected"), [
    ("QPushButton{color:red;}", {"color": QColor("red")}),
    ("a,b{color:blue;}", {"color": QColor("blue")}),
    ("*{something-new: 5; color: green;}", {"color": QColor("green")}),
    ("*{nocolon; color: blue;}", {"color": QColor("blue")}),
    ("*{color: not-a-color; padding:4px;}", {"padding-top": Length(4)}),
    ("*{color: rgb(1,2; font-style:italic;}", {"font-style": "italic"}),
    ('*{qproperty-title:"a; } b";}', {"qproperty-title": '"a; } b"'}),
    ("@import url('x'); *{color:blue ! important;}", {"color": QColor("blue")}),
    ("@media (screen) {a { color: red }} *{color:green;}", {"color": QColor("green")}),
    ('QLabel[title="a,b"] { background-image: url("image one.png"); }', {"background-image": "image one.png"}),
    ("broken[attr, a{color:red} *{color:blue;}", {"color": QColor("blue")}),
    ("* { CoLoR:Red !IMPORTANT; color: green; }", {"color": QColor("green")}),
])
def test_declaration_recovery_and_token_boundaries(source, expected, padding):
    actual = _values(padding + source + padding)
    for name, value in expected.items():
        assert actual[name] == value


@pytest.mark.parametrize("unit", ["", "px", "pt", "em", "ex"])
@pytest.mark.parametrize(("number", "expanded"), [
    ("3", (3, 3, 3, 3)), ("2 4", (2, 4, 2, 4)),
    ("1 2 3", (1, 2, 3, 2)), ("0 1 2 3", (0, 1, 2, 3)),
    (".5 3.25", (.5, 3.25, .5, 3.25)),
])
@pytest.mark.parametrize("property_name", ["margin", "padding", "border-width"])
def test_edge_values(number, expanded, unit, property_name):
    raw = " ".join(value + unit for value in number.split())
    values = _values(f"{property_name}: {raw}")
    assert tuple(values.values()) == tuple(Length(value, unit or "px") for value in expanded)


@pytest.mark.parametrize(("source", "rgba"), [
    ("rebeccapurple", None), ("darkolivegreen", (85, 107, 47, 255)), ("transparent", (0, 0, 0, 0)),
    ("#abc", (170, 187, 204, 255)), ("#aabbcc", (170, 187, 204, 255)), ("#80aabbcc", (170, 187, 204, 128)),
    ("rgb(255,0,128)", (255, 0, 128, 255)), ("rgb(100%, 0%, 50%)", (255, 0, 128, 255)),
    ("rgba(100%, 0, 50%, 25%)", (255, 0, 128, 64)), ("rgba(255,0,128,127)", (255, 0, 128, 127)),
    ("hsv(120,255,255)", (0, 255, 0, 255)), ("hsva(120,100%,100%,50%)", (0, 255, 0, 127)),
    ("hsl(240,100%,50%)", (0, 0, 255, 255)), ("hsla(240,100%,50%,64)", (0, 0, 255, 64)),
    ("palette(highlight)", "highlight"), ("palette(WindowText)", "text"),
])
@pytest.mark.parametrize("property_name", ["color", "background-color", "selection-background-color",
                                         "alternate-background-color"])
def test_color_forms(source, rgba, property_name):
    values = _values(f"font-style: normal; {property_name}: {source}")
    if rgba is None:
        assert property_name not in values
    else:
        palette = QPalette()
        actual = resolve_brush(values[property_name], palette).color()
        if isinstance(rgba, str):
            assert actual == palette.color(QPalette.Highlight if rgba == "highlight" else QPalette.WindowText)
        else:
            assert actual.getRgb() == rgba


@pytest.mark.parametrize("spread", ["pad", "repeat", "reflect"])
@pytest.mark.parametrize(("kind", "points"), [
    ("qlineargradient", "x1:0,y1:0,x2:1,y2:1"),
    ("qradialgradient", "cx:0.5,cy:0.5,radius:0.6,fx:0.3,fy:0.4"),
    ("qconicalgradient", "cx:0.5,cy:0.5,angle:45"),
])
@pytest.mark.parametrize("reverse", [False, True])
def test_gradient_fields(kind, points, spread, reverse):
    stops = ["stop:0 rgba(255,0,0,128)", "stop:1 palette(Base)"]
    if reverse:
        stops.reverse()
    values = _values(f"background: {kind}({points}, spread:{spread}, {','.join(stops)})")
    spec = values["background-color"]
    gradient = resolve_brush(spec, QPalette()).gradient()
    assert spec.kind == kind
    assert gradient.spread().name.lower().startswith(spread)
    assert gradient.stops()[0][1] == QColor("#80ff0000")
    assert gradient.stops()[-1][1] == QPalette().color(QPalette.Base)


@pytest.mark.parametrize("style", sorted(BORDERS))
@pytest.mark.parametrize("side", ["top", "left", "bottom", "right"])
def test_individual_border(style, side):
    assert _values(f"border-{side}: #f00 {style} 2px") == {
        f"border-{side}-width": Length(2), f"border-{side}-style": style,
        f"border-{side}-color": QColor("#f00"),
    }


@pytest.mark.parametrize("control", ["", "::title", "::handle", "::future"])
@pytest.mark.parametrize(("prefix", "score"), [
    ("*", (0, 0, 0)), ("QPushButton", (0, 0, 1)), (".QPushButton", (0, 1, 0)),
    ("QPushButton:enabled:!checked", (0, 2, 1)), ("#leaf", (1, 0, 0)),
    ('QWidget QPushButton#leaf[severity="error"]', (1, 1, 2)),
    ('QFrame#frame > .QPushButton#a#b:hover[flat=false]', (3, 3, 1)),
])
def test_specificity_components(prefix, score, control):
    selector = parse(f"{prefix}{control} {{color:red}}").rules[0].selector
    assert selector.specificity == score
    assert selector.subcontrol == control[2:]


@pytest.mark.parametrize("pseudo", sorted(STATE_BITS))
@pytest.mark.parametrize("negated", [False, True])
@pytest.mark.parametrize("active", [False, True])
def test_state_mask_and_negation(pseudo, negated, active):
    selector = parse(f"QPushButton::indicator:{'!' if negated else ''}{pseudo} {{color:red}}").rules[0].selector
    subject = Subject(QPushButton, "", (), STATE_BITS[pseudo] if active else 0)
    assert matches(selector, (subject,)) is (active != negated)


@pytest.mark.parametrize("dedicated_sheet", [False, True])
@pytest.mark.parametrize("subclass", [False, True])
@pytest.mark.parametrize(("selector", "value", "matches_exact", "matches_subclass"), [
    ("QAbstractButton", None, True, True), (".QPushButton", None, True, False),
    ("QPushButton#leaf", None, True, True), ("#missing", None, False, False),
    ('[tags~="a"]', ["b", "a"], True, True), ('[tags|="a"]', "a-BC", True, True),
    ('[tags|="a"]', "AB", False, False), ('[tags=""]', "", True, True),
    ("[tags]", None, False, False), ("[tags]", 0, True, True),
    ('[tags="true"]', True, True, True), ('[flat="false"]', None, True, True),
    ("QGroupBox QPushButton", None, True, True), ("QGroupBox > QPushButton", None, False, False),
    ("QGroupBox > QFrame > QPushButton:!flat:enabled", None, True, True),
    ("QGroupBox > QWidget QPushButton:!enabled", None, False, False),
])
def test_matching_on_real_widgets(offscreen, selector, value, matches_exact, matches_subclass, subclass, dedicated_sheet):
    class ChildButton(QPushButton):
        pass

    host = QGroupBox()
    middle = QFrame(host)
    leaf = (ChildButton if subclass else QPushButton)(middle)
    leaf.setObjectName("leaf")
    if value is not None:
        leaf.setProperty("tags", value)
    source = f"{selector} {{color:red}}"
    (host if dedicated_sheet else offscreen).setStyleSheet(source)
    expected = matches_subclass if subclass else matches_exact
    assert (leaf.palette().color(QPalette.ButtonText) == QColor("red")) is expected


@pytest.mark.parametrize(("strong", "weak"), [
    ("#target", "QPushButton"), ("#target", "*:enabled"), ("#target", ".QPushButton[flat=false]"),
    ("QPushButton:enabled", "QPushButton"), ("QWidget > QPushButton", "QPushButton"),
    (".QPushButton", "QWidget QPushButton"), ("QPushButton", "*"),
    ("QPushButton:enabled:!flat", "[flat=false]"), ("[flat=false]", "QWidget > QPushButton"),
    ("QWidget QPushButton", "*"),
])
@pytest.mark.parametrize("strong_last", [False, True])
@pytest.mark.parametrize("local_override", [False, True])
def test_cascade_priority(offscreen, strong, weak, strong_last, local_override):
    host = QWidget()
    button = QPushButton(host)
    button.setObjectName("target")
    rules = [f"{strong} {{color:blue}}", f"{weak} {{color:red !important}}"]
    offscreen.setStyleSheet(" ".join(reversed(rules) if strong_last else rules))
    if local_override:
        host.setStyleSheet("* {color:green}")
    assert button.palette().color(QPalette.ButtonText) == QColor("green" if local_override else "blue")


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_gradient_radius_pointer_and_focus(offscreen):
    host = QWidget()
    host.resize(240, 140)
    button = QPushButton(host)
    button.setGeometry(20, 20, 130, 42)
    button.setStyleSheet("""
        QPushButton { border:2px solid #c00; border-radius:6px; padding:4px 10px;
                      background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 blue,stop:1 lime); }
        QPushButton:hover { background:gold; }
        QPushButton:hover:pressed { background:cyan; }
        QPushButton:focus { border-color:magenta; }
    """)
    host.show()
    offscreen.processEvents()
    dpr = int(button.devicePixelRatio())
    image = button.grab().toImage()
    assert image.pixelColor(0, 0).alpha() == 0
    assert image.pixelColor(0, 20 * dpr) in (QColor("#c00"), QColor("magenta"))
    assert image.pixelColor(65 * dpr, 3 * dpr).blue() > 220
    assert image.pixelColor(65 * dpr, 38 * dpr).green() > 220
    assert button.testAttribute(Qt.WA_Hover)
    QTest.mouseMove(button, button.rect().center())
    assert grabWindow(host).pixelColor(85 * dpr, 40 * dpr) == QColor("gold")
    QTest.mousePress(button, pos=button.rect().center())
    assert grabWindow(host).pixelColor(85 * dpr, 40 * dpr) == QColor("cyan")
    QTest.mouseRelease(button, pos=button.rect().center())
    assert grabWindow(host).pixelColor(85 * dpr, 40 * dpr) == QColor("gold")


@pytest.mark.parametrize("mode", ["stretch", "repeat", "round"])
@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_nine_slice_preserves_corners(offscreen, tmp_path, mode):
    source = QImage(9, 9, QImage.Format_ARGB32)
    source.fill(QColor("blue"))
    for x, y, name in ((0, 0, "red"), (6, 0, "green"), (0, 6, "yellow"), (6, 6, "cyan")):
        for dx, dy in itertools.product(range(3), repeat=2):
            source.setPixelColor(x + dx, y + dy, QColor(name))
    path = tmp_path / "border image.png"
    assert source.save(str(path))
    button = QPushButton()
    button.resize(81, 41)
    button.setStyleSheet(f'border-image:url("{path}") 3 3 3 3 {mode};')
    dpr = int(button.devicePixelRatio())
    image = button.grab().toImage()
    for x, y, name in ((1, 1, "red"), (79, 1, "green"), (1, 39, "yellow"), (79, 39, "cyan")):
        assert image.pixelColor(x * dpr, y * dpr) == QColor(name)
    assert image.pixelColor(4 * dpr, dpr) == QColor("blue")
    assert image.pixelColor(40 * dpr, 20 * dpr) == QColor("blue")


@pytest.mark.parametrize("class_name", [QWidget, QFrame, QLabel, QPushButton, QToolButton, QLineEdit,
                                    QPlainTextEdit, QTextEdit, QAbstractScrollArea, QScrollArea,
                                    QGroupBox, QMainWindow, QDialog, QStatusBar, QStackedWidget])
@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_box_and_layout_for_supported_widgets(offscreen, class_name):
    widget = class_name()
    widget.setAttribute(Qt.WA_StyledBackground)
    widget.resize(125, 84)
    widget.setStyleSheet(f"""{class_name.__name__} {{
        margin:3px; border:2px solid red; padding:4px; background:#123456; min-width:110px;
    }}""")
    assert widget.minimumWidth() >= 110
    dpr = int(widget.devicePixelRatio())
    image = widget.grab().toImage()
    assert image.pixelColor(0, 20 * dpr).alpha() == 0
    assert image.pixelColor(3 * dpr, 20 * dpr) == QColor("red")
    assert image.pixelColor(6 * dpr, 20 * dpr) == QColor("#123456")


@pytest.mark.parametrize("dedicated", [False, True])
@pytest.mark.parametrize("dynamic_property", ["severity", "kind"])
def test_palette_font_repolish_reparent_and_restore(offscreen, dedicated, dynamic_property):
    host, other = QFrame(), QFrame()
    label = QLabel("Some text", host)
    label.setFont(QFont("serif", 11))
    original_font, original_palette = label.font(), label.palette()
    label.setObjectName("target")
    sheet = f'QFrame[scope="active"] > QLabel#target[{dynamic_property}="error"] {{' \
            'color:red; font:bold 14pt "Noto Sans"; qproperty-wordWrap:true; qproperty-alignment:AlignRight; }'
    (host if dedicated else offscreen).setStyleSheet(sheet)
    host.setProperty("scope", "active")
    label.setProperty(dynamic_property, "error")
    assert label.palette().color(QPalette.WindowText) == QColor("red")
    assert label.wordWrap()
    assert label.alignment() == Qt.AlignRight
    assert label.font().bold() and label.font().pointSize() == 14 and label.font().family() == "Noto Sans"
    style = label.style()
    style.unpolish(label)
    assert label.font() == original_font
    style.polish(label)
    assert label.font().pointSize() == 14
    label.setParent(other)
    assert label.font() == original_font
    assert label.palette() == original_palette
    label.setParent(host)
    assert label.font().pointSize() == 14
    (host if dedicated else offscreen).setStyleSheet("")
    assert label.font() == original_font
    assert label.palette() == original_palette


def test_widget_background_attribute_and_style_events(offscreen):
    class Target(QWidget):
        changes = 0

        def changeEvent(self, event):
            if event.type() == QEvent.StyleChange:
                self.changes += 1

    host = QWidget()
    host.resize(64, 64)
    label = Target(host)
    label.setGeometry(8, 8, 50, 50)
    host.show()
    original = host.grab().toImage().pixelColor(12, 12)
    label.setStyleSheet("Target { background:red; }")
    assert label.changes == 1
    assert host.grab().toImage().pixelColor(12, 12) == original
    assert label.grab().toImage().pixelColor(4, 4) == QColor("red")
    label.setAttribute(Qt.WA_StyledBackground)
    assert host.grab().toImage().pixelColor(12, 12) == QColor("red")
    label.setStyleSheet("")
    assert label.changes == 2


def test_size_hints_constraints_and_spacing(offscreen):
    root = QWidget()
    layout = QVBoxLayout(root)
    button = QPushButton("Run")
    layout.addWidget(button)
    original = button.sizeHint()
    root.setStyleSheet("QWidget { spacing: 13px; } QPushButton { padding:4px 10px; }")
    assert button.sizeHint() == original + QSize(20, 8)
    assert layout.spacing() == 13
    button.setStyleSheet("min-width:200px; max-width:210px;")
    assert button.minimumSizeHint().width() == 220
    assert button.sizeHint().width() == 220
    assert button.minimumWidth() == 220
    assert button.maximumWidth() == 230
    root.setStyleSheet("")
    button.setStyleSheet("")
    assert button.sizeHint() == original
    assert button.minimumWidth() == 0


def test_qproperty_typed_conversions(offscreen, tmp_path):
    picture = QImage(4, 4, QImage.Format_ARGB32)
    picture.fill(QColor("red"))
    path = str(tmp_path / "icon.png")
    assert picture.save(path)

    def prop(kind):
        def get(widget):
            return widget.fields.get(kind)
        def put(widget, value):
            widget.fields[kind] = value
        return Property(kind, get, put)

    class Target(QWidget):
        sizeValue = prop(QSize)
        rectValue = prop(QRect)
        colorValue = prop(QColor)
        fontValue = prop(QFont)
        iconValue = prop(QIcon)
        floatValue = prop(float)
        intValue = prop(int)
        strValue = prop(str)
        boolValue = prop(bool)

        def __init__(self):
            super().__init__()
            self.fields = {}

    widget = Target()
    widget.setStyleSheet(f"""
        Target {{ qproperty-sizeValue: 15px 20px;
                  qproperty-rectValue:rect(1,2,3,4); qproperty-colorValue:gold;
                  qproperty-fontValue: italic 14pt serif; qproperty-iconValue:url("{path}");
                  qproperty-floatValue: 1.25; qproperty-intValue:42;
                  qproperty-strValue:"a string"; qproperty-boolValue:true; }}
        Target:enabled {{ qproperty-intValue:43; }}
    """)
    assert widget.sizeValue == QSize(15, 20)
    assert widget.rectValue == QRect(1, 2, 3, 4)
    assert widget.colorValue == QColor("gold")
    assert widget.fontValue.italic() and widget.fontValue.pointSize() == 14
    assert not widget.iconValue.isNull()
    assert (widget.floatValue, widget.intValue, widget.strValue, widget.boolValue) == (1.25, 42, "a string", True)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_selection_colors_and_placeholder_role(offscreen):
    field = QLineEdit("abcde")
    field.resize(120, 34)
    field.setStyleSheet("selection-background-color:green; selection-color:red; color:blue;")
    field.selectAll()
    image = field.grab().toImage()
    assert field.palette().color(QPalette.Text) == QColor("blue")
    assert field.palette().color(QPalette.PlaceholderText) != QColor("blue")
    assert any(image.pixelColor(x, y) == QColor("green")
               for x in range(4, image.width() // 2) for y in range(image.height()))


def test_password_mask_character_and_delay():
    time = [0.]
    with session(clock=lambda: time[0]) as app:
        field = QLineEdit()
        field.setEchoMode(QLineEdit.Password)
        field.setStyleSheet("lineedit-password-character:42; lineedit-password-mask-delay:100;")
        field.show()
        app.processEvents()
        QTest.keyClicks(field, "ab")
        assert field.displayText() == "*b"
        time[0] += .11
        app.processEvents()
        assert field.displayText() == "**"
        assert field.style().styleHint(QStyle.SH_LineEdit_PasswordMaskDelay, None, field) == 100


def test_splitter_handle_and_tooltip(offscreen):
    splitter = QSplitter(Qt.Horizontal)
    splitter.addWidget(QLabel("One"))
    splitter.addWidget(QLabel("Two"))
    splitter.setStyleSheet("QSplitter::handle { width:12px; background:red; }")
    splitter.show()
    offscreen.processEvents()
    assert splitter.handleWidth() == 12
    handle = splitter.handle(1)
    assert handle.grab().toImage().pixelColor(3, 3) == QColor("red")
    offscreen.setPalette(kestrelDarkPalette())
    offscreen.setStyleSheet("QToolTip { background: #123456; color: yellow; padding: 10px; opacity: 190; }")
    QToolTip.showText(QPoint(40, 40), "Help", splitter)
    offscreen.processEvents()
    bubble = offscreen._tooltip_controller._bubble
    assert bubble.windowOpacity() == pytest.approx(190 / 255)
    assert bubble.grab().toImage().pixelColor(3, 3) == QColor("#123456")


@pytest.mark.parametrize("file_source", ["cwd", "resource"])
@pytest.mark.parametrize("repeat", ["repeat", "repeat-x", "repeat-y", "no-repeat"])
def test_background_origin_clip_repeat_and_loading(offscreen, tmp_path, monkeypatch, file_source, repeat):
    from kestrelui.core import QResource

    monkeypatch.chdir(tmp_path)
    sample = QImage(4, 4, QImage.Format_ARGB32)
    sample.fill(QColor("blue"))
    assert sample.save("stamp.png")
    use_resource = file_source == "resource"
    if use_resource:
        assert QResource.registerResource(str(tmp_path), "/qss-test")
    try:
        url = ":/qss-test/stamp.png" if use_resource else "stamp.png"
        frame = QFrame()
        frame.resize(48, 48)
        frame.setStyleSheet(f"""
            margin:2px; border:3px solid red; padding:6px; background-color:yellow;
            background-image:url({url}); background-origin:content; background-clip:padding;
            background-repeat:{repeat}; background-position: top left;
        """)
        image = frame.grab().toImage()
        assert image.pixelColor(2, 21) == QColor("red")
        assert image.pixelColor(11, 11) == QColor("blue")
        assert image.pixelColor(23, 11) == QColor("blue" if repeat in ("repeat", "repeat-x") else "yellow")
        assert image.pixelColor(11, 23) == QColor("blue" if repeat in ("repeat", "repeat-y") else "yellow")
    finally:
        if use_resource:
            assert QResource.unregisterResource(str(tmp_path), "/qss-test")


@pytest.mark.parametrize("focus_border", ["", "border:2px solid magenta", "outline:none"])
def test_stylesheet_focus_overlay(offscreen, focus_border):
    window = QWidget()
    window.resize(170, 80)
    anchor = QWidget(window)
    anchor.setFocusPolicy(Qt.TabFocus)
    anchor.setGeometry(0, 0, 1, 1)
    field = QLineEdit(window)
    field.setGeometry(20, 25, 110, 36)
    field.setStyleSheet(f"QLineEdit {{background:white; border:1px solid blue;}} QLineEdit:focus {{{focus_border}}}")
    window.show()
    offscreen.processEvents()
    before = grabWindow(window).pixelColor(70, 23)
    QTest.keyClick(anchor, Qt.Key_Tab)
    assert field.hasFocus()
    after = grabWindow(window).pixelColor(70, 23)
    assert (before != after) is (not focus_border)


def test_repolish_name_and_custom_styles(offscreen):
    app_style = offscreen.style()
    label = QLabel()
    label.setStyleSheet("#special {color:green;} QLabel {color:blue;}")
    assert label.palette().color(QPalette.WindowText) == QColor("blue")
    label.setObjectName("special")
    assert label.palette().color(QPalette.WindowText) == QColor("green")
    label.setStyleSheet("")
    assert label.style() is app_style
    offscreen.setStyleSheet("QLabel {color:red;}")
    assert offscreen.style() is label.style()
    offscreen.setStyleSheet("")
    assert offscreen.style() is label.style() is app_style


def test_group_title_status_item_and_main_separator(offscreen):
    from kestrelui.widgets import QDockWidget

    offscreen.setStyleSheet("""
        QGroupBox { margin-top:18px; border:1px solid black; }
        QGroupBox::title {
            subcontrol-origin:margin; subcontrol-position:top right; color:blue;
            padding:3px; background:yellow; right:3px;
        }
        QMainWindow::separator { width:10px; background:magenta; }
        QStatusBar::item { background:lime; }
    """)
    group = QGroupBox("Title")
    group.resize(160, 80)
    title = group._title_rect()
    assert title.right() == group.rect().right() - 3
    assert group.grab().toImage().pixelColor(title.x() + 1, title.y() + 1) == QColor("yellow")
    main = QMainWindow()
    main.resize(400, 200)
    main.setCentralWidget(QWidget())
    dock = QDockWidget("Tools", main)
    dock.setWidget(QWidget())
    main.addDockWidget(Qt.LeftDockWidgetArea, dock)
    status = main.statusBar()
    badge = QWidget()
    badge.setMinimumSize(45, 16)
    status.addWidget(badge)
    main.show()
    offscreen.processEvents()
    divider = main._dock_dividers[Qt.LeftDockWidgetArea]
    assert divider.width() == 10
    assert divider.grab().toImage().pixelColor(4, 8) == QColor("magenta")
    pos = badge.geometry().center()
    assert status.grab().toImage().pixelColor(pos.x(), pos.y()) == QColor("lime")


def test_dynamic_selector_tracks_ancestor_with_its_own_sheet(offscreen):
    root = QWidget()
    middle = QWidget(root)
    child = QPushButton(middle)
    middle.setStyleSheet('QWidget[severity="error"] QPushButton { color:red; }')
    root.setProperty("severity", "error")
    assert child.palette().color(QPalette.ButtonText) == QColor("red")
    root.setProperty("severity", "ok")
    assert child.palette().color(QPalette.ButtonText) != QColor("red")
