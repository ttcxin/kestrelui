"""Capture the Kestrel application widgets and their interactive states."""

from html import escape
from pathlib import Path
import os

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KESTRELUI_ANIMATIONS"] = "0"

from kestrelui.core import QPoint, QRect, QSize, Qt, QTimer, delete
from kestrelui.gui import QImage, QPainter, QPalette, QPixmap, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import (
    QActionGroup, QDialog, QDialogButtonBox, QDockWidget, QInputDialog,
    QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton, QShortcut, QStyle, QTabWidget,
    QToolBar, QVBoxLayout, QWidget, QWidgetAction,
)

DESTINATION = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p5_app"
STATES = {
    "QAction": ("rest", "hover", "disabled", "checked", "icon", "rtl", "long-text"),
    "QActionGroup": ("rest", "checked"),
    "QWidgetAction": ("rest", "focused", "disabled", "read-only", "placeholder"),
    "QMenu": ("rest", "hover", "pressed", "focused", "submenu", "long-text", "rtl"),
    "QMenuBar": ("rest", "hover", "focused", "disabled", "submenu", "long-text", "rtl"),
    "QToolBar": ("rest", "hover", "pressed", "focused", "disabled", "checked", "icon", "overflow", "rtl"),
    "QStatusBar": ("rest", "message", "long-text", "rtl"),
    "QSizeGrip": ("rest", "pressed", "rtl"),
    "QMainWindow": ("rest", "submenu", "tabs", "tabs-north", "tabs-west", "tabs-east", "dock-drag", "overflow", "rtl"),
    "QDockWidget": ("rest", "hover", "pressed", "tabs", "long-text", "rtl"),
    "QDialog": ("rest", "focused", "default", "rtl"),
    "QDialogButtonBox": ("rest", "hover", "pressed", "focused", "disabled", "default", "rtl"),
    "QMessageBox": ("rest", "after-tab", "shortcut", "information", "warning", "critical", "question", "details", "rtl"),
    "QInputDialog": ("rest", "focused", "password", "invalid", "item", "placeholder", "rtl"),
}
COLUMNS = tuple(dict.fromkeys(state for states in STATES.values() for state in states))


def icon(widget):
    """Return a standard Kestrel icon for a sample command."""
    return widget.style().standardIcon(QStyle.SP_MessageBoxInformation, widget=widget)


