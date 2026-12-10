"""RGB profiles and Skia-backed conversion of straight RGBA pixels."""

from enum import IntEnum
from functools import lru_cache
import math
import struct
import zlib

import skia

from kestrelui._lazy import exports as _exports
from kestrelui.core import QByteArray

from .color import QColor


__getattr__, __dir__ = _exports(globals(), aliases={"np": ("numpy", None)}, wildcard=True)


class _Named(IntEnum):
    """Standard RGB working spaces."""

    SRgb = 1
    SRgbLinear = 2
    AdobeRgb = 3
    DisplayP3 = 4
    ProPhotoRgb = 5


class _Primaries(IntEnum):
    """Recognized groups of RGB chromaticities."""

    Custom = 0
    SRgb = 1
    AdobeRgb = 2
    DciP3D65 = 3
    ProPhotoRgb = 4


class _Transfer(IntEnum):
    """Transfer curves from encoded values to linear light."""

    Custom = 0
    Linear = 1
    Gamma = 2
    SRgb = 3
    ProPhotoRgb = 4


_GAMUTS = {
    _Primaries.SRgb: skia.cms.Matrix3x3.kSRGB,
    _Primaries.AdobeRgb: skia.cms.Matrix3x3.kAdobeRGB,
    _Primaries.DciP3D65: skia.cms.Matrix3x3.kDisplayP3,
    _Primaries.ProPhotoRgb: skia.cms.Matrix3x3([
        .7976749, .1351917, .0313534, .2880402, .7118741, .0000857, 0., 0., .8252100,
    ]),
}
_NAMED = {
    _Named.SRgb: (_Primaries.SRgb, _Transfer.SRgb, 2.4),
    _Named.SRgbLinear: (_Primaries.SRgb, _Transfer.Linear, 1.),
    _Named.AdobeRgb: (_Primaries.AdobeRgb, _Transfer.Gamma, 563 / 256),
    _Named.DisplayP3: (_Primaries.DciP3D65, _Transfer.SRgb, 2.4),
    _Named.ProPhotoRgb: (_Primaries.ProPhotoRgb, _Transfer.ProPhotoRgb, 1.8),
}
_CURVES = {
    _Transfer.Linear: skia.cms.TransferFunction.kLinear,
    _Transfer.SRgb: skia.cms.TransferFunction.kSRGB,
    _Transfer.ProPhotoRgb: skia.cms.TransferFunction([1.8, 1., 0., 1 / 16, 1 / 32, 0., 0.]),
}


def _chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))


def _icc_png(profile):
    """Carry an ICC profile in a one-pixel PNG for Skia's codec."""
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + _chunk(b"iCCP", b"RGB\0\0" + zlib.compress(profile))
            + _chunk(b"IDAT", zlib.compress(b"\0\0\0\0")) + _chunk(b"IEND", b""))


def _srgb_profile():
    # Skia's PNG encoder uses the sRGB marker for this space, so emit a
    # compact matrix/parametric-curve ICC profile for callers that need ICC.
    def fixed(values):
        return b"".join(struct.pack(">i", round(x * 65536)) for x in values)

    def xyz(values):
        return b"XYZ \0\0\0\0" + fixed(values)

    white = (.9642, 1., .8249)
    curve = b"para\0\0\0\0\0\x03\0\0" + fixed((2.4, 1 / 1.055, .055 / 1.055, 1 / 12.92, .04045))
    tags = {b"wtpt": xyz(white), b"rXYZ": xyz((.4360747, .2225045, .0139322)),
            b"gXYZ": xyz((.3850649, .7168786, .0971045)),
            b"bXYZ": xyz((.1430804, .0606169, .7141733)),
            b"rTRC": curve, b"gTRC": curve, b"bTRC": curve}
    header = bytearray(128)
    header[8:24] = b"\x04\x30\0\0mntrRGB XYZ "
    header[24:36] = struct.pack(">6H", 2026, 1, 1, 0, 0, 0)
    header[36:40] = b"acsp"
    header[68:80] = fixed(white)
    table = bytearray(struct.pack(">I", len(tags)))
    payloads = bytearray()
    start = len(header) + 4 + 12 * len(tags)
    for sig, payload in tags.items():
        table += struct.pack(">4sII", sig, start + len(payloads), len(payload))
        payloads += payload + b"\0" * (-len(payload) % 4)
    struct.pack_into(">I", header, 0, start + len(payloads))
    return bytes(header + table + payloads)


