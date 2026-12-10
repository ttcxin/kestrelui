"""Common fixtures for headless core tests."""

import pytest

from kestrelui.core import QCoreApplication, isDeleted


@pytest.fixture
def app():
    application = QCoreApplication(["/example/program", "--flag"])
    yield application
    if not isDeleted(application):
        application.deleteLater()
        application.sendPostedEvents()