def _combine(widgets):
    """Composite popup captures in their relative screen positions."""
    if len(widgets) == 1:
        return widgets[0].grab()
    bounds = widgets[0].geometry()
    for widget in widgets[1:]:
        bounds = bounds.united(widget.geometry())
    dpr = widgets[0].devicePixelRatio()
    image = QImage(round(bounds.width() * dpr), round(bounds.height() * dpr), QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(dpr)
    image.fill(widgets[0].palette().color(QPalette.Window))
    with QPainter(image) as painter:
        for widget in widgets:
            painter.drawPixmap(widget.geometry().topLeft() - bounds.topLeft(), widget.grab())
    return QPixmap.fromImage(image)


def _menu(stage, name, state):
    menu = QMenu(stage)
    open_action = menu.addAction("&Open…")
    open_action.setShortcut("Ctrl+O")
    save = menu.addAction("&Save")
    save.setShortcut("Ctrl+S")
    menu.addSeparator()
    nested = menu.addMenu("Recent &Files")
    nested.addAction("Notes.txt")
    nested.addAction("Outline.txt")
    if name == "QActionGroup":
        group = QActionGroup(menu)
        group.addAction(open_action)
        group.addAction(save)
        for action in group.actions():
            action.setCheckable(True)
        if state == "checked":
            save.setChecked(True)
    if state == "long-text":
        menu.setMaximumWidth(248)
        open_action.setText("Open a separate document in a new window")
    if state == "icon":
        open_action.setIcon(icon(menu))
    if state == "checked":
        open_action.setCheckable(True)
        open_action.setChecked(True)
    if state == "disabled":
        open_action.setEnabled(False)
    if state == "rtl":
        menu.setLayoutDirection(Qt.RightToLeft)
        open_action.setText("فتح مستند")
    menu.popup(QPoint(80, 80))
    point = menu.actionGeometry(save).center()
    if state == "hover":
        QTest.mouseMove(menu, point)
    elif state == "pressed":
        QTest.mousePress(menu, pos=point)
        result = menu.grab()
        QTest.keyClick(menu, Qt.Key_Escape)
        QTest.mouseRelease(stage)
        return result
    elif state == "focused":
        QTest.keyClick(menu, Qt.Key_Down)
    elif state == "submenu":
        for _ in range(3):
            QTest.keyClick(menu, Qt.Key_Down)
        QTest.keyClick(menu, Qt.Key_Right)
        return _combine((menu, nested))
    return menu.grab()


def _window(app, name, state):
    window = QMainWindow()
    try:
        narrow = state == "overflow"
        window.setGeometry(60, 60, 312 if narrow else 400, 218)
        document = QLabel("Untitled document")
        document.setAlignment(Qt.AlignCenter)
        window.setCentralWidget(document)
        bar = window.menuBar()
        file = bar.addMenu("&File")
        edit = bar.addMenu("&Edit")
        bar.addMenu("&View")
        file.addAction("New")
        recent = file.addMenu("Recent")
        recent.addAction("Notes.txt")
        save = edit.addAction("&Save")
        save.setShortcut("Ctrl+S")
        if name == "QMenuBar" and state == "disabled":
            edit.menuAction().setEnabled(False)
        elif name == "QMenuBar" and state == "long-text":
            edit.setTitle("Document formatting and editing tools for the current draft")
        if state == "rtl":
            window.setLayoutDirection(Qt.RightToLeft)
        toolbar = window.addToolBar("Commands")
        toolbar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        save.setIcon(icon(window))
        toolbar.addAction(save)
        toolbar.addSeparator()
        preview = toolbar.addAction("Preview")
        preview.setCheckable(True)
        if state == "disabled":
            preview.setEnabled(False)
        elif state == "checked":
            preview.setChecked(True)
        elif state == "icon":
            toolbar.setToolButtonStyle(Qt.ToolButtonIconOnly)
            preview.setIcon(icon(window))
        count = 8 if narrow else 1
        for index in range(count):
            toolbar.addAction(f"Tool {index + 1}" if narrow else "Inspect")
        if name == "QToolBar" and state == "focused":
            toolbar.addWidget(QPushButton("Custom"))
        dock = QDockWidget("Document" if state != "long-text" else "Document properties and formatting options")
        dock.setWidget(QLabel("Document properties"))
        if name in ("QMainWindow", "QDockWidget"):
            window.addDockWidget(Qt.RightDockWidgetArea, dock)
        if state.startswith("tabs"):
            other = QDockWidget("Notes")
            other.setWidget(QLabel("Outline"))
            window.addDockWidget(Qt.RightDockWidgetArea, other)
            window.tabifyDockWidget(dock, other)
            window.resizeDocks([dock], [176], Qt.Horizontal)
            if "-" in state:
                window.setTabPosition(Qt.RightDockWidgetArea, getattr(QTabWidget, state.split("-")[1].title()))
        status = window.statusBar()
        status.addPermanentWidget(QLabel("UTF-8"))
        status.addWidget(QLabel("Line 1"))
        if state == "message":
            status.showMessage("Document saved")
        elif state == "long-text":
            status.showMessage("The status message is elided when room is needed for permanent indicators.")
        window.show()
        app.processEvents()
        if name == "QMenuBar":
            if state == "hover":
                QTest.mouseMove(bar, bar.actionGeometry(file.menuAction()).center())
            elif state == "focused":
                QTest.keyClick(window, Qt.Key_Alt)
            elif state == "submenu":
                QTest.keyClick(window, Qt.Key_F, Qt.AltModifier)
                return _combine((window, file))
            return bar.grab()
        if name == "QStatusBar":
            return status.grab()
        if name == "QSizeGrip":
            if state == "pressed":
                QTest.mousePress(status._grip)
            return status._grip.grab()
        if name in ("QToolBar", "QMainWindow") and state == "overflow":
            QTest.mouseClick(toolbar._extension)
            popup = app.activePopupWidget()
            return _combine((window, popup))
        if name == "QToolBar":
            button = toolbar.widgetForAction(preview)
            if state == "hover":
                QTest.mouseMove(button)
            elif state == "pressed":
                QTest.mousePress(button)
            elif state == "focused":
                QTest.keyClick(window, Qt.Key_Tab)
                if not isinstance(window.focusWidget(), QPushButton):
                    QTest.keyClick(window, Qt.Key_Tab)
            return toolbar.grab()
        if name == "QDockWidget":
            if state == "hover":
                QTest.mouseMove(dock._close_button)
            elif state == "pressed":
                QTest.mousePress(dock._close_button)
            return window.grab() if state == "tabs" else dock.grab()
        if state == "submenu":
            QTest.keyClick(window, Qt.Key_F, Qt.AltModifier)
            QTest.keyClick(file, Qt.Key_Down)
            QTest.keyClick(file, Qt.Key_Down)
            QTest.keyClick(file, Qt.Key_Right)
            return _combine((window, file, recent))
        if state == "dock-drag":
            start = QPoint(document.geometry().right() + 1, document.geometry().center().y())
            QTest.mouseMove(window, start)
            QTest.mousePress(window, pos=start)
            QTest.mouseMove(window, start - QPoint(40, 0))
            result = window.grab()
            QTest.mouseRelease(window, pos=start - QPoint(40, 0))
            return result
        return window.grab()
    finally:
        delete(window)


def _widget_action(app, stage, state):
    tool = QToolBar(stage)
    tool.setGeometry(16, 16, 288, 40)
    action = QWidgetAction(tool)
    entry = QLineEdit("Filter documents")
    entry.setMinimumWidth(124)
    if state == "read-only":
        entry.setReadOnly(True)
    elif state == "placeholder":
        entry.clear()
        entry.setPlaceholderText("Filter documents")
    action.setDefaultWidget(entry)
    tool.addAction(action)
    if state == "disabled":
        action.setEnabled(False)
    tool.show()
    app.processEvents()
    if state == "focused":
        QTest.keyClick(stage, Qt.Key_Tab)
    return tool.grab()


def _dialogs(app, stage, name, state):
    if name == "QInputDialog":
        if state == "placeholder":
            dialog = QInputDialog(stage)
            editor = QLineEdit(dialog)
            editor.setPlaceholderText("Enter a document name")
            dialog.setLabelText("Document name")
            dialog._set_editor(editor)
            dialog.show()
            app.processEvents()
            return dialog.grab()
        result = None

        def capture():
            nonlocal result
            dialog = app.activeModalWidget()
            if state == "invalid":
                dialog._editor.setProperty("invalid", True)
            elif state == "rtl":
                dialog.setLayoutDirection(Qt.RightToLeft)
            elif state == "focused":
                QTest.keyClick(dialog, Qt.Key_Tab)
                QTest.keyClick(dialog, Qt.Key_Backtab)
            dialog.update()
            result = dialog.grab()
            QTest.keyClick(dialog, Qt.Key_Escape)

        QTimer.singleShot(0, capture)
        if state == "item":
            QInputDialog.getItem(stage, "Choose encoding", "Encoding", ["UTF-8", "ASCII"], 0, False)
        elif state == "invalid":
            QInputDialog.getInt(stage, "Target width", "Width (px)", 800, 100, 2000)
        else:
            kwargs = {"echo": QLineEdit.Password} if state == "password" else {}
            QInputDialog.getText(stage, "Document name", "Name", text="Notes", **kwargs)
        return result
    if name == "QMessageBox":
        icons = {"information": QMessageBox.Information, "warning": QMessageBox.Warning,
                 "critical": QMessageBox.Critical, "question": QMessageBox.Question,
                 "details": QMessageBox.Warning, "rtl": QMessageBox.Information}
        dialog = QMessageBox(icons.get(state, QMessageBox.NoIcon), "Document", "Save the current document?",
                             QMessageBox.Ok | QMessageBox.Cancel, stage)
        dialog.setInformativeText("You can return to editing after saving.")
        dialog.setDefaultButton(QMessageBox.Ok)
        if state == "details":
            dialog.setDetailedText("Document: Notes.txt\nEncoding: UTF-8\nLocation: Drafts")
        if state == "rtl":
            dialog.setLayoutDirection(Qt.RightToLeft)
            dialog.setText("حفظ المستند الحالي؟")
        if state == "shortcut":
            shortcut = QShortcut("Ctrl+D", stage)
            shortcut.activated.connect(dialog.show)
            QTest.keyClick(stage, Qt.Key_Tab)
            QTest.keyClick(stage, Qt.Key_D, Qt.ControlModifier)
        elif state in ("rest", "after-tab"):
            QTimer.singleShot(0, dialog.show)
        else:
            dialog.show()
        app.processEvents()
        if state == "after-tab":
            QTest.keyClick(dialog, Qt.Key_Tab)
        if state == "details":
            QTest.mouseClick(dialog._details_button)
        return dialog.grab()
    dialog = QDialog(stage)
    dialog.setWindowTitle("Document settings")
    layout = QVBoxLayout(dialog)
    label = QLabel("Save changes to the current document?", dialog)
    editor = QLineEdit("Notes.txt", dialog)
    layout.addWidget(label)
    if name == "QDialog":
        layout.addWidget(editor)
    box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, dialog)
    ok, cancel = box.button(box.Ok), box.button(box.Cancel)
    layout.addWidget(box)
    if state == "default":
        ok.setDefault(True)
    if state == "disabled":
        ok.setDisabled(True)
    if state == "rtl":
        dialog.setLayoutDirection(Qt.RightToLeft)
    dialog.resize(316, 128 if name == "QDialog" else 86)
    dialog.show()
    app.processEvents()
    if state == "hover":
        QTest.mouseMove(cancel)
    elif state == "pressed":
        QTest.mousePress(cancel)
    elif state == "focused":
        QTest.keyClick(dialog, Qt.Key_Tab)
    if name == "QDialogButtonBox":
        return dialog.grab(box.geometry().adjusted(-4, -4, 4, 4))
    return dialog.grab()


