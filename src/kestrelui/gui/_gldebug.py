"""KHR_debug message values and synchronous driver logging."""

from collections import deque
import ctypes as C
from enum import IntEnum
from weakref import ref

from kestrelui.core._dispatch import _signal
from kestrelui.core._signedflag import _SignedFlag
from kestrelui.core import QObject, Signal

from ._glfunctions import _PROC
from .opengl import QOpenGLContext

_CALLBACK = _PROC(None, C.c_uint, C.c_uint, C.c_uint, C.c_uint, C.c_int, C.c_void_p, C.c_void_p)


class QOpenGLDebugMessage:
    """A driver or application OpenGL debug message."""

    class Source(_SignedFlag):
        """Origin of a debug message."""
        InvalidSource = 0
        APISource = 1
        WindowSystemSource = 2
        ShaderCompilerSource = 4
        ThirdPartySource = 8
        ApplicationSource = 16
        OtherSource = 32
        AnySource = -1

    class Type(_SignedFlag):
        """Category of debug message."""
        InvalidType = 0
        ErrorType = 1
        DeprecatedBehaviorType = 2
        UndefinedBehaviorType = 4
        PortabilityType = 8
        PerformanceType = 16
        OtherType = 32
        MarkerType = 64
        GroupPushType = 128
        GroupPopType = 256
        AnyType = -1

    class Severity(_SignedFlag):
        """Importance level of a debug message."""
        InvalidSeverity = 0
        HighSeverity = 1
        MediumSeverity = 2
        LowSeverity = 4
        NotificationSeverity = 8
        AnySeverity = -1

    locals().update(Source.__members__)
    locals().update(Type.__members__)
    locals().update(Severity.__members__)

    def __init__(self, other=None, *, _values=None):
        self._values = (other._values if isinstance(other, QOpenGLDebugMessage) else
                        _values or ("", 0, self.InvalidSeverity, self.InvalidType, self.InvalidSource))

    def message(self):
        """Return the message text."""
        return self._values[0]

    def id(self):
        """Return the source-assigned ID."""
        return self._values[1]

    def severity(self):
        """Return the message severity."""
        return self._values[2]

    def type(self):
        """Return the message category."""
        return self._values[3]

    def source(self):
        """Return the message origin."""
        return self._values[4]

    @staticmethod
    def createApplicationMessage(text, id=0, severity=NotificationSeverity, type=OtherType):
        """Construct a message originating in application code."""
        cls = QOpenGLDebugMessage
        return cls(_values=(str(text), int(id), cls.Severity(severity), cls.Type(type), cls.ApplicationSource))

    @staticmethod
    def createThirdPartyMessage(text, id=0, severity=NotificationSeverity, type=OtherType):
        """Construct a message originating in a third-party library."""
        cls = QOpenGLDebugMessage
        return cls(_values=(str(text), int(id), cls.Severity(severity), cls.Type(type), cls.ThirdPartySource))

    def __eq__(self, other):
        return isinstance(other, QOpenGLDebugMessage) and self._values == other._values


_M = QOpenGLDebugMessage
_SOURCES = dict(zip(_M.Source, (0x8246, 0x8247, 0x8248, 0x8249, 0x824A, 0x824B)))
_TYPES = dict(zip(_M.Type, (0x824C, 0x824D, 0x824E, 0x824F, 0x8250, 0x8251, 0x8268, 0x8269, 0x826A)))
_SEVERITIES = dict(zip(_M.Severity, (0x9146, 0x9147, 0x9148, 0x826B)))
_SOURCE_FROM_GL = {value: key for key, value in _SOURCES.items()}
_TYPE_FROM_GL = {value: key for key, value in _TYPES.items()}
_SEVERITY_FROM_GL = {value: key for key, value in _SEVERITIES.items()}


