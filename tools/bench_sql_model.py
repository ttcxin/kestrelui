"""Measure a first SQL table frame and the jump to the last of 10,000 rows."""

from statistics import median
from time import perf_counter

from kestrelui.QtSql import QSqlDatabase, QSqlQueryModel
from kestrelui.QtWidgets import QTableView
from kestrelui.test import offscreen
from tools.gallery.p19_sql import assert_cell_ink


def measure(db, app):
    """Return initial frame and bottom frame latency in milliseconds."""
    start = perf_counter()
    model = QSqlQueryModel()
    model.setQuery("""WITH RECURSIVE n(x) AS (
        SELECT 1 UNION ALL SELECT x + 1 FROM n WHERE x < 10000
    ) SELECT x AS Number, 'Sample ' || x AS Name, x / 10.0 AS Reading FROM n""", db)
    view = QTableView()
    view.setModel(model)
    view.resize(720, 440)
    view.show()
    app.processEvents()
    view.grab()
    first = 1000 * (perf_counter() - start)
    assert model.rowCount() == 256 and model.canFetchMore()
    assert_cell_ink(view, 0, 1, False)
    start = perf_counter()
    view.scrollToBottom()
    app.processEvents()
    view.grab()
    bottom = 1000 * (perf_counter() - start)
    assert model.rowCount() == 10000 and not model.canFetchMore()
    assert model.index(9999, 1).data() == "Sample 10000"
    assert view.visualRect(model.index(9999, 1)).intersects(view.viewport().rect())
    assert_cell_ink(view, 9999, 1, False)
    view.close()
    return first, bottom


def main():
    """Print five trials and their medians on the current CPU affinity."""
    with offscreen() as app:
        db = QSqlDatabase.addDatabase("QSQLITE")
        db.setDatabaseName(":memory:")
        assert db.open()
        measurements = [measure(db, app) for _ in range(5)]
        for first, bottom in measurements:
            print(f"{first:6.1f} ms first frame   {bottom:6.1f} ms scroll to bottom")
        first, bottom = map(median, zip(*measurements))
        print(f"{first:6.1f} ms first median  {bottom:6.1f} ms bottom median")
        db.close()


if __name__ == "__main__":
    main()
