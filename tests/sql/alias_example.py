"""A PyQt5-style SQL table used to verify the runtime alias and rendered rows."""

import sys

from PyQt5.QtCore import QTimer
from PyQt5.QtSql import QSqlDatabase, QSqlTableModel
from PyQt5.QtWidgets import QApplication, QTableView


def main():
    """Render an unchanged PyQt5 table and optionally capture its window."""
    app = QApplication(sys.argv[:1])
    db = QSqlDatabase.addDatabase("QSQLITE")
    db.setDatabaseName(":memory:")
    assert db.open(), db.lastError().text()
    assert db.exec_("CREATE TABLE samples (id INTEGER PRIMARY KEY, station TEXT, depth REAL)").isActive()
    assert db.exec_("INSERT INTO samples VALUES (1, 'North Jetty', 8.2), (2, 'Long Reach', 14.5), (3, 'Mill Wharf', 6.4)").isActive()
    model = QSqlTableModel(db=db)
    model.setTable("samples")
    assert model.select()
    view = QTableView()
    view.setWindowTitle("Survey samples")
    view.setModel(model)
    view.setColumnWidth(0, 50)
    view.setColumnWidth(1, 155)
    view.setColumnWidth(2, 120)
    view.resize(420, 200)
    view.show()

    def check_paint():
        assert model.rowCount() == 3 and model.index(2, 1).data() == "Mill Wharf"
        cell = view.visualRect(model.index(1, 1)).adjusted(7, 4, -5, -4)
        image = view.viewport().grab(cell).toImage()
        pixels = [image.pixelColor(x, y) for y in range(image.height()) for x in range(image.width())]
        assert sum(max(color.red(), color.green(), color.blue()) < 140 for color in pixels) >= 10
        if len(sys.argv) > 1:
            assert view.grab().save(sys.argv[1])
        app.quit()

    QTimer.singleShot(30, check_paint)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
