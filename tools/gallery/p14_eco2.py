"""Capture ecosystem widgets and a pyqtgraph montage at DPR 1 and 2."""

from concurrent.futures import ThreadPoolExecutor
from html import escape
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw

from tools.ecosystem.examples import ROOT, pyqtgraph_examples, run_example


OUTPUT = ROOT / "tmp" / "gallery" / "p14_eco2"
SCENARIOS = ("superqt", "magicgui", "qdarktheme", "qtconsole")
PLOTS = ("Plotting.py", "ColorBarItem.py", "InfiniteLine.py",
         "BarGraphItem.py", "Symbols.py", "GraphicsLayout.py")


def _environment(dpr):
    env = {key: value for key, value in os.environ.items()
           if key not in ("DISPLAY", "WAYLAND_DISPLAY")}
    env.update(SDL_VIDEODRIVER="offscreen", KESTRELUI_PLATFORM="offscreen",
               KESTRELUI_ANIMATIONS="0", QT_SCALE_FACTOR=str(dpr))
    return env


def _capture_widget(theme, dpr, scenario):
    path = OUTPUT / f"{scenario}_{theme}_{dpr}x.png"
    example = (["examples.ecosystem_console"] if scenario == "qtconsole"
               else ["examples.ecosystem_widgets", scenario])
    subprocess.run(
        [sys.executable, "-m", *example,
         "--theme", theme, "--frames", "4", "--capture", str(path)],
        check=True, env=_environment(dpr), cwd=ROOT, timeout=20,
    )
    return path


def _plot_capture(path, dpr):
    target = OUTPUT / f"pyqtgraph_{path.stem}_{dpr}x.png"
    passed, output = run_example(path, frames=3, capture=target, dpr=dpr)
    if not passed:
        raise RuntimeError(f"{path.name}\n{output}")
    return target


def _sheet(stem, tiles, columns, dpr, dark, *, output=OUTPUT):
    tile_width, tile_height = 360 * dpr, 270 * dpr
    rows = (len(tiles) + columns - 1) // columns
    background, foreground = ("#25282d", "#e8eaed") if dark else ("#e7edf5", "#20324a")
    sheet = Image.new("RGB", (tile_width * columns, tile_height * rows), background)
    draw = ImageDraw.Draw(sheet)
    for index, (label, path) in enumerate(tiles):
        with Image.open(path) as original:
            capture = original.convert("RGB")
        if capture.width < 200 * dpr or max(b - a for a, b in capture.getextrema()) < 40:
            raise ValueError(f"Unexpected capture size or range in {path}")
        capture.thumbnail((tile_width - 20 * dpr, tile_height - 38 * dpr), Image.Resampling.LANCZOS)
        x = index % columns * tile_width + 10 * dpr
        y = index // columns * tile_height + 10 * dpr
        draw.text((x, y), label, fill=foreground, font_size=13 * dpr)
        sheet.paste(capture, (x, y + 22 * dpr))
    target = output / f"{stem}.png"
    sheet.save(target)
    return target


def main():
    """Write both scale variants, four contact sheets, and an index."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    os.environ.update(SDL_VIDEODRIVER="offscreen", KESTRELUI_PLATFORM="offscreen")
    plots = {p.name: p for p in pyqtgraph_examples()}
    index = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for dpr in (1, 2):
            plot_paths = list(pool.map(lambda name: _plot_capture(plots[name], dpr), PLOTS))
            montage = _sheet(f"pyqtgraph_montage_{dpr}x",
                             list(zip((Path(name).stem for name in PLOTS), plot_paths)), 3, dpr, True)
            index.extend([montage, *plot_paths])
            for theme in ("light", "dark"):
                captures = list(pool.map(lambda name: _capture_widget(theme, dpr, name), SCENARIOS))
                sheet = _sheet(f"sheet_{theme}_{dpr}x",
                               [*zip(SCENARIOS, captures), ("pyqtgraph raster examples", montage)],
                               2, dpr, theme == "dark")
                index.extend([sheet, *captures])
    links = "\n".join(f'<li><a href="{escape(path.name)}">{escape(path.stem)}</a></li>' for path in index)
    (OUTPUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>KestrelUI ecosystem gallery</title>'
        f'<h1>KestrelUI ecosystem gallery</h1><ul>{links}</ul>\n', encoding="utf-8",
    )


if __name__ == "__main__":
    main()
