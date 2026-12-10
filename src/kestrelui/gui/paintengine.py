"""Paint-engine metadata and minimal callbacks for custom devices."""

from enum import IntEnum, IntFlag

from kestrelui.core._signedflag import _SignedFlag
from kestrelui.core import QPoint, Qt

from .brush import QBrush
from .font import QFont
from .pen import QPen
from .transform import QTransform


class QPaintEngine:
    """Base interface for an engine that receives painter operations."""

    class Type(IntEnum):
        """Renderer types including the user-defined range."""

        (X11, Windows, QuickDraw, CoreGraphics, MacPrinter, QWindowSystem,
         PostScript, OpenGL, Picture, SVG, Raster, Direct3D, Pdf,
         OpenVG, OpenGL2, PaintBuffer, Blitter) = range(17)
        Svg = SVG
        User = 50
        MaxUser = 100
        Direct2D = 17

    class PaintEngineFeature(_SignedFlag):
        """Drawing operations an engine can perform directly."""

        PrimitiveTransform = 1
        PatternTransform = 2
        PixmapTransform = 4
        PatternBrush = 8
        LinearGradientFill = 16
        RadialGradientFill = 32
        ConicalGradientFill = 64
        AlphaBlend = 128
        PorterDuff = 256
        PainterPaths = 512
        Antialiasing = 1024
        BrushStroke = 2048
        ConstantOpacity = 4096
        MaskedBrush = 8192
        PerspectiveTransform = 16384
        BlendModes = 32768
        ObjectBoundingModeGradients = 65536
        RasterOpModes = 131072
        PaintOutsidePaintEvent = 0x20000000
        AllFeatures = -1

    class DirtyFlag(IntFlag):
        """Fields changed in a painter state snapshot."""

        DirtyPen = 1
        DirtyBrush = 2
        DirtyBrushOrigin = 4
        DirtyFont = 8
        DirtyBackground = 16
        DirtyBackgroundMode = 32
        DirtyTransform = 64
        DirtyClipRegion = 128
        DirtyClipPath = 256
        DirtyHints = 512
        DirtyCompositionMode = 1024
        DirtyClipEnabled = 2048
        DirtyOpacity = 4096
        AllDirty = 0xffff

    class PolygonDrawMode(IntEnum):
        """Fill or outline mode for polygons."""

        OddEvenMode, WindingMode, ConvexMode, PolylineMode = range(4)

    PaintEngineFeatures = PaintEngineFeature
    DirtyFlags = DirtyFlag
    for _enum in (Type, PaintEngineFeature, DirtyFlag, PolygonDrawMode):
        locals().update(_enum.__members__)

    def __init__(self, caps=0):
        if type(self) is QPaintEngine:
            raise TypeError("QPaintEngine is abstract")
        self._features = self.PaintEngineFeature(caps)
        self._active = False
        self._device = self._painter = None

    def type(self):
        """Return the backend type or a user-defined type ID."""
        raise NotImplementedError

    def hasFeature(self, feature):
        """Return whether all requested feature bits are supported."""
        return self._features & feature == feature

    def begin(self, pdev):
        """Start processing operations on the supplied device."""
        raise NotImplementedError

    def end(self):
        """Finish processing operations on the device."""
        raise NotImplementedError

    def isActive(self):
        """Return whether this engine is currently painting."""
        return self._active

    def setActive(self, state):
        """Set the engine's active flag."""
        self._active = bool(state)

    def paintDevice(self):
        """Return the device associated with the engine."""
        return self._device

    def setPaintDevice(self, device):
        """Associate the engine with a paint device."""
        self._device = device

    def painter(self):
        """Return the painter using this engine while it is active."""
        return self._painter

    def updateState(self, state):
        """Accept a painter state snapshot."""
        raise NotImplementedError

    def drawPixmap(self, r, pm, sr):
        """Paint a source rectangle of a pixmap into the target rectangle."""
        raise NotImplementedError

    def drawTextItem(self, p, textItem):
        """Handle a laid-out piece of text at its baseline origin."""


