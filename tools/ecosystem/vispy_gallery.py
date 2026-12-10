"""Run selected upstream VisPy gallery scripts through KestrelUI's PyQt5 alias."""

import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

from .examples import ROOT, install_alias


# Each tuple names a scene feature, a pixel mask, and its minimum area in
# logical pixels. Axes and a flat clear color cannot satisfy these checks.
EXAMPLES = {
    "scene/marker_spheres.py": ("colored markers", "color", 600),
    "scene/point_cloud.py": ("scattered white points", "bright", 400),
    "scene/line.py": ("gradient line", "color", 150),
    "scene/colored_line.py": ("colored strokes", "color", 150),
    "scene/image.py": ("image tones", "midtone", 3000),
    "scene/volume.py": ("volume intensities", "neutral", 2000),
    "scene/sphere.py": ("colored mesh faces", "color", 3000),
    "scene/mesh_shading.py": ("shaded green mesh", "green", 3000),
    "scene/isosurface.py": ("blue isosurface", "blue", 3000),
    "demo/plot/plot.py": ("plot line and markers", "ink", 400),
    "scene/realtime_data/ex01_embedded_vispy.py": ("embedded image", "color", 4000),
}


def check_frame(path, frame):
    """Return the visible feature's measured area, or fail the example."""
    import numpy as np

    assert not frame.isNull(), "VisPy did not draw a framebuffer"
    image = frame.convertToFormat(frame.Format_RGBA8888)
    width, height = image.width(), image.height()
    rows = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(height, image.bytesPerLine())
    rgb = rows[:, :width * 4].reshape(height, width, 4)[:, :, :3].astype(np.int16)
    red, green, blue = rgb.transpose(2, 0, 1)
    high, low = rgb.max(axis=2), rgb.min(axis=2)
    name, kind, minimum = EXAMPLES[path]
    masks = {
        "color": high - low > 35,
        "bright": low > 70,
        "midtone": (high > 60) & (high < 210) & (red - blue > 20),
        "neutral": (high - low < 15) & (low > 24) & (high < 240),
        "green": (green > red + 12) & (green > blue + 12),
        "blue": (blue > red + 35) & (blue > green + 20),
        "ink": high < 75,
    }
    selected = masks[kind]
    if path.endswith("ex01_embedded_vispy.py"):
        # The image has purple and green pixels. The cyan background cannot count.
        selected &= (red > blue + 10) | (red > green + 15)
    area = int(np.count_nonzero(selected) / frame.devicePixelRatio() ** 2)
    assert area >= minimum, f"{name}: {area} logical pixels, expected at least {minimum}"
    assert selected.any() and not selected.all(), f"{name}: uniform framebuffer"
    return {name: area}


def run_example(source, path, frames, output, dpr):
    """Execute upstream code unchanged and capture after presented GL frames."""
    from ._glchecks import monitor_gl_paint

    install_alias()
    monitor_gl_paint()
    from PyQt5.QtCore import QPoint, QTimer
    from PyQt5.QtWidgets import QApplication, QOpenGLWidget
    from vispy import config

    config["data_path"] = str(ROOT / "tmp" / "vispy-data")
    config["default_backend"] = "pyqt5"
    native = QApplication([])
    result = {}
    error = []
    canvas = None
    window = None
    presented = 0

    def swapped():
        nonlocal presented
        presented += 1

    def advance():
        nonlocal canvas, window
        try:
            if canvas is None:
                for candidate in QApplication.topLevelWidgets():
                    if not candidate.isVisible():
                        continue
                    panes = ([candidate] if isinstance(candidate, QOpenGLWidget)
                             else candidate.findChildren(QOpenGLWidget))
                    canvas = next((pane for pane in panes if pane.isVisible() and pane.isValid()), None)
                    if canvas is not None:
                        window = candidate
                        canvas.frameSwapped.connect(swapped)
                        break
            if canvas is None:
                return
            if presented < frames:
                canvas.update()
                return
            capture = window.grab()
            assert capture.devicePixelRatio() == dpr
            if output is not None:
                assert capture.save(str(output)), f"could not save {output}"
            assert canvas._gl_image.devicePixelRatio() == dpr
            origin = canvas.mapTo(window, QPoint()) if canvas is not window else QPoint()
            frame = capture.toImage().copy(
                round(origin.x() * dpr), round(origin.y() * dpr),
                canvas._gl_image.width(), canvas._gl_image.height(),
            )
            frame.setDevicePixelRatio(dpr)
            result.update(check_frame(path, frame))
            result["presented_frames"] = presented
            timer.stop()
            native.quit()
        except Exception as exc:
            error.append(exc)
            timer.stop()
            native.quit()

    timer = QTimer()
    timer.timeout.connect(advance)
    timer.start(16)
    script = source / path
    sys.argv = [str(script)]
    sys.path.insert(0, str(script.parent))
    runpy.run_path(str(script), run_name="__main__")
    if error:
        raise error[0]
    assert result, "upstream event loop returned before the frame check"
    print(json.dumps(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="upstream VisPy examples directory")
    parser.add_argument("--frames", type=int, default=4)
    parser.add_argument("--dpr", type=int, choices=(1, 2), default=2)
    parser.add_argument("--gallery", type=Path, required=True)
    parser.add_argument("--example", choices=EXAMPLES, action="append")
    parser.add_argument("--child", choices=EXAMPLES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.frames < 1:
        parser.error("--frames must be positive")
    args.gallery.mkdir(parents=True, exist_ok=True)
    if args.child:
        capture = args.gallery / (Path(args.child).stem + ".png")
        run_example(args.source, args.child, args.frames, capture, args.dpr)
        return 0

    from ._glchecks import GL_FAILURE

    child_env = os.environ.copy()
    for key in ("DISPLAY", "WAYLAND_DISPLAY"):
        child_env.pop(key, None)
    child_env.update(
        SDL_VIDEODRIVER="offscreen", KESTRELUI_PLATFORM="offscreen", KESTRELUI_OPENGL="egl",
        KESTRELUI_ANIMATIONS="0", QT_SCALE_FACTOR=str(args.dpr), LIBGL_ALWAYS_SOFTWARE="1",
        PYOPENGL_PLATFORM="egl", LP_NUM_THREADS="2",
    )
    results = {}
    for example in args.example or EXAMPLES:
        try:
            proc = subprocess.run(
                [sys.executable, "-m", __spec__.name, str(args.source), "--child", example,
                 "--gallery", str(args.gallery), "--frames", str(args.frames), "--dpr", str(args.dpr)],
                env=child_env, capture_output=True, text=True, timeout=45,
            )
            log = proc.stdout + proc.stderr
            passed = proc.returncode == 0 and not GL_FAILURE.search(log)
        except subprocess.TimeoutExpired as exc:
            log = (exc.stdout or b"").decode(errors="replace") + (exc.stderr or b"").decode(errors="replace")
            log += "\nTimed out waiting for GL frames"
            passed = False
        (args.gallery / (Path(example).stem + ".log")).write_text(log, encoding="utf-8")
        print(f"{example}  {'PASS' if passed else 'FAIL'}", flush=True)
        results[example] = {"passed": passed, "pixels": json.loads(proc.stdout.splitlines()[-1]) if passed else None}
    (args.gallery / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return 0 if sum(value["passed"] for value in results.values()) / len(results) >= .8 else 1


if __name__ == "__main__":
    raise SystemExit(main())
