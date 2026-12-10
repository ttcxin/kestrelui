"""Run an example against an isolated offscreen platform and save its frame."""

import argparse
import os
from pathlib import Path
import runpy
import sys


def capture(example, output, *, dpr=2, palette=None, theme=None):
    """Run the normal example entry point and record its largest presented window."""
    from kestrelui.QtGui import kestrelDarkPalette, kestrelLightPalette
    from kestrelui.QtWidgets import QApplication
    from kestrelui.platform.offscreen import OffscreenPlatform, OffscreenWindow

    if example.parent.name == "qt6_style":
        from kestrelui.compat import install

        install(("PyQt6", "PySide6"), qtpy=False)

    init, flush, destroy = OffscreenPlatform.__init__, OffscreenWindow.flush, OffscreenWindow.destroy
    app_init = QApplication.__init__
    windows = set()
    first_frames = {}
    best = None

    def configure(platform, _requested_dpr=1.0, *args, **kwargs):
        kwargs.pop("dpr", None)
        init(platform, dpr, *args, **kwargs)

    def configure_palette(app, *args, **kwargs):
        app_init(app, *args, **kwargs)
        if palette:
            app.setPalette(kestrelDarkPalette() if palette == "dark" else kestrelLightPalette())

    def present(window, dirty):
        flush(window, dirty)
        windows.add(window)
        if theme and window not in first_frames:
            first_frames[window] = window.grab()

    def remember(window):
        nonlocal best
        if window in windows:
            frame = first_frames.pop(window) if theme else window.grab()
            windows.remove(window)
            if frame is not None:
                # Prefer ordinary windows to popups, then area, then creation order.
                key = window.kind.name not in {"POPUP", "TOOLTIP"}, frame.width() * frame.height(), -window.id
                if best is None or key > best[0]:
                    best = key, frame, window.devicePixelRatio()

    def close(window):
        remember(window)
        destroy(window)

    OffscreenPlatform.__init__ = configure
    OffscreenWindow.flush = present
    OffscreenWindow.destroy = close
    QApplication.__init__ = configure_palette
    previous_argv, previous_path = sys.argv, sys.path[:]
    sys.argv = [str(example), "--frames", "8"]
    if theme:
        sys.argv.extend(("--theme", theme))
    sys.path.insert(0, str(example.parent))
    try:
        try:
            runpy.run_path(str(example), run_name="__main__")
        except SystemExit as status:
            if status.code not in (None, 0):
                raise
        for window in list(windows):
            remember(window)
    finally:
        OffscreenPlatform.__init__ = init
        OffscreenWindow.flush = flush
        OffscreenWindow.destroy = destroy
        QApplication.__init__ = app_init
        sys.argv, sys.path[:] = previous_argv, previous_path
    if best is None or best[2] != dpr:
        raise RuntimeError(f"{example.name} did not present an offscreen frame at DPR {dpr}")
    frame = best[1]
    pixels = frame.toarray().reshape(-1, 4)
    if not (pixels != pixels[0]).any():
        raise RuntimeError(f"{example.name} presented a blank frame")
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.save(str(output))


def main():
    """Set headless defaults before importing any toolkit modules."""
    os.environ.pop("DISPLAY", None)
    os.environ.pop("WAYLAND_DISPLAY", None)
    os.environ.update(SDL_VIDEODRIVER="offscreen", KESTRELUI_PLATFORM="offscreen", KESTRELUI_ANIMATIONS="0")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dpr", type=int, choices=(1, 2), default=2)
    parser.add_argument("--palette", choices=("light", "dark"))
    parser.add_argument("--theme", help="select a theme switcher theme and capture before it advances")
    args = parser.parse_args()
    capture(args.example.resolve(), args.output, dpr=args.dpr, palette=args.palette, theme=args.theme)


if __name__ == "__main__":
    main()
