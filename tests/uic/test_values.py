"""Property decoding through the three public Designer setup paths."""

from io import BytesIO

import pytest

from kestrelui import QtCore as C, QtGui as G, QtWidgets as W


def _form(value, declaration=""):
    return BytesIO((f'<ui version="4.0"><class>ValueForm</class>'
                    '<widget class="QWidget" name="root">'
                    f'{declaration}<property name="sample" stdset="0">{value}</property>'
                    '</widget></ui>').encode())


def case(xml, expected, id, reader=None):
    return pytest.param(xml, expected, reader, id=id)


_VALUES = [
    case("<bool>true</bool>", True, "true"),
    case("<bool>false</bool>", False, "false"),
    case("<bool>1</bool>", True, "numeric-true"),
    case("<number>-23</number>", -23, "signed"),
    case("<uint>4294967295</uint>", 4294967295, "unsigned"),
    case("<longlong>-9223372036854775808</longlong>", -(2**63), "signed-64"),
    case("<ulonglong>18446744073709551615</ulonglong>", 2**64 - 1, "unsigned-64"),
    case("<double>-0.125</double>", -.125, "double"),
    case("<float>0.5</float>", .5, "float"),
    case('<string notr="true">東京 &amp; Oslo</string>', "東京 & Oslo", "unicode"),
    case("<string>  leading and trailing  </string>", "  leading and trailing  ", "whitespace"),
    case("<string/>", "", "empty-string"),
    case("<cstring>fieldEdit</cstring>", "fieldEdit", "cstring"),
    case("<enum>Qt::Horizontal</enum>", C.Qt.Horizontal, "flat-enum"),
    case("<enum>Qt::Orientation::Vertical</enum>", C.Qt.Vertical, "scoped-enum"),
    case("<enum>QFrame::StyledPanel</enum>", W.QFrame.StyledPanel, "widget-enum"),
    case("<set>Qt::AlignLeft | Qt::AlignVCenter</set>", C.Qt.AlignLeft | C.Qt.AlignVCenter, "flags"),
    case("<set>Qt::ItemIsSelectable|Qt::ItemIsEnabled</set>", C.Qt.ItemIsSelectable | C.Qt.ItemIsEnabled,
         "item-flags"),
    case("<set/>", 0, "empty-flags"),
    case("<layoutDirection>Qt::RightToLeft</layoutDirection>", C.Qt.RightToLeft, "layout-direction"),
    case("<rect><x>-1</x><y>8</y><width>90</width><height>42</height></rect>", C.QRect(-1, 8, 90, 42), "rect"),
    case("<rectf><x>-0.5</x><y>8.125</y><width>90.75</width><height>42.5</height></rectf>",
         C.QRectF(-.5, 8.125, 90.75, 42.5), "rectf"),
    case("<size><width>80</width><height>30</height></size>", C.QSize(80, 30), "size"),
    case("<sizef><width>80.75</width><height>30.5</height></sizef>", C.QSizeF(80.75, 30.5), "sizef"),
    case("<point><x>24</x><y>-17</y></point>", C.QPoint(24, -17), "point"),
    case("<pointf><x>24.75</x><y>-17.125</y></pointf>", C.QPointF(24.75, -17.125), "pointf"),
    case("<color><red>42</red><green>86</green><blue>184</blue></color>",
         G.QColor(42, 86, 184), "solid-color"),
    case('<color alpha="26"><red>25</red><green>50</green><blue>75</blue></color>',
         G.QColor(25, 50, 75, 26), "color-alpha"),
    case("<cursor>13</cursor>", C.Qt.PointingHandCursor, "cursor-number", G.QCursor.shape),
    case("<cursorShape>Qt::IBeamCursor</cursorShape>", C.Qt.IBeamCursor, "cursor-enum", G.QCursor.shape),
    case("<cursorshape>CrossCursor</cursorshape>", C.Qt.CrossCursor, "cursor-unqualified", G.QCursor.shape),
    case("<date><year>2024</year><month>2</month><day>29</day></date>", C.QDate(2024, 2, 29), "date"),
    case("<time><hour>23</hour><minute>59</minute><second>58</second><msec>125</msec></time>",
         C.QTime(23, 59, 58, 125), "time"),
    case("<datetime><year>2025</year><month>11</month><day>5</day><hour>9</hour><minute>30</minute>"
         "<second>1</second></datetime>", C.QDateTime(C.QDate(2025, 11, 5), C.QTime(9, 30, 1)), "datetime"),
    case("<url><string>https://example.org/a?q=1&amp;x=2</string></url>",
         C.QUrl("https://example.org/a?q=1&x=2"), "url"),
    case("<url><string>qrc:/designer/open.svg</string></url>", C.QUrl("qrc:/designer/open.svg"), "resource-url"),
    case("<stringlist><string>One</string><string>Deux</string><string/></stringlist>",
         ["One", "Deux", ""], "string-list"),
    case("<stringlist/>", [], "empty-string-list"),
    case("<char><unicode>937</unicode></char>", "Ω", "char"),
    case('<locale language="English" country="UnitedKingdom"/>', "en_GB", "locale", C.QLocale.name),
    case('<locale language="French" country="France"/>', "fr_FR", "locale-france", C.QLocale.name),
    case('<brush brushstyle="Dense4Pattern"><color alpha="68"><red>2</red><green>3</green><blue>4</blue>'
         '</color></brush>', (C.Qt.Dense4Pattern, G.QColor(2, 3, 4, 68)), "pattern-brush",
         lambda brush: (brush.style(), brush.color())),
    case("<pixmap/>", True, "empty-pixmap", G.QPixmap.isNull),
    case("<iconset/>", True, "empty-icon", G.QIcon.isNull),
]


