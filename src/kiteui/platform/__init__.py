"""Select a KiteUI window system backend."""

from __future__ import annotations

import os

from .base import PlatformIntegration


def createPlatform(name: str | None = None) -> PlatformIntegration:
    """Create the named, configured, or default SDL2 platform."""
    selected = name if name is not None else os.environ.get("KITEUI_PLATFORM", "sdl2")
    if selected == "offscreen":
        from .offscreen import OffscreenPlatform

        return OffscreenPlatform()
    if selected == "sdl2":
        from .sdl2.backend import SdlPlatform

        return SdlPlatform()
    raise ValueError(f"Unknown KiteUI platform {selected!r}; expected 'sdl2' or 'offscreen'")
