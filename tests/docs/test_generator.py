"""Unit and generated-output checks for the static documentation builder."""

from enum import IntEnum
from html.parser import HTMLParser
from importlib import import_module
import inspect
import json
from pathlib import Path
from types import SimpleNamespace
from typing import overload
from urllib.parse import unquote, urlsplit

import pytest
import skia

from kestrelui.core import Property, Signal
from kestrelui.gui.tokens import DARK, LIGHT
from kestrelui.QtWidgets import QPushButton
from tools.docs import build, markup, reference


class Page(HTMLParser):
    """Collect anchors and relative asset references from generated HTML."""

    def __init__(self, source):
        super().__init__()
        self.ids = set()
        self.links = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        self.links.extend(attrs[key] for key in ("href", "src", "data-index") if key in attrs)


@pytest.fixture(scope="session")
def site(tmp_path_factory, request):
    """Build one site per test session, shared by local xdist workers."""
    from kestrelui.core import QLockFile

    root = tmp_path_factory.getbasetemp()
    if hasattr(request.config, "workerinput"):
        root = root.parent
    directory = root / "docs-site"
    ready = root / "docs-site.ready"
    lock = QLockFile(root / "docs-site.lock")
    lock.setStaleLockTime(0)
    if not lock.tryLock(120_000):
        pytest.fail("timed out waiting for the documentation site build")
    try:
        if not ready.exists():
            build.build(directory)
            ready.touch()
    finally:
        lock.unlock()
    return directory


@pytest.fixture(scope="module")
def pages(site):
    return {path.resolve(): Page(path.read_text(encoding="utf-8")) for path in site.rglob("*.html")}


@pytest.mark.parametrize("page,target,want", [
    ("index.html", "getting-started.html", "getting-started.html"),
    ("api/QtSvg/QSvgWidget.html", "api/index.html", "../index.html"),
    ("api/QtWidgets/QDialog.html", "api/QtCore/QObject.html#deleteLater", "../QtCore/QObject.html#deleteLater"),
    ("tutorials/index.html", "examples/file_table.html", "../examples/file_table.html"),
    ("examples/pyqt5_style/painter_demo.html", "assets/site.css", "../../assets/site.css"),
    ("index.html", "source/a b.txt?print=1#read", "source/a%20b.txt?print=1#read"),
    ("design.html", "#painting", "#painting"),
    ("design.html", "https://example.org/path", "https://example.org/path"),
    ("design.html", "mailto:docs@example.org", "mailto:docs@example.org"),
])
def test_relative_link(page, target, want):
    assert build.relative(page, target) == want


@pytest.mark.parametrize("source,part", [
    ("## Heading", '<h2 id="heading">Heading</h2>'),
    ("## Use `paintEvent`", 'id="use-paintevent"'),
    ("## A\n\n## A", 'id="a-1"'),
    ("A < B & C", "<p>A &lt; B &amp; C</p>"),
    ("Some\nprose", "<p>Some prose</p>"),
    ("**Bold** and *emphasis*", "<strong>Bold</strong> and <em>emphasis</em>"),
    ("[Read `QWidget`](widget.html)", '<a href="widget.html">Read <code>QWidget</code></a>'),
    ("![Window](window.png)", '<img src="window.png" alt="Window">'),
    ("[invalid](javascript:alert)", "[invalid](javascript:alert)"),
    ("- First\n- Second", "<ul><li><p>First</p></li><li><p>Second</p></li></ul>"),
    ("- First\n  - Nested", "<ul><li><p>Nested</p></li></ul>"),
    ("3. Third", '<ol start="3">'),
    ("| A | B |\n| --- | --- |\n| x | y |", "<td>y</td>"),
    ("| A | B |\n| --- | --- |\n| `x|y` | z |", "<td><code>x|y</code></td>"),
    ("---", "<hr>"),
    ("```html\n<i>\n```", "&lt;i&gt;"),
])
def test_markdown(source, part):
    assert part in markup.markdown(source)


@pytest.mark.parametrize("source,language,code,line,indent", [
    ("```python\na = 1\n```", "python", "a = 1\n", 2, 0),
    ("Text\n\n~~~sh\necho ok\n~~~", "sh", "echo ok\n", 4, 0),
    ("   ```python\n   print(2)\n   ```", "python", "print(2)\n", 2, 3),
    ("````md\n```\n````", "md", "```\n", 2, 0),
])
def test_code_fences(source, language, code, line, indent):
    assert [item for item in markup.blocks(source) if isinstance(item, markup.CodeBlock)] == [
        markup.CodeBlock(language, code, line, indent),
    ]


def test_fence_requires_closer():
    with pytest.raises(ValueError, match="line 2"):
        list(markup.blocks("Intro\n```python\npass"))


@pytest.mark.parametrize("source,token", [
    ("from collections import abc", '<span class="keyword">from</span>'),
    ("# <note>", '<span class="comment"># &lt;note&gt;</span>'),
    ('name = "test"', '<span class="string">&quot;test&quot;</span>'),
    ("if x < y:\n    pass", " x &lt; y:"),
    ("x = (", "("),
])
def test_python_highlighter(source, token):
    class Text(HTMLParser):
        def __init__(self):
            super().__init__()
            self.text = ""

        def handle_data(self, data):
            self.text += data

    highlighted = markup.python_html(source)
    reader = Text()
    reader.feed(highlighted)
    assert reader.text == source
    assert token in highlighted


