"""Capture all QSS core controls, themes, and DPRs."""

from html import escape
import os
from pathlib import Path
import sys
from time import perf_counter

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KESTRELUI_ANIMATIONS"] = "0"

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from examples.style_sheets import FORM_SHEET, THEMES, build_form
from kestrelui.core import QPoint, QRect, Qt, delete
from kestrelui.gui import QColor, QIcon, QPainter, QPalette, QPixmap, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import (
    QAbstractScrollArea, QDialog, QDockWidget, QFrame, QGroupBox, QLabel, QLineEdit,
    QMainWindow, QMenu, QPlainTextEdit, QPushButton, QScrollArea, QSizeGrip, QSplitter,
    QStackedWidget, QStatusBar, QTextEdit, QToolButton, QToolTip, QVBoxLayout, QWidget,
)

OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p9_qss_core"
STATES = ("Rest", "Hover", "Pressed", "Focused", "Disabled", "Unchecked", "Checked",
          "Default", "Read-only", "Invalid", "Icon", "RTL", "Long text", "Placeholder", "Popup")
ROWS = (
    (QWidget, ("Rest",)), (QFrame, ("Rest",)),
    (QLabel, ("Rest", "Disabled", "Icon", "RTL", "Long text")),
    (QPushButton, ("Rest", "Hover", "Pressed", "Focused", "Disabled", "Unchecked", "Checked",
                   "Default", "Icon", "RTL", "Long text", "Popup")),
    (QToolButton, ("Rest", "Hover", "Pressed", "Focused", "Disabled", "Unchecked", "Checked",
                   "Icon", "RTL", "Long text", "Popup")),
    (QLineEdit, ("Rest", "Hover", "Focused", "Disabled", "Read-only", "Invalid", "RTL", "Long text", "Placeholder")),
    (QTextEdit, ("Rest", "Focused", "Disabled", "Read-only", "Invalid", "RTL", "Long text", "Placeholder")),
    (QPlainTextEdit, ("Rest", "Focused", "Disabled", "Read-only", "Invalid", "RTL", "Long text", "Placeholder")),
    (QAbstractScrollArea, ("Rest",)), (QScrollArea, ("Rest",)),
    (QGroupBox, ("Rest", "Focused", "Disabled", "Unchecked", "Checked", "RTL", "Long text")),
    (QDialog, ("Rest",)), (QMainWindow, ("Rest",)), (QStatusBar, ("Rest", "RTL", "Long text")),
    (QToolTip, ("Rest", "Long text")), (QSplitter, ("Rest", "Hover", "Pressed", "RTL")),
    (QSizeGrip, ("Rest", "RTL")), (QStackedWidget, ("Rest",)),
)
CHROME = """
QWidget[sample="true"], QFrame[sample="true"], QGroupBox, QDialog, QMainWindow,
QPlainTextEdit, QTextEdit, QAbstractScrollArea, QScrollArea, QStatusBar, QStackedWidget {{
    border:1px solid {border}; border-radius:6px; background:{surface}; padding:4px;
}}
QLabel[sample="true"] {{ icon-size:16px; border:1px solid {border}; border-radius:4px; padding:3px 7px; }}
QPushButton, QToolButton {{ icon-size:16px; }}
QPushButton:hover, QToolButton:hover {{ background:{accent}; color:{surface}; }}
QPushButton:pressed, QToolButton:pressed {{ background:{error}; color:{surface}; }}
QPushButton:checked, QToolButton:checked {{ background:{pressed}; }}
QLineEdit:hover {{ border-color:{accent}; }}
QPlainTextEdit:focus, QTextEdit:focus {{ border-color:{accent}; }}
QPlainTextEdit[severity="error"], QTextEdit[severity="error"] {{ border-color:{error}; }}
QStatusBar {{ background:{button}; color:{text}; }}
QStatusBar::item {{ background:{hover}; border-radius:3px; }}
QSplitter::handle {{ width:12px; background:{button}; border:1px solid {border}; border-radius:3px; }}
QSplitter::handle:hover {{ background:{hover}; }}
QSplitter::handle:pressed {{ background:{accent}; }}
QMainWindow::separator {{ width:8px; height:8px; background:{accent}; }}
QGroupBox {{ margin-top:10px; padding:8px; }}
QSizeGrip {{ image:url("{grip}"); }}
QToolTip {{ background:{top}; color:{text}; border:1px solid {border}; border-radius:5px;
             padding:6px 8px; opacity:238; }}
"""


def _art(theme, tokens):
    image = QPixmap(16, 16)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        for offset in (3, 7, 11):
            for i in range(offset, 15, 4):
                painter.fillRect(QRect(i, 17 - i + offset - 4, 2, 2), QColor(tokens["accent"]))
    path = OUTPUT / f"{theme}_grip.png"
    _save(image, path.name)
    return path



