"""Check that an unmodified PyQt5-style network script runs via the alias."""

import subprocess
import sys


def test_run_pyqt5_style_script(tmp_path):
    script = tmp_path / "fetch.py"
    script.write_text(
        "from PyQt5.QtCore import QCoreApplication, QTimer, QUrl\n"
        "from PyQt5.QtNetwork import QNetworkAccessManager, QNetworkRequest\n"
        "app = QCoreApplication([])\n"
        "manager = QNetworkAccessManager()\n"
        "reply = manager.get(QNetworkRequest(QUrl('data:,alias%20fetch')))\n"
        "reply.finished.connect(app.quit)\n"
        "QTimer.singleShot(1500, lambda: app.exit(1))\n"
        "assert app.exec_() == 0\n"
        "assert bytes(reply.readAll()) == b'alias fetch'\n"
        "print('alias fetch')\n",
        encoding="utf-8",
    )
    process = subprocess.run([sys.executable, "-m", "kestrelui.run", str(script)], capture_output=True,
                             text=True, timeout=10, check=True)
    assert process.stdout.strip() == "alias fetch"