def _capture(app, name, state):
    if name in ("QMenuBar", "QToolBar", "QStatusBar", "QSizeGrip", "QMainWindow", "QDockWidget"):
        return _window(app, name, state)
    stage = QWidget()
    stage.setGeometry(40, 40, 320, 220)
    stage.show()
    app.processEvents()
    try:
        if name in ("QAction", "QActionGroup", "QMenu"):
            return _menu(stage, name, state)
        if name == "QWidgetAction":
            return _widget_action(app, stage, state)
        return _dialogs(app, stage, name, state)
    finally:
        delete(stage)
        app.processEvents()


def _render(theme, dpr, palette, destination=DESTINATION):
    captures = {}
    suffix = f"{theme}_{dpr}x"
    label_width, cell_width = 146, 288
    rows = {}
    with offscreen(dpr=dpr, screen_size=(1100, 720)) as app:
        app.setQuitOnLastWindowClosed(False)
        app.setPalette(palette)
        for name, states in STATES.items():
            row = {}
            for state in states:
                pixmap = _capture(app, name, state)
                if pixmap is None or pixmap.isNull():
                    raise RuntimeError(f"No capture for {name} {state}")
                path = f"{suffix}_{name}_{state}.png"
                if not pixmap.save(str(destination / path), "PNG"):
                    raise RuntimeError(f"Could not save {path}")
                captures[name, state] = path
                row[state] = pixmap
            rows[name] = row
        row_heights = {}
        for name, row in rows.items():
            row_heights[name] = max(48, 12 + max(
                round(pixmap.height() / dpr * min(1, (cell_width - 12) * dpr / pixmap.width()))
                for pixmap in row.values()))
        width = label_width + cell_width * len(COLUMNS)
        height = 32 + sum(row_heights.values())
        sheet = QImage(width * dpr, height * dpr, QImage.Format_ARGB32_Premultiplied)
        sheet.setDevicePixelRatio(dpr)
        sheet.fill(palette.color(QPalette.Window))
        with QPainter(sheet) as painter:
            painter.setPen(palette.color(QPalette.WindowText))
            for column, state in enumerate(COLUMNS):
                x = label_width + cell_width * column
                painter.drawText(QRect(x, 0, cell_width - 12, 30), Qt.AlignCenter, state.replace("-", " "))
            y = 32
            for name, row in rows.items():
                painter.drawText(QRect(12, y, label_width - 12, 32), Qt.AlignVCenter, name)
                for state, pixmap in row.items():
                    x = label_width + cell_width * COLUMNS.index(state)
                    scale = min(1, (cell_width - 12) * dpr / pixmap.width())
                    size = QSize(round(pixmap.width() / dpr * scale), round(pixmap.height() / dpr * scale))
                    if scale == 1:
                        painter.drawPixmap(QPoint(x, y), pixmap)
                    else:
                        painter.drawPixmap(QRect(QPoint(x, y), size), pixmap)
                y += row_heights[name]
        path = f"sheet_{suffix}.png"
        if not sheet.save(str(destination / path), "PNG"):
            raise RuntimeError(f"Could not save {path}")
    return path, captures


def main():
    """Write native-resolution captures, labeled contact sheets, and their index."""
    DESTINATION.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, palette in (("light", kestrelLightPalette()), ("dark", kestrelDarkPalette())):
        for dpr in (1, 2):
            sheet, captures = _render(theme, dpr, palette)
            links = "\n".join(f'<li><a href="{escape(path)}">{name} · {state}</a></li>'
                              for (name, state), path in captures.items())
            sections.append(f'<h2>{theme.title()} at {dpr}×</h2><a href="{sheet}">Contact sheet</a><ul>{links}</ul>')
    index = '<!doctype html><html lang="en"><meta charset="utf-8"><title>Kestrel application widgets</title>'
    index += "<h1>Kestrel application widgets</h1>" + "\n".join(sections) + "</html>\n"
    (DESTINATION / "index.html").write_text(index, encoding="utf-8")
    print(DESTINATION)


if __name__ == "__main__":
    main()