class _KestrelPaintEngine(QPaintEngine):
    def __init__(self, device, type_):
        features = (self.PrimitiveTransform | self.PatternTransform | self.PixmapTransform
                    | self.PatternBrush | self.LinearGradientFill | self.RadialGradientFill
                    | self.ConicalGradientFill | self.AlphaBlend | self.PainterPaths
                    | self.Antialiasing | self.BrushStroke | self.ConstantOpacity
                    | self.PerspectiveTransform | self.ObjectBoundingModeGradients)
        if type_ in (self.Raster, self.User):
            features |= self.PorterDuff | self.BlendModes
        super().__init__(features)
        self._device, self._type = device, self.Type(type_)

    def type(self):
        return self._type

    def isActive(self):
        return self._device.paintingActive()


class QPaintEngineState:
    """A snapshot of painter settings passed to a custom paint engine."""

    def __init__(self, painter=None):
        if painter is None:
            raise TypeError("QPaintEngineState is supplied by QPainter")
        self._painter = painter
        self._pen, self._brush, self._font = painter.pen(), painter.brush(), painter.font()
        self._background = painter.background()
        self._origin = painter.brushOrigin()
        self._opacity, self._transform = painter.opacity(), painter.combinedTransform()
        self._background_mode, self._composition = painter.backgroundMode(), painter.compositionMode()
        self._hints, self._clipped = painter.renderHints(), painter.hasClipping()
        self._path, self._region = painter.clipPath(), painter.clipRegion()

    def painter(self):
        """Return the painter that supplied this state."""
        return self._painter

    def state(self):
        """Return dirty flags covering the supplied settings."""
        return QPaintEngine.AllDirty

    def pen(self):
        """Return the active pen."""
        return QPen(self._pen)

    def brush(self):
        """Return the active brush."""
        return QBrush(self._brush)

    def brushOrigin(self):
        """Return the brush pattern origin."""
        return QPoint(self._origin)

    def font(self):
        """Return the active font."""
        return QFont(self._font)

    def backgroundBrush(self):
        """Return the background brush."""
        return QBrush(self._background)

    def backgroundMode(self):
        """Return the background opacity mode."""
        return self._background_mode

    def transform(self):
        """Return the device transform."""
        return QTransform(self._transform)

    def opacity(self):
        """Return the painter opacity."""
        return self._opacity

    def compositionMode(self):
        """Return the composition mode."""
        return self._composition

    def renderHints(self):
        """Return the requested rendering hints."""
        return self._hints

    def isClipEnabled(self):
        """Return whether clipping is enabled."""
        return self._clipped

    def clipOperation(self):
        """Return the operation that represents the combined clip."""
        return Qt.ReplaceClip if self._clipped else Qt.NoClip

    def clipPath(self):
        """Return the current clip as a path."""
        from .path import QPainterPath

        return QPainterPath(self._path)

    def clipRegion(self):
        """Return the current clip as a region."""
        from .region import QRegion

        return QRegion(self._region)


class QTextItem:
    """Text and metrics delivered to a custom engine's text callback."""

    class RenderFlag(IntFlag):
        """Direction and text decoration flags."""

        RightToLeft = 1
        Overline = 16
        Underline = 32
        StrikeOut = 64

    RenderFlags = RenderFlag
    locals().update(RenderFlag.__members__)

    def __init__(self, text="", font=None, width=0., ascent=0., descent=0., flags=0):
        self._text, self._font = text, QFont() if font is None else QFont(font)
        self._width, self._ascent, self._descent, self._flags = width, ascent, descent, self.RenderFlag(flags)

    def text(self):
        """Return the text for this item."""
        return self._text

    def font(self):
        """Return the font associated with this item."""
        return QFont(self._font)

    def width(self):
        """Return the item's horizontal advance."""
        return self._width

    def ascent(self):
        """Return the ascent above the baseline."""
        return self._ascent

    def descent(self):
        """Return the descent below the baseline."""
        return self._descent

    def renderFlags(self):
        """Return direction and decoration flags."""
        return self._flags
