"""Build the KestrelUI documentation site from repository sources and live exports."""

import argparse
import ast
from collections import defaultdict
from html import escape
from inspect import isclass
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import tokenize
from urllib.parse import quote, unquote, urlsplit, urlunsplit


ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
if __package__ in {None, ""}:
    sys.path.insert(0, str(ROOT))

from kestrelui.gui.tokens import DARK, LIGHT
from tools.docs import reference
from tools.docs.markup import code_html, inline, markdown


DOCUMENTS = {
    "docs/MIGRATING_FROM_PYQT6_PYSIDE6.md": "migrating-from-qt6.html",
    "docs/API_COVERAGE_QT6.md": "api-coverage-qt6.html",
    "docs/MIGRATING_FROM_PYQT5.md": "migrating-from-pyqt5.html",
    "docs/COMPAT_REPORT.md": "compatibility-report.html",
    "docs/ECOSYSTEM.md": "ecosystem.html",
    "docs/STYLE.md": "style.html",
    "docs/DESIGN.md": "design.html",
    "docs/WIDGETS.md": "widgets.html",
    "docs/API_COVERAGE.md": "api-coverage.html",
    "docs/api_surface/README.md": "api-surface.html",
    "docs/OPENGL.md": "opengl.html",
    "docs/PLATFORMS.md": "platforms.html",
    "docs/ACCESSIBILITY.md": "accessibility.html",
    "docs/PERFORMANCE.md": "performance.html",
    "docs/LICENSE_OPTIONS.md": "license-options.html",
    "CONTRIBUTING.md": "contributing.html",
    "CHANGELOG.md": "changelog.html",
    "THIRD_PARTY_NOTICES.md": "third-party-notices.html",
}
NAVIGATION = {
    "Learn": {
        "Getting started": "getting-started.html",
        "Tutorials": "tutorials/index.html",
        "Examples": "examples/index.html",
        "Migrating from Qt6": "migrating-from-qt6.html",
        "Migrating from PyQt5": "migrating-from-pyqt5.html",
        "Ecosystem": "ecosystem.html",
    },
    "Reference": {
        "API reference": "api/index.html",
        "Qt6 API coverage": "api-coverage-qt6.html",
        "API coverage": "api-coverage.html",
        "PyQt5 member audit": "api-surface.html",
        "OpenGL": "opengl.html",
        "Platforms": "platforms.html",
        "Accessibility": "accessibility.html",
        "Compatibility report": "compatibility-report.html",
    },
    "Project": {
        "Style guide": "style.html",
        "Design": "design.html",
        "Widget kernel": "widgets.html",
        "Performance": "performance.html",
        "Contributing": "contributing.html",
        "Changelog": "changelog.html",
        "Third-party notices": "third-party-notices.html",
        "Licence options": "license-options.html",
    },
}

ECOSYSTEM_EXAMPLES = {"ecosystem", "ecosystem_console", "ecosystem_widgets"}
PRECAPTURED_EXAMPLES = ECOSYSTEM_EXAMPLES | {"opengl_cube"}


def relative(page, target):
    """Build a page-relative URL, including any query string or fragment."""
    url = urlsplit(target)
    if not url.path or url.scheme or url.netloc:
        return target
    route = url.path
    path = posixpath.relpath(route, posixpath.dirname(page) or ".")
    return urlunsplit(("", "", quote(path), url.query, url.fragment))


def title_and_body(source):
    """Split a source document into its level-one heading and the remaining prose."""
    title, separator, body = source.lstrip().partition("\n")
    if not title.startswith("# "):
        raise ValueError(f"Document needs a level-one heading: {title}")
    return title[2:], body if separator else ""


def _theme_tokens(tokens):
    """Serialize the toolkit's canonical theme tokens as CSS custom properties."""
    declarations = []
    for name, value in tokens.items():
        if isinstance(value, tuple):
            color, alpha = value
            channels = " ".join(str(int(color[i:i + 2], 16)) for i in (1, 3, 5))
            value = f"rgb({channels} / {alpha:g})"
        declarations.append(f"  --{name}: {value};")
    return "\n".join(declarations)


def stylesheet():
    """Combine the two Kestrel palettes with the site layout and editor colours."""
    layout = (HERE / "site.css").read_text(encoding="utf-8")
    return (
        f":root {{\n  color-scheme: light;\n{_theme_tokens(LIGHT)}\n}}\n"
        "@media (prefers-color-scheme: dark) {\n"
        f":root {{\n  color-scheme: dark;\n{_theme_tokens(DARK)}\n}}\n}}\n"
        + layout
    )


