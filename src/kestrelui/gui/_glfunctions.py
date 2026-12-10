"""OpenGL ABI signatures and per-context procedure dispatch."""

from contextlib import contextmanager
import ctypes as C
import sys
from weakref import ref

from .image import QImage

# Signature letters describe the GL ABI. GLsizei and GLint share the same ABI.
_TYPES = dict(i=C.c_int, u=C.c_uint, b=C.c_ubyte, f=C.c_float, d=C.c_double,
              p=C.c_void_p, s=C.c_char_p, z=C.c_ssize_t, v=None)
_SIGNATURES = """
ActiveTexture vu AttachShader vuu BindAttribLocation vuus BindBuffer vuu
BindFramebuffer vuu BindRenderbuffer vuu BindTexture vuu BindVertexArray vu
BlendColor vffff BlendEquation vu BlendEquationSeparate vuu BlendFunc vuu
BlendFuncSeparate vuuuu BlitFramebuffer viiiiiiiiuu BufferData vuzpu
BufferSubData vuzzp CheckFramebufferStatus uu Clear vu ClearColor vffff
ClearDepth vd ClearDepthf vf ClearStencil vi ColorMask vbbbb CompileShader vu
CreateProgram u CreateShader uu CullFace vu DebugMessageCallback vpp
DebugMessageControl vuuuipb DebugMessageInsert vuuuuip DeleteBuffers vip
DeleteFramebuffers vip DeleteProgram vu DeleteRenderbuffers vip DeleteShader vu
DeleteTextures vip DeleteVertexArrays vip DepthFunc vu DepthMask vb
DepthRange vdd DepthRangef vff DetachShader vuu Disable vu
DisableVertexAttribArray vu DrawArrays vuii DrawElements vuiup
Enable vu EnableVertexAttribArray vu Finish v Flush v FramebufferRenderbuffer vuuuu
FramebufferTexture2D vuuuui FrontFace vu GenBuffers vip GenerateMipmap vu
GenFramebuffers vip GenRenderbuffers vip GenTextures vip GenVertexArrays vip
GetAttribLocation ius GetBooleanv vup GetBufferParameteriv vuup GetError u
GetFloatv vup GetIntegerv vup GetProgramInfoLog vuipp GetProgramiv vuup
GetRenderbufferParameteriv vuup GetShaderInfoLog vuipp GetShaderiv vuup
GetString su GetStringi suu GetTexImage vuiuup GetUniformLocation ius
InvalidateFramebuffer vuip IsBuffer bu IsEnabled bu IsFramebuffer bu IsProgram bu IsRenderbuffer bu
IsShader bu IsTexture bu IsVertexArray bu LineWidth vf LinkProgram vu
MapBuffer puu MapBufferRange puzzu PixelStorei vui PolygonMode vuu
ReadBuffer vu ReadPixels viiiiuup RenderbufferStorage vuuii
RenderbufferStorageMultisample vuiuii Scissor viiii ShaderSource vuipp
StencilFunc vuiu StencilMask vu StencilOp vuuu TexImage2D vuiiiiiuup
TexParameteri vuui TexParameterfv vuup TexSubImage2D vuiiiiiuup
Uniform1f vif Uniform1i vii Uniform2f viff Uniform3f vifff Uniform4f viffff
Uniform1fv viip Uniform2fv viip Uniform3fv viip Uniform4fv viip
Uniform1iv viip UniformMatrix2fv viibp UniformMatrix3fv viibp UniformMatrix4fv viibp
UnmapBuffer bu UseProgram vu ValidateProgram vu VertexAttrib1f vuf
VertexAttrib2f vuff VertexAttrib3f vufff VertexAttrib4f vuffff
VertexAttribPointer vuiubip Viewport viiii
""".split()
_SIGNATURES = dict(zip(_SIGNATURES[::2], _SIGNATURES[1::2]))
_ALIASES = {
    **{name: ("EXT", "OES") for name in (
        "BindFramebuffer", "BindRenderbuffer", "CheckFramebufferStatus", "DeleteFramebuffers",
        "DeleteRenderbuffers", "FramebufferRenderbuffer", "FramebufferTexture2D",
        "GenFramebuffers", "GenRenderbuffers", "GenerateMipmap", "GetRenderbufferParameteriv",
        "IsFramebuffer", "IsRenderbuffer", "RenderbufferStorage", "RenderbufferStorageMultisample",
        "BlitFramebuffer")},
    **{name: ("OES", "APPLE") for name in (
        "BindVertexArray", "DeleteVertexArrays", "GenVertexArrays", "IsVertexArray")},
    **{name: ("KHR",) for name in ("DebugMessageCallback", "DebugMessageControl", "DebugMessageInsert")},
}
_PROC = C.WINFUNCTYPE if sys.platform == "win32" else C.CFUNCTYPE


