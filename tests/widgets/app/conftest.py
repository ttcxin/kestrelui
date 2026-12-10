"""Offscreen application fixtures for application widgets."""

import pytest

from kestrelui.test import offscreen


@pytest.fixture
def app():
    """Create a fresh application for each test."""
    with offscreen(screen_size=(800, 600)) as application:
        application.setQuitOnLastWindowClosed(False)
        yield application
