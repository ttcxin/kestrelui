"""Populate the item-based widgets and their headers."""

from collections import Counter
from functools import partial

from kestrelui import QtWidgets as W
from kestrelui.QtCore import Qt


_ROLES = {
    "background": Qt.BackgroundRole, "foreground": Qt.ForegroundRole,
    "font": Qt.FontRole, "sizeHint": Qt.SizeHintRole, "textAlignment": Qt.TextAlignmentRole,
    "statusTip": Qt.StatusTipRole, "whatsThis": Qt.WhatsThisRole,
}


def _fill(builder, item, properties, tree=False, column=None):
    columns = Counter()
    for prop in properties:
        name = prop.get("name", "")
        cell = column
        if tree and cell is None:
            cell = int(prop.get("column", columns[name]))
            columns[name] += 1
        args = (cell,) if tree else ()
        setter = getattr(item, "set" + name[:1].upper() + name[1:], None)
        if name in _ROLES:
            role = _ROLES[name]
            setter = lambda value, args=args, role=role: item.setData(*args, role, value)
        elif setter is not None and args and name not in {"flags", "expanded", "hidden", "disabled"}:
            setter = partial(setter, *args)
        builder.apply(item, prop, setter)


def _tree_item(builder, view, node, parent=None):
    item = W.QTreeWidgetItem()
    properties = node.findall("property")
    _fill(builder, item, (prop for prop in properties
                         if prop.get("name") not in {"expanded", "hidden"}), tree=True)
    if parent is None:
        view.addTopLevelItem(item)
    else:
        parent.addChild(item)
    for child in node.findall("item"):
        _tree_item(builder, view, child, item)
    for prop in properties:
        if prop.get("name") in {"expanded", "hidden"}:
            builder.apply(item, prop)


def _table(builder, view, node, items):
    rows, columns = node.findall("row"), node.findall("column")
    indexed = [(int(item.get("row", "0")), int(item.get("column", "0")), item)
               for item in items]
    view.setRowCount(max(view.rowCount(), len(rows), max((r + 1 for r, _, _ in indexed), default=0)))
    view.setColumnCount(max(view.columnCount(), len(columns),
                            max((c + 1 for _, c, _ in indexed), default=0)))
    for headers, install in ((rows, view.setVerticalHeaderItem),
                             (columns, view.setHorizontalHeaderItem)):
        for index, header in enumerate(headers):
            item = W.QTableWidgetItem()
            _fill(builder, item, header.findall("property"))
            install(index, item)
    for row, column, element in indexed:
        item = W.QTableWidgetItem()
        _fill(builder, item, element.findall("property"))
        view.setItem(row, column, item)


def _combo(builder, view, items):
    roles = {"text": Qt.DisplayRole, "icon": Qt.DecorationRole, "toolTip": Qt.ToolTipRole,
             "checkState": Qt.CheckStateRole, "userData": Qt.UserRole, **_ROLES}
    for element in items:
        index = view.count()
        view.addItem("")
        for prop in element.findall("property"):
            name = prop.get("name")
            if name == "text":
                builder.apply(view, prop, partial(view.setItemText, index))
            elif name == "icon":
                builder.apply(view, prop, partial(view.setItemIcon, index))
            elif name in roles:
                builder.apply(view, prop, lambda value, i=index, role=roles[name]:
                              view.setItemData(i, value, role))
            else:
                builder.unknown(view, name)


def populate(builder, view, node):
    items = node.findall("item")
    if isinstance(view, W.QComboBox):
        _combo(builder, view, items)
    elif isinstance(view, W.QListWidget):
        for element in items:
            item = W.QListWidgetItem()
            _fill(builder, item, element.findall("property"))
            view.addItem(item)
    elif isinstance(view, W.QTreeWidget):
        columns = node.findall("column")
        if columns:
            view.setColumnCount(max(view.columnCount(), len(columns)))
            header = view.headerItem()
            for column, element in enumerate(columns):
                _fill(builder, header, element.findall("property"), tree=True, column=column)
        for element in items:
            _tree_item(builder, view, element)
    elif isinstance(view, W.QTableWidget):
        _table(builder, view, node, items)
