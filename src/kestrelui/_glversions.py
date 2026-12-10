"""Versioned function subsets exposed through PyQt5's optional module names."""

from .gui._glfunctions import QOpenGLFunctions


class QOpenGLFunctions_2_0(QOpenGLFunctions):
    """Common OpenGL 2.0 functions and framebuffer extensions."""


class QOpenGLFunctions_2_1(QOpenGLFunctions):
    """Common OpenGL 2.1 functions and framebuffer extensions."""


class QOpenGLFunctions_4_1_Core(QOpenGLFunctions):
    """Common functions used by OpenGL 4.1 core applications."""


class QOpenGLFunctions_ES2(QOpenGLFunctions):
    """Common OpenGL ES 2.0 functions and extensions."""


MODULES = {"_" + cls.__name__ for cls in (
    QOpenGLFunctions_2_0, QOpenGLFunctions_2_1, QOpenGLFunctions_4_1_Core, QOpenGLFunctions_ES2,
)}
