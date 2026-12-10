"""Fill brushes and Skia-backed gradient shaders."""

import copy
import math
from enum import IntEnum
from functools import lru_cache

import skia

from kestrelui._lazy import exports as _exports
from kestrelui.core import QPointF, Qt

from .color import QColor
from .image import QImage, QPixmap, _sampling
from .transform import QTransform


__getattr__, __dir__ = _exports(globals(), aliases={"np": ("numpy", None)}, wildcard=True)


_GRADIENT_STYLES = (Qt.LinearGradientPattern, Qt.RadialGradientPattern, Qt.ConicalGradientPattern)
_TILE_MODES = (skia.TileMode.kClamp, skia.TileMode.kMirror, skia.TileMode.kRepeat)


def _point(args):
    return QPointF(args[0]) if len(args) == 1 else QPointF(*args)


class QGradient:
    """Shared gradient stops, spread and coordinate settings."""

    __slots__ = ("_stops", "_spread", "_coordinates", "_preset_line")

    class Preset(IntEnum):
        """Names of the built-in linear gradient palettes."""

        WarmFlame = 1
        NightFade = 2
        SpringWarmth = 3
        JuicyPeach = 4
        YoungPassion = 5
        LadyLips = 6
        SunnyMorning = 7
        RainyAshville = 8
        FrozenDreams = 9
        WinterNeva = 10
        DustyGrass = 11
        TemptingAzure = 12
        HeavyRain = 13
        AmyCrisp = 14
        MeanFruit = 15
        DeepBlue = 16
        RipeMalinka = 17
        CloudyKnoxville = 18
        MalibuBeach = 19
        NewLife = 20
        TrueSunset = 21
        MorpheusDen = 22
        RareWind = 23
        NearMoon = 24
        WildApple = 25
        SaintPetersburg = 26
        PlumPlate = 28
        EverlastingSky = 29
        HappyFisher = 30
        Blessing = 31
        SharpeyeEagle = 32
        LadogaBottom = 33
        LemonGate = 34
        ItmeoBranding = 35
        ZeusMiracle = 36
        OldHat = 37
        StarWine = 38
        HappyAcid = 41
        AwesomePine = 42
        NewYork = 43
        ShyRainbow = 44
        MixedHopes = 46
        FlyHigh = 47
        StrongBliss = 48
        FreshMilk = 49
        SnowAgain = 50
        FebruaryInk = 51
        KindSteel = 52
        SoftGrass = 53
        GrownEarly = 54
        SharpBlues = 55
        ShadyWater = 56
        DirtyBeauty = 57
        GreatWhale = 58
        TeenNotebook = 59
        PoliteRumors = 60
        SweetPeriod = 61
        WideMatrix = 62
        SoftCherish = 63
        RedSalvation = 64
        BurningSpring = 65
        NightParty = 66
        SkyGlider = 67
        HeavenPeach = 68
        PurpleDivision = 69
        AquaSplash = 70
        SpikyNaga = 72
        LoveKiss = 73
        CleanMirror = 75
        PremiumDark = 76
        ColdEvening = 77
        CochitiLake = 78
        SummerGames = 79
        PassionateBed = 80
        MountainRock = 81
        DesertHump = 82
        JungleDay = 83
        PhoenixStart = 84
        OctoberSilence = 85
        FarawayRiver = 86
        AlchemistLab = 87
        OverSun = 88
        PremiumWhite = 89
        MarsParty = 90
        EternalConstance = 91
        JapanBlush = 92
        SmilingRain = 93
        CloudyApple = 94
        BigMango = 95
        HealthyWater = 96
        AmourAmour = 97
        RiskyConcrete = 98
        StrongStick = 99
        ViciousStance = 100
        PaloAlto = 101
        HappyMemories = 102
        MidnightBloom = 103
        Crystalline = 104
        PartyBliss = 106
        ConfidentCloud = 107
        LeCocktail = 108
        RiverCity = 109
        FrozenBerry = 110
        ChildCare = 112
        FlyingLemon = 113
        NewRetrowave = 114
        HiddenJaguar = 115
        AboveTheSky = 116
        Nega = 117
        DenseWater = 118
        Seashore = 120
        MarbleWall = 121
        CheerfulCaramel = 122
        NightSky = 123
        MagicLake = 124
        YoungGrass = 125
        ColorfulPeach = 126
        GentleCare = 127
        PlumBath = 128
        HappyUnicorn = 129
        AfricanField = 131
        SolidStone = 132
        OrangeJuice = 133
        GlassWater = 134
        NorthMiracle = 136
        FruitBlend = 137
        MillenniumPine = 138
        HighFlight = 139
        MoleHall = 140
        SpaceShift = 142
        ForestInei = 143
        RoyalGarden = 144
        RichMetal = 145
        JuicyCake = 146
        SmartIndigo = 147
        SandStrike = 148
        NorseBeauty = 149
        AquaGuidance = 150
        SunVeggie = 151
        SeaLord = 152
        BlackSea = 153
        GrassShampoo = 154
        LandingAircraft = 155
        WitchDance = 156
        SleeplessNight = 157
        AngelCare = 158
        CrystalRiver = 159
        SoftLipstick = 160
        SaltMountain = 161
        PerfectWhite = 162
        FreshOasis = 163
        StrictNovember = 164
        MorningSalad = 165
        DeepRelief = 166
        SeaStrike = 167
        NightCall = 168
        SupremeSky = 169
        LightBlue = 170
        MindCrawl = 171
        LilyMeadow = 172
        SugarLollipop = 173
        SweetDessert = 174
        MagicRay = 175
        TeenParty = 176
        FrozenHeat = 177
        GagarinView = 178
        FabledSunset = 179
        PerfectBlue = 180
        NumPresets = 181

    class Type(IntEnum):
        """Identify the shape of a gradient."""

        LinearGradient, RadialGradient, ConicalGradient, NoGradient = range(4)

    class Spread(IntEnum):
        """Control the colours beyond the gradient endpoints."""

        PadSpread, ReflectSpread, RepeatSpread = range(3)

    class CoordinateMode(IntEnum):
        """Select the coordinate space for gradient geometry."""

        LogicalMode, StretchToDeviceMode, ObjectBoundingMode, ObjectMode = range(4)

    LinearGradient, RadialGradient, ConicalGradient, NoGradient = Type
    PadSpread, ReflectSpread, RepeatSpread = Spread
    LogicalMode, StretchToDeviceMode, ObjectBoundingMode, ObjectMode = CoordinateMode
    locals().update(Preset.__members__)
    _type = NoGradient

    def __init__(self, preset=None):
        if isinstance(preset, QGradient):
            self._stops = tuple((position, QColor(color)) for position, color in preset._stops)
            self._spread, self._coordinates = preset._spread, preset._coordinates
            self._preset_line = preset._geometry() if preset.type() == self.LinearGradient else None
            return
        self._stops = ()
        self._spread = self.PadSpread
        self._coordinates = self.LogicalMode
        self._preset_line = None
        if preset is not None:
            from ._gradient_presets import PRESETS

            definition = PRESETS.get(int(preset))
            if definition is not None:
                geometry, stops = definition
                self._preset_line = (QPointF(*geometry[:2]), QPointF(*geometry[2:]))
                self._coordinates = self.ObjectMode
                self.setStops((position, QColor.fromRgba(argb)) for position, argb in stops)

    def type(self):
        """Return the gradient's geometry type."""
        return self.LinearGradient if self._preset_line is not None else self._type

    def spread(self):
        """Return the current spread mode."""
        return self._spread

    def setSpread(self, mode):
        """Set the handling of positions beyond the endpoints."""
        self._spread = self.Spread(mode)

    def coordinateMode(self):
        """Return the coordinate mode."""
        return self._coordinates

    def setCoordinateMode(self, mode):
        """Set the coordinate space used by gradient points."""
        self._coordinates = self.CoordinateMode(mode)

    def stops(self):
        """Return sorted copies of the colour stops, using black to white by default."""
        return [(position, QColor(color)) for position, color in self._stops] or [
            (0., QColor(Qt.black)), (1., QColor(Qt.white))]

    def setStops(self, stops):
        """Replace the gradient stops with position and colour pairs."""
        accepted = {float(position): QColor(color) for position, color in stops if 0 <= position <= 1}
        self._stops = tuple(sorted(accepted.items()))

    def setColorAt(self, position, color):
        """Set or replace the colour stop at a position in the unit interval."""
        if 0 <= position <= 1:
            self.setStops((*self._stops, (position, color)))

    def _geometry(self):
        return self._preset_line or ()

    def __eq__(self, other):
        if not isinstance(other, QGradient):
            return NotImplemented
        return (self.type(), self.spread(), self.coordinateMode(), self.stops(), self._geometry()) == (
            other.type(), other.spread(), other.coordinateMode(), other.stops(), other._geometry())

    def _shader(self, transform, bounds, device_bounds):
        if self._coordinates == self.StretchToDeviceMode and device_bounds is not None:
            bounds = device_bounds
        if self._coordinates != self.LogicalMode and bounds is not None:
            if not bounds.width() or not bounds.height():
                return None
            placement = QTransform().translate(bounds.x(), bounds.y()).scale(bounds.width(), bounds.height())
            if self._coordinates == self.ObjectMode:
                transform = placement * transform
            else:
                transform = transform * placement
        stops = self.stops()
        if stops[0][0] != 0:
            stops.insert(0, (0., stops[0][1]))
        if stops[-1][0] != 1:
            stops.append((1., stops[-1][1]))
        positions, colors = zip(*((position, color._skia()) for position, color in stops))
        return self._make_shader(list(colors), list(positions), _TILE_MODES[self._spread], transform)