class Site:
    """Write static pages, local assets, and a search index below one output root."""

    def __init__(self, out, routes):
        self.out = out
        self.routes = routes
        self.index = []

    def write(self, route, contents):
        """Write a UTF-8 site file with portable line endings."""
        path = self.out / route
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8", newline="\n")

    def asset(self, source, route):
        """Copy a repository file into the site and return its route."""
        destination = self.out / route
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        return route

    def link(self, page, url, source=None):
        """Resolve links in Markdown against repository files and site routes."""
        parsed = urlsplit(url)
        if not source or not parsed.path or parsed.scheme or parsed.netloc:
            return relative(page, url)
        repo_path = posixpath.normpath(posixpath.join(posixpath.dirname(source), unquote(parsed.path)))
        found = self.routes.get(repo_path)
        if found is None:
            file = (ROOT / repo_path).resolve()
            if not file.is_relative_to(ROOT) or not file.is_file():
                raise ValueError(f"Missing Markdown link in {source}: {url}")
            found = self.asset(file, f"assets/source/{repo_path}")
        return relative(page, urlunsplit(("", "", found, parsed.query, parsed.fragment)))

    def add_search(self, title, route, kind, context=""):
        """Register a title, destination, kind, and optional display context."""
        self.index.append({"title": title, "url": route, "kind": kind, "context": context})

    def page(self, route, title, body, *, kind="Page", context="", wide=False):
        """Write one navigable HTML page and register its search entry."""
        groups = []
        for group, links in NAVIGATION.items():
            items = []
            for label, dest in links.items():
                current = ' aria-current="page"' if dest == route else ""
                items.append(f'<a href="{relative(route, dest)}"{current}>{escape(label)}</a>')
            groups.append(f'<section><h2>{group}</h2>{"".join(items)}</section>')
        href = lambda target: relative(route, target)
        css_class = "wide" if wide else "prose"
        self.write(route, f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} | KestrelUI</title>
<link rel="stylesheet" href="{href('assets/site.css')}">
<script defer src="{href('assets/search.js')}"></script>
</head>
<body>
<a class="skip" href="#content">Skip to content</a>
<header class="top">
  <div class="top-inner">
    <a class="brand" href="{href('index.html')}">KestrelUI</a>
    <form role="search" data-index="{href('search-index.json')}">
      <label class="visually-hidden" for="search">Search documentation</label>
      <input id="search" type="search" placeholder="Search documentation" autocomplete="off"
             aria-controls="search-results" aria-expanded="false" role="combobox" aria-autocomplete="list">
      <div class="search-popover" hidden>
        <p class="search-message" role="status"></p>
        <ul id="search-results" role="listbox" aria-label="Search results"></ul>
      </div>
    </form>
  </div>
</header>
<div class="layout">
  <nav aria-label="Documentation">{"".join(groups)}</nav>
  <main id="content" class="{css_class}" tabindex="-1">
    <h1>{escape(title)}</h1>
    {body}
  </main>
</div>
</body>
</html>
""")
        self.add_search(title, route, kind, context)

    def document(self, source, contents):
        """Render one repository Markdown file at its registered site route."""
        route = self.routes[source]
        title, body = title_and_body(contents)
        self.page(route, title, markdown(body, lambda url: self.link(route, url, source)))


def _read(source):
    """Read a UTF-8 source relative to the repository root."""
    return (ROOT / source).read_text(encoding="utf-8")


def _readme_section(readme, title):
    """Extract a second-level section from README."""
    match = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", readme, re.MULTILINE | re.DOTALL)
    if not match:
        raise ValueError(f"README section missing: {title}")
    return match[1].strip()


def _prose(site, tutorials):
    """Create the home page, getting started, standalone documents and tutorials."""
    readme = _read("README.md")
    introduction = readme.split("\n\n", 2)[1]
    feature_list = _readme_section(readme, "Features")
    home = f"""
<p class="intro">{inline(introduction.replace(chr(10), " "))}</p>
<div class="actions">
  <a class="button primary" href="getting-started.html">Get started</a>
  <a class="button" href="api/index.html">Browse the API</a>
</div>
<figure>
  <a href="examples/widgets_tour.html">
    <img src="examples/widgets_tour.png" alt="KestrelUI widgets tour">
  </a>
  <figcaption>Widgets tour</figcaption>
