"""Verify byte-exact output, import bindings and port command behavior."""

import codecs
import os
import stat

import pytest

from kestrelui._port_rewrite import rewrite
from kestrelui.port import main


# Each case is executed against several independent source-file encodings and
# newline styles. Expectations are literal source, including untouched trivia.
CASES = [
    ("import PyQt5.QtWidgets", "import kestrelui.QtWidgets, kestrelui as PyQt5"),
    ("import PyQt5.QtWidgets as W", "import kestrelui.QtWidgets as W"),
    ("import PyQt5", "import kestrelui as PyQt5"),
    ("import PyQt5 as Q", "import kestrelui as Q"),
    ("import qtpy.QtCore", "import kestrelui.QtCore, kestrelui as qtpy"),
    ("import qtpy.QtGui as G, os", "import kestrelui.QtGui as G, os"),
    ("import os, PyQt5.QtCore, qtpy.QtGui, sys",
     "import os, kestrelui.QtCore, kestrelui as PyQt5, kestrelui.QtGui, kestrelui as qtpy, sys"),
    ("import PyQt5.QtGui, PyQt5.QtCore",
     "import kestrelui.QtGui, kestrelui as PyQt5, kestrelui.QtCore"),
    ("import PyQt5.QtWidgets as W, PyQt5.QtCore, sys  # keep",
     "import kestrelui.QtWidgets as W, kestrelui.QtCore, kestrelui as PyQt5, sys  # keep"),
    ("import  os ,   sip  , sys", "import  os ,   kestrelui.sip as sip  , sys"),
    ("import sip as _sip", "import kestrelui.sip as _sip"),
    ("import PyQt5.sip as py_sip", "import kestrelui.sip as py_sip"),
    ("import PyQt5.sip", "import kestrelui.sip, kestrelui as PyQt5"),
    ("import PyQt5 \\\n .QtGui as G", "import kestrelui \\\n .QtGui as G"),
    ("import os, \\\n    PyQt5.QtWidgets",
     "import os, \\\n    kestrelui.QtWidgets, kestrelui as PyQt5"),
    ("from PyQt5 import QtCore, QtGui as G", "from kestrelui import QtCore, QtGui as G"),
    ("from PyQt5 import (\n    uic,  # Designer\n    sip,\n)",
     "from kestrelui import (\n    uic,  # Designer\n    sip,\n)"),
    ("from PyQt5 import sip as s", "from kestrelui import sip as s"),
    ("from PyQt5 import uic", "from kestrelui import uic"),
    ("from PyQt5.QtCore import (\n    QTimer, # Clock\n    QObject as O,\n)",
     "from kestrelui.QtCore import (\n    QTimer, # Clock\n    QObject as O,\n)"),
    ("from qtpy.QtWidgets import QWidget", "from kestrelui.QtWidgets import QWidget"),
    ("from qtpy import QtCore", "from kestrelui import QtCore"),
    ("from qtpy.QtTest import QTest", "from kestrelui.QtTest import QTest"),
    ("from PyQt5.Qt import Qt, QWidget", "from kestrelui.Qt import Qt, QWidget"),
    ("from PyQt5.Qt import *  # combined",
     "from kestrelui.QtCore import *; from kestrelui.QtGui import *; from kestrelui.QtWidgets import *; "
     "from kestrelui.QtPrintSupport import *; from kestrelui.QtSvg import *; from kestrelui.QtNetwork import *; from kestrelui.QtSql import *  # combined"),
    ("if True: from PyQt5.Qt import *; print(QWidget)",
     "if True: from kestrelui.QtCore import *; from kestrelui.QtGui import *; from kestrelui.QtWidgets import *; "
     "from kestrelui.QtPrintSupport import *; from kestrelui.QtSvg import *; from kestrelui.QtNetwork import *; from kestrelui.QtSql import *; print(QWidget)"),
    ("from PyQt5.\\\nQtCore import QTimer; from PyQt5.QtGui import QFont",
     "from kestrelui.\\\nQtCore import QTimer; from kestrelui.QtGui import QFont"),
    ('W = importlib.import_module("PyQt5.QtWidgets")',
     'W = importlib.import_module("kestrelui.QtWidgets")'),
    ("C = importlib.import_module(name = r'qtpy.QtCore')",
     "C = importlib.import_module(name = r'kestrelui.QtCore')"),
    ("S = importlib.import_module('sip')", "S = importlib.import_module('kestrelui.sip')"),
    ('C = importlib.import_module("PyQt5" ".QtCore")',
     'C = importlib.import_module("kestrelui" ".QtCore")'),
    ('C = importlib.import_module("PyQt" "5.QtCore")',
     """C = importlib.import_module('kestrelui.QtCore' "")"""),
    (r'C = importlib.import_module("PyQt\x35.QtCore")',
     "C = importlib.import_module('kestrelui.QtCore')"),
    ('é = 3; import PyQt5.QtWidgets as W # café', 'é = 3; import kestrelui.QtWidgets as W # café'),
    ('"from PyQt5 import QtCore"\n# from PyQt5.Qt import *',
     '"from PyQt5 import QtCore"\n# from PyQt5.Qt import *'),
    ('log("PyQt5.QtWidgets"); another.import_module("PyQt5.QtCore")',
     'log("PyQt5.QtWidgets"); another.import_module("PyQt5.QtCore")'),
    ('importlib.import_module("PyQt5." + module)', 'importlib.import_module("PyQt5." + module)'),
    ('importlib.import_module(f"PyQt5.{name}")', 'importlib.import_module(f"PyQt5.{name}")'),
    ('from .PyQt5 import QtCore; from ..qtpy import QtWidgets',
     'from .PyQt5 import QtCore; from ..qtpy import QtWidgets'),
    ('from vendor.PyQt5 import QWidget; import sip.utils',
     'from vendor.PyQt5 import QWidget; import sip.utils'),
    ('import kestrelui.QtCore as C; from kestrelui import sip', 'import kestrelui.QtCore as C; from kestrelui import sip'),
    ('from PyQt5.QtNetwork import QTcpSocket', 'from kestrelui.QtNetwork import QTcpSocket'),
]