class QLinearGradient(QGradient):
    """A gradient running between two points."""

    __slots__ = ("_start", "_end")
    _type = QGradient.LinearGradient

    def __init__(self, *args):
        super().__init__()
        if not args:
            self._start, self._end = QPointF(), QPointF(1, 1)
        elif len(args) == 2:
            self._start, self._end = map(QPointF, args)
        else:
            self._start, self._end = QPointF(*args[:2]), QPointF(*args[2:])

    def start(self):
        """Return the starting point."""
        return QPointF(self._start)

    def setStart(self, *args):
        """Set the starting point."""
        self._start = _point(args)

    def finalStop(self):
        """Return the ending point."""
        return QPointF(self._end)

    def setFinalStop(self, *args):
        """Set the ending point."""
        self._end = _point(args)

    def _geometry(self):
        return self._start, self._end

    def _make_shader(self, colors, positions, mode, transform):
        points = [skia.Point(p.x(), p.y()) for p in self._geometry()]
        return skia.GradientShader.MakeLinear(points, colors, positions, mode, 0, transform._skia())


class QRadialGradient(QGradient):
    """A gradient running from a focal point or circle to an outer circle."""

    __slots__ = ("_center", "_focal", "_radius", "_focal_radius")
    _type = QGradient.RadialGradient

    def __init__(self, *args):
        super().__init__()
        self._center = self._focal = QPointF()
        self._radius = 1.
        self._focal_radius = 0.
        if args:
            if hasattr(args[0], "x"):
                center, radius, *rest = args
                self._center, self._radius = QPointF(center), float(radius)
                self._focal = QPointF(rest[0]) if rest else QPointF(center)
                self._focal_radius = float(rest[1]) if len(rest) == 2 else 0.
            else:
                x, y, radius, *rest = args
                self._center, self._radius = QPointF(x, y), float(radius)
                self._focal = QPointF(*rest) if rest else QPointF(self._center)

    def center(self):
        """Return the center of the outer circle."""
        return QPointF(self._center)

    def setCenter(self, *args):
        """Set the center of the outer circle."""
        self._center = _point(args)

    def focalPoint(self):
        """Return the focal point."""
        return QPointF(self._focal)

    def setFocalPoint(self, *args):
        """Set the focal point."""
        self._focal = _point(args)

    def radius(self):
        """Return the outer circle radius."""
        return self._radius

    def setRadius(self, radius):
        """Set the outer circle radius."""
        self._radius = float(radius)

    centerRadius = radius
    setCenterRadius = setRadius

    def focalRadius(self):
        """Return the focal circle radius."""
        return self._focal_radius

    def setFocalRadius(self, radius):
        """Set the focal circle radius."""
        self._focal_radius = float(radius)

    def _geometry(self):
        return self._center, self._focal, self._radius, self._focal_radius

    def _make_shader(self, colors, positions, mode, transform):
        center = skia.Point(self._center.x(), self._center.y())
        radius = self._radius
        if radius <= 0:
            return skia.Shaders.Color(colors[-1])
        delta = self._focal - self._center
        if not delta and not self._focal_radius:
            return skia.GradientShader.MakeRadial(center, radius, colors, positions, mode, 0, transform._skia())
        distance = math.hypot(delta.x(), delta.y())
        focal = self._focal
        if not self._focal_radius and distance >= radius:
            focal = self._center + delta * (.999 * radius / distance)
        return skia.GradientShader.MakeTwoPointConical(
            skia.Point(focal.x(), focal.y()), self._focal_radius, center, radius,
            colors, positions, mode, 0, transform._skia())


