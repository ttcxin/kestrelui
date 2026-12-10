"""End-to-end test with a real private D-Bus session and AT-SPI registry."""

import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


def test_atspi_registry_walk_actions_text_and_signals(tmp_path):
    launcher = shutil.which("dbus-run-session")
    if launcher is None:
        pytest.skip("dbus-run-session is required for the private AT-SPI bus")
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o700)
    env = dict(os.environ, XDG_RUNTIME_DIR=str(runtime), KESTRELUI_PLATFORM="offscreen")
    env.pop("AT_SPI_BUS_ADDRESS", None)
    helper = Path(__file__).with_name("atspi_session.py")
    result = subprocess.run([launcher, "--", sys.executable, str(helper)], env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
    assert result.returncode == 0, result.stdout