@pytest.mark.parametrize("xml,expected,reader", _VALUES)
def test_property_values(setup_form, xml, expected, reader):
    root, _ = setup_form(_form(xml))
    value = root.property("sample")
    assert (reader(value) if reader is not None else value) == expected


@pytest.mark.parametrize("declaration", [
    '<sizepolicy hsizetype="Expanding" vsizetype="Fixed">'
    '<horstretch>13</horstretch><verstretch>201</verstretch></sizepolicy>',
    '<sizepolicy><hsizetype>7</hsizetype><vsizetype>0</vsizetype>'
    '<horstretch>13</horstretch><verstretch>201</verstretch></sizepolicy>',
    '<sizepolicy hsizetype="QSizePolicy::Expanding" vsizetype="QSizePolicy::Fixed">'
    '<horstretch>13</horstretch><verstretch>201</verstretch></sizepolicy>',
])
def test_size_policy_attributes_and_legacy_numbers(setup_form, declaration):
    root, _ = setup_form(_form(declaration))
    policy = root.property("sample")
    assert policy.horizontalPolicy() == W.QSizePolicy.Expanding
    assert policy.verticalPolicy() == W.QSizePolicy.Fixed
    assert policy.horizontalStretch() == 13
    assert policy.verticalStretch() == 201


@pytest.mark.parametrize("xml,expected", [
    ("<family>DejaVu Serif</family><pointsize>18</pointsize><weight>75</weight>"
     "<italic>true</italic><underline>true</underline>", ("DejaVu Serif", 18, 75, True, True)),
    ("<family>DejaVu Sans</family><pointsize>11</pointsize><fontweight>QFont::DemiBold</fontweight>"
     "<italic>false</italic><underline>false</underline>", ("DejaVu Sans", 11, 63, False, False)),
    ("<family>DejaVu Sans Mono</family><pointsize>12</pointsize><bold>true</bold>",
     ("DejaVu Sans Mono", 12, 75, False, False)),
])
def test_font_fields(setup_form, xml, expected):
    root, _ = setup_form(_form(f"<font>{xml}</font>"))
    font = root.property("sample")
    assert (font.family(), font.pointSize(), font.weight(), font.italic(), font.underline()) == expected


