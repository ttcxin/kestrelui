"""Read APNG frame boundaries and compose still PNG frames decoded by Skia."""

from dataclasses import dataclass, field
import struct
from zlib import crc32

import numpy as np
import skia


SIGNATURE = b"\x89PNG\r\n\x1a\n"


def chunks(data):
    """Yield PNG chunk tags and payloads up to the end of the stream."""
    offset = len(SIGNATURE)
    while offset + 12 <= len(data):
        length, tag = struct.unpack_from(">I4s", data, offset)
        end = offset + length + 12
        if end > len(data) or tag == b"IEND":
            return
        yield tag, data[offset + 8:end - 4]
        offset = end


def chunk(tag, data):
    payload = tag + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", crc32(payload))


@dataclass
class _Frame:
    width: int
    height: int
    x: int
    y: int
    delay: int
    dispose: int
    blend: int
    compressed: list = field(default_factory=list)


class _AnimatedPng:
    def __init__(self, data):
        self.frames = []
        self._header = data[16:29]
        self._global = []
        self._prior = None
        self.size = struct.unpack(">II", self._header[:8])
        count = 0
        seen_data = False
        frame = None
        for tag, payload in chunks(data):
            if tag == b"acTL":
                count, plays = struct.unpack(">II", payload)
                self.repeats = plays - 1 if plays else -1
            elif tag == b"fcTL":
                _, w, h, x, y, numerator, denominator, disposal, blend = struct.unpack(">IIIIIHHBB", payload)
                if not w or not h or x + w > self.size[0] or y + h > self.size[1] or disposal > 2 or blend > 1:
                    raise ValueError("Invalid APNG frame rectangle or composition")
                delay = round(numerator * 1000 / (denominator or 100))
                frame = _Frame(w, h, x, y, delay, disposal, blend)
                self.frames.append(frame)
            elif tag in (b"IDAT", b"fdAT"):
                seen_data = True
                if frame is not None:
                    frame.compressed.append(payload if tag == b"IDAT" else payload[4:])
            elif tag != b"IHDR" and not seen_data:
                self._global.append(chunk(tag, payload))
        if not count or count != len(self.frames) or any(not frame.compressed for frame in self.frames):
            raise ValueError("Incomplete APNG frame sequence")

    def _pixels(self, frame):
        header = chunk(b"IHDR", struct.pack(">II", frame.width, frame.height) + self._header[8:])
        image = b"".join((SIGNATURE, header, *self._global,
                          *(chunk(b"IDAT", data) for data in frame.compressed), chunk(b"IEND", b"")))
        codec = skia.Codec.MakeFromData(image)
        info = skia.ImageInfo.Make(frame.width, frame.height, skia.kRGBA_8888_ColorType,
                                   skia.kUnpremul_AlphaType)
        pixels = np.empty((frame.height, frame.width, 4), dtype=np.uint8)
        if codec.getPixels(info, pixels, frame.width * 4) != skia.Codec.kSuccess:
            raise ValueError("Invalid APNG frame pixels")
        return pixels

    def decode(self, index):
        if self._prior is not None and self._prior[0] < index:
            start, canvas = self._prior[0] + 1, self._prior[1].copy()
        else:
            start = 0
            canvas = np.zeros((self.size[1], self.size[0], 4), dtype=np.uint8)
        for i in range(start, index + 1):
            frame = self.frames[i]
            region = canvas[frame.y:frame.y + frame.height, frame.x:frame.x + frame.width]
            pixels = self._pixels(frame)
            previous = region.copy() if frame.dispose == 2 else None
            if frame.blend:
                foreground = pixels[..., 3:] / 255.
                background = region[..., 3:] / 255. * (1 - foreground)
                alpha = foreground + background
                rgb = pixels[..., :3] * foreground + region[..., :3] * background
                region[..., :3] = np.rint(np.divide(rgb, alpha, out=np.zeros_like(rgb), where=alpha != 0))
                region[..., 3:] = np.rint(alpha * 255)
            else:
                region[...] = pixels
            if i == index:
                result = canvas.copy()
            if frame.dispose == 1:
                region.fill(0)
            elif previous is not None:
                region[...] = previous
        self._prior = index, canvas
        return result


def animation(data):
    """Inspect a PNG for an animation control chunk before the first image data."""
    if data.startswith(SIGNATURE):
        for tag, _ in chunks(data):
            if tag == b"acTL":
                return _AnimatedPng(data)
            if tag == b"IDAT":
                break
    return None
