"""Capture the polished widgets and inventory example at DPR 1 and 2."""

from html import escape
import os
from pathlib import Path
import sys

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KESTRELUI_ANIMATIONS"] = "0"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from examples.polished_widgets import colour_chooser, drafts, sections
from examples.pyqt5_style.table_editor import TableEditor
from kestrelui.core import QPoint, Qt, delete
from kestrelui.gui import QIcon, keysequence, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QLabel, QPushButton, QSlider, QTabWidget, QWidget
from kestrelui.widgets.style import QStyle, QStyleOptionSlider

from p7_widgets_a import _compose
from p7_widgets_b import _sheet

OUTPUT = ROOT / "tmp" / "gallery" / "p8_polish"
INTERACTIVE = ("Rest", "Hover", "Pressed", "Focused", "Disabled", "RTL")
STATES = {
    "QTabWidget": (*INTERACTIVE, "macOS centre", "Document mode", "Icon", "Overflow"),
    "QToolBox": (*INTERACTIVE, "Other page open", "Icon", "Long title"),
    "QColorDialog": ("Hue only", "Opacity", "Hover", "Pressed", "Focused", "Disabled", "RTL", "No buttons"),
    "QMdiSubWindow": ("Overlap", "Hover", "Pressed", "Focused", "Disabled", "RTL",
                      "Maximized", "Minimized", "Tabbed", "Long title", "System menu"),
    "Inventory table": ("Default", "Selected row", "Filtered", "Editing", "Context menu"),
}


def _icon(app):
    return QIcon(app.style().standardPixmap(QStyle.SP_MessageBoxInformation))


def _stage(width, height):
    host = QWidget()
    host.resize(width, height)
    anchor = QWidget(host)
    anchor.setFocusPolicy(Qt.TabFocus)
    anchor.setGeometry(0, 0, 1, 1)
    return host, anchor


def _tabs(app, state):
    host, anchor = _stage(480, 144)
    tabs = QTabWidget(host)
    tabs.setGeometry(10, 10, 460, 124)
    tabs.addTab(QLabel("  Select the view to open."), "Overview")
    tabs.addTab(QLabel("  Saved project documents."), "Drafts")
    if state == "Document mode":
        tabs.setDocumentMode(True)
    elif state == "Icon":
        tabs.setTabIcon(0, _icon(app))
        tabs.setTabsClosable(True)
    elif state == "Overflow":
        for name in ("Reports from last year", "Archived client documents", "Export preferences"):
            tabs.addTab(QLabel(name), name)
    bar = tabs.tabBar()
    return host, anchor, bar, lambda: bar.tabRect(1 if state == "Hover" else 0).center()


def _toolbox(app, state):
    host, anchor = _stage(350, 224)
    box = sections(host)
    box.setGeometry(10, 10, 330, 204)
    if state == "Other page open":
        box.setCurrentIndex(1)
    elif state == "Icon":
        box.setItemIcon(0, _icon(app))
    elif state == "Long title":
        box.setItemText(0, "Overview of deliverables for the upcoming project review")
    header = box.findChildren(QPushButton)[0]
    return host, anchor, header, lambda: QPoint(116, 20)


def _colour(state):
    dialog = colour_chooser()
    dialog.setOption(dialog.ShowAlphaChannel, state != "Hue only")
    dialog.setOption(dialog.NoButtons, state == "No buttons")
    target = dialog.findChild(QSlider, "alphaSlider")

    def handle_center():
        option = QStyleOptionSlider()
        target.initStyleOption(option)
        return target.style().subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, target).center()

    return dialog, None, target, handle_center


def _mdi(state):
    host, anchor = _stage(460, 248)
    area = drafts(host)
    area.setGeometry(10, 10, 440, 228)
    document = area.subWindowList()[-1]
    if state == "Maximized":
        document.showMaximized()
    elif state == "Minimized":
        document.showMinimized()
    elif state == "Tabbed":
        area.setViewMode(area.TabbedView)
    elif state == "Long title":
        document.setWindowTitle("Weekly summary of milestones, due dates, and deliverables")
    if state in ("Hover", "Pressed"):
        target = document._buttons[-1]
    elif state == "Focused":
        target = document.widget()
    elif state == "System menu":
        target = document._buttons[0]
    else:
        target = document
    return host, anchor, target, lambda: target.rect().center()


