"""Surface classification and stored rendering format preferences."""

from enum import IntEnum, IntFlag


class QSurfaceFormat:
    """Store rendering format preferences. OpenGL settings are metadata only."""

    class FormatOption(IntFlag):
        """Requested rendering context options."""

        StereoBuffers = 1
        DebugContext = 2
        DeprecatedFunctions = 4
        ResetNotification = 8

    FormatOptions = FormatOption

    class SwapBehavior(IntEnum):
        """Requested buffer swap strategy."""

        DefaultSwapBehavior = 0
        SingleBuffer = 1
        DoubleBuffer = 2
        TripleBuffer = 3

    class RenderableType(IntEnum):
        """Requested drawing API."""

        DefaultRenderableType = 0
        OpenGL = 1
        OpenGLES = 2
        OpenVG = 4

    class OpenGLContextProfile(IntEnum):
        """Requested OpenGL profile."""

        NoProfile = 0
        CoreProfile = 1
        CompatibilityProfile = 2

    locals().update(FormatOption.__members__)
    locals().update(SwapBehavior.__members__)
    locals().update(RenderableType.__members__)
    locals().update(OpenGLContextProfile.__members__)

    _default = None

    def __init__(self, options=0):
        if isinstance(options, QSurfaceFormat):
            self._values = options._values.copy()
        else:
            self._values = dict.fromkeys((
                "redBufferSize", "greenBufferSize", "blueBufferSize", "alphaBufferSize",
                "depthBufferSize", "stencilBufferSize", "samples"), -1)
            self._values.update(options=self.FormatOptions(options), majorVersion=2, minorVersion=0,
                                swapBehavior=self.DefaultSwapBehavior, swapInterval=1,
                                renderableType=self.DefaultRenderableType, profile=self.NoProfile,
                                colorSpace=self.DefaultColorSpace)

    class ColorSpace(IntEnum):
        """Requested framebuffer color space."""

        DefaultColorSpace = 0
        sRGBColorSpace = 1

    locals().update(ColorSpace.__members__)

    def setOption(self, option, on=True):
        """Enable or disable one format option."""
        options = self.options()
        self.setOptions(options | option if on else options & ~option)

    def testOption(self, option):
        """Check whether the given format options are enabled."""
        return (self.options() & option) == option

    def stereo(self):
        """Return whether stereo buffers are requested."""
        return self.testOption(self.StereoBuffers)

    def setStereo(self, enable):
        """Request or disable stereo buffers."""
        self.setOption(self.StereoBuffers, enable)

    def hasAlpha(self):
        """Return whether the format requests an alpha channel."""
        return self.alphaBufferSize() > 0

    def version(self):
        """Return the major and minor version."""
        return self.majorVersion(), self.minorVersion()

    def setVersion(self, major, minor):
        """Set both version components."""
        self.setMajorVersion(major)
        self.setMinorVersion(minor)

    @staticmethod
    def defaultFormat():
        """Return a copy of the application-wide format preference."""
        default = QSurfaceFormat._default
        return QSurfaceFormat(default if default is not None else 0)

    @staticmethod
    def setDefaultFormat(format):
        """Copy the format used to initialize future surfaces."""
        QSurfaceFormat._default = QSurfaceFormat(format)

    def __eq__(self, other):
        return isinstance(other, QSurfaceFormat) and self._values == other._values


def _format_accessors(name, convert):
    def get(self):
        return self._values[name]

    def set_value(self, value):
        self._values[name] = convert(value)

    setter = "set" + name[0].upper() + name[1:]
    get.__name__ = name
    set_value.__name__ = setter
    get.__doc__ = f"Return the stored {name} preference."
    set_value.__doc__ = f"Store the {name} preference."
    setattr(QSurfaceFormat, name, get)
    setattr(QSurfaceFormat, setter, set_value)


for _name, _convert in {
    "redBufferSize": int, "greenBufferSize": int, "blueBufferSize": int, "alphaBufferSize": int,
    "depthBufferSize": int, "stencilBufferSize": int, "samples": int, "majorVersion": int,
    "minorVersion": int, "swapInterval": int, "options": QSurfaceFormat.FormatOptions,
    "swapBehavior": QSurfaceFormat.SwapBehavior, "renderableType": QSurfaceFormat.RenderableType,
    "profile": QSurfaceFormat.OpenGLContextProfile, "colorSpace": QSurfaceFormat.ColorSpace,
}.items():
    _format_accessors(_name, _convert)


class QSurface:
    """A surface with a rendering type and a logical size."""

    class SurfaceClass(IntEnum):
        """Kinds of surface owners."""

        Window = 0
        Offscreen = 1

    class SurfaceType(IntEnum):
        """Rendering APIs that can be requested for a surface."""

        RasterSurface = 0
        OpenGLSurface = 1
        RasterGLSurface = 2
        OpenVGSurface = 3
        VulkanSurface = 4
        MetalSurface = 5

    locals().update(SurfaceClass.__members__)
    locals().update(SurfaceType.__members__)

    def __init__(self, surfaceClass):
        self._surface_class = self.SurfaceClass(surfaceClass)

    def surfaceClass(self):
        """Return the kind of owner for this surface."""
        return self._surface_class

    def supportsOpenGL(self):
        """Return whether the requested surface type uses OpenGL."""
        return self.surfaceType() in (self.OpenGLSurface, self.RasterGLSurface)

    def surfaceType(self):
        """Return the rendering type."""
        raise NotImplementedError

    def format(self):
        """Return the surface's format."""
        raise NotImplementedError

    def size(self):
        """Return the logical surface dimensions."""
        raise NotImplementedError
