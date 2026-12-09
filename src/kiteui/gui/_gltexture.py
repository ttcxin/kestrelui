"""Two-dimensional texture upload and shader-based texture blitting."""

from contextlib import contextmanager
from enum import IntEnum, IntFlag
import ctypes as C

from ._glfunctions import _modern, pixel_store
from ._glresources import QOpenGLBuffer, QOpenGLVertexArrayObject, _Resource, buffer_data, current_gl
from ._glshader import QOpenGLShader, QOpenGLShaderProgram
from .image import QImage
from .matrices import QMatrix3x3, QMatrix4x4


class QOpenGLTexture(_Resource):
    """A 2D texture with CPU upload, sampling options and mipmap generation."""

    class Target(IntEnum):
        """Supported binding target."""
        Target2D = 0x0DE1
        Target1D = 3552
        Target1DArray = 35864
        Target2DArray = 35866
        Target2DMultisample = 37120
        Target2DMultisampleArray = 37122
        Target3D = 32879
        TargetBuffer = 35882
        TargetCubeMap = 34067
        TargetCubeMapArray = 36873
        TargetRectangle = 34037

    class TextureFormat(IntEnum):
        """Supported internal formats."""
        NoFormat = 0
        R8_UNorm = 0x8229
        RG8_UNorm = 0x822B
        RGB8_UNorm = 0x8051
        RGBA8_UNorm = 0x8058
        SRGB8_Alpha8 = 0x8C43
        RGBA16F = 0x881A
        RGBA32F = 0x8814
        AlphaFormat = 6406
        D16 = 33189
        D24 = 33190
        D24S8 = 35056
        D32 = 33191
        D32F = 36012
        D32FS8X24 = 36013
        DepthFormat = 6402
        LuminanceAlphaFormat = 6410
        LuminanceFormat = 6409
        R11_EAC_SNorm = 37489
        R11_EAC_UNorm = 37488
        R16F = 33325
        R16I = 33331
        R16U = 33332
        R16_SNorm = 36760
        R16_UNorm = 33322
        R32F = 33326
        R32I = 33333
        R32U = 33334
        R5G6B5 = 36194
        R8I = 33329
        R8U = 33330
        R8_SNorm = 36756
        RG11B10F = 35898
        RG11_EAC_SNorm = 37491
        RG11_EAC_UNorm = 37490
        RG16F = 33327
        RG16I = 33337
        RG16U = 33338
        RG16_SNorm = 36761
        RG16_UNorm = 33324
        RG32F = 33328
        RG32I = 33339
        RG32U = 33340
        RG3B2 = 10768
        RG8I = 33335
        RG8U = 33336
        RG8_SNorm = 36757
        RGB10A2 = 36975
        RGB16F = 34843
        RGB16I = 36233
        RGB16U = 36215
        RGB16_SNorm = 36762
        RGB16_UNorm = 32852
        RGB32F = 34837
        RGB32I = 36227
        RGB32U = 36209
        RGB5A1 = 32855
        RGB8I = 36239
        RGB8U = 36221
        RGB8_ETC1 = 36196
        RGB8_ETC2 = 37492
        RGB8_PunchThrough_Alpha1_ETC2 = 37494
        RGB8_SNorm = 36758
        RGB9E5 = 35901
        RGBA16I = 36232
        RGBA16U = 36214
        RGBA16_SNorm = 36763
        RGBA16_UNorm = 32859
        RGBA32I = 36226
        RGBA32U = 36208
        RGBA4 = 32854
        RGBA8I = 36238
        RGBA8U = 36220
        RGBA8_ETC2_EAC = 37496
        RGBA8_SNorm = 36759
        RGBAFormat = 6408
        RGBA_ASTC_10x10 = 37819
        RGBA_ASTC_10x5 = 37816
        RGBA_ASTC_10x6 = 37817
        RGBA_ASTC_10x8 = 37818
        RGBA_ASTC_12x10 = 37820
        RGBA_ASTC_12x12 = 37821
        RGBA_ASTC_4x4 = 37808
        RGBA_ASTC_5x4 = 37809
        RGBA_ASTC_5x5 = 37810
        RGBA_ASTC_6x5 = 37811
        RGBA_ASTC_6x6 = 37812
        RGBA_ASTC_8x5 = 37813
        RGBA_ASTC_8x6 = 37814
        RGBA_ASTC_8x8 = 37815
        RGBA_DXT1 = 33777
        RGBA_DXT3 = 33778
        RGBA_DXT5 = 33779
        RGBFormat = 6407
        RGB_BP_SIGNED_FLOAT = 36494
        RGB_BP_UNSIGNED_FLOAT = 36495
        RGB_BP_UNorm = 36492
        RGB_DXT1 = 33776
        RG_ATI2N_SNorm = 36286
        RG_ATI2N_UNorm = 36285
        R_ATI1N_SNorm = 36284
        R_ATI1N_UNorm = 36283
        S8 = 36168
        SRGB8 = 35905
        SRGB8_Alpha8_ASTC_10x10 = 37851
        SRGB8_Alpha8_ASTC_10x5 = 37848
        SRGB8_Alpha8_ASTC_10x6 = 37849
        SRGB8_Alpha8_ASTC_10x8 = 37850
        SRGB8_Alpha8_ASTC_12x10 = 37852
        SRGB8_Alpha8_ASTC_12x12 = 37853
        SRGB8_Alpha8_ASTC_4x4 = 37840
        SRGB8_Alpha8_ASTC_5x4 = 37841
        SRGB8_Alpha8_ASTC_5x5 = 37842
        SRGB8_Alpha8_ASTC_6x5 = 37843
        SRGB8_Alpha8_ASTC_6x6 = 37844
        SRGB8_Alpha8_ASTC_8x5 = 37845
        SRGB8_Alpha8_ASTC_8x6 = 37846
        SRGB8_Alpha8_ASTC_8x8 = 37847
        SRGB8_Alpha8_ETC2_EAC = 37497
        SRGB8_ETC2 = 37493
        SRGB8_PunchThrough_Alpha1_ETC2 = 37495
        SRGB_Alpha_DXT1 = 35917
        SRGB_Alpha_DXT3 = 35918
        SRGB_Alpha_DXT5 = 35919
        SRGB_BP_UNorm = 36493
        SRGB_DXT1 = 35916

    class PixelFormat(IntEnum):
        """Channel layout in the source pixel data."""
        Red = 0x1903
        RG = 0x8227
        RGB = 0x1907
        BGR = 0x80E0
        RGBA = 0x1908
        BGRA = 0x80E1
        Alpha = 6406
        BGRA_Integer = 36251
        BGR_Integer = 36250
        Depth = 6402
        DepthStencil = 34041
        Luminance = 6409
        LuminanceAlpha = 6410
        NoSourceFormat = 0
        RGBA_Integer = 36249
        RGB_Integer = 36248
        RG_Integer = 33320
        Red_Integer = 36244
        Stencil = 6401

    class PixelType(IntEnum):
        """Component representation in the source pixel data."""
        Int8 = 0x1400
        UInt8 = 0x1401
        Int16 = 0x1402
        UInt16 = 0x1403
        Int32 = 0x1404
        UInt32 = 0x1405
        Float32 = 0x1406
        Float16 = 0x140B
        Float16OES = 36193
        Float32_D32_UInt32_S8_X24 = 36269
        NoPixelType = 0
        UInt16_R5G6B5 = 33635
        UInt16_R5G6B5_Rev = 33636
        UInt16_RGB5A1 = 32820
        UInt16_RGB5A1_Rev = 33638
        UInt16_RGBA4 = 32819
        UInt16_RGBA4_Rev = 33637
        UInt32_D24S8 = 34042
        UInt32_RG11B10F = 35899
        UInt32_RGB10A2 = 32822
        UInt32_RGB10A2_Rev = 33640
        UInt32_RGB9_E5 = 35902
        UInt32_RGBA8 = 32821
        UInt32_RGBA8_Rev = 33639
        UInt8_RG3B2 = 32818
        UInt8_RG3B2_Rev = 33634

    class Filter(IntEnum):
        """Texture sampling filters."""
        Nearest = 0x2600
        Linear = 0x2601
        NearestMipMapNearest = 0x2700
        LinearMipMapNearest = 0x2701
        NearestMipMapLinear = 0x2702
        LinearMipMapLinear = 0x2703

    class WrapMode(IntEnum):
        """Texture coordinate wrapping modes."""
        Repeat = 0x2901
        MirroredRepeat = 0x8370
        ClampToEdge = 0x812F
        ClampToBorder = 0x812D

    class CoordinateDirection(IntEnum):
        """Texture coordinates selectable for wrapping."""
        DirectionS = 0x2802
        DirectionT = 0x2803
        DirectionR = 0x8072

    class MipMapGeneration(IntEnum):
        """Whether an image upload generates lower levels."""
        GenerateMipMaps = 0
        DontGenerateMipMaps = 1

    class TextureUnitReset(IntEnum):
        """Whether binding restores the previous active texture unit."""
        ResetTextureUnit = 0
        DontResetTextureUnit = 1

    class BindingTarget(IntEnum):
        """OpenGL texture bindingtarget identifiers."""

        BindingTarget1D = 0x8068
        BindingTarget1DArray = 0x8c1c
        BindingTarget2D = 0x8069
        BindingTarget2DArray = 0x8c1d
        BindingTarget2DMultisample = 0x9104
        BindingTarget2DMultisampleArray = 0x9105
        BindingTarget3D = 0x806a
        BindingTargetBuffer = 0x8c2c
        BindingTargetCubeMap = 0x8514
        BindingTargetCubeMapArray = 0x900a
        BindingTargetRectangle = 0x84f6

    class ComparisonFunction(IntEnum):
        """OpenGL texture comparisonfunction identifiers."""

        CommpareNotEqual = 0x205
        CompareAlways = 0x207
        CompareEqual = 0x202
        CompareGreater = 0x204
        CompareGreaterEqual = 0x206
        CompareLess = 0x201
        CompareLessEqual = 0x203
        CompareNever = 0x200

    class ComparisonMode(IntEnum):
        """OpenGL texture comparisonmode identifiers."""

        CompareNone = 0x0
        CompareRefToTexture = 0x884e

    class CubeMapFace(IntEnum):
        """OpenGL texture cubemapface identifiers."""

        CubeMapNegativeX = 0x8516
        CubeMapNegativeY = 0x8518
        CubeMapNegativeZ = 0x851a
        CubeMapPositiveX = 0x8515
        CubeMapPositiveY = 0x8517
        CubeMapPositiveZ = 0x8519

    class DepthStencilMode(IntEnum):
        """OpenGL texture depthstencilmode identifiers."""

        DepthMode = 0x1902
        StencilMode = 0x1901

    class Feature(IntFlag):
        """OpenGL texture feature identifiers."""

        AnisotropicFiltering = 0x400
        ImmutableMultisampleStorage = 0x2
        ImmutableStorage = 0x1
        NPOTTextureRepeat = 0x1000
        NPOTTextures = 0x800
        StencilTexturing = 0x200
        Swizzle = 0x100
        Texture1D = 0x2000
        Texture3D = 0x10
        TextureArrays = 0x8
        TextureBuffer = 0x40
        TextureComparisonOperators = 0x4000
        TextureCubeMapArrays = 0x80
        TextureMipMapLevel = 0x8000
        TextureMultisample = 0x20
        TextureRectangle = 0x4

    class SwizzleComponent(IntEnum):
        """OpenGL texture swizzlecomponent identifiers."""

        SwizzleAlpha = 0x8e45
        SwizzleBlue = 0x8e44
        SwizzleGreen = 0x8e43
        SwizzleRed = 0x8e42

    class SwizzleValue(IntEnum):
        """OpenGL texture swizzlevalue identifiers."""

        AlphaValue = 0x1906
        BlueValue = 0x1905
        GreenValue = 0x1904
        OneValue = 0x1
        RedValue = 0x1903
        ZeroValue = 0x0

    Features = Feature

    for _enum in (BindingTarget, ComparisonFunction, ComparisonMode, CubeMapFace, DepthStencilMode,
                  Feature, SwizzleComponent, SwizzleValue, Target, TextureFormat, PixelFormat, PixelType, Filter, WrapMode,
                  CoordinateDirection, MipMapGeneration, TextureUnitReset):
        locals().update(_enum.__members__)
    del _enum

    _kind = "Textures"
    _channels = {Red: 1, RG: 2, RGB: 3, BGR: 3, RGBA: 4, BGRA: 4}
    _bytes = {Int8: 1, UInt8: 1, Int16: 2, UInt16: 2, Int32: 4, UInt32: 4, Float16: 2, Float32: 4}

    def __init__(self, target, genMipMaps=MipMapGeneration.GenerateMipMaps):
        self._init_resource()
        self._target = self.Target2D
        self._format = self.NoFormat
        self._width = self._height = 0
        self._allocated = False
        self._levels = 1
        self._auto_mips = True
        self._params = {0x2800: self.Linear, 0x2801: self.NearestMipMapLinear,
                        0x2802: self.Repeat, 0x2803: self.Repeat}
        if isinstance(target, QImage):
            self.setData(target, genMipMaps)
        else:
            self._target = self.Target(target)
            if self._target != self.Target2D:
                raise ValueError("only two-dimensional texture targets support storage")

    def create(self):
        """Create the 2D texture object if needed."""
        created = self.isCreated()
        if not super().create():
            return False
        if not created:
            with self._bound() as gl:
                for name, value in self._params.items():
                    gl.glTexParameteri(self._target, name, value)
        return True

    def target(self):
        """Return the texture target."""
        return self._target

    def textureId(self):
        """Return the native texture name."""
        return self._id if self.isCreated() else 0

    def setFormat(self, format):
        """Set the internal format before storage allocation."""
        if not self.isStorageAllocated():
            self._format = self.TextureFormat(format)

    def format(self):
        """Return the selected internal format."""
        return self._format

    def setSize(self, width, height=1, depth=1):
        """Set the dimensions before storage allocation."""
        if depth != 1 or width < 1 or height < 1:
            raise ValueError("a 2D texture requires positive width and height and depth 1")
        if not self.isStorageAllocated():
            self._width, self._height = int(width), int(height)

    def width(self):
        """Return the configured width."""
        return self._width

    def height(self):
        """Return the configured height."""
        return self._height

    def depth(self):
        """Return the depth of the 2D texture."""
        return 1

    def isStorageAllocated(self):
        """Return whether texture storage is allocated."""
        return self._allocated and self.isCreated()

    def setMipLevels(self, levels):
        """Request a mipmap chain before storage allocation."""
        if not self.isStorageAllocated():
            self._levels = min(max(1, int(levels)), self.maximumMipLevels())

    def mipLevels(self):
        """Return the number of configured mip levels."""
        return self._levels

    def maximumMipLevels(self):
        """Return the full mip chain length for the current size."""
        return max(self._width, self._height, 1).bit_length()

    def setAutoMipMapGenerationEnabled(self, enabled):
        """Choose whether uploading level zero regenerates the mip chain."""
        self._auto_mips = bool(enabled)

    def isAutoMipMapGenerationEnabled(self):
        """Return the automatic mipmap-generation setting."""
        return self._auto_mips

    def _bind_unit(self, gl, name, unit, reset):
        previous = gl._integer(0x84E0) if unit is not None else None
        if unit is not None:
            gl.glActiveTexture(0x84C0 + unit)
        gl.glBindTexture(self._target, name)
        if previous is not None and reset == self.ResetTextureUnit:
            gl.glActiveTexture(previous)

    def bind(self, unit=None, reset=TextureUnitReset.DontResetTextureUnit):
        """Bind the texture, optionally on a specified texture unit."""
        if self.create():
            self._bind_unit(self._gl(), self._id, unit, reset)

    def release(self, unit=None, reset=TextureUnitReset.DontResetTextureUnit):
        """Unbind this target on the selected texture unit."""
        self._bind_unit(self._gl(), 0, unit, reset)

    def isBound(self):
        """Return whether the texture is bound to the active unit."""
        return self.isCreated() and self._gl()._integer(0x8069) == self._id

    @contextmanager
    def _bound(self):
        gl = self._gl()
        last = gl._integer(0x8069)
        gl.glBindTexture(self._target, self._id)
        try:
            yield gl
        finally:
            gl.glBindTexture(self._target, last)

    def allocateStorage(self, pixelFormat=PixelFormat.RGBA, pixelType=PixelType.UInt8):
        """Allocate all requested mip levels for the configured size."""
        if self.isStorageAllocated():
            return
        if not self._width or not self._height:
            raise ValueError("setSize must precede texture allocation")
        if not self.create():
            return
        if self._format == self.NoFormat:
            self._format = self.RGBA8_UNorm
        with self._bound() as gl, pixel_store(gl, pack=False):
            internal = self._format
            if gl._context().isOpenGLES() and not _modern(gl):
                internal = pixelFormat
            else:
                gl.glTexParameteri(self._target, 0x813D, self._levels - 1)
            for level in range(self._levels):
                w, h = max(1, self._width >> level), max(1, self._height >> level)
                gl.glTexImage2D(self._target, level, internal, w, h, 0, pixelFormat, pixelType, None)
        self._allocated = True

    def setData(self, *args):
        """Upload a QImage or raw pixel data to a 2D mip level."""
        if isinstance(args[0], QImage):
            image = args[0].convertToFormat(QImage.Format_RGBA8888)
            if image.isNull():
                return
            if self.isStorageAllocated() and (self.width(), self.height()) != (image.width(), image.height()):
                self.destroy()
            generate = (args[1] if len(args) > 1 else self.GenerateMipMaps) == self.GenerateMipMaps
            self.setSize(image.width(), image.height())
            self.setMipLevels(self.maximumMipLevels() if generate else 1)
            self.setMinificationFilter(self.LinearMipMapLinear if generate else self.Linear)
            self._upload(0, self.RGBA, self.UInt8, image.constBits())
        elif len(args) == 4 and isinstance(args[0], self.PixelFormat) and args[-1] is None:
            self._upload(0, *args[:3])
        elif len(args) == 3:
            self._upload(0, *args)
        elif len(args) == 4:
            self._upload(*args)
        else:
            raise TypeError("expected a QImage or (level, pixelFormat, pixelType, data)")

    def _upload(self, level, format, type, data):
        self.allocateStorage(format, type)
        if not 0 <= level < self._levels:
            raise ValueError("mip level outside allocated storage")
        w, h = max(1, self._width >> level), max(1, self._height >> level)
        count = w * h * self._channels[self.PixelFormat(format)] * self._bytes[self.PixelType(type)]
        if data is None or isinstance(data, (int, C.c_void_p)) and not data:
            raise ValueError("texture upload requires non-null pixel data")
        pointer, _ = buffer_data(data, count)
        with self._bound() as gl, pixel_store(gl, pack=False):
            gl.glTexSubImage2D(self._target, level, 0, 0, w, h, format, type, pointer)
            if level == 0 and self._levels > 1 and self._auto_mips:
                gl.glGenerateMipmap(self._target)

    def generateMipMaps(self):
        """Regenerate the lower mip levels from level zero."""
        with self._bound() as gl:
            if not gl._context().isOpenGLES() or _modern(gl):
                gl.glTexParameteri(self._target, 0x813D, self.maximumMipLevels() - 1)
            gl.glGenerateMipmap(self._target)
        self._levels = self.maximumMipLevels()

    def _set_parameter(self, name, value):
        self._params[name] = value
        if self.isCreated():
            with self._bound() as gl:
                gl.glTexParameteri(self._target, name, value)

    def setMinificationFilter(self, filter):
        """Set the minification sampling filter."""
        self._set_parameter(0x2801, self.Filter(filter))

    def setMagnificationFilter(self, filter):
        """Set nearest or linear magnification sampling."""
        self._set_parameter(0x2800, self.Filter(filter))

    def setMinMagFilters(self, minification, magnification):
        """Set both sampling filters."""
        self.setMinificationFilter(minification)
        self.setMagnificationFilter(magnification)

    def minificationFilter(self):
        """Return the minification filter."""
        return self._params[0x2801]

    def magnificationFilter(self):
        """Return the magnification filter."""
        return self._params[0x2800]

    def setWrapMode(self, *args):
        """Set one coordinate's wrap mode or both 2D coordinates."""
        if len(args) == 1:
            for direction in (self.DirectionS, self.DirectionT):
                self._set_parameter(direction, self.WrapMode(args[0]))
        else:
            direction, mode = args
            self._set_parameter(self.CoordinateDirection(direction), self.WrapMode(mode))

    def wrapMode(self, direction):
        """Return the wrap mode for a coordinate."""
        return self._params.get(self.CoordinateDirection(direction), self.Repeat)

    def destroy(self):
        """Release the texture and mark its storage unallocated."""
        super().destroy()
        self._allocated = False


