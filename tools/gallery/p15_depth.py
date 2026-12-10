"""Regenerate ecosystem captures and show nested layout and arrow states."""

import argparse
from html import escape
from os.path import relpath
from pathlib import Path

from examples.depth_demo import build_demo
from kestrelui.core import QPoint, QRect, Qt
from kestrelui.gui import kestrelDarkPalette
from kestrelui.test import QTest, offscreen
from tools.ecosystem.examples import ROOT, install_alias
from tools.gallery import p14_eco2
from tools.gallery.p14_eco2 import _sheet


OUTPUT = ROOT / "tmp" / "gallery" / "p15_depth"


def _save(widget, output, name, rect=None):
    path = output / f"{name}.png"
    shot = widget.grab() if rect is None else widget.grab(rect)
    if not shot.save(str(path)):
        raise OSError(f"could not save {path}")
    return path


def main():
    """Write P14 captures and a P15 index with light and dark DPR 1 and 2 sheets."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    output = parser.parse_args().output.resolve()
    p14_eco2.main()
    install_alias()
    from superqt import QCollapsible

    from examples.ecosystem_widgets import superqt_showcase

    output.mkdir(parents=True, exist_ok=True)
    links = []
    for theme in ("light", "dark"):
        for dpr in (1, 2):
            suffix = f"{theme}_{dpr}x"
            with offscreen(dpr) as app:
                if theme == "dark":
                    app.setPalette(kestrelDarkPalette())
                dialog, toggle = build_demo()
                dialog.show()
                app.processEvents()
                expanded = _save(dialog, output, f"progress_expanded_{suffix}")
                QTest.mouseMove(toggle, toggle.rect().center())
                hover = _save(dialog, output, f"progress_hover_{suffix}")
                QTest.mousePress(toggle)
                pressed = _save(dialog, output, f"progress_pressed_{suffix}")
                QTest.mouseRelease(toggle)
                collapsed = _save(dialog, output, f"progress_collapsed_{suffix}")
                toggle.setFocus(Qt.TabFocusReason)
                focused = _save(dialog, output, f"progress_focused_{suffix}")
                toggle.setEnabled(False)
                disabled = _save(dialog, output, f"progress_disabled_{suffix}")
                window = superqt_showcase()
                window.show()
                app.processEvents()
                panel = window.findChild(QCollapsible)
                panel.setDuration(0)
                button = panel.toggleButton()
                rect = QRect(button.mapTo(window, QPoint()), button.size())
                arrow_down = _save(window, output, f"collapsible_expanded_{suffix}", rect)
                QTest.mouseClick(button)
                app.processEvents()
                rect = QRect(button.mapTo(window, QPoint()), button.size())
                arrow_up = _save(window, output, f"collapsible_collapsed_{suffix}", rect)
            tiles = [
                ("Expanded", expanded), ("Hover", hover), ("Pressed", pressed),
                ("Collapsed", collapsed), ("Keyboard focus", focused), ("Disabled", disabled),
                ("Expanded arrow", arrow_down), ("Collapsed arrow", arrow_up),
            ]
            sheet = _sheet(f"sheet_{suffix}", tiles, 3, dpr, theme == "dark", output=output)
            links.extend([(f"{theme.title()} {dpr}× sheet", sheet), *tiles])
    relative = p14_eco2.OUTPUT
    links.extend([
        ("P14 ecosystem gallery", relative / "index.html"),
        ("GraphicsLayout at 1×", relative / "pyqtgraph_GraphicsLayout_1x.png"),
        ("GraphicsLayout at 2×", relative / "pyqtgraph_GraphicsLayout_2x.png"),
        ("pyqtgraph montage at 1×", relative / "pyqtgraph_montage_1x.png"),
        ("pyqtgraph montage at 2×", relative / "pyqtgraph_montage_2x.png"),
    ])
    index = "\n".join(f'<li><a href="{escape(relpath(path, output))}">'
                      f'{escape(label)}</a></li>' for label, path in links)
    (output / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>KestrelUI layout and icon gallery</title>'
        f'<h1>KestrelUI layout and icon gallery</h1><ul>{index}</ul>\n', encoding="utf-8",
    )


if __name__ == "__main__":
    main()
