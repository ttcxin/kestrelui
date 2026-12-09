"""Run an example against an isolated offscreen platform and save its frame."""

import os
from pathlib import Path
import runpy
import sys


def capture(example, output):
    """Run the normal example entry point and record its largest presented window."""
    from kiteui.platform.offscreen import OffscreenPlatform, OffscreenWindow

    init, flush, destroy = OffscreenPlatform.__init__, OffscreenWindow.flush, OffscreenWindow.destroy
    windows = set()
    best = None

    def configure(platform, dpr=2.0, *args, **kwargs):
        init(platform, dpr, *args, **kwargs)

    def present(window, dirty):
        flush(window, dirty)
        windows.add(window)

    def remember(window):
        nonlocal best
        if window in windows:
            frame = window.grab()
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
    sys.argv = [str(example), "--frames", "8"]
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
    if best is None or best[2] != 2.0:
        raise RuntimeError(f"{example.name} did not present an offscreen frame at DPR 2")
    frame = best[1]
    pixels = frame.toarray().reshape(-1, 4)
    if not (pixels != pixels[0]).any():
        raise RuntimeError(f"{example.name} presented a blank frame")
    frame.save(str(output))


def main():
    """Set headless defaults before importing any toolkit modules."""
    os.environ.pop("DISPLAY", None)
    os.environ.pop("WAYLAND_DISPLAY", None)
    os.environ.update(SDL_VIDEODRIVER="offscreen", KITEUI_PLATFORM="offscreen", KITEUI_ANIMATIONS="0")
    capture(Path(sys.argv[1]), Path(sys.argv[2]))


if __name__ == "__main__":
    main()