class QOpenGLTextureBlitter:
    """Draw a 2D texture on a transformed quad in the current framebuffer."""

    class Origin(IntEnum):
        """Which texture row represents the top of the image."""
        OriginBottomLeft = 0
        OriginTopLeft = 1

    locals().update(Origin.__members__)

    def __init__(self):
        self._program = QOpenGLShaderProgram()
        self._buffer = QOpenGLBuffer()
        self._vao = QOpenGLVertexArrayObject()
        self._state = None
        self._opacity = 1.
        self._swizzle = False

    def isCreated(self):
        """Return whether the blitter has a linked program and vertex data."""
        return self._program.isLinked() and self._buffer.isCreated()

    def create(self):
        """Initialize the blitter's program and quad in the current context."""
        if self.isCreated():
            return True
        gl = current_gl()
        es = gl._context().isOpenGLES()
        modern = _modern(gl) and not es
        version = "#version 130\n" if modern else ""
        attribute, out_, in_ = ("in", "out", "in") if modern else ("attribute", "varying", "varying")
        vertex = version + f"""
            {attribute} vec2 vertex;
            {out_} vec2 uv;
            uniform mat4 target;
            uniform mat3 source;
            void main() {{
                gl_Position = target * vec4(vertex, 0., 1.);
                uv = (source * vec3(vertex * 0.5 + 0.5, 1.)).xy;
            }}
        """
        fragment = version + ("precision mediump float;\n" if es else "") + f"""
            {in_} vec2 uv;
            {"out vec4 result;" if modern else ""}
            uniform sampler2D tex;
            uniform float opacity;
            uniform bool swizzle;
            void main() {{
                vec4 pixel = {"texture" if modern else "texture2D"}(tex, uv);
                if (swizzle) pixel = pixel.bgra;
                {"result" if modern else "gl_FragColor"} = vec4(pixel.rgb, pixel.a * opacity);
            }}
        """
        program = self._program
        if not (program.addShaderFromSourceCode(QOpenGLShader.Vertex, vertex)
                and program.addShaderFromSourceCode(QOpenGLShader.Fragment, fragment)):
            return False
        program.bindAttributeLocation("vertex", 0)
        if not program.link():
            return False
        previous = gl._integer(0x8894)
        self._buffer.create()
        self._buffer.bind()
        self._buffer.allocate((C.c_float * 8)(-1, -1, 1, -1, -1, 1, 1, 1))
        gl.glBindBuffer(0x8892, previous)
        if _modern(gl):
            self._vao.create()
        return True

    def bind(self, target=QOpenGLTexture.Target2D):
        """Prepare to blit 2D textures, saving affected GL bindings."""
        if target != QOpenGLTexture.Target2D or not self.create():
            raise RuntimeError("could not bind the 2D texture blitter")
        if self._state is not None:
            return
        gl = current_gl()
        unit = gl._integer(0x84E0)
        gl.glActiveTexture(0x84C0)
        vao = gl._integer(0x85B5) if self._vao.isCreated() else None
        self._state = (unit, gl._integer(0x8069), gl._integer(0x8B8D), gl._integer(0x8894), vao)
        if vao is not None:
            self._vao.bind()
        self._buffer.bind()
        self._program.bind()
        gl.glEnableVertexAttribArray(0)
        gl.glVertexAttribPointer(0, 2, 0x1406, False, 0, None)
        self._program.setUniformValue("tex", 0)

    def release(self):
        """Restore the GL bindings saved by bind."""
        if self._state is None:
            return
        gl = current_gl()
        unit, texture, program, buffer, vao = self._state
        if vao is None:
            gl.glDisableVertexAttribArray(0)
        else:
            gl.glBindVertexArray(vao)
        gl.glBindBuffer(0x8892, buffer)
        gl.glUseProgram(program)
        gl.glActiveTexture(0x84C0)
        gl.glBindTexture(0x0DE1, texture)
        gl.glActiveTexture(unit)
        self._state = None

    def destroy(self):
        """Release the program, quad buffer and vertex array."""
        self._program.destroy()
        self._program.removeAllShaders()
        self._buffer.destroy()
        self._vao.destroy()
        self._state = None

    def setOpacity(self, opacity):
        """Set the alpha multiplier used for subsequent blits."""
        self._opacity = float(opacity)

    def setRedBlueSwizzle(self, enabled):
        """Choose whether red and blue are exchanged while blitting."""
        self._swizzle = bool(enabled)

    def supportsExternalOESTarget(self):
        """Return whether the blitter handles external texture targets."""
        return False

    def blit(self, texture, targetTransform, source):
        """Draw a quad using an origin enum or a QMatrix3x3 UV transform."""
        if self._state is None:
            raise RuntimeError("bind the texture blitter before drawing")
        gl = current_gl()
        gl.glBindTexture(0x0DE1, texture)
        if isinstance(source, QMatrix3x3):
            transform = source
        else:
            flip = source == self.OriginTopLeft
            transform = QMatrix3x3((1, 0, 0, 0, -1 if flip else 1, int(flip), 0, 0, 1))
        location = self._program.uniformLocation("source")
        gl.glUniformMatrix3fv(location, 1, False, (C.c_float * 9)(*transform.data()))
        self._program.setUniformValue("target", targetTransform)
        self._program.setUniformValue("opacity", self._opacity)
        self._program.setUniformValue("swizzle", int(self._swizzle))
        gl.glDrawArrays(0x0005, 0, 4)

    @staticmethod
    def targetTransform(target, viewport):
        """Map the unit quad into a top-left-origin viewport rectangle."""
        matrix = QMatrix4x4()
        x = (target.x() - viewport.x() + target.width() / 2) / viewport.width()
        y = (target.y() - viewport.y() + target.height() / 2) / viewport.height()
        matrix.translate(2 * x - 1, 1 - 2 * y)
        matrix.scale(target.width() / viewport.width(), target.height() / viewport.height())
        return matrix

    @staticmethod
    def sourceTransform(source, textureSize, origin):
        """Map normalized UV coordinates into a source image rectangle."""
        w, h = textureSize.width(), textureSize.height()
        x, y = source.x() / w, source.y() / h
        sx, sy = source.width() / w, source.height() / h
        if origin == QOpenGLTextureBlitter.OriginTopLeft:
            y, sy = y + sy, -sy
        else:
            y = 1 - y - sy
        return QMatrix3x3((sx, 0, x, 0, sy, y, 0, 0, 1))