def _capture(app, name, state):
    platform = keysequence._platform_override
    keysequence._platform_override = "darwin" if state == "macOS centre" else "linux"
    try:
        if name == "QTabWidget":
            host, anchor, target, point = _tabs(app, state)
        elif name == "QToolBox":
            host, anchor, target, point = _toolbox(app, state)
        elif name == "QColorDialog":
            host, anchor, target, point = _colour(state)
        elif name == "QMdiSubWindow":
            host, anchor, target, point = _mdi(state)
        else:
            host = TableEditor()
            anchor, target, point = None, host.table.viewport(), None

        if state == "RTL":
            host.setLayoutDirection(Qt.RightToLeft)
        if state == "Disabled":
            target.setDisabled(True)
        host.show()
        app.processEvents()
        if state == "Focused":
            if anchor is not None:
                QWidget.setTabOrder(anchor, target)
                anchor.setFocus()
                QTest.keyClick(anchor, Qt.Key_Tab)
            else:
                # Traverse from the first focusable field to Opacity.
                for _ in range(len(host.findChildren(QWidget))):
                    QTest.keyClick(host, Qt.Key_Tab)
                    if target.hasFocus():
                        break
        elif state == "Hover":
            QTest.mouseMove(target, point())
        elif state == "Pressed":
            QTest.mousePress(target, Qt.LeftButton, pos=point())
        elif state == "System menu":
            QTest.mouseClick(target, Qt.LeftButton, pos=point())
        elif name == "Inventory table":
            index = host.proxy.index(1, 0)
            cell = host.table.visualRect(index).center()
            if state == "Selected row":
                QTest.mouseClick(target, Qt.LeftButton, pos=cell)
            elif state == "Filtered":
                QTest.mouseClick(host.search)
                QTest.keyClicks(host.search, "lamp")
            elif state == "Editing":
                QTest.mouseDClick(target, Qt.LeftButton, pos=cell)
            elif state == "Context menu":
                QTest.mouseClick(target, Qt.RightButton, pos=cell)

        app.processEvents()
        popup = app.activePopupWidget()
        capture = _compose(host, popup) if popup is not None else host.grab()
        if state == "Pressed":
            QTest.mouseRelease(target, Qt.LeftButton, pos=QPoint(-5, -5))
        if popup is not None:
            popup.hide()
        delete(host)
        return capture
    finally:
        keysequence._platform_override = platform


def main():
    """Save captures, four labeled contact sheets, and an HTML index."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sections_html = []
    for theme, palette in (("light", kestrelLightPalette), ("dark", kestrelDarkPalette)):
        for dpr in (1, 2):
            variant = f"{theme}_{dpr}x"
            folder = OUTPUT / variant
            folder.mkdir(exist_ok=True)
            images, rows = {}, []
            with offscreen(dpr) as app:
                app.setPalette(palette())
                for name, states in STATES.items():
                    links = []
                    for state in states:
                        filename = f"{name}_{state}.png".lower().replace(" ", "_")
                        image = _capture(app, name, state)
                        if not image.save(str(folder / filename)):
                            raise RuntimeError(f"Could not save {folder / filename}")
                        images[name, state] = image
                        links.append(f'<a href="{variant}/{filename}">{escape(state)}</a>')
                    rows.append(f'<tr><th scope="row">{escape(name)}</th><td>{" · ".join(links)}</td></tr>')
            sheet = f"sheet_{variant}.png"
            _sheet(OUTPUT / sheet, theme == "dark", dpr, STATES, images)
            sections_html.append(f'<section><h2>{theme.title()} {dpr}×</h2><a href="{sheet}">Contact sheet</a>'
                                 f'<table>{"".join(rows)}</table></section>')
    (OUTPUT / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Kestrel design review</title>'
        '<style>body{font:16px system-ui;max-width:75rem;margin:2rem auto;padding:0 1rem}'
        'th,td{text-align:left;padding:.3rem .75rem}section{margin-block:2rem}</style>'
        '<h1>Kestrel design review</h1>' + "\n".join(sections_html) + "</html>\n", encoding="utf-8")


if __name__ == "__main__":
    main()