class Example:
    """Fake export with representative constructor and member metadata."""

    @overload
    def __init__(self, value: str): ...

    @overload
    def __init__(self, value: int, flag: bool): ...

    def __init__(self, value, flag=False):
        self.value = value

    class Mode(IntEnum):
        Show = 3
        Display = 3
        Hide = 4

    changed = Signal([str], [int, bool], arguments=["value", "flag"])

    @Property(int, notify=changed)
    def count(self):
        """Return the counter value."""
        return 0

    def setValue(self, value):
        """Change the value.

        A longer explanation belongs outside the summary.
        """
        self.value = value


class Child(Example):
    pass


def test_exports_follow_module_namespace():
    fake = SimpleNamespace(__all__=["Example", "_Private", "alias"], Example=Example, alias=Example)
    assert dict(reference.exports(fake)) == {"Example": Example, "alias": Example}


def test_annotated_constructor_overloads():
    assert reference.constructors("Example", Example) == [
        "Example(value: str)", "Example(value: int, flag: bool)",
    ]


def test_documented_constructor_overloads():
    class Mock:
        """Mock()

        Mock(name, parent=None)
        """

    assert reference.constructors("Alias", Mock) == ["Alias()", "Alias(name, parent=None)"]


def test_reflected_constructor():
    class Mock:
        def __init__(self, name, *, parent=None):
            pass

    assert reference.constructors("Mock", Mock) == ["Mock(name, *, parent=None)"]


def test_inherited_member_categories():
    grouped = reference.members(Child)
    for section, name in [("Methods", "setValue"), ("Properties", "count"),
                          ("Signals", "changed"), ("Enums", "Mode")]:
        member = next(member for member in grouped[section] if member[0] == name)
        assert member[3] is Example


def test_named_widget_properties_have_accessors_and_owners():
    properties = {name: (raw, owner.__name__) for name, _, raw, owner in
                  reference.members(QPushButton)["Properties"]}
    assert properties["text"][0].fset is QPushButton.setText
    assert properties["text"][1] == "QAbstractButton"
    assert properties["objectName"][0].notify.name == "objectNameChanged"
    assert properties["objectName"][1] == "QObject"


def test_class_body_includes_metadata_and_links():
    body = reference.class_body(
        "QtCore", "Child", Child, reference.members(Child),
        {Example: "api/QtCore/Example.html"}, {("QtCore", "Child"): ("partial", "Some overloads")},
        ["Child draws a square.", "Childish wording is unrelated."], lambda url, **_: url,
    )
    assert 'href="api/QtCore/Example.html#setValue"' in body
    assert "Partial" in body and "Some overloads" in body
    assert "PyQt5 differences" in body and "Child draws a square." in body and "Childish" not in body
    assert "changed(value: str)" in body and "changed(value: int, flag: bool)" in body
    assert "count: int" in body and "read-only" in body and "notifies changed" in body
    assert "<code>Display</code></td><td><code>3</code>" in body
    assert "Change the value." in body and "A longer explanation" not in body


def test_coverage_rows_include_empty_notes():
    table = "## QtCore\n| `QTimer` | implemented |  |\n| `QSettings` | partial | JSON settings. |"
    assert reference.coverage_rows(table) == {
        ("QtCore", "QTimer"): ("implemented", ""),
        ("QtCore", "QSettings"): ("partial", "JSON settings."),
    }


def test_migration_filters_class_names_and_retains_continuation():
    source = "### Section\n\n- `QTimer` has a difference.\n  Details.\n\n- QTimerEvent differs.\n"
    assert reference.differences(reference.migration_bullets(source), {"QTimer"}) == [
        "`QTimer` has a difference.\n  Details.",
    ]


@pytest.mark.parametrize("module", reference.MODULES)
def test_all_exported_classes_and_methods(site, pages, module):
    imported = import_module(f"kestrelui.{module}")
    exported = {name: getattr(imported, name) for name in imported.__all__
                if not name.startswith("_") and inspect.isclass(getattr(imported, name))}
    folder = site / "api" / module
    assert {path.stem for path in folder.glob("*.html")} == {*exported, "index"}
    index = json.loads((site / "search-index.json").read_text(encoding="utf-8"))
    classes = {item["title"] for item in index if item["kind"] == "Class" and item["context"] == f"kestrelui.{module}"}
    assert classes == set(exported)
    for name, cls in exported.items():
        page = pages[folder / f"{name}.html"]
        methods = {name for name, member in inspect.getmembers(cls, inspect.isroutine) if not name.startswith("_")}
        assert methods <= page.ids, (name, methods - page.ids)
        assert "constructor" in page.ids


