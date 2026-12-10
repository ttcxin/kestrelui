"""Exercise the AST scanner on representative PyQt5 source files."""

import os
import subprocess
import sys

import pytest

from kestrelui.port import main


@pytest.mark.parametrize("source,expected", [
    ("from PyQt5.QtCore import QTimer, QUrl as URL, QCborStreamReader as Cbor", set()),
    ("from PyQt5 import QtGui as G; G.QMovie(); G.QIcon()", set()),
    ("import PyQt5.QtWidgets as W; W.QCalendarWidget(); W.QWidget()", set()),
    ("import PyQt5.QtWidgets as W; W.QScroller(); W.QWidget()", set()),
    ("import PyQt5.QtCore; PyQt5.QtCore.QTime()", set()),
    ("import PyQt5 as qt; qt.QtWidgets.QGraphicsTransform()", set()),
    ("from PyQt5.QtNetwork import QTcpSocket", set()),
    ("from PyQt5.QtNetwork import QDnsLookup", {"PyQt5.QtNetwork.QDnsLookup"}),
    ("from PyQt5 import sip; sip.isdeleted(None)", set()),
    ("from PyQt5 import sip; sip.wrapinstance(0, type)", {"PyQt5.sip.wrapinstance"}),
    ("from PyQt5.QtGui import QAction", {"PyQt5.QtGui.QAction"}),
    ("from PyQt5.QtWidgets import QAction", set()),
    ("import os, PyQt5.QtGui as G; G.QMovie(); G.QPicture()", set()),
    ("from PyQt5.QtCore import Qt; Qt.AlignLeft", set()),
    ("from PyQt5.QtCore import QTimer as Timer; Timer.singleShot(1, None)", set()),
    ("from somewhere.PyQt5 import QUrl; print('from PyQt5 import QtCore')", set()),
    ("from PyQt5.QtCore import QCborStreamWriter; from PyQt5.QtCore import QCborStreamWriter", set()),
    ("import PyQt5.QtGui as G; G.QOpenGLShader(); G.QPicture()", set()),
    ("from PyQt5.QtGui import QOpenGLContext; from PyQt5.QtGui import QOpenGLContext",
     set()),
    ("from PyQt5.QtWidgets import *; QCalendarWidget(); QWidget()", set()),
    ("from PyQt5.QtWidgets import *; QScroller(); QWidget()", set()),
    ("from PyQt5.QtWidgets import *; QCustomWidget = QWidget; QCustomWidget()", set()),
])
def test_unsupported_names(source, expected, tmp_path, capsys):
    path = tmp_path / "sample.py"
    path.write_text(source, encoding="utf-8")
    assert main([str(path)]) == 0
    output = capsys.readouterr().out
    names = output.split("Unsupported names:\n")[1].splitlines()
    assert {line.strip() for line in names if line.strip() != "(none found)"} == expected


def test_cli_scans_nested_files_without_running_them(tmp_path):
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "alpha.py").write_text(
        "from PyQt5.QtWidgets import (\n    QApplication,\n    QCalendarWidget,\n    QScroller,\n    QWebEngineView,\n)\n"
        "raise RuntimeError('never run this')\n", encoding="utf-8",
    )
    (tmp_path / "beta.py").write_bytes(
        b"# coding: latin-1\nfrom PyQt5 import QtCore\nQtCore.QUrl('caf\xe9')\n"
    )
    result = subprocess.run(
        [sys.executable, "-m", "kestrelui.port", str(tmp_path)],
        capture_output=True, text=True, timeout=10, env=os.environ,
    )
    assert result.returncode == 0, result.stderr
    assert "from kestrelui.QtWidgets import QApplication, QCalendarWidget, QScroller, QWebEngineView" in result.stdout
    assert "from kestrelui import QtCore" in result.stdout
    assert result.stdout.split("Unsupported names:\n")[1].splitlines() == [
        "  PyQt5.QtWidgets.QWebEngineView",
    ]


def test_scan_reports_syntax_errors_and_still_scans_other_files(tmp_path, capsys):
    (tmp_path / "bad.py").write_text("!?", encoding="utf-8")
    (tmp_path / "ok.py").write_text("from PyQt5.QtCore import QTimer", encoding="utf-8")
    assert main([str(tmp_path)]) == 1
    result = capsys.readouterr()
    assert "bad.py" in result.err and "from kestrelui.QtCore import QTimer" in result.out


def test_star_import_requests_explicit_imports(tmp_path, capsys):
    path = tmp_path / "star.py"
    path.write_text("from PyQt5.QtWidgets import *\n", encoding="utf-8")
    assert main([str(path)]) == 0
    assert "use explicit imports" in capsys.readouterr().out
