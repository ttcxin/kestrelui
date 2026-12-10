"""Text sizing, frame content, selection, pixmaps, and label links."""

import pytest

from kestrelui.core import QPoint, Qt
from kestrelui.gui import QPixmap
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import QDesktopServices, QFormLayout, QFrame, QLabel, QWidget


def add_label(host, text, width=180, height=32):
    label = QLabel(text, host)
    label.setGeometry(18, 22, width, height)
    label.show()
    host._kestrel_app.processEvents()
    return label


@pytest.mark.parametrize("text", [
    "A series of words wraps to fit the width of the given label.",
    "<b>Several words in bold</b> and a long remainder of the paragraph",
    "One two three four five six seven eight nine ten eleven twelve",
    "Un deux trois quatre cinq six sept huit neuf dix onze douze",
])
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("margin", [0, 4, 8])
def test_word_wrap_width_and_margins(scene, text, direction, margin):
    _, host, _ = scene
    label = add_label(host, text)
    label.setLayoutDirection(direction)
    label.setMargin(margin)
    label.setWordWrap(True)
    assert label.hasHeightForWidth()
    assert label.heightForWidth(100) > label.heightForWidth(400)
    assert label.minimumSizeHint().width() < label.sizeHint().width()
    assert label.minimumSizeHint().width() >= margin * 2
    label.setWordWrap(False)
    assert label.heightForWidth(100) == -1


@pytest.mark.parametrize("format,rich", [(Qt.AutoText, True), (Qt.RichText, True), (Qt.PlainText, False)])
@pytest.mark.parametrize("navigation", ["signal", "external", "disabled"])
def test_link_hover_and_click(scene, monkeypatch, format, rich, navigation):
    _, host, _ = scene
    label = add_label(host, '<a href="x">go</a>')
    label.setTextFormat(format)
    if navigation == "disabled":
        label.setTextInteractionFlags(Qt.NoTextInteraction)
    label.setOpenExternalLinks(navigation == "external")
    target = []
    monkeypatch.setattr(QDesktopServices, "openUrl", target.append)
    hovered = QSignalSpy(label.linkHovered)
    clicked = QSignalSpy(label.linkActivated)
    pos = QPoint(6, 16)
    QTest.mouseMove(label, pos)
    QTest.mouseClick(label, pos=pos)
    QTest.mouseMove(host, QPoint(2, 2))
    active = rich and navigation != "disabled"
    assert hovered == ([["x"], [""]] if active else [])
    assert clicked == ([["x"]] if rich and navigation == "signal" else [])
    assert target == (["x"] if rich and navigation == "external" else [])


@pytest.mark.parametrize("direction,flags", [
    (1, Qt.TextSelectableByMouse), (-1, Qt.TextSelectableByMouse),
    (1, Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse),
    (-1, Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse),
])
def test_mouse_selection_clipboard(scene, direction, flags):
    app, host, _ = scene
    label = add_label(host, "sample text")
    label.setTextInteractionFlags(flags)
    points = (QPoint(0, 16), QPoint(120, 16))
    start, end = points[::direction]
    QTest.mousePress(label, pos=start)
    QTest.mouseMove(label, end)
    QTest.mouseRelease(label, pos=end)
    assert label.hasSelectedText() and label.selectedText() == "sample text"
    QTest.keyClick(label, Qt.Key_C, Qt.ControlModifier)
    assert app.clipboard().text() == "sample text"
    label.setSelection(4, -2)
    assert label.selectionStart() == 2 and label.selectedText() == "mp"


@pytest.mark.parametrize("text,key", [("&Name", Qt.Key_N), ("&& &Date", Qt.Key_D), ("A &City", Qt.Key_C)])
def test_mnemonic_redirects_focus(scene, text, key):
    _, host, _ = scene
    field = QWidget(host)
    field.setGeometry(20, 65, 120, 32)
    field.setFocusPolicy(Qt.StrongFocus)
    field.show()
    label = add_label(host, text)
    label.setBuddy(field)
    QTest.keyClick(host, key, Qt.AltModifier)
    assert field.hasFocus() and label.buddy() is field


def test_form_layout_creates_label_with_buddy(scene):
    _, host, _ = scene
    form = QFormLayout(host)
    field = QWidget()
    form.addRow("&Name", field)
    label = form.labelForField(field)
    assert isinstance(label, QFrame)
    assert isinstance(label, QLabel)
    assert label.buddy() is field


@pytest.mark.parametrize("scaled", [True, False])
@pytest.mark.parametrize("dpr", [1, 2])
def test_label_pixmap_geometry_and_clear(scene, scaled, dpr):
    _, host, _ = scene
    label = add_label(host, "initial")
    pixmap = QPixmap(24 * dpr, 18 * dpr)
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(Qt.red)
    label.setPixmap(pixmap)
    label.setScaledContents(scaled)
    assert label.text() == "" and label.pixmap().devicePixelRatio() == dpr
    assert label.sizeHint().width() == 24
    image = label.grab().toImage()
    assert image.pixelColor(0, 16).red() == 255
    assert (image.pixelColor(80, 16).red() == 255) is scaled
    label.setNum(1234)
    assert label.text() == "1234" and label.pixmap() is None
    label.clear()
    assert label.text() == ""


def test_plain_text_format_draws_literal_markup(scene):
    _, host, _ = scene
    label = add_label(host, "<b>")
    label.setTextFormat(Qt.PlainText)
    plain = label.grab().toImage()._rgba()
    assert label.sizeHint().width() > 0
    label.setTextFormat(Qt.AutoText)
    assert label.sizeHint().width() == 0
    assert (plain != label.grab().toImage()._rgba()).any()


def test_label_keyboard_link_traversal(scene):
    _, host, _ = scene
    before = QWidget(host)
    before.setFocusPolicy(Qt.StrongFocus)
    before.show()
    label = add_label(host, '<a href="first">One</a> <a href="last">Two</a>')
    label.setTextInteractionFlags(Qt.LinksAccessibleByKeyboard)
    after = QWidget(host)
    after.setFocusPolicy(Qt.StrongFocus)
    after.show()
    before.setFocus()
    activated = QSignalSpy(label.linkActivated)
    QTest.keyClick(before, Qt.Key_Tab)
    assert label.hasFocus()
    QTest.keyClick(label, Qt.Key_Return)
    QTest.keyClick(label, Qt.Key_Tab)
    QTest.keyClick(label, Qt.Key_Enter)
    QTest.keyClick(label, Qt.Key_Tab)
    assert after.hasFocus()
    assert activated == [["first"], ["last"]]


def test_external_links_share_the_public_gui_hook(scene, monkeypatch):
    from kestrelui.gui import QDesktopServices as GuiDesktopServices

    _, host, _ = scene
    label = add_label(host, '<a href="https://example.com">go</a>')
    label.setOpenExternalLinks(True)
    calls = []
    monkeypatch.setattr(GuiDesktopServices, "openUrl", calls.append)
    QTest.mouseClick(label, pos=QPoint(8, 16))
    assert calls == ["https://example.com"]


def test_buddy_destruction_frees_the_shortcut(scene):
    from kestrelui.core import delete
    from kestrelui.widgets import QPushButton

    _, host, _ = scene
    label = add_label(host, "&Name")
    buddy = QWidget(host)
    label.setBuddy(buddy)
    button = QPushButton("&New", host)
    button.setGeometry(24, 72, 80, 32)
    button.show()
    clicks = QSignalSpy(button.clicked)
    delete(buddy)
    QTest.keyClick(host, Qt.Key_N, Qt.AltModifier)
    assert label.buddy() is None and clicks == [[False]]
