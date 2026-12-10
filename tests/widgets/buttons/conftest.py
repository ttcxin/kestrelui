"""Shared headless fixtures for button and label coverage."""

from dataclasses import dataclass

import pytest

from kestrelui.test import offscreen
from kestrelui.widgets import QWidget


@dataclass
class Clock:
    """Set deterministic time in milliseconds through the GUI event loop."""

    ms: int = 0

    def __call__(self):
        return self.ms / 1000


@pytest.fixture
def scene():
    clock = Clock()
    with offscreen(clock=clock) as app:
        host = QWidget()
        host.setGeometry(80, 80, 480, 250)
        host.show()
        app.processEvents()
        yield app, host, clock
