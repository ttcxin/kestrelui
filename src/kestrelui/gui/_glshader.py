"""GLSL compilation, linking and Qt-style shader helpers."""

import ctypes as C
from enum import IntFlag
from numbers import Integral
from pathlib import Path

from kestrelui.core._dispatch import _class_method
from kestrelui.core import QObject

from ._glresources import _Resource, current_gl


def _log(gl, kind, name):
    length = C.c_int()
    gl._raw("Get" + kind + "iv")(name, 0x8B84, C.byref(length))
    if length.value <= 1:
        return ""
    text = C.create_string_buffer(length.value)
    gl._raw("Get" + kind + "InfoLog")(name, length.value, None, text)
    return text.value.decode("utf-8", errors="replace").rstrip()


def _status(gl, kind, name, flag):
    value = C.c_int()
    gl._raw("Get" + kind + "iv")(name, flag, C.byref(value))
    return bool(value.value)


class QOpenGLShader(QObject, _Resource):
    """A compiled GLSL shader stage."""

    class ShaderTypeBit(IntFlag):
        """Available pipeline stages."""
        Vertex = 0x0001
        Fragment = 0x0002
        Geometry = 0x0004
        TessellationControl = 0x0008
        TessellationEvaluation = 0x0010
        Compute = 0x0020

    ShaderType = ShaderTypeBit
    locals().update(ShaderTypeBit.__members__)
    _stages = {Vertex: 0x8B31, Fragment: 0x8B30, Geometry: 0x8DD9,
               TessellationControl: 0x8E88, TessellationEvaluation: 0x8E87, Compute: 0x91B9}

    def __init__(self, type, parent=None):
        self._init_resource()
        self._type = self.ShaderTypeBit(type)
        self._source = b""
        self._log = ""
        self._compiled = False
        super().__init__(parent)

    def create(self):
        """Allocate the requested shader stage."""
        if not type(self).isCreated(self):
            gl = current_gl()
            self._adopt(gl, gl.glCreateShader(self._stages[self._type]))
        return type(self).isCreated(self)

    def compileSourceCode(self, source):
        """Compile GLSL source and keep the compiler status and log."""
        self._source = source.encode() if isinstance(source, str) else bytes(source)
        self._compiled = False
        if not type(self).create(self):
            self._log = "Could not allocate shader stage"
            return False
        gl = self._gl()
        source_pointer = C.c_char_p(self._source)
        length = C.c_int(len(self._source))
        gl.glShaderSource(self._id, 1, C.byref(source_pointer), C.byref(length))
        gl.glCompileShader(self._id)
        self._compiled = _status(gl, "Shader", self._id, 0x8B81)
        self._log = _log(gl, "Shader", self._id)
        return self._compiled

    def compileSourceFile(self, path):
        """Read a GLSL file and compile its contents."""
        try:
            source = Path(path).read_bytes()
        except OSError as error:
            self._log = str(error)
            self._compiled = False
            return False
        return type(self).compileSourceCode(self, source)

    def sourceCode(self):
        """Return the most recently supplied source bytes."""
        return self._source

    def isCompiled(self):
        """Return whether the latest compile succeeded."""
        return self._compiled and type(self).isCreated(self)

    def shaderId(self):
        """Return the native shader name."""
        return self._id if type(self).isCreated(self) else 0

    def shaderType(self):
        """Return the stage selected at construction."""
        return self._type

    def log(self):
        """Return the latest compiler diagnostic string."""
        return self._log

    @staticmethod
    def hasOpenGLShaders(type, context=None):
        """Check the context version for the requested shader stages."""
        from .opengl import QOpenGLContext
        context = context or QOpenGLContext.currentContext()
        if context is None or not context.isValid():
            return False
        if context.isOpenGLES():
            versions = [(2, 0), (2, 0), (3, 2), (3, 2), (3, 2), (3, 1)]
        else:
            versions = [(2, 0), (2, 0), (3, 2), (4, 0), (4, 0), (4, 3)]
        return all(context.format().version() >= version for stage, version in
                   zip(QOpenGLShader.ShaderTypeBit, versions) if stage & type)

    def destroy(self):
        """Release the native shader name."""
        if self._id:
            name = self._id
            self._dispose(lambda gl: gl.glDeleteShader(name))
            self._id = 0
        self._compiled = False

    def __del__(self):
        if getattr(self, "_id", 0):
            name = self._id
            self._defer(lambda gl: gl.glDeleteShader(name))

    def _destroy(self):
        type(self).destroy(self)
        super()._destroy()


