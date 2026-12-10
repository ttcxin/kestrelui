"""Capture the desktop extras gallery on the offscreen backend."""

from html import escape
import os
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KESTRELUI_ANIMATIONS"] = "0"

from kestrelui.core import QPoint, QRect, QRectF, QSize, Qt, QTimer, delete
from kestrelui.gui import QColor, QFont, QImage, QPainter, QPalette, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import (
    QColorDialog, QComboBox, QDialogButtonBox, QFileDialog, QFontDialog, QInputDialog, QLineEdit,
    QListWidget, QPlainTextEdit, QTextBrowser, QWidget,
)
from kestrelui.widgets.style.kestrel._glyphs import draw_glyph


DESTINATION = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p5_extras"
STATES = {
    "File chooser": ("list", "detail", "hover", "pressed", "focused", "type-popup", "disabled",
                     "read-only", "rtl", "long-text", "directory", "save", "placeholder", "invalid"),
    "Colour chooser": ("rest", "hover", "pressed", "focused", "alpha", "alpha-rtl", "disabled", "invalid", "rtl"),
    "Font chooser": ("rest", "focused", "disabled", "rtl", "filtered", "placeholder", "selected"),
    "Editor context menu": ("rest", "hover", "pressed", "read-only", "link"),
    "Multiline prompt": ("rest", "focused", "rtl"),
    "File glyphs": ("16 px", "24 px", "32 px"),
}


def _show(app, widget):
    widget.show()
    app.processEvents()


