"""Select a KiteUI window system backend."""

from __future__ import annotations

import os
from math import isfinite

from .base import PlatformIntegration


def createPlatform(name: str | None = None) -> PlatformIntegration:
    """Create the named, configured, or default SDL2 platform."""
    selected = name if name is not None else os.environ.get("KITEUI_PLATFORM", "sdl2")
    if selected == "offscreen":
        from .offscreen import OffscreenPlatform

        try:
            scale = float(os.environ.get("QT_SCALE_FACTOR", ""))
        except ValueError:
            return OffscreenPlatform()
        return OffscreenPlatform(dpr=scale) if isfinite(scale) and scale > 0 else OffscreenPlatform()
    if selected == "sdl2":
        from .sdl2.backend import SdlPlatform

        return SdlPlatform()
    raise ValueError(f"Unknown KiteUI platform {selected!r}; expected 'sdl2' or 'offscreen'")
