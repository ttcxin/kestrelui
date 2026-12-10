"""Service the AT-SPI2 interfaces using the toolkit's accessibility model."""

from itertools import islice
from locale import getlocale
from xml.etree.ElementTree import Element, SubElement, tostring

from ._atspi_mapping import role_name, role_number, state_words
from ._atspi_protocol import METHODS, NULL, PREFIX, PROPERTIES


_DBUS = "org.freedesktop.DBus."
_VERSION = {"Accessible": 1, "Action": 1, "Application": 1, "Component": 1, "EditableText": 1,
            "Selection": 1, "Table": 1, "TableCell": 1, "Text": 1, "Value": 1}

_PROPERTY_ACCESSORS = {
    "Action": {"NActions": "actionNames"},
    "Text": {"CharacterCount": "characterCount", "CaretOffset": "cursorPosition"},
    "Value": {"MinimumValue": "minimumValue", "MaximumValue": "maximumValue",
              "MinimumIncrement": "minimumStepSize", "CurrentValue": "currentValue"},
    "Table": {"NRows": "rowCount", "NColumns": "columnCount", "Caption": "caption", "Summary": "summary",
              "NSelectedRows": "selectedRowCount", "NSelectedColumns": "selectedColumnCount"},
    "TableCell": {"ColumnSpan": "columnExtent", "RowSpan": "rowExtent", "Table": "table"},
}

_TABLE_METHODS = {
    "GetRowDescription": "rowDescription", "GetColumnDescription": "columnDescription",
    "GetSelectedRows": "selectedRows", "GetSelectedColumns": "selectedColumns",
    "IsRowSelected": "isRowSelected", "IsColumnSelected": "isColumnSelected",
    "AddRowSelection": "selectRow", "AddColumnSelection": "selectColumn",
    "RemoveRowSelection": "unselectRow", "RemoveColumnSelection": "unselectColumn",
}

_ACTION_NAMES = {"Press": "press", "Toggle": "toggle", "Increase": "increase", "Decrease": "decrease",
                 "ShowMenu": "show menu", "SetFocus": "set focus"}


def _locale():
    language, encoding = getlocale()
    return language + "." + encoding if language and encoding else language or "C"


def _attributes(text, offset):
    string, start, end = text.attributes(offset)
    attributes = dict(item.split(":", 1) for item in string.split(";") if ":" in item)
    return attributes, start, end


def _signature_parts(signature):
    depth, start = 0, 0
    for i, char in enumerate(signature):
        if char in "({":
            depth += 1
        elif char in ")}":
            depth -= 1
        if not depth and char != "a":
            yield signature[start:i + 1]
            start = i + 1