@pytest.mark.parametrize("before,after", CASES, ids=[f"form-{n + 1}" for n in range(len(CASES))])
@pytest.mark.parametrize("codec,newline,cookie,bom,ending", [
    ("utf-8", "\n", "", b"", "\n"),
    ("utf-8", "\r\n", "# coding: utf-8\n", b"", "\n"),
    ("iso-8859-1", "\n", "# coding: latin-1\n", b"", ""),
    ("utf-8", "\n", "#!/usr/bin/env python\n# coding: utf-8\n", codecs.BOM_UTF8, ""),
    ("cp1252", "\r\n", "# coding: cp1252\n", b"", ""),
    ("utf-8", "\r", "", b"", "\n"),
], ids=["lf", "crlf", "latin1", "bom", "cp1252", "cr"])
def test_byte_exact_and_idempotent(before, after, codec, newline, cookie, bom, ending):
    original = bom + (cookie + before + ending).replace("\n", newline).encode(codec)
    expected = bom + (cookie + after + ending).replace("\n", newline).encode(codec)
    written, _, _ = rewrite(original, "source.py")
    assert written == expected
    assert rewrite(written, "source.py")[0] == expected


@pytest.mark.parametrize("imports,expression,expected", [
    ("import PyQt5.QtWidgets", "PyQt5.QtWidgets.QWidget.__name__", "QWidget"),
    ("import qtpy.QtCore as C", "C.QTimer.__name__", "QTimer"),
    ("import PyQt5.QtCore, qtpy.QtWidgets, io", "qtpy.QtWidgets.QWidget.__name__", "QWidget"),
    ("import PyQt5.QtCore, math as PyQt5", "PyQt5.__name__", "math"),
    ("import math as PyQt5, PyQt5.QtCore", "PyQt5.__name__", "kestrelui"),
    ("import sip", "sip.isdeleted.__name__", "isDeleted"),
    ("import PyQt5.sip", "PyQt5.sip.delete.__name__", "delete"),
    ("from PyQt5.Qt import *", "QPrinter.__name__", "QPrinter"),
    ("from PyQt5.Qt import *", "QSvgWidget.__name__", "QSvgWidget"),
    ("from PyQt5.Qt import *", "QTcpSocket.__name__", "QTcpSocket"),
    ("from PyQt5.Qt import *", "QWidget.__name__", "QWidget"),
    ("import importlib; C = importlib.import_module('PyQt5.QtCore')", "C.QTimer.__name__", "QTimer"),
])
def test_rewritten_bindings(imports, expression, expected):
    source = f"{imports}\nresult = {expression}".encode()
    namespace = {}
    exec(rewrite(source, "app.py")[0], namespace)
    assert namespace["result"] == expected


def test_cli_diff_exact_bytes_and_no_write(tmp_path, capsys):
    file = tmp_path / "sample.py"
    original = b"# coding: latin-1\r\nfrom PyQt5.QtCore import QObject  # caf\xe9\r\n"
    file.write_bytes(original)
    assert main(["--diff", str(file)]) == 0
    captured = capsys.readouterr()
    assert captured.out == (f"--- {file}\n+++ {file}\n@@ -1,2 +1,2 @@\n"
                            " # coding: latin-1\r\n"
                            "-from PyQt5.QtCore import QObject  # café\r\n"
                            "+from kestrelui.QtCore import QObject  # café\r\n")
    assert captured.err == "Unsupported names:\n  (none found)\n"
    assert file.read_bytes() == original


