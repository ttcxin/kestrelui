"""Real GL integration tests with no PyOpenGL dependency."""

import ctypes as C
import gc
from pathlib import Path
from weakref import ref

import pytest

from kestrelui import compat
from kestrelui.QtCore import QRect, QSize, Qt
from kestrelui.QtGui import (
    QColor, QImage, QMatrix3x3, QMatrix4x4, QOffscreenSurface, QOpenGLBuffer, QOpenGLContext,
    QOpenGLContextGroup, QOpenGLDebugLogger, QOpenGLDebugMessage, QOpenGLFramebufferObject,
    QOpenGLFramebufferObjectFormat, QOpenGLShader, QOpenGLShaderProgram, QOpenGLTexture,
    QOpenGLTextureBlitter, QOpenGLVersionProfile, QOpenGLVertexArrayObject, QOpenGLWindow,
    QSurfaceFormat,
)
from kestrelui.QtWidgets import QGraphicsScene, QGraphicsView, QOpenGLWidget, QWidget
from kestrelui.core import delete
from kestrelui.test import offscreen


@pytest.fixture(scope="module")
def gl_ready(request):
    context = QOpenGLContext()
    if not context.create():
        pytest.skip("No SDL2 or EGL OpenGL driver could create an offscreen context")
    request.addfinalizer(lambda: delete(context))
    return context


@pytest.fixture
def current(gl_ready):
    surface = QOffscreenSurface()
    surface._use_context(gl_ready)
    assert gl_ready.makeCurrent(surface)
    assert gl_ready.surface() is surface
    try:
        yield gl_ready
    finally:
        gl_ready.doneCurrent()
        delete(surface)


_VERT = """
attribute vec2 position;
attribute vec3 color;
varying vec3 rgb;
void main() {
    gl_Position = vec4(position, 0., 1.);
    rgb = color;
}
"""
_FRAG = """
varying vec3 rgb;
void main() {
    gl_FragColor = vec4(rgb, 1.);
}
"""


class Triangle(QOpenGLWidget):
    def __init__(self, parent=None):
        self.calls = []
        self.events = []
        super().__init__(parent)
        self.aboutToResize.connect(lambda: self.events.append("aboutToResize"))
        self.resized.connect(lambda: self.events.append("resized"))
        self.aboutToCompose.connect(lambda: self.events.append("aboutToCompose"))
        self.frameSwapped.connect(lambda: self.events.append("frameSwapped"))

    def initializeGL(self):
        assert QOpenGLContext.currentContext() is self.context()
        self.calls.append("initialize")
        self.program = QOpenGLShaderProgram(self)
        assert self.program.addShaderFromSourceCode(QOpenGLShader.Vertex, _VERT), self.program.log()
        assert self.program.addShaderFromSourceCode(QOpenGLShader.Fragment, _FRAG), self.program.log()
        self.program.bindAttributeLocation("position", 0)
        self.program.bindAttributeLocation("color", 1)
        assert self.program.link(), self.program.log()
        self.buffer = QOpenGLBuffer()
        assert self.buffer.create()
        assert self.buffer.bind()
        self.buffer.allocate((C.c_float * 15)(-.8, -.8, 1, 0, 0, .8, -.8, 0, 1, 0, 0, .8, 0, 0, 1))

    def resizeGL(self, w, h):
        assert QOpenGLContext.currentContext() is self.context()
        self.calls.append((w, h, self.devicePixelRatio()))
        assert self.defaultFramebufferObject() != 0

    def paintGL(self):
        self.calls.append("paint")
        gl = self.context().functions()
        assert gl._integer(0x8CA6) == self.defaultFramebufferObject()
        gl.glClearColor(0, 0, 0, 1)
        gl.glClear(0x4000)
        self.program.bind()
        self.buffer.bind()
        for index, size, offset in ((0, 2, 0), (1, 3, 8)):
            self.program.enableAttributeArray(index)
            self.program.setAttributeBuffer(index, 0x1406, offset, size, 20)
        gl.glDrawArrays(4, 0, 3)
        self.program.disableAttributeArray(0)
        self.program.disableAttributeArray(1)
        self.program.release()
        assert not gl.glGetError()