@pytest.mark.parametrize("group,role", [
    ("active", "Window"), ("inactive", "Button"), ("disabled", "WindowText"),
    ("disabled", "PlaceholderText"), ("active", "Highlight"), ("inactive", "Base"),
])
def test_palette_groups_and_roles(setup_form, group, role):
    root, _ = setup_form(_form(
        f'<palette><{group}><colorrole role="{role}"><brush brushstyle="SolidPattern">'
        f'<color alpha="155"><red>12</red><green>36</green><blue>104</blue></color>'
        f'</brush></colorrole></{group}></palette>'))
    palette = root.property("sample")
    brush = palette.brush(getattr(G.QPalette, group.capitalize()), getattr(G.QPalette, role))
    assert brush.style() == C.Qt.SolidPattern
    assert brush.color() == G.QColor(12, 36, 104, 155)


@pytest.mark.parametrize("kind,coords,reader,expected", [
    ("LinearGradient", 'startx="1" starty="2" endx="3" endy="4"',
     lambda gradient: (gradient.start(), gradient.finalStop()), (C.QPointF(1, 2), C.QPointF(3, 4))),
    ("RadialGradient", 'centralx="1" centraly="2" focalx="3" focaly="4" radius="5"',
     lambda gradient: (gradient.center(), gradient.focalPoint(), gradient.radius()),
     (C.QPointF(1, 2), C.QPointF(3, 4), 5)),
    ("ConicalGradient", 'centralx="2" centraly="3" angle="45"',
     lambda gradient: (gradient.center(), gradient.angle()), (C.QPointF(2, 3), 45)),
])
def test_gradient_brush(setup_form, kind, coords, reader, expected):
    root, _ = setup_form(_form(
        f'<brush><gradient type="{kind}" {coords} spread="RepeatSpread" coordinatemode="ObjectMode">'
        '<gradientStop position="0.25"><color><red>1</red><green>2</green><blue>3</blue></color></gradientStop>'
        '<gradientStop position="0.75"><color><red>4</red><green>5</green><blue>6</blue></color></gradientStop>'
        '</gradient></brush>'))
    gradient = root.property("sample").gradient()
    assert gradient.type() == getattr(G.QGradient, kind)
    assert reader(gradient) == expected
    assert gradient.coordinateMode() == G.QGradient.ObjectMode
    assert gradient.spread() == G.QGradient.RepeatSpread
    assert gradient.stops() == [(.25, G.QColor(1, 2, 3)), (.75, G.QColor(4, 5, 6))]


@pytest.mark.parametrize("mode", list(G.QIcon.Mode))
@pytest.mark.parametrize("state", list(G.QIcon.State))
def test_iconset_each_state(setup_form, tmp_path, mode, state):
    # Different dimensions prove all variants remain independently available.
    parts = []
    for index, entry in enumerate((m, s) for m in G.QIcon.Mode for s in G.QIcon.State):
        width = 10 + index
        asset = tmp_path / f"{width}.svg"
        asset.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="16">'
                         '<rect width="100%" height="100%" fill="#703018"/></svg>')
        tag = (entry[0].name + entry[1].name).lower()
        parts.append(f"<{tag}>{asset.name}</{tag}>")
    source = _form("<iconset>" + "".join(parts) + "</iconset>")
    source.name = str(tmp_path / "icons.ui")
    root, _ = setup_form(source)
    icon = root.property("sample")
    assert icon.availableSizes(mode, state) == [C.QSize(10 + int(mode) * 2 + int(state), 16)]
    assert not icon.pixmap(C.QSize(14, 14), mode, state).isNull()


@pytest.mark.parametrize("registered", [False, True], ids=["fallback", "theme"])
def test_icon_theme_and_fallback(setup_form, tmp_path, registered):
    asset = tmp_path / "theme.svg"
    asset.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">'
                     '<circle cx="8" cy="8" r="6" fill="blue"/></svg>')
    G.QIcon.registerTheme({"notes": str(asset)} if registered else {})
    try:
        source = _form('<iconset theme="notes"><normaloff>theme.svg</normaloff></iconset>')
        source.name = str(tmp_path / "theme.ui")
        root, _ = setup_form(source)
        icon = root.property("sample")
        assert icon.name() == ("notes" if registered else "")
        assert icon.availableSizes() == [C.QSize(16, 16)]
    finally:
        G.QIcon.registerTheme({})
