"""Browse and edit SQLite data, or run SQL against a database."""

import argparse
import sys

from kestrelui.QtCore import Qt, QTimer
from kestrelui.QtSql import QSql, QSqlDatabase, QSqlQueryModel, QSqlRelation, QSqlRelationalDelegate, QSqlRelationalTableModel
from kestrelui.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QTabWidget, QTableView, QVBoxLayout, QWidget,
)


_SEED = (
    "CREATE TABLE teams (id INTEGER PRIMARY KEY, name TEXT NOT NULL)",
    "INSERT INTO teams VALUES (1, 'Conservation'), (2, 'Education'), (3, 'Field Operations'), (4, 'Research')",
    """CREATE TABLE projects (
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, team_id INTEGER REFERENCES teams(id),
        status TEXT NOT NULL, hours REAL NOT NULL
    )""",
    """INSERT INTO projects VALUES
        (1, 'Estuary survey', 1, 'In progress', 42.5),
        (2, 'Night migration count', 4, 'Scheduled', 16.0),
        (3, 'Wetland field guide', 2, 'Draft', 22.5),
        (4, 'Dune restoration', 3, 'In progress', 37.0),
        (5, 'Water sample archive', 4, 'Complete', 28.0),
        (6, 'Stream monitoring', 1, 'Scheduled', 12.0)""",
)


def _button(layout, label, callback):
    button = QPushButton(label)
    button.clicked.connect(callback)
    layout.addWidget(button)
    return button