def _png_profile(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return b""
    pos = 8
    while pos + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, pos)
        if length > len(data) - pos - 12 or kind in (b"IDAT", b"IEND"):
            break
        if kind == b"iCCP":
            _, separator, payload = data[pos + 8:pos + 8 + length].partition(b"\0")
            if separator and payload.startswith(b"\0"):
                decoder = zlib.decompressobj()
                try:
                    profile = decoder.decompress(payload[1:], 16 * 1024 * 1024)
                    if decoder.eof:
                        return profile
                except zlib.error:
                    pass
            break
        pos += 12 + length
    return b""


def _export_profile(color_space):
    import numpy as np

    if color_space.isSRGB():
        return _srgb_profile()
    tile = np.zeros((1, 1, 4), np.uint8)
    image = skia.Image.fromarray(tile, skia.kRGBA_8888_ColorType, colorSpace=color_space)
    encoded = image.encodeToData(skia.kPNG, 100)
    return _png_profile(bytes(encoded)) if encoded is not None else b""


@lru_cache(maxsize=len(_Named))
def _named_profile(named):
    return _export_profile(QColorSpace(named)._space)


def _custom_gamut(points):
    import numpy as np

    def xyz(point):
        x, y = point.x(), point.y()
        if y <= 0 or not math.isfinite(x + y):
            raise ValueError("invalid xy chromaticity")
        return np.array((x / y, 1., (1 - x - y) / y))

    white, *primaries = map(xyz, points)
    rgb = np.column_stack(primaries)
    # Bradford chromatic adaptation to the D50 ICC connection space.
    bradford = np.array(((.8951, .2664, -.1614), (-.7502, 1.7135, .0367), (.0389, -.0685, 1.0296)))
    adapt = np.linalg.solve(bradford, (bradford @ np.array((.9642, 1., .8249)) / (bradford @ white))[:, None] * bradford)
    return skia.cms.Matrix3x3((adapt @ (rgb * np.linalg.solve(rgb, white))).ravel().tolist())


