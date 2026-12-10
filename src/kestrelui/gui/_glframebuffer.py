"""Framebuffer allocation, multisample resolve and image readback."""

from contextlib import contextmanager
import ctypes as C
from enum import IntEnum

from kestrelui.core._dispatch import _class_method
from kestrelui.core import QRect, QSize

from ._glfunctions import _modern, pixel_store, read_image
from ._glresources import _Resource, current_gl
from .image import QImage
from .opengl import QOpenGLContext

_FRAMEBUFFER = 0x8D40
_DRAW = 0x8CA9
_READ = 0x8CA8
_RENDERBUFFER = 0x8D41
_COLOR = 0x8CE0
_TEXTURE_2D = 0x0DE1


class _Attachment(IntEnum):
    NoAttachment = 0
    CombinedDepthStencil = 1
    Depth = 2


class QOpenGLFramebufferObjectFormat:
    """Value type describing framebuffer attachments and sampling."""

    def __init__(self, other=None):
        self._values = (other._values.copy() if other is not None else
                        [0, False, _Attachment.NoAttachment, _TEXTURE_2D, 0x8058])

    def __eq__(self, other):
        return isinstance(other, QOpenGLFramebufferObjectFormat) and self._values == other._values


def _accessors(name, index, convert):
    def getter(self):
        return self._values[index]

    def setter(self, value):
        self._values[index] = convert(value)

    setter_name = "set" + name[0].upper() + name[1:]
    getter.__name__, getter.__doc__ = name, f"Return the framebuffer {name} setting."
    setter.__name__, setter.__doc__ = setter_name, f"Set the framebuffer {name} setting."
    setattr(QOpenGLFramebufferObjectFormat, name, getter)
    setattr(QOpenGLFramebufferObjectFormat, setter_name, setter)


for _index, (_name, _convert) in enumerate((
        ("samples", int), ("mipmap", bool), ("attachment", _Attachment),
        ("textureTarget", int), ("internalTextureFormat", int))):
    _accessors(_name, _index, _convert)


@contextmanager
def _bindings(gl):
    bind = gl._raw("BindFramebuffer")
    draw = gl._integer(0x8CA6)
    separate = _modern(gl) or gl._context().hasExtension(b"GL_EXT_framebuffer_blit")
    read = gl._integer(0x8CAA) if separate else draw
    try:
        yield bind
    finally:
        if separate:
            bind(_DRAW, draw)
            bind(_READ, read)
        else:
            bind(_FRAMEBUFFER, draw)