def _sample_icon(tokens):
    image = QPixmap(16, 16)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        painter.fillRect(1, 1, 14, 14, QColor(tokens["accent"]))
        painter.fillRect(4, 4, 8, 2, QColor(tokens["surface"]))
        painter.fillRect(4, 8, 6, 2, QColor(tokens["surface"]))
    return QIcon(image)

def _save(pixmap, filename):
    if not pixmap.save(str(OUTPUT / filename), "PNG"):
        raise RuntimeError(f"could not save {filename}")


def _configure(widget, kind, state, icon):
    text = "The complete address will not fit in this line" if state == "Long text" else "Account details"
    if kind is QLabel:
        if state == "Icon":
            widget.setPixmap(icon.pixmap(16, 16))
        else:
            widget.setText(text)
    if kind in (QPushButton, QToolButton):
        if state == "Icon":
            widget.setIcon(icon)
        else:
            widget.setText(text)
        if kind is QToolButton and state != "Icon":
            widget.setToolButtonStyle(Qt.ToolButtonTextOnly)
        if state in ("Checked", "Unchecked"):
            widget.setCheckable(True)
            widget.setChecked(state == "Checked")
        if state == "Default":
            widget.setDefault(True)
        if state == "Popup":
            menu = QMenu(widget)
            menu.addAction("Edit profile")
            widget.setMenu(menu)
            if kind is QToolButton:
                widget.setPopupMode(QToolButton.InstantPopup)
    if kind in (QLineEdit, QPlainTextEdit, QTextEdit):
        widget.setReadOnly(state == "Read-only")
        if state == "Placeholder":
            widget.setPlaceholderText("name@example.com")
        else:
            (widget.setText if kind is QLineEdit else widget.setPlainText)(text)
        if state == "Invalid":
            widget.setProperty("severity", "error")
    if kind is QGroupBox:
        widget.setTitle(text)
        widget.setCheckable(state in ("Focused", "Unchecked", "Checked"))
        if widget.isCheckable():
            widget.setChecked(state != "Unchecked")
        panel = QVBoxLayout(widget)
        panel.setContentsMargins(2, 2, 2, 2)
        panel.addWidget(QLabel("Notifications"))
    if kind is QScrollArea:
        widget.setWidget(QLabel("Scroll area"))
        widget.setWidgetResizable(True)
    if kind is QSplitter:
        for text in ("Left", "Right"):
            widget.addWidget(QLabel(text))
    if kind is QStackedWidget:
        widget.addWidget(QLabel("Current page"))
    if kind is QMainWindow:
        widget.setCentralWidget(QLabel("Workspace"))
        dock = QDockWidget("Tools", widget)
        dock.setWidget(QLabel("Filter"))
        widget.addDockWidget(Qt.LeftDockWidgetArea, dock)
    if kind is QStatusBar:
        widget.addWidget(QLabel("Local"))
        widget.addPermanentWidget(QLabel("Ready"))
        if state == "Long text":
            widget.showMessage(text)
    if kind is QDialog:
        layout = QVBoxLayout(widget)
        layout.addWidget(QLabel("Apply changes?"))
    if state == "Disabled":
        widget.setDisabled(True)
    if state == "RTL":
        widget.setLayoutDirection(Qt.RightToLeft)


def _capture(app, kind, state, icon):
    host = QWidget()
    host.resize(172, 104)
    anchor = QWidget(host)
    anchor.setFocusPolicy(Qt.StrongFocus)
    anchor.setGeometry(0, 0, 1, 1)
    if kind is QToolTip:
        host.show()
        QToolTip.showText(QPoint(30, 32), "Changes are saved to this profile." if state == "Long text" else "Edit the profile", host)
        app.processEvents()
        image = app._tooltip_controller._bubble.grab()
        QToolTip.hideText()
        delete(host)
        return image

    widget = kind() if kind in (QMainWindow, QDialog) else kind(host)
    widget.setProperty("sample", True)
    widget.setAttribute(Qt.WA_StyledBackground)
    _configure(widget, kind, state, icon)
    height = 88 if kind in (QMainWindow, QDialog, QPlainTextEdit, QTextEdit, QGroupBox) else 34
    if kind is QGroupBox:
        height = 68
    if kind in (QMainWindow, QDialog):
        widget.resize(164, height)
        widget.show()
    else:
        widget.setGeometry(6, 5, 24 if kind is QSizeGrip else 158, height)
        host.show()
    app.processEvents()

    target = widget.handle(1) if kind is QSplitter else widget
    if not widget.isWindow():
        QTest.mouseMove(host, QPoint(1, host.height() - 1))
    if state in ("Hover", "Pressed"):
        QTest.mouseMove(target, target.rect().center())
    if state == "Pressed":
        QTest.mousePress(target, pos=target.rect().center())
    app.processEvents()
    if kind in (QPushButton, QToolButton) and state in ("Rest", "Hover", "Pressed"):
        assert widget.underMouse() == (state != "Rest")
        assert widget.isDown() == (state == "Pressed")
    if state == "Focused":
        anchor.setFocus()
        QTest.keyClick(anchor, Qt.Key_Tab)
    if state == "Popup":
        menu = widget.menu()
        QTest.mouseClick(widget)
        app.processEvents()
        assert menu.isVisible(), kind.__name__
        main, pop = widget.grab(), menu.grab()
        dpr = main.devicePixelRatio()
        image = QPixmap(max(main.width(), pop.width()), main.height() + pop.height())
        image.setDevicePixelRatio(dpr)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            painter.drawPixmap(QPoint(), main)
            painter.drawPixmap(QPoint(0, round(main.height() / dpr)), pop)
        menu.close()
    elif state == "Focused":
        image = host.grab(widget.geometry().adjusted(-3, -3, 3, 3))
    else:
        image = widget.grab()
    if state == "Pressed":
        QTest.mouseRelease(target, pos=target.rect().center())
    if widget.isWindow():
        delete(widget)
    delete(host)
    return image