class SqlBrowser(QWidget):
    """A table editor and query console sharing one SQLite connection."""

    def __init__(self, path=None):
        super().__init__()
        self.setWindowTitle("SQLite Browser")
        self.resize(820, 530)
        self.db = QSqlDatabase.addDatabase("QSQLITE", f"sql-browser-{id(self)}")
        self._seeded = path is None
        self._setup_widgets()
        self.reopen(path or ":memory:", seed=self._seeded)

    def _setup_widgets(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        file_bar = QHBoxLayout()
        file_label = QLabel("&Database")
        self.path_input = QLineEdit()
        file_label.setBuddy(self.path_input)
        file_bar.addWidget(file_label)
        file_bar.addWidget(self.path_input, 1)
        self.path_input.returnPressed.connect(self._open_path)
        _button(file_bar, "&Open / Create", self._open_path)
        _button(file_bar, "&Browse…", self._browse)
        layout.addLayout(file_bar)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        table_page = QWidget()
        body = QVBoxLayout(table_page)
        body.setContentsMargins(12, 12, 12, 12)
        tools = QHBoxLayout()
        label = QLabel("&Table")
        self.table_list = QComboBox()
        label.setBuddy(self.table_list)
        self.table_list.setMinimumWidth(138)
        tools.addWidget(label)
        tools.addWidget(self.table_list)
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("WHERE expression, e.g. hours > 20")
        self.filter_input.returnPressed.connect(self._apply_filter)
        tools.addWidget(self.filter_input, 1)
        _button(tools, "&Filter", self._apply_filter)
        body.addLayout(tools)
        self.grid = QTableView()
        self.grid.setAlternatingRowColors(True)
        self.grid.setItemDelegate(QSqlRelationalDelegate(self.grid))
        body.addWidget(self.grid, 1)
        edit_bar = QHBoxLayout()
        self.table_status = QLabel()
        edit_bar.addWidget(self.table_status, 1)
        _button(edit_bar, "&Revert", self._revert)
        _button(edit_bar, "&Save changes", self._save)
        body.addLayout(edit_bar)
        self.tabs.addTab(table_page, "&Tables")
        self.table_list.currentTextChanged.connect(self._select_table)

        query_page = QWidget()
        console = QVBoxLayout(query_page)
        console.setContentsMargins(12, 12, 12, 12)
        self.sql_input = QPlainTextEdit()
        self.sql_input.setAccessibleName("SQL statement")
        self.sql_input.setMaximumHeight(112)
        console.addWidget(self.sql_input)
        query_bar = QHBoxLayout()
        self.query_status = QLabel()
        self.query_status.setWordWrap(True)
        query_bar.addWidget(self.query_status, 1)
        _button(query_bar, "&Run SQL", self.run_query)
        console.addLayout(query_bar)
        self.results = QTableView()
        self.results.setAlternatingRowColors(True)
        self.results_model = QSqlQueryModel(self)
        self.results.setModel(self.results_model)
        console.addWidget(self.results, 1)
        self.tabs.addTab(query_page, "&SQL console")

        self.table_model = QSqlRelationalTableModel(self, self.db)
        self.table_model.setEditStrategy(self.table_model.OnManualSubmit)
        self.grid.setModel(self.table_model)
        self.table_model.dataChanged.connect(self._table_changed)

    def _table_changed(self):
        if self.table_model.isDirty():
            self.table_status.setText("Unsaved table edits")

    def _revert(self):
        self.table_model.revertAll()
        self.table_status.setText("Changes reverted")

    def _save(self):
        if self.table_model.submitAll():
            self.table_status.setText("Changes saved")
        else:
            self.table_status.setText(self.table_model.lastError().text())

    def _open_path(self):
        if self.path_input.text().strip():
            self.reopen(self.path_input.text().strip())

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open SQLite database", self.path_input.text())
        if path:
            self.reopen(path)

    def reopen(self, path, *, seed=False):
        """Open or create the supplied database and refresh the table list."""
        self.results_model.clear()
        self.table_model.clear()
        self.db.close()
        self.db.setDatabaseName(path)
        self.path_input.setText(path)
        self._seeded = seed
        if not self.db.open():
            self._refresh_tables()
            self.table_status.setText(self.db.lastError().text())
            return
        if seed:
            for statement in _SEED:
                result = self.db.exec(statement)
                if not result.isActive():
                    self.table_status.setText(result.lastError().text())
                    return
        self.sql_input.setPlainText(
            "SELECT team.name AS Team, COUNT(*) AS Projects, SUM(p.hours) AS Hours\n"
            "FROM projects AS p JOIN teams AS team ON team.id = p.team_id\n"
            "GROUP BY team.name ORDER BY Team" if seed else
            "SELECT name, type FROM sqlite_master ORDER BY name"
        )
        self._refresh_tables("projects" if seed else "")

    def _refresh_tables(self, preferred=""):
        previous = self.table_list.blockSignals(True)
        self.table_list.clear()
        self.table_list.addItems(self.db.tables(QSql.Tables | QSql.Views))
        if preferred:
            self.table_list.setCurrentText(preferred)
        self.table_list.blockSignals(previous)
        self._select_table(self.table_list.currentText())

    def _select_table(self, name):
        self.filter_input.clear()
        self.table_model.setTable(name)
        if not name:
            self.table_status.setText("No tables. Create one in the SQL console.")
            return
        if self._seeded and name == "projects":
            self.table_model.setRelation(2, QSqlRelation("teams", "id", "name"))
            self.table_model.setJoinMode(self.table_model.LeftJoin)
        if self.table_model.select():
            if self._seeded and name == "projects":
                self.table_model.setHeaderData(2, Qt.Horizontal, "Team")
            self.grid.resizeColumnsToContents()
            if self._seeded and name == "projects":
                self.grid.setColumnWidth(2, 166)
            self.grid.horizontalHeader().setStretchLastSection(True)
            self.table_status.setText("Double-click a cell to edit")
        else:
            self.table_status.setText(self.table_model.lastError().text())

    def _apply_filter(self):
        had_result = self.table_model.query().isActive()
        self.table_model.setFilter(self.filter_input.text())
        if not had_result:
            self.table_model.select()
        error = self.table_model.lastError()
        self.table_status.setText(error.text() if error.isValid() else f"{self.table_model.rowCount()} rows loaded")

    def run_query(self):
        """Execute console SQL and show results or the engine diagnostic."""
        self.results_model.setQuery(self.sql_input.toPlainText(), self.db)
        error = self.results_model.lastError()
        if error.isValid():
            self.query_status.setText(error.text())
        elif self.results_model.query().isSelect():
            self.results.resizeColumnsToContents()
            self.results.horizontalHeader().setStretchLastSection(True)
            self.query_status.setText(f"{self.results_model.rowCount()} rows loaded")
        else:
            self.query_status.setText(f"{self.results_model.query().numRowsAffected()} rows affected")
            self._refresh_tables(self.table_list.currentText())

    def closeEvent(self, event):
        """Release the connection when the browser closes."""
        self.results_model.clear()
        self.table_model.clear()
        self.db.removeDatabase(self.db.connectionName())
        super().closeEvent(event)


def main(argv=None):
    """Launch the browser with a supplied path or the example database."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", nargs="?")
    parser.add_argument("--frames", type=int)
    args = parser.parse_args(argv)
    app = QApplication([sys.argv[0]])
    window = SqlBrowser(args.database)
    window.show()
    if args.frames is not None:
        QTimer.singleShot(max(0, args.frames) * 16, window.close)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