</figure>
<h2 id="features">Features</h2>
{markdown(feature_list, lambda url: site.link("index.html", url, "README.md"))}
"""
    site.page("index.html", "KestrelUI documentation", home)
    route = "getting-started.html"
    starting = "\n\n".join(f"## {section}\n\n{_readme_section(readme, section)}"
                            for section in ("Install", "Quick start", "Platforms and development"))
    starting += "\n\nContinue with the [first window tutorial](docs/tutorials/01-first-window.md)."
    site.page(route, "Getting started", markdown(starting, lambda url: site.link(route, url, "README.md")))
    for source in DOCUMENTS:
        site.document(source, _read(source))
    articles = []
    route = "tutorials/index.html"
    for file in tutorials:
        source = file.relative_to(ROOT).as_posix()
        contents = _read(source)
        title, _ = title_and_body(contents)
        dest = relative(route, site.routes[source])
        articles.append(f'<li><a href="{dest}">{escape(title)}</a></li>')
        site.document(source, contents)
    site.page(route, "Tutorials", f'<ol class="navigation-list">{"".join(articles)}</ol>')


def _reference(site):
    """Generate module and export pages, linking members back to their declaring class."""
    modules = list(reference.modules())
    coverage = reference.coverage_rows(_read("docs/API_COVERAGE.md"))
    bullets = reference.migration_bullets(_read("docs/MIGRATING_FROM_PYQT5.md"))
    class_routes = {}
    for module, exports in modules:
        for name, value in exports:
            if isclass(value) and (value not in class_routes or value.__name__ == name):
                class_routes[value] = reference.class_path(module, name)

    links = []
    groups = {}
    for module, exports in modules:
        route = reference.module_path(module)
        links.append(f'<li><a href="{relative("api/index.html", route)}">kestrelui.{module}</a></li>')
        sections = defaultdict(list)
        for name, value in exports:
            if isclass(value):
                class_route = reference.class_path(module, name)
                sections["Classes"].append(f'<li><a href="{relative(route, class_route)}">{escape(name)}</a></li>')
                if value not in groups:
                    groups[value] = reference.members(value)
                grouped = groups[value]
                body = reference.class_body(
                    module, name, value, grouped, class_routes, coverage, bullets,
                    lambda url, source=None: site.link(class_route, url, source),
                )
                site.page(class_route, name, body, kind="Class", context=f"kestrelui.{module}")
                for method, *_ in grouped["Methods"]:
                    site.add_search(f"{name}.{method}", f"{class_route}#{method}", "Method", f"kestrelui.{module}")
            elif callable(value):
                sections["Functions"].append(
                    f'<li id="{name}"><code>{escape(name + reference.signature(value))}</code>'
                    f'<p>{inline(reference.summary(value))}</p></li>'
                )
                site.add_search(name, f"{route}#{name}", "Function", f"kestrelui.{module}")
            else:
                sections["Constants"].append(f'<li><code>{escape(name)}</code></li>')
        body = "".join(
            f'<h2>{heading}</h2><ul class="navigation-list">{ "".join(sections[heading]) }</ul>'
            for heading in ("Classes", "Functions", "Constants") if sections[heading]
        )
        site.page(route, f"kestrelui.{module}", body, kind="Module")
    site.page("api/index.html", "API reference", f'<ul class="navigation-list">{"".join(links)}</ul>')


def _capture_environment(sandbox):
    """Provide deterministic settings and disable native display access for examples."""
    variables = os.environ.copy()
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        variables.pop(name, None)
    sandbox = str(sandbox)
    variables.update(
        HOME=sandbox, USERPROFILE=sandbox, APPDATA=sandbox, LOCALAPPDATA=sandbox,
        XDG_CONFIG_HOME=sandbox, XDG_DATA_HOME=sandbox, XDG_CACHE_HOME=sandbox,
        SDL_VIDEODRIVER="offscreen", KESTRELUI_PLATFORM="offscreen", KESTRELUI_ANIMATIONS="0",
        PYTHONUTF8="1", PYTHONPATH=os.pathsep.join(str(Path(p).resolve()) for p in sys.path if p),
    )
    return variables


def _examples(site, examples):
    """Emit a screenshot and source page for each example in the gallery."""
    gallery_route = "examples/index.html"
    cards = []
    # A separate process isolates QApplication state, example globals and settings.
    with TemporaryDirectory(prefix="docs-captures-", dir=site.out) as temp:
        sandbox = Path(temp)
        demo = sandbox / "Sample project"
        demo.mkdir()
        for directory, filename, content in (
            ("notes", "observations.txt", "Track sample observations.\n"),
            ("data", "inventory.csv", "item,quantity\nNotebooks,12\n"),
            ("images", "README.txt", "Image collection.\n"),
        ):
            (demo / directory).mkdir()
            (demo / directory / filename).write_text(content, encoding="utf-8")
        variables = _capture_environment(sandbox)
        for file in examples:
            slug = file.relative_to(ROOT / "examples").with_suffix("").as_posix()
            title = "Designer app" if slug == "designer_app/app" else file.stem.replace("_", " ").capitalize()
            with tokenize.open(file) as stream:
                source = stream.read()
            description = ast.get_docstring(ast.parse(source, filename=str(file))) or ""
            route, image = f"examples/{slug}.html", f"examples/{slug}.png"
            if slug in PRECAPTURED_EXAMPLES:
                # Ecosystem wheels and a working GL context are optional on build hosts.
                site.asset(ROOT / "docs/screenshots" / image, image)
            else:
                _capture_example(site, file, slug, demo, variables, image)
            alt = f"{title} running in KestrelUI"
            screenshot = lambda page: (
                f'<img src="{relative(page, image)}" alt="{escape(alt)}" loading="lazy">'
            )
            cards.append(
                f'<article class="example-card"><a href="{relative(gallery_route, route)}">'
                f'{screenshot(gallery_route)}<h2>{escape(title)}</h2></a>'
                f'{markdown(description)}</article>'
            )
            original = site.asset(file, f"examples/{slug}.py")
            assets = ""
            if file.parent.name == "qt6_style":
                for companion in (file.with_name("_demo.py"), file.with_suffix(".ui")):
                    if companion.is_file():
                        path = site.asset(companion, f"examples/qt6_style/{companion.name}")
                        assets += f'<p><a href="{relative(route, path)}" download>{companion.name}</a></p>'
            site.page(
                route, title, markdown(description) + screenshot(route)
                + f'<h2 id="source">Source</h2><p><a href="{relative(route, original)}" download>'
                f'Download {escape(file.name)}</a></p>' + assets + code_html(source, "python"),
                kind="Example",
            )
    site.page(gallery_route, "Examples gallery", f'<div class="examples">{"".join(cards)}</div>', wide=True)


def _capture_example(site, file, slug, demo, variables, image):
    image_file = site.out / image
    image_file.parent.mkdir(parents=True, exist_ok=True)
    image_file.unlink(missing_ok=True)
    capture = subprocess.run(
        [sys.executable, str(HERE / "capture.py"), str(file), str(image_file),
         *(("--theme", "Kestrel Midnight") if slug == "theme_switcher" else ())],
        cwd=demo, env=variables, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=12,
    )
    if capture.returncode or not image_file.is_file():
        raise RuntimeError(f"Capture failed for {file.relative_to(ROOT)}\n{capture.stdout}{capture.stderr}")


def example_sources(*, include_ecosystem=False):
    """Discover runnable example sources, optionally including extra dependencies."""
    for file in sorted((ROOT / "examples").rglob("*.py")):
        if file.name.startswith("_"):
            continue
        if not include_ecosystem and file.parent == ROOT / "examples" and file.stem in ECOSYSTEM_EXAMPLES:
            continue
        with tokenize.open(file) as stream:
            first_line = stream.readline()
        if not first_line.startswith(("# Generated by kestrelui.uic.", "# Generated by kestrelui.rcc.")):
            yield file


def build(out):
    """Build the complete static site into out, creating directories as needed."""
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    tutorials = sorted((ROOT / "docs/tutorials").glob("*.md"))
    examples = list(example_sources(include_ecosystem=True))
    routes = {
        **DOCUMENTS,
        "README.md": "index.html",
        "examples/README.md": "examples/index.html",
        "examples/pyqt5_style": "examples/index.html",
    }
    routes.update({file.relative_to(ROOT).as_posix(): f"tutorials/{file.stem}.html" for file in tutorials})
    routes.update({file.relative_to(ROOT).as_posix(): file.relative_to(ROOT).with_suffix(".html").as_posix()
                   for file in examples})
    site = Site(out, routes)
    site.write("assets/site.css", stylesheet())
    site.asset(HERE / "search.js", "assets/search.js")
    site.write(".nojekyll", "")
    _prose(site, tutorials)
    _reference(site)
    _examples(site, examples)
    site.write("search-index.json", json.dumps(site.index, ensure_ascii=False, separators=(",", ":")))


def main(argv=None):
    """Parse the output destination and build the static site."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "tmp/site", help="output directory (default: tmp/site)")
    options = parser.parse_args(argv)
    build(options.out)
    print(f"Documentation built in {options.out}")


if __name__ == "__main__":
    main()
