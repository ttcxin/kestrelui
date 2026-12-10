"""Shared OpenGL render-to-image lifecycle for widgets and raster windows."""

from enum import IntEnum
from math import ceil
import ctypes as C

import skia

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QRectF, Qt, Signal

from ._glframebuffer import QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat
from .image import QImage
from .opengl import QOffscreenSurface, QOpenGLContext, current_scope, _unavailable
from .painter import QPainter
from .surface import QSurfaceFormat
from .window import QPaintDeviceWindow


class _GLPaint:
    """Own one draw target and composite its readback through QPainter."""

    def _init_gl(self, share=None):
        self._gl_format = QSurfaceFormat.defaultFormat()
        self._gl_context = self._gl_surface = self._gl_fbo = None
        self._gl_failed = self._gl_initialized = self._gl_releasing = False
        self._gl_rendering = False
        self._gl_recorder = self._gl_record_canvas = self._gl_overlay = None
        self._gl_size = None
        self._gl_image = QImage()
        self._gl_texture_format = 0
        self._gl_explicit_share = share

    def _ensure_gl(self):
        if self._gl_context is not None:
            return type(self._gl_context).isValid(self._gl_context)
        if self._gl_failed or self._gl_releasing:
            return False
        context = QOpenGLContext(self)
        type(context).setFormat(context, self._gl_format)
        share = self._gl_explicit_share
        if share is None and type(self._kestrel_app).testAttribute(Qt.AA_ShareOpenGLContexts):
            share = QOpenGLContext.globalShareContext()
        if share is not None:
            context.setShareContext(share)
        if not type(context).create(context):
            self._gl_failed = True
            context._destroy()
            return False
        if type(self._kestrel_app).testAttribute(Qt.AA_ShareOpenGLContexts) and QOpenGLContext.globalShareContext() is None:
            # Keep the group alive independently of whichever widget was first.
            root = QOpenGLContext(self._kestrel_app)
            root.setFormat(context.format())
            root.setShareContext(context)
            if root.create():
                self._kestrel_app._gl_share_context = root
            else:
                root._destroy()
        surface = QOffscreenSurface(parent=self)
        type(surface).setFormat(surface, self._gl_format)
        surface._use_context(context)
        self._gl_context, self._gl_surface = context, surface
        return True

    def initializeGL(self):
        """Initialize GL resources once with the new context current."""

    def resizeGL(self, w, h):
        """Update GL state for a new logical size or device-pixel ratio."""

    def paintGL(self):
        """Draw the current frame into the bound framebuffer."""

    def context(self):
        """Return the initialized context, or None if unavailable."""
        return self._gl_context

    def isValid(self):
        """Return whether this object's OpenGL context is valid."""
        return self._gl_context is not None and self._gl_context.isValid()

    def setFormat(self, format):
        """Set the requested GL format before initialization."""
        if self._gl_context is None:
            self._gl_format = QSurfaceFormat(format)
            self._gl_failed = False

    def format(self):
        """Return the negotiated format, or the request before initialization."""
        fmt = self._gl_context.format() if self._gl_context is not None else QSurfaceFormat(self._gl_format)
        if self._gl_fbo is not None:
            fmt.setSamples(self._gl_fbo.format().samples())
        return fmt

    def defaultFramebufferObject(self):
        """Return the current render target name, which can change on resize."""
        return self._gl_fbo.handle() if self._gl_fbo is not None else 0

    def _initialize_gl(self):
        if not self._gl_initialized:
            self._gl_initialized = True
            _virtual(self, "initializeGL")()

    def _resize_gl(self, gl):
        widget_type = type(self)
        w, h, dpr = widget_type.width(self), widget_type.height(self), widget_type.devicePixelRatio(self)
        size = w, h, dpr
        if size == self._gl_size and self._gl_fbo is not None:
            return True
        if w < 1 or h < 1:
            return False
        fmt = QOpenGLFramebufferObjectFormat()
        requested = self._gl_format
        fmt.setSamples(requested.samples())
        fmt.setAttachment(QOpenGLFramebufferObject.CombinedDepthStencil if requested.stencilBufferSize() != 0
                          else QOpenGLFramebufferObject.Depth if requested.depthBufferSize() != 0
                          else QOpenGLFramebufferObject.NoAttachment)
        if self._gl_texture_format:
            fmt.setInternalTextureFormat(self._gl_texture_format)
        if hasattr(self, "aboutToResize"):
            _signal(self, "aboutToResize").emit()
        fbo = QOpenGLFramebufferObject(ceil(w * dpr), ceil(h * dpr), fmt)
        if not fbo.isValid():
            _unavailable("could not allocate the OpenGL render framebuffer")
            return False
        if self._gl_fbo is not None:
            self._gl_fbo.destroy()
        self._gl_fbo, self._gl_size = fbo, size
        self._bind_fbo(gl)
        self._clear_new_fbo(gl)
        _virtual(self, "resizeGL")(w, h)
        if hasattr(self, "resized"):
            _signal(self, "resized").emit()
        return True

    @staticmethod
    def _clear_new_fbo(gl):
        # Clear a newly allocated target without changing the application's clear state.
        color = (C.c_float * 4)()
        mask = (C.c_ubyte * 4)()
        gl.glGetFloatv(0x0C22, color)
        gl.glGetBooleanv(0x0C23, mask)
        scissor = gl.glIsEnabled(0x0C11)
        gl.glDisable(0x0C11)
        gl.glColorMask(True, True, True, True)
        gl.glClearColor(0, 0, 0, 0)
        gl.glClear(0x4000)
        gl.glClearColor(*color)
        gl.glColorMask(*mask)
        if scissor:
            gl.glEnable(0x0C11)

    def _bind_fbo(self, gl, viewport=True):
        fbo = self._gl_fbo
        fbo.bind()
        self._gl_context._default_fbo = fbo.handle()
        if viewport:
            gl.glViewport(0, 0, fbo.width(), fbo.height())

    def makeCurrent(self):
        """Bind the context and its framebuffer for application GL commands."""
        if self._gl_releasing:
            if self._gl_context is not None and self._gl_context.makeCurrent(self._gl_surface):
                if self._gl_fbo is not None:
                    self._bind_fbo(self._gl_context.functions(), viewport=False)
            return
        if self._ensure_gl() and self._gl_context.makeCurrent(self._gl_surface):
            gl = self._gl_context.functions()
            self._initialize_gl()
            if self._resize_gl(gl):
                self._bind_fbo(gl, viewport=False)

    def doneCurrent(self):
        """Release this object's GL context from the calling thread."""
        if self._gl_context is not None:
            self._gl_context.doneCurrent()

    def _paint_gl_pass(self):
        _virtual(self, "paintGL")()

    def _render_gl(self):
        if self._gl_rendering or self._gl_releasing or not self._ensure_gl():
            return self._gl_image
        self._gl_rendering = True
        self._gl_overlay = None
        try:
            with current_scope(self._gl_context, self._gl_surface) as gl:
                self._initialize_gl()
                if not self._resize_gl(gl):
                    return QImage()
                self._bind_fbo(gl)
                self._invalidate_gl(gl)
                self._paint_gl_pass()
                image = self._gl_fbo.toImage()
                type(image).setDevicePixelRatio(image, self._gl_size[2])
                self._gl_image = image
                return image
        finally:
            self._gl_rendering = False
            if self._gl_recorder is not None:
                painter = self._paint_painter() if self._paint_painter is not None else None
                if painter is not None and painter.device() is self:
                    painter.end()
                self._gl_overlay = self._gl_recorder.finishRecordingAsPicture()
                self._gl_recorder = self._gl_record_canvas = None

    def _begin_paint(self):
        if not self._gl_rendering or self._gl_fbo is None:
            return super()._begin_paint()
        if self._gl_recorder is None:
            self._gl_recorder = skia.PictureRecorder()
            self._gl_record_canvas = self._gl_recorder.beginRecording(
                self._gl_fbo.width(), self._gl_fbo.height())
        return self._gl_record_canvas

    def _paint_parameters(self):
        dpr, size, font = super()._paint_parameters()
        if self._gl_record_canvas is not None:
            dpr = self._gl_size[2]
        return dpr, size, font

    def _invalidate_gl(self, gl):
        """Discard previous attachments before drawing when the driver supports it."""
        if self._gl_update_behavior or type(self._gl_context).format(self._gl_context).version() < (
                (3, 0) if type(self._gl_context).isOpenGLES(self._gl_context) else (4, 3)):
            return
        self._bind_fbo(gl, viewport=False)
        attachments = [0x8CE0]
        mode = self._gl_fbo.attachment()
        if mode != self._gl_fbo.NoAttachment:
            attachments.append(0x8D00)
        if mode == self._gl_fbo.CombinedDepthStencil:
            attachments.append(0x8D20)
        gl.glInvalidateFramebuffer(0x8D40, len(attachments), (C.c_uint * len(attachments))(*attachments))

    def grabFramebuffer(self):
        """Render and return an RGBA snapshot at the current device-pixel ratio."""
        if self._gl_rendering and self._gl_fbo is not None and QOpenGLContext.currentContext() is self._gl_context:
            image = self._gl_fbo.toImage()
            image.setDevicePixelRatio(self._gl_size[2])
            return image
        return QImage(self._render_gl())

    def _composite_gl(self):
        image = self._render_gl()
        if not type(image).isNull(image):
            with QPainter(self) as painter:
                painter.drawImage(QRectF(0, 0, type(self).width(self), type(self).height(self)), image)
            if self._gl_overlay is not None:
                canvas = super()._begin_paint()
                canvas.drawPicture(self._gl_overlay)
                self._gl_overlay = None
            return True
        return False

    def _release_gl(self):
        context = self._gl_context
        if context is None or self._gl_releasing:
            return
        self._gl_releasing = True
        try:
            previous = QOpenGLContext.currentContext()
            surface = previous.surface() if previous is not None else None
            try:
                if self._gl_fbo is not None and type(context).makeCurrent(context, self._gl_surface):
                    self._bind_fbo(type(context).functions(context), viewport=False)
                # The native context and FBO both remain usable by cleanup slots.
                def release_fbo():
                    if self._gl_fbo is not None and type(context).makeCurrent(context, self._gl_surface):
                        self._gl_fbo.destroy()

                context._release(release_fbo)
                context._destroy()
            finally:
                if previous is not None and previous is not context and previous.isValid():
                    previous._make_current(surface)
                self._gl_surface._destroy()
                self._gl_context = self._gl_surface = self._gl_fbo = None
                self._gl_initialized = self._gl_failed = False
                self._gl_size = None
                self._gl_image = QImage()
                self._gl_overlay = None
        finally:
            self._gl_releasing = False


