"""Offscreen application and public setup routes for Designer tests."""

from io import StringIO
from pathlib import Path
from types import ModuleType

import pytest

from kestrelui import uic
from kestrelui.test import offscreen


CORPUS = Path(__file__).parent / "corpus"


@pytest.fixture
def app():
    with offscreen() as instance:
        yield instance


def compiled(source, **kwargs):
    output = StringIO()
    uic.compileUi(source, output, **kwargs)
    module = ModuleType("designer_form_test")
    exec(compile(output.getvalue(), "<compiled form>", "exec"), module.__dict__)
    form = next(value for name, value in vars(module).items() if name.startswith("Ui_"))
    return form, output.getvalue()


@pytest.fixture(params=["loadUi", "loadUiType", "compileUi"])
def setup_form(request, app):
    """Return root widget and the object that owns the generated form attributes."""
    def make(source):
        if request.param == "loadUi":
            widget = uic.loadUi(source)
            return widget, widget
        form_type, base_type = uic.loadUiType(source)
        if request.param == "compileUi":
            if hasattr(source, "seek"):
                source.seek(0)
            form_type, _ = compiled(source)
        widget, form = base_type(), form_type()
        form.setupUi(widget)
        return widget, form

    return make
