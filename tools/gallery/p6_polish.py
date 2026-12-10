"""Regenerate the application and desktop extras galleries for the design review."""

from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

import p5_app
import p5_extras

from kestrelui.core import QPoint
from kestrelui.gui import QImage, QPainter, QPalette, kestrelDarkPalette, kestrelLightPalette


DESTINATION = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p6_polish"
WORKTREE = Path(__file__).resolve().parents[2]


def _combine_sheets(destination, name, sources, palette):
    app_sheet, extras_sheet = (QImage(str(path / name)) for path in sources)
    sheet = QImage(max(app_sheet.width(), extras_sheet.width()), app_sheet.height() + extras_sheet.height(),
                   QImage.Format_ARGB32_Premultiplied)
    sheet.fill(palette.color(QPalette.Window))
    with QPainter(sheet) as painter:
        painter.drawImage(QPoint(0, 0), app_sheet)
        painter.drawImage(QPoint(0, app_sheet.height()), extras_sheet)
    if not sheet.save(str(destination / name), "PNG"):
        raise RuntimeError(f"Could not save {name}")


def main(destination=DESTINATION):
    """Save four combined contact sheets and one index of full-size captures."""
    app_dir, extras_dir = (destination / name for name in ("app", "extras"))
    for directory in (app_dir, extras_dir):
        directory.mkdir(parents=True, exist_ok=True)
    scratch = WORKTREE / "tmp"
    scratch.mkdir(exist_ok=True)
    sections = []
    with TemporaryDirectory(prefix="p6-", dir=scratch) as temporary:
        folder = p5_extras._fixture(Path(temporary).resolve() / "Documents")
        for theme, palette in (("light", kestrelLightPalette()), ("dark", kestrelDarkPalette())):
            for dpr in (1, 2):
                sheet, app = p5_app._render(theme, dpr, palette, app_dir)
                _, extras = p5_extras._render(theme, dpr, palette, folder, extras_dir)
                _combine_sheets(destination, sheet, (app_dir, extras_dir), palette)
                sections.append(f'<h2>{theme.title()} at {dpr}×</h2><a href="{sheet}">Combined contact sheet</a>')
                for title, directory, captures in (("Application widgets", app_dir, app),
                                                    ("Desktop extras", extras_dir, extras)):
                    prefix = directory.name
                    links = "\n".join(
                        f'<li><a href="{prefix}/{escape(path)}">{escape(control)} · {escape(state)}</a></li>'
                        for (control, state), path in captures.items()
                    )
                    sections.append(f'<h3>{title}</h3><a href="{prefix}/{sheet}">Contact sheet</a><ul>{links}</ul>')
    index = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Kestrel design review</title>'
             '<h1>Kestrel design review</h1>\n' + "\n".join(sections) + "\n</html>\n")
    (destination / "index.html").write_text(index, encoding="utf-8")
    print(destination)


if __name__ == "__main__":
    main()
