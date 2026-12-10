"""OpenGL widgets composited into KestrelUI's raster widget tree."""

from enum import IntEnum

from kestrelui.core import Signal

from ..gui._glpaint import _GLPaint
from .widget import QWidget


class QOpenGLWidget(_GLPaint, QWidget):
    """An offscreen GL framebuffer presented as part of normal widget painting."""

    class UpdateBehavior(IntEnum):
        """Whether the GL framebuffer should preserve the previous frame."""
        NoPartialUpdate = 0
        PartialUpdate = 1

    locals().update(UpdateBehavior.__members__)

    aboutToCompose = Signal()
    frameSwapped = Signal()
    aboutToResize = Signal()
    resized = Signal()

    def __init__(self, parent=None, flags=0):
        self._init_gl()
        self._gl_onscreen = False
        self._gl_update_behavior = self.NoPartialUpdate
        super().__init__(parent, flags)

    def setUpdateBehavior(self, updateBehavior):
        """Choose whether to preserve framebuffer contents between paints."""
        self._gl_update_behavior = self.UpdateBehavior(updateBehavior)

    def updateBehavior(self):
        """Return the configured framebuffer preservation strategy."""
        return self._gl_update_behavior

    def setTextureFormat(self, textureFormat):
        """Request a GL internal color format before framebuffer creation."""
        if self._gl_fbo is None:
            self._gl_texture_format = int(textureFormat)

    def textureFormat(self):
        """Return the framebuffer's internal color format."""
        if self._gl_fbo is not None:
            return self._gl_fbo.format().internalTextureFormat()
        return self._gl_texture_format

    def paintEvent(self, event):
        """Render OpenGL and composite the image with normal widget clipping."""
        if self._composite_gl() and self._gl_onscreen:
            window = type(self).window(self)
            if window._painting_window:
                pending = getattr(window, "_gl_composition", None)
                if pending is None:
                    pending = window._gl_composition = []
                pending.append(self)

    def _paint_widget(self, *args, onscreen, **kwargs):
        previous = getattr(self, "_gl_onscreen", False)
        self._gl_onscreen = onscreen
        try:
            super()._paint_widget(*args, onscreen=onscreen, **kwargs)
        finally:
            self._gl_onscreen = previous

    def _destroy(self):
        if not self._deleted and not self._destroying and not self._gl_releasing:
            self._release_gl()
            super()._destroy()