class QOpenGLWindow(_GLPaint, QPaintDeviceWindow):
    """A QWindow that renders OpenGL into its raster backing store."""

    class UpdateBehavior(IntEnum):
        """Framebuffer preservation strategies."""
        NoPartialUpdate = 0
        PartialUpdateBlit = 1
        PartialUpdateBlend = 2

    locals().update(UpdateBehavior.__members__)
    frameSwapped = Signal()

    def __init__(self, *args, updateBehavior=UpdateBehavior.NoPartialUpdate, parent=None):
        share = None
        if args and isinstance(args[0], QOpenGLContext):
            share, *args = args
        if args:
            updateBehavior, *args = args
        if args:
            parent, *args = args
        if args:
            raise TypeError("too many QOpenGLWindow arguments")
        super().__init__(parent)
        self._init_gl(share)
        self._gl_update_behavior = self.UpdateBehavior(updateBehavior)
        self._gl_presented = False
        type(self).setSurfaceType(self, self.OpenGLSurface)

    def updateBehavior(self):
        """Return the requested framebuffer preservation strategy."""
        return self._gl_update_behavior

    def paintUnderGL(self):
        """Draw an optional GL underlay before paintGL."""

    def paintOverGL(self):
        """Draw an optional GL overlay after paintGL."""

    def _paint_gl_pass(self):
        if self._gl_update_behavior:
            _virtual(self, "paintUnderGL")()
        super()._paint_gl_pass()
        if self._gl_update_behavior:
            _virtual(self, "paintOverGL")()

    def paintEvent(self, event):
        """Render OpenGL and composite the result into the raster back buffer."""
        self._gl_presented = self._composite_gl()

    def _draw(self):
        self._gl_presented = False
        super()._draw()
        if self._gl_presented:
            _signal(self, "frameSwapped").emit()

    def destroy(self):
        """Release the offscreen context and the native raster window."""
        self._release_gl()
        super().destroy()