class QOpenGLFramebufferObject(_Resource):
    """A 2D color framebuffer with optional depth, stencil and MSAA."""

    Attachment = _Attachment
    locals().update(Attachment.__members__)
    _shared = False

    def __init__(self, *args, **kwargs):
        self._init_resource()
        self._texture = 0
        self._renderbuffers = []
        self._valid = False
        if isinstance(args[0], QSize):
            self._size, *rest = args
            self._size = QSize(self._size)
        else:
            self._size = QSize(*args[:2])
            rest = list(args[2:])
        if rest and isinstance(rest[0], QOpenGLFramebufferObjectFormat):
            self._format = QOpenGLFramebufferObjectFormat(rest[0])
        else:
            self._format = QOpenGLFramebufferObjectFormat()
            for setter, value in zip((self._format.setAttachment, self._format.setTextureTarget,
                                      self._format.setInternalTextureFormat), rest):
                setter(value)
        for name, value in kwargs.items():
            getattr(self._format, "set" + name[0].upper() + name[1:])(value)
        if not self._size.isEmpty() and QOpenGLContext.currentContext():
            self._allocate(current_gl())

    def _allocate(self, gl):
        fmt = self._format
        target = fmt.textureTarget()
        if target not in (_TEXTURE_2D, 0x84F5):
            return
        samples = max(0, fmt.samples())
        if samples:
            max_samples = gl._integer(0x8D57) if _modern(gl) else 0
            samples = min(samples, max_samples)
        fmt.setSamples(samples)
        internal = fmt.internalTextureFormat()
        es2 = _class_method(gl._context(), "isOpenGLES")() and not _modern(gl)
        if es2 and internal == 0x8058:
            internal = 0x1908
        self._adopt(gl, gl._name("Framebuffers"))
        last_renderbuffer = gl._integer(0x8CA7)
        last_texture = gl._integer(0x8069 if target == _TEXTURE_2D else 0x84F6)
        try:
            with _bindings(gl) as bind:
                bind(_FRAMEBUFFER, self._id)
                if samples:
                    self._attach_renderbuffer(gl, internal, _COLOR)
                    actual = C.c_int()
                    gl.glGetRenderbufferParameteriv(_RENDERBUFFER, 0x8CAB, C.byref(actual))
                    fmt.setSamples(actual.value)
                else:
                    self._texture = gl._name("Textures")
                    gl.glBindTexture(target, self._texture)
                    gl.glTexParameteri(target, 0x2800, 0x2601)
                    gl.glTexParameteri(target, 0x2801, 0x2703 if fmt.mipmap() else 0x2601)
                    gl.glTexParameteri(target, 0x2802, 0x812F)
                    gl.glTexParameteri(target, 0x2803, 0x812F)
                    with pixel_store(gl, pack=False):
                        gl.glTexImage2D(target, 0, internal, self.width(), self.height(), 0,
                                        0x1908, 0x1401, None)
                    if fmt.mipmap():
                        gl.glGenerateMipmap(target)
                    gl.glFramebufferTexture2D(_FRAMEBUFFER, _COLOR, target, self._texture, 0)
                attachment = fmt.attachment()
                if attachment == self.CombinedDepthStencil:
                    self._attach_renderbuffer(gl, 0x88F0, 0x8D00, 0x8D20)
                elif attachment == self.Depth:
                    self._attach_renderbuffer(gl, 0x81A5 if es2 else 0x81A6, 0x8D00)
                self._valid = gl.glCheckFramebufferStatus(_FRAMEBUFFER) == 0x8CD5
        finally:
            gl.glBindRenderbuffer(_RENDERBUFFER, last_renderbuffer)
            gl.glBindTexture(target, last_texture)
            if not self._valid:
                self.destroy()

    def _attach_renderbuffer(self, gl, internal, *attachments):
        name = gl._name("Renderbuffers")
        self._renderbuffers.append(name)
        gl.glBindRenderbuffer(_RENDERBUFFER, name)
        samples = self._format.samples()
        if samples:
            gl.glRenderbufferStorageMultisample(_RENDERBUFFER, samples, internal, self.width(), self.height())
        else:
            gl.glRenderbufferStorage(_RENDERBUFFER, internal, self.width(), self.height())
        for attachment in attachments:
            gl.glFramebufferRenderbuffer(_FRAMEBUFFER, attachment, _RENDERBUFFER, name)

    def _deleter(self):
        fbo, texture, buffers = self._id, self._texture, tuple(self._renderbuffers)

        def delete(gl):
            gl._delete("Framebuffers", fbo)
            if texture:
                gl._delete("Textures", texture)
            for name in buffers:
                gl._delete("Renderbuffers", name)

        return delete

    def destroy(self):
        """Release the framebuffer and its owned attachments."""
        if self._id:
            self._dispose(self._deleter())
        self._id = self._texture = 0
        self._renderbuffers.clear()
        self._valid = False

    def __del__(self):
        if getattr(self, "_id", 0):
            self._defer(self._deleter())

    def width(self):
        """Return the width in physical pixels."""
        return self._size.width()

    def height(self):
        """Return the height in physical pixels."""
        return self._size.height()

    def size(self):
        """Return the dimensions in physical pixels."""
        return QSize(self._size)

    def format(self):
        """Return the framebuffer format, including the actual sample count."""
        return QOpenGLFramebufferObjectFormat(self._format)

    def attachment(self):
        """Return the depth and stencil attachment mode."""
        return self._format.attachment()

    def handle(self):
        """Return the native framebuffer name."""
        return self._id if self.isValid() else 0

    def texture(self):
        """Return the color texture name, or zero for a multisample target."""
        return self._texture if self.isValid() else 0

    def textures(self):
        """Return the color texture names."""
        return [self.texture()] if self.texture() else []

    def isValid(self):
        """Return whether the driver accepted the framebuffer and it still exists."""
        return self._valid and self.isCreated()

    def isBound(self):
        """Return whether this is the current draw framebuffer."""
        return self.isValid() and self._compatible_context() and self._gl()._integer(0x8CA6) == self._id

    def _compatible_context(self):
        return self._compatible(QOpenGLContext.currentContext())

    def bind(self):
        """Bind this framebuffer to the read and draw targets."""
        if self.isValid() and self._compatible_context():
            self._gl()._raw("BindFramebuffer")(_FRAMEBUFFER, self._id)
            return True
        return False

    def release(self):
        """Rebind the context's default framebuffer."""
        return self._compatible_context() and self.bindDefault()

    @staticmethod
    def bindDefault():
        """Rebind the current context's default framebuffer."""
        if not QOpenGLContext.currentContext():
            return False
        current_gl().glBindFramebuffer(_FRAMEBUFFER, 0)
        return True

    @staticmethod
    def hasOpenGLFramebufferObjects():
        """Return whether the current context supports framebuffer objects."""
        if not QOpenGLContext.currentContext():
            return False
        gl = current_gl()
        context = gl._context()
        return _modern(gl) or context.isOpenGLES() or any(
            context.hasExtension(name) for name in (b"GL_ARB_framebuffer_object", b"GL_EXT_framebuffer_object"))

    @staticmethod
    def hasOpenGLFramebufferBlit():
        """Return whether the current context supports framebuffer blits."""
        if not QOpenGLContext.currentContext():
            return False
        gl = current_gl()
        return _modern(gl) or gl._context().hasExtension(b"GL_EXT_framebuffer_blit")

    def toImage(self, flipped=True, colorAttachmentIndex=0):
        """Read the color attachment into an RGBA image, resolving MSAA first."""
        if not self.isValid() or not self._compatible_context() or colorAttachmentIndex:
            return QImage()
        gl = self._gl()
        if self._format.samples():
            fmt = self.format()
            fmt.setSamples(0)
            fmt.setAttachment(self.NoAttachment)
            resolve = QOpenGLFramebufferObject(self._size, fmt)
            scissor = gl.glIsEnabled(0x0C11)
            try:
                gl.glDisable(0x0C11)
                self.blitFramebuffer(resolve, self)
                return resolve.toImage(flipped)
            finally:
                if scissor:
                    gl.glEnable(0x0C11)
                resolve.destroy()
        with _bindings(gl) as bind:
            target = _READ if _modern(gl) or gl._context().hasExtension(b"GL_EXT_framebuffer_blit") else _FRAMEBUFFER
            bind(target, self._id)
            if _modern(gl):
                old_read = gl._integer(0x0C02)
                gl.glReadBuffer(_COLOR)
                try:
                    return read_image(gl, self.width(), self.height(), flipped)
                finally:
                    gl.glReadBuffer(old_read)
            return read_image(gl, self.width(), self.height(), flipped)

    @staticmethod
    def blitFramebuffer(target, *args, buffers=0x4000, filter=0x2600):
        """Copy selected buffers between framebuffers, optionally scaling rectangles."""
        if not args:
            raise TypeError("expected a source framebuffer")
        gl = current_gl()
        if isinstance(args[0], QRect):
            target_rect, source, source_rect, *options = args
        else:
            source, *options = args
            if target is None and source is None:
                return
            target_rect = QRect(0, 0, (target or source).width(), (target or source).height())
            source_rect = QRect(0, 0, (source or target).width(), (source or target).height())
        if options:
            buffers = options[0]
        if len(options) >= 2:
            filter = options[1]
        if len(options) > 2:
            raise TypeError("only the first color attachment is supported")
        if any(fbo is not None and not fbo._compatible_context() for fbo in (target, source)):
            raise RuntimeError("cannot blit framebuffers from another context")
        default = gl._context().defaultFramebufferObject()
        with _bindings(gl) as bind:
            bind(_READ, default if source is None else source.handle())
            bind(_DRAW, default if target is None else target.handle())
            gl.glBlitFramebuffer(source_rect.x(), source_rect.y(),
                                 source_rect.x() + source_rect.width(), source_rect.y() + source_rect.height(),
                                 target_rect.x(), target_rect.y(),
                                 target_rect.x() + target_rect.width(), target_rect.y() + target_rect.height(),
                                 buffers, filter)