class Queries:
    """Dispatch D-Bus requests to live accessible interfaces."""

    def __init__(self, bridge):
        self.bridge = bridge
        self.A = bridge.model
        self.reference = bridge.reference

    def _interfaces(self, node):
        result = {"Accessible": node, "Component": node}
        if node is self.bridge.root():
            result["Application"] = node
        for name, getter in (
            ("Action", node.actionInterface), ("Text", node.textInterface),
            ("EditableText", node.editableTextInterface), ("Value", node.valueInterface),
            ("Table", node.tableInterface), ("TableCell", node.tableCellInterface),
        ):
            capability = getter()
            if capability is not None and (name != "Action" or capability.actionNames()):
                result[name] = capability
        if hasattr(node, "_select_child") or node.role() in (self.A.PageTabList, self.A.List, self.A.ComboBox):
            result["Selection"] = node
        return result

    def call(self, node, interface, member, args):
        """Return a reply's signature and body."""
        interfaces = self._interfaces(node)
        if interface == _DBUS + "Introspectable" and member == "Introspect":
            return "s", (self._introspect(interfaces),)
        if interface == _DBUS + "Peer" and member == "Ping":
            return "", ()
        if interface == _DBUS + "Properties":
            return self._properties(node, interfaces, member, args)
        kind = interface.removeprefix(PREFIX)
        capability = interfaces[kind]
        ins, out = METHODS[kind][member]
        if len(args) != len(tuple(_signature_parts(ins))):
            raise ValueError("incorrect argument count")
        handler = getattr(self, "_" + kind.lower())
        result = handler(node, capability, member, args)
        count = len(tuple(_signature_parts(out)))
        return out, () if not count else (result,) if count == 1 else tuple(result)

    def _properties(self, node, interfaces, member, args):
        kind = args[0].removeprefix(PREFIX)
        capability = interfaces[kind]
        if member == "Set":
            name, (_, value) = args[1:]
            if kind == "Application" and name == "Id":
                self.bridge.app_id = int(value)
            elif kind == "Value" and name == "CurrentValue":
                capability.setCurrentValue(value)
            else:
                raise KeyError(name)
            return "", ()
        if member == "Get":
            name = args[1]
            return "v", ((PROPERTIES[kind][name], self._property(node, kind, capability, name)),)
        if member == "GetAll":
            return "a{sv}", ({name: (sig, self._property(node, kind, capability, name))
                            for name, sig in PROPERTIES[kind].items()},)
        raise KeyError(member)

    def _property(self, node, kind, capability, name):
        if name == "version":
            return _VERSION[kind]
        accessor = _PROPERTY_ACCESSORS.get(kind, {}).get(name)
        if accessor:
            value = getattr(capability, accessor)()
            signature = PROPERTIES[kind][name]
            if signature == "(so)":
                return self.reference(value)
            if signature == "d":
                return float(value)
            return len(value) if name == "NActions" else value
        if kind == "Accessible":
            if name == "Parent":
                return self.bridge.desktop if node is self.bridge.root() else self.reference(node.parent())
            if name == "ChildCount":
                return node.childCount()
            if name == "Locale":
                return _locale()
            if name == "AccessibleId":
                obj = node.object()
                return obj.objectName() if obj is not None else ""
            return node.text({"Name": self.A.Name, "Description": self.A.Description, "HelpText": self.A.Help}[name])
        if kind == "Application":
            from kestrelui import __version__

            return {"ToolkitName": "KestrelUI", "Version": __version__, "ToolkitVersion": __version__,
                    "AtspiVersion": "2.1", "InterfaceVersion": 1, "Id": self.bridge.app_id}[name]
        if kind == "Selection":
            return sum(1 for _ in self._selected(node))
        if kind == "TableCell" and name == "Position":
            return capability.rowIndex(), capability.columnIndex()
        if kind == "Value" and name == "Text":
            return node.text(self.A.Value)
        raise KeyError(name)

    @staticmethod
    def _introspect(interfaces):
        root = Element("node")
        for kind in interfaces:
            iface = SubElement(root, "interface", name=PREFIX + kind)
            for name, (ins, out) in METHODS[kind].items():
                method = SubElement(iface, "method", name=name)
                for direction, data in (("in", ins), ("out", out)):
                    for part in _signature_parts(data):
                        SubElement(method, "arg", direction=direction, type=part)
            for name, signature in PROPERTIES[kind].items():
                writable = (kind, name) in (("Application", "Id"), ("Value", "CurrentValue"))
                SubElement(iface, "property", name=name, type=signature, access="readwrite" if writable else "read")
        for name, methods in {
            "Introspectable": {"Introspect": ("", "s")},
            "Properties": {"Get": ("ss", "v"), "GetAll": ("s", "a{sv}"), "Set": ("ssv", "")},
            "Peer": {"Ping": ("", "")},
        }.items():
            iface = SubElement(root, "interface", name=_DBUS + name)
            for member, (ins, out) in methods.items():
                method = SubElement(iface, "method", name=member)
                for direction, data in (("in", ins), ("out", out)):
                    for part in _signature_parts(data):
                        SubElement(method, "arg", direction=direction, type=part)
        return tostring(root, encoding="unicode")

    def _accessible(self, node, capability, method, args):
        if method == "GetChildAtIndex":
            return self.reference(node.child(args[0]))
        if method == "GetChildren":
            return [self.reference(child) for i in range(node.childCount()) if (child := node.child(i)) is not None]
        if method == "GetIndexInParent":
            parent = node.parent()
            return -1 if parent is None else parent.indexOfChild(node)
        if method == "GetRelationSet":
            relations = {}
            for related, relation in node.relations():
                # LabelFor=1, LabelledBy=2, ControllerFor=3, ControlledBy=4.
                wire = {self.A.Labelled: 1, self.A.Label: 2, self.A.Controller: 4, self.A.Controlled: 3}.get(relation)
                if wire:
                    relations.setdefault(wire, []).append(self.reference(related))
            return list(relations.items())
        if method == "GetRole":
            return role_number(node)
        if method in ("GetRoleName", "GetLocalizedRoleName"):
            return role_name(node)
        if method == "GetState":
            return state_words(node)
        if method == "GetAttributes":
            return getattr(node, "_attributes", dict)()
        if method == "GetApplication":
            return self.reference(self.bridge.root())
        if method == "GetInterfaces":
            return [PREFIX + name for name in self._interfaces(node)]
        raise KeyError(method)

    def _application(self, node, capability, method, args):
        if method == "GetLocale":
            return _locale()
        if method == "GetApplicationBusAddress":
            # An empty address tells the client to keep using the accessibility bus.
            return ""
        raise KeyError(method)

    @staticmethod
    def _origin(node, coordinate):
        from kestrelui.core import QPoint

        if coordinate == 0:
            return QPoint()
        if coordinate == 2:
            parent = node.parent()
            return parent.rect().topLeft() if parent is not None else QPoint()
        if coordinate == 1:
            window = node.window()
            return window.geometry().topLeft() if window is not None else QPoint()
        raise ValueError("unknown coordinate space")

    @staticmethod
    def _extent(rect):
        return rect.x(), rect.y(), rect.width(), rect.height()

    def _component(self, node, capability, method, args):
        from kestrelui.core import QPoint

        rect = node.rect()
        if method in ("Contains", "GetAccessibleAtPoint"):
            x, y, coord = args
            point = QPoint(x, y) + self._origin(node, coord)
            if method == "Contains":
                return rect.contains(point)
            return self.reference(node.childAt(point.x(), point.y()))
        if method in ("GetExtents", "GetPosition"):
            local = rect.translated(-self._origin(node, args[0]))
            return (local.x(), local.y()) if method == "GetPosition" else self._extent(local)
        if method == "GetSize":
            return rect.width(), rect.height()
        if method == "GetLayer":
            return 5 if node.state().hasPopup else 3
        if method == "GetMDIZOrder":
            return -1
        if method == "GetAlpha":
            obj = node.object()
            return obj.windowOpacity() if obj is not None and callable(getattr(obj, "windowOpacity", None)) else 1.0
        if method == "GrabFocus":
            action = node.actionInterface()
            if action is None or action.setFocusAction() not in action.actionNames() or node.state().disabled:
                return False
            action.doAction(action.setFocusAction())
            return True
        if method in ("ScrollTo", "ScrollToPoint") and hasattr(node, "index"):
            from kestrelui.core import QModelIndex

            node.object().scrollTo(QModelIndex(node.index))
            return True
        return False

    def _action(self, node, action, method, args):
        names = action.actionNames()

        def label(name):
            return _ACTION_NAMES.get(name, name)

        def key(name):
            return ";".join(action.keyBindingsForAction(name))

        if method == "GetActions":
            return [(label(name), action.localizedActionDescription(name), key(name)) for name in names]
        i = args[0]
        if not 0 <= i < len(names):
            return False if method == "DoAction" else ""
        name = names[i]
        if method == "DoAction":
            if node.state().disabled:
                return False
            action.doAction(name)
            return True
        return {"GetName": label, "GetLocalizedName": action.localizedActionName,
                "GetDescription": action.localizedActionDescription, "GetKeyBinding": key}[method](name)

    def _text(self, node, text, method, args):
        from kestrelui.core import QPoint, QRect

        if method == "GetText":
            return text.text(*args)
        if method == "GetCharacterAtOffset":
            letter = text.text(args[0], args[0] + 1) if 0 <= args[0] < text.characterCount() else ""
            return ord(letter) if letter else 0
        if method == "SetCaretOffset":
            if not 0 <= args[0] <= text.characterCount():
                return False
            text.setCursorPosition(args[0])
            return True
        if method in ("GetStringAtOffset", "GetTextBeforeOffset", "GetTextAtOffset", "GetTextAfterOffset"):
            offset, boundary = args
            if method == "GetStringAtOffset":
                boundaries = (self.A.CharBoundary, self.A.WordBoundary, self.A.SentenceBoundary,
                              self.A.LineBoundary, self.A.ParagraphBoundary)
                get = text.textAtOffset
            else:
                boundaries = (self.A.CharBoundary, self.A.WordBoundary, self.A.WordBoundary,
                              self.A.SentenceBoundary, self.A.SentenceBoundary, self.A.LineBoundary, self.A.LineBoundary)
                get = {"GetTextBeforeOffset": text.textBeforeOffset, "GetTextAtOffset": text.textAtOffset,
                       "GetTextAfterOffset": text.textAfterOffset}[method]
            if not 0 <= boundary < len(boundaries):
                raise ValueError("unknown text boundary")
            return get(offset, boundaries[boundary])
        if method in ("GetAttributeRun", "GetAttributes"):
            return _attributes(text, args[0])
        if method in ("GetDefaultAttributes", "GetDefaultAttributeSet"):
            return _attributes(text, 0)[0]
        if method == "GetAttributeValue":
            return _attributes(text, args[0])[0].get(args[1], "")
        if method == "GetOffsetAtPoint":
            return text.offsetAtPoint(QPoint(*args[:2]) + self._origin(node, args[2]))
        if method == "GetCharacterExtents":
            return self._extent(text.characterRect(args[0]).translated(-self._origin(node, args[1])))
        if method == "GetRangeExtents":
            start, end, coordinate = args
            rect = QRect()
            for offset in range(max(0, start), min(end, text.characterCount())):
                rect = rect.united(text.characterRect(offset))
            return self._extent(rect.translated(-self._origin(node, coordinate)))
        if method == "GetBoundedRanges":
            x, y, width, height, coordinate, _, _ = args
            screen = QRect(QPoint(x, y) + self._origin(node, coordinate), node.rect().size())
            screen.setWidth(width)
            screen.setHeight(height)
            start, end = sorted((text.offsetAtPoint(screen.topLeft()), text.offsetAtPoint(screen.bottomRight())))
            return [(start, end, text.text(start, end), ("i", 0))] if end > start else []
        if method == "GetNSelections":
            return text.selectionCount()
        if method == "GetSelection":
            return text.selection(args[0])
        if method == "RemoveSelection":
            if not 0 <= args[0] < text.selectionCount():
                return False
            text.removeSelection(args[0])
            return True
        if method in ("AddSelection", "SetSelection"):
            index, start, end = (0, *args) if method == "AddSelection" else args
            if index != 0 or not 0 <= start <= end <= text.characterCount():
                return False
            text.setSelection(index, start, end)
            return True
        if method in ("ScrollSubstringTo", "ScrollSubstringToPoint"):
            text.scrollToSubstring(*args[:2])
            return True
        raise KeyError(method)

    def _editabletext(self, node, edit, method, args):
        text = node.textInterface()
        app = self.bridge._app()
        if node.state().disabled:
            return False
        if method == "SetTextContents":
            edit.replaceText(0, text.characterCount(), args[0])
        elif method == "InsertText":
            pos, data, length = args
            if not 0 <= pos <= text.characterCount():
                return False
            edit.insertText(pos, data if length < 0 else data[:length])
        elif method == "PasteText":
            if not 0 <= args[0] <= text.characterCount():
                return False
            edit.insertText(args[0], app.clipboard().text())
        else:
            start, end = args
            if not 0 <= start <= end <= text.characterCount():
                return False
            if method in ("CopyText", "CutText") and not node.state().passwordEdit:
                app.clipboard().setText(text.text(start, end))
            if method in ("CutText", "DeleteText"):
                edit.deleteText(start, end)
        return True

    def _table(self, node, table, method, args):
        direct = _TABLE_METHODS.get(method)
        if direct:
            return getattr(table, direct)(*args)
        rows, columns = table.rowCount(), table.columnCount()
        if method in ("GetRowHeader", "GetColumnHeader"):
            axis = args[0]
            cell = table.cellAt(axis, 0) if method == "GetRowHeader" else table.cellAt(0, axis)
            if cell is None:
                return NULL
            headers = cell.rowHeaderCells() if method == "GetRowHeader" else cell.columnHeaderCells()
            return self.reference(headers[0] if headers else None)
        if method in ("GetRowAtIndex", "GetColumnAtIndex", "GetRowColumnExtentsAtIndex"):
            i, = args
            if not 0 <= i < rows * columns:
                return (False, -1, -1, 0, 0, False) if method == "GetRowColumnExtentsAtIndex" else -1
            row, column = divmod(i, columns)
            if method == "GetRowColumnExtentsAtIndex":
                cell = table.cellAt(row, column)
                return True, row, column, cell.rowExtent(), cell.columnExtent(), cell.isSelected()
            return row if method == "GetRowAtIndex" else column
        row, column = args
        if method == "GetIndexAt":
            return row * columns + column if 0 <= row < rows and 0 <= column < columns else -1
        cell = table.cellAt(row, column)
        if method == "GetAccessibleAt":
            return self.reference(cell)
        if method == "IsSelected":
            return cell is not None and cell.isSelected()
        if method == "GetRowExtentAt":
            return cell.rowExtent() if cell is not None else 0
        if method == "GetColumnExtentAt":
            return cell.columnExtent() if cell is not None else 0
        raise KeyError(method)

    def _tablecell(self, node, cell, method, args):
        if method == "GetRowColumnSpan":
            return True, cell.rowIndex(), cell.columnIndex(), cell.rowExtent(), cell.columnExtent()
        headers = cell.columnHeaderCells() if method == "GetColumnHeaderCells" else cell.rowHeaderCells()
        return [self.reference(header) for header in headers]

    def _selected(self, node):
        if hasattr(node, "_selected_visible"):
            yield from node._selected_visible()
        else:
            for i in range(node.childCount()):
                child = node.child(i)
                if child is not None and child.state().selected:
                    yield child

    def _selection(self, node, capability, method, args):
        if method in ("GetSelectedChild", "DeselectSelectedChild"):
            i = args[0]
            child = next(islice(self._selected(node), i, None), None) if i >= 0 else None
            if method == "GetSelectedChild":
                return self.reference(child)
            return child is not None and self._select(node, child, False)
        if method == "SelectAll":
            obj = node.object()
            if hasattr(node, "_select_child") and node.state().multiSelectable:
                obj.selectAll()
                return True
            return False
        if method == "ClearSelection":
            if hasattr(node, "_select_child"):
                node.object().clearSelection()
                return True
            return False
        child = node.child(args[0])
        if method == "IsChildSelected":
            return child is not None and child.state().selected
        return child is not None and self._select(node, child, method == "SelectChild")

    @staticmethod
    def _select(node, child, select):
        if hasattr(node, "_select_child"):
            return node._select_child(child, select)
        action = child.actionInterface()
        if select and child.state().selectable and action and action.pressAction() in action.actionNames():
            action.doAction(action.pressAction())
            return True
        return False
