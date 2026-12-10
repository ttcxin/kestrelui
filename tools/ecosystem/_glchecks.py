"""Paint diagnostics and visual expectations for the pyqtgraph GL gallery."""

import re
from weakref import WeakSet

import numpy as np


GL_FAILURE = re.compile(
    r"\b(?:traceback|glerror|(?:opengl|gl) error|gl_invalid_\w+|"
    r"gl_out_of_memory|gl_stack_\w+|gl_context_lost)\b|Mesa: User error",
    re.IGNORECASE,
)

# Minimum areas are in logical pixels. Boxes are fractions of the frame
# measured from its top-left. Keep the thresholds below the observed content
# area to allow rasterization, animation and random data to vary.
_EXPECTATIONS = {
    "GLBarGraphItem": (("bright", 1500, "solid bars"),),
    "GLGradientLegendItem": (
        ("color", 2000, "gradient legend", (0, 0, .12, .70)),
        ("color", 2000, "cylinder", (.35, .20, .65, .80)),
    ),
    "GLGraphItem": (("bright", 90, "graph edges and nodes"),),
    "GLImageItem": (
        ("white", 3000, "bright image slices"),
        ("midtone", 3000, "image slice detail"),
    ),
    "GLIsosurface": (("color", 12000, "translucent orbital mesh"),),
    "GLLinePlotItem": (("color", 2500, "colored cross-sections"),),
    "GLMeshItem": (("color", 3000, "colored mesh faces"),),
    "GLPainterItem": (
        ("white", 100, "camera text", (0, 0, .40, .25)),
        ("white", 12, "bottom-right label", (.80, .90, 1, 1)),
        ("white", 1000, "projected dots", (.20, .25, .80, .75)),
    ),
    "GLScatterPlotItem": (("color", 1000, "animated point cloud"),),
    "GLSurfacePlot": (
        ("color", 1500, "striped shaded surface", (.10, .40, .34, .65)),
        ("color", 1500, "normal-colored saddle", (.32, .20, .68, .50)),
        ("color", 1500, "blue shaded surface", (.66, .40, .90, .66)),
        ("red", 1500, "animated height-colored surface", (.35, .67, .65, .84)),
    ),
    "GLTextItem": (("green_text", 250, "projected green text"),),
    "GLViewWidget": (
        ("dim_color", 90, "colored axes"),
        ("neutral", 25, "box edges", (.46, .41, .55, .56)),
    ),
    "GLVolumeItem": (
        ("red", 6000, "red orbital volume"),
        ("cyan", 3000, "cyan orbital volume"),
    ),
    "GLshaders": (
        ("red", 1000, "balloon shader", (0, .36, .11, .62)),
        ("color", 1000, "normal color shader", (.17, .36, .28, .62)),
        ("color", 1000, "view normal color shader", (.35, .36, .46, .62)),
        ("midtone", 1000, "shaded shader", (.53, .36, .64, .62)),
        ("red", 1000, "edge highlight shader", (.71, .36, .82, .62)),
        ("color", 1000, "height color shader", (.89, .36, 1, .62)),
    ),
    "VideoSpeedTest": (
        ("midtone", 5000, "grayscale texture midtones"),
        ("white", 1000, "grayscale texture highlights"),
    ),
}


def check_frame(example, image):
    """Check rendered scene content and return the measured pixel areas."""
    rgba = image.convertToFormat(image.Format_RGBA8888)
    width, height = rgba.width(), rgba.height()
    data = np.frombuffer(rgba.constBits(), dtype=np.uint8).reshape(height, rgba.bytesPerLine())
    rgb = data[:, :width * 4].reshape(height, width, 4)[:, :, :3].astype(np.int16)
    red, green, blue = rgb.transpose(2, 0, 1)
    high, low = rgb.max(axis=2), rgb.min(axis=2)
    if example != "VideoSpeedTest" and np.count_nonzero(high <= 8) < width * height * .10:
        raise RuntimeError("Missing the dark background around the GL scene")
    chroma = high - low
    cyan = np.minimum(green, blue)
    masks = {
        "color": chroma > 24,
        "dim_color": chroma > 15,
        "bright": high > 96,
        "white": low > 180,
        "neutral": (chroma < 5) & (low > 12),
        "midtone": (chroma < 5) & (low > 70) & (high < 240),
        "red": (red > 90) & (red - green > 45) & (red - blue > 45),
        "cyan": (cyan > 90) & (cyan - red > 45),
        "green_text": (green > 160) & (red > 70) & (green - red > 45) & (abs(red - blue) < 20),
    }
    measured = []
    failures = []
    for kind, minimum, label, *region in _EXPECTATIONS[example]:
        x0, y0, x1, y1 = region[0] if region else (0, 0, 1, 1)
        selected = masks[kind][int(y0 * height):int(y1 * height), int(x0 * width):int(x1 * width)]
        area = int(np.count_nonzero(selected) / image.devicePixelRatio() ** 2)
        entry = f"{label}: {area} >= {minimum} logical px"
        if area < minimum:
            failures.append(f"{label}: {area} logical px, expected at least {minimum}")
        measured.append(entry)
    if failures:
        raise RuntimeError("Missing expected GL frame content\n" + "\n".join(failures))
    return ", ".join(measured)


def monitor_gl_paint():
    """Capture driver errors even when application code consumes glGetError."""
    from kestrelui.gui._glpaint import _GLPaint
    from kestrelui.QtGui import QOpenGLContext, QOpenGLDebugLogger, QOpenGLDebugMessage

    initialize = _GLPaint._initialize_gl
    paint = _GLPaint._paint_gl_pass
    contexts = WeakSet()

    def log_error(message):
        if message.type() == QOpenGLDebugMessage.ErrorType:
            print(f"OpenGL error from driver: {message.message()}", flush=True)

    def checked_initialize(widget):
        context = QOpenGLContext.currentContext()
        if context is not None and context not in contexts:
            contexts.add(context)
            logger = QOpenGLDebugLogger(context)
            if logger.initialize():
                logger.messageLogged.connect(log_error)
                logger.startLogging(logger.SynchronousLogging)
                logger.enableMessages(types=QOpenGLDebugMessage.ErrorType)
        initialize(widget)

    def checked_paint(widget):
        paint(widget)
        context = QOpenGLContext.currentContext()
        if context is not None:
            gl = context.functions()
            codes = []
            while code := gl.glGetError():
                codes.append(f"{code:#06x}")
            if codes:
                raise RuntimeError(f"OpenGL error during {type(widget).__name__}.paintGL: {', '.join(codes)}")

    _GLPaint._initialize_gl = checked_initialize
    _GLPaint._paint_gl_pass = checked_paint
