"""Browse a dispatch queue by route and review the selected stop."""

from argparse import ArgumentParser

from kestrelui.QtCore import QTimer
from kestrelui.QtGui import QStandardItem, QStandardItemModel
from kestrelui.QtWidgets import (QApplication, QFormLayout, QHBoxLayout, QLineEdit,
                             QTableView, QTreeView, QVBoxLayout, QWidget)

ROUTES = ("North", "East", "South", "West")
STOPS = ("Depot", "Cedar Street", "Market Square", "Library", "Harbor", "Station")


def build_window():
    """Create a route tree, stop table and read-only details."""
    window = QWidget()
    window.setWindowTitle("Dispatch board")
    layout = QHBoxLayout(window)
    routes = QTreeView()
    stops = QTableView()
    stops.setAlternatingRowColors(True)
    stops.setSelectionBehavior(stops.SelectRows)
    layout.addWidget(routes, 1)
    body = QVBoxLayout()
    layout.addLayout(body, 3)
    body.addWidget(stops, 1)

    fields = QFormLayout()
    body.addLayout(fields)
    route_name = QLineEdit()
    stop_name = QLineEdit()
    route_name.setReadOnly(True)
    stop_name.setReadOnly(True)
    fields.addRow("Route", route_name)
    fields.addRow("Selected stop", stop_name)

    route_model = QStandardItemModel(routes)
    route_model.setHorizontalHeaderLabels(["Dispatch"])
    city = QStandardItem("City routes")
    for route in ROUTES:
        city.appendRow(QStandardItem(route))
    route_model.appendRow(city)
    routes.setModel(route_model)
    routes.expandAll()

    stop_model = QStandardItemModel(stops)
    stop_model.setHorizontalHeaderLabels(["Stop", "Window", "Status"])
    stops.setModel(stop_model)
    stops.setColumnWidth(0, 132)
    stops.horizontalHeader().setStretchLastSection(True)

    def load_route(index):
        if not index.parent().isValid():
            return
        route_name.setText(index.data())
        stop_model.removeRows(0, stop_model.rowCount())
        shift = index.row()
        for row in range(30):
            label = STOPS[(row + shift) % len(STOPS)]
            window_label = f"{8 + row // 4:02d}:{15 * (row % 4):02d}"
            status = "Ready" if row % 5 else "Awaiting pickup"
            stop_model.appendRow([QStandardItem(label), QStandardItem(window_label), QStandardItem(status)])
        stops.setCurrentIndex(stop_model.index(0, 0))

    def update_stop(index):
        stop_name.setText(stop_model.index(index.row(), 0).data() or "")

    routes.selectionModel().currentChanged.connect(load_route)
    stops.selectionModel().currentChanged.connect(update_stop)
    routes.setCurrentIndex(city.child(0).index())
    return window, routes, stops


def main():
    """Show the board and optionally scroll for a fixed number of frames."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    window, _, stops = build_window()
    window.resize(780, 470)
    window.show()
    if args.frames:
        timer = QTimer(window)
        frames = 0

        def next_frame():
            nonlocal frames
            bar = stops.verticalScrollBar()
            bar.setValue((bar.value() + 1) % (bar.maximum() + 1))
            frames += 1
            if frames == args.frames:
                timer.stop()
                QTimer.singleShot(16, window.close)

        timer.timeout.connect(next_frame)
        timer.start(16)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
