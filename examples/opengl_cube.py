"""Draw a lit, rotating cube in a KestrelUI OpenGL widget."""

from argparse import ArgumentParser
import ctypes as C
import sys

from kestrelui.QtCore import Qt, QTimer
from kestrelui.QtGui import QMatrix4x4, QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram
from kestrelui.QtGui import QOpenGLVertexArrayObject, QPainter, QSurfaceFormat
from kestrelui.QtWidgets import QApplication, QOpenGLWidget, QSlider, QVBoxLayout, QWidget


def cube_format():
    """Request a desktop core context suitable for the cube shaders."""
    surface = QSurfaceFormat()
    surface.setVersion(3, 2)
    surface.setProfile(QSurfaceFormat.CoreProfile)
    surface.setDepthBufferSize(24)
    surface.setStencilBufferSize(0)
    return surface


def _vertices():
    faces = (
        ((0, 0, 1), (0.15, 0.76, 0.92), [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]),
        ((0, 0, -1), (0.18, 0.54, 0.84), [(1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)]),
        ((1, 0, 0), (0.30, 0.89, 0.73), [(1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1)]),
        ((-1, 0, 0), (0.19, 0.68, 0.66), [(-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)]),
        ((0, 1, 0), (0.67, 0.93, 0.93), [(-1, 1, 1), (1, 1, 1), (1, 1, -1), (-1, 1, -1)]),
        ((0, -1, 0), (0.16, 0.46, 0.62), [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)]),
    )
    return [component for normal, color, corners in faces for index in (0, 1, 2, 0, 2, 3)
            for component in (*corners[index], *normal, *color)]


_VERTEX = """#version 150
in vec3 vertex;
in vec3 normal;
in vec3 albedo;
uniform mat4 model;
uniform mat4 projection;
out vec3 lightColor;
void main() {
    vec3 light = normalize(vec3(-0.5, 0.8, 0.9));
    vec3 direction = normalize(mat3(model) * normal);
    float diffuse = max(0.0, dot(direction, light));
    lightColor = albedo * (0.30 + 0.70 * diffuse);
    gl_Position = projection * model * vec4(vertex, 1.0);
}
"""
_FRAGMENT = """#version 150
in vec3 lightColor;
out vec4 pixel;
void main() {
    pixel = vec4(lightColor, 1.0);
}
"""


class CubeDrawing:
    """Draw the same cube through either GL presentation class."""

    def initializeGL(self):
        """Compile shaders and upload the six cube faces."""
        self.program = QOpenGLShaderProgram(self)
        if not (self.program.addShaderFromSourceCode(QOpenGLShader.Vertex, _VERTEX)
                and self.program.addShaderFromSourceCode(QOpenGLShader.Fragment, _FRAGMENT)):
            raise RuntimeError(self.program.log())
        for index, name in enumerate(("vertex", "normal", "albedo")):
            self.program.bindAttributeLocation(name, index)
        if not self.program.link():
            raise RuntimeError(self.program.log())
        self.vertices = QOpenGLBuffer()
        self.vao = QOpenGLVertexArrayObject(self)
        self.vao.create()
        self.vao.bind()
        self.vertices.create()
        self.vertices.bind()
        vertices = _vertices()
        self.vertices.allocate((C.c_float * len(vertices))(*vertices))
        for index in range(3):
            self.program.enableAttributeArray(index)
            self.program.setAttributeBuffer(index, 0x1406, index * 12, 3, 36)
        self.vao.release()
        self.vertices.release()

    def resizeGL(self, w, h):
        """Build a perspective projection for the current aspect ratio."""
        self.projection = QMatrix4x4()
        self.projection.perspective(42, w / max(1, h), 0.1, 30)

    def paintGL(self):
        """Clear the target and draw the cube under a directional light."""
        gl = self.context().functions()
        gl.glEnable(0x0B71)  # GL_DEPTH_TEST
        gl.glClearColor(18 / 255, 25 / 255, 38 / 255, 1)
        gl.glClear(0x4000 | 0x0100)
        model = QMatrix4x4()
        model.translate(0, 0, -5.6)
        model.rotate(23, 1, 0, 0)
        model.rotate(self.angle, 0, 1, 0)
        model.rotate(9, 0, 0, 1)
        self.program.bind()
        self.program.setUniformValue("model", model)
        self.program.setUniformValue("projection", self.projection)
        self.vao.bind()
        gl.glDrawArrays(4, 0, 36)  # GL_TRIANGLES
        self.vao.release()
        self.program.release()


class Cube(CubeDrawing, QOpenGLWidget):
    """A GL cube whose horizontal rotation is controlled in degrees."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFormat(cube_format())
        self.angle = 32
        self.setMinimumSize(300, 235)

    def setAngle(self, angle):
        """Set rotation and schedule the next frame."""
        self.angle = angle
        self.update()

    def paintEvent(self, event):
        """Explain when a GL context could not be created."""
        super().paintEvent(event)
        if not self.isValid():
            with QPainter(self) as painter:
                painter.setPen(self.palette().windowText().color())
                painter.drawText(self.rect(), Qt.AlignCenter, "OpenGL unavailable")


def build():
    """Build the cube example using standard KestrelUI controls."""
    window = QWidget()
    window.setWindowTitle("OpenGL cube")
    panel = QVBoxLayout(window)
    cube = Cube(window)
    slider = QSlider(Qt.Horizontal, window)
    slider.setAccessibleName("Rotation angle")
    slider.setRange(0, 359)
    slider.setValue(cube.angle)
    slider.valueChanged.connect(cube.setAngle)
    panel.addWidget(cube, 1)
    panel.addWidget(slider)
    window.resize(480, 390)
    return window, cube, slider


def main():
    """Run the interactive cube, optionally quitting after a fixed frame count."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int)
    options = parser.parse_args()
    if options.frames is not None and options.frames < 1:
        parser.error("--frames must be positive")
    app = QApplication([sys.argv[0]])
    window, _, slider = build()
    window.show()
    timer = QTimer(window)
    remaining = options.frames

    def step():
        nonlocal remaining
        if remaining is not None:
            remaining -= 1
            if remaining == 0:
                timer.stop()
                app.quit()
                return
        if not slider.isSliderDown():
            slider.setValue((slider.value() + 1) % 360)

    timer.timeout.connect(step)
    timer.start(16)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
