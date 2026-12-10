"""OpenGL context, version profile and offscreen surface APIs."""

from contextlib import contextmanager
import logging
import re
from threading import local
from weakref import WeakSet, finalize, ref

from kestrelui.core._dispatch import _signal
from kestrelui.core import QObject, QSize, Signal
from kestrelui.platform._glcontext import ContextSpec, create_context

from ._glfunctions import QOpenGLFunctions
from .surface import QSurface, QSurfaceFormat

_tls = local()
_logged_unavailable = False


def _unavailable(error):
    global _logged_unavailable
    if not _logged_unavailable:
        _logged_unavailable = True
        logging.getLogger(__name__).warning("OpenGL unavailable: %s", error)


def _primary_screen():
    from .guiapplication import QGuiApplication
    return QGuiApplication.primaryScreen() if QGuiApplication.instance() is not None else None


class QOpenGLVersionProfile:
    """Value type selecting an OpenGL version and profile for a function table."""

    def __init__(self, format=None):
        if isinstance(format, QOpenGLVersionProfile):
            self._version, self._profile = format.version(), format.profile()
        else:
            self._version = format.version() if format is not None else (0, 0)
            self._profile = format.profile() if format is not None else QSurfaceFormat.NoProfile

    def setVersion(self, major, minor):
        """Set the requested major and minor version."""
        self._version = int(major), int(minor)

    def version(self):
        """Return the requested version pair."""
        return self._version

    def setProfile(self, profile):
        """Set the requested context profile."""
        self._profile = QSurfaceFormat.OpenGLContextProfile(profile)

    def profile(self):
        """Return the requested context profile."""
        return self._profile

    def isValid(self):
        """Return whether a positive major version is specified."""
        return self._version[0] > 0

    def hasProfiles(self):
        """Return whether the version distinguishes core and compatibility profiles."""
        return self._version >= (3, 2)

    def isLegacyVersion(self):
        """Return whether the version predates OpenGL 3.2 profiles."""
        return self._version < (3, 1)

    def __eq__(self, other):
        return isinstance(other, QOpenGLVersionProfile) and (
            self.version(), self.profile()) == (other.version(), other.profile())


class QOpenGLContextGroup(QObject):
    """The set of live contexts sharing GL objects."""

    def __init__(self):
        super().__init__()
        self._contexts = WeakSet()
        self._cleanup = []

    def shares(self):
        """Return live contexts in this share group."""
        return list(self._contexts)

    @staticmethod
    def currentContextGroup():
        """Return the group associated with the thread's current context."""
        context = QOpenGLContext.currentContext()
        return context.shareGroup() if context is not None else None


