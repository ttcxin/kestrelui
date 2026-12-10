"""Verify the PyQt5 import alias with an actual painted SQLite table."""

from pathlib import Path
import subprocess
import sys

from kestrelui.QtGui import QImage


def test_runtime_alias_renders_sql_rows(tmp_path):
    output = tmp_path / "alias.png"
    result = subprocess.run(
        [sys.executable, "-m", "kestrelui.run", str(Path(__file__).with_name("alias_example.py")), str(output)],
        text=True, capture_output=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert "Traceback" not in result.stderr and "GL error" not in result.stderr
    image = QImage(str(output))
    assert (image.width(), image.height()) == (420, 200)
