"""Channel descriptors for raster images."""

from enum import IntEnum
import sys


class QPixelFormat:
    """A value describing channel widths and storage order."""

    class ColorModel(IntEnum):
        """The pixel's color model."""

        RGB, BGR, Indexed, Grayscale, CMYK, HSL, HSV, YUV, Alpha = range(9)

    class AlphaUsage(IntEnum):
        """Whether the alpha channel carries opacity."""

        UsesAlpha, IgnoresAlpha = range(2)

    class AlphaPosition(IntEnum):
        """Position of the alpha slot relative to the color channels."""

        AtBeginning, AtEnd = range(2)

    class AlphaPremultiplied(IntEnum):
        """Whether stored colors are premultiplied by opacity."""

        NotPremultiplied, Premultiplied = range(2)

    class TypeInterpretation(IntEnum):
        """Primitive type used to read a pixel."""

        UnsignedInteger, UnsignedShort, UnsignedByte, FloatingPoint = range(4)

    class ByteOrder(IntEnum):
        """Byte order for channels stored together in an integer."""

        LittleEndian, BigEndian, CurrentSystemEndian = range(3)

    class YUVLayout(IntEnum):
        """Formats for luma and chroma storage."""

        (YUV444, YUV422, YUV411, YUV420P, YUV420SP, YV12, UYVY, YUYV,
         NV12, NV21, IMC1, IMC2, IMC3, IMC4, Y8, Y16) = range(16)

    for _enum in (ColorModel, AlphaUsage, AlphaPosition, AlphaPremultiplied,
                  TypeInterpretation, ByteOrder, YUVLayout):
        locals().update(_enum.__members__)

    def __init__(self, colorModel=RGB, firstSize=0, secondSize=0, thirdSize=0,
                 fourthSize=0, fifthSize=0, alphaSize=0, alphaUsage=IgnoresAlpha,
                 alphaPosition=AtBeginning, premultiplied=NotPremultiplied,
                 typeInterpretation=UnsignedInteger, byteOrder=CurrentSystemEndian, subEnum=0):
        if isinstance(colorModel, QPixelFormat):
            self.__dict__.update(colorModel.__dict__)
            return
        self._model = self.ColorModel(colorModel)
        self._sizes = tuple(map(int, (firstSize, secondSize, thirdSize, fourthSize, fifthSize, alphaSize)))
        if not all(0 <= size <= 63 for size in self._sizes):
            raise ValueError("channel sizes must be between 0 and 63 bits")
        self._usage = self.AlphaUsage(alphaUsage)
        self._position = self.AlphaPosition(alphaPosition)
        self._premultiplied = self.AlphaPremultiplied(premultiplied)
        self._interpretation = self.TypeInterpretation(typeInterpretation)
        if byteOrder == self.CurrentSystemEndian:
            byteOrder = self.LittleEndian if sys.byteorder == "little" else self.BigEndian
        self._order = self.ByteOrder(byteOrder)
        self._sub = int(subEnum)

    def colorModel(self):
        """Return the color model."""
        return self._model

    def channelCount(self):
        """Count channels with a nonzero storage width."""
        return sum(size != 0 for size in self._sizes)

    def bitsPerPixel(self):
        """Return the number of stored bits per pixel."""
        if self._model == self.YUV:
            return (24, 16, 12, 12, 12, 12, 16, 16, 12, 12, 12, 12, 12, 12, 8, 16)[self._sub]
        return sum(self._sizes)

    def alphaUsage(self):
        """Return whether the alpha slot describes opacity."""
        return self._usage

    def alphaPosition(self):
        """Return where alpha is stored relative to the colors."""
        return self._position

    def premultiplied(self):
        """Return whether the color components are premultiplied."""
        return self._premultiplied

    def typeInterpretation(self):
        """Return the type used to read the stored pixel."""
        return self._interpretation

    def byteOrder(self):
        """Return the storage byte order."""
        return self._order

    def subEnum(self):
        """Return the format-specific layout identifier."""
        return self._sub

    def yuvLayout(self):
        """Return the YUV layout identifier."""
        return self.YUVLayout(self._sub)

    def __eq__(self, other):
        if not isinstance(other, QPixelFormat):
            return NotImplemented
        return self.__dict__ == other.__dict__


def _channel_accessor(name, index):
    def size(self):
        return self._sizes[index]

    size.__name__ = name + "Size"
    size.__doc__ = f"Return the number of bits in the {name} channel."
    return size


for _index, _channels in enumerate((
    "red cyan hue brightness", "green magenta saturation", "blue yellow lightness", "black", "", "alpha",
)):
    for _name in _channels.split():
        _method = _channel_accessor(_name, _index)
        setattr(QPixelFormat, _method.__name__, _method)
