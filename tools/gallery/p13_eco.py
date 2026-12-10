"""Render the ecosystem showcase and labeled gallery sheets offscreen."""

import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw

from examples.ecosystem import SCENARIOS


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "tmp" / "gallery" / "p13_eco"


def main():
    """Capture every showcase in light and dark at one and two pixels per point."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    links = []
    for theme in ("light", "dark"):
        for dpr in (1, 2):
            sheet = Image.new("RGB", (1200, 830), "#e7edf5")
            draw = ImageDraw.Draw(sheet)
            for i, scenario in enumerate(SCENARIOS):
                name = f"{scenario}_{theme}_{dpr}x.png"
                env = {key: value for key, value in os.environ.items()
                       if key not in ("DISPLAY", "WAYLAND_DISPLAY")}
                env.update(SDL_VIDEODRIVER="offscreen", KESTRELUI_PLATFORM="offscreen",
                           KESTRELUI_ANIMATIONS="0", QT_SCALE_FACTOR=str(dpr),
                           MPLCONFIGDIR=str(ROOT / "tmp" / "eco-matplotlib"))
                subprocess.run(
                    [sys.executable, "-m", "examples.ecosystem", scenario, "--theme", theme,
                     "--frames", "4", "--capture", str(OUTPUT / name)],
                    env=env, cwd=ROOT, check=True, timeout=12,
                )
                with Image.open(OUTPUT / name) as capture:
                    assert max(high - low for low, high in capture.convert("RGB").getextrema()) > 40
                    assert capture.width >= 500 * dpr
                    capture.thumbnail((560, 370), Image.Resampling.LANCZOS)
                    x, y = 20 + (i % 2) * 600, 18 + (i // 2) * 405
                    draw.text((x, y), scenario, fill="#20324a")
                    sheet.paste(capture.convert("RGB"), (x, y + 22))
                links.append(name)
            contact = f"sheet_{theme}_{dpr}x.png"
            sheet.save(OUTPUT / contact)
            links.append(contact)
    items = "\n".join(f'<li><a href="{name}">{name}</a></li>' for name in links)
    (OUTPUT / "index.html").write_text(
        f'<!doctype html><meta charset="utf-8"><title>KestrelUI ecosystem</title>'
        f'<h1>KestrelUI ecosystem</h1><ul>{items}</ul>\n',
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
