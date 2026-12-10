"""Exercise the rich console with a real in-process IPython kernel."""

from examples.ecosystem_console import COMMANDS, console_session, run_commands, wait_until
from kestrelui.core import Qt
from kestrelui.test import QTest, offscreen


def test_rich_console(library, monkeypatch, tmp_path):
    library("qtconsole")
    monkeypatch.setenv("IPYTHONDIR", str(tmp_path))
    with offscreen(2) as app, console_session() as console:
        run_commands(console)
        control = console._control
        assert "Traceback (most recent call last)" in control.toPlainText()
        error, printing = COMMANDS[2][0], COMMANDS[1][0]
        for key, expected in ((Qt.Key_Up, error), (Qt.Key_Up, printing),
                              (Qt.Key_Down, error), (Qt.Key_Down, "")):
            QTest.keyClick(control, key)
            assert console.input_buffer == expected

        QTest.keyClicks(control, "str.is")
        QTest.keyClick(control, Qt.Key_Tab)
        popup = console._completion_widget
        wait_until(popup.isVisible, "the completion list")
        assert popup.count() > 1
        assert app.focusWidget() is control
        assert {"isalnum", "isalpha"} <= {popup.item(i).text() for i in range(popup.count())}
        QTest.keyClick(popup, Qt.Key_Down)
        choice = popup.currentItem().data(Qt.UserRole)
        QTest.keyClick(popup, Qt.Key_Return)
        assert console.input_buffer == f"str.{choice}"
        assert not popup.isVisible()