class QOpenGLContext(QObject):
    """A native SDL or EGL OpenGL context backed by an offscreen drawable."""

    aboutToBeDestroyed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._requested = QSurfaceFormat.defaultFormat()
        self._format = QSurfaceFormat(self._requested)
        self._share = self._group = self._native = self._finalizer = None
        self._surface = self._screen = None
        self._functions = None
        self._version_functions = {}
        self._extensions = set()
        self._default_fbo = 0
        self._closing = False
        self._cleanup = []
        self._debug_callback = None

    def setFormat(self, format):
        """Copy the requested format for the next create call."""
        self._requested = QSurfaceFormat(format)
        if not type(self).isValid(self):
            self._format = QSurfaceFormat(format)

    def format(self):
        """Return the driver version and requested drawable preferences."""
        return QSurfaceFormat(self._format)

    def setShareContext(self, shareContext):
        """Set the context whose objects the next native context should share."""
        self._share = ref(shareContext) if shareContext is not None else None

    def shareContext(self):
        """Return the context originally requested for sharing."""
        return self._share() if self._share is not None else None

    def shareGroup(self):
        """Return the live share group, or None until creation."""
        return self._group

    @staticmethod
    def areSharing(first, second):
        """Return whether two live contexts share GL objects."""
        return first.shareGroup() is not None and first.shareGroup() is second.shareGroup()

    def setScreen(self, screen):
        """Set the screen associated with the context."""
        self._screen = screen

    def screen(self):
        """Return the requested or primary screen."""
        return self._screen or _primary_screen()

    def _spec(self):
        fmt = self._requested
        if fmt.renderableType() == fmt.OpenVG:
            raise RuntimeError("OpenVG context creation is unavailable")
        return ContextSpec(fmt.version(), int(fmt.profile()), int(fmt.options()),
                           fmt.renderableType() == fmt.OpenGLES,
                           (fmt.redBufferSize(), fmt.greenBufferSize(), fmt.blueBufferSize(),
                            fmt.alphaBufferSize()), fmt.depthBufferSize(),
                           fmt.stencilBufferSize(), fmt.samples(), int(fmt.swapBehavior()))

    def create(self):
        """Allocate the native context and return whether creation succeeded."""
        if self._closing or self._deleted:
            return False
        self._release()
        previous = type(self).currentContext()
        previous_surface = previous.surface() if previous is not None else None
        try:
            share = type(self).shareContext(self)
            if share is not None and not share.isValid():
                raise RuntimeError("share context has not been created")
            self._native = create_context(self._spec(), share._native if share is not None else None)
            self._finalizer = finalize(self, self._native.close)
            self._functions = QOpenGLFunctions(self)
            if not self._make_current(None):
                raise RuntimeError("could not make the new GL context current")
            self._inspect()
        except (RuntimeError, AttributeError, ValueError) as error:
            self._release()
            _unavailable(error)
            return False
        finally:
            if type(self).currentContext() is self:
                type(self).doneCurrent(self)
            if previous is not None:
                previous._make_current(previous_surface)
        self._group = share._group if share is not None else QOpenGLContextGroup()
        self._group._contexts.add(self)
        return True

    def _inspect(self):
        gl = self._functions
        version = gl.glGetString(0x1F02) or b""
        match = re.search(rb"(\d+)\.(\d+)", version)
        if not match:
            raise RuntimeError("driver returned no OpenGL version")
        fmt = QSurfaceFormat(self._requested)
        fmt.setVersion(*map(int, match.groups()))
        fmt.setRenderableType(fmt.OpenGLES if version.startswith(b"OpenGL ES") else fmt.OpenGL)
        fmt.setProfile(fmt.NoProfile)
        if fmt.version() >= (3, 2) and fmt.renderableType() == fmt.OpenGL:
            fmt.setProfile(gl._integer(0x9126) & 3)
        if fmt.version() >= (3, 0):
            flags = gl._integer(0x821E)
            fmt.setOption(fmt.DebugContext, bool(flags & 2))
            if fmt.renderableType() == fmt.OpenGL:
                fmt.setOption(fmt.DeprecatedFunctions, not flags & 1 and fmt.profile() != fmt.CoreProfile)
            self._extensions = {extension for index in range(gl._integer(0x821D))
                                if (extension := gl.glGetStringi(0x1F03, index))}
        else:
            self._extensions = set((gl.glGetString(0x1F03) or b"").split())
        drawable = self._native.drawable_format()
        for channel in ("red", "green", "blue", "alpha", "depth", "stencil"):
            if channel in drawable:
                getattr(fmt, "set" + channel.title() + "BufferSize")(drawable[channel])
        if "samples" in drawable:
            fmt.setSamples(drawable["samples"])
        if "stereo" in drawable:
            fmt.setStereo(bool(drawable["stereo"]))
        if "double_buffer" in drawable:
            fmt.setSwapBehavior(fmt.DoubleBuffer if drawable["double_buffer"] else fmt.SingleBuffer)
        self._format = fmt

    def isValid(self):
        """Return whether a native context is live."""
        return self._native is not None

    def isOpenGLES(self):
        """Return whether the negotiated API is OpenGL ES."""
        return self._format.renderableType() == QSurfaceFormat.OpenGLES

    def _make_current(self, surface):
        previous = type(self).currentContext()
        if self._native is None:
            return False
        previous_surface = type(previous).surface(previous) if previous is not None else None
        if previous is not None and type(previous._native) is not type(self._native):
            previous.doneCurrent()
        if not self._native.make_current():
            if previous is not None and previous is not self:
                previous._make_current(previous_surface)
            return False
        _tls.current = ref(self)
        self._surface = surface
        queues = (self._cleanup, self._group._cleanup) if self._group is not None else (self._cleanup,)
        for queue in queues:
            while queue:
                queue.pop()(self._functions)
        return True

    def makeCurrent(self, surface):
        """Make this context current on a valid OpenGL surface."""
        if surface is None or not type(surface).supportsOpenGL(surface):
            return False
        if isinstance(surface, QOffscreenSurface) and not type(surface).isValid(surface):
            return False
        if not self._make_current(surface):
            return False
        if isinstance(surface, QOffscreenSurface):
            surface._actual = type(self).format(self)
        return True

    def doneCurrent(self):
        """Release a current binding on this thread."""
        if type(self).currentContext() is self:
            self._native.done_current()
            _tls.current = None
            self._surface = None

    @staticmethod
    def currentContext():
        """Return the KestrelUI context currently bound to this thread."""
        bound = getattr(_tls, "current", None)
        context = bound() if bound is not None else None
        if context is not None and context._native is not None and context._native.is_current():
            return context
        _tls.current = None
        return None

    @staticmethod
    def globalShareContext():
        """Return the application's live shared widget context, if any."""
        from .guiapplication import QGuiApplication
        app = QGuiApplication.instance()
        context = getattr(app, "_gl_share_context", None)
        return context if context is not None and context.isValid() else None

    def surface(self):
        """Return the surface last made current on this context."""
        return self._surface if type(self).currentContext() is self else None

    def swapBuffers(self, surface):
        """Swap the native offscreen drawable if it is current."""
        if surface is not None and type(self).surface(self) is surface:
            self._native.swap()

    def defaultFramebufferObject(self):
        """Return the widget FBO when painting a widget, otherwise zero."""
        return self._default_fbo if type(self).currentContext() is self else 0

    def functions(self):
        """Return the context's ctypes-backed GL function table."""
        return self._functions

    def versionFunctions(self, versionProfile=None):
        """Return the common function subset for a compatible desktop profile."""
        if not type(self).isValid(self) or type(self).isOpenGLES(self):
            return None
        if isinstance(versionProfile, QSurfaceFormat):
            versionProfile = QOpenGLVersionProfile(versionProfile)
        if versionProfile is not None and versionProfile.isValid():
            if versionProfile.version() > self._format.version():
                return None
            profile = versionProfile.profile()
            if profile != QSurfaceFormat.NoProfile and profile != self._format.profile():
                return None
        from kestrelui._glversions import QOpenGLFunctions_2_0, QOpenGLFunctions_2_1, QOpenGLFunctions_4_1_Core

        version = versionProfile.version() if versionProfile is not None and versionProfile.isValid() else self._format.version()
        if version <= (2, 0):
            table = QOpenGLFunctions_2_0
        elif version < (4, 1):
            table = QOpenGLFunctions_2_1
        else:
            table = QOpenGLFunctions_4_1_Core
        if table not in self._version_functions:
            self._version_functions[table] = table(self)
        return self._version_functions[table]

    def extensions(self):
        """Return the advertised GL extension names as bytes."""
        return self._extensions.copy()

    def hasExtension(self, extension):
        """Check whether the driver advertises an extension."""
        name = extension.encode() if isinstance(extension, str) else bytes(extension)
        return name in self._extensions

    def getProcAddress(self, procName):
        """Return the driver entry point address, or None."""
        name = procName.encode() if isinstance(procName, str) else bytes(procName)
        return self._native.address(name) if self._native is not None else None

    def _release(self, cleanup=None):
        if self._native is None or self._closing:
            return
        self._closing = True
        try:
            _signal(self, "aboutToBeDestroyed").emit()
        finally:
            try:
                if cleanup is not None:
                    cleanup()
            finally:
                self._close_native()

    def _close_native(self):
        type(self).doneCurrent(self)
        if self._group is not None:
            self._group._contexts.discard(self)
        self._finalizer()
        self._native = self._group = self._surface = self._functions = None
        self._extensions.clear()
        self._version_functions.clear()
        self._cleanup.clear()
        self._debug_callback = None
        self._default_fbo = 0
        self._format = QSurfaceFormat(self._requested)
        self._closing = False

    def _destroy(self):
        if not self._deleted and not self._destroying and not self._closing:
            self._release()
            super()._destroy()


