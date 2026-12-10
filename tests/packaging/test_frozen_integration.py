"""Opt-in builds using an isolated environment with a KestrelUI wheel."""

import os
from pathlib import Path
import subprocess

import numpy as np
import pytest
import skia

from kestrelui.bundlecheck import check_bundle


BUILD_PYTHON = os.environ.get("KESTRELUI_FREEZE_TEST_PYTHON")
pytestmark = [
    pytest.mark.freeze,
    pytest.mark.skipif(not BUILD_PYTHON, reason="Set KESTRELUI_FREEZE_TEST_PYTHON to a wheel build venv"),
]


@pytest.mark.parametrize("layout", ["onedir", "onefile"])
@pytest.mark.parametrize("mode", ["ported", "alias"])
def test_pyinstaller_renders(tmp_path, mode, layout):
    env = os.environ.copy()
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "PYTHONPATH", "XDG_SESSION_TYPE"):
        env.pop(name, None)
    env.update(KESTRELUI_PLATFORM="offscreen", SDL_VIDEODRIVER="offscreen")
    if mode == "ported":
        source = Path(__file__).resolve().parents[2] / "examples/pyqt5_style/todo.py"
        launcher = "PyInstaller"
    else:
        source = Path(__file__).with_name("apps") / "alias_app.py"
        launcher = "kestrelui.freeze"

    subprocess.run(
        [str(Path(BUILD_PYTHON).absolute()), "-m", launcher, str(source), f"--{layout}",
         "--name", "app", "--noconfirm"], cwd=tmp_path, env=env, check=True, timeout=180,
    )
    suffix = ".exe" if os.name == "nt" else ""
    output = tmp_path / "dist" / ("app" if layout == "onedir" else "app" + suffix)
    binary = output / ("app" + suffix) if layout == "onedir" else output
    report = check_bundle(output)
    assert report.ok, report.violations
    image = tmp_path / "capture.png"
    args = ["--capture", str(image)] if mode == "ported" else [str(image)]

    result = subprocess.run(
        [str(binary), *args], env=env, check=True, capture_output=True, text=True, timeout=30,
    )
    assert "Traceback" not in result.stderr
    if mode == "alias":
        assert result.stdout.strip() == "kestrelui.widgets.application"
    pixels = skia.Image.open(str(image)).toarray()
    assert np.unique(pixels.reshape(-1, 4), axis=0).shape[0] >= 20
    regions = [pixels[40:62, 15:160], pixels[96:120, 90:240]] if mode == "alias" else [pixels[12:39, 15:150]]
    for region in regions:
        assert np.count_nonzero(np.max(region[:, :, :3], axis=-1) < 120) >= 15


def test_frozen_qt6_aliases_render(tmp_path):
    env = {key: value for key, value in os.environ.items()
           if key not in {"DISPLAY", "WAYLAND_DISPLAY", "PYTHONPATH", "XDG_SESSION_TYPE"}}
    env.update(KESTRELUI_PLATFORM="offscreen", SDL_VIDEODRIVER="offscreen")
    source = Path(__file__).with_name("apps") / "qt6_alias_app.py"
    subprocess.run(
        [str(Path(BUILD_PYTHON).absolute()), "-m", "kestrelui.freeze", "--aliases", "PyQt6,PySide6",
         str(source), "--onedir", "--name", "qt6-app", "--noconfirm"],
        cwd=tmp_path, env=env, check=True, timeout=180,
    )
    bundle = tmp_path / "dist" / "qt6-app"
    binary = bundle / ("qt6-app.exe" if os.name == "nt" else "qt6-app")
    report = check_bundle(bundle)
    assert report.ok, report.violations
    target = tmp_path / "frame.png"
    result = subprocess.run([str(binary), str(target)], env=env, check=True, capture_output=True,
                            text=True, timeout=30)
    assert "Traceback" not in result.stderr
    assert result.stdout.strip() == "6.8.2 6.8.3"
    colors = skia.Image.open(str(target)).toarray()
    assert np.count_nonzero(colors[6:34, 10:150, :3].max(axis=-1) < 120) >= 25