class QOpenGLDebugLogger(QObject):
    """Capture KHR_debug messages from a current OpenGL context."""

    class LoggingMode(IntEnum):
        """Driver callback delivery mode."""
        AsynchronousLogging = 0
        SynchronousLogging = 1

    locals().update(LoggingMode.__members__)
    messageLogged = Signal(QOpenGLDebugMessage)

    def __init__(self, parent=None):
        self._context = None
        self._logging = False
        self._mode = self.AsynchronousLogging
        self._messages = deque(maxlen=1024)
        super().__init__(parent)

    def initialize(self):
        """Associate this logger with a current context that supports debug output."""
        context = QOpenGLContext.currentContext()
        if context is None or type(self).isLogging(self):
            return False
        version = context.format().version()
        if not (context.hasExtension(b"GL_KHR_debug") or
                version >= ((3, 2) if context.isOpenGLES() else (4, 3))):
            return False
        self._context = ref(context)
        self._logging = False
        return True

    def _gl(self):
        context = self._context() if self._context is not None else None
        return context.functions() if context is not None and context is QOpenGLContext.currentContext() else None

    def isLogging(self):
        """Return whether this logger has a registered callback on a live context."""
        context = self._context() if self._context is not None else None
        return bool(self._logging and context is not None and context.isValid())

    def loggingMode(self):
        """Return the callback delivery mode."""
        return self._mode

    def maximumMessageLength(self):
        """Return the driver's message length limit for the current context."""
        gl = self._gl()
        return gl._integer(0x9143) if gl is not None else 0

    def startLogging(self, loggingMode=LoggingMode.AsynchronousLogging):
        """Register a callback and enable driver debug messages."""
        gl = self._gl()
        if gl is None or self._logging:
            return
        context = gl._context()
        if getattr(context, "_debug_callback", None) is not None:
            raise RuntimeError("OpenGL context already has a debug logger")
        self._mode = self.LoggingMode(loggingMode)
        owner = ref(self)

        @_CALLBACK
        def receive(source, type, id, severity, length, data, user):
            logger = owner()
            if logger is None or not logger._logging:
                return
            text = C.string_at(data, length).rstrip(b"\0").decode(errors="replace")
            message = _M(_values=(text, id, _SEVERITY_FROM_GL.get(severity, _M.InvalidSeverity),
                                  _TYPE_FROM_GL.get(type, _M.InvalidType),
                                  _SOURCE_FROM_GL.get(source, _M.InvalidSource)))
            logger._messages.append(message)
            _signal(logger, "messageLogged").emit(message)

        context._debug_callback = receive
        self._logging = True
        gl.glDebugMessageCallback(receive, None)
        gl.glEnable(0x92E0)
        (gl.glEnable if self._mode == self.SynchronousLogging else gl.glDisable)(0x8242)

    def stopLogging(self):
        """Stop delivering messages and unregister the native callback."""
        if not self._logging:
            return
        self._logging = False

        def unregister(gl):
            gl.glDebugMessageCallback(None, None)
            gl._context()._debug_callback = None

        gl = self._gl()
        owner = self._context() if self._context is not None else None
        if gl is not None:
            unregister(gl)
        elif owner is not None and owner.isValid():
            owner._cleanup.append(unregister)

    def loggedMessages(self):
        """Return and clear the messages received by the logger."""
        messages = list(self._messages)
        self._messages.clear()
        return messages

    def logMessage(self, debugMessage):
        """Insert an application or third-party message into the driver stream."""
        gl = self._gl()
        if gl is not None:
            text = debugMessage.message().encode()
            gl.glDebugMessageInsert(_SOURCES[debugMessage.source()], _TYPES[debugMessage.type()],
                                    debugMessage.id(), _SEVERITIES[debugMessage.severity()], len(text), text)

    def _control(self, enabled, *args, **kwargs):
        values = list(args)
        ids = values.pop(0) if values and isinstance(values[0], (tuple, list)) else None
        sources = values.pop(0) if values else kwargs.pop("sources", _M.AnySource)
        types = values.pop(0) if values else kwargs.pop("types", _M.AnyType)
        severities = values.pop(0) if values else kwargs.pop("severities", _M.AnySeverity)
        if values or kwargs:
            raise TypeError("invalid debug message filter")
        gl = self._gl()
        if gl is None:
            return
        source_codes = [0x1100] if sources == _M.AnySource and ids is None else [
            code for mask, code in _SOURCES.items() if mask & sources]
        type_codes = [0x1100] if types == _M.AnyType and ids is None else [
            code for mask, code in _TYPES.items() if mask & types]
        severity_codes = [0x1100] if severities == _M.AnySeverity or ids is not None else [
            code for mask, code in _SEVERITIES.items() if mask & severities]
        native_ids = (C.c_uint * len(ids))(*ids) if ids else None
        for source in source_codes:
            for type in type_codes:
                for severity in severity_codes:
                    gl.glDebugMessageControl(source, type, severity, len(ids or ()), native_ids, enabled)

    def enableMessages(self, *args, **kwargs):
        """Enable messages matching sources, types, severities or explicit IDs."""
        self._control(True, *args, **kwargs)

    def disableMessages(self, *args, **kwargs):
        """Disable messages matching sources, types, severities or explicit IDs."""
        self._control(False, *args, **kwargs)

    def _destroy(self):
        type(self).stopLogging(self)
        super()._destroy()
