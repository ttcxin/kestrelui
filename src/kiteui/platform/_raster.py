"""Raster allocation and dirty-region clipping shared by both backends."""

from collections.abc import Iterable, Iterator

import skia

from .base import _Rect


def _make_surface(w: int, h: int) -> skia.Surface:
    info = skia.ImageInfo.Make(w, h, skia.kBGRA_8888_ColorType, skia.kPremul_AlphaType)
    surface = skia.Surface.MakeRaster(info)
    if surface is None:
        raise RuntimeError(f"Could not allocate a {w} x {h} raster surface")
    return surface


def _clipped_rects(rects: Iterable[_Rect], width: int, height: int) -> Iterator[_Rect]:
    for x, y, w, h in rects:
        left, top = max(0, x), max(0, y)
        right, bottom = min(width, x + w), min(height, y + h)
        if left < right and top < bottom:
            yield left, top, right - left, bottom - top
