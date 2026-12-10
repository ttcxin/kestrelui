"""Capture release examples offscreen and assemble light and dark contact sheets."""

import argparse
from html import escape
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import skia


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.docs.build import _capture_environment, example_sources


SHOWCASE = {
    "widgets_tour.py": ("widgets_tour", "Widgets tour"),
    "theme_switcher.py": ("theme_switcher", "Theme switcher"),
    "designer_app/app.py": ("designer_app", "Designer app"),
    "rich_text_editor.py": ("rich_text_editor", "Rich text editor"),
    "diagram_editor.py": ("diagram_editor", "Diagram editor"),
}
THEMES = {"light": "Paper", "dark": "Kestrel Midnight"}


def _capture(example, output, cwd, env, *options):
    subprocess.run(
        [sys.executable, str(ROOT / "tools/docs/capture.py"), str(example), str(output), *options],
        cwd=cwd, env=env, check=True, timeout=12,
    )


def _sheet(images, output, theme, dpr):
    """Write a labeled sheet with screenshots scaled to fit each row."""
    width, row_height = 760, 244
    dark = theme == "dark"
    surface = skia.Surface(width * dpr, (row_height * len(images) + 48) * dpr)
    canvas = surface.getCanvas()
    canvas.scale(dpr, dpr)
    canvas.clear(0xFF1C1E22 if dark else 0xFFF5F6F8)
    paint = skia.Paint(Color=0xFFE8EAED if dark else 0xFF1A1D21, AntiAlias=True)
    font = skia.Font(skia.Typeface.MakeDefault(), 14)
    canvas.drawString(f"KestrelUI release examples · {theme} · DPR {dpr}", 20, 28, font, paint)
    for row, (path, title) in enumerate(images):
        top = 48 + row * row_height
        canvas.drawString(title, 20, top + 24, font, paint)
        image = skia.Image.open(str(path))
        factor = min(560 / image.width(), (row_height - 12) / image.height())
        canvas.drawImageRect(
            image,
            skia.Rect.MakeXYWH(180, top, image.width() * factor, image.height() * factor),
            skia.SamplingOptions(skia.FilterMode.kLinear),
        )
    surface.makeImageSnapshot().save(str(output))


def main():
    """Capture the showcase at four configurations and optionally update docs images."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "tmp/gallery/p12_release")
    parser.add_argument("--update-docs", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    screenshots = ROOT / "docs/screenshots"
    sections = []
    with TemporaryDirectory(prefix="sandbox-", dir=out) as temporary:
        sandbox = Path(temporary)
        env = _capture_environment(sandbox)
        for theme in THEMES:
            for dpr in (1, 2):
                images = []
                for source, (slug, title) in SHOWCASE.items():
                    path = out / f"{slug}_{theme}_{dpr}x.png"
                    options = ["--palette", theme, "--dpr", str(dpr)]
                    if source == "theme_switcher.py":
                        options.extend(("--theme", THEMES[theme]))
                    _capture(ROOT / "examples" / source, path, sandbox, env, *options)
                    if args.update_docs and dpr == 2:
                        shutil.copyfile(path, screenshots / path.name)
                    images.append((path, title))
                sheet = f"sheet_{theme}_{dpr}x.png"
                _sheet(images, out / sheet, theme, dpr)
                links = "".join(f'<li><a href="{path.name}">{escape(title)}</a></li>' for path, title in images)
                sections.append(f'<h2><a href="{sheet}">{theme.title()} · DPR {dpr}</a></h2><ul>{links}</ul>')
        if args.update_docs:
            for example in example_sources():
                relative = example.relative_to(ROOT / "examples").as_posix()
                if relative not in SHOWCASE:
                    image = screenshots / "examples" / Path(relative).with_suffix(".png")
                    _capture(example, image, sandbox, env, "--dpr", "1")

    (out / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>KestrelUI release gallery</title>'
        '<h1>KestrelUI release gallery</h1>' + "".join(sections), encoding="utf-8",
    )


if __name__ == "__main__":
    main()
