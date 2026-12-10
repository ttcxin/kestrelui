"""Foreign-key table projections and combo-box editing."""

from enum import IntEnum

from kestrelui.core import Qt
from kestrelui.widgets.combobox import QComboBox
from kestrelui.widgets.itemdelegate import QItemDelegate

from ._database import QSqlDriver
from ._models import QSqlTableModel
from ._query import _parameter, _value
from ._values import _enum_aliases


class QSqlRelation:
    """Identify the lookup table, key column and user-facing label column."""

    def __init__(self, tableName="", indexColumn="", displayColumn=""):
        """Construct an empty relation or specify a lookup."""
        if isinstance(tableName, QSqlRelation):
            self._table, self._index, self._display = tableName.tableName(), tableName.indexColumn(), tableName.displayColumn()
        else:
            self._table, self._index, self._display = tableName, indexColumn, displayColumn

    def tableName(self):
        """Return the related table name."""
        return self._table

    def indexColumn(self):
        """Return the related key column."""
        return self._index

    def displayColumn(self):
        """Return the related label column."""
        return self._display

    def isValid(self):
        """Return whether all parts of the relation are specified."""
        return bool(self._table and self._index and self._display)

    def swap(self, other):
        """Exchange this relation's settings with another relation."""
        self._table, other._table = other._table, self._table
        self._index, other._index = other._index, self._index
        self._display, other._display = other._display, self._display


@_enum_aliases
class QSqlRelationalTableModel(QSqlTableModel):
    """Display and edit foreign keys through lookup tables."""

    class JoinMode(IntEnum):
        """Choose whether rows without a related label remain visible."""

        InnerJoin, LeftJoin = range(2)

    def __init__(self, parent=None, db=None):
        super().__init__(parent, db)
        self._relations = {}
        self._lookups = {}
        self._relation_labels = {}
        self._join_mode = self.InnerJoin

    def _clear_table(self):
        super()._clear_table()
        for lookup in self._lookups.values():
            lookup.deleteLater()
        self._lookups.clear()
        self._relations.clear()
        self._relation_labels.clear()

    def _set_relation(self, column, relation):
        lookup = self._lookups.pop(column, None)
        if lookup is not None:
            lookup.deleteLater()
        self._relations.pop(column, None)
        if relation.isValid():
            self._relations[column] = QSqlRelation(relation)

    def setRelation(self, column, relation):
        """Set a relation for a model column before selecting."""
        if 0 <= column < len(self._columns):
            field = self._columns[column]
            if field is not None:
                self._set_relation(field, relation)

    def relation(self, column):
        """Return the relation associated with a visible column."""
        if 0 <= column < len(self._columns):
            return QSqlRelation(self._relations.get(self._columns[column], QSqlRelation()))
        return QSqlRelation()

    def _lookup_model(self, column):
        relation = self._relations.get(column)
        if relation is None:
            return None
        if column not in self._lookups:
            model = QSqlTableModel(self, self._db)
            model.setTable(relation.tableName())
            model.select()
            self._lookups[column] = model
        return self._lookups[column]

    def relationModel(self, column):
        """Return the table model used by the relation's combo-box editor."""
        return self._lookup_model(self._columns[column]) if 0 <= column < len(self._columns) else None

    def setJoinMode(self, mode):
        """Set the join mode for the next select."""
        self._join_mode = self.JoinMode(mode)

    def _escape_field(self, name):
        return self._db.driver().escapeIdentifier(name, QSqlDriver.FieldName)

    def _label_expression(self, column):
        relation = self._relations[column]
        return f"relTblAl_{column}.{self._escape_field(relation.displayColumn())}"

    def orderByClause(self):
        """Sort by a related label when the sort column is a foreign key."""
        if 0 <= self._sort_column < len(self._columns):
            column = self._columns[self._sort_column]
            if column in self._relations:
                direction = "DESC" if self._sort_order == Qt.DescendingOrder else "ASC"
                return f"ORDER BY {self._label_expression(column)} {direction}"
        return super().orderByClause()

    def _select_sql(self, condition="", *, only_row=False):
        if not self._relations:
            return super()._select_sql(condition, only_row=only_row)
        base = self._table_sql()
        fields = [f"{base}.{self._field_sql(i)}" for i in range(self._table_schema.count())]
        joins = []
        used_names = {name.name().casefold() for i, name in enumerate(self._table_schema._fields)
                      if i not in self._relations}
        join = "LEFT JOIN" if self._join_mode == self.LeftJoin else "INNER JOIN"
        for column, relation in sorted(self._relations.items()):
            name = relation.displayColumn()
            if name.casefold() in used_names:
                name = f"{relation.tableName()}_{name}_{column}"
            used_names.add(name.casefold())
            fields.append(f"{self._label_expression(column)} AS {self._escape_field(name)}")
            lookup = self._db.driver().escapeIdentifier(relation.tableName(), QSqlDriver.TableName)
            key = self._escape_field(relation.indexColumn())
            alias = f"relTblAl_{column}"
            joins.append(f"{join} {lookup} AS {alias} ON {base}.{self._field_sql(column)} = {alias}.{key}")
        query = f"SELECT {', '.join(fields)} FROM {base} {' '.join(joins)}"
        where = condition if only_row else self._filter
        if where:
            query += f" WHERE {where}"
        if not only_row and (order := type(self).orderByClause(self)):
            query += f" {order}"
        return query

    def _install_query(self, query, schema=None):
        schema = query.record()
        count = self._table_schema.count()
        self._relation_labels = {column: count + offset for offset, column in enumerate(sorted(self._relations))}
        for column, offset in self._relation_labels.items():
            if offset < schema.count():
                schema.replace(column, schema.field(offset))
        while schema.count() > count:
            schema.remove(schema.count() - 1)
        super()._install_query(query, schema)

    def _key(self, row, column):
        edit = self._edits.get(row)
        if edit is not None and edit.operation != "delete":
            return edit.record.value(column)
        return super()._display(row, column, None, Qt.EditRole)

    def _lookup_label(self, column, value):
        model = self._lookup_model(column)
        relation = self._relations[column]
        key = model.fieldIndex(relation.indexColumn())
        display = model.fieldIndex(relation.displayColumn())
        if key < 0 or display < 0:
            return False, None
        start = 0
        while True:
            for row in range(start, model.rowCount()):
                if model.data(model.index(row, key)) == value:
                    return True, model.data(model.index(row, display))
            if not model.canFetchMore():
                return False, None
            start = model.rowCount()
            model.fetchMore()

    def _display(self, row, column, edit, role):
        offset = self._relation_labels.get(column)
        if offset is None:
            return super()._display(row, column, edit, role)
        if edit is not None and edit.operation != "delete" and edit.record.isGenerated(column):
            key = edit.record.value(column)
            return self._lookup_label(column, key)[1] if role == Qt.DisplayRole else key
        raw = self._rows[row]
        return _value(raw[offset]) if isinstance(raw, tuple) and offset < len(raw) else None

    def setData(self, index, value, role=Qt.EditRole):
        """Accept only keys present in the lookup table for related columns."""
        if role == Qt.EditRole and self._valid(index):
            column = self._columns[index.column()]
            if column in self._relations and not self._lookup_label(column, _parameter(value))[0]:
                return False
        return super().setData(index, value, role)


