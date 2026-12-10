"""Run installed ecosystem examples in bounded, isolated offscreen processes."""

import argparse
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
import faulthandler
import json
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import traceback
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[2]
MATPLOTLIB_VERSION = "3.11.2"
MATPLOTLIB_QT = ("embedding_in_qt_sgskip.py", "mplcvd.py")
PYQTGRAPH_VERSION = "0.14.0"
PYQTGRAPH_UI = {"DateAxisItem_QtDesigner.py", "designerExample.py"}
# Runnable scripts outside the example launcher's catalog.
PYQTGRAPH_ADDITIONAL = {
    "ExampleApp.py", "infiniteline_performance.py", "multiplePlotSpeedTest.py",
    "multiprocess.py", "parallelize.py",
}
# These examples complete work without presenting a Qt widget.
HEADLESS = {"multiprocess.py", "parallelize.py"}
# This script pumps events during its operation and closes its last dialog
# before returning. Capture it while the operation is in progress.
TRANSIENT_WINDOWS = {"ProgressDialog.py"}


def _is_gl_example(path):
    return path.name.startswith("GL") or path.name == "VideoSpeedTest.py"


def install_alias():
    """Select the original QtPy with KestrelUI registered as its PyQt5 binding."""
    from kestrelui.compat import install

    os.environ.update(QT_API="pyqt5", PYQTGRAPH_QT_LIB="PyQt5")
    install(qtpy=False)


def _catalog_paths(mapping):
    for key, value in mapping.items():
        if key == "3D Graphics":
            continue
        if isinstance(value, Mapping):
            yield from _catalog_paths(value)
        else:
            yield value if isinstance(value, str) else value.filename


def pyqtgraph_examples():
    """Discover the catalog, including upstream test categories and extra demos."""
    install_alias()
    package = find_spec("pyqtgraph")
    base = Path(package.origin).parent / "examples"
    # Importing pyqtgraph.examples starts its launcher application. Read the
    # catalog module on its own so the parent test process can own its GUI.
    catalog = runpy.run_path(str(base / "utils.py"))
    paths = set(PYQTGRAPH_ADDITIONAL)
    for name in ("examples_", "others", "trivial", "skiptest"):
        paths.update(path for path in _catalog_paths(catalog[name]) if not path.startswith("GL"))
    prepared = []
    for name in sorted(paths):
        path = base / name
        if name in PYQTGRAPH_UI and not path.with_suffix(".ui").is_file():
            path = _pyqtgraph_designer(path)
        prepared.append(path)
    return prepared


def pyqtgraph_gl_examples():
    """Discover standalone 3D examples and the raw texture benchmark."""
    package = find_spec("pyqtgraph")
    base = Path(package.origin).parent / "examples"
    return [*sorted(base.glob("GL*.py")), base / "VideoSpeedTest.py"]


def _download(url, path):
    if not path.exists():
        with urlopen(url, timeout=20) as response:
            content = response.read()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def _pyqtgraph_designer(path):
    # The wheel contains these Python entry points without their UI assets.
    base = ROOT / "tmp" / "pyqtgraph-gallery" / PYQTGRAPH_VERSION
    target = base / path.name
    release = f"https://raw.githubusercontent.com/pyqtgraph/pyqtgraph/pyqtgraph-{PYQTGRAPH_VERSION}"
    ui = target.with_suffix(".ui")
    _download(f"{release}/pyqtgraph/examples/{ui.name}", ui)
    target.write_bytes(path.read_bytes())
    return target


def matplotlib_examples():
    """Fetch the release's Qt gallery scripts into untracked scratch storage."""
    base = ROOT / "tmp" / "matplotlib-gallery" / MATPLOTLIB_VERSION
    base.mkdir(parents=True, exist_ok=True)
    release = f"https://raw.githubusercontent.com/matplotlib/matplotlib/v{MATPLOTLIB_VERSION}"
    for name in MATPLOTLIB_QT:
        path = base / name
        _download(f"{release}/galleries/examples/user_interfaces/{name}", path)
        if name == "mplcvd.py":
            image = Path("images/eye.png")
            _download(f"{release}/galleries/examples/user_interfaces/{image.as_posix()}", base / image)
        yield path


