"""Isolated GUI fixtures for Graphics View tests."""

import pytest

from kestrelui.test import offscreen


@pytest.fixture(params=[1, 2], ids=["1x", "2x"])
def app(request):
    """Run the GUI with either of the supported gallery pixel ratios."""
    with offscreen(request.param) as application:
        yield application
