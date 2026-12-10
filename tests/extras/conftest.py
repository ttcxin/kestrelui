"""Offscreen fixtures shared by the desktop extras tests."""

import pytest

from kestrelui.test import offscreen


@pytest.fixture
def app():
    """Use a fresh widget application for each GUI case."""
    with offscreen(screen_size=(1000, 760)) as application:
        application.setQuitOnLastWindowClosed(False)
        yield application