def _run(path, frames, capture):
    install_alias()
    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication, QOpenGLWidget

    # pyplot's headless framework check needs an existing Qt application
    # when the example uses pyplot instead of constructing its own app.
    if path.name == "mplcvd.py":
        qt_app = QApplication([])

    errors = []

    def report(*exception):
        if not errors:
            errors.append("".join(traceback.format_exception(*exception)))
            if QApplication.instance() is not None:
                QApplication.quit()

    previous_hook = sys.excepthook
    sys.excepthook = report
    original_exec = QApplication.exec
    original_init = QApplication.__init__
    completed = 0
    visible = False
    transient = path.name in TRANSIENT_WINDOWS
    gl_example = _is_gl_example(path)
    if gl_example:
        from ._glchecks import check_frame, monitor_gl_paint

        monitor_gl_paint()

    def start_capture(app):
        timer = QTimer(app)
        timer.setInterval(16)

        def advance():
            nonlocal completed, visible
            windows = [widget for widget in app.topLevelWidgets()
                       if widget.isVisible() and not widget.size().isEmpty()]
            if transient and not windows:
                return
            completed += 1
            if completed < frames:
                return
            timer.stop()
            if windows:
                window = max(windows, key=lambda w: w.width() * w.height())
                image = window.grab()
                visible = not image.isNull()
                if capture and not image.save(str(capture)):
                    errors.append(f"Could not save {capture}")
                if gl_example:
                    previews = [window] if isinstance(window, QOpenGLWidget) else window.findChildren(QOpenGLWidget)
                    preview = next((widget for widget in previews if widget.isVisible() and widget.isValid()
                                    and not widget._gl_image.isNull()), None)
                    if preview is None:
                        errors.append("No visible OpenGL widget produced a framebuffer")
                    else:
                        # Use the readback from this grab for the texture benchmark,
                        # where the surrounding raster controls could satisfy a pixel check.
                        # In the GL views validate the composed frame, including raster text.
                        frame = preview._gl_image if path.name == "VideoSpeedTest.py" else image.toImage()
                        print(check_frame(path.stem, frame))
            if not transient:
                app.quit()

        timer.timeout.connect(advance)
        timer.start()
        return timer

    def init_with_capture(app, *args, **kwargs):
        original_init(app, *args, **kwargs)
        start_capture(app)

    def bounded_exec():
        app = QApplication.instance()
        app.setQuitOnLastWindowClosed(False)
        if path.name == "VideoSpeedTest.py":
            ui = sys.modules["__main__"].ui
            ui.rawGLRadio.setChecked(True)
        timer = start_capture(app)
        try:
            return original_exec()
        finally:
            timer.stop()

    QApplication.exec = QApplication.exec_ = staticmethod(bounded_exec)
    if transient:
        QApplication.__init__ = init_with_capture
    sys.argv[:] = [str(path)]
    sys.path.insert(0, str(path.parent))
    os.chdir(path.parent)
    namespace = {}
    try:
        namespace = runpy.run_path(str(path), run_name="__main__")
    except SystemExit as exc:
        if exc.code not in (None, 0):
            raise
    finally:
        sys.excepthook = previous_hook
        QApplication.__init__ = original_init
    app = QApplication.instance()
    if completed == 0 and app is not None and not transient and not errors:
        try:
            sys.excepthook = report
            bounded_exec()
        finally:
            sys.excepthook = previous_hook
    if errors:
        raise RuntimeError("\n".join(errors))
    if path.name not in HEADLESS and (not visible or completed < frames):
        raise RuntimeError(f"No renderable window after {completed} of {frames} timer ticks")
    # Keep modules that store all their widgets in globals alive through final capture.
    return namespace


def run_example(path, frames=4, capture=None, dpr=1, timeout=30):
    """Return the exit status and diagnostics for one unmodified example."""
    env = {key: value for key, value in os.environ.items()
           if key not in ("DISPLAY", "WAYLAND_DISPLAY")}
    env.update(SDL_VIDEODRIVER="offscreen", KESTRELUI_PLATFORM="offscreen",
               KESTRELUI_ANIMATIONS="0", OPENBLAS_NUM_THREADS="1", QT_SCALE_FACTOR=str(dpr),
               MPLBACKEND="QtAgg", MPLCONFIGDIR=str(ROOT / "tmp" / "eco-matplotlib"))
    gl_example = _is_gl_example(path)
    if sys.platform.startswith("linux") and gl_example:
        env.update(PYOPENGL_PLATFORM="egl", KESTRELUI_OPENGL="egl", LP_NUM_THREADS="2",
                   MESA_DEBUG="1")
    bootstrap = str(ROOT / "tools" / "ecosystem" / "bootstrap")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (bootstrap, env.get("PYTHONPATH"))))
    command = [sys.executable, "-u", "-m", "tools.ecosystem.examples", "--child",
               str(path.resolve()), "--frames", str(frames)]
    if capture:
        command.extend(["--capture", str(capture.resolve())])
    with subprocess.Popen(command, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, cwd=ROOT, env=env,
                          start_new_session=True) as process:
        try:
            output, _ = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            output, _ = process.communicate()
            return False, f"Timed out after {timeout} s\n{output}"
    if gl_example:
        from ._glchecks import GL_FAILURE

        if GL_FAILURE.search(output):
            return False, output
    return process.returncode == 0, output


def main():
    """Run a gallery or a single child process and save the measured results."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", nargs="?", choices=("pyqtgraph", "pyqtgraph-gl", "matplotlib"))
    parser.add_argument("--frames", type=int, default=4)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--child", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--gallery-dir", type=Path)
    parser.add_argument("--dpr", type=float, default=1.)
    args = parser.parse_args()
    if args.frames < 1 or args.jobs < 1:
        parser.error("frame and job counts must be positive")
    if args.child:
        faulthandler.dump_traceback_later(20)
        try:
            _run(args.child, args.frames, args.capture)
        finally:
            faulthandler.cancel_dump_traceback_later()
        return
    if args.suite is None or find_spec(args.suite.removesuffix("-gl")) is None:
        parser.error("select an installed ecosystem library")
    paths = {
        "pyqtgraph": pyqtgraph_examples, "pyqtgraph-gl": pyqtgraph_gl_examples, "matplotlib": matplotlib_examples,
    }[args.suite]()
    paths = list(paths)
    if args.gallery_dir:
        args.gallery_dir.mkdir(parents=True, exist_ok=True)

    def run(path):
        capture = args.gallery_dir / (path.stem + ".png") if args.gallery_dir else None
        return run_example(path, args.frames, capture=capture, dpr=args.dpr)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = dict(zip((path.name for path in paths), pool.map(run, paths)))
    for name, (passed, output) in results.items():
        print(f"{'PASS' if passed else 'FAIL'} {name}")
        if not passed and args.suite == "pyqtgraph-gl":
            print(output, end="" if output.endswith("\n") else "\n")
    if args.results:
        args.results.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    passed = sum(success for success, _ in results.values())
    print(f"{passed}/{len(results)} passed")
    return int(passed < (88 if args.suite == "pyqtgraph" else len(results)))


if __name__ == "__main__":
    sys.exit(main())
