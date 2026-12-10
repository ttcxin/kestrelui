"""Global test setup: never open real windows on the developer's desktop."""
import os

import pytest

os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)


@pytest.fixture
def perf_budget(pytestconfig):
    """Allow five times the normal budget under worker or host contention."""
    return 5 if hasattr(pytestconfig, "workerinput") or os.environ.get("KESTRELUI_PERF_TESTS") == "0" else 1
