"""Run the AT-SPI test client and application in different processes."""

import os
import subprocess
import sys
import time

from jeepney import DBusAddress, MatchRule, new_method_call
from jeepney.bus_messages import message_bus
from jeepney.io.blocking import open_dbus_connection
from jeepney.wrappers import unwrap_msg


PREFIX = "org.a11y.atspi."
ROOT = "/org/a11y/atspi/accessible/root"
REGISTRY = "org.a11y.atspi.Registry"


def application():
    from kestrelui.core import QThread, QTimer
    from kestrelui.widgets import (
        QApplication, QCheckBox, QLineEdit, QPushButton, QSlider, QTableWidget,
        QTableWidgetItem, QVBoxLayout, QWidget,
    )

    app = QApplication(["kestrel-accessible-test"])
    window = QWidget()
    window.setWindowTitle("Accessible window")
    form = QVBoxLayout(window)
    press = QPushButton("Act")
    toggle = QCheckBox("Checked result")
    edit = QLineEdit("hello 世界")
    edit.setAccessibleName("Text field")
    edit.setCursorPosition(3)
    form.addWidget(press)
    form.addWidget(edit)
    form.addWidget(toggle)
    table = QTableWidget(2, 2)
    table.setAccessibleName("Results")
    table.setHorizontalHeaderLabels(["Name", "Value"])
    table.setItem(0, 0, QTableWidgetItem("First"))
    table.setItem(0, 1, QTableWidgetItem("Second"))
    form.addWidget(table)
    slider = QSlider()
    slider.setAccessibleName("Level")
    form.addWidget(slider)

    def clicked():
        assert QThread.currentThread() is app.thread()
        toggle.setChecked(True)
        edit.setFocus()
        press.setAccessibleDescription("Action ran")

    press.clicked.connect(clicked)
    window.show()
    QTimer.singleShot(12000, app.quit)
    return app.exec()


def call(conn, target, iface, method, signature=None, args=()):
    address = DBusAddress(target[1], target[0], iface)
    message = new_method_call(address, method, signature, args)
    return unwrap_msg(conn.send_and_get_reply(message, timeout=3))


def client():
    with open_dbus_connection("SESSION") as session:
        bus, = call(session, ("org.a11y.Bus", "/org/a11y/bus"), "org.a11y.Bus", "GetAddress")
    env = dict(os.environ, KESTRELUI_ACCESSIBILITY="1", AT_SPI_BUS_ADDRESS=bus)
    with subprocess.Popen([sys.executable, __file__, "--app"], env=env) as child, open_dbus_connection(bus) as conn:
        try:
            def get(target, iface, name):
                (signature, value), = call(conn, target, "org.freedesktop.DBus.Properties", "Get",
                                            "ss", (PREFIX + iface, name))
                return value

            def children(target):
                return call(conn, target, PREFIX + "Accessible", "GetChildren")[0]

            desktop = REGISTRY, ROOT
            deadline = time.monotonic() + 7
            while time.monotonic() < deadline:
                roots = children(desktop)
                if roots:
                    root = roots[0]
                    windows = children(root)
                    if windows:
                        break
                time.sleep(0.02)
            else:
                raise AssertionError("Application did not embed in the AT-SPI registry")
            assert get(root, "Application", "ToolkitName") == "KestrelUI"
            window, = windows
            assert get(window, "Accessible", "Name") == "Accessible window"
            nodes = {get(node, "Accessible", "Name"): node for node in children(window)}
            press, edit, toggle = (nodes[name] for name in ("Act", "Text field", "Checked result"))
            assert call(conn, press, PREFIX + "Accessible", "GetRoleName") == ("push button",)
            assert call(conn, press, PREFIX + "Accessible", "GetRole") == (43,)
            low, high = call(conn, press, PREFIX + "Accessible", "GetState")[0]
            assert all((low | high << 32) & 1 << state for state in (8, 11, 24, 25, 30))
            assert call(conn, edit, PREFIX + "Text", "GetText", "ii", (0, -1)) == ("hello 世界",)
            assert get(edit, "Text", "CaretOffset") == 3
            assert call(conn, edit, PREFIX + "Text", "GetStringAtOffset", "iu", (1, 1)) == ("hello", 0, 5)
            assert call(conn, press, PREFIX + "Action", "GetName", "i", (0,)) == ("press",)
            assert call(conn, press, PREFIX + "Component", "GetExtents", "u", (0,))[0][2] > 0

            rules = [MatchRule(type="signal", interface=PREFIX + "Event." + kind, member=member)
                     for kind, member in (("Focus", "Focus"), ("Object", "StateChanged"))]
            with conn.filter(rules[0], bufsize=16) as focus, conn.filter(rules[1], bufsize=32) as states:
                for rule in rules:
                    unwrap_msg(conn.send_and_get_reply(message_bus.AddMatch(rule), timeout=3))
                assert call(conn, press, PREFIX + "Action", "DoAction", "i", (0,)) == (True,)
                assert get(press, "Accessible", "Description") == "Action ran"
                assert conn.recv_until_filtered(focus, timeout=3).body[1] == 1
                assert any(message.body[:3] == ("checked", 1, 0) for message in states)
            assert call(conn, edit, PREFIX + "EditableText", "InsertText", "isi", (5, "!", 1)) == (True,)
            assert call(conn, edit, PREFIX + "Text", "GetText", "ii", (0, -1)) == ("hello! 世界",)
            assert call(conn, toggle, PREFIX + "Accessible", "GetState")[0][0] & (1 << 4)
            slider = nodes["Level"]
            call(conn, slider, "org.freedesktop.DBus.Properties", "Set", "ssv",
                 (PREFIX + "Value", "CurrentValue", ("d", 27.0)))
            assert get(slider, "Value", "CurrentValue") == 27.0
            table = nodes["Results"]
            assert get(table, "Table", "NRows") == 2 and get(table, "Table", "NColumns") == 2
            cell, = call(conn, table, PREFIX + "Table", "GetAccessibleAt", "ii", (0, 1))
            assert get(cell, "Accessible", "Name") == "Second"
            assert get(cell, "TableCell", "Position") == (0, 1)
            assert get(cell, "TableCell", "Table") == table
            header, = call(conn, cell, PREFIX + "TableCell", "GetColumnHeaderCells")
            assert get(header[0], "Accessible", "Name") == "Value"
            index, = call(conn, cell, PREFIX + "Accessible", "GetIndexInParent")
            assert call(conn, table, PREFIX + "Selection", "SelectChild", "i", (index,)) == (True,)
            assert get(table, "Selection", "NSelectedChildren") == 1
            assert call(conn, table, PREFIX + "Selection", "GetSelectedChild", "i", (0,)) == (cell,)
        finally:
            child.terminate()
            child.wait(timeout=3)


if __name__ == "__main__":
    if "--app" in sys.argv:
        raise SystemExit(application())
    client()
