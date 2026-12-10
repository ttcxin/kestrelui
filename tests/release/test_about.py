"""Exercise release diagnostics through the package, CLI, and live application."""

from importlib import metadata
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace

import pytest

import kestrelui
from kestrelui import _diagnostics
from kestrelui.QtCore import PYQT_VERSION, PYQT_VERSION_STR, QLibraryInfo
from kestrelui.platform.base import ScreenInfo
from kestrelui.test import offscreen


ROOT = Path(__file__).resolve().parents[2]
RC2 = "0.1.0rc2"


def report_fields(output):
    return dict(line.split(": ", 1) for line in output.splitlines())


@pytest.fixture(scope="module")
def cli_report():
    env = {
        **os.environ, "KESTRELUI_PLATFORM": "offscreen", "KESTRELUI_ACCESSIBILITY": "0",
        "PYTHONPATH": str(ROOT / "src"),
    }
    result = subprocess.run([sys.executable, "-m", "kestrelui"], cwd=ROOT,
                            env=env, check=True, capture_output=True, text=True, timeout=20)
    return report_fields(result.stdout)


@pytest.mark.parametrize("label,expected", [
    ("KestrelUI", re.escape(RC2)),
    ("Python", r"\d+\.\d+\.\d+.*"),
    ("Platform", r"\S.*"),
    ("SDL2 library path", r"\S.*"),
    ("SDL2 version", r"2\.\d+\.\d+"),
    ("Skia", r"\d+\.\d+.*"),
    ("HarfBuzz", r"\d+\.\d+\.\d+ \(uharfbuzz .+\)"),
    ("NumPy", r"\d+\.\d+.*"),
    ("Platform backend", "offscreen"),
    ("Primary screen DPR", "offscreen"),
    ("Accessibility bridge", r"disabled \(KESTRELUI_ACCESSIBILITY=0\)"),
    ("Licence audit", r"NumPy-bundled libgfortran accepted \(owner decision 2026-12-09, Option A\)"),
])
def test_cli_field(cli_report, label, expected):
    assert re.fullmatch(expected, cli_report[label])


def test_about_prints_same_block_as_cli(cli_report, monkeypatch, capsys):
    monkeypatch.setenv("KESTRELUI_PLATFORM", "offscreen")
    monkeypatch.setenv("KESTRELUI_ACCESSIBILITY", "0")
    assert kestrelui.about() is None
    assert report_fields(capsys.readouterr().out) == cli_report


def test_reports_loaded_dependency_versions(cli_report):
    assert cli_report["Skia"] == metadata.version("skia-python")
    assert cli_report["NumPy"] == metadata.version("numpy")


def test_pyqt_version_mapping():
    assert PYQT_VERSION_STR == kestrelui.__version__ == RC2
    assert PYQT_VERSION == 0x000100
    assert QLibraryInfo.version().toString() == "0.1.0"


@pytest.mark.parametrize("source", [
    "README.md", "CHANGELOG.md", "docs/API_COVERAGE.md", "docs/MIGRATING_FROM_PYQT5.md",
])
def test_release_document_advertises_candidate(source):
    assert RC2 in (ROOT / source).read_text(encoding="utf-8")


def test_about_reuses_active_application(monkeypatch, capsys):
    monkeypatch.setenv("KESTRELUI_PLATFORM", "offscreen")
    monkeypatch.setenv("KESTRELUI_ACCESSIBILITY", "0")
    with offscreen() as app:
        # An injected platform takes precedence over the environment.
        app._platform.name = "injected"
        app._platform._screens = [ScreenInfo((0, 0, 100, 100), (0, 0, 100, 100), 1.75, 60, "Primary")]
        kestrelui.about()
        fields = report_fields(capsys.readouterr().out)
        assert fields["Platform backend"] == "injected"
        assert fields["Primary screen DPR"] == "1.75"
        assert app.instance() is app


def test_no_sdl_library_still_reports_offscreen(monkeypatch, capsys):
    from kestrelui.platform.sdl2 import _lib

    def unavailable():
        raise RuntimeError("SDL missing")

    monkeypatch.setattr(_lib, "load_sdl", unavailable)
    monkeypatch.setenv("KESTRELUI_PLATFORM", "offscreen")
    kestrelui.about()
    fields = report_fields(capsys.readouterr().out)
    assert fields["SDL2 library path"] == "unavailable (SDL missing)"
    assert fields["SDL2 version"] == "unavailable"
    assert fields["Primary screen DPR"] == "offscreen"


def test_default_sdl_probe_leaves_backend_available(monkeypatch, capsys):
    from kestrelui.platform import createPlatform

    monkeypatch.delenv("KESTRELUI_PLATFORM", raising=False)
    kestrelui.about()
    fields = report_fields(capsys.readouterr().out)
    assert fields["Platform backend"] == "sdl2"
    assert float(fields["Primary screen DPR"]) > 0
    backend = createPlatform()
    try:
        assert backend.screens()
    finally:
        backend.shutdown()


@pytest.mark.parametrize("platform,configured,available,app,status", [
    ("linux", "0", True, None, "disabled (KESTRELUI_ACCESSIBILITY=0)"),
    ("win32", None, True, None, "unavailable on this platform"),
    ("darwin", None, True, None, "unavailable on this platform"),
    ("linux", None, False, None, "unavailable (install kestrelui[a11y] for AT-SPI2)"),
    ("linux", None, True, None, "inactive (AT-SPI2 available, no GUI application)"),
    ("linux", None, True, SimpleNamespace(), "inactive (AT-SPI2 did not connect)"),
    ("linux", None, True, SimpleNamespace(_accessibility_bridge=object()), "active (AT-SPI2)"),
])
def test_accessibility_status(monkeypatch, platform, configured, available, app, status):
    monkeypatch.setattr(_diagnostics, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(_diagnostics.util, "find_spec", lambda _: object() if available else None)
    if configured is None:
        monkeypatch.delenv("KESTRELUI_ACCESSIBILITY", raising=False)
    else:
        monkeypatch.setenv("KESTRELUI_ACCESSIBILITY", configured)
    assert _diagnostics._accessibility_status(app) == status


def test_explicit_sdl_path_is_reported(monkeypatch, cli_report, capsys):
    path = Path(cli_report["SDL2 library path"])
    assert path.is_file()
    monkeypatch.setenv("KESTRELUI_SDL2_LIBRARY", str(path))
    monkeypatch.setenv("KESTRELUI_PLATFORM", "offscreen")
    kestrelui.about()
    assert Path(report_fields(capsys.readouterr().out)["SDL2 library path"]).samefile(path)