def _combined(window, popup):
    if popup is None:
        return window.grab()
    bounds = window.geometry().united(popup.geometry())
    dpr = window.devicePixelRatio()
    image = QImage(round(bounds.width() * dpr), round(bounds.height() * dpr), QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(dpr)
    image.fill(window.palette().color(QPalette.Window))
    with QPainter(image) as painter:
        for widget in (window, popup):
            painter.drawPixmap(widget.geometry().topLeft() - bounds.topLeft(), widget.grab())
    return image


def _dialog(app, control, state, folder):
    if control == "File chooser":
        filters = ("Images (*.png *.jpg);;Text documents (*.txt *.md);;All files (*)")
        if state == "long-text":
            filters = ("Very long file type label for documents exported from the illustration and "
                       "image processing applications (*.png *.jpg);;All files (*)")
        widget = QFileDialog(caption="Open File", directory=folder, filter=filters)
        widget.setFileMode(widget.ExistingFile)
        if state == "detail":
            widget.setViewMode(widget.Detail)
        elif state == "read-only":
            widget.setOption(widget.ReadOnly)
        elif state == "directory":
            widget.setFileMode(widget.Directory)
            widget.setOption(widget.ShowDirsOnly)
        elif state == "save":
            widget.setWindowTitle("Save Document As")
            widget.setAcceptMode(widget.AcceptSave)
            widget.setFileMode(widget.AnyFile)
            widget.selectFile("notes.txt")
        if state in ("list", "detail", "long-text"):
            widget.selectFile("sample.png")
        entry = widget.findChild(QLineEdit, "fileNameEdit")
        entry.setPlaceholderText("File name")
    elif control == "Colour chooser":
        widget = QColorDialog(QColor("#336699"))
        if state.startswith("alpha"):
            widget.setOption(widget.ShowAlphaChannel)
            widget.setCurrentColor(QColor("#80488bb6"))
        entry = widget.findChild(QLineEdit, "hexEdit")
    else:
        widget = QFontDialog(QFont("DejaVu Sans", 18))
        entry = widget.findChild(QLineEdit, "familyFilter")
    if state in ("rtl", "alpha-rtl"):
        widget.setLayoutDirection(Qt.RightToLeft)
    _show(app, widget)
    if control == "File chooser":
        location = widget.findChild(QLineEdit, "lookInEdit")
        path_width = location.fontMetrics().horizontalAdvance(location.text()) + 18
        if path_width > location.width():
            widget.resize(widget.width() + path_width - location.width(), widget.height())
            app.processEvents()
    box = widget.findChild(QDialogButtonBox)
    button = next(button for button in box.buttons() if button is not box.button(box.Cancel))
    if state == "disabled":
        button.setDisabled(True)
    if state == "hover":
        QTest.mouseMove(button)
    elif state == "pressed":
        QTest.mousePress(button)
    elif state == "focused":
        QTest.keyClick(entry, Qt.Key_Tab)
        QTest.keyClick(widget, Qt.Key_Backtab, Qt.ShiftModifier)
    elif state == "type-popup":
        QTest.mouseClick(widget.findChild(QComboBox, "fileTypeCombo"))
    elif state == "invalid":
        entry.setFocus()
        entry.selectAll()
        QTest.keyClicks(entry, "missing")
        QTest.keyClick(entry, Qt.Key_Return)
    elif state == "filtered":
        QTest.keyClicks(entry, "Sans")
    elif state == "selected":
        sizes = widget.findChild(QListWidget, "sizeList")
        sizes.setFocus()
        QTest.keyClick(sizes, Qt.Key_Down)
    app.processEvents()
    result = _combined(widget, app.activePopupWidget())
    if state == "pressed":
        QTest.mouseRelease(button, pos=QPoint(-8, -8))
    delete(widget)
    return result


def _context(app, state):
    editor = QTextBrowser() if state == "link" else QPlainTextEdit()
    if state == "link":
        editor.setHtml('<a href="https://example.test/guide">Read the guide</a> to get started.')
    else:
        editor.setPlainText("A few lines of editable text.\nSelect a phrase and open the editing menu.")
        editor.selectAll()
        editor.setReadOnly(state == "read-only")
    editor.resize(420, 200)
    _show(app, editor)
    QTest.mouseClick(editor.viewport(), Qt.RightButton, pos=QPoint(30, 13))
    menu = app.activePopupWidget()
    if state == "hover":
        QTest.mouseMove(menu, pos=menu.actionGeometry(menu.actions()[4]).center())
    elif state == "pressed":
        QTest.mousePress(menu, pos=menu.actionGeometry(menu.actions()[-1]).center())
    result = _combined(editor, menu)
    if state == "pressed":
        QTest.mouseRelease(menu, pos=QPoint(-4, -4))
    delete(editor)
    return result


def _multiline(app, state):
    images = []

    def capture():
        dialog = app.activeModalWidget()
        if state == "rtl":
            dialog.setLayoutDirection(Qt.RightToLeft)
        app.processEvents()
        if state == "focused":
            QTest.keyClick(dialog, Qt.Key_Tab)
        images.append(dialog.grab())
        dialog.reject()

    QTimer.singleShot(0, capture)
    QInputDialog.getMultiLineText(None, "Edit Notes", "&Notes", "first line\nsecond line")
    return images[0]


class _GlyphStrip(QWidget):
    """Present all new icons side by side at a common size."""

    def __init__(self, size):
        super().__init__()
        self._size = size
        self.resize(224, 66)

    def paintEvent(self, event):
        """Draw the file, folder, home and computer glyphs."""
        with QPainter(self) as painter:
            for index, glyph in enumerate(("file", "folder", "home", "computer")):
                x = index * 56
                draw_glyph(glyph, painter, QRectF(x + (56 - self._size) / 2, 6, self._size, self._size), self.palette())
                painter.drawText(QRect(x, 44, 56, 18), Qt.AlignCenter, glyph)


def _capture(app, control, state, folder):
    if control == "File glyphs":
        strip = _GlyphStrip(int(state.split()[0]))
        _show(app, strip)
        image = strip.grab()
        delete(strip)
        return image
    if control == "Editor context menu":
        return _context(app, state)
    if control == "Multiline prompt":
        return _multiline(app, state)
    return _dialog(app, control, state, folder)


def _save(image, path):
    if image.isNull() or not image.save(str(path), "PNG"):
        raise RuntimeError(f"Could not save {path}")


def _render(theme, dpr, palette, folder, destination=DESTINATION):
    suffix = f"{theme}_{dpr}x"
    all_states = tuple(dict.fromkeys(state for states in STATES.values() for state in states))
    label_width, cell_width, row_height = 146, 188, 150
    width, height = label_width + len(all_states) * cell_width, 32 + len(STATES) * row_height
    sheet = QImage(width * dpr, height * dpr, QImage.Format_ARGB32_Premultiplied)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(palette.color(QPalette.Window))
    captures = {}
    with offscreen(dpr=dpr, screen_size=(1100, 760)) as app, QPainter(sheet) as painter:
        app.setQuitOnLastWindowClosed(False)
        app.setPalette(palette)
        painter.setPen(palette.color(QPalette.WindowText))
        for column, state in enumerate(all_states):
            painter.drawText(QRect(label_width + column * cell_width, 0, cell_width, 32),
                             Qt.AlignCenter, state.replace("-", " "))
        for row, (control, states) in enumerate(STATES.items()):
            y = 32 + row * row_height
            painter.drawText(QRect(12, y, label_width - 12, 26), Qt.AlignVCenter, control)
            for state in states:
                image = _capture(app, control, state, folder)
                path = f"{suffix}_{control.lower().replace(' ', '_')}_{state.replace(' ', '_')}.png"
                _save(image, destination / path)
                captures[control, state] = path
                scale = min(1 / dpr, (cell_width - 12) / image.width(), (row_height - 12) / image.height())
                x = label_width + all_states.index(state) * cell_width
                target = QRect(QPoint(x, y), QSize(round(image.width() * scale), round(image.height() * scale)))
                if isinstance(image, QImage):
                    painter.drawImage(target, image)
                else:
                    painter.drawPixmap(target, image)
    sheet_path = f"sheet_{suffix}.png"
    _save(sheet, destination / sheet_path)
    return sheet_path, captures


def _fixture(folder):
    folder.mkdir()
    (folder / "Artwork").mkdir()
    (folder / "Reference").mkdir()
    for filename in ("sample.png", "colour-study.jpg", "project-notes.txt", "research.png",
                     "A very long file name that demonstrates elision in the name column.png"):
        (folder / filename).write_bytes(b"a" * 2876)
    return folder


def main():
    """Write labeled contact sheets and all full-resolution captures."""
    DESTINATION.mkdir(parents=True, exist_ok=True)
    sections = []
    with TemporaryDirectory(prefix="kestrel-gallery-") as temporary:
        folder = _fixture(Path(temporary).resolve() / "Sample documents")
        for theme, palette in (("light", kestrelLightPalette()), ("dark", kestrelDarkPalette())):
            for dpr in (1, 2):
                sheet, captures = _render(theme, dpr, palette, folder)
                links = "\n".join(f'<li><a href="{escape(path)}">{control} · {state}</a></li>'
                                  for (control, state), path in captures.items())
                sections.append(f'<h2>{theme.title()} at {dpr}×</h2><a href="{sheet}">Contact sheet</a><ul>{links}</ul>')
    document = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Kestrel desktop extras</title>'
                '<h1>Kestrel desktop extras</h1>' + "\n".join(sections) + "</html>\n")
    (DESTINATION / "index.html").write_text(document, encoding="utf-8")
    print(DESTINATION)


if __name__ == "__main__":
    main()