@pytest.mark.parametrize("dpr", [1, 2, 1.25])
@pytest.mark.parametrize("size", [(48, 48), (63, 41), (112, 71), (53, 101)])
@pytest.mark.parametrize("samples", [0, 4])
def test_triangle_composited_pixels(gl_ready, dpr, size, samples):
    from math import ceil

    with offscreen(dpr) as app:
        widget = Triangle()
        fmt = QSurfaceFormat()
        fmt.setSamples(samples)
        widget.setFormat(fmt)
        widget.resize(*size)
        widget.show()
        app.processEvents()
        frame = widget.grabFramebuffer()
        image = widget.grab().toImage()
        w, h = (ceil(v * dpr) for v in size)
        assert frame.size() == image.size() == QSize(w, h)
        assert frame.devicePixelRatio() == image.devicePixelRatio() == dpr
        red = frame.pixelColor(w // 4, 4 * h // 5)
        green = frame.pixelColor(3 * w // 4, 4 * h // 5)
        blue = frame.pixelColor(w // 2, h // 5)
        assert red.red() > 140 and green.green() > 140 and blue.blue() > 170
        assert frame.pixelColor(0, 0).getRgb() == (0, 0, 0, 255)
        for x, y in ((0, 0), (w // 2, h // 2), (w // 2, h // 5)):
            assert frame.pixelColor(x, y) == image.pixelColor(x, y)
        assert widget.calls[:3] == ["initialize", (*size, dpr), "paint"]
        assert widget.events[:4] == ["aboutToResize", "resized", "aboutToCompose", "frameSwapped"]


def test_normal_matrix_uses_only_upper_left_three_by_three():
    matrix = QMatrix4x4(
        2, 1, 0, 9,
        0, 3, 2, 8,
        0, 0, 4, 7,
        3, 2, 1, 1,
    )
    normal = matrix.normalMatrix()
    assert isinstance(normal, QMatrix3x3)
    assert normal.data() == pytest.approx([.5, -1/6, 1/12, 0, 1/3, -1/6, 0, 0, .25])


def test_singular_normal_matrix_returns_identity():
    matrix = QMatrix4x4(
        1, 0, 0, 0,
        0, 1, 0, 0,
        0, 0, 0, 1,
        0, 0, 1, 0,
    )
    assert matrix.inverted()[1]
    assert matrix.normalMatrix() == QMatrix3x3()


@pytest.mark.parametrize("dpr", [1, 2])
def test_shaded_indexed_mesh_pixels_with_depth(gl_ready, dpr):
    class ShadedMesh(QOpenGLWidget):
        def initializeGL(self):
            self.program = QOpenGLShaderProgram(self)
            vertex = """
                attribute vec3 position;
                attribute vec3 normal;
                attribute vec3 color;
                uniform mat4 mvp;
                uniform mat3 normal_matrix;
                varying vec3 rgb;
                void main() {
                    gl_Position = mvp * vec4(position, 1.);
                    float diffuse = max(0., -normalize(normal_matrix * normal).x);
                    rgb = color * (.25 + .75 * diffuse);
                }
            """
            assert self.program.addShaderFromSourceCode(QOpenGLShader.Vertex, vertex), self.program.log()
            assert self.program.addShaderFromSourceCode(QOpenGLShader.Fragment, _FRAG), self.program.log()
            assert self.program.link(), self.program.log()

            # Two panels with different normals, followed by a farther panel.
            vertices = []
            indices = []
            for left, right, height, z, normal, color in (
                (-.75, 0, .55, -.3, (1, 1, 0), (0, 1, 0)),
                (0, .75, .55, -.3, (1, -1, 0), (0, 0, 1)),
                (-.92, .92, .75, .3, (1, 1, 0), (1, 0, 0)),
            ):
                start = len(vertices) // 9
                for x, y in ((left, -height), (right, -height), (right, height), (left, height)):
                    vertices.extend((x, y, z, *normal, *color))
                indices.extend(start + index for index in (0, 1, 2, 0, 2, 3))

            self.vertices = QOpenGLBuffer()
            self.indices = QOpenGLBuffer(QOpenGLBuffer.IndexBuffer)
            for buffer, data in ((self.vertices, (C.c_float * len(vertices))(*vertices)),
                                 (self.indices, (C.c_uint * len(indices))(*indices))):
                assert buffer.create() and buffer.bind()
                buffer.allocate(data)
                buffer.release()

        def paintGL(self):
            gl = self.context().functions()
            gl.glEnable(0x0B71)  # GL_DEPTH_TEST
            gl.glClearColor(0, 0, 0, 1)
            gl.glClear(0x4000 | 0x0100)  # GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT
            assert self.program.bind() and self.vertices.bind()
            for index, name in enumerate(("position", "normal", "color")):
                self.program.setAttributeBuffer(name, 0x1406, index * 12, 3, 36)
                self.program.enableAttributeArray(name)
            self.vertices.release()

            model = QMatrix4x4()
            model.rotate(90, 0, 0, 1)
            model.scale(2, .5, 1)
            self.program.setUniformValue("mvp", QMatrix4x4())
            self.program.setUniformValue("normal_matrix", model.normalMatrix())
            assert self.indices.bind()
            gl.glDrawElements(4, 18, 0x1405, None)  # GL_TRIANGLES, GL_UNSIGNED_INT
            self.indices.release()
            for name in ("position", "normal", "color"):
                self.program.disableAttributeArray(name)
            self.program.release()
            assert gl.glGetError() == 0

    with offscreen(dpr) as app:
        widget = ShadedMesh()
        widget.resize(80, 60)
        widget.show()
        app.processEvents()
        for frame in (widget.grabFramebuffer(), widget.grab().toImage()):
            assert frame.size() == QSize(80 * dpr, 60 * dpr)
            assert frame.pixelColor(20 * dpr, 30 * dpr).getRgb() == pytest.approx((0, 249, 0, 255), abs=1)
            assert frame.pixelColor(60 * dpr, 30 * dpr).getRgb() == pytest.approx((0, 0, 64, 255), abs=1)
            assert frame.pixelColor(40 * dpr, 10 * dpr).getRgb() == pytest.approx((249, 0, 0, 255), abs=1)
            assert frame.pixelColor(0, 0).getRgb() == (0, 0, 0, 255)


@pytest.mark.parametrize("attachment", list(QOpenGLFramebufferObject.Attachment))
@pytest.mark.parametrize("size", [(1, 1), (2, 3), (11, 7), (31, 19)])
@pytest.mark.parametrize("samples", [0, 4])
def test_fbo_image_and_blit(current, attachment, size, samples):
    w, h = size
    fmt = QOpenGLFramebufferObjectFormat()
    fmt.setAttachment(attachment)
    fmt.setSamples(samples)
    source = QOpenGLFramebufferObject(QSize(w, h), fmt)
    dest = QOpenGLFramebufferObject(w, h)
    gl = current.functions()
    try:
        assert source.bind() and source.isBound()
        assert source.format() == QOpenGLFramebufferObjectFormat(source.format())
        gl.glClearColor(1 / 255, 17 / 255, 113 / 255, 239 / 255)
        gl.glClear(0x4000)
        read = source.toImage()
        assert read.size() == QSize(w, h)
        assert read.pixelColor(w - 1, h - 1).getRgb() == (1, 17, 113, 239)
        assert source.isBound()
        QOpenGLFramebufferObject.blitFramebuffer(dest, QRect(0, 0, w, h), source, QRect(0, 0, w, h))
        assert dest.toImage().pixelColor(0, 0) == read.pixelColor(0, 0)
        assert source.isBound()
        assert not gl.glGetError()
    finally:
        source.destroy()
        dest.destroy()


@pytest.mark.parametrize("image_format", [QImage.Format_RGBA8888, QImage.Format_ARGB32,
                                         QImage.Format_RGB888, QImage.Format_RGB32])
@pytest.mark.parametrize("size", [(1, 1), (2, 4), (5, 3), (9, 13)])
@pytest.mark.parametrize("mips", list(QOpenGLTexture.MipMapGeneration))
def test_texture_upload_round_trip(current, image_format, size, mips):
    w, h = size
    image = QImage(w, h, image_format)
    image.fill(QColor(1, 15, 114, 201))
    image.setPixelColor(w - 1, h - 1, QColor(242, 55, 7, 141))
    target = QOpenGLFramebufferObject(w, h)
    assert target.bind()
    gl = current.functions()
    texture = QOpenGLTexture(image, mips)
    blitter = QOpenGLTextureBlitter()
    try:
        assert texture.isStorageAllocated()
        texture.setMinMagFilters(texture.Nearest, texture.Nearest)
        texture.setWrapMode(texture.ClampToEdge)
        assert texture.wrapMode(texture.DirectionT) == texture.ClampToEdge
        assert texture.mipLevels() == (texture.maximumMipLevels() if mips == texture.GenerateMipMaps else 1)
        gl.glViewport(0, 0, w, h)
        assert blitter.create()
        blitter.bind()
        blitter.blit(texture.textureId(), QMatrix4x4(), blitter.OriginTopLeft)
        blitter.release()
        actual = target.toImage()
        assert bytes(actual.constBits()) == bytes(image.convertToFormat(QImage.Format_RGBA8888).constBits())
        assert not gl.glGetError()
    finally:
        blitter.destroy()
        texture.destroy()
        target.destroy()


@pytest.mark.parametrize("target", list(QOpenGLBuffer.Type))
@pytest.mark.parametrize("usage", [QOpenGLBuffer.StaticDraw, QOpenGLBuffer.DynamicDraw, QOpenGLBuffer.StreamDraw])
@pytest.mark.parametrize("payload", [b"a", b"012345678", b"\xff\x00" * 33])
def test_buffer_allocate_write_map(current, target, usage, payload):
    buffer = QOpenGLBuffer(target)
    try:
        buffer.setUsagePattern(usage)
        assert buffer.create() and buffer.bind()
        buffer.allocate(len(payload))
        assert buffer.size() == len(payload)
        buffer.write(0, payload)
        pointer = buffer.map(buffer.ReadOnly)
        assert C.string_at(pointer, len(payload)) == payload
        assert buffer.unmap()
        buffer.release()
        assert current.functions().glGetError() == 0
    finally:
        buffer.destroy()


@pytest.mark.parametrize("stage", [QOpenGLShader.Vertex, QOpenGLShader.Fragment])
@pytest.mark.parametrize("source", ["this is not GLSL", "#version 9999\n", "void main() { missing(); }"])
def test_shader_compile_error_has_driver_log(current, stage, source):
    shader = QOpenGLShader(stage)
    try:
        assert not shader.compileSourceCode(source)
        assert not shader.isCompiled()
        assert shader.log().strip()
        assert shader.sourceCode() == source.encode()
    finally:
        delete(shader)


def test_program_link_error(current):
    program = QOpenGLShaderProgram()
    try:
        assert program.addShaderFromSourceCode(QOpenGLShader.Vertex, _VERT.replace("vec3 rgb;", "vec2 rgb;")
                                               .replace("rgb = color;", "rgb = color.xy;"))
        assert program.addShaderFromSourceCode(QOpenGLShader.Fragment, _FRAG)
        assert not program.link()
        assert program.log().strip()
    finally:
        delete(program)


@pytest.mark.parametrize("kind", ["redBufferSize", "greenBufferSize", "blueBufferSize", "alphaBufferSize",
                                  "depthBufferSize", "stencilBufferSize", "samples", "swapInterval"])
@pytest.mark.parametrize("value", [-1, 0, 8])
def test_surface_format_default_is_a_copy(kind, value):
    original = QSurfaceFormat.defaultFormat()
    try:
        fmt = QSurfaceFormat()
        setter = "set" + kind[0].upper() + kind[1:]
        getattr(fmt, setter)(value)
        QSurfaceFormat.setDefaultFormat(fmt)
        getattr(fmt, setter)(value + 1)
        observed = QSurfaceFormat.defaultFormat()
        assert getattr(observed, kind)() == value
        assert observed != fmt
    finally:
        QSurfaceFormat.setDefaultFormat(original)


@pytest.mark.parametrize("dpr", [1, 2])
def test_resize_creates_new_render_target_and_recoalesces(gl_ready, dpr):
    with offscreen(dpr) as app:
        widget = Triangle()
        widget.resize(41, 29)
        widget.show()
        app.processEvents()
        previous = widget.defaultFramebufferObject()
        widget.calls.clear()
        widget.events.clear()
        widget.resize(59, 37)
        widget.update()
        widget.update()
        app.processEvents()
        assert widget.calls == [(59, 37, dpr), "paint"]
        assert widget.events == ["aboutToResize", "resized", "aboutToCompose", "frameSwapped"]
        assert widget.defaultFramebufferObject() != previous
        assert widget.grabFramebuffer().size() == QSize(59 * dpr, 37 * dpr)


@pytest.mark.parametrize("profile", [QSurfaceFormat.NoProfile, QSurfaceFormat.CoreProfile,
                                    QSurfaceFormat.CompatibilityProfile])
def test_context_shares_texture_and_reports_profile(gl_ready, profile):
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(profile)
    first, second = QOpenGLContext(), QOpenGLContext()
    first.setFormat(fmt)
    second.setFormat(fmt)
    second.setShareContext(first)
    surface = QOffscreenSurface()
    surface.setFormat(fmt)
    surface.create()
    try:
        assert surface.isValid()
        assert first.create() and second.create()
        assert QOpenGLContext.areSharing(first, second)
        assert second.shareContext() is first
        assert set(second.shareGroup().shares()) == {first, second}
        assert second.versionFunctions(QOpenGLVersionProfile(fmt)) is not None
        future = QOpenGLVersionProfile(fmt)
        future.setVersion(99, 0)
        assert second.versionFunctions(future) is None
        assert first.makeCurrent(surface)
        texture = QOpenGLTexture(QOpenGLTexture.Target2D)
        texture.bind()
        texture_id = texture.textureId()
        assert texture_id
        assert second.makeCurrent(surface)
        assert QOpenGLContextGroup.currentContextGroup() is first.shareGroup()
        assert second.functions().glIsTexture(texture_id)
        delete(first)
        assert second.functions().glIsTexture(texture_id)
        texture.destroy()
        assert not second.functions().glIsTexture(texture_id)
    finally:
        for context in (second, first):
            if not context._deleted:
                delete(context)
        delete(surface)


@pytest.mark.parametrize("suffix", ["2_0", "2_1", "4_1_Core", "ES2"])
def test_versioned_pyqt5_module_names(current, suffix):
    from importlib import import_module

    compat.install()
    try:
        name = f"QOpenGLFunctions_{suffix}"
        table = getattr(import_module("PyQt5._" + name), name)()
        assert table.initializeOpenGLFunctions()
        assert table.glGetString(0x1F02)
    finally:
        compat.uninstall()


@pytest.mark.parametrize("bind_before", [False, True])
def test_vao_is_context_local(current, bind_before):
    vao = QOpenGLVertexArrayObject()
    assert vao.create()
    if bind_before:
        vao.bind()
    with vao.Binder(vao):
        assert current.functions().glIsVertexArray(vao.objectId())
    assert current.functions()._integer(0x85B5) == 0
    delete(vao)
    assert not vao.isCreated()


def test_debug_message_delivery(current):
    logger = QOpenGLDebugLogger()
    if not logger.initialize():
        pytest.skip("The GL driver does not expose KHR_debug")
    logger.startLogging(logger.SynchronousLogging)
    try:
        received = []
        logger.messageLogged.connect(received.append)
        logger.enableMessages()
        message = QOpenGLDebugMessage.createApplicationMessage("kestrel debug marker", 47)
        logger.logMessage(message)
        assert message in received
        assert message in logger.loggedMessages()
        assert not logger.loggedMessages()
    finally:
        delete(logger)


@pytest.mark.parametrize("dpr", [1, 2])
def test_gl_window_lifecycle_and_readback(gl_ready, dpr):
    class Window(QOpenGLWindow):
        def initializeGL(self):
            assert self.context() is QOpenGLContext.currentContext()
            self.events.append("initialize")

        def resizeGL(self, w, h):
            self.events.append((w, h))

        def paintGL(self):
            self.events.append("paint")
            gl = self.context().functions()
            gl.glClearColor(64 / 255, 128 / 255, 191 / 255, 1)
            gl.glClear(0x4000)

    with offscreen(dpr) as app:
        window = Window(QOpenGLWindow.PartialUpdateBlit)
        window.events = []
        window.frameSwapped.connect(lambda: window.events.append("swapped"))
        window.resize(32, 24)
        window.show()
        app.processEvents()
        assert window.events[:4] == ["initialize", (32, 24), "paint", "swapped"]
        image = window.grabFramebuffer()
        assert image.size() == QSize(32 * dpr, 24 * dpr)
        assert image.pixelColor(1, 1).getRgb() == (64, 128, 191, 255)
        window.destroy()
        assert not window.isValid()


@pytest.mark.parametrize("use_gl", [True, False])
def test_graphics_view_keeps_raster_scene_with_or_without_gl(gl_ready, monkeypatch, use_gl):
    if not use_gl:
        monkeypatch.setenv("KESTRELUI_OPENGL", "0")
    with offscreen() as app:
        scene = QGraphicsScene()
        view = QGraphicsView(scene)
        view.resize(80, 80)
        item = scene.addRect(0, 0, 40, 40)
        item.setBrush(QColor("#336699"))
        viewport = QOpenGLWidget()
        view.setViewport(viewport)
        view.show()
        app.processEvents()
        if use_gl:
            assert view.viewport() is viewport and viewport.isValid()
        else:
            assert type(view.viewport()) is QWidget
        center = view.mapToScene(view.viewport().rect().center())
        assert scene.items(center)
        point = view.mapFromScene(item.sceneBoundingRect().center())
        assert view.viewport().grab().toImage().pixelColor(point.toPoint()) == QColor("#336699")


def test_disabled_keeps_placeholder_and_logs_once(monkeypatch, caplog):
    import kestrelui.gui.opengl as module

    monkeypatch.setenv("KESTRELUI_OPENGL", "0")
    monkeypatch.setattr(module, "_logged_unavailable", False)
    with offscreen() as app:
        assert not QOpenGLContext().create()
        surface = QOffscreenSurface()
        surface.create()
        assert not surface.isValid()
        widget = Triangle()
        widget.resize(16, 16)
        widget.show()
        app.processEvents()
        assert widget.calls == []
        assert not widget.isValid() and widget.context() is None
        assert widget.grabFramebuffer().isNull() and not widget.grab().isNull()
        assert sum("disabled by KESTRELUI_OPENGL" in msg for msg in caplog.messages) == 1


def test_200_widget_contexts_are_released(gl_ready):
    import sys
    from kestrelui.platform._glcontext import EGLContext

    class Clear(QOpenGLWidget):
        def paintGL(self):
            gl = self.context().functions()
            gl.glClearColor(0, 1, 0, 1)
            gl.glClear(0x4000)

    def descriptors():
        return len(list(Path("/proc/self/fd").iterdir())) if sys.platform.startswith("linux") else 0

    with offscreen() as app:
        warm = Clear()
        warm.resize(7, 9)
        warm.grabFramebuffer()
        delete(warm)
        gc.collect()
        users = EGLContext._users
        fds = descriptors()
        references = []
        for _ in range(200):
            widget = Clear()
            widget.resize(7, 9)
            image = widget.grabFramebuffer()
            context = widget.context()
            references.extend((ref(widget), ref(context), ref(context.shareGroup()), ref(context._native)))
            if context is not None:
                context.aboutToBeDestroyed.connect(lambda: None)
            assert image.pixelColor(1, 1).getRgb() == (0, 255, 0, 255)
            delete(widget)
            assert not context.isValid()
            del widget, context
        app.processEvents()
        gc.collect()
        assert all(reference() is None for reference in references)
        assert EGLContext._users == users
        assert descriptors() == fds


@pytest.mark.parametrize("dpr", [1, 2])
def test_cube_example_renders_and_slider_changes_rotation(gl_ready, dpr):
    from examples.opengl_cube import build
    from kestrelui.test import QTest

    with offscreen(dpr) as app:
        window, cube, slider = build()
        window.show()
        app.processEvents()
        before = cube.grabFramebuffer()
        assert before.width() == cube.width() * dpr
        assert before.height() == cube.height() * dpr
        assert before.pixelColor(0, 0).getRgb() == (18, 25, 38, 255)
        center = before.rect().center()
        assert before.pixelColor(center).blue() > 75
        QTest.keyClick(slider, Qt.Key_End)
        app.processEvents()
        after = cube.grabFramebuffer()
        assert slider.value() == slider.maximum()
        assert bytes(before.constBits()) != bytes(after.constBits())


@pytest.mark.parametrize("dpr", [1, 2])
def test_widget_clipping_stacking_and_background(gl_ready, dpr):
    class Red(QOpenGLWidget):
        def paintGL(self):
            gl = self.context().functions()
            gl.glEnable(0x0C11)
            gl.glScissor(0, 0, self.width() * dpr, 10 * dpr)
            gl.glClearColor(1, 0, 0, 1)
            gl.glClear(0x4000)
            gl.glDisable(0x0C11)

    with offscreen(dpr) as app:
        parent = QWidget()
        parent.resize(80, 50)
        parent.setAttribute(Qt.WA_StyledBackground)
        parent.setStyleSheet("background-color: #336699")
        child = Red(parent)
        child.setUpdateBehavior(child.PartialUpdate)
        child.setGeometry(52, 20, 40, 20)
        overlay = QWidget(parent)
        overlay.setGeometry(52, 34, 12, 8)
        overlay.setAttribute(Qt.WA_StyledBackground)
        overlay.setStyleSheet("background-color: #44cc55")
        parent.show()
        app.processEvents()
        image = parent.grab().toImage()
        assert image.pixelColor(77 * dpr, 35 * dpr) == QColor("#ff0000")
        assert image.pixelColor(58 * dpr, 35 * dpr) == QColor("#44cc55")
        assert image.pixelColor(77 * dpr, 25 * dpr) == QColor("#336699")
        assert image.pixelColor(50 * dpr, 35 * dpr) == QColor("#336699")


def test_share_application_context_survives_first_widget(gl_ready):
    with offscreen() as app:
        app.setAttribute(Qt.AA_ShareOpenGLContexts)
        try:
            first = QOpenGLWidget()
            first.resize(12, 12)
            first.makeCurrent()
            root = QOpenGLContext.globalShareContext()
            assert QOpenGLContext.areSharing(first.context(), root)
            texture = first._gl_fbo.texture()
            first.doneCurrent()
            delete(first)
            surface = QOffscreenSurface()
            surface._use_context(root)
            assert root.makeCurrent(surface)
            assert not root.functions().glIsTexture(texture)
            root.doneCurrent()
            delete(surface)
            second = QOpenGLWidget()
            second.resize(12, 12)
            second.makeCurrent()
            assert QOpenGLContext.areSharing(root, second.context())
            delete(second)
        finally:
            app.setAttribute(Qt.AA_ShareOpenGLContexts, False)


def test_widget_capture_restores_other_current_context(current):
    surface = current.surface()
    with offscreen() as app:
        widget = Triangle()
        widget.resize(32, 32)
        assert not widget.grabFramebuffer().isNull()
        assert QOpenGLContext.currentContext() is current
        assert current.surface() is surface


def test_open_gl_es_context(gl_ready):
    context = QOpenGLContext()
    fmt = QSurfaceFormat()
    fmt.setVersion(2, 0)
    fmt.setRenderableType(fmt.OpenGLES)
    context.setFormat(fmt)
    if not context.create():
        pytest.skip("Provider cannot create an OpenGL ES context")
    try:
        assert context.isOpenGLES()
        assert context.versionFunctions() is None
        surface = QOffscreenSurface()
        surface._use_context(context)
        assert context.makeCurrent(surface)
        fbo = QOpenGLFramebufferObject(8, 13)
        assert fbo.bind()
        gl = context.functions()
        gl.glClearColor(1, 0, 1, 1)
        gl.glClear(0x4000)
        assert fbo.toImage().pixelColor(4, 5) == QColor("#ff00ff")
        assert not gl.glGetError()
        fbo.destroy()
        delete(surface)
    finally:
        delete(context)


def test_shared_resource_cleanup_runs_in_next_compatible_context(current):
    texture = QOpenGLTexture(QOpenGLTexture.Target2D)
    texture.bind()
    name = texture.textureId()
    surface = current.surface()
    current.doneCurrent()
    other = QOpenGLContext()
    other.setShareContext(current)
    assert other.create()
    try:
        texture.destroy()
        assert other.makeCurrent(surface)
        assert not other.functions().glIsTexture(name)
    finally:
        delete(other)


def test_discarded_current_context_can_be_collected(gl_ready):
    context = QOpenGLContext()
    assert context.create()
    surface = QOffscreenSurface()
    surface._use_context(context)
    assert context.makeCurrent(surface)
    native = ref(context._native)
    original = ref(context)
    del context
    gc.collect()
    assert original() is None and native() is None
    assert QOpenGLContext.currentContext() is None


@pytest.mark.parametrize("dpr", [1, 2])
def test_raster_painter_overlay_composes_after_gl_frame(gl_ready, dpr):
    from kestrelui.QtGui import QPainter

    class Overlay(QOpenGLWidget):
        def paintGL(self):
            gl = self.context().functions()
            gl.glClearColor(0, 0, 1, 1)
            gl.glClear(0x4000)
            with QPainter(self) as painter:
                painter.fillRect(QRect(2, 3, 5, 7), QColor("#ff7700"))

    with offscreen(dpr) as app:
        widget = Overlay()
        widget.resize(17, 19)
        widget.show()
        app.processEvents()
        gl_frame = widget.grabFramebuffer()
        capture = widget.grab().toImage()
        assert gl_frame.pixelColor(3 * dpr, 5 * dpr) == QColor("#0000ff")
        assert capture.pixelColor(3 * dpr, 5 * dpr) == QColor("#ff7700")
        assert capture.pixelColor(10 * dpr, 5 * dpr) == QColor("#0000ff")