class QOpenGLFunctions:
    """Callable ctypes OpenGL entry points for a current KestrelUI context.

    Pointer parameters accept ctypes values or explicit addresses. String
    parameters are bytes, and output arguments use caller-provided storage.
    """

    def __init__(self, context=None):
        if context is None:
            from .opengl import QOpenGLContext
            context = QOpenGLContext.currentContext()
        self._context = ref(context) if context is not None else lambda: None
        self._procs = {}

    def initializeOpenGLFunctions(self):
        """Associate an unbound table with the current context, if available."""
        from .opengl import QOpenGLContext
        current = QOpenGLContext.currentContext()
        if self._context() is None and current is not None:
            self._context = ref(current)
            self._procs.clear()
        return current is not None and self._context() is current

    def _raw(self, name):
        if name in self._procs:
            return self._procs[name]
        signature = _SIGNATURES[name]
        context = self._context()
        if context is None or context._native is None:
            raise RuntimeError("OpenGL function table has no live context")
        base = ("gl" + name).encode()
        for suffix in ("", *_ALIASES.get(name, ())):
            address = context._native.address(base + suffix.encode())
            if address:
                kinds = [_TYPES[kind] for kind in signature]
                function = _PROC(*kinds)(address)
                self._procs[name] = function
                return function
        raise AttributeError(f"OpenGL driver does not expose {base.decode()}")

    def __getattr__(self, name):
        if name.startswith("gl") and name[2:] in _SIGNATURES:
            return self._raw(name[2:])
        raise AttributeError(name)

    def glBindFramebuffer(self, target, framebuffer):
        """Bind an FBO, with zero selecting the context's default target."""
        context = self._context()
        if not framebuffer and context is not None:
            framebuffer = context.defaultFramebufferObject()
        self._raw("BindFramebuffer")(target, framebuffer)

    def _integer(self, name):
        value = C.c_int()
        self.glGetIntegerv(name, C.byref(value))
        return value.value

    def _name(self, kind):
        value = C.c_uint()
        self._raw("Gen" + kind)(1, C.byref(value))
        return value.value

    def _delete(self, kind, handle):
        self._raw("Delete" + kind)(1, C.byref(C.c_uint(handle)))


def _modern(gl):
    context = gl._context()
    return context._format.majorVersion() >= 3


@contextmanager
def pixel_store(gl, *, pack):
    """Use tightly packed CPU memory, preserving the caller's transfer state."""
    alignment = 0x0D05 if pack else 0x0CF5
    keys = [alignment]
    target, binding = (0x88EB, 0x88ED) if pack else (0x88EC, 0x88EF)
    context = gl._context()
    if _modern(gl) or not context.isOpenGLES():
        keys.extend((0x0D02, 0x0D03, 0x0D04) if pack else (0x0CF2, 0x0CF3, 0x0CF4))
    pbo = gl._integer(binding) if _modern(gl) or (
        not context.isOpenGLES() and context._format.version() >= (2, 1)) else 0
    saved = [gl._integer(key) for key in keys]
    try:
        if pbo:
            gl.glBindBuffer(target, 0)
        for key in keys:
            gl.glPixelStorei(key, int(key == alignment))
        yield
    finally:
        for key, value in zip(keys, saved):
            gl.glPixelStorei(key, value)
        if pbo:
            gl.glBindBuffer(target, pbo)


def read_image(gl, width, height, flipped=True):
    """Read the bound color buffer as a QImage with optional row reversal."""
    stride = width * 4
    data = bytearray(stride * height)
    buffer = (C.c_ubyte * len(data)).from_buffer(data)
    with pixel_store(gl, pack=True):
        gl.glReadPixels(0, 0, width, height, 0x1908, 0x1401, buffer)
    if flipped:
        view = memoryview(data)
        pixels = bytearray().join(view[row:row + stride]
                                  for row in range(len(data) - stride, -1, -stride))
    else:
        pixels = data
    return QImage(pixels, width, height, QImage.Format_RGBA8888)