def test_internal_links_and_search_targets(site, pages):
    def check(path, link):
        url = urlsplit(link)
        if url.scheme or url.netloc:
            return
        target = (path.parent / unquote(url.path)).resolve() if url.path else path
        assert target.is_relative_to(site) and target.is_file(), (path, link)
        if url.fragment and target.suffix == ".html":
            assert unquote(url.fragment) in pages[target].ids, (path, link)

    for path, page in pages.items():
        for link in page.links:
            check(path, link)
    index = json.loads((site / "search-index.json").read_text(encoding="utf-8"))
    for entry in index:
        check(site / "index.html", entry["url"])
    assert any(entry["title"] == "QWidget.show" for entry in index)
    assert any(entry["title"] == "Getting started" for entry in index)


@pytest.mark.parametrize("example", sorted(
    path.relative_to(build.ROOT / "examples").with_suffix("").as_posix()
    for path in build.example_sources(include_ecosystem=True)
))
def test_gallery_example_has_capture_and_source(site, pages, example):
    assert f"{example}.html" in pages[site / "examples/index.html"].links
    page = site / f"examples/{example}.html"
    assert f"{Path(example).name}.png" in pages[page].links
    source = page.read_text(encoding="utf-8")
    assert '<span class="keyword">' in source and "Download" in source
    original = build.ROOT / f"examples/{example}.py"
    assert page.with_suffix(".py").read_bytes() == original.read_bytes()
    image = skia.Image.open(str(page.with_suffix(".png")))
    assert image is not None
    pixels = image.toarray().reshape(-1, 4)
    assert (pixels != pixels[0]).any()


def test_stylesheet_has_both_kestrel_palettes():
    css = build.stylesheet()
    assert "color-scheme: light" in css and "color-scheme: dark" in css
    assert "@media (prefers-color-scheme: dark)" in css
    for name in ("window", "surface", "text", "accent", "success"):
        assert f"--{name}: {LIGHT[name]}" in css and f"--{name}: {DARK[name]}" in css
    assert "--measure: 72ch" in css
    assert ".keyword { color: var(--accent); }" in css
    assert ".string { color: var(--success); }" in css
    assert ".comment { color: var(--text-secondary); }" in css


@pytest.mark.parametrize("source", ["README.md", "examples/README.md"])
def test_readme_links_and_screenshots(source):
    contents = (build.ROOT / source).read_text(encoding="utf-8")
    if source == "README.md":
        assert len(contents.splitlines()) <= 250
    page = Page(markup.markdown(contents))
    directory = (build.ROOT / source).parent
    for link in page.links:
        url = urlsplit(link)
        assert not url.scheme and not url.netloc
        target = directory / unquote(url.path)
        assert target.is_file(), (source, link)
        if url.fragment:
            assert f'id="{url.fragment}"' in markup.markdown(target.read_text(encoding="utf-8"))
        if target.suffix == ".png":
            image = skia.Image.open(str(target))
            pixels = image.toarray().reshape(-1, 4)
            assert (pixels != pixels[0]).any(), link
    if source == "examples/README.md":
        assert {directory / link for link in page.links if link.endswith(".py")} == set(
            build.example_sources(include_ecosystem=True)
        )


@pytest.mark.parametrize("route", [
    "accessibility.html", "performance.html", "compatibility-report.html", "opengl.html",
    "tutorials/08-designer-files.html", "tutorials/09-style-sheets.html", "tutorials/10-accessibility.html",
])
def test_release_guide_is_searchable(site, route):
    index = json.loads((site / "search-index.json").read_text(encoding="utf-8"))
    assert (site / route).is_file() and any(entry["url"] == route for entry in index)


@pytest.mark.parametrize("route,anchor", [
    ("ecosystem.html", "pyqtgraph-opengl-examples"),
    ("platforms.html", "environment-variables"),
    ("opengl.html", "providers"),
    ("license-options.html", "what-the-numpy-wheels-contain"),
    ("performance.html", "compared-with-pyqt5"),
    ("api-surface.html", "reproducing-the-audit"),
])
def test_rc2_guides_are_in_navigation(site, pages, route, anchor):
    assert route in pages[site / "index.html"].links
    assert anchor in pages[site / route].ids


@pytest.mark.parametrize("example", [
    "depth_demo", "dispatch_board", "ecosystem", "ecosystem_console", "ecosystem_widgets",
    "opengl_cube", "p17_surface", "p17_surface2", "p17_surface3", "platform_readiness",
    "resize_forms", "stylesheet_polish", "workshop_map",
])
def test_rc2_examples_have_checkout_screenshots(example):
    index = Page(markup.markdown((build.ROOT / "examples/README.md").read_text(encoding="utf-8")))
    screenshot = f"../docs/screenshots/examples/{example}.png"
    assert f"{example}.py" in index.links and screenshot in index.links
    image = skia.Image.open(str(build.ROOT / "examples" / screenshot))
    pixels = image.toarray().reshape(-1, 4)
    assert (pixels != pixels[0]).any()


@pytest.mark.parametrize("example", sorted(build.PRECAPTURED_EXAMPLES))
def test_site_uses_committed_optional_capture(site, example):
    path = f"examples/{example}.png"
    assert (site / path).read_bytes() == (build.ROOT / "docs/screenshots" / path).read_bytes()