@pytest.mark.parametrize("name", ["module.py", "nested/module.py", ".ci/check.py", "nested/test.py"])
def test_cli_tree_check_write_check(name, tmp_path, capsys):
    file = tmp_path / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(b"from PyQt5.QtCore import Qt")
    file.chmod(0o751)
    assert main(["--check", str(tmp_path)]) == 1
    assert str(file) in capsys.readouterr().err
    assert file.read_bytes() == b"from PyQt5.QtCore import Qt"
    assert main(["--write", str(tmp_path)]) == 0
    assert file.read_bytes() == b"from kestrelui.QtCore import Qt"
    if os.name != "nt":
        assert stat.S_IMODE(file.stat().st_mode) == 0o751
    assert main(["--check", str(tmp_path)]) == 0
    assert not capsys.readouterr().out


@pytest.mark.parametrize("data,missing", [
    (b"from qtpy.QtGui import QOpenGLPaintDevice", "PyQt5.QtGui.QOpenGLPaintDevice"),
    (b"import PyQt5.QtNetwork; PyQt5.QtNetwork.QDnsLookup()", "PyQt5.QtNetwork.QDnsLookup"),
    (b"from PyQt5.Qt import *\nQOpenGLTimerQuery()", "PyQt5.Qt.QOpenGLTimerQuery"),
    (b"import sip\nsip.wrapinstance(0, type)", "PyQt5.sip.wrapinstance"),
    (b"C = importlib.import_module('PyQt5.QtCore')\nC.QProcessFake()", "PyQt5.QtCore.QProcessFake"),
    (b"W = importlib.import_module('PyQt5.QtWebEngineWidgets')", "PyQt5.QtWebEngineWidgets"),
    (b"from kestrelui.QtCore import QFakeClass", "PyQt5.QtCore.QFakeClass"),
])
def test_cli_reports_missing_from_rewritten_source(tmp_path, capsys, data, missing):
    file = tmp_path / "app.py"
    file.write_bytes(data)
    assert main(["--write", str(file)]) == 0
    assert f"  {missing}\n" in capsys.readouterr().err
    assert main(["--check", str(file)]) == 0
    assert f"  {missing}\n" in capsys.readouterr().err


@pytest.mark.parametrize("bad", [b"import (", b"def bad:", b"# coding: invalid-xyz\n", b"\xff"])
def test_cli_continues_after_bad_input(tmp_path, capsys, bad):
    (tmp_path / "broken.py").write_bytes(bad)
    good = tmp_path / "good.py"
    good.write_bytes(b"from PyQt5 import QtCore")
    assert main(["--write", str(tmp_path)]) == 2
    assert "broken.py" in capsys.readouterr().err
    assert good.read_bytes() == b"from kestrelui import QtCore"


def test_cli_diff_without_final_newline(tmp_path, capsys):
    file = tmp_path / "app.py"
    file.write_bytes(b"import sip")
    assert main(["--diff", str(file)]) == 0
    assert capsys.readouterr().out.splitlines()[3:] == [
        "-import sip", r"\ No newline at end of file",
        "+import kestrelui.sip as sip", r"\ No newline at end of file",
    ]


@pytest.mark.skipif(os.name == "nt", reason="symbolic links require Windows privileges")
def test_cli_preserves_symbolic_link(tmp_path):
    target = tmp_path / "original.py"
    target.write_bytes(b"import sip")
    link = tmp_path / "app.py"
    link.symlink_to(target)
    assert main(["--write", str(link)]) == 0
    assert link.is_symlink()
    assert target.read_bytes() == b"import kestrelui.sip as sip"


def test_cli_ignores_supported_kestrelui_extensions(tmp_path, capsys):
    app = tmp_path / "app.py"
    app.write_text("from kestrelui import __version__\nfrom kestrelui.compat import install\n"
                   "from kestrelui.test import QTest\nfrom kestrelui.widgets import QWidget\n")
    assert main(["--check", str(app)]) == 0
    assert capsys.readouterr().err == "Unsupported names:\n  (none found)\n"


def test_rewrite_copies_noncanonical_cp932_bytes():
    noncanonical = b"\x87\x90"
    assert noncanonical.decode("cp932").encode("cp932") != noncanonical
    before = b"# coding: cp932\r\nlabel = '" + noncanonical + b"'; import PyQt5.QtGui as G\r\n"
    after = b"# coding: cp932\r\nlabel = '" + noncanonical + b"'; import kestrelui.QtGui as G\r\n"
    assert rewrite(before, "app.py")[0] == after