def _contact(app, theme, dpr, icon):
    name_width, col_width, row_height, head = 150, 188, 108, 29
    width = name_width + len(STATES) * col_width
    height = head + len(ROWS) * row_height
    sheet = QPixmap(width * dpr, height * dpr)
    sheet.setDevicePixelRatio(dpr)
    palette = app.palette()
    sheet.fill(palette.color(QPalette.Window))
    links = []
    with QPainter(sheet) as painter:
        painter.setFont(app.font())
        painter.setPen(palette.color(QPalette.WindowText))
        for column, state in enumerate(STATES):
            x = name_width + column * col_width
            painter.drawText(QRect(x, 0, col_width, head), Qt.AlignCenter, state)
        for row, (kind, states) in enumerate(ROWS):
            y = head + row_height * row
            painter.fillRect(QRect(0, y, width, 1), palette.color(QPalette.Mid))
            painter.drawText(QRect(8, y, name_width - 8, row_height), Qt.AlignVCenter, kind.__name__)
            row_links = []
            for column, state in enumerate(STATES):
                x = name_width + column * col_width
                painter.fillRect(QRect(x, y, 1, row_height), palette.color(QPalette.Mid))
                if state not in states:
                    continue
                sample = _capture(app, kind, state, icon)
                filename = f"{theme}_{dpr}x_{kind.__name__}_{state.lower().replace(' ', '_')}.png"
                _save(sample, filename)
                row_links.append(f'<a href="{filename}">{escape(state)}</a>')
                w, h = sample.width() // dpr, sample.height() // dpr
                painter.drawPixmap(QPoint(x + (col_width - w) // 2, y + (row_height - h) // 2), sample)
            links.append(f"<tr><th>{kind.__name__}</th><td>{' · '.join(row_links)}</td></tr>")
    filename = f"sheet_{theme}_{dpr}x.png"
    _save(sheet, filename)
    return filename, "".join(links)


def main():
    """Write grabs, labelled contact sheets, and a navigable gallery index."""
    start = perf_counter()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, tokens in THEMES.items():
        grip = _art(theme, tokens)
        for dpr in (1, 2):
            with offscreen(dpr) as app:
                app.setPalette((kestrelDarkPalette if theme == "dark" else kestrelLightPalette)())
                form, mail, toggle = build_form(theme)
                form.show()
                app.processEvents()
                _save(form.grab(), f"form_{theme}_{dpr}x.png")
                QTest.mouseClick(toggle)
                QTest.keyClick(toggle, Qt.Key_Tab)
                _save(form.grab(), f"form_{theme}_{dpr}x_invalid.png")
                delete(form)
                app.setStyleSheet(FORM_SHEET.format(**tokens) + CHROME.format(**tokens, grip=grip))
                contact, links = _contact(app, theme, dpr, _sample_icon(tokens))
                label = f"{theme.capitalize()} at {dpr}×"
                sections.append(f'<section><h2>{label}</h2><p><a href="form_{theme}_{dpr}x.png">Profile form</a>'
                                f' · <a href="form_{theme}_{dpr}x_invalid.png">Validation state</a>'
                                f' · <a href="{contact}">Full contact sheet</a></p>'
                                f'<div class="sheet"><img alt="{label}" src="{contact}" width="2970"></div>'
                                f'<table>{links}</table></section>')
    page = """<!doctype html>
<meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Kestrel stylesheet gallery</title>
<style>body{margin:2rem;font:16px system-ui}.sheet{overflow:auto;border:1px solid #bbb}
.sheet img{display:block}th{text-align:left;padding-right:1rem}section{margin-bottom:3rem}</style>
<h1>Qt style sheets in Kestrel</h1>
"""
    (OUTPUT / "index.html").write_text(page + "\n".join(sections), encoding="utf-8")
    print(f"Wrote {OUTPUT} in {perf_counter() - start:.2f} s")


if __name__ == "__main__":
    main()
