"""Linux AT-SPI2 transport. Widget queries run only on the GUI thread."""

from collections import deque
import logging
import os
from weakref import ref

from jeepney import (
    DBusAddress, HeaderFields, MessageType, new_error, new_method_call, new_method_return, new_signal,
)
from jeepney.io.blocking import open_dbus_connection
from jeepney.wrappers import unwrap_msg

from . import AccessibilityBridge
from ._atspi_mapping import STATE_NAMES, state_values
from ._atspi_protocol import NULL, PREFIX, ROOT_PATH
from ._atspi_queries import Queries


_BUS = DBusAddress("/org/a11y/bus", "org.a11y.Bus", "org.a11y.Bus")
_STATUS = DBusAddress("/org/a11y/bus", "org.a11y.Bus", "org.freedesktop.DBus.Properties")
_REGISTRY = DBusAddress(ROOT_PATH, "org.a11y.atspi.Registry", PREFIX + "Socket")
_MAX_PENDING_BYTES = 16 * 1024 * 1024


class AtSpiBridge(AccessibilityBridge):
    """Register the application and export its accessibility tree over D-Bus."""

    def __init__(self, app, model):
        self._app = ref(app)
        self.model = model
        self.connection = self.reader = self.writer = self._startup_timer = None
        self.desktop = NULL
        self.app_id = 0
        self._by_path = {}
        self._by_node = {}
        self._id = 0
        self._pending = deque()
        self._pending_bytes = 0
        self._embed_serial = None
        self._queries = Queries(self)
        self._log = logging.getLogger(__name__)

    def start(self):
        """Discover the bus and start the asynchronous registry handshake."""
        from kestrelui.core import QSocketNotifier, QTimer

        forced = os.environ.get("KESTRELUI_ACCESSIBILITY") == "1"
        address = os.environ.get("AT_SPI_BUS_ADDRESS")
        if not forced or not address:
            with open_dbus_connection("SESSION", auth_timeout=0.35) as session:
                if not forced:
                    enabled, = unwrap_msg(session.send_and_get_reply(
                        new_method_call(_STATUS, "Get", "ss", ("org.a11y.Status", "IsEnabled")), timeout=0.35))
                    if not enabled[1]:
                        return False
                if not address:
                    address, = unwrap_msg(session.send_and_get_reply(
                        new_method_call(_BUS, "GetAddress"), timeout=0.35))
        self.connection = open_dbus_connection(address, auth_timeout=0.35)
        self.connection.sock.setblocking(False)
        self.reader = QSocketNotifier(self.connection.sock, QSocketNotifier.Read, self._app())
        self.writer = QSocketNotifier(self.connection.sock, QSocketNotifier.Write, self._app())
        self.writer.setEnabled(False)
        self.reader.activated.connect(self._read)
        self.writer.activated.connect(self._flush)
        self._startup_timer = QTimer(self._app())
        self._startup_timer.setSingleShot(True)
        self._startup_timer.timeout.connect(self._embed_timeout)
        self._startup_timer.start(1500)
        self._embed_serial = next(self.connection.outgoing_serial)
        self._send(new_method_call(_REGISTRY, "Embed", "(so)", (self.reference(self.root()),)), self._embed_serial)
        return self.connection is not None

    def _embed_timeout(self):
        self._failed("the registry did not answer Embed")

    def _failed(self, error):
        if self.connection is not None:
            self._log.info("AT-SPI accessibility bus disconnected: %s", error)
            self.close()

    def close(self):
        """Disconnect the bus and release exported nodes and socket notifiers."""
        from kestrelui.core import delete

        self.model._detach(self)
        for name in ("reader", "writer", "_startup_timer"):
            notifier = getattr(self, name)
            if notifier is not None:
                setattr(self, name, None)
                delete(notifier)
        if self.connection is not None:
            self.connection.close()
            self.connection = None
        self._by_path.clear()
        self._by_node.clear()
        self._pending.clear()
        self._pending_bytes = 0

    def root(self):
        """Return the application or the application-supplied root interface."""
        return self.model.queryAccessibleInterface(self.model._root_object())

    def root_changed(self):
        """Keep the root object path stable across root replacement."""
        root = self.root()
        if root is not None and self.connection is not None:
            self._signal(root, "Object", "ChildrenChanged")

    def node(self, path):
        """Resolve an exported path while its interface is still valid."""
        node = self.root() if path == ROOT_PATH else self._by_path.get(path)
        return node if node is not None and node.isValid() else None

    def reference(self, node):
        """Allocate a stable D-Bus reference for a queried interface."""
        if node is None or self.connection is None or not node.isValid():
            return NULL
        if node is self.root():
            path = ROOT_PATH
        else:
            path = self._by_node.get(node)
            if path is None:
                self._id += 1
                path = f"/org/a11y/atspi/accessible/{self._id}"
                self._by_node[node] = path
                self._by_path[path] = node
        return self.connection.unique_name, path

    def _forget(self, node):
        path = self._by_node.pop(node, None)
        if path is not None:
            self._by_path.pop(path, None)

    def _send(self, message, serial=None):
        connection = self.connection
        if connection is None:
            return
        if serial is None:
            serial = next(connection.outgoing_serial)
        data = message.serialise(serial=serial)
        if self._pending_bytes + len(data) > _MAX_PENDING_BYTES:
            self._failed("too much queued data")
            return
        self._pending.append(memoryview(data))
        self._pending_bytes += len(data)
        self._flush()

    def _flush(self):
        if self.connection is None:
            return
        socket = self.connection.sock
        try:
            while self._pending:
                data = self._pending[0]
                size = socket.send(data)
                if not size:
                    raise EOFError("socket closed")
                self._pending_bytes -= size
                if size == len(data):
                    self._pending.popleft()
                else:
                    self._pending[0] = data[size:]
        except BlockingIOError:
            pass
        except (OSError, EOFError) as error:
            self._failed(error)
            return
        self.writer.setEnabled(bool(self._pending))

    def _read(self):
        from kestrelui.core import QTimer

        try:
            # Limit the amount of traffic processed in a single GUI turn.
            for _ in range(64):
                if self.connection is None:
                    return
                try:
                    message = self.connection.receive(timeout=0)
                except (TimeoutError, BlockingIOError):
                    return
                self._receive(message)
            QTimer.singleShot(0, self._read)
        except (OSError, EOFError, ValueError, RuntimeError) as error:
            self._failed(error)

    def _receive(self, message):
        headers = message.header.fields
        if self._embed_serial is not None and headers.get(HeaderFields.reply_serial) == self._embed_serial:
            self._embed_serial = None
            self._startup_timer.stop()
            if message.header.message_type == MessageType.method_return:
                self.desktop, = message.body
                self.model._attach(self)
            else:
                self._failed(message.body)
            return
        if message.header.message_type != MessageType.method_call:
            return
        path = headers[HeaderFields.path]
        interface = headers.get(HeaderFields.interface, PREFIX + "Accessible")
        member = headers[HeaderFields.member]
        try:
            node = self.node(path)
            if node is None:
                reply = new_error(message, "org.freedesktop.DBus.Error.UnknownObject", "s", (path,))
            else:
                signature, body = self._queries.call(node, interface, member, message.body)
                reply = new_method_return(message, signature or None, body)
        except KeyError:
            reply = new_error(message, "org.freedesktop.DBus.Error.UnknownMethod", "s", (member,))
        except (TypeError, ValueError, IndexError, AttributeError, RuntimeError, OverflowError):
            self._log.debug("AT-SPI request failed: %s.%s", interface, member, exc_info=True)
            reply = new_error(message, "org.freedesktop.DBus.Error.InvalidArgs", "s", (member,))
        self._send(reply)

    def _signal(self, node, family, name, detail="", first=0, second=0, value=("i", 0)):
        bus, path = self.reference(node)
        if bus:
            address = DBusAddress(path, interface=PREFIX + "Event." + family)
            signal = new_signal(address, name, "siiva{sv}", (detail, first, second, value, {}))
            self._send(signal)

    def notify(self, event):
        """Translate model notifications into standard AT-SPI events."""
        node = event.accessibleInterface()
        if node is None or not node.isValid():
            return
        kind = event.type().name
        if kind == "StateChanged":
            values = state_values(node)
            for flag, enabled in event.changedStates().items():
                if enabled:
                    for state in STATE_NAMES.get(flag, ()):
                        self._signal(node, "Object", "StateChanged", state.replace(" ", "-"), int(values[state]))
        elif kind == "Focus":
            self._signal(node, "Focus", "Focus", first=1)
        elif kind in ("ObjectShow", "ObjectHide"):
            shown = kind == "ObjectShow"
            for flag in ("visible", "showing"):
                self._signal(node, "Object", "StateChanged", flag, int(shown))
            if node.object() is not None and callable(getattr(node.object(), "isWindow", None)) and node.object().isWindow():
                self._child_change(node, "add" if shown else "remove")
        elif kind in ("ObjectCreated", "ObjectDestroyed"):
            is_window = getattr(node.object(), "isWindow", lambda: False)()
            if kind == "ObjectDestroyed":
                self._signal(node, "Object", "StateChanged", "defunct", 1)
                if not is_window:
                    self._child_change(node, "remove")
                self._forget(node)
            elif not is_window:
                self._child_change(node, "add")
        elif kind in ("NameChanged", "DescriptionChanged", "ValueChanged"):
            property_name, field = {
                "NameChanged": ("accessible-name", self.model.Name),
                "DescriptionChanged": ("accessible-description", self.model.Description),
                "ValueChanged": ("accessible-value", self.model.Value),
            }[kind]
            vtype, value = "s", node.text(field)
            if kind == "ValueChanged" and node.valueInterface() is not None:
                vtype, value = "d", float(node.valueInterface().currentValue())
            self._signal(node, "Object", "PropertyChange", property_name, value=(vtype, value))
        elif kind in ("TextInserted", "TextRemoved", "TextUpdated"):
            position = event.changePosition()
            if kind != "TextInserted":
                text = event.textRemoved()
                self._signal(node, "Object", "TextChanged", "delete", position, len(text), ("s", text))
            if kind != "TextRemoved":
                text = event.textInserted()
                self._signal(node, "Object", "TextChanged", "insert", position, len(text), ("s", text))
        elif kind == "TextCaretMoved":
            self._signal(node, "Object", "TextCaretMoved", first=event.cursorPosition())
        elif kind == "TextSelectionChanged":
            self._signal(node, "Object", "TextSelectionChanged")
        elif kind.startswith("Selection"):
            self._signal(node, "Object", "SelectionChanged")
        elif kind in ("WindowActivate", "WindowDeactivate", "DialogStart", "DialogEnd"):
            member = {"WindowActivate": "Activate", "WindowDeactivate": "Deactivate",
                      "DialogStart": "Create", "DialogEnd": "Close"}[kind]
            self._signal(node, "Window", member)
        elif kind in ("PopupMenuStart", "PopupMenuEnd"):
            self._signal(node, "Object", "StateChanged", "showing", int(kind == "PopupMenuStart"))
        elif kind in ("ObjectReorder", "ParentChanged"):
            self._signal(node, "Object", "ChildrenChanged")
            if kind == "ObjectReorder" and node.tableInterface() is not None:
                self._signal(node, "Object", "ModelChanged")
        elif kind == "TableModelChanged":
            details = {"RowsInserted": ("RowInserted", event.firstRow(), event.lastRow()),
                       "RowsRemoved": ("RowDeleted", event.firstRow(), event.lastRow()),
                       "ColumnsInserted": ("ColumnInserted", event.firstColumn(), event.lastColumn()),
                       "ColumnsRemoved": ("ColumnDeleted", event.firstColumn(), event.lastColumn())}
            detail = details.get(event.modelChangeType().name)
            if detail is not None:
                member, first, last = detail
                self._signal(node, "Object", member, first=first, second=last - first + 1)
            self._signal(node, "Object", "ModelChanged")
            for exported in tuple(self._by_path.values()):
                if not exported.isValid():
                    self._forget(exported)

    def _child_change(self, node, action):
        parent = node.parent()
        if parent is not None:
            index = parent.indexOfChild(node)
            if index >= 0 or action == "remove" and node in self._by_node:
                self._signal(parent, "Object", "ChildrenChanged", action, index,
                             value=("(so)", self.reference(node)))