class QConicalGradient(QGradient):
    """A full-turn gradient increasing counterclockwise from an angle."""

    __slots__ = ("_center", "_angle")
    _type = QGradient.ConicalGradient

    def __init__(self, *args):
        super().__init__()
        self._center = _point(args[:-1]) if args else QPointF()
        self._angle = float(args[-1]) if args else 0.

    def center(self):
        """Return the center of rotation."""
        return QPointF(self._center)

    def setCenter(self, *args):
        """Set the center of rotation."""
        self._center = _point(args)

    def angle(self):
        """Return the starting angle in degrees."""
        return self._angle

    def setAngle(self, angle):
        """Set the starting angle in degrees."""
        self._angle = float(angle)

    def _geometry(self):
        return self._center, self._angle

    def _make_shader(self, colors, positions, mode, transform):
        local = QTransform().translate(self._center.x(), self._center.y()).rotate(-self._angle).scale(1, -1)
        return skia.GradientShader.MakeSweep(0, 0, colors, positions, skia.TileMode.kClamp,
                                             0, 360, 0, (local * transform)._skia())


_BAYER = ((0, 2), (3, 1))
for _ in range(2):
    _BAYER = tuple(tuple(4 * value + offset for offset in offsets for value in line)
                   for offsets in ((0, 2), (3, 1)) for line in _BAYER)