class QColorSpace:
    """An RGB gamut and transfer curve, optionally loaded from an ICC profile."""

    NamedColorSpace = _Named
    Primaries = _Primaries
    TransferFunction = _Transfer
    locals().update(_Named.__members__)

    def __init__(self, *args):
        self._space = self._matrix = None
        self._primaries, self._transfer, self._gamma = _Primaries.Custom, _Transfer.Custom, 0.
        self._profile = b""
        if not args:
            return
        if len(args) == 1:
            source = args[0]
            if isinstance(source, QColorSpace):
                self.__dict__.update(source.__dict__)
                return
            self._primaries, self._transfer, self._gamma = _NAMED[_Named(source)]
            self._matrix = _GAMUTS[self._primaries]
        elif len(args) in (2, 3):
            self._primaries = _Primaries(args[0])
            self._matrix = _GAMUTS.get(self._primaries)
            self._transfer, self._gamma = self._curve_args(*args[1:])
        elif len(args) in (5, 6):
            import numpy as np


            try:
                self._matrix = _custom_gamut(args[:4])
            except (ValueError, np.linalg.LinAlgError):
                return
            self._transfer, self._gamma = self._curve_args(*args[4:])
        else:
            raise TypeError("expected a named color space, RGB primaries, or xy chromaticities")
        self._rebuild()

    @staticmethod
    def _curve_args(transfer, gamma=0.):
        if isinstance(transfer, float):
            return _Transfer.Gamma, transfer
        transfer = _Transfer(transfer)
        return transfer, float(gamma) or {_Transfer.Linear: 1., _Transfer.SRgb: 2.4,
                                         _Transfer.ProPhotoRgb: 1.8}.get(transfer, 0.)

    def _rebuild(self):
        curve = _CURVES.get(self._transfer)
        if self._transfer == _Transfer.Gamma and self._gamma > 0 and math.isfinite(self._gamma):
            curve = skia.cms.TransferFunction([self._gamma, 1., 0., 0., 0., 0., 0.])
        self._space = skia.ColorSpace.MakeRGB(curve, self._matrix) if curve is not None and self._matrix is not None else None
        self._profile = b""

    @classmethod
    def _from_skia(cls, space, profile=b""):
        if space is None:
            return cls()
        if space.isSRGB() and not profile:
            return cls(cls.SRgb)
        for named in _Named:
            candidate = cls(named)
            if skia.ColorSpace.Equals(space, candidate._space) or profile and profile == _named_profile(named):
                candidate._profile = profile
                return candidate
        result = cls()
        result._space, result._profile = space, profile
        matrix = skia.cms.Matrix3x3([0.] * 9)
        if space.toXYZD50(matrix):
            result._matrix = matrix
        return result

    @classmethod
    def fromIccProfile(cls, iccProfile):
        """Load RGB ICC data understood by Skia, or return an invalid space."""
        profile = bytes(iccProfile)
        if len(profile) < 132 or profile[36:40] != b"acsp" or profile[16:20] != b"RGB ":
            return cls()
        length = int.from_bytes(profile[:4], "big")
        if not 132 <= length <= len(profile):
            return cls()
        count = int.from_bytes(profile[128:132], "big")
        if count == 0 or count > (length - 132) // 12:
            return cls()
        for _, offset, size in struct.iter_unpack(">4sII", profile[132:132 + count * 12]):
            if offset < 132 + count * 12 or offset + size > length:
                return cls()
        try:
            codec = skia.Codec.MakeFromData(_icc_png(profile[:length]))
            if codec is None:
                return cls()
            return cls._from_skia(codec.getInfo().colorSpace(), profile[:length])
        except (RuntimeError, ValueError):
            return cls()

    def iccProfile(self):
        """Return a binary ICC profile if the color space can be serialized."""
        if not self._profile and self.isValid():
            self._profile = _export_profile(self._space)
        return QByteArray(self._profile)

    def isValid(self):
        """Return whether the profile can be used for conversion."""
        return self._space is not None

    def primaries(self):
        """Return the recognized RGB primaries or Custom."""
        return self._primaries

    def transferFunction(self):
        """Return the recognized transfer curve or Custom."""
        return self._transfer

    def gamma(self):
        """Return the gamma parameter associated with the transfer curve."""
        return self._gamma

    def setPrimaries(self, *args):
        """Change the named primaries or set four xy chromaticities."""
        if len(args) == 1:
            self._primaries = _Primaries(args[0])
            self._matrix = _GAMUTS.get(self._primaries)
        elif len(args) == 4:
            self._matrix = _custom_gamut(args)
            self._primaries = _Primaries.Custom
        else:
            raise TypeError("expected named primaries or four chromaticities")
        self._rebuild()

    def setTransferFunction(self, transferFunction, gamma=0.):
        """Replace the transfer curve and its gamma parameter."""
        self._transfer, self._gamma = self._curve_args(transferFunction, gamma)
        self._rebuild()

    def withTransferFunction(self, transferFunction, gamma=0.):
        """Return a copy with the requested transfer curve."""
        result = QColorSpace(self)
        result.setTransferFunction(transferFunction, gamma)
        return result

    def transformationToColorSpace(self, colorspace):
        """Build a color transform from this profile to the destination."""
        return QColorTransform(self, colorspace)

    def __eq__(self, other):
        if not isinstance(other, QColorSpace):
            return NotImplemented
        if self._space is None or other._space is None:
            return self._space is other._space
        if skia.ColorSpace.Equals(self._space, other._space):
            return True
        if self._profile or other._profile:
            return bool(self.iccProfile()) and self.iccProfile() == other.iccProfile()
        return False


class QColorTransform:
    """Skia conversion between two color spaces."""

    def __init__(self, source=None, target=None):
        if isinstance(source, QColorTransform):
            target, source = source._target, source._source
        self._source = QColorSpace() if source is None else QColorSpace(source)
        self._target = QColorSpace() if target is None else QColorSpace(target)

    def isIdentity(self):
        """Return whether the transform leaves component values unchanged."""
        return not self._source.isValid() or not self._target.isValid() or self._source == self._target

    def _rgba(self, data):
        import numpy as np

        if self.isIdentity():
            return data
        pixels = skia.Image.fromarray(np.ascontiguousarray(data), skia.kRGBA_8888_ColorType,
                                      skia.kUnpremul_AlphaType, self._source._space)
        return pixels.toarray(colorType=skia.kRGBA_8888_ColorType,
                              alphaType=skia.kUnpremul_AlphaType, colorSpace=self._target._space)

    def map(self, color):
        """Convert a QColor or packed ARGB value to the destination profile."""
        import numpy as np

        packed = not isinstance(color, QColor)
        source = QColor.fromRgba(color) if packed else color
        if self.isIdentity() or not source.isValid():
            return color if packed else QColor(source)
        rgba = np.array([[source.getRgb()]], dtype=np.uint8)
        converted = QColor(*map(int, self._rgba(rgba)[0, 0]))
        return converted.rgba() if packed else converted
