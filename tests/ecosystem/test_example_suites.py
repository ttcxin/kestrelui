"""Run original gallery scripts in separate Qt processes."""

from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec

import pytest

from tools.ecosystem.examples import matplotlib_examples, pyqtgraph_examples, pyqtgraph_gl_examples, run_example


def test_matplotlib_qt_gallery(library):
    library("matplotlib")
    for path in matplotlib_examples():
        passed, output = run_example(path)
        assert passed, f"{path.name}\n{output}"


def test_pyqtgraph_example_suite(library):
    library("pyqtgraph")
    paths = pyqtgraph_examples()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(zip((path.name for path in paths), pool.map(run_example, paths)))
    failures = {name: output for name, (passed, output) in results.items() if not passed}
    diagnostics = "\n\n".join(f"{name}\n{output}" for name, output in failures.items())
    excluded = {"MultiDataPlot.py": "row_stack", "hdf5.py": "h5py"}
    assert len(paths) == 93
    assert failures.keys() <= excluded.keys(), diagnostics
    assert all(excluded[name] in output for name, output in failures.items()), diagnostics



def test_pyqtgraph_opengl_example_suite(library):
    library("pyqtgraph")
    if find_spec("OpenGL") is None:
        pytest.skip("PyOpenGL is absent from the isolated ecosystem environment")
    paths = pyqtgraph_gl_examples()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(zip((path.name for path in paths), pool.map(run_example, paths)))
    diagnostics = "\n\n".join(f"{name}\n{output}" for name, (passed, output) in results.items() if not passed)
    assert sum(passed for passed, _ in results.values()) * 5 >= len(paths) * 4, diagnostics
    assert results["VideoSpeedTest.py"][0], diagnostics