@lru_cache(maxsize=128)
def _pattern_image(style, rgba, background):
    import numpy as np

    fg = QColor.fromRgba(rgba).getRgb()
    bg = (0, 0, 0, 0) if background is None else QColor.fromRgba(background).getRgb()
    threshold = (60, 56, 40, 32, 24, 8, 4)
    rows = []
    for y in range(8):
        row = []
        for x in range(8):
            if Qt.Dense1Pattern <= style <= Qt.Dense7Pattern:
                marked = _BAYER[y][x] < threshold[style - Qt.Dense1Pattern]
            else:
                marked = ((style in (Qt.HorPattern, Qt.CrossPattern) and y == 3)
                          or (style in (Qt.VerPattern, Qt.CrossPattern) and x == 3)
                          or (style in (Qt.BDiagPattern, Qt.DiagCrossPattern) and (x+y) % 8 == 0)
                          or (style in (Qt.FDiagPattern, Qt.DiagCrossPattern) and (x-y) % 8 == 0))
            row.append(fg if marked else bg)
        rows.append(row)
    return skia.Image.fromarray(np.array(rows, np.uint8), skia.kRGBA_8888_ColorType,
                                skia.kUnpremul_AlphaType, copy=True)


_BLACK = QColor(Qt.black)


class QBrush:
    """A fill consisting of a colour, pattern, gradient or texture."""

    __slots__ = ("_color", "_style", "_gradient", "_texture", "_transform", "__dict__")

    def swap(self, other):
        """Exchange the fill settings and transform with another brush."""
        for name in QBrush.__slots__[:-1]:
            first, second = getattr(self, name), getattr(other, name)
            setattr(self, name, second)
            setattr(other, name, first)

    def __init__(self, value=None, style=None):
        if isinstance(value, QBrush):
            self._color, self._style = QColor(value._color), value._style
            self._gradient = copy.deepcopy(value._gradient)
            self._texture = value._texture
            self._transform = QTransform(value._transform)
            return
        self._color = QColor(value) if isinstance(value, QColor) else QColor(_BLACK)
        self._style = Qt.NoBrush
        self._gradient = self._texture = None
        self._transform = QTransform()
        if isinstance(value, QGradient):
            if value.type() != QGradient.NoGradient:
                if type(value) is QGradient and value._preset_line is not None:
                    gradient = QLinearGradient(*value._preset_line)
                    gradient.setStops(value.stops())
                    gradient.setSpread(value.spread())
                    gradient.setCoordinateMode(value.coordinateMode())
                    self._gradient = gradient
                else:
                    self._gradient = copy.deepcopy(value)
                self._style = _GRADIENT_STYLES[value.type()]
        elif isinstance(value, (QPixmap, QImage)):
            self.setTexture(value)
        elif isinstance(value, Qt.BrushStyle):
            self.setStyle(value)
        elif value is not None:
            if not isinstance(value, QColor):
                self.setColor(value)
            if isinstance(style, (QPixmap, QImage)):
                self.setTexture(style)
            elif style is None:
                self._style = Qt.SolidPattern
            else:
                self.setStyle(style)

    def color(self):
        """Return a copy of the brush colour."""
        return QColor(self._color)

    def setColor(self, color):
        """Set the foreground colour of the brush."""
        self._color = QColor(color)

    def style(self):
        """Return the brush style."""
        return self._style

    def setStyle(self, style):
        """Set a solid, empty or patterned brush style."""
        style = Qt.BrushStyle(style)
        if style in _GRADIENT_STYLES or style == Qt.TexturePattern:
            return
        self._style = style
        self._gradient = self._texture = None

    def gradient(self):
        """Return a copy of the gradient, if present."""
        return copy.deepcopy(self._gradient)

    def setTextureImage(self, image):
        """Use a copy of an image as a repeating texture."""
        self._texture = QImage(image) if not image.isNull() else None
        self._gradient = None
        self._style = Qt.TexturePattern if self._texture is not None else Qt.NoBrush

    def setTexture(self, pixmap):
        """Use a pixmap as a repeating texture."""
        self.setTextureImage(pixmap.toImage() if isinstance(pixmap, QPixmap) else pixmap)

    def textureImage(self):
        """Return a copy of the texture image, if present."""
        return QImage(self._texture) if self._texture is not None else QImage()

    def texture(self):
        """Return a pixmap copy of the texture, if present."""
        return QPixmap.fromImage(self.textureImage())

    def transform(self):
        """Return a copy of the brush-local transform."""
        return QTransform(self._transform)

    def setTransform(self, transform):
        """Replace the brush-local transform."""
        self._transform = QTransform(transform)

    def isOpaque(self):
        """Return whether the brush fills all pixels with opaque colours."""
        if self._style == Qt.SolidPattern:
            return self._color.alpha() == 255
        if self._gradient is not None:
            return all(c.alpha() == 255 for _, c in self._gradient.stops())
        if self._texture is not None:
            import numpy as np

            return not self._texture.hasAlphaChannel() or bool(np.all(self._texture._rgba()[..., 3] == 255))
        return False

    def _shader(self, bounds, device_bounds, origin, sampling, background, adjustment=None):
        transform = self._transform if adjustment is None else self._transform * adjustment
        if origin.x() or origin.y():
            transform = transform * QTransform.fromTranslate(origin.x(), origin.y())
        if self._gradient is not None:
            return self._gradient._shader(transform, bounds, device_bounds)
        if self._texture is not None:
            image = self._texture._skia_image()
            ratio = self._texture.devicePixelRatio()
            if ratio != 1:
                transform = QTransform.fromScale(1/ratio, 1/ratio) * transform
        else:
            image = _pattern_image(self._style, self._color.rgba(), background)
            sampling = Qt.FastTransformation
        return image.makeShader(skia.TileMode.kRepeat, skia.TileMode.kRepeat,
                                _sampling(sampling), transform._skia())

    def __eq__(self, other):
        if not isinstance(other, QBrush):
            return NotImplemented
        if (self._style, self._color, self._gradient, self._transform) != (
                other._style, other._color, other._gradient, other._transform):
            return False
        if self._texture is other._texture:
            return True
        if self._texture is None or other._texture is None:
            return False
        import numpy as np

        return (self._texture.size() == other._texture.size()
                and self._texture.devicePixelRatio() == other._texture.devicePixelRatio()
                and np.array_equal(self._texture._rgba(), other._texture._rgba()))
