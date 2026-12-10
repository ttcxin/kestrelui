"""Capture the SQL browser's table, editor popup, and query states."""

import argparse
from html import escape
from pathlib import Path

from examples.sql_browser import SqlBrowser
from kestrelui.QtCore import QPoint, Qt
from kestrelui.QtGui import QPainter, kestrelDarkPalette
from kestrelui.QtWidgets import QComboBox
from kestrelui.test import QTest, offscreen
from tools.gallery.p17_surface3 import save
from tools.gallery.p18_finish import contact_sheet


def assert_cell_ink(view, row, column, dark):
    """Check for text-colored pixels inside a painted cell."""
    rect = view.visualRect(view.model().index(row, column)).adjusted(7, 4, -5, -4)
    pixmap = view.viewport().grab(rect)
    image = pixmap.toImage()
    ink = 0
    for y in range(image.height()):
        for x in range(image.width()):
            color = image.pixelColor(x, y)
            channels = (color.red(), color.green(), color.blue())
            ink += min(channels) > 165 if dark else max(channels) < 135
    assert ink >= 8 * pixmap.devicePixelRatio() ** 2, (row, column, ink)


def popup_frame(window, popup):
    """Composite the separate popup window over its anchor on the browser."""
    frame = window.grab().toImage()
    offset = popup.mapToGlobal(QPoint()) - window.mapToGlobal(QPoint())
    with QPainter(frame) as painter:
        painter.drawPixmap(offset, popup.grab())
    return frame


def capture(app, dark):
    """Drive real input events through the browser and capture visible states."""
    browser = SqlBrowser()
    browser.show()
    app.processEvents()
    model = browser.table_model
    assert model.rowCount() == 6 and model.index(0, 1).data() == "Estuary survey"
    assert model.index(0, 2).data() == "Conservation"
    assert_cell_ink(browser.grid, 0, 1, dark)
    assert_cell_ink(browser.grid, 1, 2, dark)
    table = [("Table", browser.grab())]

    cell = browser.grid.visualRect(model.index(0, 2)).center()
    QTest.mouseMove(browser.grid.viewport(), cell)
    QTest.mouseDClick(browser.grid.viewport(), pos=cell)
    app.processEvents()
    editor = browser.grid.viewport().findChild(QComboBox)
    assert editor is not None and editor.currentText() == "Conservation"
    table.append(("Editing", browser.grab()))
    QTest.keyClick(editor, Qt.Key_F4)
    app.processEvents()
    popup = app.activePopupWidget()
    assert popup is not None and popup.isVisible()
    assert editor.itemText(1) == "Education"
    table.append(("Foreign-key choices", popup_frame(browser, popup)))
    QTest.keyClick(popup, Qt.Key_Escape)
    QTest.keyClick(editor, Qt.Key_Escape)
    app.processEvents()

    QTest.mouseClick(browser.filter_input)
    QTest.keyClicks(browser.filter_input, "hours > 30")
    QTest.keyClick(browser.filter_input, Qt.Key_Return)
    assert model.rowCount() == 2
    assert_cell_ink(browser.grid, 0, 1, dark)
    table.append(("Filtered table", browser.grab()))

    tab = browser.tabs.tabBar()
    QTest.mouseClick(tab, pos=tab.tabRect(1).center())
    assert browser.tabs.currentIndex() == 1
    browser.run_query()
    app.processEvents()
    assert browser.results_model.rowCount() == 4
    assert_cell_ink(browser.results, 0, 0, dark)
    assert_cell_ink(browser.results, 1, 2, dark)
    query = [("Query results", browser.grab())]
    browser.sql_input.setPlainText("SELECT * FROM missing_table")
    browser.run_query()
    assert browser.results_model.lastError().isValid()
    assert "no such table" in browser.query_status.text()
    query.append(("Query error", browser.grab()))

    browser.close()
    return table, query


def main():
    """Write all gallery frames, labeled sheets and a navigation page."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("tmp/gallery/p19_sql"))
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    links = []
    for dark in (False, True):
        theme = "dark" if dark else "light"
        for dpr in (1, 2):
            suffix = f"{theme}_{dpr}x"
            with offscreen(dpr=dpr) as app:
                if dark:
                    app.setPalette(kestrelDarkPalette())
                rows = capture(app, dark)
                for label, frame in (*rows[0], *rows[1]):
                    filename = f"{label.lower().replace(' ', '_')}_{suffix}.png"
                    save(frame, output / filename)
                    links.append((f"{label} {suffix}", filename))
                filename = f"sheet_{suffix}.png"
                save(contact_sheet(rows, app.palette(), dpr), output / filename)
                links.append((f"Contact sheet {suffix}", filename))
    entries = "\n".join(f'<li><a href="{file}">{escape(label)}</a></li>' for label, file in links)
    (output / "index.html").write_text(
        f"<!doctype html><meta charset=utf-8><title>SQLite Browser gallery</title><ul>{entries}</ul>\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