@contextmanager
def current_scope(context, surface):
    """Temporarily bind a context and restore the previous KestrelUI context."""
    previous = QOpenGLContext.currentContext()
    previous_surface = previous.surface() if previous is not None else None
    if not type(context).makeCurrent(context, surface):
        raise RuntimeError("could not bind the OpenGL drawable")
    try:
        yield type(context).functions(context)
    finally:
        if previous is not context:
            type(context).doneCurrent(context)
        if previous is not None and previous.isValid():
            previous._make_current(previous_surface)


class QOffscreenSurface(QObject, QSurface):
    """A logical OpenGL surface using the native drawable owned by its context."""

    screenChanged = Signal(object)

    def __init__(self, screen=None, parent=None):
        QObject.__init__(self, parent)
        QSurface.__init__(self, self.Offscreen)
        self._requested = QSurfaceFormat.defaultFormat()
        self._actual = None
        self._screen = screen or _primary_screen()

    def setFormat(self, format):
        """Set preferences for the next create call."""
        self._requested = QSurfaceFormat(format)

    def requestedFormat(self):
        """Return the requested format."""
        return QSurfaceFormat(self._requested)

    def format(self):
        """Return the format negotiated by the most recent context binding."""
        return QSurfaceFormat(self._actual or self._requested)

    def setScreen(self, screen):
        """Associate the drawable with a screen."""
        screen = screen or _primary_screen()
        if screen is not self._screen:
            self._screen = screen
            _signal(self, "screenChanged").emit(screen)

    def screen(self):
        """Return the associated screen."""
        return self._screen

    def _use_context(self, context):
        self._actual = type(context).format(context)

    def create(self):
        """Validate that an offscreen drawable can be created for this format."""
        if type(self).isValid(self):
            return
        probe = QOpenGLContext()
        probe.setFormat(self._requested)
        if probe.create():
            self._use_context(probe)
        probe._destroy()

    def destroy(self):
        """Invalidate the surface and release any current binding on this thread."""
        current = QOpenGLContext.currentContext()
        if current is not None and current.surface() is self:
            current.doneCurrent()
        self._actual = None

    def isValid(self):
        """Return whether the drawable has been successfully created."""
        return self._actual is not None

    def size(self):
        """Return the nominal one-pixel drawable size."""
        return QSize(1, 1)

    def surfaceType(self):
        """Return the OpenGL surface type."""
        return self.OpenGLSurface

    def _destroy(self):
        type(self).destroy(self)
        super()._destroy()
