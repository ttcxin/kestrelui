"""Ownership and buffer objects for the ctypes OpenGL layer."""

import ctypes as C
from enum import IntEnum
from weakref import ref

from kestrelui.core import QObject

from .opengl import QOpenGLContext


def current_gl():
    context = QOpenGLContext.currentContext()
    if context is None:
        raise RuntimeError("A current QOpenGLContext is required")
    return type(context).functions(context)


def buffer_data(data, size=None):
    """Pin bytes or a buffer for a synchronous GL call."""
    if data is None or isinstance(data, (int, C.c_void_p)):
        return data, size
    try:
        view = memoryview(data).cast("B")
    except (TypeError, ValueError):
        if size is None:
            raise TypeError("a buffer or an explicit byte count is required") from None
        return data, size
    count = len(view) if size is None else size
    if not 0 <= count <= len(view):
        raise ValueError("byte count exceeds source buffer")
    return C.create_string_buffer(view[:count].tobytes(), count), count


class _Resource:
    """Track the creating context and defer deletion until it is usable."""

    _kind = None
    _shared = True

    def _init_resource(self):
        self._owner = None
        self._id = 0
        self._group = None

    def _adopt(self, gl, name):
        owner = gl._context()
        self._owner = ref(owner)
        self._group = ref(type(owner).shareGroup(owner)) if type(owner).shareGroup(owner) is not None else None
        self._id = name

    def _live_owner(self):
        owner = self._owner() if self._owner is not None else None
        group = self._group() if self._group is not None else None
        if owner is not None and type(owner).isValid(owner) and type(owner).shareGroup(owner) is group:
            return owner
        if self._shared and group is not None:
            return next(iter(group.shares()), None)
        return None

    def _compatible(self, context):
        owner = self._live_owner()
        return owner is not None and context is not None and (
            owner is context or (self._shared and QOpenGLContext.areSharing(owner, context)))

    def _gl(self):
        current = QOpenGLContext.currentContext()
        if not self._compatible(current):
            raise RuntimeError("The OpenGL object requires a current compatible context")
        return type(current).functions(current)

    def _dispose(self, delete):
        owner = self._live_owner()
        if owner is None:
            return
        current = QOpenGLContext.currentContext()
        if self._compatible(current):
            delete(type(current).functions(current))
        else:
            self._defer(delete, owner)

    def _defer(self, delete, owner=None):
        if owner is None:
            owner = self._live_owner()
        if owner is not None:
            queue = owner.shareGroup()._cleanup if self._shared else owner._cleanup
            queue.append(delete)

    def isCreated(self):
        """Return whether the GL object exists in a live context."""
        return bool(self._id and self._live_owner() is not None)

    def create(self):
        """Allocate a driver object in the current context."""
        if not self.isCreated():
            gl = current_gl()
            self._adopt(gl, gl._name(self._kind))
        return self.isCreated()

    def destroy(self):
        """Release the driver object, deferring deletion when necessary."""
        if self._id:
            kind, name = self._kind, self._id
            self._dispose(lambda gl: gl._delete(kind, name))
            self._id = 0

    def __del__(self):
        if getattr(self, "_id", 0):
            # A GC callback only enqueues work. Explicit destroy can call GL.
            kind, name = self._kind, self._id
            self._defer(lambda gl: gl._delete(kind, name))


class QOpenGLBuffer(_Resource):
    """A vertex, index or pixel transfer buffer."""

    class Type(IntEnum):
        """GL binding targets."""
        VertexBuffer = 0x8892
        IndexBuffer = 0x8893
        PixelPackBuffer = 0x88EB
        PixelUnpackBuffer = 0x88EC

    class UsagePattern(IntEnum):
        """Driver hints for how buffer data is accessed."""
        StreamDraw = 0x88E0
        StreamRead = 0x88E1
        StreamCopy = 0x88E2
        StaticDraw = 0x88E4
        StaticRead = 0x88E5
        StaticCopy = 0x88E6
        DynamicDraw = 0x88E8
        DynamicRead = 0x88E9
        DynamicCopy = 0x88EA

    class Access(IntEnum):
        """Mapped buffer access modes."""
        ReadOnly = 0x88B8
        WriteOnly = 0x88B9
        ReadWrite = 0x88BA

    locals().update(Type.__members__)
    locals().update(UsagePattern.__members__)
    locals().update(Access.__members__)

    _kind = "Buffers"

    def __init__(self, type=Type.VertexBuffer):
        self._init_resource()
        self._target = self.Type(type)
        self._usage = self.StaticDraw

    def type(self):
        """Return this buffer's GL target."""
        return self._target

    def usagePattern(self):
        """Return the allocation hint."""
        return self._usage

    def setUsagePattern(self, value):
        """Choose the hint supplied with future allocations."""
        self._usage = self.UsagePattern(value)

    def bufferId(self):
        """Return the native buffer name."""
        return self._id if self.isCreated() else 0

    def bind(self):
        """Bind the buffer and report success."""
        if not self._compatible(QOpenGLContext.currentContext()) or not self._id:
            return False
        self._gl().glBindBuffer(self._target, self._id)
        return True

    def release(self):
        """Remove the binding for this buffer's target."""
        if isinstance(self, QOpenGLBuffer):
            self._gl().glBindBuffer(self._target, 0)
        else:
            current_gl().glBindBuffer(int(self), 0)

    def allocate(self, data, count=None):
        """Replace storage from a buffer, address, or byte count."""
        if isinstance(data, int) and count is None:
            data, count = None, data
        pointer, count = buffer_data(data, count)
        self._gl().glBufferData(self._target, count, pointer, self._usage)

    def write(self, offset, data, count=None):
        """Replace a byte range in the bound buffer."""
        pointer, count = buffer_data(data, count)
        self._gl().glBufferSubData(self._target, offset, count, pointer)

    def size(self):
        """Return the size of the bound storage in bytes."""
        value = C.c_int()
        self._gl().glGetBufferParameteriv(self._target, 0x8764, C.byref(value))
        return value.value

    def map(self, access):
        """Map the bound buffer and return its address."""
        return self._gl().glMapBuffer(self._target, access)

    def unmap(self):
        """Unmap the bound buffer and report whether the data remains valid."""
        return bool(self._gl().glUnmapBuffer(self._target))


class QOpenGLVertexArrayObject(QObject, _Resource):
    """A context-local vertex array object."""

    _kind = "VertexArrays"
    _shared = False

    def __init__(self, parent=None):
        self._init_resource()
        super().__init__(parent)

    def objectId(self):
        """Return the native vertex array name."""
        return self._id if type(self).isCreated(self) else 0

    def bind(self):
        """Bind this vertex array in its owning context."""
        self._gl().glBindVertexArray(self._id)

    def release(self):
        """Bind vertex array zero."""
        self._gl().glBindVertexArray(0)

    def _destroy(self):
        type(self).destroy(self)
        super()._destroy()

    class Binder:
        """Bind a vertex array and release it on context manager exit."""

        def __init__(self, array):
            self._array = array
            self.rebind()

        def rebind(self):
            """Create the vertex array if needed and bind it."""
            if self._array.create():
                self._array.bind()

        def release(self):
            """Release the current vertex array binding."""
            if self._array.isCreated() and self._array._compatible(QOpenGLContext.currentContext()):
                self._array.release()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.release()