class QSqlRelationalDelegate(QItemDelegate):
    """Use a combo box to browse and commit foreign keys."""

    @staticmethod
    def _relation_source(index):
        model = index.model()
        while index.isValid() and hasattr(type(model), "mapToSource"):
            index = type(model).mapToSource(model, index)
            model = index.model()
        if isinstance(model, QSqlRelationalTableModel):
            return model, index
        return None, index

    def createEditor(self, parent, option, index):
        """Use a lookup combo for related columns and a regular editor otherwise."""
        model, source = self._relation_source(index)
        lookup = model.relationModel(source.column()) if model is not None else None
        if lookup is None:
            return super().createEditor(parent, option, index)
        relation = model.relation(source.column())
        editor = QComboBox(parent)
        editor._sql_lookup_key = lookup.fieldIndex(relation.indexColumn())
        while lookup.canFetchMore():
            lookup.fetchMore()
        editor.setModel(lookup)
        editor.setModelColumn(lookup.fieldIndex(relation.displayColumn()))
        return editor

    def setEditorData(self, editor, index):
        """Select the matching key, even when lookup labels are duplicated."""
        if not hasattr(editor, "_sql_lookup_key"):
            super().setEditorData(editor, index)
            return
        model, source = self._relation_source(index)
        if model is None:
            return
        key = model._key(source.row(), model._columns[source.column()])
        lookup = editor.model()
        pos = editor._sql_lookup_key
        selected = next((row for row in range(lookup.rowCount())
                         if lookup.data(lookup.index(row, pos)) == key), -1)
        editor.setCurrentIndex(selected)

    def setModelData(self, editor, model, index):
        """Commit the selected lookup key to the edited model."""
        if not hasattr(editor, "_sql_lookup_key"):
            super().setModelData(editor, model, index)
            return
        row = editor.currentIndex()
        if row >= 0:
            lookup = editor.model()
            key = lookup.data(lookup.index(row, editor._sql_lookup_key))
            type(model).setData(model, index, key, Qt.EditRole)