class QOpenGLShaderProgram(QObject, _Resource):
    """A GLSL program with shader attachment and uniform/attribute helpers."""

    def __init__(self, parent=None):
        self._init_resource()
        self._shaders = []
        self._linked = False
        self._log = ""
        super().__init__(parent)

    def create(self):
        """Allocate a program in the current context."""
        if not type(self).isCreated(self):
            gl = current_gl()
            self._adopt(gl, gl.glCreateProgram())
            self._linked = False
        return type(self).isCreated(self)

    def createProgram(self):
        """Allocate a program and report success."""
        return type(self).create(self)

    def programId(self):
        """Return the native program name, creating it when needed."""
        type(self).create(self)
        return self._id

    def addShader(self, shader):
        """Attach a compiled shader to this program."""
        if not shader.isCompiled() or not type(self).create(self):
            self._log = shader.log()
            return False
        if shader not in self._shaders:
            shader._gl()
            self._gl().glAttachShader(self._id, shader.shaderId())
            self._shaders.append(shader)
            self._linked = False
        return True

    def _add_source(self, stage, method, source):
        shader = QOpenGLShader(stage, self)
        if getattr(shader, method)(source) and type(self).addShader(self, shader):
            return True
        self._log = shader.log()
        shader._destroy()
        return False

    def addShaderFromSourceCode(self, type, source):
        """Compile GLSL and attach the resulting stage."""
        return self._add_source(type, "compileSourceCode", source)

    def addShaderFromSourceFile(self, type, fileName):
        """Compile a GLSL file and attach the resulting stage."""
        return self._add_source(type, "compileSourceFile", fileName)

    addCacheableShaderFromSourceCode = addShaderFromSourceCode
    addCacheableShaderFromSourceFile = addShaderFromSourceFile

    def shaders(self):
        """Return the attached shaders."""
        return list(self._shaders)

    def removeShader(self, shader):
        """Detach one shader from this program."""
        if shader in self._shaders:
            if type(self).isCreated(self) and shader.isCreated():
                self._gl().glDetachShader(self._id, shader.shaderId())
            self._shaders.remove(shader)
            if shader.parent() is self:
                shader._destroy()
            self._linked = False

    def removeAllShaders(self):
        """Detach all shaders from this program."""
        for shader in type(self).shaders(self):
            type(self).removeShader(self, shader)

    def link(self):
        """Link the attached stages and store the result and diagnostics."""
        if not type(self).create(self):
            return False
        gl = self._gl()
        gl.glLinkProgram(self._id)
        self._linked = _status(gl, "Program", self._id, 0x8B82)
        self._log = _log(gl, "Program", self._id)
        return self._linked

    def isLinked(self):
        """Return whether the active attachment set has been linked."""
        return self._linked and type(self).isCreated(self)

    def log(self):
        """Return the latest shader or program diagnostic."""
        return self._log

    def bind(self):
        """Link as needed and make the program active."""
        if not type(self).isLinked(self) and not type(self).link(self):
            return False
        self._gl().glUseProgram(self._id)
        return True

    def release(self):
        """Unbind the active program."""
        self._gl().glUseProgram(0)

    @staticmethod
    def _name(name):
        return name.encode() if isinstance(name, str) else bytes(name)

    def bindAttributeLocation(self, name, location):
        """Choose an attribute location for the next link."""
        program = type(self).programId(self)
        self._gl().glBindAttribLocation(program, location, self._name(name))
        self._linked = False

    def attributeLocation(self, name):
        """Return a linked attribute location or -1."""
        return self._gl().glGetAttribLocation(self._id, self._name(name)) if type(self).isLinked(self) else -1

    def uniformLocation(self, name):
        """Return a linked uniform location or -1."""
        return self._gl().glGetUniformLocation(self._id, self._name(name)) if type(self).isLinked(self) else -1

    def _location(self, value, lookup):
        return int(value) if isinstance(value, Integral) else lookup(value)

    def enableAttributeArray(self, location):
        """Enable a vertex attribute array by index or name."""
        location = self._location(location, _class_method(self, "attributeLocation"))
        if location >= 0:
            self._gl().glEnableVertexAttribArray(location)

    def disableAttributeArray(self, location):
        """Disable a vertex attribute array by index or name."""
        location = self._location(location, _class_method(self, "attributeLocation"))
        if location >= 0:
            self._gl().glDisableVertexAttribArray(location)

    def setAttributeBuffer(self, location, type, offset, tupleSize, stride=0):
        """Describe an attribute in the bound vertex buffer."""
        location = self._location(location, _class_method(self, "attributeLocation"))
        if location >= 0:
            self._gl().glVertexAttribPointer(location, tupleSize, type, True, stride, offset)

    def setAttributeArray(self, location, values, tupleSize, stride=0):
        """Describe a float attribute backed by a retained ctypes array."""
        location = self._location(location, _class_method(self, "attributeLocation"))
        if location >= 0:
            data = (C.c_float * len(values))(*values)
            if not hasattr(self, "_attribute_data"):
                self._attribute_data = {}
            self._attribute_data[location] = data
            self._gl().glVertexAttribPointer(location, tupleSize, 0x1406, False, stride, data)

    def setAttributeValue(self, location, *values):
        """Set a constant scalar or vector vertex attribute."""
        location = self._location(location, _class_method(self, "attributeLocation"))
        if location >= 0:
            values = _components(values)
            self._gl()._raw(f"VertexAttrib{len(values)}f")(location, *values)

    def setUniformValue(self, location, *values):
        """Upload a scalar, vector, color or QMatrix4x4 uniform."""
        location = self._location(location, _class_method(self, "uniformLocation"))
        if location < 0:
            return
        gl = self._gl()
        if len(values) == 1:
            value = values[0]
            if hasattr(value, "copyDataTo"):
                entries = value.data()
                dimension = {4: 2, 9: 3, 16: 4}.get(len(entries))
                if dimension is None or value._rows != value._columns:
                    raise TypeError("only square matrix uniforms are supported")
                data = (C.c_float * len(entries))(*entries)
                gl._raw(f"UniformMatrix{dimension}fv")(location, 1, False, data)
                return
            if isinstance(value, Integral):
                gl.glUniform1i(location, value)
                return
        values = _components(values)
        gl._raw(f"Uniform{len(values)}f")(location, *values)

    def setUniformValueArray(self, location, values, count, tupleSize=1):
        """Upload a flat array of scalar or vector uniform values."""
        location = self._location(location, _class_method(self, "uniformLocation"))
        if location >= 0:
            needed = count * tupleSize
            if count < 0 or not 1 <= tupleSize <= 4 or len(values) < needed:
                raise ValueError("uniform array does not match count and tuple size")
            if tupleSize == 1 and all(isinstance(value, Integral) for value in values[:needed]):
                self._gl().glUniform1iv(location, count, (C.c_int * needed)(*values[:needed]))
            else:
                data = (C.c_float * needed)(*values[:needed])
                self._gl()._raw(f"Uniform{tupleSize}fv")(location, count, data)

    def destroy(self):
        """Release the driver program."""
        if self._id:
            name = self._id
            self._dispose(lambda gl: gl.glDeleteProgram(name))
            self._id = 0
        self._linked = False

    def __del__(self):
        if getattr(self, "_id", 0):
            name = self._id
            self._defer(lambda gl: gl.glDeleteProgram(name))

    def _destroy(self):
        type(self).destroy(self)
        self._shaders.clear()
        super()._destroy()


def _components(values):
    if len(values) != 1:
        return values
    value = values[0]
    if hasattr(value, "getRgbF"):
        return value.getRgbF()
    if hasattr(value, "x"):
        return tuple(getattr(value, name)() for name in ("x", "y", "z", "w") if hasattr(value, name))
    if hasattr(value, "width") and hasattr(value, "height"):
        return value.width(), value.height()
    if isinstance(value, (tuple, list)):
        return tuple(value)
    return values
